"""Once a day, store each store's behaviour figures per page from Microsoft Clarity (owner, 7 Dec
2026; phase 1 of docs/plans/cro-drop-points.md) and from GA4's page report (owner, 8 Dec 2026; phase
2). New database only (schema `flowmerce`). Clarity first, GA4 at the end of this file.

* When: from the first background round after the store's local midnight, so a read covers about
  the store's previous day. Clarity only gives "the last 24 hours from now", so each read is stored
  as one 24-hour window with its real start and end (UTC). A missed window is lost, never estimated.
* What: three reads per store, most useful first: pages, pages x device, pages x channel. Each read
  counts as done for the day only once its rows are saved; a read that failed is tried again in a
  later round (its window then ends later) while calls are left. Rows go to
  `flowmerce.cro_behaviour_daily`, one row per page (its URL variants merged by `clarity.rows`;
  upsert on store, source, window, page URL, device, channel), so saving a read twice keeps one
  copy.
* Calls: every attempt is logged in `flowmerce.cro_clarity_call` (a successful one after its rows
  are saved). At most CALL_CAP attempts in any 24 hours, under Clarity's 10 a day, leaving room for
  a manual check. Only one copy of the app may run this (Render, where SCHEDULER=true): the count
  is read, then written, so two copies could each spend up to the cap.
* Switch: CRO_CLARITY_READ (off by default). Rows older than KEEP_DAYS days are removed.
* GA4: once per store's local day, the last 3 days by GA4's own calendar (GA4 settles a day within
  about 48 hours, so each day is read three times and overwritten), per page, per page x device and
  per page x channel; one row per GA4 day with its start and end in the GA4 property's time zone.
  When the stored history is short (the first read, or after the read was off for a while: the
  oldest day all three reads have within the last GA4_HISTORY_DAYS is under 29 days back), the read
  also goes back GA4_HISTORY_DAYS in week-long pieces, so Drop points' votes have each page's usual
  28 days (owner, 8 Dec 2026).
  Visitors in the United States only (GA4_COUNTRY, owner 11 Dec 2026): GA4 keeps bot visits that
  Shopify leaves out (Cotton Print Club, 19 Nov-9 Dec 2026: about 20,000 computer visits of 2-4
  seconds from Singapore, Brazil and other countries), and both stores sell to the US.
  Switch CRO_GA4_PAGE_READ (off by default).

Error strategy: nothing here is shown to the team as a failure; the CRO round reports the state. A
missing token or switch is a quiet "not_configured" / "off". A refused token or Clarity's limit
stops the reads for 24 hours (a warning naming the store). A network failure or 5xx is retried by
`clarity.read_insights`; what still fails is logged and tried again next round while calls are
left. A database failure is logged and ends the round's read. `read_clarity_if_due` never raises.
GA4 the same way: not set up or switched off is quiet; a refused GA4 waits until the store's next
day, any other failure an hour (RETRY_AFTER), each with a warning naming the store;
`read_ga4_pages_if_due` never raises.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from ..seo.config import BrandConfig, config
from ..seo.integrations import google
from ..shipping.supabase import SupabaseClient, SupabaseError
from . import clarity, data
from .config import STORE_BRAND, cro_client, cro_config, is_new_db
from .landing import norm_path

log = logging.getLogger(__name__)

BEHAVIOUR_TABLE = "cro_behaviour_daily"
CALL_TABLE = "cro_clarity_call"
SOURCE = "clarity"
# Read name (stored in the call log) -> the dimensions asked for, most useful first.
READS: dict[str, tuple[str, ...]] = {
    "URL": ("URL",),
    "URL+Device": ("URL", "Device"),
    "URL+Channel": ("URL", "Channel"),
}
CALL_CAP = 8  # attempts in any 24 hours (Clarity allows 10 a day; 2 stay free for a manual check)
STOP_STATES = ("token_refused", "daily_limit")  # after one of these, no read for 24 hours
WINDOW = timedelta(hours=24)
KEEP_DAYS = 400  # behaviour rows kept: 13 months (owner, 8 Dec 2026)
KEEP_CALL_DAYS = 30  # call log kept
CONFLICT = "store_id,source,window_start,page_url,device,channel"


@dataclass(frozen=True)
class Connections:
    """Where the read reaches the database and Clarity; tests pass fakes."""

    db: SupabaseClient | None = None
    clarity_transport: httpx.BaseTransport | None = None
    google_transport: httpx.BaseTransport | None = None
    sleep: Callable[[float], None] = time.sleep


@dataclass(frozen=True)
class ReadJob:
    """One store's reads to do now."""

    store: str
    project: clarity.ClarityProject
    local_now: datetime  # the store's own time, timezone-aware
    reads: tuple[str, ...]  # names from READS
    calls_used: int  # attempts already made in the last 24 hours


def read_clarity_if_due(
    store: str, local_now: datetime, conn: Connections | None = None
) -> dict[str, Any]:
    """Read the store's last 24 hours from Clarity for the reads still due today. `local_now` is the
    store's own time (timezone-aware). Never raises; returns {"state": ...} for the CRO round."""
    if not cro_config().clarity_read:
        return {"state": "off"}
    project = clarity.project_for(STORE_BRAND.get(store, ""))
    if project is None:
        return {"state": "not_configured"}
    conn = conn or Connections()
    c = conn.db or cro_client()
    if not is_new_db(c):
        return {"state": "old_database"}
    try:
        calls = recent_calls(store, local_now, c)
        due = reads_due(calls, local_now)
        if not due:
            return {"state": "not_due"}
        job = ReadJob(store, project, local_now, due, len(calls))
        return read_clarity(job, c, conn)
    except SupabaseError as e:
        log.warning("Clarity read for %s could not use the database: %s", store, e.message)
        return {"state": "failed", "error": e.message[:300]}
    except Exception as e:  # noqa: BLE001 - the CRO round must go on
        log.exception("Clarity read for %s crashed", store)
        return {"state": "failed", "error": str(e)[:300]}


def reads_due(calls: list[dict[str, Any]], local_now: datetime) -> tuple[str, ...]:
    """The reads still to do now, given the store's Clarity calls of the last 24 hours
    (called_at, dimensions, status): none within 24 hours of a refused token or Clarity's limit,
    none once CALL_CAP attempts were made, otherwise every read not saved since the store's
    midnight."""
    if any(c["status"] in STOP_STATES for c in calls) or len(calls) >= CALL_CAP:
        return ()
    midnight = datetime.combine(local_now.date(), clock(0), local_now.tzinfo)
    saved = {c["dimensions"] for c in calls if c["status"] == "ok" and _at(c) >= midnight}
    return tuple(name for name in READS if name not in saved)


def read_clarity(job: ReadJob, c: SupabaseClient, conn: Connections) -> dict[str, Any]:
    """The job's reads for one 24-hour window ending now, each saved as it comes. Returns what
    happened per read. Raises SupabaseError when the database refuses a write."""
    owner = owner_ids(job.store, c)
    end = job.local_now.astimezone(UTC).replace(second=0, microsecond=0)
    window = {"window_start": (end - WINDOW).isoformat(), "window_end": end.isoformat()}
    used = job.calls_used
    out: dict[str, Any] = {"state": "ok", "window_end": window["window_end"], "reads": {}}

    def log_call(name: str, status: str) -> None:
        # If this insert fails the attempt is not counted, but the SupabaseError ends the round.
        c.insert(CALL_TABLE, {**owner, "dimensions": name, "status": status})

    def counter(name: str) -> Callable[[str], None]:
        def count(status: str) -> None:
            nonlocal used
            used += 1
            if status != "ok":  # a success is logged once its rows are saved (below)
                log_call(name, status)

        return count

    for name in job.reads:
        try:
            got = clarity.read_insights(
                job.project,
                READS[name],
                calls_left=CALL_CAP - used,
                on_call=counter(name),
                transport=conn.clarity_transport,
                sleep=conn.sleep,
            )
        except clarity.ClarityError as e:
            log.warning("Clarity read %s for %s failed: %s", name, job.store, e.message)
            out["reads"][name] = {"state": e.state}
            if e.state in STOP_STATES:
                break
            continue
        pages = clarity.rows(got.body, job.project)
        saved = [{**owner, "source": SOURCE, **window, **r} for r in pages]
        _upsert(saved, {**owner, "dimensions": name}, c)
        log_call(name, "ok")
        counts = {"rows": len(saved), **clarity.left_out(got.body, job.project.hosts)}
        out["reads"][name] = _report(f"{name} for {job.store}", got, counts)
    out["state"] = _overall(out["reads"])
    _remove_old(owner["store_id"], end, c)
    return out


def _upsert(rows: list[dict[str, Any]], call: dict[str, str], c: SupabaseClient) -> None:
    """Save one read's rows. When the database refuses them, the attempt is logged as save_failed
    (it still counts towards the cap, and the read stays due) and the error goes on."""
    try:
        c.upsert(BEHAVIOUR_TABLE, rows, CONFLICT)
    except SupabaseError:
        c.insert(CALL_TABLE, {**call, "status": "save_failed"})
        raise


def _report(label: str, got: clarity.Insights, counts: dict[str, int]) -> dict[str, Any]:
    """What one saved read gives the round's report (`counts`: rows saved, URLs left out). A cut-off
    answer, too-long URLs or figures with no merge rule are logged as warnings; other hosts (theme
    previews) are expected."""
    unknown = clarity.unknown_fields(got.body)
    if unknown:
        log.warning("Clarity read %s: figures with no merge rule left out: %s", label, unknown)
    if got.cut_off or counts["long_urls"]:
        log.warning(
            "Clarity read %s: %s; %d URL(s) longer than %d characters skipped",
            label,
            "1,000 rows, so some pages were probably left out" if got.cut_off else "complete",
            counts["long_urls"],
            clarity.MAX_URL_LENGTH,
        )
    return {"state": "ok", "cut_off": got.cut_off, **counts, "unknown_fields": len(unknown)}


def _overall(reads: dict[str, dict[str, Any]]) -> str:
    """ok when every read tried this round was saved, failed when none was, else partly."""
    states = [r["state"] for r in reads.values()]
    if all(s == "ok" for s in states):
        return "ok"
    return "partly" if "ok" in states else "failed"


def recent_calls(store: str, now: datetime, c: SupabaseClient) -> list[dict[str, Any]]:
    """The store's Clarity call attempts of the last 24 hours (called_at, dimensions, status)."""
    since = (now - WINDOW).isoformat()
    return c.select(
        CALL_TABLE,
        [
            ("select", "called_at,dimensions,status"),
            ("store_id", f"eq.{data.store_row(store, c)['id']}"),
            ("called_at", f"gte.{since}"),
        ],
        limit=100,
    ).rows


def _remove_old(store_id: str, now: datetime, c: SupabaseClient) -> None:
    """Delete behaviour rows past KEEP_DAYS and call rows past KEEP_CALL_DAYS (only ids return)."""
    remove_old_rows(store_id, SOURCE, now, c)
    c.delete_returning(
        CALL_TABLE,
        [
            ("store_id", f"eq.{store_id}"),
            ("called_at", f"lt.{(now - timedelta(days=KEEP_CALL_DAYS)).isoformat()}"),
            ("select", "id"),
        ],
    )


def owner_ids(store: str, c: SupabaseClient) -> dict[str, str]:
    """The store's workspace and store ids, which every stored behaviour row carries."""
    row = data.store_row(store, c)
    return {"workspace_id": str(row["workspace_id"]), "store_id": str(row["id"])}


def _at(call: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(str(call["called_at"]).replace("Z", "+00:00"))


def remove_old_rows(store_id: str, source: str, now: datetime, c: SupabaseClient) -> None:
    """Delete one source's behaviour rows that ended more than KEEP_DAYS days before `now`."""
    c.delete_returning(
        BEHAVIOUR_TABLE,
        [
            ("store_id", f"eq.{store_id}"),
            ("source", f"eq.{source}"),
            ("window_end", f"lt.{(now - timedelta(days=KEEP_DAYS)).isoformat()}"),
            ("select", "store_id"),
        ],
    )


# ------------------------------------------------------------------ GA4 page report (phase 2)
GA4_SOURCE = "ga4"
GA4_COUNTRY = "United States"  # the only visitors GA4's page report counts (see the top)
GA4_RECENT_DAYS = 3  # read again every day: GA4 settles a day within about 48 hours
GA4_DAYS = {"startDate": f"{GA4_RECENT_DAYS}daysAgo", "endDate": "yesterday"}  # GA4's own calendar
# While the store has less than this many days stored, the read also goes back this far, so Drop
# points' votes have a page's usual 28 days at once (owner, 8 Dec 2026): 28 + GA4's 3 settling days.
GA4_HISTORY_DAYS = 31
GA4_HISTORY_SPAN = 7  # days per piece of that read, each saved before the next (Render: 512 MB)
GA4_HISTORY_SLACK = 2  # a history this close to complete counts as read (the zones differ by a day)
# Read name -> (the row column it fills, GA4's dimension for it); None = not split.
GA4_READS: dict[str, tuple[str, str] | None] = {
    "page": None,
    "page+device": ("device", "deviceCategory"),
    "page+channel": ("channel", "sessionDefaultChannelGroup"),
}
# Checked against both properties on 8 Dec 2026: these go together with pagePath and either split.
# A page's spellings (case, trailing slash) are added up. That is exact for the counts of views,
# sessions and events; totalUsers and scrolledUsers count a person who opened two spellings twice
# (a slight overcount, only for those variants).
GA4_METRICS = (
    "screenPageViews",
    "sessions",  # sessions that viewed the page
    "engagedSessions",
    "userEngagementDuration",  # seconds, all users together
    "totalUsers",
    "scrolledUsers",  # users who reached 90% of the page
    "addToCarts",
    "checkouts",
    "ecommercePurchases",
)
GA4_BLOCK = "Page"  # metrics key for GA4's page figures
GA4_PAGE_ROWS = 10_000  # rows per request
GA4_MAX_ROWS = 100_000  # never page further (Ridhi: about 1,400 rows a day split by channel)
RETRY_AFTER = timedelta(hours=1)  # a daily Google read that failed is tried again this much later
NOT_SET = "(not set)"


@dataclass(frozen=True)
class DailyRead:
    """A once-a-day Google read per store (GA4 pages here, Search Console pages in
    search_pages.py): its name for log lines, its memory of each store's last read, whether it is
    switched on and set up for a brand, and the read itself (store, local time, connections with
    the database set; raises GoogleApiError or SupabaseError)."""

    name: str
    state: dict[str, dict[str, Any]]  # store -> {"done": local day} or {"wait_until": time}
    switched_on: Callable[[], bool]
    configured: Callable[[BrandConfig], bool]
    read: Callable[[str, datetime, Connections], dict[str, Any]]

    def run(self, store: str, local_now: datetime, conn: Connections | None) -> dict[str, Any]:
        """Run the read when due. `local_now` is the store's own time (timezone-aware). Never
        raises; returns {"state": ...} for the CRO round."""
        if not self.switched_on():
            return {"state": "off"}
        brand = config.brands.get(STORE_BRAND.get(store, ""))
        if brand is None or not self.configured(brand):
            return {"state": "not_configured"}
        conn = conn or Connections()
        c = conn.db or cro_client()
        if not is_new_db(c):
            return {"state": "old_database"}
        if not daily_read_due(self.state.get(store, {}), local_now):
            return {"state": "not_due"}
        return self._attempt(store, local_now, replace(conn, db=c))

    def _attempt(self, store: str, local_now: datetime, conn: Connections) -> dict[str, Any]:
        """The read once; a failure is logged naming the store and sets when to try again."""
        try:
            out = self.read(store, local_now, conn)
        except google.GoogleApiError as e:
            return self._failed(store, wait_after_failure(e.state, local_now), e.message)
        except SupabaseError as e:
            return self._failed(store, wait_after_failure("error", local_now), e.message)
        except Exception as e:  # noqa: BLE001 - the CRO round must go on
            log.exception("%s for %s crashed", self.name, store)
            return self._failed(store, wait_after_failure("error", local_now), str(e))
        self.state[store] = {"done": local_now.date()}
        return out

    def _failed(self, store: str, wait_until: datetime, message: str) -> dict[str, Any]:
        self.state[store] = {"wait_until": wait_until}
        log.warning("%s for %s failed: %s", self.name, store, message)
        return {"state": "failed", "error": message[:300]}


def daily_read_due(state: dict[str, Any], local_now: datetime) -> bool:
    """Whether a once-a-day read should run now: not when it already ran on the store's local
    day, and not before the wait after a failure has passed."""
    if state.get("done") == local_now.date():
        return False
    wait_until = state.get("wait_until")
    return wait_until is None or local_now >= wait_until


def wait_after_failure(state: str, local_now: datetime) -> datetime:
    """After a refused Google API (access taken away), wait for the store's next day; otherwise
    RETRY_AFTER."""
    if state == "refused":
        return datetime.combine(local_now.date() + timedelta(days=1), clock(0), local_now.tzinfo)
    return local_now + RETRY_AFTER


def read_ga4_pages(store: str, local_now: datetime, conn: Connections) -> dict[str, Any]:
    """The three GA4 reads for the last 3 days (and, while the stored history is short, the days
    before back to GA4_HISTORY_DAYS), each saved as it comes. Raises GoogleApiError or
    SupabaseError; reads saved before a failure stay saved (they are read again next time)."""
    c = conn.db or cro_client()
    brand = config.brands[STORE_BRAND[store]]
    owner = owner_ids(store, c)
    home = clarity.web_address(brand)
    today = local_now.date()
    since = today - timedelta(days=GA4_HISTORY_DAYS)
    ranges = ga4_ranges(oldest_ga4_day(owner["store_id"], c, since), today)
    if len(ranges) > 1:
        log.info("GA4 page report for %s: reading %d days back once", store, GA4_HISTORY_DAYS)
    out: dict[str, Any] = {"state": "ok", "reads": {}, "history": len(ranges) > 1}
    for days in ranges:
        for name, split in GA4_READS.items():
            rows, zone = ga4_page_report(brand, split, conn, days)
            pages = ga4_rows(rows, Ga4Shape(split, zone, home))
            if pages:
                c.upsert(
                    BEHAVIOUR_TABLE, [{**owner, "source": GA4_SOURCE, **p} for p in pages], CONFLICT
                )
            got = out["reads"].setdefault(name, {"rows": 0, "ga4_rows": 0, "cut_off": False})
            got["rows"] += len(pages)
            got["ga4_rows"] += len(rows)
            if len(rows) >= GA4_MAX_ROWS:
                got["cut_off"] = True
                log.warning(
                    "GA4 page report %s for %s stopped at %d rows", name, store, GA4_MAX_ROWS
                )
    remove_old_rows(owner["store_id"], GA4_SOURCE, local_now, c)
    return out


def ga4_ranges(oldest: date | None, today: date) -> list[dict[str, str]]:
    """GA4's date ranges for one read: the last 3 days, then, when `oldest` (oldest_ga4_day) is None
    or later than GA4_HISTORY_DAYS (less GA4_HISTORY_SLACK) days back, the days before back to
    GA4_HISTORY_DAYS in pieces of GA4_HISTORY_SPAN days. Newest first, so a read that fails part-way
    still finds its history short and is read again next time (pure)."""
    complete = today - timedelta(days=GA4_HISTORY_DAYS - GA4_HISTORY_SLACK)
    if oldest is not None and oldest <= complete:
        return [GA4_DAYS]
    pieces = range(GA4_RECENT_DAYS + 1, GA4_HISTORY_DAYS + 1, GA4_HISTORY_SPAN)
    return [GA4_DAYS] + [
        {
            "startDate": f"{min(end + GA4_HISTORY_SPAN - 1, GA4_HISTORY_DAYS)}daysAgo",
            "endDate": f"{end}daysAgo",
        }
        for end in pieces
    ]


def oldest_ga4_day(store_id: str, c: SupabaseClient, since: date) -> date | None:
    """The oldest GA4 day from `since` on that all three reads (page, page x device, page x channel)
    have stored: the latest of their oldest days, None when one of them has none. Each read of a
    piece is saved in turn, so a piece that failed half-way still shows as missing; days before
    `since` don't count, so a month with the read switched off shows as a short history."""
    oldest = []
    for split in GA4_READS.values():
        rows = c.select(
            BEHAVIOUR_TABLE,
            [
                ("select", "window_start"),
                ("store_id", f"eq.{store_id}"),
                ("source", f"eq.{GA4_SOURCE}"),
                *_split_filters(split),
                # a day's window can start the evening before in UTC (zones east of UTC)
                (
                    "window_start",
                    f"gte.{(datetime.combine(since, clock(0), UTC) - WINDOW).isoformat()}",
                ),
                ("order", "window_start.asc"),
            ],
            limit=1,
        ).rows
        if not rows:
            return None
        oldest.append(stored_day(rows[0]))
    return max(oldest)


def _split_filters(split: tuple[str, str] | None) -> list[tuple[str, str]]:
    """The rows one GA4 read stores: its own column split, the other one 'all'."""
    column = split[0] if split else None
    return [(k, f"{'neq' if k == column else 'eq'}.{clarity.ALL}") for k in ("device", "channel")]


def stored_day(row: dict[str, Any]) -> date:
    """The day a stored behaviour row covers: the middle of its window, so GA4's days in any time
    zone (they start between the evening before and the morning in UTC) and Clarity's 24-hour
    windows (read just after the store's midnight) land on the day they cover."""
    start = datetime.fromisoformat(str(row["window_start"]).replace("Z", "+00:00"))
    return (start + WINDOW / 2).date()


# Kept in memory: after a restart the days are read again, which overwrites the same rows.
GA4_PAGES = DailyRead(
    "GA4 page report",
    {},
    lambda: cro_config().ga4_page_read,
    lambda b: google.ga4_configured(b),
    read_ga4_pages,
)


def read_ga4_pages_if_due(
    store: str, local_now: datetime, conn: Connections | None = None
) -> dict[str, Any]:
    """Read the store's last 3 GA4 days per page, once per store's local day (GA4_PAGES.run)."""
    return GA4_PAGES.run(store, local_now, conn)


def ga4_page_report(
    brand: BrandConfig,
    split: tuple[str, str] | None,
    conn: Connections,
    days: dict[str, str] = GA4_DAYS,
) -> tuple[list[dict[str, Any]], str]:
    """GA4's rows for `days` (a GA4 date range; the last 3 days unless given) per page (and device
    or channel), visitors in GA4_COUNTRY only, all pages of them, and the property's time zone.
    Raises GoogleApiError, also when GA4 names no time zone (days can't be placed without one)."""
    dims = [{"name": "date"}, {"name": "pagePath"}] + ([{"name": split[1]}] if split else [])
    rows: list[dict[str, Any]] = []
    zone = ""
    while True:
        answer = google.ga4_run_report(
            brand,
            {
                "dateRanges": [days],
                "dimensions": dims,
                "dimensionFilter": {
                    "filter": {"fieldName": "country", "stringFilter": {"value": GA4_COUNTRY}}
                },
                "metrics": [{"name": m} for m in GA4_METRICS],
                "limit": GA4_PAGE_ROWS,
                "offset": len(rows),
            },
            google.Hooks(conn.google_transport, conn.sleep),
        )
        zone = zone or str((answer.get("metadata") or {}).get("timeZone") or "")
        batch = answer.get("rows") or []
        rows += batch
        total = int(answer.get("rowCount") or 0)
        if not batch or len(rows) >= min(total, GA4_MAX_ROWS):
            break
    if not zone:
        raise google.GoogleApiError("error", f"GA4 gave no time zone for {brand.id}.")
    return rows, zone


@dataclass(frozen=True)
class Ga4Shape:
    """How one GA4 read's rows are stored: its split (None, or (row column, GA4 dimension)), the GA4
    property's time zone, the store's web address and the sessions a page needs in a day."""

    split: tuple[str, str] | None
    zone: str
    home: str
    min_sessions: int = clarity.MIN_PAGE_SESSIONS


def ga4_rows(rows: list[dict[str, Any]], shape: Ga4Shape) -> list[dict[str, Any]]:
    """GA4's rows as one stored row per GA4 day, page (and device or channel): a page's spellings
    (case, trailing slash) added up; anything that is not a page path (`(not set)`, `(other)`, no
    leading /, over-long) left out; pages with fewer than `shape.min_sessions` sessions that day
    left out. The day is placed in GA4's own time zone."""
    split, zone, home, min_sessions = shape.split, shape.zone, shape.home, shape.min_sessions
    figures: dict[tuple[str, str, str], dict[str, float]] = {}
    for r in rows:
        dims = [str(d.get("value") or "") for d in r.get("dimensionValues") or []]
        if len(dims) < 2 or not _is_page_path(dims[1]):
            continue
        part = _ga4_part(dims[2] if split and len(dims) > 2 else None, split)
        acc = figures.setdefault(
            (dims[0], norm_path(dims[1]), part), dict.fromkeys(GA4_METRICS, 0.0)
        )
        for name, value in zip(GA4_METRICS, r.get("metricValues") or [], strict=False):
            acc[name] += float(value.get("value") or 0)
    tz = ZoneInfo(zone)
    out = []
    for (day, path, part), counts in figures.items():
        if counts["sessions"] < min_sessions:
            continue
        start = _ga4_day(day)
        out.append(
            {
                "window_start": datetime.combine(start, clock(0), tz).astimezone(UTC).isoformat(),
                "window_end": datetime.combine(start + timedelta(days=1), clock(0), tz)
                .astimezone(UTC)
                .isoformat(),
                "page_url": f"https://{home}{path}" if home else path,
                "page_path": path,
                "device": part if split and split[0] == "device" else clarity.ALL,
                "channel": part if split and split[0] == "channel" else clarity.ALL,
                "metrics": {GA4_BLOCK: {k: _count(v) for k, v in counts.items()}},
            }
        )
    return out


def _is_page_path(path: str) -> bool:
    """A real GA4 page path: starts with / and fits the table. Drops "(not set)" and "(other)",
    GA4's catch-all row when a report has too many distinct pages."""
    return path.startswith("/") and len(path) <= clarity.MAX_URL_LENGTH


def _ga4_part(value: str | None, split: tuple[str, str] | None) -> str:
    """A row's device or channel: ALL when not split, UNKNOWN when GA4 left it empty or not set."""
    if not split:
        return clarity.ALL
    v = (value or "").strip()
    return clarity.UNKNOWN if v in ("", NOT_SET) else v


def _ga4_day(raw: str) -> date:
    return date(int(raw[:4]), int(raw[4:6]), int(raw[6:8]))


def _count(value: float) -> float:
    return int(value) if value.is_integer() else round(value, 2)

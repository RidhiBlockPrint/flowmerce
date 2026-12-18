"""CRO Homepage ideas, phase 1 (owner, 11 Dec 2026; docs/plans/cro-homepage-ideas.md): the weekly
round and the page's answer.

Once a week per store (Monday to Sunday in the store's own time, from Tuesday noon so Sunday's GA4
and Clarity figures are in), behind CRO_HOMEPAGE_READ (off by default), its own background thread
(scheduler.py) does:
* our homepage and each watched brand's homepage (homepage_read.py), one at a time, each saved as
  it comes in flowmerce.cro_homepage_read, with the offers it shows (homepage_offers.py) once
  new-database-sql/cro_offers.sql has added that column; older reads get theirs filled in;
* our homepage's own figures, saved in flowmerce.cro_homepage_idea: where visitors went next from
  the homepage and how homepage visits buy against the whole store (GA4, visitors in the United
  States only, as the rest of CRO, over the four whole weeks, Monday to Sunday, before the read's
  week), and
  Clarity's figures for the homepage (the Clarity rows Page attention already stores each day).
  GA4 says which page visitors went to, not which homepage link they pressed; only Clarity's own
  heatmap screen shows that.
A site that could not be read for a passing reason, or GA4 failing, is tried again RETRY_AFTER
later in the same week; a site that refused is not asked again that week. Saving the same week
twice overwrites it, so a repeat after a restart is safe. Once the week's read is complete,
Claude's ideas are asked for (homepage_claude.py, behind CRO_HOMEPAGE_IDEAS) and saved in the same
row.

The page (GET /api/cro/homepage-ideas) reads the two tables once each and the brand list from the
app's settings: no outside call when it opens.

"Check again now" (owner, 18 Dec 2026): the team presses it after fixing the homepage (POST
/api/cro/homepage-ideas/check, `check_now`). Only our own homepage is read, at once, and saved as
our row of this week; a read that does not work never replaces a good one. A check made before
Tuesday noon does not stand in for the week's own read, which still follows. The tap checks' list
of tools (tap_facts) is renewed by the weekly read only.

"Did it work?" (owner, 14 Dec 2026; docs/plans/cro-homepage-ideas.md section 16): the team marks an
idea of "They do it, we don't", or one of Claude's ideas, "We did this" or "Not for us" (POST
/api/cro/homepage-ideas/mark).
A mark is saved in the `marks` of our newest stored week (cro_homepage_idea) and the newest mark of
an idea wins across the weeks the page reads; each new week's row starts with the current marks.
"We did this" also writes one CRO change-log line and starts one 14-day before / after check on the
homepage in CRO > Experiments; pressing it again, or retrying after a half-saved try, finds those
and makes no second one.

Error strategy: a mark that cannot be saved and a "Check again now" that cannot be done fail loudly
(MarkError, CheckError: a 400 that says what to do; a database failure as SupabaseError). Nothing
else fails loudly. Falls back quietly
(logged): the switch off or the tables missing (the page says so in Updates), a site not read (its
column says why), GA4 not read (the figures say so and are tried again), Clarity rows not read
(left out with a note). Saving a brand list that is not valid is refused with a 400.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..seo.config import config
from ..seo.integrations import google
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseClient, SupabaseError
from . import (
    attention,
    behaviour,
    clarity,
    competitors,
    data,
    experiments,
    homepage_attention,
    homepage_offers,
    homepage_read,
    homepage_signals,
    tap_facts,
)
from .config import (
    STORE_BRAND,
    competitors_on,
    cro_client,
    is_new_db,
    store_for,
    switch_on,
    tap_checks_on,
)
from .drop_cards import CLARITY_DEVICE
from .landing import norm_path

log = logging.getLogger(__name__)

READ_TABLE = "cro_homepage_read"
IDEA_TABLE = "cro_homepage_idea"
KEEP_DAYS = 400
WINDOW_DAYS = 28  # GA4 days before the read (complete days, store's own time)
NEXT_SHOWN = 8  # next pages kept per device
NEXT_ROWS = 250  # GA4 rows asked for (device x page)
GA4_COUNTRY = "United States"
DEVICES = ("mobile", "desktop", "tablet")
CLARITY_DEVICES = ("all", "mobile", "desktop", "tablet")
CLARITY_FULL_DAYS = 28  # Clarity's scroll figures are called reliable from this many days
RETRY_AFTER = timedelta(hours=6)
READ_FROM = timedelta(days=1, hours=12)  # after the week's start: Tuesday noon, store time
CHECK_MINUTES = 60  # how often the thread asks whether a store's week is due
FIRST_WAIT = 180  # seconds after start before the first check
CHECK_AGAIN = timedelta(minutes=1)  # least time between two "Check again now" for one store
CHECK_DAYS = 14  # a homepage change is measured for two weeks (CRO > Experiments, homepage visits)
MARK_WEEKS = 14  # stored weeks the page reads for marks and before / after figures (about 3 months)
MARK_STATES = ("done", "not_for_us", "undone")
NOTE_CHARS = 300
BACK_DAYS = 60  # a change may be dated at most this many days back
IDEA_PREFIX = "idea-"  # the key of one of Claude's ideas that is about none of the ten signals
_state: dict[str, dict[str, Any]] = {}  # store -> {"done": week_start} or {"wait_until": time}
_lock = threading.Lock()
_checked: dict[str, datetime] = {}  # brand -> when "Check again now" was last pressed


def switched_on() -> bool:
    """CRO_HOMEPAGE_READ=on (or true, 1, yes): the weekly read runs. Off by default."""
    return switch_on("CRO_HOMEPAGE_READ")


# ----------------------------------------------------------------------------- pure
def week_start(day: date) -> date:
    """The Monday of `day`'s week (pure)."""
    return day - timedelta(days=day.weekday())


def window(today: date) -> tuple[date, date]:
    """The WINDOW_DAYS complete days before the store's `today` (pure)."""
    return today - timedelta(days=WINDOW_DAYS), today - timedelta(days=1)


def _us() -> dict[str, Any]:
    return {"filter": {"fieldName": "country", "stringFilter": {"value": GA4_COUNTRY}}}


def referrer_filter(host: str) -> dict[str, Any]:
    """GA4's previous page is our homepage: its address with and without www, bare or with a query
    string such as ?utm_source=... (pure)."""

    def one(value: str, how: str) -> dict[str, Any]:
        return {
            "filter": {
                "fieldName": "pageReferrer",
                "stringFilter": {"matchType": how, "value": value},
            }
        }

    out: list[dict[str, Any]] = []
    for h in (host, f"www.{host}"):
        out += [one(f"https://{h}/", "EXACT"), one(f"https://{h}/?", "BEGINS_WITH")]
    return {"orGroup": {"expressions": out}}


def _dates(w: tuple[date, date]) -> list[dict[str, str]]:
    return [{"startDate": w[0].isoformat(), "endDate": w[1].isoformat()}]


def next_pages_body(w: tuple[date, date], host: str) -> dict[str, Any]:
    """GA4: page views per device and page whose previous page was our homepage, US only (pure)."""
    return {
        "dateRanges": _dates(w),
        "dimensions": [{"name": "deviceCategory"}, {"name": "pagePath"}],
        "metrics": [{"name": "screenPageViews"}],
        "dimensionFilter": {"andGroup": {"expressions": [_us(), referrer_filter(host)]}},
        "orderBys": [{"metric": {"metricName": "screenPageViews"}, "desc": True}],
        "limit": NEXT_ROWS,
    }


def visits_body(w: tuple[date, date], home_only: bool) -> dict[str, Any]:
    """GA4: visits and orders per device, US only; with `home_only` the visits that started on the
    homepage (pure)."""
    filters = [_us()]
    if home_only:
        filters.append({"filter": {"fieldName": "landingPage", "stringFilter": {"value": "/"}}})
    return {
        "dateRanges": _dates(w),
        "dimensions": [{"name": "deviceCategory"}],
        "metrics": [{"name": "sessions"}, {"name": "transactions"}],
        "dimensionFilter": {"andGroup": {"expressions": filters}},
        "limit": 10,
    }


def _rows(answer: dict[str, Any]) -> list[tuple[list[str], list[float]]]:
    out: list[tuple[list[str], list[float]]] = []
    for r in answer.get("rows") or []:
        dims = [str(d.get("value", "")) for d in r.get("dimensionValues") or []]
        try:
            mets = [float(m.get("value") or 0) for m in r.get("metricValues") or []]
        except ValueError:
            continue
        out.append((dims, mets))
    return out


def next_pages(answer: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Per device: the page views that followed the homepage and the NEXT_SHOWN most-visited next
    pages with their share of those views (pure). Paths are normalised like every CRO page; the
    homepage itself (a reload) is left out."""
    acc: dict[str, dict[str, float]] = {}
    for dims, mets in _rows(answer):
        if len(dims) < 2 or not mets or dims[0] not in DEVICES:
            continue
        path = norm_path(dims[1])
        if path == "/":
            continue
        pages = acc.setdefault(dims[0], {})
        pages[path] = pages.get(path, 0.0) + mets[0]
    out: dict[str, dict[str, Any]] = {}
    for device in DEVICES:
        got = acc.get(device)
        if not got:
            continue
        total = sum(got.values())
        top = sorted(got.items(), key=lambda kv: (-kv[1], kv[0]))[:NEXT_SHOWN]
        out[device] = {
            "views": int(total),
            "pages": [
                {"path": p, "views": int(v), "share": round(v / total, 4) if total else None}
                for p, v in top
            ],
        }
    return out


def visits(home: dict[str, Any], store: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Per device: visits that started on the homepage, their orders and order rate, against the
    whole store's (pure). A device with no visits in either is left out."""

    def by_device(answer: dict[str, Any]) -> dict[str, tuple[int, int]]:
        got: dict[str, tuple[int, int]] = {}
        for dims, mets in _rows(answer):
            if dims and dims[0] in DEVICES and len(mets) >= 2:
                got[dims[0]] = (int(mets[0]), int(mets[1]))
        return got

    h, s = by_device(home), by_device(store)
    out: dict[str, dict[str, Any]] = {}
    for device in DEVICES:
        if device not in h and device not in s:
            continue
        hv, ho = h.get(device, (0, 0))
        sv, so = s.get(device, (0, 0))
        out[device] = {
            "home_visits": hv,
            "home_orders": ho,
            "home_rate": round(ho / hv, 4) if hv else None,
            "store_visits": sv,
            "store_orders": so,
            "store_rate": round(so / sv, 4) if sv else None,
        }
    return out


def clarity_home(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Clarity's figures for the homepage ('/') per device over the stored rows (attention.py's
    figures: visits, quick backs, rage and dead clicks, script errors, scroll, time), with the days
    they cover (pure). None without homepage rows."""
    home = [r for r in rows if str(r.get("page_path")) == "/"]
    if not home:
        return None
    by_device: dict[str, list[dict[str, Any]]] = {}
    for r in home:
        raw = str(r.get("device") or "all")
        device = "all" if raw == "all" else CLARITY_DEVICE.get(raw.lower())
        if device is not None:
            by_device.setdefault(device, []).append(r)
    days = sorted({behaviour.stored_day(r) for r in home})
    return {
        "from": days[0].isoformat(),
        "to": days[-1].isoformat(),
        "days": len(days),
        "devices": {d: attention.figures(by_device.get(d, [])) for d in CLARITY_DEVICES},
    }


def round_opens(week: date, zone: tzinfo | None) -> datetime:
    """When the week's own read may start, in the store's time (pure): Tuesday noon."""
    return datetime.combine(week, datetime.min.time(), zone) + READ_FROM


def sites_due(listed: list[str], stored: dict[str, str]) -> list[str]:
    """The sites to read this week (pure): those not read yet this week and those whose read failed
    for a passing reason. A site that refused, or whose page cannot be read, waits for next week."""
    return [s for s in listed if stored.get(s) in (None, "failed")]


def site_view(site: str, is_ours: bool, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """One column of the side-by-side view from the site's stored rows, newest first (pure): the
    newest read's sections, each marked 'new' or 'changed' against the read before it, and what
    went away. A site with no row is 'not_read_yet'."""
    if not rows:
        return {
            "site": site,
            "is_ours": is_ours,
            "status": "not_read_yet",
            "message": "",
            "url": f"https://{site}/",
            "week_start": None,
            "read_at": None,
            "sections": [],
            "removed": [],
            "compared_with": None,
            "signals": {},
        }
    newest = rows[0]
    # Only a good read is compared: a failed one has no sections, and would show all as gone.
    earlier = (
        next((r for r in rows[1:] if r.get("status") == "read"), None)
        if newest.get("status") == "read"
        else None
    )
    # the links stay on the server ("Where our homepage visitors go" reads them from the rows)
    sections = homepage_read.without_links(list(newest.get("sections") or []))
    diff = homepage_read.changes(earlier.get("sections") if earlier else None, sections)
    return {
        "site": site,
        "is_ours": is_ours,
        "status": newest.get("status"),
        "message": newest.get("message") or "",
        "url": newest.get("url") or f"https://{site}/",
        "week_start": str(newest.get("week_start")),
        "read_at": newest.get("read_at"),
        "sections": [{**s, "mark": diff["marks"].get(s["id"])} for s in sections],
        "removed": diff["removed"],
        "compared_with": str(earlier["week_start"]) if earlier else None,
        # "They do it, we don't" (homepage_signals.py): only a good read has words to look at.
        "signals": homepage_signals.signals(sections) if newest.get("status") == "read" else {},
    }


def notes(
    on: bool, stored_any: bool, figures: dict[str, Any] | None, watched: int
) -> dict[str, str]:
    """Why parts of the page are missing, for the Updates drawer (pure)."""
    out: dict[str, str] = {}
    if not on:
        out["switch"] = (
            "The weekly homepage read is switched off (CRO_HOMEPAGE_READ in .env), so nothing "
            "new is read."
        )
    elif not stored_any:
        out["switch"] = "Nothing is stored yet: the homepages are read once a week."
    if not watched:
        out["brands"] = "No brands are watched for this store yet: add them under Brands we watch."
    if figures is not None:
        if figures.get("ga4") is None:
            out["ga4"] = (
                f"GA4's homepage figures were not read ({figures.get('ga4_state') or 'error'}); "
                "they are tried again during the week."
            )
        c = figures.get("clarity")
        if c is None:
            out["clarity"] = "Clarity has no stored figures for the homepage yet."
        elif c["days"] < CLARITY_FULL_DAYS:
            out["clarity"] = (
                f"Clarity's homepage figures cover {c['days']} day{'s' if c['days'] != 1 else ''} "
                f"so far; scroll figures are steady after about {CLARITY_FULL_DAYS} days."
            )
    return out


# ----------------------------------------------------------------------------- the weekly read
def read_figures(
    store: str, local_now: datetime, c: SupabaseClient, hooks: google.Hooks
) -> dict[str, Any]:
    """Our homepage's GA4 and Clarity figures. Never raises: GA4 failing leaves `ga4` None with its
    reason in `ga4_state`; Clarity's rows failing leaves `clarity` None (logged)."""
    brand = config.brands[STORE_BRAND[store]]
    host = clarity.web_address(brand).removeprefix("www.")
    today = local_now.date()
    w = window(week_start(today))  # the four whole weeks before this one
    out: dict[str, Any] = {
        "period": {"from": w[0].isoformat(), "to": w[1].isoformat()},
        "ga4": None,
        "ga4_state": "not_configured",
        "clarity": None,
    }
    if google.ga4_configured(brand) and host:
        try:
            out["ga4"] = {
                "next": next_pages(google.ga4_run_report(brand, next_pages_body(w, host), hooks)),
                "visits": visits(
                    google.ga4_run_report(brand, visits_body(w, True), hooks),
                    google.ga4_run_report(brand, visits_body(w, False), hooks),
                ),
            }
            out["ga4_state"] = "ok"
        except (google.GoogleApiError, HttpError, RuntimeError) as e:
            log.warning(
                "CRO homepage figures: GA4 for %s not read: %s",
                store,
                getattr(e, "message", str(e)),
            )
            out["ga4_state"] = str(getattr(e, "state", "error"))
    try:
        rows = attention.stored(data.store_row(store, c)["id"], today, c)
        out["clarity"] = clarity_home(rows)
    except SupabaseError as e:
        log.warning("CRO homepage figures: Clarity rows for %s not read: %s", store, e.message)
    return out


def save_read(
    got: homepage_read.HomeRead,
    site: str,
    ours: str,
    week: date,
    owner: dict[str, str],
    with_offers: bool,
    c: SupabaseClient,
) -> str:
    """Store one site's read as its row of `week`, over the one there, with its offers when the
    column for them exists (`with_offers`); returns the time kept as `read_at`. Raises
    SupabaseError."""
    read_at = datetime.now(UTC).isoformat()
    row = {
        **owner,
        "week_start": week.isoformat(),
        "site": site,
        "is_ours": site == ours,
        "url": got.url[:500],
        "status": got.status,
        "message": got.message[:500],
        # only our own homepage keeps its links ("Where our homepage visitors go")
        "sections": got.sections if site == ours else homepage_read.without_links(got.sections),
        "read_at": read_at,
    }
    if with_offers:
        row["offers"] = homepage_offers.offers(got.sections) if got.status == "read" else None
    c.upsert(READ_TABLE, [row], "store_id,week_start,site")
    return read_at


def week_reads(store_id: str, week: date, c: SupabaseClient) -> list[dict[str, Any]]:
    """Each site's status and time read in `week`. Raises SupabaseError."""
    return c.select(
        READ_TABLE,
        [
            ("select", "site,status,read_at"),
            ("store_id", f"eq.{store_id}"),
            ("week_start", f"eq.{week.isoformat()}"),
        ],
        limit=50,
    ).rows


def too_early(row: dict[str, Any], opens: datetime) -> bool:
    """Whether a stored read was made before the week's round `opens` ("Check again now" on a
    Monday), so the round still reads that site (pure). A row without a time counts as made."""
    at = row.get("read_at")
    return bool(at) and datetime.fromisoformat(str(at).replace("Z", "+00:00")) < opens


def read_week(
    store: str,
    local_now: datetime,
    conn: behaviour.Connections,
    read: Callable[[str], homepage_read.HomeRead] = homepage_read.read_home,
) -> dict[str, Any]:
    """This week's reads for one store (`conn.db` set): our homepage and each watched brand's when
    due, each saved as it comes, then our figures, then rows past KEEP_DAYS removed. Raises
    SupabaseError; `complete` says whether anything is left to try again this week."""
    c = conn.db or cro_client()
    brand_id = STORE_BRAND[store]
    brand = config.brands[brand_id]
    owner = behaviour.owner_ids(store, c)
    week = week_start(local_now.date())
    ours = clarity.web_address(brand).removeprefix("www.")
    listed = ([ours] if ours else []) + [
        s for s in homepage_read.sites(brand_id)["sites"] if s != ours
    ]
    stored = {
        str(r["site"]): str(r["status"])
        for r in week_reads(owner["store_id"], week, c)
        if not too_early(r, round_opens(week, local_now.tzinfo))
    }
    out: dict[str, Any] = {"state": "ok", "week": week.isoformat(), "sites": {}}
    # The offers column comes with new-database-sql/cro_offers.sql; until it is run, reads are
    # saved without it, as before.
    with_offers = homepage_offers.column_ready(c, owner["store_id"])
    for site in sites_due(listed, stored):
        got = read(site)
        # a "Check again now" may have saved our homepage meanwhile, or on Monday: kept
        checked = (
            site == ours
            and got.status != "read"
            and any(
                r["site"] == ours and r["status"] == "read"
                for r in week_reads(owner["store_id"], week, c)
            )
        )
        if not checked:
            save_read(got, site, ours, week, owner, with_offers, c)
        if site == ours and got.status == "read" and tap_checks_on():
            # CRO tap checks (docs/plans/cro-tap-checks.md): what our own homepage loads
            tap_facts.save_home(owner, local_now.date(), tap_facts.home_found(got.text, ours), c)
        stored[site] = got.status
        out["sites"][site] = got.status
    figures_row = c.select(
        IDEA_TABLE,
        [
            ("select", "figures"),
            ("store_id", f"eq.{owner['store_id']}"),
            ("week_start", f"eq.{week.isoformat()}"),
        ],
        limit=1,
    ).rows
    figures = (figures_row[0].get("figures") or {}) if figures_row else {}
    if not figures_row or figures.get("ga4_state") not in ("ok", "not_configured"):
        figures = read_figures(store, local_now, c, google.Hooks(conn.google_transport, conn.sleep))
        new_row = {
            **owner,
            "week_start": week.isoformat(),
            "figures": figures,
            "made_at": datetime.now(UTC).isoformat(),
        }
        if not figures_row:
            # a new week starts with the team's current marks, so they never age out of the page
            # (only on the row's first save: a retry must not overwrite a mark made since)
            new_row["marks"] = carried_marks(c, owner["store_id"])
        c.upsert(IDEA_TABLE, [new_row], "store_id,week_start")
    out["figures"] = figures.get("ga4_state")
    out["offers_filled"] = homepage_offers.fill_missing(c, owner["store_id"]) if with_offers else 0
    old = (week - timedelta(days=KEEP_DAYS)).isoformat()
    for table in (READ_TABLE, IDEA_TABLE):
        c.delete_returning(
            table,
            [
                ("store_id", f"eq.{owner['store_id']}"),
                ("week_start", f"lt.{old}"),
                ("select", "week_start"),
            ],
        )
    out["complete"] = not any(stored.get(s) == "failed" for s in listed) and figures.get(
        "ga4_state"
    ) in ("ok", "not_configured")
    if out["complete"]:
        # imported here: homepage_claude builds on this module
        from . import homepage_claude

        out["ideas"] = homepage_claude.weekly(store, c, local_now)
    return out


def run_if_due(
    store: str,
    local_now: datetime,
    conn: behaviour.Connections | None = None,
    read: Callable[[str], homepage_read.HomeRead] = homepage_read.read_home,
) -> dict[str, Any]:
    """The store's weekly read when due: from READ_FROM after the week's start (Tuesday noon, so
    GA4 and Clarity have Sunday in full), once its week is complete, again only the next week; after
    a failure or a part left to retry, RETRY_AFTER later. Never raises."""
    if not switched_on():
        return {"state": "off"}
    conn = conn or behaviour.Connections()
    with _lock:
        state = _state.get(store, {})
        week = week_start(local_now.date())
        if state.get("done") == week:
            return {"state": "not_due"}
        if local_now < round_opens(week, local_now.tzinfo):
            return {"state": "not_due"}
        if state.get("wait_until") and local_now < state["wait_until"]:
            return {"state": "not_due"}
    try:
        c = conn.db or cro_client()
        if not is_new_db(c):
            return {"state": "old_database"}
        out = read_week(store, local_now, replace(conn, db=c), read)
    except SupabaseError as e:
        log.warning("CRO homepage read for %s failed: %s", store, e.message)
        out = {"state": "failed", "error": e.message[:300], "complete": False}
    except Exception as e:  # noqa: BLE001 - the thread must go on
        log.exception("CRO homepage read for %s crashed", store)
        out = {"state": "failed", "error": str(e)[:300], "complete": False}
    with _lock:
        _state[store] = (
            {"done": week} if out.get("complete") else {"wait_until": local_now + RETRY_AFTER}
        )
    return out


def weekly_round() -> dict[str, Any]:
    """Each store's weekly read when due, one store after the other. Never raises."""
    out: dict[str, Any] = {}
    for store in STORE_BRAND:
        try:
            local_now = datetime.now(UTC).astimezone(data.store_zone(store))
        except Exception as e:  # noqa: BLE001 - the read waits for the next check
            log.warning("CRO: no time zone for %s, homepage read skipped: %s", store, e)
            out[store] = {"state": "failed", "error": str(e)[:300]}
            continue
        out[store] = run_if_due(store, local_now)
    return out


# ----------------------------------------------------------------------------- check again now
class CheckError(ValueError):
    """A "Check again now" that cannot be done; the message says what to do."""


def check_now(
    brand: str,
    now: datetime,
    read: Callable[[str], homepage_read.HomeRead] = homepage_read.read_home,
) -> dict[str, Any]:
    """ "Check again now" (the button): our own homepage read at once and saved as our row of this
    week; `read_at` in the answer. At most once every CHECK_AGAIN per store. Raises
    CheckError (what to do; nothing is saved) or SupabaseError."""
    if not switched_on():
        raise CheckError("The homepage read is switched off (CRO_HOMEPAGE_READ on the server).")
    ours = clarity.web_address(config.brands[brand]).removeprefix("www.")
    if not ours:
        raise CheckError("This store has no website address in its settings, so nothing was read.")
    with _lock:
        last = _checked.get(brand)
        if last is not None and now - last < CHECK_AGAIN:
            raise CheckError("A check was started less than a minute ago. Try again in a minute.")
        _checked[brand] = now
    store = store_for(brand)
    c = cro_client()
    if not is_new_db(c):
        raise CheckError("Homepage ideas needs the new database.")
    week = week_start(store_today(data.store_row(store, c), now))
    owner = behaviour.owner_ids(store, c)
    with_offers = homepage_offers.column_ready(c, owner["store_id"])
    got = read(ours)
    if got.status != "read":
        log.warning("CRO homepage check for %s: %s, %s", brand, got.status, got.message)
        raise CheckError(
            f"Our homepage could not be checked. {got.message} Nothing was changed; try again "
            "later."
        )
    return {
        "site": ours,
        "read_at": save_read(got, ours, ours, week, owner, with_offers, c),
    }


# ----------------------------------------------------------------------------- did it work
class MarkError(ValueError):
    """A mark that cannot be saved; the message says what to do."""


def merged_marks(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Each idea's newest mark across the stored weeks, by its `at` time; an idea whose newest mark
    is 'undone' has none (pure)."""
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        for key, m in (r.get("marks") or {}).items():
            if not isinstance(m, dict) or m.get("state") not in MARK_STATES:
                continue
            if str(m.get("at") or "") > str(out.get(key, {}).get("at") or ""):
                out[key] = m
    return {k: m for k, m in out.items() if m["state"] != "undone"}


def zone_of(row: dict[str, Any]) -> ZoneInfo:
    """The store's time zone from its store row; UTC when it is missing or unknown, as
    data._store_tz does (pure)."""
    try:
        return ZoneInfo(str(row.get("timezone") or "UTC"))
    except ZoneInfoNotFoundError, ValueError:
        return ZoneInfo("UTC")


def store_today(row: dict[str, Any], now: datetime) -> date:
    """The store's own day at `now`, from its store row (pure)."""
    return now.astimezone(zone_of(row)).date()


def carried_marks(c: SupabaseClient, store_id: str) -> dict[str, dict[str, Any]]:
    """The team's current marks from the stored weeks, for a new week's row. Raises
    SupabaseError."""
    rows = c.select(
        IDEA_TABLE,
        [
            ("select", "week_start,marks"),
            ("store_id", f"eq.{store_id}"),
            ("order", "week_start.desc"),
        ],
        limit=MARK_WEEKS,
    ).rows
    return merged_marks(rows)


def check_state(live: date, today: date) -> dict[str, Any]:
    """Where the 14-day check of a change that went live on `live` stands on the store's `today`
    (pure): `day` complete days measured so far (0 on the day itself, as Experiments counts up to
    yesterday), `ends` its last day, `ready` once that day is over."""
    ends = live + timedelta(days=CHECK_DAYS - 1)
    return {
        "day": max(0, min((today - live).days, CHECK_DAYS)),
        "days": CHECK_DAYS,
        "ends": ends.isoformat(),
        "ready": today > ends,
    }


def _period(r: dict[str, Any]) -> tuple[str, str]:
    p = (r.get("figures") or {}).get("period") or {}
    return str(p.get("from") or ""), str(p.get("to") or "")


def _side(r: dict[str, Any] | None) -> dict[str, Any] | None:
    if r is None:
        return None
    got = ((r.get("figures") or {}).get("ga4") or {}).get("visits") or {}
    first, last = _period(r)
    return {
        "from": first,
        "to": last,
        "devices": {
            d: {"rate": v.get("home_rate"), "visits": v.get("home_visits")}
            for d, v in got.items()
            if d in ("mobile", "desktop") and isinstance(v, dict)
        },
    }


def weekly_before_after(rows: list[dict[str, Any]], live: date) -> dict[str, Any]:
    """GA4's homepage order rate (phones and computers) from the stored weekly figures (pure): the
    newest 28 days that end before the change went live, and the first 28 days that start on or
    after it. Those come with the weekly read of the first Monday WINDOW_DAYS or more after the
    change (`after_from`, the Tuesday it is read)."""
    day = live.isoformat()
    good = [r for r in rows if _period(r)[0] and ((r.get("figures") or {}).get("ga4") or {})]
    before = max((r for r in good if _period(r)[1] < day), key=_period, default=None)
    after = min((r for r in good if _period(r)[0] >= day), key=_period, default=None)
    first = live + timedelta(days=WINDOW_DAYS)
    monday = first + timedelta(days=(7 - first.weekday()) % 7)
    return {
        "before": _side(before),
        "after": _side(after),
        "after_from": (monday + timedelta(days=1)).isoformat(),
    }


def changes_made(
    marks: dict[str, dict[str, Any]], rows: list[dict[str, Any]], today: date
) -> list[dict[str, Any]]:
    """The ideas marked 'We did this', newest change first, each with its check and its weekly
    before / after (pure)."""
    out = []
    for key, m in marks.items():
        if m.get("state") != "done" or not m.get("live"):
            continue
        live = date.fromisoformat(str(m["live"])[:10])
        out.append(
            {
                "key": key,
                **m,
                "check": check_state(live, today),
                "weekly": weekly_before_after(rows, live),
            }
        )
    return sorted(out, key=lambda x: (str(x["live"]), str(x["at"])), reverse=True)


def _live_day(raw: Any, today: date) -> date:
    if not raw:
        return today
    try:
        day = date.fromisoformat(str(raw)[:10])
    except ValueError:
        raise MarkError("Give the day it went live like 2026-12-14.") from None
    if day > today:
        raise MarkError("The day it went live cannot be after today.")
    if day < today - timedelta(days=BACK_DAYS):
        raise MarkError(f"The day it went live must be within the last {BACK_DAYS} days.")
    return day


def mark(
    brand: str, body: dict[str, Any], who: str, now: datetime, c: SupabaseClient | None = None
) -> dict[str, Any]:
    """Save the team's mark on one idea of "They do it, we don't": 'done' (We did this, with the
    day it went live, today by default, and a short note), 'not_for_us' or 'undone'. 'done' also
    writes one change-log line and starts one CHECK_DAYS check on the homepage in Experiments; an
    idea already done keeps its first mark, and a retry reuses the line and check already saved.
    Raises MarkError (what to do) or SupabaseError."""
    key = str(body.get("key") or "")
    signal = next((x for x in homepage_signals.SIGNALS if x.key == key), None)
    if signal is None and not key.startswith(IDEA_PREFIX):
        raise MarkError("Choose one of the ideas on the page.")
    state = str(body.get("state") or "")
    if state not in MARK_STATES:
        raise MarkError("A mark is 'done', 'not_for_us' or 'undone'.")
    store = store_for(brand)
    c = c or cro_client()
    row = data.store_row(store, c)
    today = store_today(row, now)
    rows = c.select(
        IDEA_TABLE,
        [
            ("select", "week_start,marks,ideas"),
            ("store_id", f"eq.{row['id']}"),
            ("order", "week_start.desc"),
        ],
        limit=MARK_WEEKS,
    ).rows
    if not rows:
        raise MarkError("Marks can be saved after the first weekly read of our homepage.")
    current = merged_marks(rows).get(key)
    if signal is not None:
        label, todo = signal.label, signal.todo
    else:
        idea = next((x for x in stored_ideas(rows) if x.get("key") == key), None)
        if idea is not None:
            label, todo = str(idea.get("title") or key), str(idea.get("change") or "")
        elif current is not None or state == "undone":
            # an idea no longer stored (ideas made again since) can still be undone or re-marked
            label, todo = str((current or {}).get("label") or key), ""
        else:
            raise MarkError("Choose one of the ideas on the page.")
    if state == "done" and current and current.get("state") == "done":
        return {"key": key, "mark": current, "created": False}
    entry: dict[str, Any] = {
        "state": state,
        "at": now.astimezone(UTC).isoformat(),
        "by": who[:200],
        "label": label,
    }
    if state == "done":
        live = _live_day(body.get("live"), today)
        note = str(body.get("note") or "").strip()[:NOTE_CHARS]
        entry |= {
            "live": live.isoformat(),
            "note": note,
            **_measure(store, key, label, todo, live, note, who, c),
        }
    newest = rows[0]
    c.update(
        IDEA_TABLE,
        [("store_id", f"eq.{row['id']}"), ("week_start", f"eq.{newest['week_start']}")],
        {"marks": {**(newest.get("marks") or {}), key: entry}},
    )
    return {"key": key, "mark": None if state == "undone" else entry, "created": state == "done"}


def stored_ideas(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Claude's ideas kept in the stored weeks, newest week first (pure)."""
    out: list[dict[str, Any]] = []
    for r in rows:
        got = r.get("ideas")
        if isinstance(got, dict):
            out += [x for x in got.get("items") or [] if isinstance(x, dict)]
    return out


def _measure(
    store: str,
    key: str,
    label: str,
    todo: str,
    live: date,
    note: str,
    who: str,
    c: SupabaseClient,
) -> dict[str, Any]:
    """The change-log line and the Experiments check of a homepage change: the ones already saved
    for this idea and day (a retry, even with the note changed), else new ones."""
    text = f"Homepage: {label}" + (f" ({note})" if note else "")
    line = next(
        (
            e
            for e in data.change_log(store, live.isoformat(), c)
            if e.get("entry_date") == live.isoformat()
            and str(e.get("change") or "").startswith(f"Homepage: {label}")
        ),
        None,
    ) or data.add_change(
        {
            "store": store,
            "entry_date": live.isoformat(),
            "change": text,
            "area": "theme",
            "owner": None,
            "created_by": who[:200],
        },
        c,
    )
    rec_key = f"homepage:{key}"
    check = next(
        (
            e
            for e in data.experiments(store, c)
            if e.get("rec_key") == rec_key and e.get("start_date") == live.isoformat()
        ),
        None,
    ) or data.add_experiment(
        {
            **experiments.clean(
                {
                    "name": f"Homepage: {label}"[:200],
                    "hypothesis": f"{todo} More visitors who start on the homepage buy.".strip(),
                    "metric": "conversion_rate",
                    "page_path": "/",
                    "start_date": live.isoformat(),
                    "end_date": (live + timedelta(days=CHECK_DAYS - 1)).isoformat(),
                    "rec_key": rec_key,
                }
            ),
            "store": store,
            "created_by": who[:200],
        },
        c,
    )
    return {"change_id": line.get("id"), "experiment_id": check.get("id")}


# ----------------------------------------------------------------------------- the page
def own_hosts(brand: str) -> frozenset[str]:
    """The store's own hosts (never a watched brand)."""
    b = config.brands.get(brand)
    return clarity.store_hosts(b) if b else frozenset()


def save_sites(brand: str, raw: Any, by: str) -> dict[str, Any]:
    """Save the brands watched for a store. Raises HttpError 400 for a list that cannot be used."""
    if brand not in STORE_BRAND.values():
        raise HttpError(400, f"Unknown brand {brand!r}.", "bad_request")
    return homepage_read.set_sites(brand, raw, own_hosts(brand), by)


def suggest(rows: list[dict[str, Any]], brand: str, own: frozenset[str]) -> dict[str, Any]:
    """The brands the watch list can take from the competitor list (pure): active direct
    competitors of this store with a website (never our own), and how many direct competitors
    still have no website."""
    listed = competitors.for_brand(rows, brand)
    direct = [r for r in listed if r.get("active") and r.get("kind") == "direct"]
    ours = {h.removeprefix("www.") for h in own}
    out: list[dict[str, str]] = []
    for r in direct:
        site = homepage_read.clean_host(r.get("website"))
        if site and site not in ours and all(o["site"] != site for o in out):
            out.append({"name": str(r.get("name") or site), "site": site})
    return {"brands": out, "no_website": sum(1 for r in direct if not r.get("website"))}


def suggested_sites(brand: str) -> dict[str, Any]:
    """The watch list's "From the competitor list" choices, read when the team asks for them.
    While CRO_COMPETITORS is off, or on the old database, nothing is read and `off` says why
    (the competitor list belongs to that page). Raises HttpError 400 for an unknown brand and
    SupabaseError when the list cannot be read."""
    if brand not in STORE_BRAND.values():
        raise HttpError(400, f"Unknown brand {brand!r}.", "bad_request")
    if not competitors_on():
        return {
            "brands": [],
            "no_website": 0,
            "off": "The competitor list is switched off (CRO_COMPETITORS); add websites by hand.",
        }
    c = cro_client()
    if not is_new_db(c):
        return {"brands": [], "no_website": 0, "off": "The competitor list needs the new database."}
    return {**suggest(competitors.competitor_list(c), brand, own_hosts(brand)), "off": None}


def for_tab(brand: str, now: datetime | None = None) -> dict[str, Any]:
    """The Homepage ideas view: each site's newest sections with what changed and its signals,
    the "They do it, we don't" count (`gaps`), our homepage's figures, which of our homepage's
    parts send visitors onwards (`attention`), the team's `marks` on the ideas and the `changes`
    marked done with their checks, Claude's newest `ideas` (homepage_claude.view), the watched list
    and `notes` for the Updates drawer. Never raises."""
    watch = homepage_read.sites(brand)
    out: dict[str, Any] = {
        "brand": brand,
        "switched_on": switched_on(),
        "watch": watch,
        "sites": [],
        "figures": None,
        "figures_week": None,
        "gaps": None,
        "attention": None,
        "marks": {},
        "changes": [],
        "ideas": None,
        "notes": {},
    }
    b = config.brands.get(brand)
    ours = clarity.web_address(b).removeprefix("www.") if b else ""
    listed = ([ours] if ours else []) + [s for s in watch["sites"] if s != ours]
    try:
        store = store_for(brand)
        c = cro_client()
        if not is_new_db(c):
            out["notes"]["switch"] = "Homepage ideas needs the new database."
            return out
        store_row = data.store_row(store, c)
        store_id = store_row["id"]
        rows = c.select(
            READ_TABLE,
            [
                ("select", "site,is_ours,week_start,url,status,message,sections,read_at"),
                ("store_id", f"eq.{store_id}"),
                # only the sites on the page: brands watched earlier would use up the limit
                ("site", "in.(" + ",".join(f'"{s}"' for s in listed or [ours]) + ")"),
                ("order", "week_start.desc,site.asc"),
            ],
            limit=(homepage_read.SITES_MAX + 1) * 8,
        ).rows
        idea = c.select(
            IDEA_TABLE,
            [
                ("select", "week_start,figures,marks,ideas,cost_usd"),
                ("store_id", f"eq.{store_id}"),
                ("order", "week_start.desc"),
            ],
            limit=MARK_WEEKS,
        ).rows
    except (SupabaseError, ValueError) as e:
        message = getattr(e, "message", str(e))
        log.warning("CRO homepage ideas for %s not read: %s", brand, message)
        why = (
            "run new-database-sql/cro_homepage.sql in Supabase"
            if getattr(e, "state", "") == "schema_missing"
            else message[:200]
        )
        out["notes"]["switch"] = f"Homepage ideas could not be read: {why}."
        return out
    by_site: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_site.setdefault(str(r["site"]), []).append(r)
    out["sites"] = [site_view(s, s == ours, by_site.get(s, [])) for s in listed]
    out["gaps"] = homepage_signals.gaps(out["sites"])
    if idea:
        out["figures"] = idea[0].get("figures") or None
        out["figures_week"] = str(idea[0]["week_start"])
    today = store_today(store_row, now or datetime.now(UTC))
    out["marks"] = merged_marks(idea)
    out["changes"] = changes_made(out["marks"], idea, today)
    # imported here: homepage_claude builds on this module
    from . import homepage_claude

    out["ideas"] = homepage_claude.view(idea, homepage_claude.running(brand))
    # "Where our homepage visitors go": our newest good read's links against GA4's next pages
    good = next((r for r in by_site.get(ours, []) if r.get("status") == "read"), None)
    ga4 = (out["figures"] or {}).get("ga4") or {}
    out["attention"] = {
        **homepage_attention.onward(good.get("sections") if good else None, ga4.get("next"), ours),
        "clarity": attention.project_links(brand),
        "home": clarity.web_address(b) if b else "",
    }
    out["notes"] = notes(out["switched_on"], bool(rows), out["figures"], len(watch["sites"]))
    if out["ideas"]["error"]:
        out["notes"]["ideas"] = (
            f"Claude's newest homepage ideas were not made: {out['ideas']['error']}"
            + (" The last ideas made are shown." if out["ideas"]["made_at"] else "")
        )
    if watch["sites"] and rows and not out["gaps"]["read"]:
        out["notes"]["gaps"] = (
            "No watched brand's homepage has been read yet (not read, refused or failed), so "
            "\u201cThey do it, we don't\u201d has nothing to compare."
        )
    return out

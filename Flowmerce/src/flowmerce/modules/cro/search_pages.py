"""Once a day, store Google search clicks and impressions for EVERY page of each store from Search
Console (owner, 8 Dec 2026; docs/plans/cro-drop-points.md). The SEO module reads Search Console for
blog pages only, which is 6-10% of the times Google shows our stores (measured 8 Dec 2026); Drop
points' "Seen" step needs product, collection and home pages too.

* Rows: one per Search Console day and page in `flowmerce.cro_behaviour_daily` (source 'gsc'), not
  split by device or channel, metrics {"Search": {"clicks", "impressions"}}. A page's spellings
  (case, trailing slash, query) are added up. Every page is kept, however few its showings (the
  owner's choice: a cut-off would make the figures quietly too low). Search Console's days are
  Pacific time (SEARCH_ZONE), so each row's window is that Pacific day, stored in UTC.
* When: once per store's local day. The first read goes back KEEP_DAYS days (Search Console keeps
  16 months), so "the same days last year" works from the start; it is read in SPAN_DAYS pieces,
  each saved before the next, oldest first. Later reads start REREAD_DAYS before the newest stored
  day, so late figures are overwritten and days missed while the app was down are filled in.
  Only Search Console's final figures are read (it settles a day after about 2-3 days).
* Saving twice keeps one copy (upsert on store, source, window, page, device, channel). Rows older
  than KEEP_DAYS are removed, as for Clarity and GA4.
* Switch CRO_GSC_PAGE_READ (off by default). Off, Drop points keeps showing the SEO module's blog
  figures (service._search_impressions).

Error strategy: nothing here is shown to the team as a failure; the CRO round reports the state.
Not set up or switched off is quiet. A refused Search Console waits until the store's next day, any
other failure an hour (behaviour.wait_after_failure), each with a warning naming the store. Pieces
saved before a failure stay saved and the next read carries on from them. `read_if_due` never
raises. The page's reader (`stored_by_page`) raises; Drop points then hides the search figures and
says why in the page's Updates drawer.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock
from typing import Any
from zoneinfo import ZoneInfo

from ..seo.config import BrandConfig, config
from ..seo.integrations import google
from ..shipping.supabase import SupabaseClient
from . import behaviour, clarity, data
from .config import STORE_BRAND, cro_client, cro_config
from .landing import norm_path

log = logging.getLogger(__name__)

SOURCE = "gsc"
BLOCK = "Search"  # metrics key
SEARCH_ZONE = ZoneInfo("America/Los_Angeles")  # Search Console's days are Pacific time
REREAD_DAYS = 3  # stored days read again each time (late figures, missed days)
# Search Console's final figures for a day arrive 2-3 days later (8 Dec 2026: the newest final day
# was the 6th); used when there are no stored rows to say how far they reach.
SETTLE_DAYS = 3
SPAN_DAYS = 31  # days per piece of a long read, so one answer stays small (Render: 512 MB)
REPORT_ROWS = 25_000  # rows per request (Search Console's maximum)
MAX_ROWS = 100_000  # never page further in one piece (about 7,000 rows per 31 days, 8 Dec 2026)
SAVE_ROWS = 1_000  # rows per database write
SEARCH_FN = "cro_search_by_page"  # new-database-sql/cro_search_pages.sql


def read_if_due(
    store: str, local_now: datetime, conn: behaviour.Connections | None = None
) -> dict[str, Any]:
    """Read the store's Search Console figures per page, once per store's local day
    (SEARCH_PAGES.run: switch, set-up and failure handling shared with GA4's read)."""
    return SEARCH_PAGES.run(store, local_now, conn)


# Kept in memory: after a restart the read runs again, which overwrites the same rows.
SEARCH_PAGES = behaviour.DailyRead(
    "Search Console pages",
    {},
    lambda: cro_config().gsc_page_read,
    lambda b: google.gsc_configured(b),
    lambda store, now, conn: read_search_pages(store, now, conn),
)


def read_search_pages(store: str, now: datetime, conn: behaviour.Connections) -> dict[str, Any]:
    """Read and save the days still due, piece by piece (`conn.db` set, the brand set up). Raises
    GoogleApiError or SupabaseError; pieces saved before a failure stay saved."""
    c = conn.db or cro_client()
    brand = config.brands[STORE_BRAND[store]]
    owner = behaviour.owner_ids(store, c)
    today = now.astimezone(SEARCH_ZONE).date()
    days = (first_day(newest_day(owner["store_id"], c), today), today - timedelta(days=1))
    out: dict[str, Any] = {"state": "ok", "from": days[0].isoformat(), "to": days[1].isoformat()}
    saved, cut_off = 0, False
    for piece in spans(days):
        rows = search_report(brand, piece, conn)
        pages = search_rows(rows, brand)
        save(owner, pages, c)
        saved += len(pages)
        if len(rows) >= MAX_ROWS:
            cut_off = True
            log.warning(
                "Search Console pages for %s stopped at %d rows (%s)", store, MAX_ROWS, piece
            )
    behaviour.remove_old_rows(owner["store_id"], SOURCE, now, c)
    return {**out, "rows": saved, "cut_off": cut_off}


def newest_day(store_id: str, c: SupabaseClient) -> date | None:
    """The newest Search Console day stored for the store, or None before the first read."""
    rows = c.select(
        behaviour.BEHAVIOUR_TABLE,
        [
            ("select", "window_start"),
            ("store_id", f"eq.{store_id}"),
            ("source", f"eq.{SOURCE}"),
            ("order", "window_start.desc"),
        ],
        limit=1,
    ).rows
    if not rows:
        return None
    start = datetime.fromisoformat(str(rows[0]["window_start"]).replace("Z", "+00:00"))
    return start.astimezone(SEARCH_ZONE).date()


def first_day(newest: date | None, today: date) -> date:
    """Where a read starts: KEEP_DAYS back on the first read, otherwise REREAD_DAYS before the
    newest stored day (never further back than KEEP_DAYS)."""
    oldest_kept = today - timedelta(days=behaviour.KEEP_DAYS - 1)
    if newest is None:
        return oldest_kept
    return max(oldest_kept, newest - timedelta(days=REREAD_DAYS - 1))


def spans(days: tuple[date, date]) -> list[tuple[date, date]]:
    """The days split into pieces of at most SPAN_DAYS, oldest first; empty when none are due."""
    out = []
    start = days[0]
    while start <= days[1]:
        end = min(days[1], start + timedelta(days=SPAN_DAYS - 1))
        out.append((start, end))
        start = end + timedelta(days=1)
    return out


def search_report(
    brand: BrandConfig, days: tuple[date, date], conn: behaviour.Connections
) -> list[dict[str, Any]]:
    """Search Console's final rows per day and page for the days, every page. Raises
    GoogleApiError."""
    rows: list[dict[str, Any]] = []
    while len(rows) < MAX_ROWS:
        answer = google.gsc_search_analytics(
            brand,
            {
                "startDate": days[0].isoformat(),
                "endDate": days[1].isoformat(),
                "dimensions": ["date", "page"],
                "type": "web",
                "dataState": "final",
                "rowLimit": REPORT_ROWS,
                "startRow": len(rows),
            },
            google.Hooks(conn.google_transport, conn.sleep),
        )
        batch = answer.get("rows") or []
        rows += batch
        if len(batch) < REPORT_ROWS:
            break
    return rows


def search_rows(rows: list[dict[str, Any]], brand: BrandConfig) -> list[dict[str, Any]]:
    """Search Console's rows as one stored row per Pacific day and page: a page's spellings added
    up; anything that is not a page on one of the store's own hosts left out (the properties are
    whole domains, so other subdomains come back too)."""
    hosts, home = clarity.store_hosts(brand), clarity.web_address(brand)
    figures: dict[tuple[str, str], dict[str, int]] = {}
    for r in rows:
        keys = [str(k or "") for k in r.get("keys") or []]
        if len(keys) < 2 or "://" not in keys[1] or not clarity.on_store(keys[1], hosts):
            continue
        path = norm_path(keys[1])
        if len(path) > clarity.MAX_URL_LENGTH:
            continue
        acc = figures.setdefault((keys[0], path), {"clicks": 0, "impressions": 0})
        acc["clicks"] += int(r.get("clicks") or 0)
        acc["impressions"] += int(r.get("impressions") or 0)
    return [_stored(day, path, counts, home) for (day, path), counts in figures.items()]


def _stored(day: str, path: str, counts: dict[str, int], home: str) -> dict[str, Any]:
    start = date.fromisoformat(day)
    return {
        "window_start": _pacific_midnight(start).isoformat(),
        "window_end": _pacific_midnight(start + timedelta(days=1)).isoformat(),
        "page_url": f"https://{home}{path}" if home else path,
        "page_path": path,
        "device": clarity.ALL,
        "channel": clarity.ALL,
        "metrics": {BLOCK: counts},
    }


def _pacific_midnight(day: date) -> datetime:
    return datetime.combine(day, clock(0), SEARCH_ZONE).astimezone(UTC)


def save(owner: dict[str, str], pages: list[dict[str, Any]], c: SupabaseClient) -> None:
    """Upsert the rows SAVE_ROWS at a time. Raises SupabaseError."""
    for at in range(0, len(pages), SAVE_ROWS):
        chunk = [{**owner, "source": SOURCE, **p} for p in pages[at : at + SAVE_ROWS]]
        c.upsert(behaviour.BEHAVIOUR_TABLE, chunk, behaviour.CONFLICT)


def stored_newest_day(store: str, c: SupabaseClient | None = None) -> date | None:
    """The newest Search Console day stored for the store (Pacific), None before the first read.
    One request. Raises SupabaseError."""
    c = c or cro_client()
    return newest_day(str(data.store_row(store, c)["id"]), c)


def stored_by_page(
    store: str, days: tuple[date, date], c: SupabaseClient | None = None
) -> dict[str, dict[str, int]]:
    """Stored Google search clicks and impressions per page path for the days (Search Console's
    own days, matched to the asked dates as the SEO figures are). One request. Raises
    SupabaseError."""
    c = c or cro_client()
    answer = c.rpc(
        SEARCH_FN,
        {
            "p_store": str(data.store_row(store, c)["id"]),
            "p_from": _pacific_midnight(days[0]).isoformat(),
            "p_to": _pacific_midnight(days[1] + timedelta(days=1)).isoformat(),
        },
    )
    return {
        str(path): {"clicks": int(figs[0] or 0), "impressions": int(figs[1] or 0)}
        for path, figs in (answer or {}).items()
    }

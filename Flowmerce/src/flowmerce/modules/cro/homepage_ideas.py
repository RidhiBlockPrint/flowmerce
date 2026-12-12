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
twice overwrites it, so a repeat after a restart is safe. Phase 2 adds Claude's ideas to the same
row; nothing here calls Claude.

The page (GET /api/cro/homepage-ideas) reads the two tables once each and the brand list from the
app's settings: no outside call when it opens.

Error strategy: nothing fails loudly; no save, money or stock depends on it. Falls back quietly
(logged): the switch off or the tables missing (the page says so in Updates), a site not read (its
column says why), GA4 not read (the figures say so and are tried again), Clarity rows not read
(left out with a note). Saving a brand list that is not valid is refused with a 400.
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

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
    homepage_attention,
    homepage_offers,
    homepage_read,
    homepage_signals,
)
from .config import STORE_BRAND, competitors_on, cro_client, is_new_db, store_for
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
_state: dict[str, dict[str, Any]] = {}  # store -> {"done": week_start} or {"wait_until": time}
_lock = threading.Lock()


def switched_on() -> bool:
    """CRO_HOMEPAGE_READ=true: the weekly read runs (off by default; switched on locally first)."""
    return (os.environ.get("CRO_HOMEPAGE_READ") or "").strip().lower() in ("true", "1", "yes")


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
    stored_rows = c.select(
        READ_TABLE,
        [
            ("select", "site,status"),
            ("store_id", f"eq.{owner['store_id']}"),
            ("week_start", f"eq.{week.isoformat()}"),
        ],
        limit=50,
    ).rows
    stored = {str(r["site"]): str(r["status"]) for r in stored_rows}
    out: dict[str, Any] = {"state": "ok", "week": week.isoformat(), "sites": {}}
    # The offers column comes with new-database-sql/cro_offers.sql; until it is run, reads are
    # saved without it, as before.
    with_offers = homepage_offers.column_ready(c, owner["store_id"])
    for site in sites_due(listed, stored):
        got = read(site)
        extra = (
            {"offers": homepage_offers.offers(got.sections) if got.status == "read" else None}
            if with_offers
            else {}
        )
        c.upsert(
            READ_TABLE,
            [
                {
                    **owner,
                    "week_start": week.isoformat(),
                    "site": site,
                    "is_ours": site == ours,
                    "url": got.url[:500],
                    "status": got.status,
                    "message": got.message[:500],
                    # only our own homepage keeps its links ("Where our homepage visitors go")
                    "sections": (
                        got.sections
                        if site == ours
                        else homepage_read.without_links(got.sections)
                    ),
                    "read_at": datetime.now(UTC).isoformat(),
                    **extra,
                }
            ],
            "store_id,week_start,site",
        )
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
        c.upsert(
            IDEA_TABLE,
            [
                {
                    **owner,
                    "week_start": week.isoformat(),
                    "figures": figures,
                    "made_at": datetime.now(UTC).isoformat(),
                }
            ],
            "store_id,week_start",
        )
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
        if local_now < datetime.combine(week, datetime.min.time(), local_now.tzinfo) + READ_FROM:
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


def for_tab(brand: str) -> dict[str, Any]:
    """The Homepage ideas view: each site's newest sections with what changed and its signals,
    the "They do it, we don't" count (`gaps`), our homepage's figures, which of our homepage's
    parts send visitors onwards (`attention`), the watched list and `notes` for the Updates
    drawer. Never raises."""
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
        store_id = data.store_row(store, c)["id"]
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
                ("select", "week_start,figures"),
                ("store_id", f"eq.{store_id}"),
                ("order", "week_start.desc"),
            ],
            limit=1,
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
    # "Where our homepage visitors go": our newest good read's links against GA4's next pages
    good = next((r for r in by_site.get(ours, []) if r.get("status") == "read"), None)
    ga4 = (out["figures"] or {}).get("ga4") or {}
    out["attention"] = {
        **homepage_attention.onward(good.get("sections") if good else None, ga4.get("next"), ours),
        "clarity": attention.project_links(brand),
        "home": clarity.web_address(b) if b else "",
    }
    out["notes"] = notes(out["switched_on"], bool(rows), out["figures"], len(watch["sites"]))
    if watch["sites"] and rows and not out["gaps"]["read"]:
        out["notes"]["gaps"] = (
            "No watched brand's homepage has been read yet (not read, refused or failed), so "
            "\u201cThey do it, we don't\u201d has nothing to compare."
        )
    return out

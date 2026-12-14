"""CRO > Customer interest (owner, 14 Dec 2026: "pata lage customer ka interest kisme hai";
docs/plans/cro-customer-interest.md): what shoppers look at, want, buy and search for, grouped by
category, tablecloth shape, edge, colour and print, the last four whole weeks against the four
before.

Once a week per store, behind CRO_INTEREST_READ (off by default), the CRO round (scheduler.py) reads
each whole week (Monday to Sunday, the store's own time) from READ_FROM after it ended (Thursday
noon, so Search Console has Sunday), and saves ONE row per store and week in
flowmerce.cro_interest_week:
* `products`: per Shopify product id, its title and category words, GA4's product views and
  add-to-carts (visitors in the United States only, as the rest of CRO: GA4 keeps bot visits from
  elsewhere) and the units and sales of that week's orders (the CRO order copy, every country, so a
  group sold abroad looks a little better than it is; sales are the lines' own prices before
  discounts and refunds; orders cancelled by the time of the read left out; no customer details).
  GA4's item id is shopify_<country>_<product id>_<variant id>, so products are matched by id,
  never by title;
* `site_search`: what was typed in our store's search box (GA4's view_search_results, US visitors);
* `google`: the Google searches that showed our store (Search Console, final figures, every
  country).
The first read goes BACK_WEEKS weeks back, so the page can compare at once; a week whose GA4 or
Search Console part failed is read again RETRY_AFTER later. Saving a week twice overwrites its row,
so a repeat is safe; a retry reads only the failed part and leaves the rest as it was, and stops
at the first week that fails again. Rows older than KEEP_DAYS are removed. Cost (measured 14 Dec
2026 on Ridhi): about 4 GA4 calls and 1 Search Console call per week, rows of about 70-90 KB;
the orders come from the snapshot the CRO round already keeps.

The page (GET /api/cro/interest) reads the newest WEEKS_SHOWN rows once: no outside call when it
opens. It compares SHARES (a group's part of all views, and of all units sold), not counts, so a
store-wide rise such as Black Friday does not make every group look like it is rising. A group is
judged only with MIN_VIEWS views in the last four weeks. Its rate is units sold per 1,000 views,
against the store's own rate:
* push:  its share of views or of units sold rose by RISE or more, and it sells at least as well as
  the store;
* easy:  it sells GOOD times the store's rate or better, yet gets less than an even share of the
  views;
* fix:   it gets at least FIX_SHARE of all views but sells POOR times the store's rate or worse;
* fading (a table tag only): its share of units sold fell by RISE or more, and its share of views
  fell too.
"Searched for, we don't sell": site searches (SEARCH_MIN or more in four weeks) and Google searches
(GOOGLE_MIN or more showings) whose words are in none of our product titles
(interest_words.in_catalogue).

Error strategy: nothing here fails loudly; no save, money or stock depends on it. Falls back quietly
(logged): the switch off (the page says so), the table missing (the page says which SQL to run), GA4
or Search Console not read (that part of the week is empty, its state says why, it is tried again),
fewer than eight weeks stored (the cards wait and the page says how many weeks it has). `run_if_due`
and `round_if_due` never raise; `for_tab` never raises.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..seo.config import config
from ..seo.integrations import google
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseClient, SupabaseError
from . import behaviour, data, interest_words
from .config import STORE_BRAND, cro_client, is_new_db, store_for, switch_on
from .products import product_id_of

log = logging.getLogger(__name__)

TABLE = "cro_interest_week"
SWITCH = "CRO_INTEREST_READ"
HALF = 4  # weeks in each side of the comparison
WEEKS_SHOWN = 2 * HALF
BACK_WEEKS = WEEKS_SHOWN  # weeks the first read goes back
READ_FROM = timedelta(days=3, hours=12)  # after the week's end: Thursday noon, store time
RETRY_AFTER = timedelta(hours=6)
KEEP_DAYS = 400
GA4_PAGE = 10000
SEARCH_ROWS = 2000
GSC_ROWS = 25000  # Search Console's most per request; a week has a few hundred
GA4_COUNTRY = behaviour.GA4_COUNTRY
OK_STATES = ("ok", "not_configured")  # a part in one of these is complete
PARTS = ("ga4", "gsc")

MIN_VIEWS = 200  # views in the last four weeks before a group is judged
RISE = 0.20  # a share up (or down) by a fifth
GOOD = 1.3  # x the store's units per 1,000 views
POOR = 0.6
FIX_SHARE = 0.0025  # of all views (a quarter of one per cent), besides MIN_VIEWS
SEARCH_MIN = 15  # site searches in four weeks
GOOGLE_MIN = 50  # Google showings in four weeks
CARD_ITEMS = 6

_state: dict[str, dict[str, Any]] = {}  # store -> {"done": week} or {"wait_until": local time}
_lock = threading.Lock()


def switched_on() -> bool:
    """CRO_INTEREST_READ=on (or true, 1, yes): the weekly read runs. Off by default."""
    return switch_on(SWITCH)


# ----------------------------------------------------------------------------- pure: weeks
def week_start(day: date) -> date:
    """The Monday of `day`'s week (pure)."""
    return day - timedelta(days=day.weekday())


def last_whole_week(local_now: datetime) -> date:
    """The Monday of the newest whole week that may be read at `local_now` (store time): the week
    before this one once READ_FROM has passed since it ended, else the one before that (pure)."""
    this = week_start(local_now.date())
    ended = datetime.combine(this, datetime.min.time(), local_now.tzinfo)
    return this - timedelta(days=7) if local_now >= ended + READ_FROM else this - timedelta(days=14)


def weeks_due(
    newest: date, stored: dict[str, dict[str, str]], configured: dict[str, bool]
) -> list[tuple[date, tuple[str, ...]]]:
    """The weeks to read and which parts of each, oldest first: of the BACK_WEEKS whole weeks up
    to `newest`, every part of a week with no row yet; otherwise each part (PARTS) that failed, or
    that was not set up then but is now (`configured`; another copy of the app may have saved the
    week without Google) (`stored`: week -> its states) (pure)."""
    out: list[tuple[date, tuple[str, ...]]] = []
    for i in range(BACK_WEEKS - 1, -1, -1):
        w = newest - timedelta(days=7 * i)
        st = stored.get(w.isoformat())
        if st is None:
            out.append((w, PARTS))
            continue
        parts = tuple(
            p
            for p in PARTS
            if st.get(p) != "ok" and not (st.get(p) == "not_configured" and not configured[p])
        )
        if parts:
            out.append((w, parts))
    return out


# ----------------------------------------------------------------------------- pure: reading
def _dates(week: date) -> list[dict[str, str]]:
    return [{"startDate": week.isoformat(), "endDate": (week + timedelta(days=6)).isoformat()}]


def _us() -> dict[str, Any]:
    return {"filter": {"fieldName": "country", "stringFilter": {"value": GA4_COUNTRY}}}


def items_body(week: date, offset: int) -> dict[str, Any]:
    """GA4: product views and add-to-carts per item for one week, US visitors (pure)."""
    return {
        "dateRanges": _dates(week),
        "dimensions": [{"name": "itemId"}, {"name": "itemName"}, {"name": "itemCategory"}],
        "metrics": [{"name": "itemsViewed"}, {"name": "itemsAddedToCart"}],
        "dimensionFilter": _us(),
        "limit": GA4_PAGE,
        "offset": offset,
    }


def search_body(week: date) -> dict[str, Any]:
    """GA4: what US visitors typed in the store's search box in one week (pure)."""
    return {
        "dateRanges": _dates(week),
        "dimensions": [{"name": "searchTerm"}],
        "metrics": [{"name": "eventCount"}],
        "dimensionFilter": {
            "andGroup": {
                "expressions": [
                    _us(),
                    {
                        "filter": {
                            "fieldName": "eventName",
                            "stringFilter": {"value": "view_search_results"},
                        }
                    },
                ]
            }
        },
        "orderBys": [{"metric": {"metricName": "eventCount"}, "desc": True}],
        "limit": SEARCH_ROWS,
    }


def gsc_body(week: date) -> dict[str, Any]:
    """Search Console: the Google searches that showed the store in one week, final figures
    (pure)."""
    end = week + timedelta(days=6)
    return {
        "startDate": week.isoformat(),
        "endDate": end.isoformat(),
        "dimensions": ["query"],
        "dataState": "final",
        "rowLimit": GSC_ROWS,
    }


def _num(v: Any) -> float:
    try:
        return float(v or 0)
    except TypeError, ValueError:
        return 0.0


def add_items(answer: dict[str, Any], into: dict[str, dict[str, Any]]) -> tuple[int, int]:
    """Add one GA4 items page to `into` (product id -> {t, k, v, c}); returns (rows read, views
    without a Shopify product id). A product's variants are added together; its title is the first
    one seen."""
    unmatched = 0
    rows = answer.get("rows") or []
    for r in rows:
        dims = [str(d.get("value") or "") for d in r.get("dimensionValues") or []] + ["", "", ""]
        mets = [_num(m.get("value")) for m in r.get("metricValues") or []] + [0.0, 0.0]
        pid = product_id_of(dims[0])
        if pid is None:
            unmatched += int(mets[0])
            continue
        p = into.setdefault(str(pid), {"t": "", "k": "", "v": 0, "c": 0})
        if not p["t"] and dims[1] not in ("", "(not set)"):
            p["t"] = dims[1][:200]
        if not p["k"] and dims[2] not in ("", "(not set)"):
            p["k"] = dims[2][:80]
        p["v"] += int(mets[0])
        p["c"] += int(mets[1])
    return len(rows), unmatched


def terms(answer: dict[str, Any], key: str) -> dict[str, int]:
    """GA4 search terms ({term: searches}) or Search Console queries ({query: showings}); spellings
    that differ only in case or spaces are added together (pure)."""
    out: dict[str, int] = {}
    for r in answer.get("rows") or []:
        if key == "gsc":
            term, n = str((r.get("keys") or [""])[0]), _num(r.get("impressions"))
        else:
            term = str((r.get("dimensionValues") or [{}])[0].get("value") or "")
            n = _num((r.get("metricValues") or [{}])[0].get("value"))
        t = " ".join(term.lower().split())[:120]
        if t and t != "(not set)" and n > 0:
            out[t] = out.get(t, 0) + int(n)
    return out


def add_orders(
    snap: data.Snapshot, week: date, zone: ZoneInfo, into: dict[str, dict[str, Any]]
) -> tuple[int, str]:
    """Add one week's order lines (the store's time `zone`; orders cancelled by the time of the
    read left out) to `into` (product id -> {t, k, u, n}); `n` is sales before discounts and
    refunds in cents (the line's own price x quantity), rounded once per line. Returns (orders
    counted, currency)."""
    start = datetime.combine(week, datetime.min.time(), zone)
    end = start + timedelta(days=7)
    cancelled = {o.id for o in snap.orders if o.cancelled_at is not None}
    currency = next((o.currency for o in snap.orders), "USD")
    orders: set[int] = set()
    for ln in snap.lines:
        if ln.product_id is None or ln.order_id in cancelled or not start <= ln.placed_at < end:
            continue
        p = into.setdefault(str(ln.product_id), {"t": "", "k": "", "v": 0, "c": 0})
        if not p["t"]:
            p["t"] = ln.title[:200]
        if not p["k"]:
            p["k"] = ln.product_type[:80]
        p["u"] = p.get("u", 0) + ln.quantity
        p["n"] = p.get("n", 0) + round(ln.quantity * ln.unit_price * 100)
        orders.add(ln.order_id)
    return len(orders), currency


# ----------------------------------------------------------------------------- reading
def _google_state(e: Exception) -> str:
    return str(getattr(e, "state", "error"))


def configured(store: str) -> dict[str, bool]:
    """Whether GA4 and Search Console are set up for the store's brand."""
    brand = config.brands[STORE_BRAND[store]]
    return {"ga4": google.ga4_configured(brand), "gsc": google.gsc_configured(brand)}


def read_week(
    store: str,
    week: date,
    snap: data.Snapshot,
    zone: ZoneInfo,
    hooks: google.Hooks,
    parts: tuple[str, ...] = PARTS,
) -> dict[str, Any]:
    """One store's week, only the `parts` asked for: "ga4" is the products (GA4 views and
    add-to-carts with the week's orders) and the site search, "gsc" the Google searches. The row
    holds only those parts' columns, so saving it leaves a part read earlier as it was. Never
    raises for a Google failure: that part is left empty with its state."""
    brand = config.brands[STORE_BRAND[store]]
    row: dict[str, Any] = {}
    states: dict[str, str] = {}
    if "ga4" in parts:
        row.update(_read_ga4(store, brand, week, snap, zone, hooks, states))
    if "gsc" in parts:
        row["google"] = {}
        states["gsc"] = "not_configured"
        if google.gsc_configured(brand):
            try:
                answer = google.gsc_search_analytics(brand, gsc_body(week), hooks)
                row["google"] = terms(answer, "gsc")
                states["gsc"] = "ok"
            except (google.GoogleApiError, HttpError, RuntimeError) as e:
                log.warning(
                    "CRO interest: Search Console for %s, week %s, not read: %s",
                    store,
                    week,
                    getattr(e, "message", e),
                )
                states["gsc"] = _google_state(e)
    row["states"] = states
    return row


def _read_ga4(
    store: str,
    brand: Any,
    week: date,
    snap: data.Snapshot,
    zone: ZoneInfo,
    hooks: google.Hooks,
    states: dict[str, str],
) -> dict[str, Any]:
    """The "ga4" part: GA4's products (every page) and site search, with the week's orders."""
    products: dict[str, dict[str, Any]] = {}
    row: dict[str, Any] = {"site_search": {}, "unmatched_views": 0}
    states["ga4"] = "not_configured"
    if google.ga4_configured(brand):
        try:
            offset = 0
            while True:
                answer = google.ga4_run_report(brand, items_body(week, offset), hooks)
                got, unmatched = add_items(answer, products)
                row["unmatched_views"] += unmatched
                offset += got
                if got < GA4_PAGE or offset >= int(_num(answer.get("rowCount"))):
                    break
            row["site_search"] = terms(
                google.ga4_run_report(brand, search_body(week), hooks), "ga4"
            )
            states["ga4"] = "ok"
        except (google.GoogleApiError, HttpError, RuntimeError) as e:
            log.warning(
                "CRO interest: GA4 for %s, week %s, not read: %s",
                store,
                week,
                getattr(e, "message", e),
            )
            products = {}
            row["unmatched_views"] = 0
            states["ga4"] = _google_state(e)
    orders, currency = add_orders(snap, week, zone, products)
    row.update(products=products, orders=orders, currency=currency)
    return row


def stored_states(c: SupabaseClient, store_id: str, since: date) -> dict[str, dict[str, str]]:
    """Week -> its stored part states, for the weeks since `since`. Raises SupabaseError."""
    rows = c.select(
        TABLE,
        [
            ("select", "week_start,states"),
            ("store_id", f"eq.{store_id}"),
            ("week_start", f"gte.{since.isoformat()}"),
        ],
        limit=BACK_WEEKS + 2,
    ).rows
    return {str(r["week_start"]): dict(r.get("states") or {}) for r in rows}


def read_due(store: str, local_now: datetime, conn: behaviour.Connections) -> dict[str, Any]:
    """Read and save each due week for one store (`conn.db` set), oldest first, each saved before
    the next, then remove rows past KEEP_DAYS. Raises SupabaseError; `complete` says whether
    anything is left to try again."""
    c = conn.db or cro_client()
    owner = behaviour.owner_ids(store, c)
    newest = last_whole_week(local_now)
    out: dict[str, Any] = {"state": "ok", "weeks": {}, "complete": True}
    oldest = newest - timedelta(days=7 * (BACK_WEEKS - 1))
    stored = stored_states(c, owner["store_id"], oldest)
    due = weeks_due(newest, stored, configured(store))
    if not due:
        return out
    zone = store_zone(store)
    snap = data.snapshot_since(
        store, datetime.combine(due[0][0], datetime.min.time(), zone).astimezone(UTC)
    )
    hooks = google.Hooks(conn.google_transport, conn.sleep)
    for week, parts in due:
        row = read_week(store, week, snap, zone, hooks, parts)
        failed = any(st not in OK_STATES for st in row["states"].values())
        row["states"] = {**stored.get(week.isoformat(), {}), **row["states"]}
        c.upsert(
            TABLE,
            [
                {
                    **owner,
                    "week_start": week.isoformat(),
                    **row,
                    "read_at": datetime.now(UTC).isoformat(),
                }
            ],
            "store_id,week_start",
        )
        out["weeks"][week.isoformat()] = row["states"]
        if failed:
            # Google is failing (quota, refused, no answer): the other weeks wait for the retry,
            # so a hung Google never holds up the CRO round for every week in turn
            out["complete"] = False
            break
    c.delete_returning(
        TABLE,
        [
            ("store_id", f"eq.{owner['store_id']}"),
            ("week_start", f"lt.{(newest - timedelta(days=KEEP_DAYS)).isoformat()}"),
            ("select", "week_start"),
        ],
    )
    return out


def store_zone(store: str) -> ZoneInfo:
    """The store's own time zone from the database. Raises (SupabaseError, KeyError, IndexError,
    ZoneInfoNotFoundError) rather than falling back to UTC, which would read every week five hours
    off and save it as complete."""
    return ZoneInfo(data.db_timezone(store))


def run_if_due(
    store: str, local_now: datetime, conn: behaviour.Connections | None = None
) -> dict[str, Any]:
    """The store's weekly read when due: once per newest whole week, again only for the next one;
    after a failure or a part left to retry, RETRY_AFTER later. Never raises."""
    if not switched_on():
        return {"state": "off"}
    newest = last_whole_week(local_now)
    with _lock:
        st = _state.get(store, {})
        if st.get("done") == newest or (st.get("wait_until") and local_now < st["wait_until"]):
            return {"state": "not_due"}
    conn = conn or behaviour.Connections()
    try:
        c = conn.db or cro_client()
        if not is_new_db(c):
            return {"state": "old_database"}
        out = read_due(store, local_now, replace(conn, db=c))
    except SupabaseError as e:
        log.warning("CRO interest read for %s failed: %s", store, e.message)
        out = {"state": "failed", "error": e.message[:300], "complete": False}
    except Exception as e:  # noqa: BLE001 - the CRO round must go on
        log.exception("CRO interest read for %s crashed", store)
        out = {"state": "failed", "error": str(e)[:300], "complete": False}
    with _lock:
        _state[store] = (
            {"done": newest} if out.get("complete") else {"wait_until": local_now + RETRY_AFTER}
        )
    return out


def round_if_due(now: datetime | None = None) -> dict[str, Any]:
    """Each store's weekly read when due, one after the other (the CRO round calls this). Never
    raises."""
    if not switched_on():
        return {"state": "off"}
    out: dict[str, Any] = {}
    for store in STORE_BRAND:
        try:
            local_now = (now or datetime.now(UTC)).astimezone(store_zone(store))
        except (SupabaseError, KeyError, IndexError, ValueError, ZoneInfoNotFoundError) as e:
            log.warning("CRO interest: no time zone for %s, read skipped: %s", store, e)
            out[store] = {"state": "failed", "error": str(e)[:300]}
            continue
        out[store] = run_if_due(store, local_now)
    return out


# ----------------------------------------------------------------------------- pure: the page
def _blank() -> dict[str, float]:
    return {"v": 0.0, "c": 0.0, "u": 0.0, "n": 0.0}


def _add(acc: dict[str, float], p: dict[str, Any]) -> None:
    for k in ("v", "c", "u", "n"):
        acc[k] += _num(p.get(k))


def tally(
    weeks: Iterable[dict[str, Any]],
) -> tuple[dict[str, dict[str, dict[str, float]]], dict[str, float], float]:
    """Views, add-to-carts, units and sales cents per dimension and group over `weeks`' products,
    the store's totals, and the views the print rules could place (pure)."""
    groups: dict[str, dict[str, dict[str, float]]] = {
        key: {} for key, _l, _r in interest_words.DIMENSIONS
    }
    total = _blank()
    print_views = 0.0
    for w in weeks:
        for p in (w.get("products") or {}).values():
            _add(total, p)
            text = f"{p.get('t') or ''} {p.get('k') or ''}"
            for key, hits in interest_words.placed(text):
                if key == "print" and hits:
                    print_views += _num(p.get("v"))
                for g in hits:
                    _add(groups[key].setdefault(g, _blank()), p)
    return groups, total, print_views


def dimension_views(weeks: Iterable[dict[str, Any]]) -> dict[str, float]:
    """Per dimension, the views of the products it places in at least one group (pure): a product
    in two colours counts once."""
    out = {key: 0.0 for key, _l, _r in interest_words.DIMENSIONS}
    for w in weeks:
        for p in (w.get("products") or {}).values():
            for key, hits in interest_words.placed(f"{p.get('t') or ''} {p.get('k') or ''}"):
                if hits:
                    out[key] += _num(p.get("v"))
    return out


def _share(x: float, tot: float) -> float | None:
    return x / tot if tot > 0 else None


def judge(
    g_r: dict[str, float],
    g_b: dict[str, float],
    tot_r: dict[str, float],
    tot_b: dict[str, float],
    groups_in_dimension: int,
    dimension_views: float,
) -> str | None:
    """A group's tag: push, easy, fix, fading or None (pure); None too below MIN_VIEWS. "Less
    than an even share" for easy is measured within the dimension (`dimension_views`: the views of
    products the dimension places, as shape counts only tablecloths), the rest against the store."""
    if g_r["v"] < MIN_VIEWS or tot_r["v"] <= 0 or tot_r["u"] <= 0:
        return None
    rate, store_rate = g_r["u"] / g_r["v"], tot_r["u"] / tot_r["v"]
    vs_r, vs_b = g_r["v"] / tot_r["v"], _share(g_b["v"], tot_b["v"])
    us_r, us_b = g_r["u"] / tot_r["u"], _share(g_b["u"], tot_b["u"])
    views_up = vs_b is not None and vs_r >= vs_b * (1 + RISE)  # from nothing counts as up
    units_up = us_b is not None and g_r["u"] > 0 and (us_b == 0 or us_r >= us_b * (1 + RISE))
    if (views_up or units_up) and rate >= store_rate:
        return "push"
    if rate <= store_rate * POOR and vs_r >= FIX_SHARE:
        return "fix"
    in_dim = g_r["v"] / dimension_views if dimension_views > 0 else 1.0
    if rate >= store_rate * GOOD and groups_in_dimension > 0 and in_dim < 1 / groups_in_dimension:
        return "easy"
    if us_b and vs_b is not None and us_r <= us_b * (1 - RISE) and vs_r < vs_b:
        return "fading"
    return None


def group_rows(
    recent: dict[str, dict[str, float]],
    before: dict[str, dict[str, float]],
    tot_r: dict[str, float],
    tot_b: dict[str, float],
    dimension_views: float,
) -> list[dict[str, Any]]:
    """One dimension's table, most viewed first, each row with its figures and tag (pure). A
    group seen only before is listed too, with nothing now."""
    judged = sum(1 for g in recent.values() if g["v"] >= MIN_VIEWS)
    rows = []
    for name in sorted(set(recent) | set(before)):
        g = recent.get(name, _blank())
        b = before.get(name, _blank())
        rows.append(
            {
                "name": name,
                "views": int(g["v"]),
                "views_before": int(b["v"]),
                "share": _share(g["v"], tot_r["v"]),
                "share_before": _share(b["v"], tot_b["v"]),
                "carts": int(g["c"]),
                "units": int(g["u"]),
                "units_before": int(b["u"]),
                "unit_share": _share(g["u"], tot_r["u"]),
                "unit_share_before": _share(b["u"], tot_b["u"]),
                "net_cents": int(g["n"]),
                "per_1000": round(1000 * g["u"] / g["v"], 1) if g["v"] > 0 else None,
                "tag": judge(g, b, tot_r, tot_b, judged, dimension_views),
            }
        )
    return sorted(rows, key=lambda r: (-r["views"], r["name"]))


def gaps(
    recent_weeks: list[dict[str, Any]], all_weeks: list[dict[str, Any]], brand: str
) -> list[dict[str, Any]]:
    """Searches whose words are in none of our product titles (`all_weeks`' products), over
    `recent_weeks`, most searched first: {words, site, google, example} (pure)."""
    vocab = interest_words.vocabulary(
        str(p.get("t") or "") for w in all_weeks for p in (w.get("products") or {}).values()
    )
    found: dict[tuple[str, ...], dict[str, Any]] = {}
    for w in recent_weeks:
        for source in ("site_search", "google"):
            for term, n in (w.get(source) or {}).items():
                words = interest_words.search_words(term, brand)
                if words is None:
                    continue
                key = tuple(sorted(words))
                g = found.setdefault(
                    key, {"words": " ".join(words), "site": 0, "google": 0, "examples": {}}
                )
                g["site" if source == "site_search" else "google"] += int(n)
                g["examples"][term] = g["examples"].get(term, 0) + int(n)
    out = []
    for g in found.values():
        # the words in the shopper's own order, so "table cloth" is matched as "tablecloth"
        wanted = g["site"] >= SEARCH_MIN or g["google"] >= GOOGLE_MIN
        if wanted and not interest_words.in_catalogue(g["words"].split(), vocab):
            example = max(g["examples"].items(), key=lambda kv: (kv[1], kv[0]))[0]
            out.append(
                {"words": g["words"], "site": g["site"], "google": g["google"], "example": example}
            )
    return sorted(out, key=lambda g: (-(g["site"] * 10 + g["google"]), g["words"]))[:CARD_ITEMS]


def _usable(week: dict[str, Any] | None) -> bool:
    """Whether a stored week can be compared: GA4 read, with product views (pure)."""
    if week is None or (week.get("states") or {}).get("ga4") != "ok":
        return False
    return any(_num(p.get("v")) > 0 for p in (week.get("products") or {}).values())


def summary(rows: list[dict[str, Any]], brand: str) -> dict[str, Any]:
    """The page's answer from the stored weeks (any order): the comparison's weeks, totals, the five
    tables, the four cards and how much the print rules could place (pure)."""
    by_week = {str(r["week_start"]): r for r in rows}
    out: dict[str, Any] = {
        "weeks_stored": len(by_week),
        "weeks_usable": 0,
        "weeks_needed": WEEKS_SHOWN,
        "complete": False,
        "recent": None,
        "before": None,
        "totals": None,
        "dimensions": [],
        "cards": {"push": [], "easy": [], "fix": [], "gaps": []},
        "print_known": None,
        "currency": "USD",
        "states": None,
    }
    if not by_week:
        return out
    newest = max(date.fromisoformat(w) for w in by_week)
    recent_days = [newest - timedelta(days=7 * i) for i in range(HALF - 1, -1, -1)]
    before_days = [d - timedelta(days=7 * HALF) for d in recent_days]
    # only weeks GA4 gave product views for: a week GA4 failed, or had nothing for (Cotton Print
    # Club's product views start in mid-November 2026), would set one week's sales against no views
    recent = [by_week[d.isoformat()] for d in recent_days if _usable(by_week.get(d.isoformat()))]
    before = [by_week[d.isoformat()] for d in before_days if _usable(by_week.get(d.isoformat()))]
    out["weeks_usable"] = len(recent) + len(before)
    newest_row = by_week[newest.isoformat()]
    out["currency"] = str(newest_row.get("currency") or "USD")
    out["states"] = newest_row.get("states") or {}
    out["recent"] = {
        "from": recent_days[0].isoformat(),
        "to": (newest + timedelta(days=6)).isoformat(),
        "weeks": len(recent),
    }
    out["before"] = {
        "from": before_days[0].isoformat(),
        "to": (before_days[-1] + timedelta(days=6)).isoformat(),
        "weeks": len(before),
    }
    out["complete"] = len(recent) == HALF and len(before) == HALF
    g_r, t_r, print_views = tally(recent)
    placed_views = dimension_views(recent)
    g_b, t_b, _ = tally(before)
    out["totals"] = {
        "views": int(t_r["v"]),
        "views_before": int(t_b["v"]),
        "carts": int(t_r["c"]),
        "units": int(t_r["u"]),
        "units_before": int(t_b["u"]),
        "net_cents": int(t_r["n"]),
        "per_1000": round(1000 * t_r["u"] / t_r["v"], 1) if t_r["v"] > 0 else None,
    }
    out["print_known"] = _share(print_views, t_r["v"])
    store_rate = t_r["u"] / t_r["v"] if t_r["v"] > 0 else 0.0
    for key, label, _rules in interest_words.DIMENSIONS:
        table = group_rows(g_r[key], g_b[key], t_r, t_b, placed_views[key])
        if not out["complete"]:
            for r in table:
                r["tag"] = None  # no verdicts on a half-read comparison
        out["dimensions"].append({"key": key, "label": label, "rows": table})
        for r in table:
            if r["tag"] in ("push", "easy", "fix"):
                out["cards"][r["tag"]].append({**r, "dimension": label})
    order = {
        "push": lambda r: -r["net_cents"],
        "easy": lambda r: -(r["per_1000"] or 0),
        # the units it would have sold at the store's rate, minus what it sold: most at stake first
        "fix": lambda r: -(r["views"] * store_rate - r["units"]),
    }
    for tag, key_fn in order.items():
        out["cards"][tag] = sorted(out["cards"][tag], key=key_fn)[:CARD_ITEMS]
    if out["complete"]:
        out["cards"]["gaps"] = gaps(recent, recent + before, brand)
    return out


def notes(
    switched: bool, stored: int, complete: bool, states: dict[str, str] | None, usable: int = 0
) -> dict[str, str]:
    """What the page's Updates drawer says (pure)."""
    out: dict[str, str] = {}
    if not switched:
        out["switch"] = (
            "Customer interest is read once a week only with CRO_INTEREST_READ=on in the "
            "server's settings." + (" The weeks already read are shown." if stored else "")
        )
    if stored and not complete:
        out["weeks"] = (
            f"{stored} of {WEEKS_SHOWN} weeks are read. The cards need four whole weeks and the "
            "four before them."
            if stored < WEEKS_SHOWN
            else f"GA4 has product views for {usable} of the {WEEKS_SHOWN} weeks (it was not read, "
            "or had none, for the others), so the cards wait until eight weeks have them. The "
            "figures are from the weeks that have them."
        )
    for part, name in (("ga4", "GA4"), ("gsc", "Search Console")):
        st = (states or {}).get(part)
        if st and st not in OK_STATES:
            out[part] = (
                f"{name} was not read for the newest week ({st}); it is tried again in a few hours."
            )
        elif st == "not_configured":
            out[part] = f"{name} is not set up for this store, so its part is empty."
    return out


def for_tab(brand: str) -> dict[str, Any]:
    """The Customer interest view: the stored weeks summed up (summary) with the switch and notes.
    Never raises."""
    out: dict[str, Any] = {
        "brand": brand,
        "switched_on": switched_on(),
        **summary([], brand),
        "notes": {},
    }
    try:
        store = store_for(brand)
        c = cro_client()
        if not is_new_db(c):
            out["notes"]["switch"] = "Customer interest needs the new database."
            return out
        store_id = data.store_row(store, c)["id"]
        rows = c.select(
            TABLE,
            [
                ("select", "week_start,products,site_search,google,orders,currency,states"),
                ("store_id", f"eq.{store_id}"),
                ("order", "week_start.desc"),
            ],
            limit=WEEKS_SHOWN,
        ).rows
    except (SupabaseError, ValueError) as e:
        message = getattr(e, "message", str(e))
        log.warning("CRO interest for %s not read: %s", brand, message)
        why = (
            "run new-database-sql/cro_interest.sql in Supabase"
            if getattr(e, "state", "") == "schema_missing"
            else message[:200]
        )
        out["notes"]["switch"] = f"Customer interest could not be read: {why}."
        return out
    out.update(summary(rows, brand))
    out["notes"] = notes(
        out["switched_on"], out["weeks_stored"], out["complete"], out["states"], out["weeks_usable"]
    )
    return out

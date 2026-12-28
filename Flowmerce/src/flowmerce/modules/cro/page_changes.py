"""CRO > Page clicks, phase 2: "Did the fix work?" (owner, 16 Dec 2026;
docs/plans/cro-page-clicks.md).

The team marks a page they changed ("We changed this page" on Page clicks). The mark is one line
of the CRO change log (POST /api/cro/change-log with a `page`) that starts with the page in square
brackets, "[/collections/all] Sorted by best selling" (owner's choice, 16 Dec 2026: no new column,
no SQL). `tagged` writes that line, `page_of` reads it back.

For each page changed in the last LOOK_BACK_DAYS days (the newest MAX_CHANGES), GA4 is read day by
day, US visitors, from BEFORE_DAYS days before the change day to the last day GA4 has finished:
* a product page: its views and the Add to cart clicks made on it;
* a listing page (a collection, the homepage, search, our own page): its views and the product
  pages opened from it.
The change day itself is left out (half of it is before the change). The same is read for the whole
shop (all product pages; all collections), as the yardstick for the season: in December everything
moves, so a page is only "better" when it moved more than the shop did. The page itself is inside
the shop's figure; it is one page of hundreds, so this hardly matters.

The verdict is strict on purpose (owner: few but accurate):
* "too_few": fewer than MIN_VIEWS views in the BEFORE_DAYS days before the change (a quiet or new
  page: there is nothing to compare with, however long we wait);
* "too_early": fewer than MIN_AFTER_DAYS days or MIN_VIEWS views since the change;
* "better": even the bottom of the page's 95% range after the change is above the top of its range
  before it, moved by the shop's own change;
* "worse": the mirror of better;
* "not_sure": everything else (the ranges touch).
Product pages use the Wilson range of a share; listing pages the Poisson range of a count per view
(page_clicks.wilson, page_clicks.count_range). A before and after is not an A/B test: an ad, a sale
or a new product in the same days also moves the page.

Week by week (GET /api/cro/page-clicks/weeks, read only when a person opens it): one page's last
WEEKS weeks, Monday to Sunday, the last one the latest full week GA4 has finished, with the shop's
own figure each week.

Both answers are kept in memory: the changes per store and set of marks for the day (one GA4 read
per marked product page, two per listing page, and up to three for the shop; a new or removed mark
reads them all again, about 2-6 s, one opening at a time per store, at most CHANGE_READS GA4
requests at once so that, with the rest of Page clicks, GA4's limit of 10 is not passed), and
the weeks per page for the day (at most KEEP_WEEKS pages). A few KB each.

Error strategy: a page that is not one page of our shop fails loudly (ValueError, a 400 that says
so) when it is saved or asked for. Everything else falls back quietly with a note and a warning in
the log: the change log not readable, GA4 not answering (that change shows "not read", and the
answer is not kept, so the next opening tries again).
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any

from ..seo.config import config
from . import data
from . import page_clicks as pc
from .clarity import web_address
from .config import STORE_BRAND, store_for
from .homepage_attention import same_page
from .products import ViewsError, _ga4_post

log = logging.getLogger(__name__)

LOOK_BACK_DAYS = 120  # changes marked in these days are followed
MAX_CHANGES = 10  # the newest ones; each costs one or two small GA4 reads
BEFORE_DAYS = 28  # days before the change day
MIN_AFTER_DAYS = 7  # a verdict needs a full week after the change
MIN_VIEWS = pc.MIN_VIEWS  # and this many views after it
WEEKS = 13  # Week by week: about a quarter
KEEP_WEEKS = 64  # pages whose weeks are kept in memory
MAX_PAGE = 300  # characters of a page address
CHANGE_READS = 2  # GA4 requests of the changes at once (the rest of Page clicks reads alongside)
TAG = re.compile(r"\[(/[^\]\s]{0,300})\]\s*")
PAGE_KINDS = ("product", *pc.LISTING_KINDS)

Counts = dict[str, dict[str, float]]  # {"YYYY-MM-DD": {"views", "hits"}}

_changes: dict[tuple[str, str, tuple[Any, ...]], list[dict[str, Any]]] = {}
_weeks: dict[tuple[str, str, str], dict[str, Any]] = {}
_lock = threading.Lock()
_store_locks: dict[str, threading.Lock] = {}


# ------------------------------------------------------------------------------- the mark
def clean_page(page: str) -> str | None:
    """One page of our shop as Page clicks names it ('/products/x', '/collections/y', '/'), or None
    for anything else (the cart, a blog, another site's address) (pure)."""
    raw = str(page or "").strip()
    if not raw or len(raw) > MAX_PAGE:
        return None
    listing = pc.listing_page(raw)
    if listing:
        return listing
    product = same_page(raw)
    return product if pc.kind_of(product) == "product" else None


def tagged(page: str, change: str) -> str:
    """The change-log line for a change to `page`: '[/collections/all] Sorted by best selling'.
    Raises ValueError when `page` is not one page of our shop (pure)."""
    clean = clean_page(page)
    if clean is None:
        raise ValueError(
            f"'{str(page)[:80]}' is not a product, collection, search or own page of the shop."
        )
    return f"[{clean}] {change.strip()}"


def page_of(line: str) -> tuple[str | None, str]:
    """(the page, the rest of the line) of a change-log line written by `tagged`; (None, line) for
    any other line (pure)."""
    text = str(line or "")
    m = TAG.match(text)
    if not m or clean_page(m.group(1)) != m.group(1):
        return None, text
    return m.group(1), text[m.end() :]


def marked(entries: Iterable[Mapping[str, Any]], today: date) -> list[dict[str, Any]]:
    """The change-log entries that name a page, from the last LOOK_BACK_DAYS days, newest first,
    MAX_CHANGES at most (pure)."""
    since = (today - timedelta(days=LOOK_BACK_DAYS)).isoformat()
    out = []
    for e in entries:
        page, words = page_of(str(e.get("change") or ""))
        day = str(e.get("entry_date") or "")[:10]
        if page and since <= day <= today.isoformat():
            out.append({"id": e.get("id"), "page": page, "change": words, "date": day})
    out.sort(key=lambda c: (c["date"], str(c["id"])), reverse=True)
    return out[:MAX_CHANGES]


# -------------------------------------------------------------------------------- the reads
def _page_path(page: str) -> str:
    """GA4 page paths of one page, RE2 (pure): a product however reached, any market."""
    if page == "/":
        return pc.MARKET + "/?"
    if pc.kind_of(page) == "product":
        return pc.MARKET + r"(/collections/[^/?#]+)?" + re.escape(page) + "/?"
    return pc.MARKET + re.escape(page) + "/?"


def _from_page(page: str, host: str) -> str:
    """GA4 page referrers of one listing page, RE2 (pure): page 2, filters and ad tags included."""
    path = "/?" if page == "/" else re.escape(page) + "/?"
    return f"https://{pc.site_pattern(host)}{pc.MARKET}{path}{pc.QUERY}"


def _daily(days: pc.Days, metrics: list[str], *filters: dict[str, Any]) -> dict[str, Any]:
    return {
        "dateRanges": [{"startDate": days[0].isoformat(), "endDate": days[1].isoformat()}],
        "dimensions": [{"name": "date"}],
        "metrics": [{"name": m} for m in metrics],
        "dimensionFilter": pc._us_and(*filters),
        "orderBys": [{"dimension": {"dimensionName": "date"}}],
    }


def reads(page: str, host: str, days: pc.Days) -> dict[str, dict[str, Any]]:
    """The GA4 bodies, day by day, for one page: 'page' (views, and Add to cart clicks for a product
    page) and, for a listing page, 'opens' (product pages opened from it) (pure)."""
    path = pc._match("pagePath", "FULL_REGEXP", _page_path(page))
    if pc.kind_of(page) == "product":
        return {"page": _daily(days, ["screenPageViews", "addToCarts"], path)}
    to_product = pc._match("pagePath", "CONTAINS", "/products/")
    return {
        "page": _daily(days, ["screenPageViews"], path),
        "opens": _daily(
            days,
            ["screenPageViews"],
            to_product,
            pc._match("pageReferrer", "FULL_REGEXP", _from_page(page, host)),
        ),
    }


def shop_reads(host: str, days: pc.Days, kinds: set[str]) -> dict[str, dict[str, Any]]:
    """The shop's own figures, day by day, for the kinds of page asked about (pure): 'products'
    (views and Add to cart clicks of all product pages), 'collections' and 'collection_opens'."""
    to_product = pc._match("pagePath", "CONTAINS", "/products/")
    out: dict[str, dict[str, Any]] = {}
    if "product" in kinds:
        out["products"] = _daily(days, ["screenPageViews", "addToCarts"], to_product)
    if kinds - {"product"}:
        collections = pc.MARKET + r"/collections/[^/?#]+/?"
        out["collections"] = _daily(
            days, ["screenPageViews"], pc._match("pagePath", "FULL_REGEXP", collections)
        )
        from_collections = f"https://{pc.site_pattern(host)}{collections}{pc.QUERY}"
        out["collection_opens"] = _daily(
            days,
            ["screenPageViews"],
            to_product,
            pc._match("pageReferrer", "FULL_REGEXP", from_collections),
        )
    return out


def by_day(answer: Mapping[str, Any], hits: Mapping[str, Any] | None = None) -> Counts:
    """GA4 day rows as {day: {views, hits}} (pure). Hits are the second metric of `answer` (Add to
    cart clicks), or the views of `hits` (product pages opened from a listing page)."""
    out: Counts = {}
    for dims, vals in pc._rows(dict(answer)):
        day = _iso(dims[0] if dims else "")
        if day:
            acc = out.setdefault(day, {"views": 0.0, "hits": 0.0})
            acc["views"] += vals[0] if vals else 0.0
            acc["hits"] += vals[1] if len(vals) > 1 and hits is None else 0.0
    for dims, vals in pc._rows(dict(hits or {})):
        day = _iso(dims[0] if dims else "")
        if day:
            out.setdefault(day, {"views": 0.0, "hits": 0.0})["hits"] += vals[0] if vals else 0.0
    return out


def _iso(raw: str) -> str | None:
    """GA4's '20261214' as '2026-12-14'; None for anything else (pure)."""
    return f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}" if len(raw) == 8 and raw.isdigit() else None


def total(counts: Counts, first: date, last: date) -> dict[str, float]:
    """Views and hits from `first` to `last`, both included (pure)."""
    a, b = first.isoformat(), last.isoformat()
    picked = [v for d, v in counts.items() if a <= d <= b]
    return {f: sum(v[f] for v in picked) for f in ("views", "hits")}


# ------------------------------------------------------------------------------ the verdict
def judge(
    kind: str,
    before: Mapping[str, float],
    after: Mapping[str, float],
    shop_before: Mapping[str, float],
    shop_after: Mapping[str, float],
    days_after: int,
) -> dict[str, Any]:
    """Did the change work? (see the top) Rates in % of views, ranges at 95% (pure)."""
    rng = pc.wilson if kind == "product" else pc.count_range

    def side(t: Mapping[str, float]) -> dict[str, Any]:
        n, k = t["views"], t["hits"]
        lo, hi = rng(k, n)
        rate = (min(k, n) if kind == "product" else k) / n if n else None
        return {
            "views": int(n),
            "hits": int(k),
            "rate": pc._pct(rate),
            "lo": pc._pct(lo),
            "hi": pc._pct(hi),
            "_lo": lo,
            "_hi": hi,
        }

    b, a = side(before), side(after)
    sb, sa = pc._rate(_as_carts(shop_before)), pc._rate(_as_carts(shop_after))
    if kind != "product":  # a count per view: the plain ratio, it can pass 1
        sb = shop_before["hits"] / shop_before["views"] if shop_before["views"] else None
        sa = shop_after["hits"] / shop_after["views"] if shop_after["views"] else None
    season = sa / sb if sa is not None and sb else 1.0
    if b["views"] < MIN_VIEWS:
        v = "too_few"
    elif days_after < MIN_AFTER_DAYS or a["views"] < MIN_VIEWS:
        v = "too_early"
    elif a["_lo"] > b["_hi"] * season:
        v = "better"
    elif a["_hi"] < b["_lo"] * season:
        v = "worse"
    else:
        v = "not_sure"
    for s in (a, b):
        del s["_lo"], s["_hi"]
    expected = b["rate"] * season if b["rate"] is not None else None
    return {
        "verdict": v,
        "before": b,
        "after": a,
        "shop_change": round((season - 1) * 100, 1),
        "expected": round(expected, 1) if expected is not None else None,
        "days_after": days_after,
    }


def _as_carts(t: Mapping[str, float]) -> dict[str, float]:
    return {"views": t["views"], "carts": t["hits"]}


# -------------------------------------------------------------------------------- the view
def follow(
    changes: list[dict[str, Any]],
    host: str,
    last: date,
    post: pc.Post,
    titles: Mapping[str, str] | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Each marked change with its before and after (all reads at once). Returns (changes, note):
    a change whose page GA4 did not answer for has no figures and the note says so. Never raises."""
    if not changes:
        return [], None
    starts = [date.fromisoformat(c["date"]) - timedelta(days=BEFORE_DAYS) for c in changes]
    kinds = {str(pc.kind_of(c["page"])) for c in changes}
    note = None
    with ThreadPoolExecutor(max_workers=CHANGE_READS, thread_name_prefix="cro-changes") as pool:
        shop = {
            name: pool.submit(pc.read_all, post, body)
            for name, body in shop_reads(host, (min(starts), last), kinds).items()
        }
        mine = [
            {
                name: pool.submit(pc.read_all, post, body)
                for name, body in reads(c["page"], host, (start, last)).items()
            }
            for c, start in zip(changes, starts, strict=True)
        ]
        try:
            got = {name: f.result()[0] for name, f in shop.items()}
            shop_products = by_day(got["products"]) if "products" in got else {}
            shop_lists = (
                by_day(got["collections"], got["collection_opens"]) if "collections" in got else {}
            )
        except Exception as e:  # noqa: BLE001 - GA4 not answering is one explained note
            log.warning("CRO page changes: GA4 shop figures not read: %s", e)
            return [{**c, "kind": pc.kind_of(c["page"]), "figures": None} for c in changes], (
                f"GA4 did not answer just now ({str(getattr(e, 'message', e))[:200]}). "
                "Try again later."
            )
        out = []
        for c, futures in zip(changes, mine, strict=True):
            kind = str(pc.kind_of(c["page"]))
            row = {**c, "kind": kind, "title": (titles or {}).get(c["page"]), "figures": None}
            try:
                parts = {name: f.result()[0] for name, f in futures.items()}
            except Exception as e:  # noqa: BLE001 - one page not read: its line says so
                log.warning("CRO page changes: GA4 not read for %s: %s", c["page"], e)
                note = "GA4 did not answer for some changed pages just now. Try again later."
                out.append(row)
                continue
            counts = by_day(parts["page"], parts.get("opens"))
            shop_counts = shop_products if kind == "product" else shop_lists
            day = date.fromisoformat(c["date"])
            before = (day - timedelta(days=BEFORE_DAYS), day - timedelta(days=1))
            after = (day + timedelta(days=1), last)
            days_after = max(0, (last - day).days)
            row["figures"] = judge(
                kind,
                total(counts, *before),
                total(counts, *after),
                total(shop_counts, *before),
                total(shop_counts, *after),
                days_after,
            )
            row["figures"].update(
                {"before_from": before[0].isoformat(), "after_to": last.isoformat()}
            )
            out.append(row)
    return out, note


def for_view(
    store: str,
    host: str,
    w: pc.Days,
    post: Callable[[], pc.Post],
    entries: Callable[[], list[dict[str, Any]]],
    titles: Callable[[], Mapping[str, str]],
    kept: bool = True,
) -> tuple[list[dict[str, Any]], str | None]:
    """The changes part of Page clicks for the days `w`: (changes, note). `post` gives the GA4 call
    only when one is needed. Kept for the day and the set of marks (a new mark reads again at
    once). Never raises."""
    try:
        changes = marked(entries(), w[1] + timedelta(days=pc.SETTLED_DAYS))
    except Exception as e:  # noqa: BLE001 - the change log is a database read
        log.warning("CRO page changes for %s: change log not read: %s", store, e)
        return [], f"The change log could not be read ({str(getattr(e, 'message', e))[:200]})."
    key = (store, w[1].isoformat(), tuple((c["id"], c["page"], c["date"]) for c in changes))
    if not changes:
        return [], None
    with _lock:
        store_lock = _store_locks.setdefault(store, threading.Lock())
    with store_lock:  # a second opening waits for the first answer instead of reading GA4 again
        with _lock:
            hit = _changes.get(key) if kept else None
        if hit is not None:
            return hit, None
        return _read(store, host, w, post, changes, titles, key, kept)


def _read(
    store: str,
    host: str,
    w: pc.Days,
    post: Callable[[], pc.Post],
    changes: list[dict[str, Any]],
    titles: Callable[[], Mapping[str, str]],
    key: tuple[str, str, tuple[Any, ...]],
    kept: bool,
) -> tuple[list[dict[str, Any]], str | None]:
    """Read the marked changes (for_view, under the store's lock) and keep a clean answer."""
    try:
        call = post()
    except ViewsError as e:
        return [{**c, "kind": pc.kind_of(c["page"]), "figures": None} for c in changes], e.message
    try:
        names = titles() if any(pc.kind_of(c["page"]) == "product" for c in changes) else {}
    except Exception as e:  # noqa: BLE001 - titles are a nicety; the page is shown instead
        log.warning("CRO page changes for %s: product titles not read: %s", store, e)
        names = {}
    got, note = follow(changes, host, w[1], call, names)
    if kept and note is None:
        with _lock:
            for k in [k for k in _changes if k[0] == store]:
                del _changes[k]  # one set of marks per store is enough
            _changes[key] = got
    return got, note


def week_starts(last: date) -> list[date]:
    """The Mondays of the WEEKS full weeks that end on or before `last` (pure)."""
    sunday = last - timedelta(days=(last.weekday() + 1) % 7)
    return [sunday - timedelta(days=7 * (WEEKS - i) - 1) for i in range(WEEKS)]


def weekly(counts: Counts, shop: Counts, mondays: list[date], kind: str) -> list[dict[str, Any]]:
    """One row a week: the page's views, hits and rate, and the shop's rate (pure)."""
    out = []
    for monday in mondays:
        sunday = monday + timedelta(days=6)
        t, s = total(counts, monday, sunday), total(shop, monday, sunday)
        hits = min(t["hits"], t["views"]) if kind == "product" else t["hits"]
        out.append(
            {
                "from": monday.isoformat(),
                "to": sunday.isoformat(),
                "views": int(t["views"]),
                "hits": int(t["hits"]),
                "rate": pc._pct(hits / t["views"]) if t["views"] else None,
                "shop_rate": pc._pct(s["hits"] / s["views"]) if s["views"] else None,
            }
        )
    return out


def weeks(
    brand: str,
    page: str,
    now: datetime | None = None,
    post: pc.Post | None = None,
) -> dict[str, Any]:
    """Week by week for one page of the brand's store (see the top). Raises ValueError for a page
    that is not one of our shop's; otherwise never raises (GA4 not answering is a note)."""
    clean = clean_page(page)
    if clean is None:
        raise ValueError(
            f"'{str(page)[:80]}' is not a product, collection or own page of the shop."
        )
    store = store_for(brand)
    today = (now or datetime.now(data.store_zone(store))).date()
    mondays = week_starts(pc.window(today)[1])
    days = (mondays[0], mondays[-1] + timedelta(days=6))
    kind = str(pc.kind_of(clean))
    out: dict[str, Any] = {"brand": brand, "page": clean, "kind": kind, "weeks": [], "note": None}
    key = (store, clean, days[1].isoformat())
    kept = post is None
    with _lock:
        hit = _weeks.get(key) if kept else None
    if hit is not None:
        return {**out, **hit}
    host = _host(store, brand)
    try:
        call = post or _ga4_post(store)
        bodies = {**reads(clean, host, days), **shop_reads(host, days, {kind})}
        with ThreadPoolExecutor(max_workers=pc.AT_ONCE, thread_name_prefix="cro-weeks") as pool:
            futures = {name: pool.submit(pc.read_all, call, body) for name, body in bodies.items()}
            got = {name: f.result()[0] for name, f in futures.items()}
    except Exception as e:  # noqa: BLE001 - GA4 not set up or not answering: one explained note
        message = str(getattr(e, "message", e))[:200]
        log.warning("CRO page weeks for %s %s: GA4 not read: %s", store, clean, message)
        return {**out, "note": f"GA4 did not answer just now ({message}). Try again later."}
    counts = by_day(got["page"], got.get("opens"))
    shop = (
        by_day(got["products"])
        if kind == "product"
        else by_day(got["collections"], got["collection_opens"])
    )
    part = {"weeks": weekly(counts, shop, mondays, kind)}
    if kept:
        with _lock:
            while _weeks and len(_weeks) >= KEEP_WEEKS:
                _weeks.pop(next(iter(_weeks)))  # the oldest first
            _weeks[key] = part
    return {**out, **part}


def _host(store: str, brand: str) -> str:
    b = config.brands.get(STORE_BRAND.get(store, brand))
    return web_address(b) if b else ""


def _titles(store: str) -> dict[str, str]:
    """Each product page's title, from our product list (kept in memory by data)."""
    return {
        f"/products/{str(c.get('handle') or '').lower()}": str(c.get("title") or "")
        for c in data.product_catalog(store).values()
        if c.get("handle")
    }


def view(
    brand: str,
    entries: Callable[[], list[dict[str, Any]]],
    now: datetime | None = None,
    post: pc.Post | None = None,
    gql: Any = None,
    days: pc.Days | None = None,
) -> dict[str, Any]:
    """Page clicks with its "Changes we made" part (GET /api/cro/page-clicks): page_clicks.for_tab
    (for `days` when a person picked them; the changes keep their own days) plus `changes`, each
    changed page's before and after, both read at the same time. `entries` gives the store's
    change-log entries (service.change_log). Never raises."""
    try:
        store = store_for(brand)
    except ValueError:
        return {**pc.for_tab(brand, now, post, gql, days), "changes": []}  # for_tab says why
    today = (now or datetime.now(data.store_zone(store))).date()
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="cro-clicks-view") as pool:
        base = pool.submit(pc.for_tab, brand, now, post, gql, days)
        part = pool.submit(
            for_view,
            store,
            _host(store, brand),
            pc.window(today),
            lambda: post or _ga4_post(store),
            entries,
            lambda: _titles(store),
            post is None,
        )
        out, (changes, note) = base.result(), part.result()
    out["changes"] = changes
    if note:
        out["notes"] = {**out["notes"], "changes": note}
    return out


def clear_cache() -> None:
    """Forget the kept answers (tests)."""
    with _lock:
        _changes.clear()
        _weeks.clear()

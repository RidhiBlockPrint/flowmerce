"""CRO > Page clicks (owner, 14 Dec 2026: "each page tracking click rate product page landing page";
docs/plans/cro-page-clicks.md, phase 1): which product pages turn views into add-to-carts, and
which listing pages (collections, the homepage, search, our own pages) lead visitors on to a
product, each judged against pages of its own kind, with a 95% range, phone against computer, and
what a weak product page costs.

Four GA4 reads over the last DAYS days GA4 has finished (ending SETTLED_DAYS before the store's
today, so the figures no longer move), visitors in the United States only as the rest of CRO (GA4
keeps bot visits from elsewhere):
* products: views of each product page and the add-to-cart clicks made on it, per device. GA4's
  page events, not its item figures: an item figure counts the pieces added (a set of 6 napkins
  added once is 6), which made napkins look three times better than they are. A page is matched to
  our product list by its handle;
* listings: page views of the homepage, collections, search and our own pages, per device;
* opens: product pages opened, by the listing page they were opened from (GA4's page referrer).
  Every address of a collection (page 2, filters, ad tags) counts as that collection, so this read
  is read in full (Ridhi, 15 Nov-12 Dec 2026: about 20,000 rows; the busiest 10,000 held only 80%
  of the opens). Not split by device, and only listing pages as the page before: each doubles the
  rows (measured on Ridhi: 40,000 rows and 11 s with product pages as the page before);
* collection opens by device: the same opens from any collection, one row per device, for the
  phone / computer line of the collections.
One Shopify read (ShopifyQL sessions, bots left out, cached and shared): the store's orders per
add-to-cart, for what a weak product page costs (owner rule: money and orders from Shopify; GA4's
purchase figures are missing for Ridhi's products).

How a page is judged (pure, below):
* A page is judged only with MIN_VIEWS views. Smaller pages are counted in their kind's figures.
* A product page's add-to-cart clicks per view, against its category (products.category: a quilt
  against quilts, never against the store; a category with fewer than MIN_KIND_PRODUCTS judged
  products is compared with all products). The page itself is left out of the rate it is compared
  with, so a big page does not pull the yardstick towards itself. Below means even the top of its
  95% range (Wilson) is under that rate; above means even the bottom is over it. What a page
  below costs, "about": the add-to-carts it misses against its category x the store's orders per
  add-to-cart (Shopify) x the product's lowest price (Shopify), in whole cents. A rough figure:
  GA4 counts each Add to cart click while Shopify counts sessions that added to cart, so where
  shoppers click it more than once a visit the amount comes out high.
* A listing page's product pages opened per 100 views (it can pass 100: a visitor opens several
  products), its 95% range from the count of opens (Poisson), a collection against all
  collections (itself left out). The range treats each open as independent, though one visitor
  may open several, so it is somewhat narrow. The homepage and search are one page each and are
  shown, not judged. A market's homepage ('/en-us/') is the homepage.
* Phone against computer: the same rates per device; "lower" or "higher" only when the ranges do
  not overlap and each side has MIN_DEVICE_VIEWS views.

The page opens with GET /api/cro/page-clicks. The answer (about 25 KB, never GA4's rows) is kept in
memory per store for its days (KEEP_SECONDS at most), so GA4 is read about once a day per
store (measured 14-15 Dec 2026: Ridhi 2.9-3.0 s, CPC 1.5-2.9 s; then a few ms).

Any dates (owner, 25 Dec 2026: the calendar and "Compare to" on this page): up to MAX_DAYS days
GA4 has finished, judged by the same rules, and `before`, the days compared with, as plain rates (no
verdicts). A person asks for them, so they are read then; PICKED_KEPT answers at most are kept, and
one store is read once at a time, so two big reads never sit in memory together.

Error strategy: nothing here fails loudly; no save, money or stock depends on it. GA4 not set up or
not answering, the product list or Shopify not readable: that part is left empty (or without the
money) with a note the page shows in Updates, and a warning in the log. An answer with a note is
kept only NOTE_KEEP_SECONDS, so a lasting failure (a missing Shopify permission, a used-up report
allowance) is not read again at every opening. No product page opened from any collection is
also a note: GA4 may know the shop under another web address. `for_tab` never raises.
"""

from __future__ import annotations

import logging
import math
import re
import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from ..seo.config import config
from . import data, shopify
from .clarity import web_address
from .config import STORE_BRAND, store_for
from .conversion import HUMAN, run
from .homepage_attention import same_page
from .kept import Kept
from .products import GA4_SETTLED_DAYS, ViewsError, _ga4_post, category
from .traffic import num, since

log = logging.getLogger(__name__)

Post = Callable[[dict[str, Any]], dict[str, Any]]
Days = tuple[date, date]
Sides = Mapping[str, float]

DAYS = 28  # days shown when the page opens
MAX_DAYS = 92  # days a person can pick at once (a quarter)
PICKED_KEPT = 6  # answers for picked days kept (each about 25 KB)
SETTLED_DAYS = GA4_SETTLED_DAYS  # the last day read: GA4 has finished it
MIN_VIEWS = 100  # a page is judged with this many views in the DAYS days
MIN_DEVICE_VIEWS = 300  # each side of a phone / computer comparison
MIN_KIND_PRODUCTS = 3  # judged products a category needs to be its own yardstick
Z = 1.96  # 95% range
SHOWN = 10  # pages per list
COUNTRY = "United States"
GA4_PAGE = 10_000  # rows per GA4 request
MAX_ROWS = 100_000  # never page further
AT_ONCE = 4  # GA4 requests of one read sent together
KEEP_SECONDS = 24 * 3600.0
NOTE_KEEP_SECONDS = 15 * 60  # an answer with a note: tried again after this, not at every opening
LONG_READS = {"opens": 2}  # reads asked for this many pages at once (Ridhi: about 20,000 rows)
LISTING_KINDS = ("home", "collection", "search", "page")
DEVICES = ("desktop", "mobile")  # computer and phone; tablets count in the totals only
# GA4 page paths of the listing pages (a market's language folder allowed), RE2 syntax.
MARKET = r"(/[a-z]{2}(-[a-z]{2})?)?"
LISTING_PATHS = MARKET + r"(/|/collections/[^/?#]+/?|/search/?|/pages/[^/?#]+/?)"
QUERY = r"([?#].*)?"  # a referrer's address may carry page 2, filters or ad tags
MARKET_HOME = re.compile(r"/[a-z]{2}(-[a-z]{2})?/?")  # a market's homepage, after same_page
CART_QUERY = "FROM sessions SHOW sessions, added_to_cart_rate, conversion_rate {human}{since}"

_cache: dict[str, tuple[float, str, dict[str, Any]]] = {}
_locks: dict[str, threading.Lock] = {}
_guard = threading.Lock()


# ------------------------------------------------------------------------------- pure helpers
def window(today: date) -> Days:
    """The DAYS days GA4 has finished, ending SETTLED_DAYS before the store's `today` (pure)."""
    last = today - timedelta(days=SETTLED_DAYS)
    return last - timedelta(days=DAYS - 1), last


def kind_of(page: str) -> str | None:
    """A page (same_page) as home, product, collection, search or page; None for the rest (cart,
    checkout, account, blog) (pure)."""
    if page == "/":
        return "home"
    for prefix, kind in (
        ("/products/", "product"),
        ("/collections/", "collection"),
        ("/pages/", "page"),
    ):
        rest = page[len(prefix) :]
        if page.startswith(prefix) and rest and "/" not in rest:
            return kind
    return "search" if page == "/search" else None


def listing_page(path: str) -> str | None:
    """A listing page's name (same_page) when it is one, else None (pure)."""
    page = same_page(path)
    if MARKET_HOME.fullmatch(page):  # '/en-us/' is the homepage in another market
        page = "/"
    return page if kind_of(page) in LISTING_KINDS else None


def wilson(hits: float, n: float) -> tuple[float, float]:
    """The 95% range of a share `hits` / `n` (Wilson), as fractions; (0, 0) for no views (pure)."""
    if n <= 0:
        return 0.0, 0.0
    p = min(hits, n) / n
    centre = p + Z * Z / (2 * n)
    spread = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))
    under = 1 + Z * Z / n
    return max(0.0, (centre - spread) / under), min(1.0, (centre + spread) / under)


def count_range(count: float, n: float) -> tuple[float, float]:
    """The 95% range of `count` events over `n` views (the count as Poisson; at least one event's
    width, so 0 opens is not "exactly 0"), as events per view (pure)."""
    if n <= 0:
        return 0.0, 0.0
    half = Z * math.sqrt(max(count, 1.0))
    return max(0.0, (count - half) / n), (count + half) / n


def verdict(lo: float, hi: float, yardstick: float | None) -> str:
    """below / above when the whole range is under / over the yardstick, else usual (pure)."""
    if yardstick is None:
        return "usual"
    if hi < yardstick:
        return "below"
    if lo > yardstick:
        return "above"
    return "usual"


def device_rates(hits: Sides, views: Sides, share: bool) -> dict[str, Any]:
    """Phone against computer for one thing: each side's views, rate and 95% range in % (a share
    when `share`, else events per 100 views), and `phone`: lower, higher, same or too_few (pure)."""
    out: dict[str, Any] = {}
    for d in DEVICES:
        n, h = views.get(d, 0.0), hits.get(d, 0.0)
        lo, hi = wilson(h, n) if share else count_range(h, n)
        out[d] = {
            "views": int(n),
            "rate": round((min(h, n) if share else h) / n * 100, 1) if n else None,
            "lo": round(lo * 100, 1),
            "hi": round(hi * 100, 1),
        }
    pc, ph = out["desktop"], out["mobile"]
    if pc["views"] < MIN_DEVICE_VIEWS or ph["views"] < MIN_DEVICE_VIEWS:
        out["phone"] = "too_few"
    elif ph["hi"] < pc["lo"]:
        out["phone"] = "lower"
    elif ph["lo"] > pc["hi"]:
        out["phone"] = "higher"
    else:
        out["phone"] = "same"
    return out


def _pct(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(value * 100, digits)


def _rows(answer: dict[str, Any]) -> list[tuple[list[str], list[float]]]:
    out = []
    for r in answer.get("rows") or []:
        dims = [str(d.get("value") or "") for d in r.get("dimensionValues") or []]
        vals = [float(m.get("value") or 0) for m in r.get("metricValues") or []]
        out.append((dims, vals))
    return out


def _device(raw: str) -> str:
    return raw.strip().lower() or "other"


def _field(sides: Mapping[str, Mapping[str, float]], name: str) -> dict[str, float]:
    return {d: sides.get(d, {}).get(name, 0.0) for d in DEVICES}


# ---------------------------------------------------------------------------------- GA4 reads
def _us_and(*more: dict[str, Any]) -> dict[str, Any]:
    us = {"filter": {"fieldName": "country", "stringFilter": {"value": COUNTRY}}}
    return {"andGroup": {"expressions": [us, *more]}} if more else us


def _match(field: str, how: str, value: str) -> dict[str, Any]:
    return {"filter": {"fieldName": field, "stringFilter": {"matchType": how, "value": value}}}


def site_pattern(host: str) -> str:
    """Our shop's address in a GA4 page referrer, RE2 (pure): with or without www, or the store's
    myshopify.com address (as homepage_attention.page_of)."""
    ours = host.lower().removeprefix("www.").replace(".", r"\.")
    myshopify = r"[a-z0-9-]+\.myshopify\.com"
    return rf"((www\.)?{ours}|{myshopify})" if ours else myshopify


def bodies(w: Days, host: str) -> dict[str, dict[str, Any]]:
    """The four GA4 report bodies (without limit and offset) for the days `w` (pure)."""
    ranges = [{"startDate": w[0].isoformat(), "endDate": w[1].isoformat()}]
    device = {"name": "deviceCategory"}
    views = [{"name": "screenPageViews"}]
    to_product = _match("pagePath", "CONTAINS", "/products/")
    site = site_pattern(host)
    out: dict[str, dict[str, Any]] = {
        "products": {
            "dateRanges": ranges,
            "dimensions": [{"name": "pagePath"}, device],
            "metrics": [*views, {"name": "addToCarts"}],
            "dimensionFilter": _us_and(to_product),
        },
        "listings": {
            "dateRanges": ranges,
            "dimensions": [{"name": "pagePath"}, device],
            "metrics": views,
            "dimensionFilter": _us_and(_match("pagePath", "FULL_REGEXP", LISTING_PATHS)),
        },
        "opens": {
            "dateRanges": ranges,
            "dimensions": [{"name": "pageReferrer"}],
            "metrics": views,
            "dimensionFilter": _us_and(
                to_product,
                _match("pageReferrer", "FULL_REGEXP", f"https://{site}{LISTING_PATHS}{QUERY}"),
            ),
        },
        "collection_opens": {
            "dateRanges": ranges,
            "dimensions": [device],
            "metrics": views,
            "dimensionFilter": _us_and(
                to_product,
                _match(
                    "pageReferrer",
                    "FULL_REGEXP",
                    rf"https://{site}{MARKET}/collections/[^/?#]+/?{QUERY}",
                ),
            ),
        },
    }
    for body in out.values():  # a fixed order, so pages read at the same time never overlap
        body["orderBys"] = [{"dimension": {"dimensionName": body["dimensions"][0]["name"]}}]
    return out


def read_all(post: Post, body: dict[str, Any], pages: int = 1) -> tuple[dict[str, Any], bool]:
    """Every row of one GA4 report, up to MAX_ROWS: the first `pages` pages together (a report
    known to be long need not wait for its first page), then the rest AT_ONCE at a time. Returns
    ({"rows": [...]}, cut_off). Raises what `post` raises."""

    def page(offset: int) -> dict[str, Any]:
        return post({**body, "limit": GA4_PAGE, "offset": offset})

    with ThreadPoolExecutor(max_workers=AT_ONCE, thread_name_prefix="cro-clicks") as pool:
        answers = list(pool.map(page, range(0, pages * GA4_PAGE, GA4_PAGE)))
        total = int(float(answers[0].get("rowCount") or 0))
        rest = range(pages * GA4_PAGE, min(total, MAX_ROWS), GA4_PAGE)
        answers += list(pool.map(page, rest))
    rows = [r for a in answers for r in a.get("rows") or []]
    return {"rows": rows}, total > MAX_ROWS


def _rate_without(total: Mapping[str, float], page: Mapping[str, float]) -> float | None:
    """The rate of `total` with the page's own views and clicks left out (pure)."""
    return _rate({f: total[f] - page[f] for f in ("views", "carts")})


# ------------------------------------------------------------------------------------ figures
def product_counts(answer: dict[str, Any]) -> dict[str, dict[str, dict[str, float]]]:
    """GA4's product page rows as {product handle: {device or "all": {views, carts}}} (pure): a
    product reached through a collection ('/collections/x/products/y') is the same page as
    '/products/y' (same_page)."""
    out: dict[str, dict[str, dict[str, float]]] = {}
    for dims, vals in _rows(answer):
        page = same_page(dims[0] if dims else "")
        if kind_of(page) != "product":
            continue
        views, carts = (vals + [0.0, 0.0])[:2]
        sides = out.setdefault(page.removeprefix("/products/"), {})
        for side in ("all", _device(dims[1] if len(dims) > 1 else "")):
            acc = sides.setdefault(side, {"views": 0.0, "carts": 0.0})
            acc["views"] += views
            acc["carts"] += carts
    return out


def page_counts(
    answer: dict[str, Any], key: Callable[[str], str | None]
) -> dict[str, dict[str, float]]:
    """Page rows as {page: {device or "all": views}}, `key` naming each row's page (None leaves
    the row out); a row without a device column counts in "all" only (pure)."""
    out: dict[str, dict[str, float]] = {}
    for dims, vals in _rows(answer):
        page = key(dims[0] if dims else "")
        if page is None:
            continue
        sides = out.setdefault(page, {})
        for side in ["all"] + ([_device(dims[1])] if len(dims) > 1 else []):
            sides[side] = sides.get(side, 0.0) + (vals[0] if vals else 0.0)
    return out


def device_counts(answer: dict[str, Any]) -> dict[str, float]:
    """Rows of one device column as {device: count} (pure)."""
    out: dict[str, float] = {}
    for dims, vals in _rows(answer):
        d = _device(dims[0] if dims else "")
        out[d] = out.get(d, 0.0) + (vals[0] if vals else 0.0)
    return out


def orders_per_cart(rows: list[dict[str, Any]]) -> float | None:
    """The store's orders per add-to-cart visit from ShopifyQL's sessions total: conversion rate /
    added-to-cart rate (the same scale on both, so the ratio needs no unit) (pure)."""
    if not rows:
        return None
    carted, bought = num(rows[0].get("added_to_cart_rate")), num(rows[0].get("conversion_rate"))
    return min(1.0, bought / carted) if carted > 0 else None


def _rate(t: Mapping[str, float]) -> float | None:
    return min(t["carts"], t["views"]) / t["views"] if t["views"] else None


def judge_products(
    counts: dict[str, dict[str, dict[str, float]]],
    catalog: Mapping[int, Mapping[str, Any]],
    per_cart: float | None,
) -> dict[str, Any]:
    """Product pages judged against their category (see the top) (pure). A page is matched to
    our product list by its handle (lower case, as GA4's paths are made)."""
    by_handle = {str(c.get("handle") or "").lower(): pid for pid, c in catalog.items()}
    rows: list[dict[str, Any]] = []
    unknown = 0.0
    for handle, sides in counts.items():
        pid = by_handle.get(handle)
        c = catalog.get(pid) if pid is not None else None
        if pid is None or c is None:  # removed, renamed, or not in our product list yet
            unknown += sides["all"]["views"]
            continue
        title = str(c.get("title") or f"Product {pid}")
        rows.append(
            {
                "product_id": pid,
                "title": title,
                "handle": c.get("handle"),
                "category": category(title, str(c.get("product_type") or "")),
                "price": c.get("price"),
                "sides": sides,
            }
        )
    kinds: dict[str, dict[str, Any]] = {}
    for r in rows:
        k = kinds.setdefault(r["category"], {"products": 0, "judged": 0, "sides": {}})
        k["products"] += 1
        k["judged"] += r["sides"]["all"]["views"] >= MIN_VIEWS
        for side, v in r["sides"].items():
            acc = k["sides"].setdefault(side, {"views": 0.0, "carts": 0.0})
            acc["views"] += v["views"]
            acc["carts"] += v["carts"]
    store = {f: sum(k["sides"]["all"][f] for k in kinds.values()) for f in ("views", "carts")}
    judged: list[dict[str, Any]] = []
    too_few = too_few_views = 0.0
    for r in rows:
        a = r["sides"]["all"]
        if a["views"] < MIN_VIEWS:
            too_few += 1
            too_few_views += a["views"]
            continue
        k = kinds[r["category"]]
        own = k["judged"] >= MIN_KIND_PRODUCTS
        yard = _rate_without(k["sides"]["all"] if own else store, a)
        rate = _rate(a) or 0.0
        lo, hi = wilson(a["carts"], a["views"])
        v = verdict(lo, hi, yard)
        missed = a["views"] * (yard - rate) if v == "below" and yard is not None else 0.0
        price = num(r["price"])
        lost = round(missed * per_cart * price * 100) if missed and per_cart and price else None
        judged.append(
            {
                "product_id": r["product_id"],
                "title": r["title"],
                "handle": r["handle"],
                "category": r["category"],
                "compared_with": r["category"] if own else "all products",
                "views": int(a["views"]),
                "carts": int(min(a["carts"], a["views"])),
                "rate": _pct(rate),
                "lo": _pct(lo),
                "hi": _pct(hi),
                "yardstick": _pct(yard),
                "verdict": v,
                "missed_carts": round(missed),
                "lost_cents": lost,
                "gain_carts": round(a["views"] * (rate - yard))
                if v == "above" and yard is not None
                else 0,
                "devices": device_rates(
                    _field(r["sides"], "carts"), _field(r["sides"], "views"), share=True
                ),
            }
        )
    below = [p for p in judged if p["verdict"] == "below"]
    below.sort(key=lambda p: (-(p["lost_cents"] or 0), -p["missed_carts"], p["title"]))
    above = [p for p in judged if p["verdict"] == "above"]
    above.sort(key=lambda p: (-p["gain_carts"], p["title"]))
    kind_rows = [
        {
            "category": name,
            "products": k["products"],
            "judged": k["judged"],
            "own_yardstick": k["judged"] >= MIN_KIND_PRODUCTS,
            "views": int(k["sides"]["all"]["views"]),
            "carts": int(k["sides"]["all"]["carts"]),
            "rate": _pct(_rate(k["sides"]["all"])),
            "devices": device_rates(
                _field(k["sides"], "carts"), _field(k["sides"], "views"), share=True
            ),
        }
        for name, k in kinds.items()
    ]
    kind_rows.sort(key=lambda k: (-k["views"], k["category"]))
    views = store["views"]
    return {
        "views": int(views),
        "carts": int(store["carts"]),
        "rate": _pct(_rate(store)),
        "orders_per_cart": _pct(per_cart),
        "judged": len(judged),
        "judged_views_share": _pct((views - too_few_views) / views) if views else None,
        "too_few": int(too_few),
        "unknown_views": int(unknown),
        "below_count": len(below),
        "above_count": len(above),
        "kinds": kind_rows,
        "fix": below[:SHOWN],
        "best": above[:SHOWN],
        "lost_cents": sum(p["lost_cents"] or 0 for p in below) if per_cart else None,
    }


def judge_listings(
    views: dict[str, dict[str, float]],
    opens: dict[str, dict[str, float]],
    collection_opens: Sides,
) -> dict[str, Any]:
    """Listing pages: product pages opened per 100 views, a collection against all collections
    (see the top) (pure)."""
    cols_all = [p for p in views if kind_of(p) == "collection"]
    col_views = sum(views[p].get("all", 0.0) for p in cols_all)
    col_opens = sum(opens.get(p, {}).get("all", 0.0) for p in cols_all)
    yard = col_opens / col_views if col_views else None
    pages: list[dict[str, Any]] = []
    for page, sides in views.items():
        n, o, kind = sides.get("all", 0.0), opens.get(page, {}).get("all", 0.0), kind_of(page)
        if n < MIN_VIEWS or kind is None:
            continue
        lo, hi = count_range(o, n)
        # a collection against the other collections (itself left out)
        others = (col_opens - o) / (col_views - n) if col_views > n else None
        v = verdict(lo, hi, others) if kind == "collection" else "usual"
        pages.append(
            {
                "page": page,
                "kind": kind,
                "views": int(n),
                "opens": int(o),
                "per_100": round(o / n * 100, 1),
                "lo": round(lo * 100, 1),
                "hi": round(hi * 100, 1),
                "verdict": v,
                "missed_opens": round(n * others - o) if v == "below" and others else 0,
            }
        )
    pages.sort(key=lambda p: (-p["views"], p["page"]))
    cols = [p for p in pages if p["kind"] == "collection"]
    below = sorted((p for p in cols if p["verdict"] == "below"), key=lambda p: -p["missed_opens"])
    above = sorted((p for p in cols if p["verdict"] == "above"), key=lambda p: -p["per_100"])
    col_device_views = {d: sum(views[p].get(d, 0.0) for p in cols_all) for d in DEVICES}
    return {
        "collection_views": int(col_views),
        "collection_opens": int(col_opens),
        "collection_per_100": round(yard * 100, 1) if yard is not None else None,
        "collections_judged": len(cols),
        "collections_too_few": len(cols_all) - len(cols),
        "collection_devices": device_rates(collection_opens, col_device_views, share=False),
        "below_count": len(below),
        "fix": below[:SHOWN],
        "best": above[:SHOWN],
        "home": next((p for p in pages if p["kind"] == "home"), None),
        "search": next((p for p in pages if p["kind"] == "search"), None),
        "collections": cols[: 2 * SHOWN],
        "own_pages": [p for p in pages if p["kind"] == "page"][:SHOWN],
    }


# ---------------------------------------------------------------------------------- the view
@dataclass(frozen=True)
class Read:
    """What one read brought: GA4's reports by name, the product list and the store's orders per
    add-to-cart (each None or missing when it could not be read), why (`notes`) and which reports
    were cut."""

    got: dict[str, dict[str, Any]]
    products: Mapping[int, Mapping[str, Any]] | None
    per_cart: float | None
    notes: dict[str, str]
    cut_off: list[str]


def read_days(
    store: str,
    host: str,
    w: Days,
    post: Post,
    catalog: Callable[[], Mapping[int, Mapping[str, Any]]],
    gql: shopify.Gql | None = None,
    skip: str = "",
) -> Read:
    """Read GA4 (without the report named `skip`), Shopify and the product list for the days `w`,
    all at once. Never raises."""
    notes: dict[str, str] = {}
    cut_off: list[str] = []
    got: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=6, thread_name_prefix="cro-clicks-read") as pool:
        reads = {
            name: pool.submit(read_all, post, b, LONG_READS.get(name, 1))
            for name, b in bodies(w, host).items()
            if name != skip
        }
        f_cart = pool.submit(run, store, CART_QUERY.format(human=HUMAN, since=since(w)), gql)
        f_catalog = pool.submit(catalog)
        for name, f in reads.items():
            try:
                got[name], cut = f.result()
            except Exception as e:  # noqa: BLE001 - every GA4 failure becomes one explained note
                message = str(getattr(e, "message", e))[:200]
                log.warning("CRO page clicks for %s: GA4 %s not read: %s", store, name, message)
                notes["ga4"] = f"GA4 did not answer just now ({message}). Try again later."
                continue
            if cut:
                cut_off.append(name)
                log.warning("CRO page clicks for %s: GA4 %s stopped at %d", store, name, MAX_ROWS)
        per_cart = None
        try:
            per_cart = orders_per_cart(f_cart.result())
        except shopify.AnalyticsError as e:
            log.warning("CRO page clicks for %s: Shopify not read: %s", store, e.message)
            notes["shopify"] = (
                f"Shopify did not answer just now ({e.message[:200]}), so the money is not shown."
            )
        try:
            products = f_catalog.result()
        except Exception as e:  # noqa: BLE001 - the product list is a database read
            products = None
            message = str(getattr(e, "message", e))[:200]
            log.warning("CRO page clicks for %s: product list not read: %s", store, message)
            notes["catalog"] = f"Our product list could not be read ({message})."
    return Read(got, products, per_cart, notes, cut_off)


def build(
    store: str,
    host: str,
    w: Days,
    post: Post,
    catalog: Callable[[], Mapping[int, Mapping[str, Any]]],
    gql: shopify.Gql | None = None,
) -> dict[str, Any]:
    """Read the days `w` and judge every page. Never raises: a part that cannot be read is left
    empty (None) with a note."""
    r = read_days(store, host, w, post, catalog, gql)
    got, products, per_cart = r.got, r.products, r.per_cart
    out: dict[str, Any] = {
        "products": None,
        "listings": None,
        "notes": r.notes,
        "cut_off": r.cut_off,
    }
    if "products" in got and products is not None:
        out["products"] = judge_products(product_counts(got["products"]), products, per_cart)
    if {"listings", "opens", "collection_opens"} <= got.keys():
        out["listings"] = judge_listings(
            page_counts(got["listings"], listing_page),
            page_counts(got["opens"], listing_page),
            device_counts(got["collection_opens"]),
        )
        if out["listings"]["collection_views"] and not out["listings"]["collection_opens"]:
            log.warning("CRO page clicks for %s: no opens from collections (host %r)", store, host)
            out["notes"]["ga4"] = (
                "GA4 shows no product page opened from a collection. It may know the shop under "
                f"another web address than {host or 'the one in Settings'}."
            )
    return out


def _rates(
    store: str,
    host: str,
    w: Days,
    post: Post,
    catalog: Callable[[], Mapping[int, Mapping[str, Any]]],
    gql: shopify.Gql | None = None,
) -> dict[str, Any]:
    """The days compared with: the store's figures, each kind's, and the rate of every page with
    MIN_VIEWS views, by product handle and listing page. No verdicts. Never raises."""
    r = read_days(store, host, w, post, catalog, gql, skip="collection_opens")
    out: dict[str, Any] = {"products": None, "listings": None, "notes": r.notes}
    if "products" in r.got and r.products is not None:
        counts = product_counts(r.got["products"])
        p = judge_products(counts, r.products, r.per_cart)
        out["products"] = {
            **{k: p[k] for k in ("views", "rate", "lost_cents")},
            "kinds": {k["category"]: k["rate"] for k in p["kinds"] if k["views"] >= MIN_VIEWS},
            "pages": {
                handle: _pct(_rate(sides["all"]))
                for handle, sides in counts.items()
                if sides["all"]["views"] >= MIN_VIEWS
            },
        }
    if {"listings", "opens"} <= r.got.keys():
        views = page_counts(r.got["listings"], listing_page)
        opens = page_counts(r.got["opens"], listing_page)
        cols = judge_listings(views, opens, {})
        out["listings"] = {
            **{k: cols[k] for k in ("collection_views", "collection_per_100")},
            "pages": {
                page: round(opens.get(page, {}).get("all", 0.0) / sides["all"] * 100, 1)
                for page, sides in views.items()
                if sides.get("all", 0.0) >= MIN_VIEWS
            },
        }
    return out


_picked: Kept[dict[str, Any]] = Kept(PICKED_KEPT)


def _for_days(brand: str, store: str, w: Days, compared: bool) -> dict[str, Any]:
    """The view (or with `compared` the plain rates) of any finished days, kept like the opening
    view. Never raises."""

    def load() -> dict[str, Any]:
        try:
            call = _ga4_post(store)
        except ViewsError as e:
            return {"products": None, "listings": None, "notes": {"ga4": e.message}}
        b = config.brands.get(STORE_BRAND.get(store, brand))
        with _guard:
            lock = _locks.setdefault(store, threading.Lock())
        with lock:  # one read per store at a time (see the top)
            return (_rates if compared else build)(
                store, web_address(b) if b else "", w, call, lambda: data.product_catalog(store)
            )

    return _picked.get(
        (store, w, compared),
        load,
        lambda a: NOTE_KEEP_SECONDS if a["notes"] else KEEP_SECONDS,
    )


def before(brand: str, w: Days) -> dict[str, Any]:
    """The days compared with, as plain rates (_rates), with their dates. Never raises."""
    out = {"brand": brand, "from": w[0].isoformat(), "to": w[1].isoformat()}
    return {**out, **_for_days(brand, store_for(brand), w, compared=True)}


def _opening(store: str, w: Days) -> dict[str, Any] | None:
    """The kept answer of the opening view, while it is still good for these days."""
    hit = _cache.get(store)
    return hit[2] if hit and hit[1] == w[1].isoformat() and hit[0] > time.monotonic() else None


def for_tab(
    brand: str,
    now: datetime | None = None,
    post: Post | None = None,
    gql: shopify.Gql | None = None,
    days: Days | None = None,
) -> dict[str, Any]:
    """The Page clicks view for the brand's store (kept in memory, see the top), for `days` when a
    person picked them, else the last DAYS days. Never raises."""
    out: dict[str, Any] = {
        "brand": brand,
        "days": DAYS,
        "min_views": MIN_VIEWS,
        "min_device_views": MIN_DEVICE_VIEWS,
        "from": None,
        "to": None,
        "products": None,
        "listings": None,
        "notes": {},
    }
    try:
        store = store_for(brand)
    except ValueError as e:
        out["notes"]["ga4"] = str(e)
        return out
    today = (now or datetime.now(data.store_zone(store))).date()
    w = days or window(today)
    out.update({"from": w[0].isoformat(), "to": w[1].isoformat(), "days": (w[1] - w[0]).days + 1})
    if w != window(today):
        return {**out, **_for_days(brand, store, w, compared=False)}
    kept = post is None and gql is None
    if kept and (answer := _opening(store, w)):  # before the lock: other dates may be being read
        return {**out, **answer}
    with _guard:
        lock = _locks.setdefault(store, threading.Lock())
    with lock:  # one read per store at a time; a second opening waits for the first answer
        if kept and (answer := _opening(store, w)):
            return {**out, **answer}
        try:
            call = post or _ga4_post(store)
        except ViewsError as e:
            out["notes"]["ga4"] = e.message
            return out
        b = config.brands.get(STORE_BRAND.get(store, brand))
        got = build(
            store, web_address(b) if b else "", w, call, lambda: data.product_catalog(store), gql
        )
        if kept:
            keep = NOTE_KEEP_SECONDS if got["notes"] else KEEP_SECONDS
            _cache[store] = (time.monotonic() + keep, w[1].isoformat(), got)
    return {**out, **got}


def clear_cache() -> None:
    """Forget the kept answers (tests)."""
    _picked.clear()
    with _guard:
        _cache.clear()

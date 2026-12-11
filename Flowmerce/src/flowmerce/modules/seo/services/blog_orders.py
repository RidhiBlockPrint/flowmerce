"""Blog revenue (owner, 7 Dec 2026): Shopify orders whose customer visited a blog article before buying.

Shopify records, for each order, the pages the customer landed on in their visits before buying (the customer
journey). An order counts as a blog order when any of those pages is a blog article (/blogs/<blog>/<article>, also
under a market prefix such as /en-ca; not the blog's index or tag pages). The money goes to the FIRST blog article in
the journey. An order whose current total is 0 (fully refunded) does not count: it brought in no money. The figure is
a minimum: about 8% of orders have no first landing page (the shopper's browser did not allow it), and Shopify shows
the app only the last 60 days of orders.

Reading: every 6 hours inside the Performance tracking stage (services/workflow.py), only while SEO_BLOG_ORDERS is
on. The first read covers 60 days; later reads cover orders CHANGED since the last good read (a day of overlap), so
a refund or cancellation updates the stored amount. "Last 30 days" is counted in each store's own time zone, which
each good read remembers. Each order is saved under its own number: reading twice gives
the same rows. Only blog orders are stored, with no customer details.

Failures:
 - Loud: none of this touches saves, money movements, stock or shipping.
 - Quiet: a failed read is recorded on the integration status (key "blog_orders"), shows as a sync alert and is
   logged; the screens keep the last good figures. Before the first good read the figures are None and show "—".
   A read that stops at the page limit keeps what it saved but is recorded as failed, so the next read starts from
   the same day again and no order is skipped.
 - Log only: an order whose amount cannot be read is logged with its order number and left out. Orders whose first
   landing page Shopify does not know are counted in the read's details."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..config import config
from ..db import all_rows, now, run, tx
from ..integrations import shopify
from ..integrations.status import mark_attempt, mark_error, mark_pending, mark_success, status_of
from ..util import add_days, days_between, page_path, today as utc_today
from .brands import brand

log = logging.getLogger(__name__)

STATUS_KEY = "blog_orders"
FIRST_READ_DAYS = 60        # all Shopify shows without the read_all_orders permission
OVERLAP_DAYS = 1            # later reads start a day before the last good read
REVENUE_DAYS = 30           # the tiles show the last 30 days, today included
# /blogs/<blog>/<article>, optionally under a market prefix (/en-ca, /fr). Exactly two parts after /blogs/, so the
# blog's index (/blogs/news) and its tag pages (/blogs/news/tagged/linen) do not match.
BLOG_ARTICLE = re.compile(r"^(?:/[a-z]{2}(?:-[a-z]{2})?)?(/blogs/[^/]+/[^/]+)$", re.IGNORECASE)

OrderReader = Callable[[Any, str], "shopify.OrderListing"]


# ---------------- reading from Shopify ----------------

def sync_blog_orders(brand_id: str, read: OrderReader | None = None, today: str | None = None) -> dict:
    """Read the brand's recent orders and store the blog ones. Raises when the switch is off or Shopify is not set up,
    so the Performance tracking stage reports it; `read` and `today` are passed in by tests."""
    if not config.seo_blog_orders:
        raise RuntimeError("Blog revenue is switched off (SEO_BLOG_ORDERS).")
    b = brand(brand_id)
    if read is None and not shopify.configured(b):
        mark_pending(STATUS_KEY, brand_id, "Blog revenue needs the Shopify Admin API with the read_orders scope.")
        raise RuntimeError("Shopify Admin API is not set up for this brand.")
    since = read_since(brand_id, today or utc_today())
    mark_attempt(STATUS_KEY, brand_id, "api")
    try:
        orders = (read or shopify.list_orders_with_journey)(b, since)
        details = save_orders(brand_id, orders, orders.timezone)
        if orders.truncated:
            raise RuntimeError(f"Stopped at {len(orders)} orders (the page limit); the next read starts from {since} again.")
    except Exception as e:
        log.warning("Blog orders for %s could not be read: %s", brand_id, e)
        mark_error(STATUS_KEY, brand_id, "api", getattr(e, "message", e))
        raise
    details = {**details, "since": since, "timezone": orders.timezone}
    mark_success(STATUS_KEY, brand_id, "api", details)
    return details


def read_since(brand_id: str, today: str) -> str:
    """First day of this read: 60 days back the first time, otherwise a day before the last good read."""
    first = add_days(today, -FIRST_READ_DAYS)
    last_ok = (status_of(STATUS_KEY, brand_id) or {}).get("last_success_at")
    if not last_ok:
        return first
    return max(first, add_days(str(last_ok)[:10], -OVERLAP_DAYS))


def save_orders(brand_id: str, orders: list[dict], timezone: str) -> dict:
    """Store each blog order; remove an order that no longer counts (cancelled, test or fully refunded). Returns counts."""
    zone = _zone(timezone)
    seen = saved = removed = unknown_first = unreadable = 0
    t = now()
    with tx():
        for node in orders:
            seen += 1
            if not ((node.get("customerJourneySummary") or {}).get("firstVisit") or {}).get("landingPage"):
                unknown_first += 1
            row = blog_order(node, zone)
            if row is not None and row["amount_cents"] is None:
                log.warning("Blog order %s: the amount %r could not be read; left out", row["order_id"], row["amount"])
                unreadable += 1
                row = None
            if row is None or row["amount_cents"] <= 0:
                removed += run("DELETE FROM blog_orders WHERE brand_id = ? AND order_id = ?", brand_id, str(node.get("legacyResourceId"))).changes
                continue
            run("""INSERT INTO blog_orders (brand_id, order_id, order_day, amount_cents, currency, blog_path, arrived_on_blog, synced_at)
                   VALUES (?,?,?,?,?,?,?,?)
                   ON CONFLICT(brand_id, order_id) DO UPDATE SET order_day=excluded.order_day, amount_cents=excluded.amount_cents,
                     currency=excluded.currency, blog_path=excluded.blog_path, arrived_on_blog=excluded.arrived_on_blog, synced_at=excluded.synced_at""",
                brand_id, row["order_id"], row["order_day"], row["amount_cents"], row["currency"], row["blog_path"], int(row["arrived_on_blog"]), t)
            saved += 1
    return {"orders": seen, "blogOrders": saved, "removed": removed, "withoutFirstPage": unknown_first, "unreadableAmount": unreadable}


def blog_order(node: dict, zone: ZoneInfo) -> dict | None:
    """The row to keep for one Shopify order, or None when it is not a blog order (or is a test or cancelled order).
    amount_cents is None when Shopify's amount cannot be read, and 0 for a fully refunded order; the caller drops both."""
    if node.get("test") or node.get("cancelledAt") or not node.get("legacyResourceId") or not node.get("createdAt"):
        return None
    path, arrived = first_blog_page(node.get("customerJourneySummary"))
    if path is None:
        return None
    money = (node.get("currentTotalPriceSet") or {}).get("shopMoney") or {}
    return {"order_id": str(node["legacyResourceId"]), "order_day": business_day(node["createdAt"], zone),
            "amount": money.get("amount"), "amount_cents": to_cents(money.get("amount")), "currency": money.get("currencyCode") or "USD",
            "blog_path": path, "arrived_on_blog": arrived}


def first_blog_page(journey: dict | None) -> tuple[str | None, bool]:
    """The first blog article in the customer's journey (as a path), and whether their very first landing page was it."""
    if not journey:
        return None, False
    first = (journey.get("firstVisit") or {}).get("landingPage")
    visits = [first] + [m.get("landingPage") for m in ((journey.get("moments") or {}).get("nodes") or [])]
    for page in visits:
        path = article_path(page)
        if path:
            return path, page == first
    return None, False


def article_path(url: str | None) -> str | None:
    """/blogs/<blog>/<article> for a blog article's address (market prefix dropped, so it matches the article's own
    address), or None for anything else, including the blog's index and its tag pages."""
    if not url:
        return None
    m = BLOG_ARTICLE.match(page_path(url))
    return m.group(1) if m else None


def business_day(created_at: str, zone: ZoneInfo) -> str:
    """The store's own date for a UTC moment (YYYY-MM-DD)."""
    return datetime.fromisoformat(created_at.replace("Z", "+00:00")).astimezone(zone).date().isoformat()


def to_cents(amount: object) -> int | None:
    """Shopify's decimal string -> whole cents, rounded once; None when it is not a number."""
    try:
        return int((Decimal(str(amount)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (ArithmeticError, ValueError):
        return None


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        log.warning("Unknown store time zone %r; blog order dates use UTC", name)
        return ZoneInfo("UTC")


# ---------------- figures for the screens ----------------

def revenue_window(brand_id: str, at: datetime | None = None) -> tuple[str, str]:
    """The last 30 days, today included, in the store's own dates (its time zone as of the last good read)."""
    zone = _zone(((status_of(STATUS_KEY, brand_id) or {}).get("details") or {}).get("timezone") or "UTC")
    to = (at or datetime.now(timezone.utc)).astimezone(zone).date().isoformat()
    return add_days(to, -(REVENUE_DAYS - 1)), to


def revenue(brand_ids: list[str], at: datetime | None = None) -> dict | None:
    """Last 30 days of blog orders and their money for the brands, added together (both stores sell in USD, checked
    7 Dec 2026): each brand's share, each article's share, the 30 days before, and the money per day for the
    Overview's small chart (day 0 is the first day of each store's window). Each brand's orders are read once. None
    when no brand has had a good read yet, so the screen shows "—" rather than an unmeasured 0."""
    measured = [b for b in brand_ids if (status_of(STATUS_KEY, b) or {}).get("last_success_at")]
    if not measured:
        return None
    windows = {b: revenue_window(b, at) for b in measured}
    now, before = [], []
    for b, (frm, to) in windows.items():
        for r in all_rows("""SELECT blog_path, order_day, COUNT(*) orders, SUM(amount_cents) cents, SUM(arrived_on_blog) arrived
                             FROM blog_orders WHERE brand_id = ? AND order_day BETWEEN ? AND ? GROUP BY blog_path, order_day""",
                          b, add_days(frm, -REVENUE_DAYS), to):
            (now if r["order_day"] >= frm else before).append({**r, "brand_id": b})
    by_article = _by_brand_and_path(now, measured)
    top = max(((b, p, v) for b in measured for p, v in by_article[b].items()), key=lambda x: (x[2]["cents"], x[2]["orders"]), default=None)
    frm, to = windows[measured[0]]
    return {"from": frm, "to": to, "days": REVENUE_DAYS, "brands": measured,
            "orders": sum(r["orders"] for r in now), "cents": sum(r["cents"] for r in now),
            "arrivedOrders": sum(r["arrived"] for r in now),
            "byBrand": {b: {"orders": sum(v["orders"] for v in by_article[b].values()),
                            "cents": sum(v["cents"] for v in by_article[b].values())} for b in measured},
            "byArticle": by_article,
            "previous": {"orders": sum(r["orders"] for r in before), "cents": sum(r["cents"] for r in before)},
            "daily": _cents_by_day(now, windows),
            "topArticle": _article_for(top[0], top[1]) if top else None}


def _by_brand_and_path(rows: list[dict], brands: list[str]) -> dict[str, dict[str, dict]]:
    out: dict[str, dict[str, dict]] = {b: {} for b in brands}
    for r in rows:
        v = out[r["brand_id"]].setdefault(r["blog_path"], {"orders": 0, "cents": 0})
        v["orders"] += r["orders"]
        v["cents"] += r["cents"]
    return out


def _cents_by_day(rows: list[dict], windows: dict[str, tuple[str, str]]) -> list[int]:
    """Money per day of the window, brands added together day by day."""
    days = [0] * REVENUE_DAYS
    for r in rows:
        days[days_between(windows[r["brand_id"]][0], r["order_day"])] += r["cents"]
    return days


def orders_in_windows(brand_id: str, before_from: str, frm: str, to: str) -> dict | None:
    """Blog orders in a window (frm..to) and in the days before it (before_from..frm-1), in one read, for the blog
    conversion rate. None before the first good read, so the rate shows "—" rather than an unmeasured 0."""
    if not (status_of(STATUS_KEY, brand_id) or {}).get("last_success_at"):
        return None
    r = all_rows("""SELECT COUNT(CASE WHEN order_day >= ? THEN 1 END) orders, COUNT(CASE WHEN order_day < ? THEN 1 END) before
                    FROM blog_orders WHERE brand_id = ? AND order_day BETWEEN ? AND ?""", frm, frm, brand_id, before_from, to)[0]
    return {"orders": r["orders"], "ordersBefore": r["before"]}


def by_article(brand_id: str, frm: str, to: str) -> dict[str, dict] | None:
    """Orders and cents per blog path for one brand; None before the first good read."""
    if not (status_of(STATUS_KEY, brand_id) or {}).get("last_success_at"):
        return None
    rows = all_rows("""SELECT blog_path, COUNT(*) orders, SUM(amount_cents) cents FROM blog_orders
                       WHERE brand_id = ? AND order_day BETWEEN ? AND ? GROUP BY blog_path""", brand_id, frm, to)
    return {r["blog_path"]: {"orders": r["orders"], "cents": r["cents"]} for r in rows}


def _article_for(brand_id: str, path: str) -> dict:
    """The Flowmerce article at this path, or just the path when the article is not in Flowmerce."""
    for a in all_rows("SELECT id, title, live_url FROM articles WHERE brand_id = ? AND live_url IS NOT NULL", brand_id):
        if page_path(a["live_url"]) == path:
            return {"brand": brand_id, "path": path, "id": a["id"], "title": a["title"]}
    return {"brand": brand_id, "path": path, "id": None, "title": path.rsplit("/", 1)[-1].replace("-", " ")}

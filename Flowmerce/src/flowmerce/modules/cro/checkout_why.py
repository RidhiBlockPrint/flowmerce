"""CRO "Why checkouts are left" (Phase A, owner 17 Dec 2026; docs/plans/cro-checkout-why.md).

Where money is left in checkout and the likely reason, from what Shopify already gives, read
only: its abandoned checkouts (listed once a shopper gave an email or phone), our stored orders,
and its payment and sales reports. Nothing is stored and nothing on the stores changes.

Each group (a product, a basket size, a card brand or country, a discount code) is compared with
the REST of the store, never with a total that includes itself:

* a group is "likely" a reason when its share left is higher than the rest's beyond chance
  (a two-proportion test, Bonferroni-corrected over the groups checked together, as the basket
  analysis does), with at least MIN_BASE on each side; "less" when clearly lower; "usual"
  otherwise; "too_little" under MIN_BASE;
* a likely group's extra value is (its share - the rest's share) x its checkouts x its average
  left checkout: what is left beyond the rest's share, not every checkout holding it. One checkout
  can still sit in several groups (a product, a code and a band), so the card says the amounts
  overlap and never adds them up.

Counting: a checkout or an order is one decision, whatever its quantities. A listed checkout that
Shopify marks completed counts only as "bought later" (its order is in the orders), never as left.
Money is whole cents, rounded once at the edge; days are the store's own days; today is never
read, and at most MAX_DAYS complete days are. When the reading stops early (MAX_PAGES, Shopify's
allowance, an error) the card keeps only the days read in full, and asks the reports again for
them, so left checkouts and orders always cover the same days. The one exception is the ways to
pay: they always cover the last PAYMENT_DAYS complete days (owner, 18 Dec 2026), the same days as
"Why payments fail" (payment_failures.py), so their first answer is kept and never asked again.

Error strategy (one for the feature):
* fails loudly: nothing (an extra card; the route answers 404 while CRO_CHECKOUT_WHY is off);
* falls back quietly: abandoned checkouts, a ShopifyQL report or the time limit: the card shows
  what it has and names the missing part, and the reason goes to the log;
* only the log: Shopify's allowance waits (the shared helpers).
No customer field is ever asked for, kept or logged.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

from . import data, payments, promo_codes, shopify
from .basket_stats import corrected
from .traffic import num, run_many, since

log = logging.getLogger(__name__)

MAX_DAYS = 30  # the card reads at most the last 30 complete days (owner, 17 Dec 2026)
# "Why payments fail" (the ways to pay and Shopify's reasons) always covers the last 30 complete
# days, whatever range the page shows, so its two parts count the same days (owner, 18 Dec 2026).
PAYMENT_DAYS = 30
RECENT_DAYS = 3  # checkouts this recent may still be bought: the card says so
MIN_BASE = 30  # each side of a comparison needs this many checkouts + orders (or attempts)
CHANCE = 0.05  # a corrected chance under this is "beyond chance"
PAGE = 100  # abandoned checkouts per page: 119 of Shopify's points asked, 38 used (17 Dec 2026)
MAX_PAGES = 10  # 1,000 checkouts: about 100 days for Ridhi, so 30 days fit
TIME_LIMIT = 25.0  # seconds for all pages together; past it only the days read in full are shown
# Why a reading stopped early, as the card says it (the days shown are those read in full).
STOPPED = {
    "pages": "There were more than 1,000 checkouts, so the card shows only the days read in full.",
    "time": "Shopify was slow, so the card shows only the days read in full.",
    "failed": "Shopify stopped answering, so the card shows only the days read in full.",
}
# The report behind each part, as the card names it when it could not be read.
REPORT_PARTS = {
    "card_brands": "cards",
    "card_countries": "card countries",
    "codes": "discount codes",
    "orders_total": "discount codes",
    "ways": "ways to pay",
}
TOP = 8  # rows per reason list
# Basket bands on the subtotal after discounts, in cents: [low, high) (owner, 17 Dec 2026).
BANDS: tuple[tuple[int, int | None, str], ...] = (
    (0, 5_000, "$0-50"),
    (5_000, 10_000, "$50-100"),
    (10_000, 20_000, "$100-200"),
    (20_000, None, "$200+"),
)

# Line items: the first 20 of a cart (a longer cart is very rare; its other products are not seen).
ABANDONED_QUERY = """
query CroAbandoned($q: String!, $after: String) {
  abandonedCheckouts(first: PAGE, after: $after, query: $q, sortKey: CREATED_AT) {
    pageInfo { hasNextPage endCursor }
    nodes {
      createdAt completedAt discountCodes
      totalPriceSet { shopMoney { amount currencyCode } }
      subtotalPriceSet { shopMoney { amount } }
      lineItems(first: 20) { nodes { title product { legacyResourceId } } }
    }
  }
}
""".replace("PAGE", str(PAGE))


# ------------------------------------------------------------------------------------ the reads
@dataclass(frozen=True)
class Checkout:
    """One listed checkout as the card uses it (no customer data)."""

    day: date  # the store's own day it was started
    completed: bool
    currency: str
    total_cents: int
    subtotal_cents: int  # after discounts, before shipping and tax
    codes: tuple[str, ...]  # applied codes, as promo_codes.code_key gives them
    products: tuple[tuple[str, str], ...]  # (product key, title), each product once


def cents(amount: Any) -> int:
    """A money amount ("12.345", 12.3, None) as whole cents, rounded half up (pure)."""
    try:
        value = Decimal(str(amount if amount not in (None, "") else 0))
    except InvalidOperation:
        return 0
    return int((value * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _money(node: dict[str, Any], key: str) -> Any:
    return ((node.get(key) or {}).get("shopMoney") or {}).get("amount")


def checkout_from(node: dict[str, Any], tz: ZoneInfo) -> Checkout | None:
    """A Shopify abandoned checkout as a Checkout, or None without a start time (pure)."""
    started = data.parse_ts(node.get("createdAt"))
    if started is None:
        return None
    seen: dict[str, str] = {}
    for line in (node.get("lineItems") or {}).get("nodes") or []:
        title = str(line.get("title") or "").strip() or "Unnamed product"
        seen.setdefault(product_key(product_id(line), title), title)
    codes = tuple(
        sorted({c for c in (promo_codes.code_key(x) for x in node.get("discountCodes") or []) if c})
    )
    money = (node.get("totalPriceSet") or {}).get("shopMoney") or {}
    return Checkout(
        day=started.astimezone(tz).date(),
        completed=bool(node.get("completedAt")),
        currency=str(money.get("currencyCode") or ""),
        total_cents=cents(money.get("amount")),
        subtotal_cents=cents(_money(node, "subtotalPriceSet")),
        codes=codes,
        products=tuple(seen.items()),
    )


def product_id(line: dict[str, Any]) -> int | None:
    """A checkout line's product id, None when the product was deleted (pure)."""
    raw = (line.get("product") or {}).get("legacyResourceId")
    try:
        return int(raw) if raw not in (None, "") else None
    except TypeError, ValueError:
        return None


def product_key(pid: int | None, title: str) -> str:
    """The key a product is grouped under: its id, or for a deleted product its title, so a
    deleted product is never merged with a live one (pure)."""
    return str(pid) if pid is not None else f"deleted:{title}"


def utc_window(first: date, last: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """The store's days first..last as [start, end) moments in UTC (pure): midnight to midnight in
    the store's zone, so a daylight-saving change still gives whole local days."""
    start = datetime.combine(first, datetime.min.time(), tz).astimezone(UTC)
    end = datetime.combine(last + timedelta(days=1), datetime.min.time(), tz).astimezone(UTC)
    return start, end


def search_for(start: datetime, end: datetime) -> str:
    """Shopify's search words for checkouts started in [start, end) (pure)."""
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    return f"created_at:>='{start.strftime(fmt)}' created_at:<'{end.strftime(fmt)}'"


def read_checkouts(
    gql: shopify.Gql,
    start: datetime,
    end: datetime,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[list[dict[str, Any]], str]:
    """Every abandoned checkout started in [start, end), oldest first, page by page, and why the
    reading stopped early: "" when all were read, "pages" (MAX_PAGES), "time" (TIME_LIMIT) or
    "failed" (a later page; Shopify's own allowance wait counts as failed, as the caller asks once).
    Raises what the Shopify helper raises for the first page."""
    began = clock()
    out: list[dict[str, Any]] = []
    after: str | None = None
    for page in range(MAX_PAGES):
        if page and clock() - began > TIME_LIMIT:
            return out, "time"
        try:
            got = gql(ABANDONED_QUERY, {"q": search_for(start, end), "after": after})[
                "abandonedCheckouts"
            ]
            nodes = got.get("nodes") or []
            info = got.get("pageInfo") or {}
        except Exception as e:  # noqa: BLE001 - a later page: keep what was read, say why in the log
            if not page:
                raise
            log.warning("CRO checkout why: abandoned checkouts page %d not read: %s", page + 1, e)
            return out, "failed"
        out.extend(nodes)
        if not info.get("hasNextPage"):
            return out, ""
        after = info.get("endCursor")
    return out, "pages"


def read_in_full_until(nodes: Sequence[dict[str, Any]], tz: ZoneInfo) -> date | None:
    """After a reading that stopped early (oldest first), the last store day read in full: the
    day before the last checkout read, whose day may go on in the pages not read (pure)."""
    days = [d for d in (data.parse_ts(n.get("createdAt")) for n in nodes) if d is not None]
    return max(days).astimezone(tz).date() - timedelta(days=1) if days else None


# ------------------------------------------------------------------------------- comparing groups
def chance(a_went: int, a_of: int, b_went: int, b_of: int) -> float:
    """Two-sided chance that two shares differ this much by luck alone (a two-proportion z test),
    1.0 when either side is empty or the pooled share is 0 or 1 (pure)."""
    if a_of <= 0 or b_of <= 0:
        return 1.0
    pooled = (a_went + b_went) / (a_of + b_of)
    spread = math.sqrt(pooled * (1 - pooled) * (1 / a_of + 1 / b_of))
    if spread == 0:
        return 1.0
    z = (a_went / a_of - b_went / b_of) / spread
    return math.erfc(abs(z) / math.sqrt(2))


@dataclass(frozen=True)
class Group:
    """One group's counts: `went` of `of` (left checkouts of left + orders, or failed of attempts),
    and the value of its left checkouts in cents."""

    key: str
    label: str
    went: int
    of: int
    left_cents: int = 0


def judged(groups: Sequence[Group], total_went: int, total_of: int) -> list[dict[str, Any]]:
    """Each group against the rest of the store (pure): share, the rest's share, a verdict and,
    for a likely group, its extra value. Groups with enough on both sides are corrected together."""
    rows: list[dict[str, Any]] = []
    tested: list[tuple[int, float]] = []
    for g in groups:
        rest_went, rest_of = total_went - g.went, total_of - g.of
        row = {
            "key": g.key,
            "label": g.label,
            "went": g.went,
            "of": g.of,
            "share": _pct(g.went, g.of),
            "rest_share": _pct(rest_went, rest_of),
            "verdict": "too_little",
            "extra_cents": 0,
        }
        if g.of >= MIN_BASE and rest_of >= MIN_BASE:
            tested.append((len(rows), chance(g.went, g.of, rest_went, rest_of)))
        rows.append(row)
    for (i, _), c in zip(tested, corrected([c for _, c in tested]), strict=True):
        row, g = rows[i], groups[i]
        rest_went, rest_of = total_went - g.went, total_of - g.of
        mine, rest = g.went / g.of, rest_went / rest_of
        if c >= CHANCE:
            row["verdict"] = "usual"
        elif mine > rest:
            row["verdict"] = "likely"
            average = g.left_cents / g.went if g.went else 0
            extra = Decimal(str((mine - rest) * g.of * average))
            row["extra_cents"] = int(extra.quantize(Decimal(1), rounding=ROUND_HALF_UP))
        else:
            row["verdict"] = "less"
    order = {"likely": 0, "less": 1, "usual": 2, "too_little": 3}
    rows.sort(key=lambda r: (order[r["verdict"]], -r["extra_cents"], -r["went"]))
    return rows


def _pct(part: int, whole: int) -> float | None:
    return round(part / whole * 100, 1) if whole else None


def band_of(subtotal_cents: int) -> str:
    """The basket band a subtotal falls in: [low, high), the last open-ended (pure)."""
    for low, high, label in BANDS:
        if subtotal_cents >= low and (high is None or subtotal_cents < high):
            return label
    return BANDS[0][2]  # a negative subtotal (refund-like) counts in the smallest band


def product_groups(
    left: Sequence[Checkout], orders: Sequence[data.Order], lines: Iterable[data.Line]
) -> list[Group]:
    """Per product: left checkouts that hold it, of those plus the orders that hold it (pure)."""
    names: dict[str, str] = {}
    went: dict[str, int] = {}
    worth: dict[str, int] = {}
    for c in left:
        for pid, title in c.products:
            names.setdefault(pid, title)
            went[pid] = went.get(pid, 0) + 1
            worth[pid] = worth.get(pid, 0) + c.total_cents
    ids = {o.id for o in orders}
    bought: dict[str, set[int]] = {}
    for ln in lines:
        if ln.order_id in ids:  # a deleted product too, by its title, as on the checkouts
            key = product_key(ln.product_id, ln.title)
            names.setdefault(key, ln.title)
            bought.setdefault(key, set()).add(ln.order_id)
    keys = set(went) | set(bought)
    return [
        Group(
            k,
            names.get(k) or "Unnamed product",
            went.get(k, 0),
            went.get(k, 0) + len(bought.get(k, ())),
            worth.get(k, 0),
        )
        for k in keys
    ]


def band_groups(left: Sequence[Checkout], orders: Sequence[data.Order]) -> list[Group]:
    """Per basket band: left checkouts, of those plus orders, on the subtotal after discounts.
    An order's subtotal is today's, so a refunded order sits in a smaller band: refunds are few
    (checked 17 Dec 2026), so the bands are close but not exact."""
    out = []
    for _, _, label in BANDS:
        mine = [c for c in left if band_of(c.subtotal_cents) == label]
        sold = sum(1 for o in orders if band_of(cents(o.subtotal)) == label)
        out.append(
            Group(label, label, len(mine), len(mine) + sold, sum(c.total_cents for c in mine))
        )
    return out


def code_groups(left: Sequence[Checkout], code_rows: Sequence[dict[str, Any]]) -> list[Group]:
    """Per applied discount code: left checkouts carrying it, of those plus Shopify's orders with it
    (ShopifyQL sales by discount_code). Shopify keeps only accepted codes, so this says where a
    code is often left, never that it failed (pure)."""
    orders: dict[str, int] = {}
    for r in code_rows:
        code = promo_codes.code_key(r.get("discount_code"))
        if code:
            orders[code] = orders.get(code, 0) + int(num(r.get("orders")))
    went: dict[str, int] = {}
    worth: dict[str, int] = {}
    for c in left:
        for code in c.codes:
            went[code] = went.get(code, 0) + 1
            worth[code] = worth.get(code, 0) + c.total_cents
    return [
        Group(k, k, went.get(k, 0), went.get(k, 0) + orders.get(k, 0), worth.get(k, 0))
        for k in set(went) | set(orders)
    ]


def card_groups(rows: list[dict[str, Any]] | None, key: str, days: set[str]) -> list[Group]:
    """Failed payments per card brand or card country: unique attempts that did not succeed, of
    the unique attempts (the Payments card's base; failed attempts count every retry) (pure).
    Shopify's "Unknown ..." rows are left out: they are mostly wallet payments (Apple Pay, Shop Pay)
    that show no card, so "the rest" would compare cards with wallets (seen 17 Dec 2026)."""
    out = []
    for r in payments.summed(rows, key, days):
        if str(r["label"]).lower().startswith("unknown"):
            continue
        attempts, ok = int(r["attempts"]), int(r["successful"])
        out.append(Group(str(r["label"]), str(r["label"]), max(attempts - ok, 0), attempts))
    return out


def way_of(method: Any, wallet: Any) -> str:
    """How a payment attempt was made: its wallet (shopify_pay, apple_pay, ...), else
    "typed_card" for a card typed into the checkout, else its method (paypal). Shopify reports
    PayPal and typed cards both as wallet "None", and they fail very differently (CPC, 30 days to
    16 Dec 2026: typed cards 49% failed, PayPal 0%), so they are kept apart (pure)."""
    w = str(wallet or "").strip()
    if w and w.lower() != "none":
        return w
    m = str(method or "").strip()
    return "typed_card" if m == "credit_card" else (m or "other")


def way_groups(rows: list[dict[str, Any]] | None, days: set[str]) -> list[Group]:
    """Failed payments per way to pay: unique attempts that did not succeed, of the unique
    attempts, on the days asked (pure)."""
    acc: dict[str, list[int]] = {}
    for r in rows or []:
        if str(r.get("day") or "")[:10] not in days:
            continue
        a = acc.setdefault(way_of(r.get("payment_method"), r.get("payment_card_wallet")), [0, 0])
        a[0] += int(num(r.get("unique_payment_attempts")))
        a[1] += int(num(r.get("successful_payments")))
    return [Group(k, k, max(att - ok, 0), att) for k, (att, ok) in acc.items()]


def payment_window(today: date) -> tuple[date, date]:
    """The days "Why payments fail" covers: the last PAYMENT_DAYS complete days (pure)."""
    return today - timedelta(days=PAYMENT_DAYS), today - timedelta(days=1)


def ways_answer(rows: list[dict[str, Any]] | None, days: set[str]) -> list[dict[str, Any]] | None:
    """The ways to pay compared with each other on the days asked; None when not read (pure)."""
    if rows is None:
        return None
    groups = way_groups(rows, days)
    return judged(groups, sum(g.went for g in groups), sum(g.of for g in groups))[:TOP]


# ------------------------------------------------------------------------------------ the answer
def window(first: date, last: date, today: date) -> tuple[date, date, bool]:
    """The days the card reads: today and later left out, and at most the last MAX_DAYS; also
    whether the picked range was cut (pure). Raises ValueError when no complete day is left."""
    last = min(last, today - timedelta(days=1))
    if last < first:
        raise ValueError("Pick days before today: today's checkouts are not finished yet.")
    cut = (last - first).days + 1 > MAX_DAYS
    return (last - timedelta(days=MAX_DAYS - 1) if cut else first), last, cut


def answer(
    left_and_done: Sequence[Checkout],
    orders: Sequence[data.Order],
    lines: Iterable[data.Line],
    currency: str,
    reports: dict[str, list[dict[str, Any]] | None],
    days: set[str],
) -> dict[str, Any]:
    """The card's figures from the read pieces (pure). `left_and_done` are the listed checkouts in
    the days; those in another currency are counted, not added."""
    mine = [c for c in left_and_done if not c.currency or c.currency == currency]
    left = [c for c in mine if not c.completed]
    later = [c for c in mine if c.completed]
    paid_orders = [o for o in orders if o.cancelled_at is None]
    total_left, total_of = len(left), len(left) + len(paid_orders)
    out: dict[str, Any] = {
        "checkouts": {
            "left": total_left,
            "left_cents": sum(c.total_cents for c in left),
            "bought_later": len(later),
            "bought_later_cents": sum(c.total_cents for c in later),
            "other_currency": len(left_and_done) - len(mine),
        },
        "orders": len(paid_orders),
        "store_share": _pct(total_left, total_of),
        "shipping": {
            "orders": len(paid_orders),
            "paid": sum(1 for o in paid_orders if cents(o.shipping) > 0),
        },
        "products": judged(product_groups(left, paid_orders, lines), total_left, total_of)[:TOP],
        "bands": _in_band_order(judged(band_groups(left, paid_orders), total_left, total_of)),
        "codes": None,
        "card_brands": None,
        "card_countries": None,
    }
    if reports.get("codes") is not None and reports.get("orders_total") is not None:
        total_orders = int(sum(num(r.get("orders")) for r in reports.get("orders_total") or []))
        groups = code_groups(left, reports["codes"] or [])
        out["codes"] = (
            judged(groups, total_left, total_left + total_orders)[:TOP] if total_orders else []
        )
    for name, key in (
        ("card_brands", "payment_card_brand"),
        ("card_countries", "payment_card_bin_country"),
    ):
        if reports.get(name) is not None:
            groups = card_groups(reports[name], key, days)
            out[name] = judged(groups, sum(g.went for g in groups), sum(g.of for g in groups))[:TOP]
    return out


def _in_band_order(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {label: i for i, (_, _, label) in enumerate(BANDS)}
    return sorted(rows, key=lambda r: order[r["key"]])


def _day_set(first: date, last: date) -> set[str]:
    return {(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)}


def _wide(first: date, last: date) -> str:
    """Daily rows over a slightly wider window, as the Payments card asks: one day asked directly
    can come back empty; only the days asked are counted (pure)."""
    return (
        f"SINCE {(first - timedelta(days=2)).isoformat()} "
        f"UNTIL {(last + timedelta(days=1)).isoformat()}"
    )


def report_queries(first: date, last: date, today: date) -> dict[str, str]:
    """The ShopifyQL reads: failed payments by card brand and card country on the card's days, by
    way to pay on the last PAYMENT_DAYS complete days, and orders per discount code with the total
    (pure)."""
    wide = _wide(first, last)
    ways_wide = _wide(*payment_window(today))
    show = ", ".join(payments.METRICS)
    days = since((first, last))
    return {
        "card_brands": f"FROM payment_attempts SHOW {show} GROUP BY payment_card_brand "
        f"TIMESERIES day {wide}",
        "card_countries": f"FROM payment_attempts SHOW {show} GROUP BY payment_card_bin_country "
        f"TIMESERIES day {wide}",
        "ways": f"FROM payment_attempts SHOW {show} GROUP BY payment_method, payment_card_wallet "
        f"TIMESERIES day {ways_wide}",
        "codes": f"FROM sales SHOW orders GROUP BY discount_code {days} "
        "ORDER BY orders DESC LIMIT 1000",
        "orders_total": f"FROM sales SHOW orders {days}",
    }


Reports = tuple[dict[str, list[dict[str, Any]] | None], dict[str, str]]  # answers, errors


def _again_keeping_ways(store: str, queries: dict[str, str], read: Reports) -> Reports:
    """The reports asked again for the days read in full, keeping the ways to pay already read:
    their 30 days do not move, and asking again would spend Shopify's allowance just after a
    reading stopped, perhaps for that same allowance (reviewer, 18 Dec 2026)."""
    asked = {k: q for k, q in queries.items() if k != "ways"}
    reports, errors = run_many(store, asked)
    first_reports, first_errors = read
    kept_errors = {k: v for k, v in first_errors.items() if k == "ways"}
    return {**reports, "ways": first_reports.get("ways")}, {**errors, **kept_errors}


def checkout_why(
    store: str, first: date, last: date, tz: ZoneInfo, *, today: date
) -> dict[str, Any]:
    """The card for the store's days first..last (already complete days, at most MAX_DAYS); the
    ways to pay cover the last PAYMENT_DAYS complete days before `today`."""
    start, end = utc_window(first, last, tz)
    missing: dict[str, str] = {}
    nodes: list[dict[str, Any]] = []
    stopped = ""
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="cro-checkout-why") as pool:
        reports_job = pool.submit(run_many, store, report_queries(first, last, today))
        try:
            # asks once: Shopify's allowance wait stops the reading instead of holding the page
            nodes, stopped = read_checkouts(shopify.report_gql_for(store), start, end)
        except Exception as e:  # noqa: BLE001 - quiet fallback: the card names the missing part
            log.warning("CRO checkout why: abandoned checkouts for %s not read: %s", store, e)
            missing["checkouts"] = "Shopify's abandoned checkouts could not be read just now."
        reports, errors = reports_job.result()
    if stopped:
        log.warning("CRO checkout why: %s reading stopped early (%s)", store, stopped)
        until = read_in_full_until(nodes, tz)
        if until is None or until < first:
            missing["checkouts"] = STOPPED[stopped].replace(
                "so the card shows only the days read in full", "so no day was read in full"
            )
        else:
            last = until  # left checkouts, orders and reports all cover the days read in full
            start, end = utc_window(first, last, tz)
            missing["partial"] = STOPPED[stopped]
            queries = report_queries(first, last, today)
            reports, errors = _again_keeping_ways(store, queries, (reports, errors))
    for name, message in errors.items():
        log.warning("CRO checkout why: %s for %s not read: %s", name, store, message)
    if errors:
        parts = list(dict.fromkeys(v for k, v in REPORT_PARTS.items() if k in errors))
        said = ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]
        missing["reports"] = f"Shopify could not give the {said} just now."
    days = _day_set(first, last)
    checkouts = [
        c for c in (checkout_from(n, tz) for n in nodes) if c and c.day.isoformat() in days
    ]
    snap = data.snapshot_since(store, start)
    orders = [o for o in snap.orders if start <= o.placed_at < end]
    currency = next((o.currency for o in orders if o.currency), "USD")
    out = answer(checkouts, orders, snap.lines, currency, reports, days)
    if "checkouts" in missing:
        out["checkouts"] = None
        out["products"] = out["bands"] = out["codes"] = None
    ways_from, ways_to = payment_window(today)
    recent = max(first, last - timedelta(days=RECENT_DAYS - 1))
    return {
        **out,
        "ways": ways_answer(reports.get("ways"), _day_set(ways_from, ways_to)),
        "ways_from": ways_from.isoformat(),
        "ways_to": ways_to.isoformat(),
        "currency": currency,
        "from": first.isoformat(),
        "to": last.isoformat(),
        "recent_from": recent.isoformat(),
        "stopped": stopped,
        "read": len(nodes),
        "missing": missing,
    }

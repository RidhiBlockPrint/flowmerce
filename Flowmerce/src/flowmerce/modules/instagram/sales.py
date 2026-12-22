"""Instagram > Sales: which orders Instagram brought, and the page's figures (owner, 18 Dec 2026;
plan: docs/plans/instagram-sales-and-creator-finder.md, phase A, decision 1 = option A).

The database only counts (views ig_visit_daily and ig_visit_pages, new-database-sql/
instagram_sales.sql: orders grouped by store, the store's day and how the first visit came). Every
rule about which rows are Instagram and which orders count lives here, as plain functions with
offline tests:
- Each order is sorted once, by how Shopify recorded the buyer's FIRST visit: a sales channel named
  in SHOP_CHANNELS is the Facebook & Instagram shop; otherwise a visit from instagram.com (or a link
  tagged utm_source=instagram or ig) is Instagram ads when its utm_medium is an ad medium, else our
  own Instagram. Everything else is not Instagram.
- Test, cancelled and fully refunded orders do not count; net sales = total minus refunds, in whole
  cents of the shop's currency, rounded once. Money in two currencies is never added together.
- The shop line and the creator-code line are shown beside the Instagram total, never added into it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Final

from ..seo.section_access import FULL

INSTAGRAM_HOST: Final = "instagram.com"
INSTAGRAM_SOURCES: Final = ("instagram", "ig")
# utm_medium words that mean a paid ad (Meta's own and the ones the team has used).
AD_MEDIUMS: Final = ("paid", "ads", "cpc", "paid_social")
# The Shopify sales channel of the Facebook & Instagram shop: empty until the owner names it (plan
# decision 4: channels 2329312 and 3890849 are not identified yet). While empty, no shop line.
SHOP_CHANNELS: Final[tuple[str, ...]] = ()
INSTAGRAM_LINES: Final = ("ads", "own")
ALL_LINES: Final = (*INSTAGRAM_LINES, "shop")
PERIODS: Final = (7, 30, 90)
DEFAULT_PERIOD: Final = 30
CHART_WEEKS: Final = 13
TOP_PAGES: Final = 10
PATH_LIMIT: Final = 200
# Sections whose Full access shows money on this page (owner's decision 5).
MONEY_SECTIONS: Final = ("instagram", "home")


# --------------------------------------------------------------------------------------- the rule
def candidate_filters(shop_channels: tuple[str, ...] = SHOP_CHANNELS) -> list[str]:
    """PostgREST conditions that keep every row line_of could call Instagram or the shop (a wider
    net is fine: line_of decides). Read with or=(...), so the page never downloads every order."""
    parts = [
        f"referrer_host.like.*{INSTAGRAM_HOST}",
        f"utm_source.in.({','.join(INSTAGRAM_SOURCES)})",
    ]
    if shop_channels:
        parts.append(f"source_name.in.({','.join(shop_channels)})")
    return parts


def line_of(row: Mapping[str, Any], shop_channels: tuple[str, ...] = SHOP_CHANNELS) -> str | None:
    """'shop', 'ads' or 'own' for a grouped visit row; None when Instagram did not bring it (and for
    the day's 'all' row)."""
    if row.get("kind") == "all":
        return None
    if str(row.get("source_name") or "") in shop_channels:
        return "shop"
    if not came_from_instagram(row):
        return None
    return "ads" if str(row.get("utm_medium") or "") in AD_MEDIUMS else "own"


def came_from_instagram(row: Mapping[str, Any]) -> bool:
    """The first visit came from instagram.com (any of its hosts) or a link tagged as Instagram."""
    host = str(row.get("referrer_host") or "")
    is_host = host == INSTAGRAM_HOST or host.endswith("." + INSTAGRAM_HOST)
    return is_host or str(row.get("utm_source") or "") in INSTAGRAM_SOURCES


def counts(row: Mapping[str, Any]) -> bool:
    """Whether the row's orders count: not test orders, not cancelled, not fully refunded."""
    return not (row.get("is_test") or row.get("cancelled") or row.get("fully_refunded"))


def counted_rows(
    rows: Iterable[Mapping[str, Any]], shop_channels: tuple[str, ...] = SHOP_CHANNELS
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """The rows that count, each {store_id, day, line, orders, net_cents} with line 'all' for the
    day's every-order row; and (store id, day) of each row left out because an amount could not be
    read, for the log."""
    out: list[dict[str, Any]] = []
    unreadable: list[tuple[str, str]] = []
    for r in rows:
        line = "all" if r.get("kind") == "all" else line_of(r, shop_channels)
        if line is None or not counts(r):
            continue
        net = net_cents(r)
        if net is None:
            unreadable.append((str(r["store_id"]), str(r["day"])[:10]))
            continue
        out.append(
            {
                "store_id": str(r["store_id"]),
                "day": date.fromisoformat(str(r["day"])[:10]),
                "line": line,
                "orders": int(r.get("orders") or 0),
                "net_cents": net,
            }
        )
    return out, unreadable


def net_cents(row: Mapping[str, Any]) -> int | None:
    """Total minus refunds in whole cents, rounded once; None when the total cannot be read."""
    total = _decimal(row.get("total"))
    refunded = _decimal(row.get("refunded") or 0)
    if total is None or refunded is None:
        return None
    return int(((total - refunded) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _decimal(value: Any) -> Decimal | None:
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


# ----------------------------------------------------------------------------------------- periods
def period_days(value: Any) -> int:
    """The chosen period: 7, 30 or 90 days; anything else is the default 30."""
    try:
        days = int(value)
    except TypeError, ValueError:
        return DEFAULT_PERIOD
    return days if days in PERIODS else DEFAULT_PERIOD


def period(today: date, days: int) -> tuple[date, date]:
    """The `days` days ending today, today included."""
    return today - timedelta(days=days - 1), today


def period_before(today: date, days: int) -> tuple[date, date]:
    """The `days` days just before period(today, days)."""
    first, _ = period(today, days)
    return first - timedelta(days=days), first - timedelta(days=1)


def read_from(today: date, days: int) -> date:
    """The first day the page reads: the period before, or the chart's weeks if they go further."""
    return today - timedelta(days=max(2 * days, 7 * CHART_WEEKS) - 1)


# ----------------------------------------------------------------------------------------- figures
def figures(
    counted: Iterable[Mapping[str, Any]], store_id: str, first: date, last: date
) -> dict[str, Any]:
    """One store's figures from `first` to `last`: Instagram orders and net sales (ads + own), the
    share of all orders, and each line (the shop line is shown, never added)."""
    inside = [r for r in counted if r["store_id"] == store_id and first <= r["day"] <= last]
    lines = {line: _summed(r for r in inside if r["line"] == line) for line in ALL_LINES}
    return _with_share(lines, sum(int(r["orders"]) for r in inside if r["line"] == "all"))


def added(parts: list[dict[str, Any]]) -> dict[str, Any]:
    """Several stores' figures added. Only for stores in one currency; else see money_left_out."""
    lines = {
        line: {
            "orders": sum(p["lines"][line]["orders"] for p in parts),
            "net_cents": sum(p["lines"][line]["net_cents"] for p in parts),
        }
        for line in ALL_LINES
    }
    return _with_share(lines, sum(p["all_orders"] for p in parts))


def change(now: int, before: int) -> int | None:
    """The change from `before` to `now` in whole percent; None when there was nothing before."""
    if before <= 0:
        return None
    return percent(now - before, before)


def percent(part: int, whole: int) -> int | None:
    """part of whole in whole percent, rounded half up once; None when whole is 0."""
    if whole <= 0:
        return None
    exact = Decimal(part) * 100 / Decimal(whole)
    return int(exact.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _summed(rows: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    picked = list(rows)
    return {
        "orders": sum(int(r["orders"]) for r in picked),
        "net_cents": sum(int(r["net_cents"]) for r in picked),
    }


def _with_share(lines: dict[str, dict[str, int]], all_orders: int) -> dict[str, Any]:
    orders = sum(lines[line]["orders"] for line in INSTAGRAM_LINES)
    return {
        "orders": orders,
        "net_cents": sum(lines[line]["net_cents"] for line in INSTAGRAM_LINES),
        "all_orders": all_orders,
        "share": percent(orders, all_orders),
        "lines": lines,
    }


def money_left_out(fig: dict[str, Any]) -> dict[str, Any]:
    """The figures with their money emptied: stores in two currencies are never added together."""
    return {
        **fig,
        "net_cents": None,
        "lines": {k: {**v, "net_cents": None} for k, v in fig["lines"].items()},
    }


# ------------------------------------------------------------------------------------------- weeks
def weeks(counted: Iterable[Mapping[str, Any]], todays: Mapping[str, date]) -> list[dict[str, Any]]:
    """The last CHART_WEEKS weeks of Instagram orders, oldest first, each 7 days ending on a store's
    today ({start, ads, own}). Stores are added week by week; `start` is the first store's."""
    rows = [r for r in counted if r["line"] in INSTAGRAM_LINES]
    first_today = next(iter(todays.values()))
    out: list[dict[str, Any]] = []
    for back in range(7 * (CHART_WEEKS - 1), -1, -7):
        inside = [r for r in rows if _in_week(r, todays, back)]
        week: dict[str, Any] = {"start": (first_today - timedelta(days=back + 6)).isoformat()}
        out.append(
            week
            | {
                line: _summed(r for r in inside if r["line"] == line)["orders"]
                for line in INSTAGRAM_LINES
            }
        )
    return out


def _in_week(row: Mapping[str, Any], todays: Mapping[str, date], back: int) -> bool:
    """The row lies in the 7 days ending `back` days before its own store's today."""
    today = todays.get(row["store_id"])
    if today is None:
        return False
    day: date = row["day"]
    return today - timedelta(days=back + 6) <= day <= today - timedelta(days=back)


# ------------------------------------------------------------------------------------ landing pages
def top_pages(
    rows: Iterable[Mapping[str, Any]], shop_channels: tuple[str, ...] = SHOP_CHANNELS
) -> list[dict[str, Any]]:
    """The TOP_PAGES store pages Instagram visitors (ads and own) first opened, by counted orders,
    each {path, orders, net_cents}; ties go to the higher net sales, then the path."""
    by_path: dict[str, dict[str, Any]] = {}
    for r in rows:
        if line_of(r, shop_channels) not in INSTAGRAM_LINES or not counts(r):
            continue
        net = net_cents(r)
        if net is None:
            continue
        path = clean_path(r.get("landing_path"))
        hit = by_path.setdefault(path, {"path": path, "orders": 0, "net_cents": 0})
        hit["orders"] += int(r.get("orders") or 0)
        hit["net_cents"] += net
    ranked = sorted(by_path.values(), key=lambda p: (-p["orders"], -p["net_cents"], p["path"]))
    return ranked[:TOP_PAGES]


def clean_path(value: Any) -> str:
    """A store page's path only: no address before it, nothing after ? or #, no closing slash."""
    path = str(value or "").split("?", 1)[0].split("#", 1)[0].strip()
    if "://" in path:
        path = "/" + path.split("://", 1)[1].partition("/")[2]
    path = path.rstrip("/") or "/"
    return path[:PATH_LIMIT]


# ------------------------------------------------------------------------------------ creator codes
def code_figures(
    windows: Mapping[str, tuple[date, date]],
    rounds: Iterable[Mapping[str, Any]],
    sales: Iterable[Mapping[str, Any]],
    first: date,
    last: date,
) -> dict[str, int]:
    """Creator-code orders PLACED from `first` to `last`: a sale day counts when it lies inside the
    window of a round of the same store and code (part 2's windows, collabs.code_windows), so the
    same orders as Collaborations, counted by the day they were placed. A sale row counts once."""
    keyed = [
        (str(r["store_id"]), str(r.get("discount_code") or "").casefold(), windows[str(r["id"])])
        for r in rounds
        if str(r["id"]) in windows
    ]
    orders = net = 0
    for s in sales:
        day = date.fromisoformat(str(s["day"])[:10])
        code = str(s.get("discount_code") or "").casefold()
        if first <= day <= last and any(
            store == str(s["store_id"]) and c == code and w[0] <= day <= w[1]
            for store, c, w in keyed
        ):
            orders += int(s.get("orders") or 0)
            net += int(s.get("net_cents") or 0)
    return {"orders": orders, "net_cents": net}


# ------------------------------------------------------------------------------------------- money
def sees_money(access: Mapping[str, Any] | None) -> bool:
    """Owner's decision 5: money shows to owners and admins and to Full access on Instagram or Home.
    No access at all is the local app with nobody signed in: it shows everything."""
    if access is None:
        return True
    if access.get("role") == "admin":
        return True
    levels = access.get("levels") or {}
    return any(levels.get(section) == FULL for section in MONEY_SECTIONS)


MONEY_FIELDS: Final = frozenset(
    (
        "net_cents",
        "price_cents",
        "value_cents",
        "fee_cents",
        "worth_cents",
        "typed_cents",
        "sales_cents",
        "amazon_cents",
        "code_cents",
        "untracked_cents",
        "result_cents",
        "profit_cents",
        "left_percent",
        "gift_cost_cents",
        "cost_cents",
        "net",
    )
)


def without_money(answer: Any) -> Any:
    """The answer with every amount of money emptied (a new copy), for people who may not see it:
    code sales, a gift's price, value, fee, worth and typed cost, and what gifts brought in."""
    if isinstance(answer, dict):
        return {k: None if k in MONEY_FIELDS else without_money(v) for k, v in answer.items()}
    if isinstance(answer, list):
        return [without_money(v) for v in answer]
    return answer

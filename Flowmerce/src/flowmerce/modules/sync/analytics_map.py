"""Shopify's own reports for the analytics sync: which ShopifyQL question fills each `sq_*` table
and how each answer row becomes a table row. The same questions and row shapes as the Firebase
backend's analytics.ts (moved 15 Dec 2026), so rows from either writer are identical.

No customer data: every row is a count or a sum by day, hour, page, product, code, payment method,
search term or device. Money is kept as the shop's amount with two decimals, as the tables already
hold it (Firebase wrote them that way), rounded once here.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

ROW_LIMIT = 10_000  # one ShopifyQL answer holds at most this many rows
FINAL_AFTER_DAYS = 4  # a day older than this is final (Firebase's rule for every report)
# Shopify fills its search report in about 3 days late, some days later still: Firebase saved 3 Dec
# 2026 empty and 2 and 5 Dec part-filled (checked 15 Dec). Search days stay open for 14 days.
SEARCH_FINAL_AFTER_DAYS = 14

Row = dict[str, Any]


@dataclass(frozen=True)
class Ctx:
    """What every question and row needs: the shop's currency, the first day that is not final
    yet, and how this shop spells a human visit in `human_or_bot_session`."""

    currency: str
    final_before: str
    human: str


@dataclass(frozen=True)
class Report:
    """One `sq_*` table: its question, its row shape and the columns that make a row unique."""

    table: str
    required: bool  # a failing required table makes the run "partial"
    chunk_days: int  # days per question while loading history
    question: Callable[[str, str, Ctx], str]
    row: Callable[[Row, Ctx], Row | None]
    key: tuple[str, ...]
    humans_only: bool = False  # the question leaves bots out, so it needs Ctx.human
    landing_sales: bool = False  # orders and sales per page come from a second question
    final_after_days: int = FINAL_AFTER_DAYS  # read again until a day is this old


# ---------------------------------------------------------------------------- small readers
def day_of(v: Any) -> str | None:
    """YYYY-MM-DD from a ShopifyQL day ("2026-12-10" or "2026-12-10T00:00:00-07:00")."""
    s = "" if v is None else str(v)
    return s[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", s) else None


def num(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        n = float(v)
    except TypeError, ValueError:
        return None
    return n if math.isfinite(n) else None


def whole(v: Any) -> int | None:
    n = num(v)
    return None if n is None else _round_half_up(n)


def money(v: Any) -> float | None:
    n = num(v)
    return None if n is None else _round_half_up(n * 100) / 100


def txt(v: Any) -> str:
    return "" if v is None else str(v).strip()


def _round_half_up(n: float) -> int:
    """Rounds .5 up, as the Firebase backend (JavaScript's Math.round) did."""
    return math.floor(n + 0.5)


def add_days(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def path_of(v: Any) -> str:
    """A landing page as a path: no address, no query string ("/products/x")."""
    return re.sub(r"^https?://[^/]+", "", txt(v), flags=re.I).split("?")[0] or "/"


def dedupe(rows: list[Row], key: tuple[str, ...]) -> list[Row]:
    """Rows with the same key are merged into one, the last wins (an empty value counts)."""
    out: dict[tuple[str, ...], Row] = {}
    for r in rows:
        out[tuple("" if r.get(k) is None else str(r.get(k)) for k in key)] = r
    return list(out.values())


# ---------------------------------------------------------------------------- questions
def _question(dataset: str, show: str, by: str, since: str, until: str, where: str = "") -> str:
    filt = f" WHERE {where}" if where else ""
    return (
        f"FROM {dataset} SHOW {show}{filt} GROUP BY {by} SINCE {since} UNTIL {until} "
        f"ORDER BY day LIMIT {ROW_LIMIT}"
    )


def _humans(c: Ctx) -> str:
    return f"human_or_bot_session = '{c.human}'"


def human_check_question(spelling: str, since: str, until: str) -> str:
    """Sessions in a week with one spelling of the human value (Shopify's own reports and its
    documentation disagree on 'human' or 'Human'; the wrong one returns nothing)."""
    return (
        f"FROM sessions SHOW sessions WHERE human_or_bot_session = '{spelling}' "
        f"SINCE {since} UNTIL {until}"
    )


def landing_sales_question(since: str, until: str) -> str:
    """Orders and sales by the page the order's visit started on."""
    return (
        "FROM sales SHOW orders, total_sales GROUP BY day, order_landing_page_path "
        f"SINCE {since} UNTIL {until} ORDER BY day LIMIT {ROW_LIMIT}"
    )


def _dated(r: Row, c: Ctx, extra: Row) -> Row | None:
    day = day_of(r.get("day"))
    return {"day": day, "is_final": day < c.final_before, **extra} if day else None


# ---------------------------------------------------------------------------- row shapes
def _sales(r: Row, c: Ctx) -> Row | None:
    return _dated(
        r,
        c,
        {
            "referrer_source": txt(r.get("order_referrer_source")),
            "orders": whole(r.get("orders")),
            "gross_sales": money(r.get("gross_sales")),
            "discounts": money(r.get("discounts")),
            "returns": money(r.get("returns")),
            "net_sales": money(r.get("net_sales")),
            "shipping": money(r.get("shipping_charges")),
            "taxes": money(r.get("taxes")),
            "total_sales": money(r.get("total_sales")),
            "currency": c.currency,
        },
    )


def _sessions(r: Row, c: Ctx) -> Row | None:
    return _dated(
        r,
        c,
        {
            "device": txt(r.get("session_device_type")),
            "channel": txt(r.get("referrer_source")),
            "country": txt(r.get("session_country")),
            "region": txt(r.get("session_region")),
            "sessions": whole(r.get("sessions")),
            "sessions_with_cart": whole(r.get("sessions_with_cart_additions")),
            "sessions_reached_checkout": whole(r.get("sessions_that_reached_checkout")),
            "sessions_completed_checkout": whole(r.get("sessions_that_completed_checkout")),
            "bounce_rate": num(r.get("bounce_rate")),
        },
    )


def _sessions_hour(r: Row, _c: Ctx) -> Row | None:
    try:
        hour = datetime.fromisoformat(txt(r.get("hour")).replace("Z", "+00:00"))
    except ValueError:  # no hour, or not a moment
        return None
    if hour.tzinfo is None:  # no zone given: UTC, as on the Firebase server
        hour = hour.replace(tzinfo=UTC)
    return {
        "hour_start": hour.astimezone(UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z"),
        "sessions": whole(r.get("sessions")),
        "sessions_completed_checkout": whole(r.get("sessions_that_completed_checkout")),
    }


def _landing(r: Row, c: Ctx) -> Row | None:
    s = whole(r.get("sessions"))
    carts = whole(r.get("sessions_with_cart_additions")) or 0
    return _dated(
        r,
        c,
        {
            "page_path": path_of(r.get("landing_page_path")),
            "page_type": txt(r.get("landing_page_type")),
            "channel": txt(r.get("referrer_source")),
            "device": txt(r.get("session_device_type")),
            "sessions": s,
            "orders": 0,
            "bounce_rate": num(r.get("bounce_rate")),
            "conversion_rate": num(r.get("conversion_rate")),
            "add_to_cart_rate": _round_half_up(carts / s * 10000) / 10000 if s else None,
            "currency": c.currency,
        },
    )


def _product_sales(r: Row, c: Ctx) -> Row | None:
    pid = txt(r.get("product_id"))
    if not pid:
        return None
    return _dated(
        r,
        c,
        {
            "product_external_id": pid,
            "gross_sales": money(r.get("gross_sales")),
            "discounts": money(r.get("discounts")),
            "returns": money(r.get("returns")),
            "net_sales": money(r.get("net_sales")),
            "items_sold": whole(r.get("quantity_ordered")),
            "orders": whole(r.get("orders")),
            "currency": c.currency,
        },
    )


def _discount(r: Row, c: Ctx) -> Row | None:
    code = txt(r.get("discount_code"))
    if not code:
        return None
    return _dated(
        r,
        c,
        {
            "discount_code": code,
            "orders": whole(r.get("orders")),
            "gross_sales": money(r.get("gross_sales")),
            "discount_amount": money(r.get("discounts")),
            "net_sales": money(r.get("net_sales")),
            "average_order_value": money(r.get("average_order_value")),
            "currency": c.currency,
        },
    )


def customer_type(v: Any) -> str:
    """'new', 'returning', or '' for a value Shopify spells some other way."""
    s = txt(v).lower()
    if re.search(r"new|first", s):
        return "new"
    return "returning" if "return" in s else ""


def _customer_type(r: Row, c: Ctx) -> Row | None:
    kind = customer_type(r.get("new_or_returning_customer"))
    if not kind:
        return None
    return _dated(
        r,
        c,
        {
            "customer_type": kind,
            "orders": whole(r.get("orders")),
            "net_sales": money(r.get("net_sales")),
            "average_order_value": money(r.get("average_order_value")),
            "currency": c.currency,
        },
    )


def _payments(r: Row, c: Ctx) -> Row | None:
    method = txt(r.get("payment_method"))
    if not method:
        return None
    return _dated(
        r,
        c,
        {
            "payment_method": method,
            "attempts": whole(r.get("total_payment_attempts")),
            "successful": whole(r.get("successful_payments")),
            "failed": whole(r.get("failed_payment_attempts")),
        },
    )


def _search(r: Row, c: Ctx) -> Row | None:
    term = txt(r.get("search_query"))
    if not term:
        return None
    return _dated(
        r,
        c,
        {
            "search_term": term,
            "searches": whole(r.get("search_queries")),
            "searches_with_clicks": whole(r.get("search_queries_with_clicks")),
        },
    )


VITALS = ("lcp", "inp", "cls")


def _vitals(r: Row, c: Ctx) -> Row | None:
    counts = {
        f"{m}_{band}": whole(r.get(f"{m}_{band}_view_count"))
        for m in VITALS
        for band in ("good", "okay", "poor")
    }
    return _dated(
        r,
        c,
        {
            "device": txt(r.get("device_type")),
            "page_type": txt(r.get("page_type")),
            "page_path": txt(r.get("page_path")),
            "page_loads": whole(r.get("page_loads")),
            "lcp_p75_ms": whole(r.get("lcp_p75_ms")),
            "inp_p75_ms": whole(r.get("inp_p75_ms")),
            "cls_p75": num(r.get("p75_cls")),
            **counts,
        },
    )


SESSION_COUNTS = (
    "sessions, bounce_rate, sessions_with_cart_additions, sessions_that_reached_checkout, "
    "sessions_that_completed_checkout"
)
VITALS_SHOWN = "page_loads, lcp_p75_ms, inp_p75_ms, p75_cls, " + ", ".join(
    f"{m}_{band}_view_count" for m in VITALS for band in ("good", "okay", "poor")
)

# In the order they are read each run. sq_product_sessions_daily is NOT filled: Shopify's sessions
# report has no product dimension (checked by the Firebase team, 30 Nov 2026).
REPORTS: tuple[Report, ...] = (
    Report(
        "sq_sales_daily",
        True,
        31,
        lambda f, t, c: _question(
            "sales",
            "orders, gross_sales, discounts, returns, net_sales, shipping_charges, taxes, "
            "total_sales",
            "day, order_referrer_source",
            f,
            t,
        ),
        _sales,
        ("day", "referrer_source"),
    ),
    Report(
        "sq_sessions_daily",
        True,
        7,
        lambda f, t, c: _question(
            "sessions",
            SESSION_COUNTS,
            "day, session_device_type, referrer_source, session_country, session_region",
            f,
            t,
            _humans(c),
        ),
        _sessions,
        ("day", "device", "channel", "country", "region"),
        humans_only=True,
    ),
    Report(
        "sq_sessions_hourly",
        True,
        14,
        lambda f, t, c: (
            "FROM sessions SHOW sessions, sessions_that_completed_checkout "
            f"WHERE {_humans(c)} GROUP BY hour SINCE {f} UNTIL {t} ORDER BY hour "
            f"LIMIT {ROW_LIMIT}"
        ),
        _sessions_hour,
        ("hour_start",),
        humans_only=True,
    ),
    Report(
        "sq_landing_page_daily",
        True,
        3,
        lambda f, t, c: _question(
            "sessions",
            "sessions, bounce_rate, conversion_rate, sessions_with_cart_additions",
            "day, landing_page_path, landing_page_type, referrer_source, session_device_type",
            f,
            t,
            _humans(c),
        ),
        _landing,
        ("day", "page_path", "page_type", "channel", "device"),
        humans_only=True,
        landing_sales=True,
    ),
    Report(
        "sq_product_sales_daily",
        True,
        7,
        lambda f, t, c: _question(
            "sales",
            "orders, gross_sales, discounts, returns, net_sales, quantity_ordered",
            "day, product_id",
            f,
            t,
        ),
        _product_sales,
        ("day", "product_external_id"),
    ),
    Report(
        "sq_discount_sales_daily",
        False,
        14,
        lambda f, t, c: _question(
            "sales",
            "orders, gross_sales, discounts, net_sales, average_order_value",
            "day, discount_code",
            f,
            t,
        ),
        _discount,
        ("day", "discount_code"),
    ),
    Report(
        "sq_customer_type_daily",
        False,
        31,
        lambda f, t, c: _question(
            "sales",
            "orders, net_sales, average_order_value",
            "day, new_or_returning_customer",
            f,
            t,
        ),
        _customer_type,
        ("day", "customer_type"),
    ),
    Report(
        "sq_payments_daily",
        False,
        31,
        lambda f, t, c: _question(
            "payment_attempts",
            "total_payment_attempts, successful_payments, failed_payment_attempts",
            "day, payment_method",
            f,
            t,
        ),
        _payments,
        ("day", "payment_method"),
    ),
    # Shopify's search report counts terms and the ones that got a click; nothing more.
    Report(
        "sq_site_search_daily",
        False,
        14,
        lambda f, t, c: _question(
            "search_queries",
            "search_queries, search_queries_with_clicks",
            "day, search_query",
            f,
            t,
        ),
        _search,
        ("day", "search_term"),
        final_after_days=SEARCH_FINAL_AFTER_DAYS,
    ),
    Report(
        "sq_web_vitals_daily",
        False,
        3,
        lambda f, t, c: _question(
            "web_performance", VITALS_SHOWN, "day, device_type, page_type, page_path", f, t
        ),
        _vitals,
        ("day", "device", "page_type", "page_path"),
    ),
)


def add_landing_sales(rows: list[Row], sales_rows: list[Row]) -> list[Row]:
    """New landing-page rows with orders and sales added from the sales report.

    That report has no device or channel, so each day and page gets its orders and sales on its
    busiest row (most sessions; the first one on a tie) and 0 on the others: the page's total stays
    right."""
    totals: dict[tuple[str, str], tuple[int, float]] = {}
    for r in sales_rows:
        day = day_of(r.get("day"))
        if not day:
            continue
        k = (day, path_of(r.get("order_landing_page_path")))
        orders, sales = totals.get(k, (0, 0.0))
        totals[k] = (
            orders + (whole(r.get("orders")) or 0),
            sales + (money(r.get("total_sales")) or 0),
        )
    busiest: dict[tuple[str, str], int] = {}
    for i, r in enumerate(rows):
        k = (r["day"], r["page_path"])
        if k not in busiest or (r.get("sessions") or 0) > (rows[busiest[k]].get("sessions") or 0):
            busiest[k] = i
    top = {i: k for k, i in busiest.items()}
    out = []
    for i, r in enumerate(rows):
        orders, sales = totals.get(top[i], (0, 0.0)) if i in top else (0, 0.0)
        out.append({**r, "orders": orders, "sales": _round_half_up(sales * 100) / 100})
    return out

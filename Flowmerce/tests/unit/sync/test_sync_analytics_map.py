"""Shopify's reports for the analytics sync: the questions asked and the rows saved, matching what
the Firebase backend wrote. Made-up figures; no network."""

from __future__ import annotations

import re
from typing import Any

import pytest

from flowmerce.modules.sync.analytics_map import (
    REPORTS,
    Ctx,
    Report,
    add_landing_sales,
    customer_type,
    dedupe,
    money,
    path_of,
    whole,
)

TODAY = "2026-12-15"
CTX = Ctx("USD", "2026-12-12", "human")  # days before 12 Dec are final


def report(table: str) -> Report:
    return next(r for r in REPORTS if r.table == table)


def test_a_sales_day_keeps_money_to_the_cent_and_counts_whole_orders() -> None:
    row = report("sq_sales_daily").row(
        {
            "day": "2026-12-10",
            "order_referrer_source": " Search ",
            "orders": "3",
            "gross_sales": "120.006",
            "discounts": "-10.5",
            "returns": None,
            "net_sales": "109.5",
            "shipping_charges": "",
            "taxes": "0",
            "total_sales": "119.499",
        },
        CTX,
    )
    assert row == {
        "day": "2026-12-10",
        "is_final": True,
        "referrer_source": "Search",
        "orders": 3,
        "gross_sales": 120.01,
        "discounts": -10.5,
        "returns": None,
        "net_sales": 109.5,
        "shipping": None,
        "taxes": 0,
        "total_sales": 119.5,
        "currency": "USD",
    }


@pytest.mark.parametrize(
    ("day", "final"), [("2026-12-11", True), ("2026-12-12", False), ("2026-12-15", False)]
)
def test_a_day_is_final_only_before_the_cut_off(day: str, final: bool) -> None:
    row = report("sq_sales_daily").row({"day": day}, CTX)
    assert row is not None and row["is_final"] is final


def test_a_row_without_a_day_is_left_out() -> None:
    assert report("sq_sales_daily").row({"day": "", "orders": 1}, CTX) is None
    assert report("sq_sales_daily").row({"day": "last week"}, CTX) is None


def test_a_day_with_a_time_keeps_only_the_date() -> None:
    row = report("sq_sales_daily").row({"day": "2026-12-10T00:00:00-07:00"}, CTX)
    assert row is not None and row["day"] == "2026-12-10"


@pytest.mark.parametrize(
    ("hour", "saved"),
    [
        ("2026-12-10T05:00:00-07:00", "2026-12-10T12:00:00.000Z"),
        ("2026-12-10T23:00:00Z", "2026-12-10T23:00:00.000Z"),
        ("2026-12-10T23:00:00", "2026-12-10T23:00:00.000Z"),  # no zone: UTC, as in Firebase
    ],
)
def test_an_hour_is_saved_in_utc(hour: str, saved: str) -> None:
    row = report("sq_sessions_hourly").row({"hour": hour, "sessions": "4"}, CTX)
    assert row == {"hour_start": saved, "sessions": 4, "sessions_completed_checkout": None}


def test_an_hour_that_is_not_a_moment_is_left_out() -> None:
    assert report("sq_sessions_hourly").row({"hour": "", "sessions": 4}, CTX) is None


@pytest.mark.parametrize(
    ("page", "path"),
    [
        ("https://ridhiblockprint.com/products/quilt?utm_source=fb", "/products/quilt"),
        ("/collections/all?page=2", "/collections/all"),
        ("", "/"),
        (None, "/"),
    ],
)
def test_a_landing_page_is_saved_as_its_path(page: str | None, path: str) -> None:
    assert path_of(page) == path


def test_a_landing_page_row_has_its_add_to_cart_rate() -> None:
    shape = report("sq_landing_page_daily").row
    row = shape({"day": "2026-12-10", "sessions": "3", "sessions_with_cart_additions": "1"}, CTX)
    assert row is not None and row["add_to_cart_rate"] == 0.3333 and row["orders"] == 0
    empty = shape({"day": "2026-12-10", "sessions": "0", "sessions_with_cart_additions": "0"}, CTX)
    assert empty is not None and empty["add_to_cart_rate"] is None


def landing(path: str, sessions: int, device: str = "mobile") -> dict[str, Any]:
    return {"day": "2026-12-10", "page_path": path, "device": device, "sessions": sessions}


def test_page_sales_go_on_the_busiest_row_so_the_page_total_stays_right() -> None:
    rows = [landing("/a", 2, "desktop"), landing("/a", 9), landing("/b", 1)]
    sales = [
        {
            "day": "2026-12-10",
            "order_landing_page_path": "https://x.com/a?x=1",
            "orders": 1,
            "total_sales": "50.10",
        },
        {"day": "2026-12-10", "order_landing_page_path": "/a", "orders": 2, "total_sales": "20"},
    ]
    out = add_landing_sales(rows, sales)
    assert [(r["orders"], r["sales"]) for r in out] == [(0, 0), (3, 70.1), (0, 0)]
    assert rows[1].get("sales") is None  # the rows handed in are not changed


def test_on_a_tie_the_first_busiest_row_gets_the_sales() -> None:
    out = add_landing_sales(
        [landing("/a", 5, "desktop"), landing("/a", 5)],
        [{"day": "2026-12-10", "order_landing_page_path": "/a", "orders": 1, "total_sales": 9}],
    )
    assert [r["orders"] for r in out] == [1, 0]


def test_a_page_with_no_sales_gets_zero() -> None:
    out = add_landing_sales([landing("/a", 5)], [])
    assert (out[0]["orders"], out[0]["sales"]) == (0, 0)


@pytest.mark.parametrize(
    ("value", "kind"),
    [("New", "new"), ("First-time", "new"), ("Returning", "returning"), ("", ""), ("?", "")],
)
def test_customer_type_spellings(value: str, kind: str) -> None:
    assert customer_type(value) == kind


@pytest.mark.parametrize(
    ("table", "blank"),
    [
        ("sq_product_sales_daily", "product_id"),
        ("sq_discount_sales_daily", "discount_code"),
        ("sq_customer_type_daily", "new_or_returning_customer"),
        ("sq_payments_daily", "payment_method"),
        ("sq_site_search_daily", "search_query"),
    ],
)
def test_a_row_without_its_name_is_left_out(table: str, blank: str) -> None:
    assert report(table).row({"day": "2026-12-10", blank: " "}, CTX) is None


def test_web_vitals_keep_every_band() -> None:
    row = report("sq_web_vitals_daily").row(
        {
            "day": "2026-12-10",
            "lcp_good_view_count": "7",
            "cls_poor_view_count": "1",
            "p75_cls": "0.05",
        },
        CTX,
    )
    assert row is not None and (row["lcp_good"], row["cls_poor"], row["cls_p75"]) == (7, 1, 0.05)
    assert {"inp_okay", "lcp_poor", "cls_good"} <= row.keys()


def test_rows_with_the_same_key_are_merged_last_wins() -> None:
    rows: list[dict[str, Any]] = [
        {"day": "d", "code": "A", "n": 1},
        {"day": "d", "code": "A", "n": 2},
        {"day": "d", "code": None, "n": 3},
        {"day": "d", "code": "", "n": 4},
    ]
    assert dedupe(rows, ("day", "code")) == [
        {"day": "d", "code": "A", "n": 2},
        {"day": "d", "code": "", "n": 4},
    ]


def test_numbers_round_half_up_as_firebase_did() -> None:
    assert (whole("2.5"), whole("3.49"), whole("abc"), whole(None)) == (3, 3, None, None)
    assert (money("0.125"), money("nan"), money("")) == (0.13, None, None)


def test_every_question_asks_for_its_span_and_the_tables_are_the_firebase_ten() -> None:
    assert [r.table for r in REPORTS] == [
        "sq_sales_daily",
        "sq_sessions_daily",
        "sq_sessions_hourly",
        "sq_landing_page_daily",
        "sq_product_sales_daily",
        "sq_discount_sales_daily",
        "sq_customer_type_daily",
        "sq_payments_daily",
        "sq_site_search_daily",
        "sq_web_vitals_daily",
    ]
    for r in REPORTS:
        q = r.question("2026-12-01", "2026-12-07", CTX)
        assert "SINCE 2026-12-01 UNTIL 2026-12-07" in q, r.table
        assert "LIMIT 10000" in q, r.table


def test_visitor_questions_leave_bots_out_with_the_shops_own_spelling() -> None:
    ctx = Ctx("USD", "2026-12-12", "Human")
    for r in REPORTS:
        q = r.question("2026-12-01", "2026-12-07", ctx)
        assert ("human_or_bot_session = 'Human'" in q) is r.humans_only, r.table


@pytest.mark.parametrize("word", ["customer_name", "email", "phone", "address", "customer_id"])
def test_no_question_asks_about_a_person(word: str) -> None:
    for r in REPORTS:
        assert not re.search(word, r.question("2026-12-01", "2026-12-07", CTX)), r.table


# ------------------------------------------------------------------ every report, pinned (15 Dec)
# Copied from the Firebase backend's analytics.ts (TABLES), so a changed question, key, chunk or
# column is caught. Each made-up answer gives every column a different value.
H = "WHERE human_or_bot_session = 'human' "
TAIL = "SINCE 2026-12-01 UNTIL 2026-12-07 ORDER BY day LIMIT 10000"
PINNED: dict[str, tuple[str, tuple[str, ...], int, bool]] = {
    "sq_sales_daily": (
        "FROM sales SHOW orders, gross_sales, discounts, returns, net_sales, shipping_charges, "
        f"taxes, total_sales GROUP BY day, order_referrer_source {TAIL}",
        ("day", "referrer_source"),
        31,
        True,
    ),
    "sq_sessions_daily": (
        "FROM sessions SHOW sessions, bounce_rate, sessions_with_cart_additions, "
        f"sessions_that_reached_checkout, sessions_that_completed_checkout {H}GROUP BY day, "
        f"session_device_type, referrer_source, session_country, session_region {TAIL}",
        ("day", "device", "channel", "country", "region"),
        7,
        True,
    ),
    "sq_sessions_hourly": (
        f"FROM sessions SHOW sessions, sessions_that_completed_checkout {H}GROUP BY hour "
        "SINCE 2026-12-01 UNTIL 2026-12-07 ORDER BY hour LIMIT 10000",
        ("hour_start",),
        14,
        True,
    ),
    "sq_landing_page_daily": (
        "FROM sessions SHOW sessions, bounce_rate, conversion_rate, sessions_with_cart_additions "
        f"{H}GROUP BY day, landing_page_path, landing_page_type, referrer_source, "
        f"session_device_type {TAIL}",
        ("day", "page_path", "page_type", "channel", "device"),
        3,
        True,
    ),
    "sq_product_sales_daily": (
        "FROM sales SHOW orders, gross_sales, discounts, returns, net_sales, quantity_ordered "
        f"GROUP BY day, product_id {TAIL}",
        ("day", "product_external_id"),
        7,
        True,
    ),
    "sq_discount_sales_daily": (
        "FROM sales SHOW orders, gross_sales, discounts, net_sales, average_order_value "
        f"GROUP BY day, discount_code {TAIL}",
        ("day", "discount_code"),
        14,
        False,
    ),
    "sq_customer_type_daily": (
        f"FROM sales SHOW orders, net_sales, average_order_value GROUP BY day, "
        f"new_or_returning_customer {TAIL}",
        ("day", "customer_type"),
        31,
        False,
    ),
    "sq_payments_daily": (
        "FROM payment_attempts SHOW total_payment_attempts, successful_payments, "
        f"failed_payment_attempts GROUP BY day, payment_method {TAIL}",
        ("day", "payment_method"),
        31,
        False,
    ),
    "sq_site_search_daily": (
        "FROM search_queries SHOW search_queries, search_queries_with_clicks "
        f"GROUP BY day, search_query {TAIL}",
        ("day", "search_term"),
        14,
        False,
    ),
    "sq_web_vitals_daily": (
        "FROM web_performance SHOW page_loads, lcp_p75_ms, inp_p75_ms, p75_cls, "
        "lcp_good_view_count, lcp_okay_view_count, lcp_poor_view_count, inp_good_view_count, "
        "inp_okay_view_count, inp_poor_view_count, cls_good_view_count, cls_okay_view_count, "
        f"cls_poor_view_count GROUP BY day, device_type, page_type, page_path {TAIL}",
        ("day", "device", "page_type", "page_path"),
        3,
        False,
    ),
}


@pytest.mark.parametrize("table", list(PINNED))
def test_each_report_asks_exactly_what_firebase_asked(table: str) -> None:
    question, key, chunk, required = PINNED[table]
    r = report(table)
    assert r.question("2026-12-01", "2026-12-07", CTX) == question
    assert (r.key, r.chunk_days, r.required) == (key, chunk, required)
    assert r.landing_sales is (table == "sq_landing_page_daily")
    assert r.final_after_days == (14 if table == "sq_site_search_daily" else 4)


DAY = {"day": "2026-12-05"}
FINAL = {"day": "2026-12-05", "is_final": True}
SHAPES: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "sq_sessions_daily": (
        DAY
        | {
            "session_device_type": "mobile",
            "referrer_source": "Social",
            "session_country": "US",
            "session_region": "Texas",
            "sessions": 50,
            "sessions_with_cart_additions": 9,
            "sessions_that_reached_checkout": 7,
            "sessions_that_completed_checkout": 3,
            "bounce_rate": 0.41,
        },
        FINAL
        | {
            "device": "mobile",
            "channel": "Social",
            "country": "US",
            "region": "Texas",
            "sessions": 50,
            "sessions_with_cart": 9,
            "sessions_reached_checkout": 7,
            "sessions_completed_checkout": 3,
            "bounce_rate": 0.41,
        },
    ),
    "sq_landing_page_daily": (
        DAY
        | {
            "landing_page_path": "/products/q",
            "landing_page_type": "Product",
            "referrer_source": "Search",
            "session_device_type": "desktop",
            "sessions": 8,
            "bounce_rate": 0.5,
            "conversion_rate": 0.125,
            "sessions_with_cart_additions": 2,
        },
        FINAL
        | {
            "page_path": "/products/q",
            "page_type": "Product",
            "channel": "Search",
            "device": "desktop",
            "sessions": 8,
            "orders": 0,
            "bounce_rate": 0.5,
            "conversion_rate": 0.125,
            "add_to_cart_rate": 0.25,
            "currency": "USD",
        },
    ),
    "sq_product_sales_daily": (
        DAY
        | {
            "product_id": "gid://shopify/Product/1",
            "gross_sales": 100,
            "discounts": -11,
            "returns": -12,
            "net_sales": 77,
            "quantity_ordered": 5,
            "orders": 4,
        },
        FINAL
        | {
            "product_external_id": "gid://shopify/Product/1",
            "gross_sales": 100,
            "discounts": -11,
            "returns": -12,
            "net_sales": 77,
            "items_sold": 5,
            "orders": 4,
            "currency": "USD",
        },
    ),
    "sq_discount_sales_daily": (
        DAY
        | {
            "discount_code": "WINTER10",
            "orders": 6,
            "gross_sales": 300,
            "discounts": -30,
            "net_sales": 270,
            "average_order_value": 45,
        },
        FINAL
        | {
            "discount_code": "WINTER10",
            "orders": 6,
            "gross_sales": 300,
            "discount_amount": -30,
            "net_sales": 270,
            "average_order_value": 45,
            "currency": "USD",
        },
    ),
    "sq_customer_type_daily": (
        DAY
        | {
            "new_or_returning_customer": "Returning",
            "orders": 3,
            "net_sales": 210,
            "average_order_value": 70,
        },
        FINAL
        | {
            "customer_type": "returning",
            "orders": 3,
            "net_sales": 210,
            "average_order_value": 70,
            "currency": "USD",
        },
    ),
    "sq_payments_daily": (
        DAY
        | {
            "payment_method": "card",
            "total_payment_attempts": 12,
            "successful_payments": 10,
            "failed_payment_attempts": 2,
        },
        FINAL | {"payment_method": "card", "attempts": 12, "successful": 10, "failed": 2},
    ),
    "sq_site_search_daily": (
        DAY | {"search_query": "quilt", "search_queries": 9, "search_queries_with_clicks": 4},
        FINAL | {"search_term": "quilt", "searches": 9, "searches_with_clicks": 4},
    ),
    "sq_web_vitals_daily": (
        DAY
        | {
            "device_type": "mobile",
            "page_type": "Home",
            "page_path": "/",
            "page_loads": 90,
            "lcp_p75_ms": 2100,
            "inp_p75_ms": 180,
            "p75_cls": 0.04,
            "lcp_good_view_count": 1,
            "lcp_okay_view_count": 2,
            "lcp_poor_view_count": 3,
            "inp_good_view_count": 4,
            "inp_okay_view_count": 5,
            "inp_poor_view_count": 6,
            "cls_good_view_count": 7,
            "cls_okay_view_count": 8,
            "cls_poor_view_count": 9,
        },
        FINAL
        | {
            "device": "mobile",
            "page_type": "Home",
            "page_path": "/",
            "page_loads": 90,
            "lcp_p75_ms": 2100,
            "inp_p75_ms": 180,
            "cls_p75": 0.04,
            "lcp_good": 1,
            "lcp_okay": 2,
            "lcp_poor": 3,
            "inp_good": 4,
            "inp_okay": 5,
            "inp_poor": 6,
            "cls_good": 7,
            "cls_okay": 8,
            "cls_poor": 9,
        },
    ),
}


@pytest.mark.parametrize("table", list(SHAPES))
def test_each_report_row_keeps_every_column_in_its_place(table: str) -> None:
    answer, saved = SHAPES[table]
    assert report(table).row(answer, CTX) == saved

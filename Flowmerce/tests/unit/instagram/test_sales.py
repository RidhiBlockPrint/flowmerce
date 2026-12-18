"""Instagram > Sales rules (sales.py): which grouped order rows are Instagram ads, our own Instagram
or the shop, which orders count, the periods, the figures, the weeks, landing pages, creator codes
and who sees money. Plain functions, no database."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from flowmerce.modules.instagram import sales

RIDHI, CPC = "store-ridhi", "store-cpc"
TODAY = date(2026, 12, 18)


def visit(**changes: Any) -> dict[str, Any]:
    """One grouped row of ig_visit_daily: a day's orders with one way of arriving."""
    row: dict[str, Any] = {
        "store_id": RIDHI,
        "day": "2026-12-18",
        "kind": "visit",
        "referrer_host": "instagram.com",
        "utm_source": None,
        "utm_medium": None,
        "source_name": "web",
        "is_test": False,
        "cancelled": False,
        "fully_refunded": False,
        "currency": "USD",
        "orders": 1,
        "total": "100.00",
        "refunded": "0",
    }
    return row | changes


def all_orders(day: str = "2026-12-18", orders: int = 10, store: str = RIDHI) -> dict[str, Any]:
    """The day's every-order row (kind all)."""
    return visit(
        kind="all", day=day, orders=orders, store_id=store, referrer_host=None, total="1000"
    )


def counted(*rows: dict[str, Any]) -> list[dict[str, Any]]:
    return sales.counted_rows(rows)[0]


# ------------------------------------------------------------------------------- which line
def test_a_visit_from_instagram_without_ad_tags_is_our_own_instagram() -> None:
    assert sales.line_of(visit()) == "own"


@pytest.mark.parametrize("host", ["l.instagram.com", "www.instagram.com", "instagram.com"])
def test_every_instagram_host_counts(host: str) -> None:
    assert sales.line_of(visit(referrer_host=host)) == "own"


@pytest.mark.parametrize("host", ["notinstagram.com", "instagram.com.evil.example", "facebook.com"])
def test_a_host_that_only_looks_like_instagram_does_not(host: str) -> None:
    assert sales.line_of(visit(referrer_host=host)) is None


@pytest.mark.parametrize("medium", ["paid", "ads", "cpc", "paid_social"])
def test_an_instagram_visit_with_an_ad_medium_is_instagram_ads(medium: str) -> None:
    # Our Meta ads say utm_source=facebook even on Instagram; the visible referrer says Instagram.
    assert sales.line_of(visit(utm_source="facebook", utm_medium=medium)) == "ads"


def test_meta_placement_tag_ig_with_paid_is_instagram_ads_even_when_the_referrer_is_hidden() -> (
    None
):
    row = visit(referrer_host=None, utm_source="ig", utm_medium="paid")
    assert sales.line_of(row) == "ads"


@pytest.mark.parametrize("source", ["instagram", "ig"])
def test_a_tagged_bio_or_story_link_is_our_own_instagram(source: str) -> None:
    row = visit(referrer_host=None, utm_source=source, utm_medium="social")
    assert sales.line_of(row) == "own"


def test_a_facebook_ad_click_is_not_instagram() -> None:
    row = visit(referrer_host="facebook.com", utm_source="facebook", utm_medium="paid")
    assert sales.line_of(row) is None


def test_an_order_with_no_recorded_visit_is_not_instagram() -> None:
    assert sales.line_of(visit(referrer_host=None)) is None


def test_the_days_all_orders_row_is_never_an_instagram_line() -> None:
    assert sales.line_of(visit(kind="all")) is None


def test_the_shop_channel_wins_over_the_referrer_once_it_is_named() -> None:
    row = visit(source_name="2329312")
    assert sales.line_of(row) == "own", "no shop line while the channel is not named"
    assert sales.line_of(row, ("2329312",)) == "shop"


def test_the_days_every_order_row_is_no_line() -> None:
    assert sales.line_of(all_orders()) is None


def test_the_reading_net_is_at_least_as_wide_as_the_rule() -> None:
    assert sales.candidate_filters() == [
        "referrer_host.like.*instagram.com",
        "utm_source.in.(instagram,ig)",
    ]
    assert sales.candidate_filters(("2329312", "3890849"))[-1] == "source_name.in.(2329312,3890849)"


# ------------------------------------------------------------------------------- which orders count
@pytest.mark.parametrize("mark", ["is_test", "cancelled", "fully_refunded"])
def test_test_cancelled_and_fully_refunded_orders_do_not_count(mark: str) -> None:
    assert sales.counts(visit()) is True
    assert sales.counts(visit(**{mark: True})) is False
    assert counted(visit(**{mark: True})) == []


def test_net_sales_are_the_total_minus_refunds_in_whole_cents() -> None:
    assert sales.net_cents(visit(total="120.50", refunded="20.25")) == 10025
    assert sales.net_cents(visit(total="0.005", refunded="0")) == 1, "half a cent rounds up, once"
    assert sales.net_cents(visit(total="10", refunded=None)) == 1000


@pytest.mark.parametrize("total", [None, "", "abc", "NaN", "Infinity"])
def test_a_row_whose_amount_cannot_be_read_is_left_out_and_named(total: Any) -> None:
    rows, unreadable = sales.counted_rows([visit(total=total), visit(orders=2)])
    assert [r["orders"] for r in rows] == [2]
    assert unreadable == [(RIDHI, "2026-12-18")]


def test_counted_rows_keep_the_all_row_and_drop_rows_that_are_not_instagram() -> None:
    rows = counted(all_orders(), visit(), visit(referrer_host="google.com"))
    assert [r["line"] for r in rows] == ["all", "own"]
    assert rows[1]["day"] == date(2026, 12, 18)


# ------------------------------------------------------------------------------------- periods
@pytest.mark.parametrize(("given", "days"), [("7", 7), ("90", 90), (30, 30), ("14", 30), ("x", 30)])
def test_the_period_is_7_30_or_90_days(given: Any, days: int) -> None:
    assert sales.period_days(given) == days


def test_a_period_ends_today_and_the_one_before_ends_the_day_before_it() -> None:
    assert sales.period(TODAY, 7) == (date(2026, 12, 12), TODAY)
    assert sales.period_before(TODAY, 7) == (date(2026, 12, 5), date(2026, 12, 11))


def test_a_period_across_a_month_end() -> None:
    assert sales.period(date(2026, 3, 1), 30) == (date(2026, 1, 31), date(2026, 3, 1))


def test_the_page_reads_the_chart_weeks_or_both_periods_whichever_is_longer() -> None:
    assert sales.read_from(TODAY, 7) == date(2026, 9, 19), "13 weeks: the chart's first day"
    assert sales.read_from(TODAY, 90) == date(2026, 6, 22), "180 days back"


# ------------------------------------------------------------------------------------- figures
def test_the_figures_add_ads_and_own_and_give_the_share_of_all_orders() -> None:
    rows = counted(
        all_orders(orders=20),
        visit(orders=3, total="300"),
        visit(utm_source="facebook", utm_medium="paid", orders=2, total="150.50"),
    )
    fig = sales.figures(rows, RIDHI, TODAY, TODAY)
    assert (fig["orders"], fig["net_cents"], fig["all_orders"], fig["share"]) == (5, 45050, 20, 25)
    assert fig["lines"]["ads"] == {"orders": 2, "net_cents": 15050}
    assert fig["lines"]["own"] == {"orders": 3, "net_cents": 30000}


def test_the_shop_line_is_shown_but_never_added_to_the_instagram_total() -> None:
    rows = sales.counted_rows([visit(source_name="2329312", orders=4)], ("2329312",))[0]
    fig = sales.figures(rows, RIDHI, TODAY, TODAY)
    assert fig["lines"]["shop"]["orders"] == 4
    assert fig["orders"] == 0


def test_figures_keep_to_their_store_and_their_days() -> None:
    rows = counted(
        visit(day="2026-12-11"), visit(day="2026-12-12"), visit(store_id=CPC, day="2026-12-12")
    )
    assert sales.figures(rows, RIDHI, date(2026, 12, 12), TODAY)["orders"] == 1


def test_no_orders_gives_zero_and_no_share() -> None:
    fig = sales.figures([], RIDHI, TODAY, TODAY)
    assert (fig["orders"], fig["net_cents"], fig["share"]) == (0, 0, None)


def test_change_is_whole_percent_and_none_when_nothing_came_before() -> None:
    assert sales.change(15, 10) == 50
    assert sales.change(5, 10) == -50
    assert sales.change(5, 0) is None
    assert sales.percent(1, 3) == 33
    assert sales.percent(1, 8) == 13, "12.5 rounds half up"


def test_two_stores_add_orders_and_money_and_work_out_the_share_again() -> None:
    a = sales.figures(counted(all_orders(orders=10), visit(orders=5)), RIDHI, TODAY, TODAY)
    b = sales.figures(
        counted(all_orders(orders=30, store=CPC), visit(store_id=CPC, orders=5)), CPC, TODAY, TODAY
    )
    both = sales.added([a, b])
    assert (both["orders"], both["all_orders"], both["share"]) == (10, 40, 25)
    assert both["net_cents"] == 20000


def test_money_in_two_currencies_is_never_added() -> None:
    fig = sales.money_left_out(sales.figures(counted(visit()), RIDHI, TODAY, TODAY))
    assert fig["net_cents"] is None
    assert all(line["net_cents"] is None for line in fig["lines"].values())
    assert fig["orders"] == 1


# --------------------------------------------------------------------------------------- weeks
def test_thirteen_weeks_oldest_first_each_ending_on_the_stores_today() -> None:
    rows = counted(
        visit(day="2026-12-18"),
        visit(day="2026-12-12", utm_medium="paid"),
        visit(day="2026-12-11"),
        visit(day="2026-09-19"),
        visit(day="2026-09-18"),
    )
    weeks = sales.weeks(rows, {RIDHI: TODAY})
    assert len(weeks) == 13
    assert weeks[-1] == {"start": "2026-12-12", "ads": 1, "own": 1}
    assert weeks[-2]["own"] == 1
    assert weeks[0] == {"start": "2026-09-19", "ads": 0, "own": 1}, "18 Sep is before the chart"


def test_weeks_add_stores_each_on_its_own_today() -> None:
    # CPC's today is still 17 Dec (Phoenix), so its 17 Dec order is in its last week.
    rows = counted(visit(day="2026-12-18"), visit(store_id=CPC, day="2026-12-17"))
    weeks = sales.weeks(rows, {RIDHI: TODAY, CPC: date(2026, 12, 17)})
    assert weeks[-1]["own"] == 2


def test_weeks_leave_out_the_shop_line_and_the_all_row() -> None:
    rows = sales.counted_rows([all_orders(), visit(source_name="2329312")], ("2329312",))[0]
    assert sales.weeks(rows, {RIDHI: TODAY})[-1] == {"start": "2026-12-12", "ads": 0, "own": 0}


# ------------------------------------------------------------------------------- landing pages
def page(path: Any, **changes: Any) -> dict[str, Any]:
    return visit(landing_path=path, **changes)


def test_the_top_pages_rank_by_orders_then_money_then_path() -> None:
    rows = [
        page("/products/quilt", orders=3),
        page("/products/runner", orders=3, total="200"),
        page("/", orders=5),
        page("/products/quilt", orders=1),
    ]
    ranked = sales.top_pages(rows)
    assert [(p["path"], p["orders"]) for p in ranked] == [
        ("/", 5),
        ("/products/quilt", 4),
        ("/products/runner", 3),
    ]


def test_top_pages_keep_ten_and_only_instagram_orders_that_count() -> None:
    rows = [page(f"/p/{i}", orders=20 - i) for i in range(12)]
    rows += [page("/facebook", referrer_host="facebook.com", orders=99)]
    rows += [page("/cancelled", cancelled=True, orders=99)]
    ranked = sales.top_pages(rows)
    assert len(ranked) == 10
    assert {p["path"] for p in ranked}.isdisjoint({"/facebook", "/cancelled"})


@pytest.mark.parametrize(
    ("given", "path"),
    [
        ("/products/quilt?utm_source=ig&fbclid=abc", "/products/quilt"),
        ("https://ridhiblockprint.com/collections/all/#top", "/collections/all"),
        ("https://ridhiblockprint.com", "/"),
        ("", "/"),
        (None, "/"),
        ("/" + "a" * 300, "/" + "a" * 199),
    ],
)
def test_a_landing_path_keeps_the_path_only(given: Any, path: str) -> None:
    assert sales.clean_path(given) == path


# ------------------------------------------------------------------------------- creator codes
def test_creator_codes_count_by_the_day_the_order_was_placed_inside_the_window() -> None:
    rounds = [{"id": "r1", "store_id": RIDHI, "discount_code": "LINEN15"}]
    windows = {"r1": (date(2026, 11, 1), date(2026, 12, 30))}
    sold = [
        {
            "store_id": RIDHI,
            "day": "2026-12-15",
            "discount_code": "linen15",
            "orders": 2,
            "net_cents": 5000,
        },
        {
            "store_id": RIDHI,
            "day": "2026-12-01",
            "discount_code": "LINEN15",
            "orders": 9,
            "net_cents": 9000,
        },
        {
            "store_id": CPC,
            "day": "2026-12-15",
            "discount_code": "LINEN15",
            "orders": 7,
            "net_cents": 7000,
        },
    ]
    got = sales.code_figures(windows, rounds, sold, date(2026, 12, 12), TODAY)
    assert got == {"orders": 2, "net_cents": 5000}


def test_a_code_day_outside_every_window_does_not_count() -> None:
    rounds = [
        {"id": "r1", "store_id": RIDHI, "discount_code": "A"},
        {"id": "r2", "store_id": RIDHI, "discount_code": "B"},
    ]
    windows = {"r1": (date(2026, 10, 1), date(2026, 12, 13)), "r2": (date(2026, 12, 16), TODAY)}
    sold = [
        {"store_id": RIDHI, "day": "2026-12-14", "discount_code": "A", "orders": 1, "net_cents": 1},
        {"store_id": RIDHI, "day": "2026-12-14", "discount_code": "B", "orders": 1, "net_cents": 1},
        {"store_id": RIDHI, "day": "2026-12-16", "discount_code": "B", "orders": 3, "net_cents": 3},
    ]
    assert sales.code_figures(windows, rounds, sold, date(2026, 12, 12), TODAY)["orders"] == 3


def test_two_rounds_with_one_code_count_a_sale_once() -> None:
    rounds = [
        {"id": "r1", "store_id": RIDHI, "discount_code": "A"},
        {"id": "r2", "store_id": RIDHI, "discount_code": "A"},
    ]
    windows = {"r1": (date(2026, 12, 1), TODAY), "r2": (date(2026, 12, 10), TODAY)}
    sold = [
        {"store_id": RIDHI, "day": "2026-12-15", "discount_code": "A", "orders": 4, "net_cents": 40}
    ]
    assert sales.code_figures(windows, rounds, sold, date(2026, 12, 12), TODAY)["orders"] == 4


# ------------------------------------------------------------------------------------- money
@pytest.mark.parametrize(
    ("access", "sees"),
    [
        (None, True),
        ({"role": "admin", "levels": {}}, True),
        ({"role": "viewer", "levels": {"instagram": "full"}}, True),
        ({"role": "viewer", "levels": {"instagram": "view", "home": "full"}}, True),
        ({"role": "viewer", "levels": {"instagram": "view", "home": "view"}}, False),
        ({"role": "viewer", "levels": {"ads": "full"}}, False),
    ],
)
def test_money_shows_to_full_access_on_instagram_or_home(access: Any, sees: bool) -> None:
    assert sales.sees_money(access) is sees


def test_without_money_empties_every_amount_and_keeps_the_counts() -> None:
    answer = {
        "brands": {"ridhi": {"now": {"orders": 3, "net_cents": 900}}},
        "pages": [{"path": "/", "orders": 1, "net_cents": 5}],
    }
    out = sales.without_money(answer)
    assert out["brands"]["ridhi"]["now"] == {"orders": 3, "net_cents": None}
    assert out["pages"][0] == {"path": "/", "orders": 1, "net_cents": None}
    assert answer["brands"]["ridhi"]["now"]["net_cents"] == 900, "the given answer is not changed"

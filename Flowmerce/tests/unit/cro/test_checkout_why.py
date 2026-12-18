"""CRO "Why checkouts are left" (owner, 17 Dec 2026; docs/plans/cro-checkout-why.md): the counting,
the comparisons with the rest of the store, money in cents, the store's own days and the reading
limits. No network: Shopify, the reports and the stored orders are stand-ins."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import api as cro_api
from flowmerce.modules.cro import checkout_why as cw
from flowmerce.modules.cro import data
from flowmerce.modules.cro import service as cro_service
from flowmerce.modules.seo.util import HttpError

NY = ZoneInfo("America/New_York")
TODAY = date(2026, 12, 17)  # the store's today in these tests: 16 Dec is the last complete day


def node(
    created: str = "2026-12-10T15:00:00Z",
    completed: str | None = None,
    total: str = "100.00",
    subtotal: str = "90.00",
    currency: str = "USD",
    codes: tuple[str, ...] = (),
    lines: tuple[tuple[str | None, str], ...] = (("11", "Red tablecloth"),),
) -> dict[str, Any]:
    return {
        "createdAt": created,
        "completedAt": completed,
        "discountCodes": list(codes),
        "totalPriceSet": {"shopMoney": {"amount": total, "currencyCode": currency}},
        "subtotalPriceSet": {"shopMoney": {"amount": subtotal}},
        "lineItems": {
            "nodes": [
                {"title": t, "product": {"legacyResourceId": pid} if pid else None}
                for pid, t in lines
            ]
        },
    }


def order(
    oid: int, subtotal: float = 90.0, shipping: float = 0.0, cancelled: bool = False
) -> data.Order:
    at = datetime(2026, 12, 10, 15, tzinfo=UTC)
    return data.Order(
        id=oid,
        name=f"#{oid}",
        placed_at=at,
        cancelled_at=at if cancelled else None,
        financial_status="paid",
        currency="USD",
        total=subtotal + shipping,
        subtotal=subtotal,
        discounts=0.0,
        shipping=shipping,
        tax=0.0,
        refunded=0.0,
    )


def line(oid: int, pid: int | None, title: str = "Red tablecloth") -> data.Line:
    return data.Line(
        order_id=oid,
        placed_at=datetime(2026, 12, 10, 15, tzinfo=UTC),
        product_id=pid,
        title=title,
        product_type="",
        tags="",
        quantity=3,
        unit_price=30.0,
    )


# ------------------------------------------------------------------------------------- money
@pytest.mark.parametrize(
    ("amount", "want"),
    [("12.345", 1235), ("0.005", 1), ("12.344", 1234), (12.3, 1230), (None, 0), ("", 0), ("x", 0)],
)
def test_money_is_whole_cents_rounded_half_up_once(amount: Any, want: int) -> None:
    assert cw.cents(amount) == want


# ---------------------------------------------------------------------------- one checkout
def test_a_checkout_keeps_each_product_once_and_codes_as_keys() -> None:
    c = cw.checkout_from(
        node(
            codes=("cyber20", " CYBER20 ", ""), lines=(("11", "Red"), ("11", "Red"), ("12", "Blue"))
        ),
        NY,
    )
    assert c is not None
    assert c.products == (("11", "Red"), ("12", "Blue"))
    assert c.codes == ("CYBER20",)
    assert (c.total_cents, c.subtotal_cents, c.completed) == (10_000, 9_000, False)


def test_a_deleted_product_is_kept_apart_by_its_title_never_merged_with_a_live_one() -> None:
    c = cw.checkout_from(node(lines=((None, "Old runner"), ("11", "Old runner"))), NY)
    assert c is not None
    assert c.products == (("deleted:Old runner", "Old runner"), ("11", "Old runner"))


def test_a_checkout_without_a_start_time_is_left_out() -> None:
    assert cw.checkout_from(node(created=""), NY) is None


def test_the_day_is_the_stores_own_day_not_utcs() -> None:
    # 03:00 UTC on 1 Dec is still 30 Nov in New York
    c = cw.checkout_from(node(created="2026-12-01T03:00:00Z"), NY)
    assert c is not None and c.day == date(2026, 11, 30)


# ------------------------------------------------------------------------------ the store's days
def test_the_window_runs_midnight_to_midnight_in_the_stores_zone() -> None:
    start, end = cw.utc_window(date(2026, 12, 1), date(2026, 12, 31), NY)
    assert start == datetime(2026, 12, 1, 5, tzinfo=UTC)
    assert end == datetime(2027, 1, 1, 5, tzinfo=UTC)  # the last day of the month is whole


def test_the_day_the_clocks_change_is_25_hours_long() -> None:
    start, end = cw.utc_window(date(2026, 11, 1), date(2026, 11, 1), NY)
    assert (start, end) == (
        datetime(2026, 11, 1, 4, tzinfo=UTC),
        datetime(2026, 11, 2, 5, tzinfo=UTC),
    )


def test_shopify_is_asked_for_the_window_exactly() -> None:
    q = cw.search_for(datetime(2026, 12, 1, 5, tzinfo=UTC), datetime(2026, 12, 2, 5, tzinfo=UTC))
    assert q == "created_at:>='2026-12-01T05:00:00Z' created_at:<'2026-12-02T05:00:00Z'"


@pytest.mark.parametrize(
    ("first", "last", "want"),
    [
        # today (17 Dec) is never read
        (date(2026, 12, 10), date(2026, 12, 17), (date(2026, 12, 10), date(2026, 12, 16), False)),
        # exactly 30 complete days are kept whole
        (date(2026, 11, 17), date(2026, 12, 16), (date(2026, 11, 17), date(2026, 12, 16), False)),
        # 31 days: the last 30
        (date(2026, 11, 16), date(2026, 12, 16), (date(2026, 11, 17), date(2026, 12, 16), True)),
    ],
)
def test_the_card_reads_complete_days_and_at_most_30(
    first: date, last: date, want: tuple[date, date, bool]
) -> None:
    assert cw.window(first, last, date(2026, 12, 17)) == want


def test_a_range_of_only_today_is_refused_plainly() -> None:
    with pytest.raises(ValueError, match="before today"):
        cw.window(date(2026, 12, 17), date(2026, 12, 17), date(2026, 12, 17))


# ------------------------------------------------------------------------------------ reading
def pages(*sizes: int, more_after_last: bool = False) -> Any:
    calls: list[dict[str, Any]] = []

    def gql(_q: str, v: dict[str, Any]) -> dict[str, Any]:
        i = len(calls)
        calls.append(v)
        last = i == len(sizes) - 1
        return {
            "abandonedCheckouts": {
                "nodes": [node()] * sizes[i],
                "pageInfo": {"hasNextPage": more_after_last or not last, "endCursor": f"c{i}"},
            }
        }

    return gql, calls


def test_every_page_is_read_with_the_cursor_of_the_one_before() -> None:
    gql, calls = pages(100, 100, 7)
    got, stopped = cw.read_checkouts(
        gql, datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 2, tzinfo=UTC)
    )
    assert (len(got), stopped) == (207, "")
    assert [c["after"] for c in calls] == [None, "c0", "c1"]


def test_the_page_limit_stops_the_reading_and_says_not_all() -> None:
    gql, calls = pages(*([100] * cw.MAX_PAGES), more_after_last=True)
    got, stopped = cw.read_checkouts(
        gql, datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 2, tzinfo=UTC)
    )
    assert (len(calls), len(got), stopped) == (cw.MAX_PAGES, 100 * cw.MAX_PAGES, "pages")


def test_the_time_limit_stops_the_reading_after_the_page_in_hand() -> None:
    gql, calls = pages(100, 100, 100)
    ticks = iter([0.0, cw.TIME_LIMIT + 1])
    got, stopped = cw.read_checkouts(
        gql,
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 2, tzinfo=UTC),
        clock=lambda: next(ticks),
    )
    assert (len(calls), len(got), stopped) == (1, 100, "time")


def test_a_later_page_failing_keeps_what_was_read() -> None:
    gql, _ = pages(100, 100)

    def flaky(q: str, v: dict[str, Any]) -> dict[str, Any]:
        if v["after"]:
            raise RuntimeError("Shopify said no")
        return gql(q, v)  # type: ignore[no-any-return]

    got, stopped = cw.read_checkouts(
        flaky, datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 2, tzinfo=UTC)
    )
    assert (len(got), stopped) == (100, "failed")


def test_the_first_page_failing_is_raised() -> None:
    def broken(_q: str, _v: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("Shopify said no")

    with pytest.raises(RuntimeError):
        cw.read_checkouts(
            broken, datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 2, tzinfo=UTC)
        )


# ------------------------------------------------------------------------- comparing groups
def test_a_group_is_compared_with_the_rest_of_the_store_not_with_a_total_holding_itself() -> None:
    (row,) = cw.judged([cw.Group("a", "A", 30, 60)], 40, 100)
    assert (row["share"], row["rest_share"]) == (50.0, 25.0)


def test_under_30_on_a_side_is_too_little_to_judge() -> None:
    (row,) = cw.judged([cw.Group("a", "A", 20, 29)], 300, 1100)
    assert row["verdict"] == "too_little"
    (row,) = cw.judged([cw.Group("a", "A", 20, 30)], 40, 59)  # the rest has 29
    assert row["verdict"] == "too_little"


def test_a_group_left_clearly_more_is_likely_with_its_extra_value() -> None:
    # 36 of 100 left against 264 of 1000 for the rest: chance about 4%
    (row,) = cw.judged([cw.Group("a", "A", 36, 100, 36 * 10_000)], 300, 1100)
    assert row["verdict"] == "likely"
    # (0.36 - 0.264) x 100 checkouts x $100 average = $960
    assert row["extra_cents"] == 96_000


def test_checking_two_groups_at_once_needs_stronger_evidence() -> None:
    a, b = cw.Group("a", "A", 36, 100, 360_000), cw.Group("b", "B", 26, 100)
    rows = cw.judged([a, b], 300, 1100)
    assert {r["key"]: r["verdict"] for r in rows}["a"] == "usual"  # 4% x 2 checks = 8%


def test_a_group_left_clearly_less_is_marked_less_with_no_extra_value() -> None:
    (row,) = cw.judged([cw.Group("a", "A", 5, 100, 50_000)], 300, 1100)
    assert (row["verdict"], row["extra_cents"]) == ("less", 0)


def test_likely_groups_come_first_biggest_extra_value_first() -> None:
    rows = cw.judged(
        [
            cw.Group("small", "S", 48, 100, 48 * 1_000),
            cw.Group("usual", "U", 26, 100),
            cw.Group("big", "B", 42, 100, 42 * 10_000),
        ],
        400,
        2000,
    )
    assert [r["key"] for r in rows][:2] == ["big", "small"]


def test_chance_is_one_when_a_side_is_empty_or_nothing_differs() -> None:
    assert cw.chance(0, 0, 5, 10) == 1.0
    assert cw.chance(0, 10, 0, 10) == 1.0
    assert cw.chance(5, 10, 5, 10) == 1.0


@pytest.mark.parametrize(
    ("cents", "band"),
    [
        (0, "$0-50"),
        (4_999, "$0-50"),
        (5_000, "$50-100"),
        (19_999, "$100-200"),
        (20_000, "$200+"),
        (-500, "$0-50"),
    ],
)
def test_basket_bands_include_their_low_edge_only(cents: int, band: str) -> None:
    assert cw.band_of(cents) == band


# ------------------------------------------------------------------------------- the answer
def checkouts(*nodes: dict[str, Any]) -> list[cw.Checkout]:
    return [c for c in (cw.checkout_from(n, NY) for n in nodes) if c]


def test_a_checkout_bought_later_is_never_counted_as_left_too() -> None:
    out = cw.answer(
        checkouts(node(), node(completed="2026-12-10T16:00:00Z", total="50.00")),
        [order(1)],
        [line(1, 11)],
        "USD",
        {},
        set(),
    )
    assert out["checkouts"] == {
        "left": 1,
        "left_cents": 10_000,
        "bought_later": 1,
        "bought_later_cents": 5_000,
        "other_currency": 0,
    }
    (product,) = out["products"]
    assert (product["went"], product["of"]) == (1, 2)  # 1 left + 1 order, not 2 + 1


def test_another_currency_is_counted_not_added() -> None:
    out = cw.answer(checkouts(node(), node(currency="EUR")), [], [], "USD", {}, set())
    assert (out["checkouts"]["left"], out["checkouts"]["other_currency"]) == (1, 1)


def test_cancelled_orders_are_left_out() -> None:
    out = cw.answer([], [order(1), order(2, cancelled=True)], [], "USD", {}, set())
    assert out["orders"] == 1


def test_products_count_checkouts_and_orders_not_units() -> None:
    out = cw.answer(
        checkouts(node()),
        [order(1), order(2)],
        [line(1, 11), line(1, 11), line(2, 11)],
        "USD",
        {},
        set(),
    )
    (product,) = out["products"]
    assert (product["went"], product["of"]) == (1, 3)


def test_nothing_left_still_answers() -> None:
    out = cw.answer([], [], [], "USD", {}, set())
    assert out["checkouts"]["left"] == 0 and out["store_share"] is None
    assert out["products"] == [] and [b["went"] for b in out["bands"]] == [0, 0, 0, 0]


def test_shipping_is_taken_from_orders() -> None:
    out = cw.answer(
        [], [order(1), order(2, shipping=9.5), order(3, shipping=0.001)], [], "USD", {}, set()
    )
    assert out["shipping"] == {"orders": 3, "paid": 1}  # 0.001 rounds to 0 cents


def test_codes_compare_left_checkouts_with_shopifys_orders_with_the_code() -> None:
    out = cw.answer(
        checkouts(node(codes=("CYBER20",)), node()),
        [],
        [],
        "USD",
        {
            "codes": [
                {"discount_code": "cyber20", "orders": 9},
                {"discount_code": "", "orders": 50},
            ],
            "orders_total": [{"orders": 59}],
        },
        set(),
    )
    (code,) = out["codes"]
    assert (code["key"], code["went"], code["of"]) == ("CYBER20", 1, 10)


def test_a_missing_report_leaves_its_part_empty() -> None:
    out = cw.answer([], [], [], "USD", {"codes": None, "card_brands": None}, set())
    assert out["codes"] is None and out["card_brands"] is None


def test_card_failures_are_unique_attempts_that_did_not_succeed_on_the_days_asked() -> None:
    rows = [
        {
            "day": "2026-12-10",
            "payment_card_brand": "Visa",
            "unique_payment_attempts": 40,
            "successful_payments": 30,
            "failed_payment_attempts": 25,
        },
        {
            "day": "2026-12-09",
            "payment_card_brand": "Visa",
            "unique_payment_attempts": 99,
            "successful_payments": 0,
            "failed_payment_attempts": 99,
        },
    ]
    (g,) = cw.card_groups(rows, "payment_card_brand", {"2026-12-10"})
    assert (g.went, g.of) == (10, 40)


def test_shopifys_unknown_card_rows_are_left_out_so_cards_are_not_compared_with_wallets() -> None:
    rows = [
        {
            "day": "2026-12-10",
            "payment_card_bin_country": "US",
            "unique_payment_attempts": 650,
            "successful_payments": 605,
        },
        {
            "day": "2026-12-10",
            "payment_card_bin_country": "Unknown Credit Card Country",
            "unique_payment_attempts": 261,
            "successful_payments": 258,
        },
    ]
    assert [g.key for g in cw.card_groups(rows, "payment_card_bin_country", {"2026-12-10"})] == [
        "US"
    ]


def test_card_reports_ask_a_slightly_wider_window_and_codes_the_exact_days() -> None:
    q = cw.report_queries(date(2026, 12, 1), date(2026, 12, 16), TODAY)
    assert "SINCE 2026-11-29 UNTIL 2026-12-17" in q["card_brands"]
    assert "GROUP BY payment_card_bin_country" in q["card_countries"]
    assert "SINCE 2026-12-01 UNTIL 2026-12-16" in q["codes"]


def test_a_way_to_pay_is_its_wallet_else_a_typed_card_else_its_method() -> None:
    # Shopify gives PayPal and typed cards both wallet "None"; they fail very differently
    assert cw.way_of("credit_card", "shopify_pay") == "shopify_pay"
    assert cw.way_of("credit_card", "None") == "typed_card"
    assert cw.way_of("credit_card", None) == "typed_card"
    assert cw.way_of("paypal", "None") == "paypal"
    assert cw.way_of("cardserver_token", "shopify_installments") == "shopify_installments"
    assert cw.way_of(None, "") == "other"


def test_ways_to_pay_count_failed_attempts_on_the_days_asked_and_typed_cards_stand_out() -> None:
    def r(day: str, method: str, wallet: str, att: int, ok: int) -> dict[str, Any]:
        return {
            "day": day,
            "payment_method": method,
            "payment_card_wallet": wallet,
            "unique_payment_attempts": att,
            "successful_payments": ok,
        }

    rows = [
        r("2026-12-10", "credit_card", "shopify_pay", 667, 660),
        r("2026-12-10", "credit_card", "None", 95, 48),
        r("2026-12-10", "paypal", "None", 54, 54),
        r("2026-12-09", "credit_card", "None", 999, 0),  # a day not asked
        r("2026-12-10", "credit_card", "apple_pay", 3, 5),  # more successes than attempts: 0
    ]
    groups = {g.key: (g.went, g.of) for g in cw.way_groups(rows, {"2026-12-10"})}
    assert groups == {
        "shopify_pay": (7, 667),
        "typed_card": (47, 95),
        "paypal": (0, 54),
        "apple_pay": (0, 3),
    }
    ways = cw.ways_answer(rows, {"2026-12-10"})
    assert ways is not None
    assert ways[0]["key"] == "typed_card" and ways[0]["verdict"] == "likely"
    assert cw.ways_answer(None, {"2026-12-10"}) is None  # not read: the tiles stay hidden


def test_ways_to_pay_ask_the_wider_window_grouped_by_method_and_wallet() -> None:
    # one day picked on the page: the ways to pay still ask the last 30 complete days (18 Dec)
    q = cw.report_queries(date(2026, 12, 16), date(2026, 12, 16), TODAY)["ways"]
    assert "GROUP BY payment_method, payment_card_wallet" in q
    assert "SINCE 2026-11-15 UNTIL 2026-12-17" in q  # 17 Nov - 16 Dec, two days wider before


def test_the_payment_days_are_the_30_complete_days_before_today() -> None:
    assert cw.payment_window(date(2026, 12, 18)) == (date(2026, 11, 18), date(2026, 12, 17))
    # across the end of a month and a year: today never counted
    assert cw.payment_window(date(2027, 1, 1)) == (date(2026, 12, 2), date(2026, 12, 31))


def test_the_ways_to_pay_cover_the_30_days_whatever_days_are_picked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def r(day: str, att: int, ok: int) -> dict[str, Any]:
        return {
            "day": day,
            "payment_method": "credit_card",
            "payment_card_wallet": "None",
            "unique_payment_attempts": att,
            "successful_payments": ok,
        }

    rows = [
        r("2026-11-16", 50, 0),  # the day before the 30 days: left out
        r("2026-11-17", 10, 6),  # the first of the 30 days
        r("2026-12-16", 9, 9),  # the last complete day, the one picked on the page
        r("2026-12-17", 70, 0),  # today: left out
    ]
    monkeypatch.setattr(cw, "run_many", lambda store, queries: ({k: rows for k in queries}, {}))
    monkeypatch.setattr(cw.shopify, "report_gql_for", lambda store: None)
    monkeypatch.setattr(cw, "read_checkouts", lambda gql, start, end: ([], ""))
    monkeypatch.setattr(cw.data, "snapshot_since", lambda store, since: fake_snapshot())
    out = cw.checkout_why("RBP", date(2026, 12, 16), date(2026, 12, 16), NY, today=TODAY)
    assert (out["ways_from"], out["ways_to"]) == ("2026-11-17", "2026-12-16")
    (typed,) = out["ways"]
    assert (typed["went"], typed["of"]) == (4, 19)
    assert (out["from"], out["to"]) == ("2026-12-16", "2026-12-16")  # the rest keeps the page's day


def test_unreadable_checkouts_empty_their_parts_and_say_so(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_gql(_store: str) -> Any:
        raise RuntimeError("no token")

    monkeypatch.setattr(cw.shopify, "report_gql_for", no_gql)
    monkeypatch.setattr(cw, "run_many", lambda store, queries: ({k: [] for k in queries}, {}))
    snap = data.Snapshot(
        "RBP",
        (order(1),),
        (line(1, 11),),
        datetime(2026, 12, 17, tzinfo=UTC),
        datetime(2026, 10, 1, tzinfo=UTC),
    )
    monkeypatch.setattr(cw.data, "snapshot_since", lambda store, since: snap)
    out = cw.checkout_why("RBP", date(2026, 12, 1), date(2026, 12, 16), NY, today=TODAY)
    assert set(out["missing"]) == {"checkouts"}
    assert out["checkouts"] is None and out["products"] is None and out["bands"] is None
    assert out["orders"] == 1 and out["recent_from"] == "2026-12-14"


def test_switched_off_the_route_answers_404(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CRO_CHECKOUT_WHY", raising=False)
    monkeypatch.setattr(cro_api, "require_perm", lambda request, perm: None)
    with pytest.raises(HttpError) as e:
        cro_api.checkout_why(None, "ridhi")  # type: ignore[arg-type]
    assert e.value.status == 404 and e.value.code == "switched_off"


def test_a_reading_stopped_early_keeps_the_last_day_before_the_last_checkout_read() -> None:
    nodes = [
        node(created="2026-12-05T15:00:00Z"),
        node(created="2026-12-10T03:00:00Z"),
    ]  # 9 Dec in NY
    assert cw.read_in_full_until(nodes, NY) == date(2026, 12, 8)
    assert cw.read_in_full_until([], NY) is None


def test_a_deleted_product_counts_its_orders_too_by_its_title() -> None:
    out = cw.answer(
        checkouts(node(lines=((None, "Old runner"),))),
        [order(1)],
        [line(1, None, "Old runner")],
        "USD",
        {},
        set(),
    )
    (product,) = out["products"]
    assert (product["key"], product["went"], product["of"]) == ("deleted:Old runner", 1, 2)


def test_codes_are_missing_when_the_orders_total_could_not_be_read() -> None:
    out = cw.answer([], [], [], "USD", {"codes": [], "orders_total": None}, set())
    assert out["codes"] is None


def fake_snapshot(*orders: data.Order) -> data.Snapshot:
    return data.Snapshot(
        "RBP", orders, (), datetime(2026, 12, 17, tzinfo=UTC), datetime(2026, 10, 1, tzinfo=UTC)
    )


def placed(oid: int, at: datetime) -> data.Order:
    o = order(oid)
    return data.Order(**{**o.__dict__, "placed_at": at})


def test_a_reading_stopped_early_shows_only_days_read_in_full_for_everything(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[dict[str, str]] = []

    def reports(store: str, queries: dict[str, str]) -> Any:
        asked.append(queries)
        return {k: [] for k in queries}, {}

    nodes = [node(created="2026-12-03T15:00:00Z"), node(created="2026-12-10T15:00:00Z")]
    monkeypatch.setattr(cw, "run_many", reports)
    monkeypatch.setattr(cw.shopify, "report_gql_for", lambda store: None)
    monkeypatch.setattr(cw, "read_checkouts", lambda gql, start, end: (nodes, "pages"))
    snap = fake_snapshot(
        placed(1, datetime(2026, 12, 5, 15, tzinfo=UTC)),
        placed(2, datetime(2026, 12, 12, 15, tzinfo=UTC)),
    )
    monkeypatch.setattr(cw.data, "snapshot_since", lambda store, since: snap)
    out = cw.checkout_why("RBP", date(2026, 12, 1), date(2026, 12, 16), NY, today=TODAY)
    assert (out["to"], out["stopped"], out["orders"]) == ("2026-12-09", "pages", 1)
    assert out["checkouts"]["left"] == 1  # the 10 Dec checkout is past the days read in full
    assert "UNTIL 2026-12-09" in asked[-1]["codes"] and len(asked) == 2
    # the ways to pay are not asked again: their 30 days do not move (reviewer, 18 Dec 2026)
    assert "ways" in asked[0] and "ways" not in asked[-1]
    assert out["ways"] == []  # the first answer kept (it had no rows)
    assert out["missing"] == {"partial": cw.STOPPED["pages"]}


def test_a_reading_stopped_before_any_full_day_shows_no_comparisons(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cw, "run_many", lambda store, queries: ({k: [] for k in queries}, {}))
    monkeypatch.setattr(cw.shopify, "report_gql_for", lambda store: None)
    monkeypatch.setattr(
        cw,
        "read_checkouts",
        lambda gql, start, end: ([node(created="2026-12-01T15:00:00Z")], "time"),
    )
    monkeypatch.setattr(cw.data, "snapshot_since", lambda store, since: fake_snapshot())
    out = cw.checkout_why("RBP", date(2026, 12, 1), date(2026, 12, 16), NY, today=TODAY)
    assert out["checkouts"] is None and out["products"] is None
    assert "no day was read in full" in out["missing"]["checkouts"]


def test_orders_are_counted_from_the_first_moment_up_to_but_not_at_the_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cw, "run_many", lambda store, queries: ({k: [] for k in queries}, {}))
    monkeypatch.setattr(cw.shopify, "report_gql_for", lambda store: None)
    monkeypatch.setattr(cw, "read_checkouts", lambda gql, start, end: ([], ""))
    start, end = cw.utc_window(date(2026, 12, 1), date(2026, 12, 2), NY)
    snap = fake_snapshot(placed(1, start), placed(2, end))
    monkeypatch.setattr(cw.data, "snapshot_since", lambda store, since: snap)
    out = cw.checkout_why("RBP", date(2026, 12, 1), date(2026, 12, 2), NY, today=TODAY)
    assert out["orders"] == 1


def test_a_ways_report_that_failed_first_is_still_named_after_a_stopped_reading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reports(store: str, queries: dict[str, str]) -> Any:
        failed = {k: "Shopify said no" for k in queries if k == "ways"}
        return {k: (None if k in failed else []) for k in queries}, failed

    monkeypatch.setattr(cw, "run_many", reports)
    monkeypatch.setattr(cw.shopify, "report_gql_for", lambda store: None)
    nodes = [node(created="2026-12-03T15:00:00Z"), node(created="2026-12-10T15:00:00Z")]
    monkeypatch.setattr(cw, "read_checkouts", lambda gql, start, end: (nodes, "time"))
    monkeypatch.setattr(cw.data, "snapshot_since", lambda store, since: fake_snapshot())
    out = cw.checkout_why("RBP", date(2026, 12, 1), date(2026, 12, 16), NY, today=TODAY)
    assert out["ways"] is None
    assert out["missing"]["reports"] == "Shopify could not give the ways to pay just now."


def test_failed_reports_are_named_once_each(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cw,
        "run_many",
        lambda store, queries: (
            {k: None for k in queries},
            {k: "Shopify said no" for k in queries},
        ),
    )
    monkeypatch.setattr(cw.shopify, "report_gql_for", lambda store: None)
    monkeypatch.setattr(cw, "read_checkouts", lambda gql, start, end: ([], ""))
    monkeypatch.setattr(cw.data, "snapshot_since", lambda store, since: fake_snapshot())
    out = cw.checkout_why("RBP", date(2026, 12, 1), date(2026, 12, 2), NY, today=TODAY)
    assert out["missing"] == {
        "reports": "Shopify could not give the cards, card countries, discount codes and ways to "
        "pay just now."
    }


def test_an_answer_with_a_part_missing_is_not_kept_but_a_full_one_is(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []
    answers = [{"missing": {"reports": "x"}}, {"missing": {}}, {"missing": {"reports": "y"}}]

    def fake(store: str, first: date, last: date, tz: ZoneInfo, *, today: date) -> dict[str, Any]:
        calls.append(1)
        return answers[len(calls) - 1]

    p = SimpleNamespace(current_days=[date(2026, 11, 2), date(2026, 11, 3)])
    monkeypatch.setattr(
        cro_service, "_plan", lambda brand, rq: ("RBP", NY, datetime(2026, 12, 17, tzinfo=UTC), p)
    )
    monkeypatch.setattr(cro_service.checkout_why, "checkout_why", fake)
    rq = cro_service.RangeQuery()
    assert cro_service.checkout_why_card("ridhi", rq)["missing"] == {"reports": "x"}
    assert cro_service.checkout_why_card("ridhi", rq)["missing"] == {}
    assert cro_service.checkout_why_card("ridhi", rq)["missing"] == {}  # kept: not asked again
    assert len(calls) == 2

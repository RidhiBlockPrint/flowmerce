"""What gifts count for and what they brought in (gift_money.py; owner, 22 Dec 2026, part 4):
which gifts count, on which day, their worth, a cost typed by hand, and the result. Made-up data."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from flowmerce.modules.instagram import gift_money as money

NEW_YORK, PHOENIX = "America/New_York", "America/Phoenix"
LEFT = {"tracking_number": "9400A", "shipped_at": "2026-12-20T12:00:00+00:00"}


def gift(**changes: Any) -> dict[str, Any]:
    """A real gift of two quilts at 99.00 with a fee of 8.45."""
    return {
        "mode": "live",
        "state": "with_amazon",
        "items": [{"quantity": 2, "price_cents": 9900, "currency": "USD"}],
        "fee_cents": 845,
        "currency": "USD",
        "accepted_at": "2026-12-20T12:00:00+00:00",
        "created_at": "2026-12-20T11:00:00+00:00",
        **changes,
    }


def cost(cents: int = 5000, currency: str = "USD") -> dict[str, Any]:
    return {"gift_cost_cents": cents, "currency": currency}


def sold(cents: int, orders: int = 1) -> dict[str, Any]:
    return {"clicks": 10, "purchases": orders, "units": orders, "sales_cents": cents}


def line(orders: Any = (), typed: Any = (), amazon: Any = (), code: Any = None, **how: Any) -> Any:
    asked = {"tracked": True, "cost_known": True, "left_percent": None, **how}
    return money.result_line(list(orders), list(typed), amazon, code, **asked)


# ------------------------------------------------------------------------------ which gifts count
@pytest.mark.parametrize(
    ("order", "parcels", "counts"),
    [
        (gift(), [], True),
        (gift(), [{"order_status": "PROCESSING"}], True),
        (gift(mode="test", state="test"), [], False),
        (gift(state="checking"), [], False),
        (gift(state="not_sent"), [], False),
        (gift(state="cancelling"), [], True),
        (gift(state="cancelled"), [], False),
        (gift(state="cancelled"), [LEFT], False),  # a tracking number made before the cancel
        (gift(), [{"order_status": "Cancelled"}], False),
        (gift(), [{"order_status": "UNFULFILLABLE"}], False),
        (gift(state="problem"), [], False),
    ],
)
def test_a_gift_counts_only_when_amazon_ships_it(order: Any, parcels: Any, counts: bool) -> None:
    assert money.counts(order, parcels) is counts


@pytest.mark.parametrize("status", ["LOST", "RETURNED", "UNDELIVERABLE"])
def test_a_gift_that_left_counts_even_when_lost_or_returned(status: str) -> None:
    gone = {**LEFT, "tracking_status": status, "order_status": "COMPLETEPARTIALLED"}

    assert money.counts(gift(state="problem"), [gone]) is True


# ----------------------------------------------------------------------------------- the sent day
def test_the_sent_day_is_the_stores_own_day_at_a_month_end() -> None:
    just_after_midnight_in_new_york = gift(posted_at="2027-01-01T05:30:00+00:00")

    assert money.sent_on(just_after_midnight_in_new_york, NEW_YORK) == date(2027, 1, 1)
    assert money.sent_on(just_after_midnight_in_new_york, PHOENIX) == date(2026, 12, 31)


def test_the_sent_day_is_when_flowmerce_sent_it_not_when_amazon_was_seen_to_have_it() -> None:
    late = gift(posted_at="2026-12-20T04:00:00+00:00", accepted_at="2026-12-20T06:00:00+00:00")

    assert money.sent_on(late, NEW_YORK) == date(2026, 12, 19)


# ------------------------------------------------------------------------------------- the totals
def test_the_totals_add_products_fees_and_costs_typed_by_hand_apart() -> None:
    t = money.totals([gift(), gift(fee_cents=1000)], [cost(5000)])

    assert (t["gifts"], t["units"]) == (2, 4)
    assert (t["value_cents"], t["fee_cents"], t["worth_cents"]) == (39600, 1845, 41445)
    assert (t["typed_rounds"], t["typed_cents"], t["left_out"]) == (1, 5000, 0)


def test_no_gifts_is_zero_not_empty() -> None:
    t = money.totals([], [])

    assert set(t.values()) == {0}


def test_a_gift_without_a_price_a_fee_or_in_another_currency_is_counted_but_not_added() -> None:
    no_price = gift(items=[{"quantity": 1, "price_cents": None, "currency": "USD"}])
    rupees = gift(currency="INR", items=[{"quantity": 1, "price_cents": 9900, "currency": "INR"}])

    t = money.totals([gift(), no_price, gift(fee_cents=None), rupees], [cost(100, "INR")])

    assert t["gifts"] == 4
    assert t["worth_cents"] == 20645
    assert t["left_out"] == 4
    assert (t["typed_rounds"], t["typed_cents"]) == (0, 0)


# --------------------------------------------------------------------------------- the typed cost
@pytest.mark.parametrize(
    ("typed", "same", "has_order", "counts"),
    [
        (5000, None, False, True),
        (5000, True, False, True),  # its order was cancelled: the typed cost is what is known
        (5000, True, True, False),
        (5000, False, True, True),
        (5000, None, True, True),  # nobody answered: counted, and the round asks
        (None, None, False, False),
        (0, None, False, True),
    ],
)
def test_a_typed_cost_counts_unless_it_is_the_same_gift(
    typed: int | None, same: bool | None, has_order: bool, counts: bool
) -> None:
    round_ = {"gift_cost_cents": typed, "gift_cost_same": same}

    assert money.typed_counts(round_, has_order=has_order) is counts


# ------------------------------------------------------------------------------------- the result
def test_the_result_is_amazon_and_code_sales_minus_the_worth() -> None:
    code = {"orders": 2, "net_cents": 10000, "currency": "USD"}

    x = line([gift()], [cost(5000)], [sold(30000, 3)], code)

    assert (x["gifts"], x["worth_cents"]) == (2, 25645)
    assert (x["amazon_cents"], x["amazon_orders"]) == (30000, 3)
    assert (x["code_cents"], x["code_orders"]) == (10000, 2)
    assert x["result_cents"] == 40000 - 25645
    assert x["profit_cents"] is None  # nobody gave the percentage


def test_the_estimated_profit_counts_only_what_is_left_of_a_sale() -> None:
    assert line([gift()], amazon=[sold(30000)], left_percent=30)["profit_cents"] == 9000 - 20645


def test_a_half_cent_is_rounded_once_and_up() -> None:
    assert money.profit(5, 0, 50) == 3
    assert money.profit(5, 0, 0) == 0


def test_refunds_can_make_the_sales_negative() -> None:
    assert line([gift()], amazon=[sold(-500, 0)])["result_cents"] == -500 - 20645


def test_a_tracked_gift_without_sales_is_a_loss_and_an_untracked_one_has_no_result() -> None:
    assert line([gift()])["result_cents"] == -20645
    assert line([gift()], tracked=False)["result_cents"] is None


@pytest.mark.parametrize("code", [{"available": False}, {"net_cents": 100, "currency": "INR"}])
def test_code_sales_that_are_unknown_give_no_result(code: Any) -> None:
    x = line([gift()], amazon=[sold(30000)], code=code)

    assert (x["code_cents"], x["result_cents"]) == (None, None)
    assert x["amazon_cents"] == 30000


def test_no_code_sales_in_another_currency_are_simply_none() -> None:
    assert line([gift()], code={"net_cents": 0, "currency": ""})["code_cents"] == 0


def test_a_gift_without_a_cost_gives_no_worth_and_no_result() -> None:
    for x in (line([gift(fee_cents=None)]), line([], cost_known=False)):
        assert (x["worth_cents"], x["result_cents"]) == (None, None)


def test_a_brand_adds_up_known_creators_and_names_the_rest() -> None:
    lines = [
        line([gift()], amazon=[sold(30000)]),
        line([gift()], tracked=False),
        line([gift(fee_cents=None)], amazon=[sold(7000)]),
    ]

    b = money.sum_lines(lines, 50)

    assert (b["creators"], b["gifts"], b["left_out"]) == (3, 3, 1)
    assert (b["untracked"], b["untracked_cents"]) == (1, 20645)
    assert b["result_cents"] == 30000 - 2 * 20645  # the third one's sales are left out with it
    assert b["profit_cents"] == 15000 - 2 * 20645


def test_when_nothing_is_known_the_sums_are_empty_never_zero() -> None:
    unknown = money.sum_lines([line([gift(fee_cents=None)], amazon=[sold(7000)])], 50)
    known = money.sum_lines([line([gift()], amazon=[sold(30000)])], 50)
    keys = ("worth_cents", "amazon_cents", "code_cents", "result_cents", "profit_cents")

    assert [unknown[k] for k in keys] == [None] * 5
    assert [money.sum_brands([unknown])[k] for k in keys] == [None] * 5
    both = money.sum_brands([unknown, known])
    assert (both["result_cents"], both["left_out"]) == (known["result_cents"], 1)
    assert money.sum_brands([])["result_cents"] == 0
    assert money.totals([gift(fee_cents=None)], [])["worth_cents"] is None
    assert money.totals([], [])["worth_cents"] == 0


def test_the_total_has_a_profit_only_when_every_brand_with_gifts_has_its_percentage() -> None:
    ridhi = money.sum_lines([line([gift()], amazon=[sold(30000)])], 50)
    cpc = money.sum_lines([line([gift()])], None)
    none_sent = money.sum_lines([], None)

    assert money.sum_brands([ridhi, cpc])["profit_cents"] is None
    assert money.sum_brands([ridhi, cpc])["result_cents"] == 30000 - 2 * 20645
    assert money.sum_brands([ridhi, none_sent])["profit_cents"] == ridhi["profit_cents"]
    assert money.sum_brands([none_sent])["profit_cents"] is None

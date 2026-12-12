"""Basket analysis and bundle ideas (managers' request 10 Dec 2026, CRO_BUNDLES): support,
confidence, lift and revenue per pair of products and of product families. No network."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import baskets, data, products, service
from flowmerce.modules.cro.data import Line, Order, Snapshot
from flowmerce.modules.cro.periods import days_window

NY = ZoneInfo("America/New_York")
NOV = days_window(date(2026, 11, 1), date(2026, 11, 30), NY)  # ends on the last day of a month
NOW = datetime(2026, 12, 2, tzinfo=UTC)

QUILT = (1, "Mughal Buta Quilt")
RUNNER = (2, "Indigo Table Runner")
NAPKINS = (3, "Indigo Napkins")
CUSHION = (4, "Floral Cushion Cover")


def at(day: int, hour: int = 12, minute: int = 0, month: int = 11) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=NY).astimezone(UTC)


def order(oid: int, when: datetime, *, cancelled: bool = False) -> Order:
    return Order(oid, f"#{oid}", when, when if cancelled else None, "paid", "USD",
                 100.0, 100.0, 0.0, 0.0, 0.0, 0.0)  # fmt: skip


def shop(*baskets_: tuple[tuple[int, str], ...], when: datetime | None = None) -> Snapshot:
    """One order per basket of (product id, title), each line 1 x $50 unless said otherwise."""
    orders, lines = [], []
    for oid, items in enumerate(baskets_, start=1):
        placed = when or at(10)
        orders.append(order(oid, placed))
        lines += [Line(oid, placed, pid, title, "", "", 1, 50.0) for pid, title in items]
    return snapshot(orders, lines)


def snapshot(orders: list[Order], lines: list[Line]) -> Snapshot:
    return Snapshot("RBP", tuple(orders), tuple(lines), NOW, NOW - timedelta(days=63))


def run(snap: Snapshot) -> dict[str, Any]:
    return baskets.analysis(snap, NOV, products.category)


# ------------------------------------------------------------------------------------- edges
def test_no_orders_gives_empty_lists_and_no_division_by_zero() -> None:
    out = run(snapshot([], []))
    assert out["orders"] == 0 and out["pairs"] == [] and out["ideas_by_lift"] == []
    assert out["families"] == [] and out["total_revenue"] == 0


def test_one_order_has_no_pair_seen_twice() -> None:
    out = run(shop((QUILT, RUNNER)))
    assert out["orders"] == 1 and out["multi_product_orders"] == 1 and out["pairs"] == []


def test_two_lines_of_one_product_are_one_product_and_add_their_money() -> None:
    lines = [Line(1, at(10), 1, "Mughal Buta Quilt", "", "", 1, 120.0),
             Line(1, at(10), 1, "Mughal Buta Quilt", "", "", 2, 100.0),
             Line(1, at(10), 2, "Indigo Table Runner", "", "", 1, 30.005)]  # fmt: skip
    lines += [Line(2, at(10), 1, "Mughal Buta Quilt", "", "", 1, 120.0),
              Line(2, at(10), 2, "Indigo Table Runner", "", "", 1, 30.0)]  # fmt: skip
    out = run(snapshot([order(1, at(10)), order(2, at(10))], lines))
    pair = out["pairs"][0]
    assert pair["orders_together"] == 2 and pair["a_orders"] == 2
    assert pair["revenue"] == 320.0 + 30.0 + 120.0 + 30.0  # 30.005 is 3000.5 cents, rounded once
    assert out["total_revenue"] == pair["revenue"] and pair["revenue_share"] == 100.0


def test_orders_at_midnight_count_on_their_own_store_day() -> None:
    last_minute = shop((QUILT, RUNNER), (QUILT, RUNNER), when=at(30, 23, 59))
    assert run(last_minute)["orders"] == 2
    next_day = shop((QUILT, RUNNER), (QUILT, RUNNER), when=at(1, 0, 0, month=12))
    assert run(next_day)["orders"] == 0


def test_cancelled_orders_are_left_out() -> None:
    snap = shop((QUILT, RUNNER), (QUILT, RUNNER))
    gone = snapshot([snap.orders[0], order(2, at(10), cancelled=True)], list(snap.lines))
    out = run(gone)
    assert out["orders"] == 1 and out["pairs"] == []


# ------------------------------------------------------------------------------- the measures
def test_support_confidence_and_lift_for_a_pair() -> None:
    # 10 orders: quilt in 5, runner in 4, both together in 2
    snap = shop(
        (QUILT, RUNNER), (QUILT, RUNNER), (QUILT,), (QUILT,), (QUILT,),
        (RUNNER,), (RUNNER,), (NAPKINS,), (NAPKINS,), (CUSHION,),
    )  # fmt: skip
    p = run(snap)["pairs"][0]
    assert (p["a"], p["b"]) == ("Mughal Buta Quilt", "Indigo Table Runner")  # A is bought more
    assert p["support"] == 20.0  # 2 of 10 orders
    assert p["confidence_a_b"] == 40.0 and p["confidence_b_a"] == 50.0
    assert p["lift"] == 1.0  # 20% together = 50% x 40%: exactly chance
    assert p["revenue"] == 200.0 and p["revenue_share"] == round(
        200 / 600 * 100, 1
    )  # 12 lines of $50


def test_families_pair_product_types_and_never_a_family_with_itself() -> None:
    snap = shop(
        (QUILT, RUNNER, (5, "Ajrakh Quilt")),
        ((6, "Kalamkari Quilt"), (7, "Block Table Runner")),
        (RUNNER, (8, "Red Table Runner")),
    )
    fams = run(snap)["families"]
    assert [(f["a"], f["b"], f["orders_together"]) for f in fams] == [
        ("Table runners", "Quilts", 2)  # runners are in more orders
    ]


# --------------------------------------------------------------------------------- bundle ideas
def baskets_of(pair: tuple[tuple[int, str], ...], times: int) -> list[tuple[tuple[int, str], ...]]:
    return [pair] * times


def test_a_pair_needs_five_orders_together_to_be_an_idea() -> None:
    four = shop(*baskets_of((QUILT, RUNNER), 4), *baskets_of((NAPKINS,), 6))
    five = shop(*baskets_of((QUILT, RUNNER), 5), *baskets_of((NAPKINS,), 6))
    assert run(four)["ideas_by_lift"] == [] and run(four)["idea_count"] == 0
    assert [i["orders_together"] for i in run(five)["ideas_by_revenue"]] == [5]


def test_a_pair_bought_together_no_more_than_chance_is_no_idea() -> None:
    # every order has both: lift is exactly 1
    out = run(shop(*baskets_of((QUILT, RUNNER), 6)))
    assert out["pairs"][0]["lift"] == 1.0 and out["ideas_by_lift"] == []
    assert out["idea_count"] == 0  # enough orders, but no better than chance


def test_ideas_rank_by_lift_then_revenue() -> None:
    strong = baskets_of((NAPKINS, CUSHION), 5)  # lift 30/5/5 * 5 = 6 ... both only together
    weaker = baskets_of((QUILT, RUNNER), 5) + baskets_of((QUILT,), 5) + baskets_of((RUNNER,), 5)
    filler = baskets_of(((9, "Tea Towel"),), 10)
    ideas = run(shop(*strong, *weaker, *filler))["ideas_by_lift"]
    assert [(i["a"], i["b"]) for i in ideas] == [
        ("Indigo Napkins", "Floral Cushion Cover"),
        ("Mughal Buta Quilt", "Indigo Table Runner"),
    ]
    assert ideas[0]["lift"] > ideas[1]["lift"] > 1


def test_equal_lift_puts_the_pair_that_brought_more_money_first() -> None:
    cheap = [((1, "Mughal Buta Quilt"), (2, "Indigo Table Runner"))] * 5
    snap = shop(*cheap, *baskets_of((NAPKINS, CUSHION), 5), *baskets_of(((9, "Tea Towel"),), 10))
    lines = [
        Line(ln.order_id, ln.placed_at, ln.product_id, ln.title, "", "", 1, 80.0)
        if ln.product_id in (1, 2)
        else ln
        for ln in snap.lines
    ]
    ideas = run(snapshot(list(snap.orders), lines))["ideas_by_lift"]
    assert ideas[0]["lift"] == ideas[1]["lift"]
    assert ideas[0]["a"] == "Mughal Buta Quilt"  # $160 a basket beats $100, ahead of the alphabet


def test_tables_show_fifteen_rows_most_orders_first() -> None:
    items = [(100 + i, f"Print {i:02} Napkins") for i in range(7)]  # 21 pairs, each twice
    out = run(shop(*([tuple(items)] * 2)))
    assert out["pair_count"] == 21 and len(out["pairs"]) == 15


def test_the_revenue_ranking_puts_the_biggest_earner_first_even_with_a_weaker_link() -> None:
    strong = baskets_of((NAPKINS, CUSHION), 5)  # lift 6, $100 a basket
    big = baskets_of((QUILT, RUNNER), 6) + baskets_of((QUILT,), 6)  # lift 2.5, $600
    out = run(shop(*strong, *big, *baskets_of(((9, "Tea Towel"),), 13)))
    assert out["ideas_by_lift"][0]["a"] == "Indigo Napkins"
    assert out["ideas_by_revenue"][0]["a"] == "Mughal Buta Quilt"
    assert out["idea_count"] == 2


# ------------------------------------------------------------------------------ the switch
@pytest.mark.parametrize(("switch", "shown"), [("true", True), ("", False), ("false", False)])
def test_the_products_tab_adds_bundles_only_when_switched_on(
    monkeypatch: pytest.MonkeyPatch, switch: str, shown: bool
) -> None:
    snap = shop(*baskets_of((QUILT, RUNNER), 6))
    monkeypatch.setenv("CRO_BUNDLES", switch)
    monkeypatch.setattr(service, "store_timezone", lambda store: NY)
    monkeypatch.setattr(service, "_orders_for", lambda store, p: snap)
    monkeypatch.setattr(service.products_mod, "insights", lambda *a, **k: {})
    monkeypatch.setattr(service, "_order_data", lambda store: {})
    data.forget_reads()  # page answers are kept 5 minutes
    try:
        got = service.product_insights(
            "ridhi", service.RangeQuery(frm="2026-11-01", to="2026-11-30")
        )
    finally:
        data.forget_reads()
    assert ("baskets" in got) is shown
    if shown:
        assert got["baskets"]["orders"] == 6 and got["baskets"]["pairs"][0]["orders_together"] == 6

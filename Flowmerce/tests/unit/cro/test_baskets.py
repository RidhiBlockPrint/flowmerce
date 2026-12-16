"""Basket analysis and bundle ideas (managers' request 10 Dec 2026, CRO_BUNDLES): support,
confidence, lift and revenue per pair of products and of product families. No network."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import baskets, data, products, service
from flowmerce.modules.cro.basket_stats import more_than_chance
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


# ----------------------------------------------------------- trust check (owner, 14 Dec 2026)
def trusted(snap: Snapshot) -> dict[str, Any]:
    return baskets.trusted_analysis(snap, NOV, products.category)


TOWEL = ((9, "Tea Towel"),)


def pair_named(out: dict[str, Any], a: str) -> dict[str, Any]:
    return next(p for p in out["pairs"] if p["a"] == a)


def test_switched_off_the_answer_is_exactly_todays() -> None:
    snap = shop(*baskets_of((NAPKINS, CUSHION), 6), *baskets_of(TOWEL, 20))
    plain = run(snap)
    assert "trust" not in plain and "trust_counts" not in plain
    assert all("trust" not in p and "extra_orders" not in p for p in plain["pairs"])
    with_trust = trusted(snap)
    for key in ("orders", "multi_product_orders", "total_revenue", "pair_count"):
        assert with_trust[key] == plain[key]


def test_a_pair_always_bought_together_with_enough_orders_is_a_real_link() -> None:
    out = trusted(shop(*baskets_of((NAPKINS, CUSHION), 6), *baskets_of(TOWEL, 40)))
    p = out["pairs"][0]
    assert p["trust"] == "real" and p["corrected_chance"] < 0.05
    assert p["extra_orders"] == round(6 - 6 * 6 / 46, 1)  # 6 together, chance gives 0.8
    assert [i["a"] for i in out["ideas_by_lift"]] == ["Indigo Napkins"]
    assert out["trust_counts"] == {"real": 1, "maybe": 0, "chance": 0, "few": 0}
    assert out["trust"] == {"min_orders": 5, "chance_limit": 0.05}


def test_four_orders_together_is_too_few_even_when_unlikely_by_chance() -> None:
    four = trusted(shop(*baskets_of((NAPKINS, CUSHION), 4), *baskets_of(TOWEL, 400)))
    five = trusted(shop(*baskets_of((NAPKINS, CUSHION), 5), *baskets_of(TOWEL, 400)))
    assert four["pairs"][0]["chance"] < 1e-6 and four["pairs"][0]["trust"] == "few"
    assert four["idea_count"] == 0
    assert five["pairs"][0]["trust"] == "real" and five["idea_count"] == 1


def test_two_best_sellers_together_about_as_often_as_chance_are_no_idea() -> None:
    # quilt in 20 of 40 orders, runner in 20, together in 11 (chance gives 10): lift 1.1
    snap = shop(
        *baskets_of((QUILT, RUNNER), 11),
        *baskets_of((QUILT,), 9),
        *baskets_of((RUNNER,), 9),
        *baskets_of(TOWEL, 11),
    )
    plain, out = run(snap), trusted(snap)
    assert plain["idea_count"] == 1  # today's rule: lift above 1 is enough
    p = pair_named(out, "Mughal Buta Quilt")
    assert p["lift"] > 1 and p["trust"] == "chance" and out["idea_count"] == 0


def test_a_pair_bought_together_less_than_chance_is_not_tested() -> None:
    # 10 orders, both in 5 each, together in 2 (chance gives 2.5)
    snap = shop(
        *baskets_of((QUILT, RUNNER), 2),
        *baskets_of((QUILT,), 3),
        *baskets_of((RUNNER,), 3),
        *baskets_of(TOWEL, 2),
    )
    p = pair_named(trusted(snap), "Mughal Buta Quilt")
    assert p["chance"] == 1.0 and p["extra_orders"] == -0.5 and p["trust"] == "few"


def test_a_three_order_pair_at_or_below_chance_is_too_few_orders() -> None:
    out = trusted(shop(*baskets_of((QUILT, RUNNER), 3)))
    assert out["pairs"][0]["chance"] == 1.0 and out["pairs"][0]["trust"] == "few"


def test_the_correction_counts_pairs_seen_once_and_not_listed() -> None:
    # owner, 14 Dec 2026: few but highly accurate ideas. The same 60 orders, once with plain towel
    # orders and once with a different mat in each: 31 more pairs, each in 1 order, not listed
    pair = baskets_of((QUILT, RUNNER), 11) + baskets_of((QUILT,), 9) + baskets_of((RUNNER,), 9)
    plain = pair_named(trusted(shop(*pair, *baskets_of(TOWEL, 31))), "Mughal Buta Quilt")
    with_mats = [(TOWEL[0], (300 + i, f"Print {i} Mat")) for i in range(31)]
    mats_out = trusted(shop(*pair, *with_mats))
    mats = pair_named(mats_out, "Mughal Buta Quilt")
    assert all(p["orders_together"] >= 2 for p in mats_out["pairs"])  # one-off pairs not listed
    assert mats["chance"] == plain["chance"] == plain["corrected_chance"]  # alone: 1 pair checked
    assert mats["corrected_chance"] == pytest.approx(min(1.0, plain["chance"] * 32))
    assert plain["trust"] == "real" and mats["trust"] == "maybe"


def test_a_pair_unlikely_alone_but_not_among_many_pairs_only_looks_linked() -> None:
    # 60 orders: quilt in 20, runner in 20, both in 11 (chance gives 6.7)
    pair = baskets_of((QUILT, RUNNER), 11) + baskets_of((QUILT,), 9) + baskets_of((RUNNER,), 9)
    alone = pair_named(trusted(shop(*pair, *baskets_of(TOWEL, 31))), "Mughal Buta Quilt")
    # gift wrap and a gift card in every order: 7 more pairs in 5+ orders, all exactly chance
    wrap = ((20, "Gift Wrap"), (21, "Gift Card"))
    crowded = [tuple(b) + wrap for b in pair + baskets_of(TOWEL, 31)]
    among = pair_named(trusted(shop(*crowded)), "Mughal Buta Quilt")
    assert alone["chance"] == among["chance"] < 0.05  # same counts for the quilt and the runner
    assert alone["trust"] == "real"
    assert among["corrected_chance"] >= 0.05 and among["trust"] == "maybe"


def test_families_are_checked_and_corrected_on_their_own() -> None:
    # 31 one-off product pairs (towel + a different mat) weigh on the product list only
    pair = baskets_of((QUILT, RUNNER), 11) + baskets_of((QUILT,), 9) + baskets_of((RUNNER,), 9)
    with_mats = [(TOWEL[0], (300 + i, f"Print {i} Mat")) for i in range(31)]
    out = trusted(shop(*pair, *with_mats))
    product = pair_named(out, "Mughal Buta Quilt")
    fam = next(f for f in out["families"] if {f["a"], f["b"]} == {"Quilts", "Table runners"})
    assert fam["chance"] == product["chance"]  # one quilt, one runner: the same counts
    assert product["trust"] == "maybe" and fam["trust"] == "real"


def test_the_trust_check_shows_fifteen_rows_but_counts_every_listed_pair() -> None:
    items = [(100 + i, f"Print {i:02} Napkins") for i in range(7)]  # 21 pairs, each twice
    out = trusted(shop(*([tuple(items)] * 2)))
    assert len(out["pairs"]) == 15 and sum(out["trust_counts"].values()) == 21


@pytest.mark.parametrize(("switch", "trust_shown"), [("true", True), ("", False)])
def test_the_products_tab_adds_the_trust_check_only_when_switched_on(
    monkeypatch: pytest.MonkeyPatch, switch: str, trust_shown: bool
) -> None:
    snap = shop(*baskets_of((QUILT, RUNNER), 6), *baskets_of(TOWEL, 30))
    monkeypatch.setenv("CRO_BUNDLES", "true")
    monkeypatch.setenv("CRO_BASKET_RULES", switch)
    monkeypatch.setattr(service, "store_timezone", lambda store: NY)
    monkeypatch.setattr(service, "_orders_for", lambda store, p: snap)
    monkeypatch.setattr(service.products_mod, "insights", lambda *a, **k: {})
    monkeypatch.setattr(service, "_order_data", lambda store: {})
    data.forget_reads()
    try:
        got = service.product_insights(
            "ridhi", service.RangeQuery(frm="2026-11-01", to="2026-11-30")
        )
    finally:
        data.forget_reads()
    assert ("trust" in got["baskets"]) is trust_shown
    assert ("trust" in got["baskets"]["pairs"][0]) is trust_shown
    # the matching designs come with the trust check (phase 2, 16 Dec 2026); quilt and runner differ
    assert ("designs" in got["baskets"]) is trust_shown
    if trust_shown:
        assert got["baskets"]["designs"]["multi_product_orders"] == 6
        assert got["baskets"]["designs"]["matching_orders"] == 0


# ------------------------------------------------------ sets of three (owner, 16 Dec 2026)
PILLOW = (5, "Mughal Buta Bed Pillow Cover")
PIPING = (6, "Mughal Buta Piping Pillow Cover")
LONE = baskets.MIN_ORDERS_WITH_THREE  # 300


def filler(n: int, start: int = 1000) -> list[tuple[tuple[int, str], ...]]:
    """`n` orders of three products each, never bought again: no pair repeats, so no set."""
    return [
        tuple((start + 3 * i + j, f"Filler {start + 3 * i + j}") for j in range(3))
        for i in range(n)
    ]


def sets(snap: Snapshot) -> dict[str, Any]:
    return trusted(snap)["sets"]


def test_sets_of_three_are_listed_only_from_300_orders_with_three_products() -> None:
    few = sets(shop(*baskets_of((QUILT, PILLOW, PIPING), 6), *filler(LONE - 7)))
    enough = sets(shop(*baskets_of((QUILT, PILLOW, PIPING), 6), *filler(LONE - 6)))
    assert few["orders_with_three"] == 299 and few["enough"] is False and few["rows"] == []
    assert few["set_count"] == 0 and few["min_orders_with_three"] == 300
    assert enough["orders_with_three"] == 300 and enough["enough"] is True
    assert enough["set_count"] == 1 and enough["rows"][0]["orders_together"] == 6


def test_a_set_shows_its_rule_with_the_highest_confidence_and_its_figures() -> None:
    # quilt+pillow in 10 orders, quilt+piping 8, pillow+piping 6; all three in 6 orders
    shop_ = shop(*baskets_of((QUILT, PILLOW, PIPING), 6), *baskets_of((QUILT, PILLOW), 4),
                 *baskets_of((QUILT, PIPING), 2), *filler(LONE - 6))  # fmt: skip
    row = sets(shop_)["rows"][0]
    n_orders = 6 + 4 + 2 + LONE - 6
    # the pair in the fewest orders (pillow + piping, 6) gives the highest confidence: 6 / 6
    assert (row["then"], row["ab_orders"], row["confidence"]) == (QUILT[1], 6, 100.0)
    assert {row["a"], row["b"]} == {PILLOW[1], PIPING[1]}
    assert row["a"] == PILLOW[1]  # in more orders (10) than the piping cover (8)
    assert row["support"] == round(6 / n_orders * 100, 2)
    assert row["lift"] == round(6 * n_orders / (6 * 12), 2)  # the quilt is in 12 orders
    assert row["chance"] == more_than_chance(6, 6, 12, n_orders)
    assert row["trust"] == "real" and row["corrected_chance"] == row["chance"]  # one set counted


def test_a_set_in_four_orders_is_not_listed_and_five_is() -> None:
    pairs = [*baskets_of((QUILT, PILLOW), 1), *baskets_of((QUILT, PIPING), 1),
             *baskets_of((PILLOW, PIPING), 1)]  # fmt: skip
    four = sets(shop(*baskets_of((QUILT, PILLOW, PIPING), 4), *pairs, *filler(LONE)))
    five = sets(shop(*baskets_of((QUILT, PILLOW, PIPING), 5), *filler(LONE)))
    assert four["rows"] == [] and four["set_count"] == 0
    assert len(five["rows"]) == 1 and five["set_count"] == 1


def test_a_set_whose_pair_is_in_under_five_orders_is_not_counted_even_for_the_correction() -> None:
    """Apriori: three sets share the quilt; the one with a rare pair is never counted, so the
    correction is over the two counted sets only (3-order sets count, as chance 1 or less)."""
    runner = (7, "Indigo Table Runner")
    base = [*baskets_of((QUILT, PILLOW, PIPING), 6), *baskets_of((QUILT, PILLOW, runner), 3),
            *baskets_of((PIPING, runner), 2), *filler(LONE)]  # fmt: skip
    out = sets(shop(*base))
    # {quilt, pillow, runner} is not counted: its pairs with the runner are in 3 orders only
    row = out["rows"][0]
    assert out["set_count"] == 1 and row["corrected_chance"] == row["chance"]
    # pillow + runner and quilt + runner now in 5 orders each: the 3-order set is counted too
    more = sets(shop(*base, *baskets_of((PILLOW, runner), 2), *baskets_of((QUILT, runner), 2)))
    row2 = more["rows"][0]
    assert more["set_count"] == 1  # the 3-order set is counted but not listed
    assert row2["corrected_chance"] == pytest.approx(min(1.0, row2["chance"] * 2))


def test_an_order_with_more_than_twelve_products_is_left_out_of_every_set_figure() -> None:
    big = tuple((2000 + i, f"Big {i}") for i in range(13))
    twelve = tuple((3000 + i, f"Twelve {i}") for i in range(12))
    base = [*baskets_of((QUILT, PILLOW, PIPING), 6), *filler(LONE)]
    with_big = sets(shop(*base, big, (QUILT,)))
    with_twelve = sets(shop(*base, twelve, (QUILT,)))
    assert with_big["left_out"] == 1 and with_twelve["left_out"] == 0
    n = 6 + LONE + 1  # the 13-product order is not in N
    assert with_big["rows"][0]["support"] == round(6 / n * 100, 2)
    # A + B -> quilt: the quilt is in 7 orders (6 sets, 1 alone); N leaves the big order out
    assert with_big["rows"][0]["lift"] == round(6 * n / (6 * 7), 2)
    assert with_twelve["rows"][0]["support"] == round(6 / (n + 1) * 100, 2)
    # an order with no lines counts in N, as it does for pairs
    with_empty = sets(shop(*base, big, (QUILT,), ()))
    assert with_empty["rows"][0]["lift"] == round(6 * (n + 1) / (6 * 7), 2)  # support rounds alike
    # the 13-product order is still in the pairs and the order count
    assert trusted(shop(*base, big))["orders"] == 6 + LONE + 1


def test_sets_are_most_orders_first_fifteen_rows_and_every_listed_set_counted() -> None:
    groups = []
    for i in range(17):
        trio = tuple((4000 + 3 * i + j, f"Set{i:02d} item {j}") for j in range(3))
        groups += baskets_of(trio, 5 + (i == 16))
    out = sets(shop(*groups, *filler(LONE)))
    assert out["set_count"] == 17 and len(out["rows"]) == baskets.LIST_LIMIT
    assert out["rows"][0]["orders_together"] == 6 and out["rows"][0]["a"].startswith("Set16")


def test_a_tie_in_confidence_goes_to_the_third_item_first_in_order() -> None:
    """All three pairs in 6 orders: every rule has 100%, so C is the first key (id:1, the quilt),
    and A is the one in more orders (the pillow cover, also bought alone), then by key."""
    out = sets(shop(*baskets_of((QUILT, PILLOW, PIPING), 6), (PILLOW,), *filler(LONE)))
    row = out["rows"][0]
    assert (row["then"], row["a"], row["b"]) == (QUILT[1], PILLOW[1], PIPING[1])
    level = sets(shop(*baskets_of((QUILT, PILLOW, PIPING), 6), *filler(LONE)))["rows"][0]
    assert (level["a"], level["b"]) == (PILLOW[1], PIPING[1])  # same orders: key id:5 before id:6


def test_sets_with_the_same_orders_go_by_lift_then_key() -> None:
    first = tuple((4000 + j, f"First {j}") for j in range(3))
    second = tuple((4100 + j, f"Second {j}") for j in range(3))
    # the second set's third item is also bought alone, so its lift is lower
    rows = sets(shop(*baskets_of(first, 5), *baskets_of(second, 5), *baskets_of(second[:1], 3),
                     *filler(LONE)))["rows"]  # fmt: skip
    assert [r["a"][:5] for r in rows] == ["First", "Secon"]
    same = sets(shop(*baskets_of(second, 5), *baskets_of(first, 5), *filler(LONE)))["rows"]
    assert [r["key"] for r in same] == sorted(r["key"] for r in same)


def test_two_lines_of_one_product_do_not_make_a_set() -> None:
    lines = []
    orders_ = []
    for oid in range(1, 7):
        orders_.append(order(oid, at(10)))
        lines += [Line(oid, at(10), 1, QUILT[1], "", "", 1, 50.0),
                  Line(oid, at(10), 1, QUILT[1], "", "", 1, 50.0),
                  Line(oid, at(10), 5, PILLOW[1], "", "", 1, 50.0)]  # fmt: skip
    for i, trio in enumerate(filler(LONE)):
        orders_.append(order(100 + i, at(10)))
        lines += [Line(100 + i, at(10), pid, title, "", "", 1, 50.0) for pid, title in trio]
    out = sets(snapshot(orders_, lines))
    assert out["orders_with_three"] == LONE and out["enough"] is True and out["rows"] == []


def test_switched_off_there_are_no_sets_of_three() -> None:
    snap = shop(*baskets_of((QUILT, PILLOW, PIPING), 6), *filler(LONE))
    assert "sets" not in run(snap) and "sets" in trusted(snap)

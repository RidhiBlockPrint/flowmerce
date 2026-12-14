"""The chance checks behind basket analysis (owner, 14 Dec 2026; cro-basket-analysis plan, phase 1):
Fisher's exact test (one-sided) and the Benjamini-Hochberg correction. No network."""

from __future__ import annotations

from fractions import Fraction
from math import comb

import pytest

from flowmerce.modules.cro.basket_stats import corrected, more_than_chance


def exact_tail(both: int, a: int, b: int, orders: int) -> float:
    """The same chance worked out in whole numbers, every term, no early stop."""
    top = sum(comb(a, k) * comb(orders - a, b - k) for k in range(both, min(a, b) + 1))
    return float(Fraction(top, comb(orders, b)))


# ------------------------------------------------------------------------------------ Fisher
def test_the_tea_tasting_table_gives_seventeen_in_seventy() -> None:
    # 8 cups, 4 with milk first, 4 guessed, 3 right: the textbook one-sided answer 17/70
    assert more_than_chance(3, 4, 4, 8) == pytest.approx(17 / 70, rel=1e-12)


@pytest.mark.parametrize(
    ("both", "a", "b", "orders"),
    [
        (6, 40, 30, 4000),
        (12, 300, 250, 4000),
        (40, 900, 700, 10_000),
        (2, 2, 2, 4000),
        (0, 5, 5, 20),
    ],
)
def test_the_early_stop_gives_the_same_answer_as_every_term(
    both: int, a: int, b: int, orders: int
) -> None:
    assert more_than_chance(both, a, b, orders) == pytest.approx(
        exact_tail(both, a, b, orders), rel=1e-9, abs=1e-300
    )


def test_two_best_sellers_together_as_often_as_chance_is_about_even() -> None:
    # 400 and 300 of 4,000 orders: chance gives 30 together
    assert 0.4 < more_than_chance(30, 400, 300, 4000) < 0.6
    assert more_than_chance(45, 400, 300, 4000) < 0.01


def test_a_pair_in_every_order_and_a_product_in_every_order_are_certain() -> None:
    assert more_than_chance(6, 6, 6, 6) == 1.0  # both in all 6 orders: nothing else could happen
    assert more_than_chance(3, 10, 3, 10) == 1.0  # A in every order: B always comes with it


def test_one_order_and_no_orders_together() -> None:
    assert more_than_chance(1, 1, 1, 1) == 1.0
    assert more_than_chance(0, 0, 0, 0) == 1.0  # no orders: at least 0 together is certain


def test_two_one_off_products_together_twice_look_very_unlikely_by_chance() -> None:
    # why the card also asks for 5 orders: the test alone would call this a link
    assert more_than_chance(2, 2, 2, 4000) == pytest.approx(1 / comb(4000, 2), rel=1e-9)


@pytest.mark.parametrize(
    ("both", "a", "b", "orders"), [(3, 2, 5, 10), (1, 6, 6, 5), (-1, 2, 2, 5), (0, 6, 6, 10)]
)
def test_impossible_counts_are_refused(both: int, a: int, b: int, orders: int) -> None:
    with pytest.raises(ValueError, match="Impossible basket counts"):
        more_than_chance(both, a, b, orders)


# ------------------------------------------------------------------------- Benjamini-Hochberg
def test_the_correction_matches_a_worked_example_in_the_order_given() -> None:
    # sorted 0.005, 0.01, 0.03, 0.04 of 4 -> 0.02, 0.02, 0.04, 0.04
    assert corrected([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.02, 0.04, 0.04, 0.02])


def test_the_order_of_the_pairs_does_not_change_the_answer() -> None:
    chances = [0.2, 0.001, 0.04, 0.5, 0.012, 1.0]
    forward = dict(zip(chances, corrected(chances), strict=True))
    backward = dict(zip(chances[::-1], corrected(chances[::-1]), strict=True))
    assert forward == backward


def test_more_pairs_checked_raises_each_chance() -> None:
    alone = corrected([0.01])[0]
    among_many = corrected([0.01] + [0.9] * 99)[0]
    # 0.01 x 100 = 1, but never above a larger chance (0.9)
    assert alone == pytest.approx(0.01) and among_many == pytest.approx(0.9)


def test_no_chance_goes_above_one_and_an_empty_list_is_empty() -> None:
    assert corrected([0.9, 0.95, 1.0]) == [1.0, 1.0, 1.0]
    assert corrected([]) == []

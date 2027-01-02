"""A time to post from the store's visits by hour (instagram/best_time.py; owner, 29 Dec 2026).
The figures are made up."""

from __future__ import annotations

from typing import Any

import pytest

from flowmerce.modules.instagram import best_time

MONDAY, SUNDAY = 0, 6


def cells(day: int, visits: dict[int, int], orders: dict[int, int] | None = None) -> list[Any]:
    """CRO's weekday x hour cells for one weekday: visits (and orders) by hour, 0 elsewhere."""
    return [
        {
            "weekday": day,
            "hour": h,
            "sessions": visits.get(h, 0),
            "orders": (orders or {}).get(h, 0),
        }
        for h in range(24)
    ]


def test_the_two_busiest_hours_in_a_row_give_the_time() -> None:
    found = best_time.suggest(cells(MONDAY, {8: 150, 9: 160, 14: 200, 20: 90}), MONDAY, "x")

    assert found == {
        "available": True,
        "time": "08:00",
        "from_hour": 8,
        "to_hour": 10,
        "weekday": "Monday",
        "counted": "store visits",
        "in_window": 310,
        "that_day": 600,
    }


def test_only_the_posts_own_weekday_counts() -> None:
    week = [*cells(MONDAY, {8: 300}), *cells(SUNDAY, {19: 150, 20: 150})]

    assert best_time.suggest(week, SUNDAY, "shopify_sessions")["time"] == "19:00"
    assert best_time.suggest(week, MONDAY, "shopify_sessions")["time"] == "07:00"


def test_a_tie_takes_the_earlier_hours() -> None:
    assert (
        best_time.suggest(cells(MONDAY, {6: 100, 7: 100, 18: 100, 19: 100}), MONDAY, "x")[
            "from_hour"
        ]
        == 6
    )


def test_the_two_hours_never_run_past_midnight() -> None:
    found = best_time.suggest(cells(MONDAY, {23: 500}), MONDAY, "x")

    assert (found["from_hour"], found["to_hour"], found["time"]) == (22, 24, "22:00")


def test_the_first_hour_of_the_day_can_be_the_time() -> None:
    assert best_time.suggest(cells(MONDAY, {0: 500}), MONDAY, "x")["time"] == "00:00"


@pytest.mark.parametrize(("visits", "suggested"), [(199, False), (200, True), (0, False)])
def test_too_few_visits_give_no_time(visits: int, suggested: bool) -> None:
    found = best_time.suggest(cells(MONDAY, {9: visits}), MONDAY, "shopify_sessions")

    assert found["available"] is suggested
    if not suggested:
        assert found == {
            "available": False,
            "why": "Too few store visits on a Monday to suggest a time.",
        }


def test_without_hourly_visits_orders_are_counted_and_it_says_so() -> None:
    by_orders = cells(MONDAY, {}, orders={10: 12, 11: 9, 15: 4})

    found = best_time.suggest(by_orders, MONDAY, "orders")

    assert (found["time"], found["in_window"], found["that_day"]) == ("10:00", 21, 25)
    assert found["counted"] == "orders (hourly visits could not be read)"


def test_orders_are_never_counted_while_visits_are_there() -> None:
    quiet = cells(MONDAY, {9: 10}, orders={9: 500})

    assert best_time.suggest(quiet, MONDAY, "shopify_sessions")["available"] is False


def test_too_few_orders_give_no_time() -> None:
    found = best_time.suggest(cells(MONDAY, {}, orders={10: 19}), MONDAY, "orders")

    assert found["why"] == (
        "Too few orders (hourly visits could not be read) on a Monday to suggest a time."
    )


def test_an_empty_week_gives_no_time() -> None:
    assert best_time.suggest([], SUNDAY, "shopify_sessions")["available"] is False

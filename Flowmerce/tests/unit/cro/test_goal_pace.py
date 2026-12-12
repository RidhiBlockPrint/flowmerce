"""Weekly and monthly pace against the monthly goal (cro/goal_pace.py)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import data, goal_pace, service

GOAL = 3_000_000  # $30,000 a month, in cents
DAY = timedelta(days=1)


def every_day(first: date, last: date, cents: int) -> dict[date, int]:
    """The same sales on each day first..last."""
    return {first + DAY * i: cents for i in range((last - first).days + 1)}


def history(today: date, cents: int = 100_000) -> dict[date, int]:
    """A full year of the same daily sales, through yesterday."""
    return every_day(goal_pace.history_start(today), today - DAY, cents)


def last_year(day: date) -> date:
    return day - goal_pace.LAST_YEAR


# ------------------------------------------------------------------------------- no history
def test_no_sales_at_all_spreads_the_goal_evenly_and_says_behind() -> None:
    today = date(2026, 12, 11)  # a Friday
    sales = every_day(goal_pace.history_start(today), today - DAY, 0)
    got = goal_pace.pace(GOAL, sales, today)
    assert got["method"] == "even"
    assert got["month"]["target"] == 30_000.0
    assert got["month"]["target_so_far"] == pytest.approx(30_000 * 10 / 31, abs=0.01)
    assert (got["month"]["state"], got["month"]["sales_so_far"]) == ("behind", 0.0)
    assert got["month"]["gap"] == got["month"]["target_so_far"]


def test_one_order_of_history_is_too_little_to_weight_the_days() -> None:
    today = date(2026, 12, 11)
    sales = every_day(goal_pace.history_start(today), today - DAY, 0)
    sales[date(2026, 12, 3)] = 5_000
    assert goal_pace.pace(GOAL, sales, today)["method"] == "even"


def test_days_that_were_never_read_are_not_treated_as_history() -> None:
    today = date(2026, 12, 11)
    recent = every_day(today - timedelta(weeks=5), today - DAY, 100_000)  # only 5 weeks read
    assert goal_pace.pace(GOAL, recent, today)["method"] == "even"


# --------------------------------------------------------------------------------- methods
def test_a_fully_trading_month_last_year_sets_the_shape() -> None:
    today = date(2026, 12, 11)
    sales = history(today)
    sales[last_year(date(2026, 12, 25))] = 1_000_000  # a big day 52 weeks back
    got = goal_pace.pace(GOAL, sales, today)
    assert got["method"] == "last_year"
    # The week of 21 Dec carries that big day; this week does not.
    big_week = goal_pace.pace(GOAL, sales, date(2026, 12, 22))["week"]["target"]
    assert big_week > got["week"]["target"]


def test_last_year_is_matched_weekday_to_weekday() -> None:
    today = date(2026, 12, 5)  # a Saturday: 1-4 Dec (Tue-Fri) are complete
    sales = history(today)
    for d in list(sales):
        if d.weekday() == 4:
            sales[d] = 300_000  # Fridays sold triple
    got = goal_pace.pace(GOAL, sales, today)["month"]
    # December 2026 has 4 Fridays: 4 x 3 + 27 = 39 parts; 1-4 Dec are 3 + 3 parts.
    assert got["target_so_far"] == pytest.approx(30_000 * 6 / 39, abs=0.01)


def test_last_year_with_few_trading_days_falls_back_to_weekdays() -> None:
    today = date(2026, 12, 11)
    sales = history(today)
    for d in every_day(last_year(date(2026, 12, 1)), last_year(date(2026, 12, 8)), 0):
        sales[d] = 0  # 8 of 31 days without sales: under 80% trading
    assert goal_pace.pace(GOAL, sales, today)["method"] == "weekdays"


def test_weekday_pattern_weights_busy_weekdays_more() -> None:
    today = date(2026, 12, 11)
    sales = every_day(today - timedelta(weeks=12) - DAY * 4, today - DAY, 0)
    for d in sales:
        sales[d] = 200_000 if d.weekday() == 0 else 100_000  # Mondays sell double
    got = goal_pace.pace(GOAL, sales, today)
    assert got["method"] == "weekdays"
    # 7 Dec is a Monday: the week's target is (2 + 6) parts of the month's 35 parts.
    assert got["week"]["target"] == pytest.approx(30_000 * 8 / 35, abs=0.01)


def test_seven_weeks_of_sales_is_not_enough_for_the_weekday_pattern() -> None:
    today = date(2026, 12, 11)
    sales = every_day(today - timedelta(weeks=12) - DAY * 4, today - DAY, 0)
    monday = today - DAY * today.weekday()
    for d in every_day(monday - timedelta(weeks=7), monday - DAY, 100_000):
        sales[d] = 100_000
    assert goal_pace.pace(GOAL, sales, today)["method"] == "even"
    for d in every_day(monday - timedelta(weeks=8), monday - DAY, 100_000):
        sales[d] = 100_000
    assert goal_pace.pace(GOAL, sales, today)["method"] == "weekdays"


# ----------------------------------------------------------------------------------- pace
def test_on_pace_and_behind_by_the_gap() -> None:
    today = date(2026, 12, 11)
    even = goal_pace.pace(GOAL, history(today, 100_000), today)  # $1,000 a day, goal ~$968
    assert even["month"]["state"] == "on_pace"
    low = goal_pace.pace(GOAL, history(today, 50_000), today)  # every day the same shape
    assert low["month"]["state"] == "behind"
    assert low["month"]["gap"] == pytest.approx(30_000 * 10 / 31 - 5_000, abs=0.01)


def test_exactly_on_target_is_on_pace() -> None:
    today = date(2026, 12, 11)
    got = goal_pace.pace(0, history(today, 0), today)  # no goal, no sales: nothing behind
    assert got["month"]["state"] == "on_pace" and got["month"]["gap"] == 0.0


def test_only_complete_days_count_so_midnight_is_not_a_cliff() -> None:
    sales = history(date(2026, 12, 12), 100_000)
    before = goal_pace.pace(GOAL, sales, date(2026, 12, 11))["month"]
    after = goal_pace.pace(GOAL, sales, date(2026, 12, 12))["month"]
    assert (before["complete_days"], after["complete_days"]) == (10, 11)
    assert after["sales_so_far"] - before["sales_so_far"] == 1_000.0  # one more whole day


def test_the_first_of_the_month_has_not_started() -> None:
    today = date(2027, 1, 1)
    got = goal_pace.pace(GOAL, history(today), today)
    assert got["month"]["state"] == "not_started" and got["month"]["complete_days"] == 0
    assert got["projected_month_end"] is None


def test_the_last_day_of_the_month_compares_all_days_but_today() -> None:
    today = date(2026, 12, 31)
    got = goal_pace.pace(GOAL, history(today), today)["month"]
    assert (got["complete_days"], got["days"]) == (30, 31)
    assert got["target_so_far"] == pytest.approx(30_000 * 30 / 31, abs=0.01)


def test_a_monday_week_has_not_started() -> None:
    got = goal_pace.pace(GOAL, history(date(2026, 12, 7)), date(2026, 12, 7))["week"]
    assert got["state"] == "not_started" and got["complete_days"] == 0


# ------------------------------------------------------------------- a week across two months
def test_a_week_across_two_months_takes_each_days_target_from_its_own_month() -> None:
    today = date(2026, 12, 2)  # week of Mon 30 Nov - Sun 6 Dec
    got = goal_pace.pace(GOAL, history(today), today)
    week = got["week"]
    assert (week["from"], week["to"]) == ("2026-11-30", "2026-12-06")
    # Even last year: 30 Nov is 1/30 of November's goal, 1-6 Dec are 6/31 of December's.
    assert week["target"] == pytest.approx(30_000 / 30 + 30_000 * 6 / 31, abs=0.01)
    assert week["complete_days"] == 2
    assert week["target_so_far"] == pytest.approx(30_000 / 30 + 30_000 / 31, abs=0.01)


def test_a_week_across_a_new_year_reads_both_years() -> None:
    today = date(2027, 1, 1)  # a Friday; week of Mon 28 Dec
    start = goal_pace.history_start(today)
    assert start == date(2026, 12, 1) - goal_pace.LAST_YEAR
    got = goal_pace.pace(GOAL, history(today), today)
    assert got["method"] == "last_year" and got["week"]["complete_days"] == 4


# ------------------------------------------------------------------------------- projection
def test_no_projection_before_a_fifth_of_the_usual_month() -> None:
    sales = history(date(2026, 12, 8))
    assert goal_pace.pace(GOAL, sales, date(2026, 12, 7))["projected_month_end"] is None  # 6/31
    assert goal_pace.pace(GOAL, sales, date(2026, 12, 8))["projected_month_end"] == 31_000.0


def test_the_projection_scales_by_the_usual_share_not_the_calendar() -> None:
    today = date(2026, 12, 11)
    sales = history(today)
    for d in every_day(last_year(date(2026, 12, 1)), last_year(date(2026, 12, 10)), 0):
        sales[d] = 300_000  # last year's first ten days sold triple
    got = goal_pace.pace(GOAL, sales, today)
    # Usual share passed: 30 parts of 51 (10 x 3 + 21 x 1); sales so far $10,000.
    assert got["projected_month_end"] == pytest.approx(10_000 * 51 / 30, abs=0.01)


# ------------------------------------------------------------------------------- the service
@pytest.fixture
def page(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """The goal and Shopify faked; `state` says what each answers and counts the reads."""
    state: dict[str, Any] = {"goal": 30_000.0, "reads": 0, "fail": False}

    def sales_daily(store: str, first: date, last: date) -> dict[str, dict[str, float]]:
        state["reads"] += 1
        if state["fail"]:
            raise RuntimeError("Shopify timed out")
        return {d.isoformat(): {"total": 1_000.0} for d in every_day(first, last, 0)}

    monkeypatch.setenv("CRO_GOAL_PACE", "true")
    monkeypatch.setattr(service, "store_timezone", lambda store: ZoneInfo("America/New_York"))
    monkeypatch.setattr(service.goals, "goal", lambda brand: {"monthly_revenue": state["goal"]})
    monkeypatch.setattr(service.conversion, "sales_daily", sales_daily)
    data.forget_reads()
    yield state
    data.forget_reads()


@pytest.mark.parametrize("switch", ["", "false"])
def test_switched_off_the_page_gets_no_pace_and_nothing_is_read(
    page: dict[str, Any], monkeypatch: pytest.MonkeyPatch, switch: str
) -> None:
    monkeypatch.setenv("CRO_GOAL_PACE", switch)
    assert service.goal_pace_page("ridhi") == {"on": False}
    assert page["reads"] == 0


def test_no_goal_set_reads_nothing(page: dict[str, Any]) -> None:
    page["goal"] = 0.0
    got = service.goal_pace_page("ridhi")
    assert (got["on"], got["goal"], "month" in got, page["reads"]) == (True, 0.0, False, 0)


def test_the_pace_reads_a_year_of_sales_once_per_day(page: dict[str, Any]) -> None:
    first = service.goal_pace_page("ridhi")
    service.goal_pace_page("ridhi")
    assert first["method"] == "last_year" and first["month"]["target"] == 30_000.0
    assert page["reads"] == 1


def test_an_unreadable_sales_report_says_so_instead_of_failing(page: dict[str, Any]) -> None:
    page["fail"] = True
    got = service.goal_pace_page("ridhi")
    assert got["error"] == service.PACE_UNREADABLE and "month" not in got

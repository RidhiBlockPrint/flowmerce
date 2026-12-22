"""Which days need an idea (instagram/week_plan.py): the worked example of the plan, the limit of
four weeks, what is left out first, and the days a waiting idea may move to."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from flowmerce.modules.instagram import week_plan as wp
from flowmerce.modules.instagram import week_series, workflow

MONDAY = date(2027, 1, 4)
RIDHI = week_series.SUGGESTED
CPC = [
    {"weekday": n, "format": f, "purpose": p}
    for n, (f, p) in enumerate(
        [("carousel", "educational"), ("reel", "product"), ("carousel", "educational"),
         ("reel", "product"), ("reel", "conversion"), ("story", "community"),
         ("story", "community")], 1)
]  # fmt: skip


def script_on_time(day: date, fmt: str, today: date) -> bool:
    """The team's own lead times, Sundays off."""
    lead = workflow.lead_times_for(fmt, workflow.STARTING_LEAD_TIMES)
    return workflow.due_dates(day, lead, [7])["script"] >= today


def store(series: Any = RIDHI, taken: Any = (), a_week: Any = None) -> wp.StoreCalendar:
    return wp.StoreCalendar(series, taken, a_week or {}, script_on_time)


def every_day(first: date, last: date) -> list[str]:
    return [(first + timedelta(days=n)).isoformat() for n in range((last - first).days + 1)]


def needed(calendar: wp.StoreCalendar, today: date = MONDAY) -> list[str]:
    monday = today - timedelta(days=today.weekday())
    return [f"{d.day:%d %b}" for d in wp.days_needed(calendar, monday, today)]


FIVE_A_WEEK = store(taken=["2027-01-21"], a_week={"2027-01": 5})


def test_ridhi_films_five_a_week_and_has_one_post_planned() -> None:
    plan = ["18 Jan", "19 Jan", "20 Jan", "22 Jan", "25 Jan", "26 Jan"]
    assert needed(FIVE_A_WEEK) == plan
    assert needed(FIVE_A_WEEK, date(2027, 1, 6)) == plan  # read on the Wednesday


def test_each_day_carries_its_series_format_and_purpose() -> None:
    first, second, *_ = wp.days_needed(FIVE_A_WEEK, MONDAY, MONDAY)
    assert (first.format, first.purpose) == ("carousel", "educational")
    assert (second.format, second.purpose) == ("reel", "product")


def test_late_in_the_week_a_day_whose_script_would_be_late_is_left_out() -> None:
    sunday = date(2027, 1, 10)  # Tuesday's Reel needed its script on Saturday the 9th
    assert "19 Jan" not in needed(FIVE_A_WEEK, sunday) and "18 Jan" in needed(FIVE_A_WEEK, sunday)


def test_a_full_calendar_needs_nothing_until_its_open_week_is_within_four_weeks() -> None:
    cpc = store(CPC, every_day(date(2026, 12, 1), date(2027, 1, 31)))
    assert needed(cpc, date(2026, 12, 28)) == []
    opens = wp.next_open_week(cpc, date(2026, 12, 28), date(2027, 4, 30))
    assert opens == (MONDAY, date(2027, 2, 1))
    assert needed(cpc) == [f"0{n} Feb" for n in range(1, 8)]  # the week after is past the limit


def test_no_later_week_is_named_beyond_the_calendar_as_known() -> None:
    cpc = store(CPC, every_day(date(2026, 12, 1), date(2027, 1, 31)))
    assert wp.next_open_week(cpc, date(2026, 12, 28), date(2027, 2, 6)) is None


def test_a_week_without_an_open_day_passes_the_turn_though_it_needs_more() -> None:
    six_planned = every_day(date(2027, 1, 18), date(2027, 1, 23))  # Sunday has no series
    assert needed(store(taken=six_planned, a_week={"2027-01": 7}))[0] == "25 Jan"


def test_zero_a_week_asks_for_nothing_and_one_for_one() -> None:
    assert needed(store(a_week={"2027-01": 0, "2027-02": 0})) == []
    one = store(a_week={"2027-01": 1})
    assert needed(one) == ["18 Jan", "25 Jan"]


def test_an_empty_series_needs_nothing() -> None:
    assert needed(store([])) == []


def test_two_posts_on_one_day_both_count_for_the_week() -> None:
    twice = store(taken=["2027-01-21", "2027-01-21"], a_week={"2027-01": 3})
    assert len([d for d in needed(twice) if d < "25"]) == 1


def test_stories_go_first_then_the_last_day_of_the_commonest_format() -> None:
    three = store(CPC, a_week={"2027-01": 3})
    # Stories out, then the later of three Reels (Fri), then on a tie the later day (Thu's Reel).
    assert needed(three)[:3] == ["18 Jan", "19 Jan", "20 Jan"]


def test_of_two_stories_the_later_one_goes_first() -> None:
    six = store(CPC, a_week={"2027-01": 6})
    assert needed(six)[:6] == [f"{n} Jan" for n in range(18, 24)]  # Sunday the 24th is out


def test_never_more_than_eight() -> None:
    assert len(needed(store(CPC))) == wp.IDEAS_AT_MOST


def test_the_week_belongs_to_the_month_it_starts_in() -> None:
    calendar = store(taken=every_day(date(2027, 1, 18), date(2027, 1, 24)),
                     a_week={"2027-01": 2, "2027-02": 0})  # fmt: skip
    assert needed(calendar) == ["25 Jan", "26 Jan"]  # though that week ends in January's last days
    assert needed(calendar, date(2027, 1, 18)) == []


def test_a_day_with_two_series_counts_once_and_not_as_the_story() -> None:
    both = [
        {"weekday": 2, "format": "story", "purpose": "community"},
        {"weekday": 2, "format": "reel", "purpose": "product"},
    ]
    for order in (both, both[::-1]):
        (day, _next_week) = wp.days_needed(store(order), MONDAY, MONDAY)
        assert day.format == "reel"


def test_a_waiting_idea_moves_to_the_next_open_day_of_its_format() -> None:
    today = date(2027, 1, 15)
    monday = date(2027, 1, 11)
    calendar = store(taken=["2027-01-26"])
    assert wp.later_day(calendar, "reel", monday, today, []) == date(2027, 1, 28)
    assert wp.later_day(calendar, "reel", monday, today, ["2027-01-28"]) == date(2027, 1, 29)


def test_it_never_moves_to_a_day_outside_the_series_or_past_the_limit() -> None:
    assert wp.later_day(store(), "poster", MONDAY, MONDAY, []) is None
    full = store(taken=every_day(MONDAY, wp.last_day(MONDAY)))
    assert wp.later_day(full, "reel", MONDAY, MONDAY, []) is None
    assert wp.last_day(MONDAY) == date(2027, 2, 7)

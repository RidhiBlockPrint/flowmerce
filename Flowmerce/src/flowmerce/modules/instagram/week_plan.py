"""Which days of a store's coming weeks need an idea, each with the format and purpose its weekly
series gives that day (owner, 22 Dec 2026: "Approve as recommended, build phase A";
docs/plans/instagram-content-planner-fixes.md, section 3.2).

Rules (pure: no clock, no database; today and the store's calendar are passed in):
  * the first week looked at starts FIRST_WEEK weeks after this Monday; a week that needs nothing,
    or has no open day, passes the turn to the next, up to the week that starts LAST_WEEK weeks
    after this Monday. Later than that, an idea about this week's trend would be old news;
  * a week needs the posts the team wants to film a week (every day of the series when it does not
    say) minus what is already planned in it. A week belongs to the month it starts in;
  * a day is open while it holds no post and no idea somebody changed, and its script can still be
    on time;
  * with more open days than needed, Stories go first, then the last day of the format that has the
    most days left;
  * EXTRA_DAYS more to choose from come from the following week, if that is within the limit; never
    more than IDEAS_AT_MOST a store.
One post a day: a day with two series counts once, as the one that is not a Story.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Final

from .workflow import STORY

FIRST_WEEK: Final = 2  # weeks after this Monday
LAST_WEEK: Final = 4  # decision P3
EXTRA_DAYS: Final = 2
IDEAS_AT_MOST: Final = 8  # per store and week (decision E3)
A_WEEK: Final = timedelta(days=7)


@dataclass(frozen=True)
class IdeaDay:
    """A day that needs an idea, and what the weekly series wants on it."""

    day: date
    format: str
    purpose: str


@dataclass(frozen=True)
class StoreCalendar:
    """What decides a store's days."""

    series: Sequence[Mapping[str, Any]]  # the weekly series (week_series.py)
    taken: Collection[str]  # the day of every post and of every changed idea; twice when it has two
    posts_a_week: Mapping[str, int]  # by month (YYYY-MM), only where the team said so
    script_on_time: Callable[[date, str, date], bool]  # (post day, format, today)


def days_needed(store: StoreCalendar, monday: date, today: date) -> list[IdeaDay]:
    """The days that need an idea when the week of `monday` is read on `today`, soonest first."""
    for weeks in range(FIRST_WEEK, LAST_WEEK + 1):
        start = monday + weeks * A_WEEK
        if days := _week_needs(store, start, today):
            more = _week_needs(store, start + A_WEEK, today) if weeks < LAST_WEEK else []
            return [*days, *more[:EXTRA_DAYS]][:IDEAS_AT_MOST]
    return []


def next_open_week(store: StoreCalendar, monday: date, until: date) -> tuple[date, date] | None:
    """The first later Monday on which the store needs ideas again, and the Monday of the week they
    are for. None when none is found in the calendar as known, which is up to `until`."""
    reading = monday + A_WEEK
    while last_day(reading) <= until:
        if days := days_needed(store, reading, reading):
            first = days[0].day
            return reading, first - timedelta(days=first.weekday())
        reading += A_WEEK
    return None


def later_day(
    store: StoreCalendar, fmt: str, monday: date, today: date, held: Collection[str]
) -> date | None:
    """The next open day of the series with this format, within the limit, for an idea that waited
    too long; `held` are the days other waiting ideas keep."""
    for weeks in range(LAST_WEEK + 1):
        for d in _open_days(store, monday + weeks * A_WEEK, today):
            if d.format == fmt and d.day.isoformat() not in held:
                return d.day
    return None


def last_day(monday: date) -> date:
    """The last day an idea may be for when the week of `monday` is read."""
    return monday + LAST_WEEK * A_WEEK + timedelta(days=6)


def _week_needs(store: StoreCalendar, start: date, today: date) -> list[IdeaDay]:
    week = {(start + timedelta(days=n)).isoformat() for n in range(7)}
    planned = sum(1 for day in store.taken if day in week)
    wanted = store.posts_a_week.get(f"{start:%Y-%m}", len(_series_days(store.series, start)))
    return _best_mix(_open_days(store, start, today), wanted - planned)


def _open_days(store: StoreCalendar, start: date, today: date) -> list[IdeaDay]:
    return [
        d
        for d in _series_days(store.series, start)
        if d.day >= today
        and d.day.isoformat() not in store.taken
        and store.script_on_time(d.day, d.format, today)
    ]


def _series_days(series: Sequence[Mapping[str, Any]], start: date) -> list[IdeaDay]:
    """The week's days as the series plans them, one series a day."""
    by_weekday: dict[int, Mapping[str, Any]] = {}
    for s in series:
        chosen = by_weekday.get(s["weekday"])
        if chosen is None or (chosen["format"] == STORY and s["format"] != STORY):
            by_weekday[s["weekday"]] = s
    return [
        IdeaDay(start + timedelta(days=n - 1), str(s["format"]), str(s["purpose"]))
        for n, s in sorted(by_weekday.items())
    ]


def _best_mix(days: list[IdeaDay], wanted: int) -> list[IdeaDay]:
    kept = list(days)
    while len(kept) > max(0, wanted):
        kept.remove(_least_missed(kept))
    return kept


def _least_missed(days: list[IdeaDay]) -> IdeaDay:
    """The last Story; without one, the last day of the format with the most days."""
    if stories := [d for d in days if d.format == STORY]:
        return stories[-1]
    per_format = Counter(d.format for d in days)
    most = max(per_format.values())
    return [d for d in days if per_format[d.format] == most][-1]

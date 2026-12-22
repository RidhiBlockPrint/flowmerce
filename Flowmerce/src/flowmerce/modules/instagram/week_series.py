"""Each brand's weekly series and filling a month from it (owner, 18 Dec 2026: "Build both";
docs/plans/instagram-calendar.md, section 9.3 item 1).

CPC's sheets plan a fixed week (Monday The Cotton Edit, Tuesday Nobody Told Me This, ... weekend
Stories). The team keeps each brand's week on Instagram > Lists: a series is a weekday, a name, a
format, a purpose, an optional pillar and a time on the store's clock. "Fill month" on the calendar
then puts one Idea-stage post per series on every matching day, titled with the series name, so the
team writes each day's topic instead of starting from blank.

Rules (pure: no clock, no database):
  * a series is filled only from the first day its format's lead times can still be met: a post
    whose Idea or Shoot step is already past its date would be late the moment it is made (a Reel
    needs about two weeks). The series days left out are counted and shown before the team says
    yes;
  * a week names each series once per day: the same name twice on one weekday is refused;
  * a day that already has a post of that brand is left alone (owner, 18 Dec 2026: "Skip filled
    days"): the brands plan one post a day, so a festive post or a Diary post stands in for that
    day's series. An archived post does not fill its day. The post id comes from brand, day and
    series name, and the service drops the ids already stored (a filled post since renamed or
    moved), so pressing Fill twice adds nothing twice and the count shown is the count added;
  * a stored week that no longer fits the lists (a purpose since archived) is read without the bad
    series, and the reason logged; a week sent to be saved is checked in full and refused with
    the reason.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Final

from . import workflow

log = logging.getLogger(__name__)

MAX_SERIES: Final = 21
NAME_LIMIT: Final = 120
WHEN: Final = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
WEEKDAYS: Final = range(1, 8)  # Monday 1 ... Sunday 7, as date.isoweekday
AS_FILLED: Final = 1  # the version a post has when Fill month made it
_IDS: Final = uuid.UUID("6f2a1c3e-9b4d-4e8a-a7c5-2d9f0b1e3c47")

Series = dict[str, Any]  # weekday, name, format, purpose, pillar (or None), time
Week = dict[str, list[Series]]  # by brand

# A week to start from, for a store that has saved none (owner, 22 Dec 2026; decision P2 of
# docs/plans/instagram-content-planner-fixes.md). Stored only when the team presses Save lists;
# until then the content engine plans its days by it.
SUGGESTED: Final[list[Series]] = [
    {
        "weekday": n,
        "name": name,
        "format": fmt,
        "purpose": purpose,
        "pillar": None,
        "time": "10:00",
    }
    for n, (name, fmt, purpose) in enumerate(
        [
            ("How to", "carousel", "educational"),
            ("Print of the week", "reel", "product"),
            ("At home", "image", "inspirational"),
            ("How it is made", "reel", "informational"),
            ("For your table", "reel", "conversion"),
            ("Your homes", "story", "community"),
        ],
        1,
    )
]


@dataclass(frozen=True)
class Plan:
    """What a fill would make: the create-post requests, and the series days left out because
    their steps would already be late."""

    posts: list[dict[str, Any]]
    too_soon: int


class SeriesError(ValueError):
    """A weekly series that cannot be saved; the message names it and says what to fix."""


def checked(value: Any, lists: Mapping[str, list[dict[str, Any]]], brands: Iterable[str]) -> Week:
    """The week sent from Lists, each brand's series in day order; SeriesError on the first
    fault."""
    if not isinstance(value, dict) or set(value) - set(brands):
        raise SeriesError("Send the weekly series by brand (ridhi, cpc).")
    out: Week = {}
    for brand, rows in value.items():
        if not isinstance(rows, list) or len(rows) > MAX_SERIES:
            raise SeriesError(f"A brand's week holds at most {MAX_SERIES} series.")
        out[brand] = sorted((_series(r, lists) for r in rows), key=_in_week)
        _once_a_day(out[brand])
    return out


def stored(value: Any, lists: Mapping[str, list[dict[str, Any]]], brands: Iterable[str]) -> Week:
    """The saved week as the pages show it: every brand present, series that no longer fit the
    lists left out (and logged)."""
    saved = value if isinstance(value, dict) else {}
    out: Week = {}
    for brand in brands:
        given = saved.get(brand)
        rows: list[Any] = given if isinstance(given, list) else []
        out[brand] = sorted(_fitting(rows, lists, brand), key=_in_week)
    return out


def planned_posts(
    brand: str,
    series: list[Series],
    days: tuple[date, date],
    existing: list[dict[str, Any]],
    on_time: Callable[[date, str], bool],
) -> Plan:
    """The new posts a fill would make: one per series on each matching day from `days[0]` to
    `days[1]`, except where the day already has it, and except days too soon for the format
    (`on_time(day, format)` false), which are counted. Each post is a create-post request."""
    first, last = days
    filled = {str(p["publish_day"]) for p in existing if not p.get("archived")}
    posts, too_soon = [], 0
    for n in range((last - first).days + 1):
        day = first + timedelta(days=n)
        for s in series:
            if s["weekday"] != day.isoweekday() or day.isoformat() in filled:
                continue
            if not on_time(day, s["format"]):
                too_soon += 1
                continue
            posts.append(_request(brand, day, s, post_id(brand, day, s["name"])))
    return Plan(posts, too_soon)


def steps_on_time(day: date, lead: Mapping[str, int], days_off: Iterable[int], today: date) -> bool:
    """Whether a new post on `day` gets every work step dated today or later (none late)."""
    due = workflow.due_dates(day, lead, days_off)
    return all(due[s] >= today for s in workflow.WORK_STEPS)


def fill_days(month_first: date, month_last: date, today: date) -> tuple[date, date] | None:
    """The days a fill covers: the month's days after today; None when none are left."""
    first = max(month_first, today + timedelta(days=1))
    return (first, month_last) if first <= month_last else None


def post_id(brand: str, day: date, name: str) -> str:
    """The same brand, day and series always give the same post id."""
    return str(uuid.uuid5(_IDS, f"{brand}|{day.isoformat()}|{name.casefold()}"))


def suggested(lists: Mapping[str, list[dict[str, Any]]]) -> list[Series]:
    """The suggested week as far as it fits the team's lists."""
    return _fitting(SUGGESTED, lists, "suggested week")


def is_untouched(post: Mapping[str, Any], brand: str) -> bool:
    """Whether a post is still exactly as Fill month made it: its id says which series put it on
    which day, and its version rises with any change to the post or its steps."""
    day = date.fromisoformat(str(post["publish_day"]))
    made_by_fill = str(post["id"]) == post_id(brand, day, str(post["title"]))
    return made_by_fill and int(post["version"]) == AS_FILLED and not post.get("archived")


# ----------------------------------------------------------------------------------- helpers
def _series(row: Any, lists: Mapping[str, list[dict[str, Any]]]) -> Series:
    if not isinstance(row, dict):
        raise SeriesError("Each series needs a day, a name, a format, a purpose and a time.")
    name = str(row.get("name") or "").strip()
    if not name or len(name) > NAME_LIMIT:
        raise SeriesError(f"Give each series a name of at most {NAME_LIMIT} characters.")
    weekday = row.get("weekday")
    if type(weekday) is not int or weekday not in WEEKDAYS:
        raise SeriesError(f"{name}: choose its day of the week.")
    when = str(row.get("time") or "")
    if not WHEN.fullmatch(when):
        raise SeriesError(f"{name}: give its time as HH:MM on the store's clock.")
    return {
        "weekday": weekday,
        "name": name,
        "format": _key(row.get("format"), "format", lists, name),
        "purpose": _key(row.get("purpose"), "purpose", lists, name),
        "pillar": _key(row.get("pillar"), "pillar", lists, name) if row.get("pillar") else None,
        "time": when,
    }


def _key(value: Any, kind: str, lists: Mapping[str, list[dict[str, Any]]], name: str) -> str:
    key = str(value or "")
    if key not in {x["key"] for x in lists.get(kind, [])}:
        raise SeriesError(f"{name}: choose its {kind} from the list.")
    return key


def _fitting(
    rows: list[Any], lists: Mapping[str, list[dict[str, Any]]], brand: str
) -> list[Series]:
    out = []
    for row in rows:
        try:
            out.append(_series(row, lists))
        except SeriesError as e:
            log.warning("Instagram weekly series, %s: a saved series is left out: %s", brand, e)
    return out


def _once_a_day(series: list[Series]) -> None:
    seen = set()
    for s in series:
        key = (s["weekday"], _plain(s["name"]))
        if key in seen:
            raise SeriesError(f"{s['name']}: it is twice on the same day; keep one.")
        seen.add(key)


def _in_week(s: Mapping[str, Any]) -> tuple[int, str, str]:
    return s["weekday"], s["time"], s["name"].casefold()


def _plain(title: str) -> str:
    """A title for matching: small letters, without a leading "The " (the CPC sheets write both
    "The Friday Deal Drop" and "Friday Deal Drop")."""
    return title.strip().casefold().removeprefix("the ")


def _request(brand: str, day: date, s: Mapping[str, Any], pid: str) -> dict[str, Any]:
    return {
        "id": pid,
        "brand": brand,
        "title": s["name"],
        "format": s["format"],
        "purpose": s["purpose"],
        **({"pillar": s["pillar"]} if s["pillar"] else {}),
        "publish_day": day.isoformat(),
        "publish_time": s["time"],
    }

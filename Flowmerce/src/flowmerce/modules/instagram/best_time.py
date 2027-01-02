"""A time to post, from when the store's own shoppers visit (owner, 29 Dec 2026: "the best time
picked or suggested by flowmerce"; docs/plans/instagram-day-plan.md). Pure: day_plan.py reads CRO's
visits by weekday and hour, which are already in the store's own time zone.

The suggestion is the two hours in a row of the post's weekday with the most visits, and the start
of them as the time to post. Store visits stand in for when our followers are online: Instagram's
own figures are not read (no working connection). When Shopify's hourly visits cannot be read, CRO
gives orders by hour instead, and the line says so.

Errors: nothing fails. Too few visits or orders on that weekday give no suggestion and say why.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Final

Row = dict[str, Any]
WINDOW_HOURS: Final = 2
HOURS_A_DAY: Final = 24
ORDERS: Final = "orders"
# Below this, one busy hour is chance, not a habit: no suggestion is made.
LEAST: Final = {"sessions": 200, ORDERS: 20}
COUNTED: Final = {"sessions": "store visits", ORDERS: "orders (hourly visits could not be read)"}
WEEKDAYS: Final = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def suggest(cells: Iterable[Mapping[str, Any]], weekday: int, source: str) -> Row:
    """The time to post on `weekday` (0 = Monday), or why none is suggested. `cells`: CRO's
    weekday x hour figures; `source` is "orders" when they hold orders instead of visits."""
    counted = ORDERS if source == ORDERS else "sessions"
    by_hour = [0] * HOURS_A_DAY
    for cell in cells:
        if cell["weekday"] == weekday:
            by_hour[int(cell["hour"])] += int(cell.get(counted) or 0)
    day, what = WEEKDAYS[weekday], COUNTED[counted]
    if sum(by_hour) < LEAST[counted]:
        return {"available": False, "why": f"Too few {what} on a {day} to suggest a time."}
    start = busiest_start(by_hour)
    return {
        "available": True,
        "time": f"{start:02d}:00",
        "from_hour": start,
        "to_hour": start + WINDOW_HOURS,
        "weekday": day,
        "counted": what,
        "in_window": sum(by_hour[start : start + WINDOW_HOURS]),
        "that_day": sum(by_hour),
    }


def busiest_start(by_hour: list[int]) -> int:
    """The hour that starts the busiest two hours in a row within one day; the earliest on a tie."""
    starts = range(HOURS_A_DAY - WINDOW_HOURS + 1)
    return max(starts, key=lambda h: (sum(by_hour[h : h + WINDOW_HOURS]), -h))

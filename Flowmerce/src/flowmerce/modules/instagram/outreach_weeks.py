"""Instagram > Collaborations, Weekly outreach: per week and brand, how many creators were contacted
(new and returning), agreed, were sent a gift and posted (owner, 18 Dec 2026: replaces the CPC
sheet "weekly influencer status", which the team counted by hand).

Pure: the rounds go in already read, the weeks come out; no database, no clock (today is passed in).

The rules, in plain words:
- A week is Monday to Sunday on the team's own calendar (India), as everywhere else in the module.
- A round counts in a week for each step whose date falls in it: Contacted is outreach, Agreed is
  an agreed collaboration, Gift sent is a gift shipped, Posted is content posted. A skipped step
  has no date, so it counts nowhere.
- Returning: the round is not the creator's first with that brand (round 2 or later). The sheet's
  "old" creators are these.
- Conversion is the week's agreed rounds divided by its outreach, as the sheet worked it out; no
  outreach gives no conversion (shown as a dash), never 0 %.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Any, Final

from .collabs import dated

WEEKS: Final = 8  # the weeks the card shows, this week included
DAYS_A_WEEK: Final = 7
# The figure each counted step gives.
COUNTED: Final = (
    ("outreach", "contacted"),
    ("agreed", "agreed"),
    ("gifts", "gift_sent"),
    ("posted", "posted"),
)


def first_day(today: date, weeks: int = WEEKS) -> date:
    """The Monday the card starts on: `weeks` weeks back, this week included."""
    return _monday(today) - timedelta(weeks=weeks - 1)


def weekly(rounds: Iterable[Mapping[str, Any]], today: date, weeks: int = WEEKS) -> dict[str, Any]:
    """The weeks, newest first, each with its figures, and the totals of all of them."""
    starts = [first_day(today, weeks) + timedelta(weeks=i) for i in range(weeks)]
    rows = {start: _empty(start) for start in starts}
    for r in rounds:
        _count_round(rows, r, returning=int(r.get("round") or 1) > 1)
    ordered = [rows[start] for start in reversed(starts)]
    total = _empty(starts[0])
    total["last"] = rows[starts[-1]]["last"]
    for row in ordered:
        for key in _FIGURES:
            total[key] += row[key]
    return {"weeks": [_with_conversion(r) for r in ordered], "total": _with_conversion(total)}


# ------------------------------------------------------------------------------------------ helpers
_FIGURES: Final = (
    "outreach",
    "outreach_new",
    "outreach_returning",
    "agreed",
    "gifts",
    "posted",
)


def _count_round(
    rows: dict[date, dict[str, Any]], r: Mapping[str, Any], *, returning: bool
) -> None:
    stages = r.get("stages") or {}
    for figure, stage in COUNTED:
        on = dated(stages, stage)
        row = rows.get(_monday(on)) if on else None
        if row is None:
            continue
        row[figure] += 1
        if figure == "outreach":
            row["outreach_returning" if returning else "outreach_new"] += 1


def _empty(start: date) -> dict[str, Any]:
    return {
        "first": start.isoformat(),
        "last": (start + timedelta(days=DAYS_A_WEEK - 1)).isoformat(),
        **dict.fromkeys(_FIGURES, 0),
    }


def _with_conversion(row: dict[str, Any]) -> dict[str, Any]:
    outreach = row["outreach"]
    return {**row, "conversion": row["agreed"] / outreach if outreach else None}


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())

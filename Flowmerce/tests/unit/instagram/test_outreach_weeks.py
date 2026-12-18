"""Weekly outreach (modules/instagram/outreach_weeks.py): Monday-to-Sunday weeks on the team's
calendar, each step counted in the week of its date, returning creators are round 2 or later,
conversion is agreed / outreach and never 0 % for an empty week. Made-up rounds; no database."""

from __future__ import annotations

from datetime import date
from typing import Any

from flowmerce.modules.instagram import outreach_weeks as ow

TODAY = date(2026, 12, 18)  # a Friday; this week is Mon 14 Dec to Sun 20 Dec


def a_round(round_number: int = 1, **steps: Any) -> dict[str, Any]:
    """A round with its steps dated ("2026-12-14") or skipped (True)."""
    stages = {k: {"skipped": True} if v is True else {"on": v} for k, v in steps.items()}
    return {"id": "r", "store_id": "s", "round": round_number, "stages": stages}


def week(result: dict[str, Any], first: str) -> dict[str, Any]:
    return next(w for w in result["weeks"] if w["first"] == first)


def test_eight_weeks_newest_first_from_monday_to_sunday() -> None:
    weeks = ow.weekly([], TODAY)["weeks"]

    assert len(weeks) == ow.WEEKS
    assert (weeks[0]["first"], weeks[0]["last"]) == ("2026-12-14", "2026-12-20")
    assert (weeks[-1]["first"], weeks[-1]["last"]) == ("2026-10-26", "2026-11-01")
    assert ow.first_day(TODAY) == date(2026, 10, 26)


def test_the_week_starts_on_today_when_today_is_monday() -> None:
    assert ow.weekly([], date(2026, 12, 14))["weeks"][0]["first"] == "2026-12-14"


def test_sunday_belongs_to_the_week_before_monday() -> None:
    result = ow.weekly([a_round(contacted="2026-12-13"), a_round(contacted="2026-12-14")], TODAY)

    assert week(result, "2026-12-07")["outreach"] == 1
    assert week(result, "2026-12-14")["outreach"] == 1


def test_each_step_counts_in_the_week_of_its_own_date() -> None:
    r = a_round(
        contacted="2026-11-30", agreed="2026-12-02", gift_sent="2026-12-09", posted="2026-12-16"
    )

    result = ow.weekly([r], TODAY)

    assert (week(result, "2026-11-30")["outreach"], week(result, "2026-11-30")["agreed"]) == (1, 1)
    assert week(result, "2026-12-07")["gifts"] == 1
    assert week(result, "2026-12-14")["posted"] == 1
    figures = ("outreach", "outreach_new", "outreach_returning", "agreed", "gifts", "posted")
    assert [result["total"][f] for f in figures] == [1, 1, 0, 1, 1, 1]
    assert result["total"]["conversion"] == 1


def test_a_skipped_step_counts_nowhere() -> None:
    result = ow.weekly([a_round(contacted=True, gift_sent="2026-12-15")], TODAY)

    assert result["total"]["outreach"] == 0
    assert result["total"]["gifts"] == 1


def test_steps_before_the_eight_weeks_or_after_this_week_are_left_out() -> None:
    rounds = [a_round(contacted="2026-10-25"), a_round(contacted="2026-12-21")]

    assert ow.weekly(rounds, TODAY)["total"]["outreach"] == 0


def test_round_two_and_later_is_a_returning_creator() -> None:
    rounds = [a_round(1, contacted="2026-12-15"), a_round(2, contacted="2026-12-15")]

    w = week(ow.weekly(rounds, TODAY), "2026-12-14")

    assert (w["outreach"], w["outreach_new"], w["outreach_returning"]) == (2, 1, 1)


def test_conversion_is_agreed_over_outreach_of_the_same_week() -> None:
    rounds = [a_round(contacted="2026-12-14", agreed="2026-12-15")] + [
        a_round(contacted="2026-12-14") for _ in range(3)
    ]

    result = ow.weekly(rounds, TODAY)

    assert week(result, "2026-12-14")["conversion"] == 0.25
    assert result["total"]["conversion"] == 0.25


def test_a_week_without_outreach_has_no_conversion_not_zero() -> None:
    result = ow.weekly([a_round(agreed="2026-12-15")], TODAY)

    assert week(result, "2026-12-14")["conversion"] is None
    assert week(result, "2026-12-07")["conversion"] is None


def test_the_total_spans_all_eight_weeks() -> None:
    result = ow.weekly([], TODAY)

    assert (result["total"]["first"], result["total"]["last"]) == ("2026-10-26", "2026-12-20")

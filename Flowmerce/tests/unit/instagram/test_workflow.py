"""Instagram work-step rules (modules/instagram/workflow.py): due dates counted back from the post
date, days off, the store's date against India's, moving a post, sending it back, late flags, the
Today groups and the AI share. Pure rules: every date and moment is a test input."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import pytest

from flowmerce.modules.instagram import workflow

REEL = workflow.STARTING_LEAD_TIMES["reel"]
SUNDAY_OFF = (7,)


def steps_due(due: dict[str, date], **states: str) -> list[dict[str, object]]:
    """The six steps of a post as stored: automatic dates, To do unless a state is given."""
    return [{"step": s, "due_on": due[s], "state": states.get(s, "todo")} for s in workflow.STEPS]


# ------------------------------------------------------------------ due dates
def test_reel_steps_are_counted_back_from_the_post_date() -> None:
    # Thursday 14 Jan 2027: no step lands on a Sunday.
    due = workflow.due_dates(date(2027, 1, 14), REEL, SUNDAY_OFF)

    assert due == {
        "idea": date(2026, 12, 31),
        "script": date(2027, 1, 4),
        "shoot": date(2027, 1, 7),
        "editing": date(2027, 1, 9),
        "verification": date(2027, 1, 12),
        "post": date(2027, 1, 14),
    }


def test_a_work_step_on_a_sunday_moves_to_the_saturday_before() -> None:
    # Post Tuesday 12 Jan 2027: Verification (2 days before) would be Sunday 10 Jan.
    due = workflow.due_dates(date(2027, 1, 12), REEL, SUNDAY_OFF)

    assert due["verification"] == date(2027, 1, 9)


def test_the_post_step_stays_on_a_sunday_post_date() -> None:
    due = workflow.due_dates(date(2027, 1, 10), REEL, SUNDAY_OFF)

    assert due["post"] == date(2027, 1, 10)


def test_a_post_on_1_january_counts_back_into_december() -> None:
    due = workflow.due_dates(date(2027, 1, 1), REEL, SUNDAY_OFF)

    assert due["idea"] == date(2026, 12, 18)
    assert due["script"] == date(2026, 12, 22)


def test_two_days_off_in_a_row_move_the_step_past_both() -> None:
    # Saturday and Sunday off; post Monday 11 Jan 2027, Verification would be Saturday 9 Jan.
    due = workflow.due_dates(date(2027, 1, 11), REEL, (6, 7))

    assert due["verification"] == date(2027, 1, 8)


def test_with_no_days_off_a_sunday_step_stays() -> None:
    due = workflow.due_dates(date(2027, 1, 12), REEL, ())

    assert due["verification"] == date(2027, 1, 10)


def test_a_format_without_its_own_lead_times_uses_the_reels() -> None:
    assert workflow.lead_times_for("live", {}) == REEL


def test_the_teams_own_lead_times_win_and_the_post_step_stays_at_0() -> None:
    own = {"reel": {"idea": 20, "script": 12, "shoot": 8, "editing": 5, "verification": 3}}
    own["reel"]["post"] = 4

    lead = workflow.lead_times_for("reel", own)

    assert lead["idea"] == 20
    assert lead["post"] == 0


# ------------------------------------------------------------------ the store's date and India's
def test_a_new_york_evening_post_is_on_the_new_york_date() -> None:
    # 24 Dec 2026, 21:00 in New York = 25 Dec 07:30 in India.
    moment = datetime(2026, 12, 25, 2, 0, tzinfo=UTC)

    assert workflow.store_moment(moment, "America/New_York").date() == date(2026, 12, 24)
    assert workflow.team_today(moment, "Asia/Kolkata") == date(2026, 12, 25)


def test_india_midnight_starts_the_teams_new_day() -> None:
    before = datetime(2026, 12, 17, 18, 29, tzinfo=UTC)  # 23:59 in India
    after = datetime(2026, 12, 17, 18, 30, tzinfo=UTC)  # 00:00 in India

    assert workflow.team_today(before, "Asia/Kolkata") == date(2026, 12, 17)
    assert workflow.team_today(after, "Asia/Kolkata") == date(2026, 12, 18)


# ------------------------------------------------------------------ moving a post
def test_moving_a_post_redates_open_automatic_steps_only() -> None:
    old = workflow.due_dates(date(2027, 1, 14), REEL, SUNDAY_OFF)
    steps = steps_due(old, idea="done", shoot="skipped")
    steps[1]["due_by_hand"] = True  # Script's date set by a person
    new = workflow.due_dates(date(2027, 1, 21), REEL, SUNDAY_OFF)

    moved = {s["step"]: s["due_on"] for s in workflow.redate(steps, new)}

    assert moved["idea"] == old["idea"]  # done
    assert moved["script"] == old["script"]  # set by hand
    assert moved["shoot"] == old["shoot"]  # skipped
    assert moved["editing"] == new["editing"]
    assert moved["post"] == date(2027, 1, 21)


def test_moving_a_post_does_not_change_the_rows_it_was_given() -> None:
    steps = steps_due(workflow.due_dates(date(2027, 1, 14), REEL, SUNDAY_OFF))
    before = [dict(s) for s in steps]

    workflow.redate(steps, workflow.due_dates(date(2027, 1, 21), REEL, SUNDAY_OFF))

    assert steps == before


# ------------------------------------------------------------------ sending back
def test_sending_back_to_script_reopens_script_and_later_done_steps() -> None:
    due = workflow.due_dates(date(2027, 1, 14), REEL, SUNDAY_OFF)
    steps = steps_due(due, idea="done", script="done", shoot="done", editing="skipped")

    back = {s["step"]: s for s in workflow.send_back(steps, "script", date(2027, 1, 13))}

    assert back["idea"]["state"] == "done"
    assert back["script"]["state"] == "todo"
    assert back["shoot"]["state"] == "todo"
    assert back["editing"]["state"] == "skipped"  # skipped stays skipped
    assert back["post"]["state"] == "todo"


def test_a_reopened_step_is_due_on_the_given_day_at_the_earliest() -> None:
    due = workflow.due_dates(date(2027, 1, 14), REEL, SUNDAY_OFF)
    steps = steps_due(due, script="done", shoot="done", editing="done", verification="done")

    back = {s["step"]: s for s in workflow.send_back(steps, "script", date(2027, 1, 13))}

    assert back["script"]["due_on"] == date(2027, 1, 13)  # was 4 Jan, in the past
    assert back["verification"]["due_on"] == date(2027, 1, 13)  # 12 Jan was today


def test_an_open_later_step_keeps_its_date_when_the_post_is_sent_back() -> None:
    due = workflow.due_dates(date(2027, 1, 14), REEL, SUNDAY_OFF)
    steps = steps_due(due, script="done")

    back = {s["step"]: s for s in workflow.send_back(steps, "script", date(2027, 1, 13))}

    assert back["verification"]["due_on"] == due["verification"]


def test_a_reopened_step_keeps_a_date_still_ahead() -> None:
    due = workflow.due_dates(date(2027, 1, 30), REEL, SUNDAY_OFF)
    steps = steps_due(due, editing="done")

    back = {s["step"]: s for s in workflow.send_back(steps, "editing", date(2027, 1, 13))}

    assert back["editing"]["due_on"] == due["editing"]


def test_a_post_cannot_be_sent_back_to_the_shoot() -> None:
    steps = steps_due(workflow.due_dates(date(2027, 1, 14), REEL, SUNDAY_OFF))

    with pytest.raises(ValueError, match="script or editing"):
        workflow.send_back(steps, "shoot", date(2027, 1, 13))


# ------------------------------------------------------------------ the next working day
@pytest.mark.parametrize(
    ("day", "days_off", "expected"),
    [
        (date(2027, 1, 12), SUNDAY_OFF, date(2027, 1, 13)),  # Tuesday → Wednesday
        (date(2027, 1, 9), SUNDAY_OFF, date(2027, 1, 11)),  # Saturday → Monday, Sunday off
        (date(2027, 1, 8), (6, 7), date(2027, 1, 11)),  # Friday → Monday, weekend off
        (date(2026, 12, 31), SUNDAY_OFF, date(2027, 1, 1)),  # over the year end
        (date(2027, 1, 12), (1, 2, 3, 4, 5, 6, 7), date(2027, 1, 13)),  # every day off: no loop
    ],
)
def test_the_next_working_day(day: date, days_off: tuple[int, ...], expected: date) -> None:
    assert workflow.next_working_day(day, days_off) == expected


def test_a_post_sent_back_on_a_saturday_is_due_again_on_monday() -> None:
    due = workflow.due_dates(date(2027, 1, 14), REEL, SUNDAY_OFF)
    steps = steps_due(due, script="done")
    earliest = workflow.next_working_day(date(2027, 1, 9), SUNDAY_OFF)

    back = {s["step"]: s for s in workflow.send_back(steps, "script", earliest)}

    assert back["script"]["due_on"] == date(2027, 1, 11)


# ------------------------------------------------------------------ a safe new post date
def due_for_reel(day: date) -> dict[str, date]:
    return workflow.due_dates(day, REEL, SUNDAY_OFF)


def test_a_post_at_risk_gets_the_first_date_that_leaves_its_open_steps_their_time() -> None:
    # Script (10 days before) is open on Tue 12 Jan 2027 for a post on 14 Jan: it was due 4 Jan.
    steps = steps_due(due_for_reel(date(2027, 1, 14)), idea="done")

    day = workflow.earliest_safe_day(steps, date(2027, 1, 12), due_for_reel)

    assert day == date(2027, 1, 22)  # script due 12 Jan, today
    assert due_for_reel(date(2027, 1, 21))["script"] < date(2027, 1, 12)  # one day earlier is late


def test_a_step_landing_on_a_day_off_pushes_the_safe_date_on() -> None:
    # Today Mon 11 Jan 2027. A post on 20 Jan wants Script on Sunday 10 Jan → Saturday 9 Jan.
    steps = steps_due(due_for_reel(date(2027, 1, 14)), idea="done")

    day = workflow.earliest_safe_day(steps, date(2027, 1, 11), due_for_reel)

    assert day == date(2027, 1, 21)


def test_steps_dated_by_hand_do_not_hold_the_post_back() -> None:
    steps = steps_due(due_for_reel(date(2027, 1, 14)), idea="done")
    for s in steps:
        s["due_by_hand"] = True

    assert workflow.earliest_safe_day(steps, date(2027, 1, 12), due_for_reel) is None


def test_done_and_skipped_steps_do_not_hold_the_post_back() -> None:
    steps = steps_due(
        due_for_reel(date(2027, 1, 14)),
        idea="done",
        script="skipped",
        shoot="done",
        editing="done",
        verification="done",
    )

    assert workflow.earliest_safe_day(steps, date(2027, 1, 12), due_for_reel) is None


# ------------------------------------------------------------------ late, soon and Today
@pytest.mark.parametrize(
    ("due", "state", "expected"),
    [
        (date(2027, 1, 11), "todo", "late"),
        (date(2027, 1, 12), "todo", "soon"),
        (date(2027, 1, 13), "todo", "soon"),
        (date(2027, 1, 14), "todo", ""),
        (date(2027, 1, 1), "done", ""),
        (date(2027, 1, 1), "skipped", ""),
    ],
)
def test_flag(due: date, state: str, expected: str) -> None:
    assert workflow.flag({"due_on": due, "state": state}, date(2027, 1, 12)) == expected


def test_a_post_is_at_risk_while_a_work_step_is_late() -> None:
    today = date(2027, 1, 12)
    late = [{"step": "script", "due_on": date(2027, 1, 11), "state": "todo"}]
    skipped = [{"step": "script", "due_on": date(2027, 1, 11), "state": "skipped"}]

    assert workflow.at_risk(late, today)
    assert not workflow.at_risk(skipped, today)


def test_today_groups_sort_late_today_and_this_week() -> None:
    today = date(2027, 1, 12)
    items = [
        {"step": "shoot", "due_on": "2027-01-19", "state": "todo", "publish_day": "2027-01-24"},
        {"step": "script", "due_on": "2027-01-20", "state": "todo", "publish_day": "2027-01-30"},
        {"step": "idea", "due_on": "2027-01-12", "state": "todo", "publish_day": "2027-01-26"},
        {"step": "editing", "due_on": "2027-01-10", "state": "todo", "publish_day": "2027-01-14"},
        {"step": "verification", "due_on": "2027-01-10", "state": "skipped", "publish_day": "x"},
    ]

    groups = workflow.today_groups(items, today)

    assert [i["step"] for i in groups["late"]] == ["editing"]
    assert [i["step"] for i in groups["today"]] == ["idea"]
    assert [i["step"] for i in groups["week"]] == ["shoot"]  # 20 Jan is 8 days away


# ------------------------------------------------------------------ AI share
def posts(total: int, ai: int) -> list[dict[str, object]]:
    return [{"ai_media": i < ai, "archived": False} for i in range(total)]


@pytest.mark.parametrize(
    ("total", "ai", "level"),
    [
        (0, 0, ""),  # no posts yet
        (20, 1, ""),  # exactly 5%
        (19, 1, "amber"),  # 5.3%
        (10, 1, "amber"),  # exactly 10%
        (9, 1, "red"),  # 11.1%
    ],
)
def test_ai_share_colour(total: int, ai: int, level: str) -> None:
    assert workflow.ai_share(posts(total, ai))["level"] == level


def test_archived_posts_do_not_count_in_the_ai_share() -> None:
    month = [*posts(4, 0), {"ai_media": True, "archived": True}]

    assert workflow.ai_share(month) == {"posts": 4, "ai_posts": 0, "share": 0.0, "level": ""}


# ------------------------------ month counts by format (owner, 18 Dec 2026; sheet-gaps plan)
def month_post(fmt: str, day: str = "2027-01-05", **more: Any) -> dict[str, Any]:
    return {"format": fmt, "publish_day": day, "store_id": "s-cpc", **more}


def test_an_empty_month_counts_nothing() -> None:
    assert workflow.month_counts([]) == {"formats": {}, "feed": 0, "story_days": 0}


def test_feed_posts_are_every_format_but_stories() -> None:
    posts = [
        month_post("reel"),
        month_post("reel"),
        month_post("carousel"),
        month_post("image"),
        month_post("story"),
    ]

    counts = workflow.month_counts(posts)

    assert counts["formats"] == {"reel": 2, "carousel": 1, "image": 1, "story": 1}
    assert counts["feed"] == 4


def test_two_stories_on_one_day_are_one_story_day() -> None:
    posts = [
        month_post("story", "2027-01-05"),
        month_post("story", "2027-01-05"),
        month_post("story", "2027-01-06"),
    ]

    assert workflow.month_counts(posts)["story_days"] == 2


def test_on_all_each_brands_story_day_is_counted() -> None:
    posts = [
        month_post("story", "2027-01-05"),
        month_post("story", "2027-01-05", store_id="s-ridhi"),
    ]

    assert workflow.month_counts(posts)["story_days"] == 2


def test_archived_posts_are_not_counted() -> None:
    posts = [
        month_post("reel", archived=True),
        month_post("story", archived=True),
        month_post("carousel"),
    ]

    assert workflow.month_counts(posts) == {"formats": {"carousel": 1}, "feed": 1, "story_days": 0}


# ------------------------------------------------------------------ working-day dates (day plan)
# Owner, 29 Dec 2026: a Reel is made in 3 days (Idea and Script, Shoot, then Editing and the post).
DAY_PLAN_REEL = {"idea": 2, "script": 2, "shoot": 1, "editing": 0, "verification": 0, "post": 0}


def test_a_monday_reel_is_filmed_on_saturday_and_thought_up_on_friday() -> None:
    # Post Monday 11 Jan 2027, Sunday off. Plain days would put Idea and Shoot both on Saturday.
    due = workflow.working_due_dates(date(2027, 1, 11), DAY_PLAN_REEL, SUNDAY_OFF)

    assert due == {
        "idea": date(2027, 1, 8),
        "script": date(2027, 1, 8),
        "shoot": date(2027, 1, 9),
        "editing": date(2027, 1, 11),
        "verification": date(2027, 1, 11),
        "post": date(2027, 1, 11),
    }
    assert workflow.due_dates(date(2027, 1, 11), DAY_PLAN_REEL, SUNDAY_OFF)["idea"] == date(
        2027, 1, 9
    )


def test_in_a_week_without_a_day_off_working_days_are_plain_days() -> None:
    # Post Thursday 14 Jan 2027: Tuesday, Wednesday, Thursday.
    assert workflow.working_due_dates(
        date(2027, 1, 14), DAY_PLAN_REEL, SUNDAY_OFF
    ) == workflow.due_dates(date(2027, 1, 14), DAY_PLAN_REEL, SUNDAY_OFF)


def test_the_work_for_a_sunday_post_ends_on_saturday_and_keeps_its_three_days() -> None:
    due = workflow.working_due_dates(date(2027, 1, 10), DAY_PLAN_REEL, SUNDAY_OFF)

    assert (due["idea"], due["shoot"], due["editing"]) == (
        date(2027, 1, 7),
        date(2027, 1, 8),
        date(2027, 1, 9),
    )
    assert due["post"] == date(2027, 1, 10)


def test_two_days_off_in_a_row_are_both_skipped() -> None:
    # Saturday and Sunday off, post Monday 11 Jan 2027: Shoot on Friday, Idea on Thursday.
    due = workflow.working_due_dates(date(2027, 1, 11), DAY_PLAN_REEL, (6, 7))

    assert (due["idea"], due["shoot"]) == (date(2027, 1, 7), date(2027, 1, 8))


def test_working_days_count_back_over_the_new_year() -> None:
    # Post Friday 1 Jan 2027, Sunday 27 Dec off: 5 working days before is Saturday 26 Dec.
    due = workflow.working_due_dates(date(2027, 1, 1), {"idea": 5}, SUNDAY_OFF)

    assert due["idea"] == date(2026, 12, 26)


def test_with_every_day_off_working_days_are_plain_days() -> None:
    every_day = (1, 2, 3, 4, 5, 6, 7)

    due = workflow.working_due_dates(date(2027, 1, 11), DAY_PLAN_REEL, every_day)

    assert (due["idea"], due["shoot"], due["editing"]) == (
        date(2027, 1, 9),
        date(2027, 1, 10),
        date(2027, 1, 11),
    )


@pytest.mark.parametrize(
    ("count", "expected"),
    [(0, date(2027, 1, 11)), (1, date(2027, 1, 9)), (2, date(2027, 1, 8)), (-3, date(2027, 1, 11))],
)
def test_working_days_before_a_monday(count: int, expected: date) -> None:
    assert workflow.working_days_before(date(2027, 1, 11), count, frozenset(SUNDAY_OFF)) == expected

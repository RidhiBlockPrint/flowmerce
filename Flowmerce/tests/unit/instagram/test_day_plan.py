"""The 2-day carousel and the 3-day Reel behind INSTAGRAM_DAY_PLAN (owner, 29 Dec 2026;
docs/plans/instagram-day-plan.md): what the switch changes, and that off changes nothing. The rules
themselves are tested as plain functions (test_workflow.py, test_picture_prompts.py,
test_best_time.py, test_brief_rules.py). Posts and titles are made up."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

import pytest

from flowmerce.modules.cro.shopify import AnalyticsError
from flowmerce.modules.instagram import api, day_plan, engine_write, script_write, service
from flowmerce.modules.instagram.config import day_plan_on
from flowmerce.modules.instagram.service import InputError
from flowmerce.modules.seo.util import HttpError

from .test_service import ALICE, NOW, FakeDb, db, new_post, put_in_calendar
from .test_week_series import save_week, series

__all__ = ["db"]
# The timings the owner set on Lists on 29 Dec 2026.
REEL_DAYS = {"idea": 2, "script": 2, "shoot": 1, "editing": 0, "verification": 0, "post": 0}
# The three-day flow of the owner's plan of 30 Dec 2026, for Lists.
THREE_DAY_FLOW = REEL_DAYS | {"script": 1}
MONDAY = "2027-01-11"


@pytest.fixture
def switched_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_DAY_PLAN", "on")


def with_owner_timings() -> None:
    service.save_lists({"lead_times": {"reel": REEL_DAYS}, "lists_version": 0}, ALICE, NOW)


def due_of(post: dict[str, object]) -> dict[str, str]:
    steps: list[dict[str, str]] = post["steps"]  # type: ignore[assignment]
    return {s["step"]: s["due_on"] for s in steps}


# ------------------------------------------------------------------------------------ the switch
def test_the_day_plan_needs_the_instagram_module(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_DAY_PLAN", "on")
    monkeypatch.delenv("INSTAGRAM_CALENDAR", raising=False)
    assert not day_plan_on()
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    assert day_plan_on()
    monkeypatch.setenv("INSTAGRAM_DAY_PLAN", "")
    assert not day_plan_on()


def test_every_page_says_whether_the_day_plan_is_on(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert service.lists_page(NOW)["day_plan"] is False
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_DAY_PLAN", "on")
    assert service.lists_page(NOW)["day_plan"] is True


# ------------------------------------------------------------------------------------ step dates
def test_switched_off_a_monday_reel_keeps_plain_days(db: FakeDb) -> None:
    with_owner_timings()

    due = due_of(put_in_calendar(publish_day=MONDAY))

    assert (due["idea"], due["shoot"]) == ("2027-01-09", "2027-01-09")


def test_a_new_monday_reel_gets_friday_and_saturday(db: FakeDb, switched_on: None) -> None:
    with_owner_timings()

    due = due_of(put_in_calendar(publish_day=MONDAY))

    assert due == {
        "idea": "2027-01-08",
        "script": "2027-01-08",
        "shoot": "2027-01-09",
        "editing": MONDAY,
        "verification": MONDAY,
        "post": MONDAY,
    }


@pytest.mark.parametrize("fmt", ["reel", "carousel"])
@pytest.mark.parametrize(
    ("posted", "idea", "made"),
    [
        ("2027-01-14", "2027-01-12", "2027-01-13"),  # a Thursday
        (MONDAY, "2027-01-08", "2027-01-09"),  # Friday and Saturday: Sunday is off
    ],
)
def test_the_three_day_flow_is_idea_then_script_and_shoot_then_the_rest(
    db: FakeDb, switched_on: None, fmt: str, posted: str, idea: str, made: str
) -> None:
    """Owner, 30 Dec 2026: day 1 idea, day 2 script and shoot, day 3 edit, check and post, the same
    for a Reel and a carousel, once these timings are saved on Lists."""
    timings = {"lead_times": {fmt: THREE_DAY_FLOW}, "lists_version": 0}
    service.save_lists(timings, ALICE, NOW)

    due = due_of(put_in_calendar(publish_day=posted, format=fmt))

    assert due == {
        "idea": idea,
        "script": made,
        "shoot": made,
        "editing": posted,
        "verification": posted,
        "post": posted,
    }


def test_a_post_moved_to_a_monday_is_redated_in_working_days(db: FakeDb, switched_on: None) -> None:
    with_owner_timings()
    post = put_in_calendar()

    service.update_post(post["id"], {"publish_day": MONDAY, "version": 1}, ALICE, NOW)

    steps = db.steps(post["id"])
    assert (steps["idea"]["due_on"], steps["shoot"]["due_on"]) == ("2027-01-08", "2027-01-09")


def test_auto_on_a_step_gives_it_the_working_day_date(db: FakeDb, switched_on: None) -> None:
    with_owner_timings()
    post = put_in_calendar(publish_day=MONDAY)
    service.save_step(post["id"], "idea", {"due_on": "2027-01-05", "version": 1}, ALICE, NOW)

    service.save_step(post["id"], "idea", {"due_auto": True, "version": 2}, ALICE, NOW)

    idea = db.steps(post["id"])["idea"]
    assert (idea["due_on"], idea["due_by_hand"]) == ("2027-01-08", False)


def test_move_to_offers_the_first_date_that_fits_in_working_days(
    db: FakeDb, switched_on: None
) -> None:
    with_owner_timings()
    post = put_in_calendar(publish_day="2026-12-19")  # a Saturday; its Idea is due Thursday 17
    saturday = NOW + timedelta(days=2)

    page = service.post_page(post["id"], saturday)

    # In plain days Monday 21 would do (Idea on Saturday). Two working days before Monday is
    # Friday, which is gone, so the first date is Tuesday 22.
    assert page["post"]["at_risk"] is True
    assert page["post"]["move_to"] == "2026-12-22"


def test_fill_month_leaves_out_a_day_whose_steps_would_be_late_in_working_days(
    db: FakeDb, switched_on: None
) -> None:
    save_week(series())  # a Reel every Friday, its Idea 14 days ahead

    answer = service.fill_month({"brand": "cpc", "month": "2027-01", "write": True}, ALICE, NOW)

    # 14 working days before Friday 1 Jan is Wednesday 16 Dec, the day before today: too soon.
    # In plain days it is Friday 18 Dec and all five Fridays are filled.
    assert (answer["added"], answer["too_soon"], answer["first_day"]) == (4, 1, "2027-01-08")


def test_an_idea_put_in_a_filled_post_dates_its_steps_in_working_days(
    db: FakeDb, switched_on: None
) -> None:
    with_owner_timings()
    post = put_in_calendar(publish_day=MONDAY, format="story")
    frame = service.lists_page(NOW)

    assert service.fill_in_post(post["id"], new_post(publish_day=MONDAY), frame, ALICE, ())

    steps = db.steps(post["id"])
    assert (steps["idea"]["due_on"], steps["shoot"]["due_on"]) == ("2027-01-08", "2027-01-09")


def test_steps_added_to_a_half_saved_post_are_dated_in_working_days(
    db: FakeDb, switched_on: None
) -> None:
    with_owner_timings()
    post = put_in_calendar(publish_day=MONDAY)
    db.tables["ig_post_step"] = [db.steps(post["id"])["post"]]  # only its last step was stored

    service.update_post(post["id"], {"title": "A new title", "version": 1}, ALICE, NOW)

    steps = db.steps(post["id"])
    assert len(steps) == 6
    assert (steps["idea"]["due_on"], steps["shoot"]["due_on"]) == ("2027-01-08", "2027-01-09")


# ------------------------------------------------------------------------------------ the writers
def test_switched_off_the_writers_are_told_what_they_were() -> None:
    rules = engine_write.house_rules("GUIDE", [])

    assert rules.endswith("No AI pictures, no paid creators.")
    assert engine_write.AUDIENCE not in rules
    assert "15 to 25 seconds" in script_write._rules("reel")
    assert "5 to 8 rows" in script_write._rules("carousel")


def test_every_writer_is_told_who_reads_it_and_to_shoot_first(switched_on: None) -> None:
    rules = engine_write.house_rules("GUIDE", [])

    assert engine_write.AUDIENCE in rules and "women of 50 to 65" in rules
    assert "No AI pictures" not in rules
    assert "only a picture that cannot be shot there may be made with AI" in rules
    assert "it is posted with Instagram's AI label on" in rules
    # The reader is described, but the words the guide forbids stay forbidden.
    assert '"luxury", "premium"' in rules
    assert "luxury" not in engine_write.AUDIENCE and "premium" not in engine_write.AUDIENCE


def test_a_reel_is_21_seconds_in_3_second_shots_and_a_carousel_5_slides(switched_on: None) -> None:
    reel, carousel = script_write._rules("reel"), script_write._rules("carousel")

    assert "- 21 seconds unless the team asks otherwise, 7 shots of 3 seconds each" in reel
    assert "- 5 rows, one a slide" in carousel


@pytest.mark.parametrize("kind", ["reel", "carousel", "image", "story"])
def test_no_format_is_left_with_the_size_marker(kind: str, switched_on: None) -> None:
    assert script_write._SIZE not in script_write._rules(kind)


# -------------------------------------------------------------------------------- picture prompts
STRIPE = {"id": "stripe-cloth", "title": "Stripe Cloth"}
SHOP = [
    {"handle": "stripe-cloth", "title": "Stripe Cloth", "image_url": "https://cdn.example/s.jpg"},
    {"handle": "new-cloth", "title": "New Cloth", "image_url": ""},
]


def a_carousel(**changes: Any) -> dict[str, Any]:
    words = {"format": "carousel", "script": "Slide 1: the table by the window.", **changes}
    return put_in_calendar(**words)


def test_a_carousels_prompt_is_built_from_the_shops_own_photo(
    db: FakeDb, switched_on: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []
    monkeypatch.setattr(day_plan, "products_for", lambda brand: asked.append(brand) or SHOP)
    post = a_carousel(products=[STRIPE])

    answer = day_plan.picture_prompts_page(post["id"])

    assert asked == ["ridhi"]
    assert answer["slides"][0]["products"] == [
        {"title": "Stripe Cloth", "photo": "https://cdn.example/s.jpg"}
    ]
    assert "real products sold by Ridhi" in answer["slides"][0]["prompt"]


def test_a_product_the_shop_has_no_photo_of_gives_no_prompt(
    db: FakeDb, switched_on: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(day_plan, "products_for", lambda brand: SHOP)
    post = a_carousel(products=[{"id": "new-cloth", "title": "New Cloth"}])

    answer = day_plan.picture_prompts_page(post["id"])

    assert answer["available"] is False and "No photo of New Cloth" in answer["why"]


def test_an_unknown_post_is_named(db: FakeDb, switched_on: None) -> None:
    with pytest.raises(InputError, match="post id is not valid"):
        day_plan.picture_prompts_page("not-an-id")


# ------------------------------------------------------------------------------- a time to post
def visits(by_hour: dict[int, int], source: str = "shopify_sessions") -> dict[str, Any]:
    """CRO's answer with Monday's visits by hour."""
    cells = [{"weekday": 0, "hour": h, "sessions": n, "orders": 0} for h, n in by_hour.items()]
    return {"cells": cells, "source": source}


def test_the_time_comes_from_the_stores_last_28_days_in_its_own_zone(
    db: FakeDb, switched_on: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, int]] = []

    def heat(brand: str, days: int) -> dict[str, Any]:
        asked.append((brand, days))
        return visits({9: 300, 10: 100, 20: 250})

    monkeypatch.setattr(day_plan.cro_service, "buy_heatmap", heat)

    found = day_plan.best_time_page("cpc", "2027-01-04")  # a Monday

    assert asked == [("cpc", 28)]
    assert (found["time"], found["weekday"]) == ("09:00", "Monday")
    assert (found["timezone"], found["days"]) == ("America/Phoenix", 28)


def test_another_weekday_than_the_visits_gives_no_time(
    db: FakeDb, switched_on: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(day_plan.cro_service, "buy_heatmap", lambda brand, days: visits({9: 900}))

    found = day_plan.best_time_page("ridhi", "2027-01-05")  # a Tuesday

    assert found["available"] is False and "on a Tuesday" in found["why"]
    assert found["timezone"] == "America/New_York"


def test_visits_that_cannot_be_read_keep_the_teams_time_and_are_logged(
    db: FakeDb,
    switched_on: None,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def refused(brand: str, days: int) -> dict[str, Any]:
        raise AnalyticsError("not_configured", "Shopify is not connected.")

    monkeypatch.setattr(day_plan.cro_service, "buy_heatmap", refused)

    with caplog.at_level(logging.WARNING):
        found = day_plan.best_time_page("ridhi", "2027-01-04")

    assert found == {"available": False, "why": day_plan.NOT_READ}
    assert "ridhi visits not read (Shopify is not connected.)" in caplog.text


@pytest.mark.parametrize(
    ("brand", "day", "why"),
    [
        ("all", "2027-01-04", "Choose the post's brand"),
        ("ridhi", "soon", "post date as YYYY-MM-DD"),
    ],
)
def test_a_time_needs_one_brand_and_a_date(
    db: FakeDb, switched_on: None, brand: str, day: str, why: str
) -> None:
    with pytest.raises(InputError, match=why):
        day_plan.best_time_page(brand, day)


# ------------------------------------------------------------------------- switched off, no reads
def test_switched_off_the_two_reads_answer_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    read: list[str] = []

    with pytest.raises(HttpError) as refused:
        api._day_plan_call(lambda: read.append("read"))

    assert (refused.value.status, read) == (404, [])
    assert "INSTAGRAM_DAY_PLAN" in refused.value.message


def test_switched_on_the_two_reads_run(switched_on: None) -> None:
    assert api._day_plan_call(lambda: "read") == "read"

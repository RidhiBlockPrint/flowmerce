"""A gift round's status line and next button (modules/instagram/round_steps.py; owner, 24 Dec
2026): what is offered at each step, follow-ups and reminders once they are due, endings that can be
taken back, and stages skipped or left out. Then the same presses saved through the round's own
rule. Today is an input."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import pytest
from tests.unit.instagram.test_collabs import SUNDAY, T, gift_round
from tests.unit.instagram.test_creator_work import (
    CreatorDb,
    add_creator,
    change_round,
    date_stages,
    db,  # noqa: F401  (the in-memory database fixture)
    start_round,
)
from tests.unit.instagram.test_service import ALICE, NOW

from flowmerce.modules.instagram import collab_service, collabs, round_steps

TODAY = date(2026, 12, 24)
LINK = "https://www.instagram.com/p/ABC123/"


def steps(send_gift: bool = True, today: date = TODAY, **stages: Any) -> dict[str, Any]:
    r = {"creator_id": "c1", **gift_round(**stages)}
    due = collabs.reminders(r, T, SUNDAY, today)
    return round_steps.round_steps(r, due, today, send_gift=send_gift)


def offered(found: dict[str, Any]) -> list[str]:
    presses = [found["main"], *found["others"]] if found["main"] else []
    return [p["key"] for p in presses]


def line(found: dict[str, Any]) -> list[tuple[str, str]]:
    return [(s["label"], s["state"]) for s in found["path"]]


# ----------------------------------------------------------------------------------- what is next
def test_a_new_round_asks_only_whether_the_creator_was_messaged() -> None:
    found = steps(shortlisted="2026-12-24")

    assert found["main"] == {
        "key": "contacted",
        "label": "I messaged them",
        "opens": None,
        "saves": {"stages": {"contacted": {"today": True}}},
        "message": "first_message",
    }
    assert offered(found) == ["contacted", "agreed"]


def test_a_messaged_creator_may_answer_and_a_follow_up_leads_from_the_day_it_is_due() -> None:
    # Messaged Friday 18 Dec: the follow-up is due four days later, Tuesday 22 Dec.
    before = steps(contacted="2026-12-18", today=date(2026, 12, 21))
    on_the_day = steps(contacted="2026-12-18", today=date(2026, 12, 22))

    assert offered(before) == ["agreed", "declined", "follow_up_1"]
    assert offered(on_the_day) == ["follow_up_1", "agreed", "declined"]


def test_after_two_follow_ups_the_round_can_be_ended_for_no_reply() -> None:
    sent = {"contacted": "2026-12-01", "follow_up_1": "2026-12-05", "follow_up_2": "2026-12-12"}

    assert offered(steps(**sent, today=date(2026, 12, 18))) == ["agreed", "declined", "no_reply"]
    assert offered(steps(**sent, today=date(2026, 12, 19))) == ["no_reply", "agreed", "declined"]


def test_a_second_follow_up_without_a_first_never_asks_for_the_first() -> None:
    found = steps(contacted="2026-12-01", follow_up_2="2026-12-10")

    assert offered(found) == ["no_reply", "agreed", "declined"]


def test_skipping_only_the_second_follow_up_still_offers_the_first() -> None:
    found = steps(contacted="2026-12-01", follow_up_2=True)

    assert offered(found)[0] == "follow_up_1"


def test_an_agreed_round_leads_to_the_gift_form_only_while_flowmerce_sends_gifts() -> None:
    by_flowmerce = steps(agreed="2026-12-20")
    by_hand = steps(agreed="2026-12-20", send_gift=False)

    assert by_flowmerce["main"]["opens"] == "gift" and by_flowmerce["main"]["saves"] is None
    assert offered(by_flowmerce) == ["send_gift", "gift_sent"]
    assert offered(by_hand) == ["gift_sent"]


def test_a_sent_gift_waits_for_the_post_and_asks_about_arrival_once_due() -> None:
    fresh = steps(gift_sent="2026-12-20")
    a_week_on = steps(gift_sent="2026-12-17")
    arrived = steps(gift_sent="2026-12-17", arrival_checked="2026-12-21")

    assert offered(fresh) == ["posted", "arrival_checked", "not_posted"]
    assert offered(a_week_on) == ["arrival_checked", "posted", "not_posted"]
    assert offered(arrived) == ["posted", "not_posted"]


def test_a_gentle_reminder_leads_once_the_post_is_a_week_late() -> None:
    first = steps(gift_sent="2026-11-01", arrival_checked="2026-11-08")
    second = steps(gift_sent="2026-11-01", reminder_1="2026-12-10", arrival_checked="2026-11-08")

    unanswered = steps(gift_sent="2026-11-01")

    assert offered(first)[0] == "reminder_1"
    assert offered(unanswered) == ["reminder_1", "posted", "arrival_checked", "not_posted"]
    assert offered(second)[0] == "reminder_2"


def test_they_posted_asks_for_the_link() -> None:
    assert steps(gift_sent="2026-12-20")["main"]["opens"] == "link"


def test_after_the_post_the_round_closes_and_a_reshare_answer_is_asked_once() -> None:
    posted = {"gift_sent": "2026-12-01", "posted": "2026-12-20"}

    assert offered(steps(**posted)) == ["close_repeat", "close_one_off", "rights_given"]
    answered = steps(**posted, rights_refused="2026-12-21")
    assert offered(answered) == ["close_repeat", "close_one_off"]


@pytest.mark.parametrize("ending", ["declined", "no_reply"])
def test_a_yes_after_a_no_takes_the_no_back(ending: str) -> None:
    found = steps(contacted="2026-12-01", **{ending: "2026-12-10"})

    assert found["main"]["saves"]["stages"] == {
        "agreed": {"today": True},
        "declined": None,
        "no_reply": None,
    }


def test_nothing_is_offered_once_closed_archived_forgotten_or_not_to_contact() -> None:
    open_round = {"creator_id": "c1", **gift_round(contacted="2026-12-20")}
    stopped = [
        {**open_round, **gift_round(posted="2026-12-01", closed="2026-12-02")},
        {**open_round, "archived": True},
        {**open_round, "creator_id": None},
        {**open_round, "creator": {"do_not_work": True}},
    ]

    for r in stopped:
        assert offered(round_steps.round_steps(r, [], TODAY, send_gift=True)) == []


# -------------------------------------------------------------------------------- the status line
def test_the_line_shows_the_dates_done_the_step_now_and_the_steps_to_come() -> None:
    found = steps(shortlisted="2026-12-01", agreed="2026-12-05", gift_sent="2026-12-08")

    assert line(found) == [
        ("Shortlisted", "done"),
        ("Contacted", "skipped"),  # never dated, and passed
        ("Agreed", "done"),
        ("Gift sent", "current"),
        ("Posted", "later"),
        ("Closed", "later"),
    ]
    assert found["path"][3]["on"] == "2026-12-08"


def test_an_ending_stands_in_the_place_of_the_step_that_did_not_happen() -> None:
    found = steps(shortlisted="2026-12-01", contacted="2026-12-02", declined="2026-12-05")

    assert line(found)[2] == ("Declined", "current")
    assert found["path"][2]["on"] == "2026-12-05"


def test_a_skipped_step_counts_as_passed_but_a_skipped_ending_does_not() -> None:
    assert offered(steps(shortlisted="2026-12-01", contacted=True))[0] == "agreed"
    assert offered(steps(agreed="2026-12-01", declined=True))[0] == "send_gift"


def test_every_stage_has_a_place_on_the_line() -> None:
    for stage in collabs.STAGES:
        now = [s for s in steps(**{stage: "2026-12-20"})["path"] if s["state"] == "current"]
        assert len(now) == 1, stage


# ------------------------------------------------------------------------- the presses, saved
def press(r: dict[str, Any], key: str) -> dict[str, Any]:
    found = collab_service.collab_page(r["id"], NOW)["collab"]["steps"]
    step = next(p for p in (found["main"], *found["others"]) if p["key"] == key)
    return change_round(r, **step["saves"])


@pytest.fixture(autouse=True)
def gifts_by_hand(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("INSTAGRAM_GIFT_SEND", "")
    yield


def test_a_whole_round_is_pressed_through_without_typing_a_date(
    db: CreatorDb,  # noqa: F811
) -> None:
    r = start_round(add_creator())
    for key in ("contacted", "agreed", "gift_sent", "posted", "close_repeat"):
        r = press(r, key)

    assert set(r["stages"]) == {
        "shortlisted",
        "contacted",
        "agreed",
        "gift_sent",
        "posted",
        "closed",
    }
    assert {e["on"] for e in r["stages"].values()} == {"2026-12-17"}
    assert (r["stage"], r["close_outcome"]) == ("closed", "repeat")
    assert db.round(r["id"])["gift_sent_on"] == "2026-12-17"


def test_the_link_to_their_post_dates_posted_and_takes_back_not_posted(
    db: CreatorDb,  # noqa: F811
) -> None:
    r = date_stages(start_round(add_creator()), gift_sent="2026-12-01", not_posted="2026-12-15")

    r = change_round(r, posted_url=LINK)

    assert r["stages"]["posted"] == {"on": "2026-12-17"} and "not_posted" not in r["stages"]
    assert r["stage"] == "posted"


def test_a_posted_date_already_there_is_kept_when_the_link_comes(
    db: CreatorDb,  # noqa: F811
) -> None:
    r = date_stages(start_round(add_creator()), posted="2026-12-10")

    assert change_round(r, posted_url=LINK)["stages"]["posted"] == {"on": "2026-12-10"}


def test_saving_the_same_link_or_taking_it_away_dates_nothing(
    db: CreatorDb,  # noqa: F811
) -> None:
    r = date_stages(change_round(start_round(add_creator()), posted_url=LINK), posted=None)

    r = change_round(r, posted_url=LINK, notes="again")
    r = change_round(r, posted_url="")

    assert "posted" not in r["stages"]


def test_the_round_page_offers_the_gift_form_once_gifts_are_real(
    db: CreatorDb,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("CALENDAR", "CREATOR_WORK", "GIFT_ORDERS", "GIFT_AMAZON", "GIFT_SEND"):
        monkeypatch.setenv(f"INSTAGRAM_{name}", "on")
    r = date_stages(start_round(add_creator()), agreed="2026-12-16")

    found = collab_service.update_collab(
        r["id"], {"version": r["version"], "notes": "x"}, ALICE, NOW
    )

    assert found["collab"]["steps"]["main"]["opens"] == "gift"


def test_a_press_is_dated_the_day_it_is_saved_not_the_day_the_page_was_opened(
    db: CreatorDb,  # noqa: F811
) -> None:
    r = start_round(add_creator())
    opened = collab_service.collab_page(r["id"], NOW)["collab"]["steps"]["main"]

    body = {"version": r["version"], **opened["saves"]}
    saved = collab_service.update_collab(r["id"], body, ALICE, NOW + timedelta(days=1))

    assert saved["collab"]["stages"]["contacted"] == {"on": "2026-12-18"}


def test_a_creator_who_already_said_yes_counts_as_contacted_too(
    db: CreatorDb,  # noqa: F811
) -> None:
    r = press(start_round(add_creator()), "agreed")

    assert r["stages"]["contacted"] == r["stages"]["agreed"] == {"on": "2026-12-17"}


def test_undoing_posted_puts_an_earlier_link_back_without_dating_posted_again(
    db: CreatorDb,  # noqa: F811
) -> None:
    r = change_round(start_round(add_creator()), posted_url=LINK)
    r = date_stages(r, gift_sent="2026-12-01", posted=None)
    r = change_round(r, posted_url=LINK + "?new", stages={"posted": {"today": True}})
    assert r["stage"] == "posted"

    r = change_round(r, posted_url=LINK, stages={"posted": None})  # what undoOf sends

    assert "posted" not in r["stages"] and r["posted_url"] == LINK


def test_undoing_a_close_puts_an_earlier_outcome_back_without_closing_again(
    db: CreatorDb,  # noqa: F811
) -> None:
    r = change_round(start_round(add_creator()), close_outcome="repeat")
    r = change_round(date_stages(r, closed=None), close_outcome="one_off")
    assert r["stage"] == "closed"

    r = change_round(r, close_outcome="repeat", stages={"closed": None})  # what undoOf sends

    assert "closed" not in r["stages"] and r["close_outcome"] == "repeat"

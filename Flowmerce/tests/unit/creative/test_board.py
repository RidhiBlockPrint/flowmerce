"""Creative > To make: the rules of the board (owner, 22 Dec 2026). Made-up ads; no database."""

from __future__ import annotations

import json
from typing import Any

import pytest

from flowmerce.modules.creative import board

READY = {"owner_name": "Asha", "due_date": "2026-12-28", "words_status": "approved"}


def card(stage: str = "brief", **more: Any) -> dict[str, Any]:
    return {
        "title": "CR396-C: Hook",
        "stage": stage,
        "source": "version",
        "source_id": "video:CR396-C",
        "brief": {"code": "CR396-C", "creative": "CR396"},
        **READY,
        **more,
    }


def row(letter: str = "C", vtype: str = "hook_text", **more: Any) -> dict[str, Any]:
    return {
        "item_id": f"video:CR396-{letter}",
        "version_id": f"CR396-{letter}",
        "type": vtype,
        "label": "Hook - on-screen text only",
        "cells": {
            "footage": {"change": False, "text": "KEEP"},
            "text": {"change": True, "text": "CHANGE → the new words"},
        },
        "needs": "Edit job",
        "sizes": "9:16",
        "file_name": "CR396-C_9x16.mp4",
        "in_meta": False,
        **more,
    }


def winner(code: str = "CR396", priority: int = 1, **more: Any) -> dict[str, Any]:
    return {
        "creative": code,
        "ad_id": "11",
        "name": f"{code} | Tablecloth",
        "priority": priority,
        "weak": ["hook"],
        "won": True,
        "leave": None,
        "rows": [row()],
        "headline": "Guests?",
        "primary_text": "Only $49 today.",
        "results": {"last_30": {"roas": 4.4, "purchases": 31}, "spend_30": 912.5},
        **more,
    }


# ------------------------------------------------------------------------------------- moving
@pytest.mark.parametrize(
    ("lacks", "said"),
    [
        ({"owner_name": None}, "needs an owner before Making"),
        ({"due_date": None}, "needs a due date before Making"),
        ({"words_status": "draft"}, "needs approved words before Making"),
        (
            {"owner_name": None, "due_date": None, "words_status": "none"},
            "needs an owner, a due date and approved words before Making",
        ),
    ],
)
def test_making_starts_only_with_an_owner_a_date_and_approved_words(
    lacks: dict[str, Any], said: str
) -> None:
    with pytest.raises(board.BoardError, match=said):
        board.check_move(card(**lacks), "making")
    board.check_move(card(), "making")


@pytest.mark.parametrize(
    ("now", "to"),
    [
        ("brief", "review"),
        ("brief", "live"),
        ("making", "live"),
        ("review", "live"),
        ("review", "brief"),
        ("dropped", "making"),
        ("making", "nowhere"),
        ("brief", "brief"),
    ],
)
def test_a_card_cannot_skip_a_stage(now: str, to: str) -> None:
    with pytest.raises(board.BoardError):
        board.check_move(card(now), to)


@pytest.mark.parametrize(
    ("now", "to"),
    [
        ("making", "review"),
        ("making", "brief"),
        ("review", "making"),
        ("brief", "dropped"),
        ("dropped", "brief"),
    ],
)
def test_a_card_goes_on_back_and_away(now: str, to: str) -> None:
    board.check_move(card(now), to)


def test_words_changed_while_being_made_must_be_approved_before_review() -> None:
    with pytest.raises(board.BoardError, match="approved words before Review"):
        board.check_move(card("making", words_status="draft"), "review")
    board.check_move(card("review", words_status="draft"), "making")  # sending back needs nothing


def test_live_is_the_ad_named_with_the_versions_code_or_the_linked_one() -> None:
    assert board.live_ad(card("making"), {"CR396-C": "77"}) == "77"
    assert board.live_ad(card("making"), {"CR396-D": "77"}) is None
    assert board.live_ad(card("review", live_ad_id="88"), {"CR396-C": "77"}) == "88"
    assert board.live_ad(card("dropped"), {"CR396-C": "77"}) is None
    idea = card("making", source="concept", brief={})
    assert board.live_ad(idea, {"": "77"}) is None, "a new idea has no code to be found by"


# ------------------------------------------------------------------------------------- no money
@pytest.mark.parametrize(
    ("said", "left"),
    [
        ("Guests ask about it. It had a ROAS of 3.0.", "Guests ask about it."),
        ("Spend 1,222,696 INR", ""),
        ("Won 346 purchases\nKeep the stripes", "Keep the stripes"),
        ("At $49 it sold. New angle: gifts.", "New angle: gifts."),
        ("Reorder the shots.", "Reorder the shots."),
        ("Spent Rs. 45,000 in June. Keep it.", "Keep it."),
        ("Rs500 a day. Keep it.", "Keep it."),
        ("Total spends were high at 40k. Keep it.", "Keep it."),
        (None, ""),
    ],
)
def test_a_sentence_with_a_result_is_left_out(said: str | None, left: str) -> None:
    assert board.without_money(said) == left


def test_a_brief_names_no_result_and_keeps_the_ads_own_words() -> None:
    brief = board.version_brief(winner(), row(), [])
    words = json.dumps(brief)
    assert "4.4" not in words and "912.5" not in words and "roas" not in words.lower()
    assert brief["ad"]["primaryText"] == "Only $49 today."
    assert brief["changes"] == [{"what": "text", "text": "the new words"}]
    assert brief["keep"] == ["footage"]
    assert "on-screen text" in brief["firstSeconds"]


def test_a_brief_without_a_new_opening_keeps_the_first_seconds() -> None:
    brief = board.version_brief(winner(), row("A", "print_swap"), [])
    assert brief["firstSeconds"] == "Keep the ad's first 3 seconds exactly."
    static = board.version_brief(winner(), {**row(), "item_id": "static:CR396-C"}, [])
    assert static["firstSeconds"] is None


@pytest.mark.parametrize(
    ("won", "picked", "offered"), [(True, False, 1), (False, False, 0), (False, True, 1)]
)
def test_only_an_ad_that_won_or_was_picked_by_hand_is_an_idea(
    won: bool, picked: bool, offered: int
) -> None:
    found = board.next_versions([winner(won=won, picked=picked)], [], {})
    assert len(found) == offered


def test_only_an_ad_that_won_is_called_a_winner() -> None:
    def why(**more: Any) -> str:
        w, r = winner(**more), row("A", "print_swap")
        said = board.version_brief(w, r, [])["why"]
        assert board.suggestion(w, r)["why"] == said, "the idea and its card say the same"
        return str(said)

    assert why() == "A winning ad: change one thing and keep the rest."
    lost = "This ad has not won: change one thing and see if it sells better."
    assert why(won=False) == lost


# ------------------------------------------------------------------------------------- ideas
def test_the_weekly_plan_leads_and_other_work_is_not_an_idea() -> None:
    concept = {"id": "c1", "title": "Stripes", "hook": "For winter", "angle": "Season"}
    plan = [
        {
            "id": "w1",
            "status": "open",
            "title": "Gift ad",
            "concept": {"hook": "Give"},
            "why": "Good hook. Spend was low.",
            "claimProblems": ["Not confirmed."],
        },
        {"id": "w2", "status": "open", "title": "Stop an ad", "concept": None},
        {"id": "w3", "status": "skipped", "title": "No", "concept": {"hook": "x"}},
    ]
    found = board.ideas(plan, [concept, {"id": "c2", "title": "Used"}], [], ["c2"])
    assert [(i["source"], i["id"]) for i in found] == [("plan", "w1"), ("concept", "c1")]
    assert found[0]["why"] == "Good hook." and found[0]["problems"] == ["Not confirmed."]


def test_a_started_idea_leaves_the_column() -> None:
    started = card(source="concept", source_id="c1")
    assert board.ideas([], [{"id": "c1", "title": "Stripes"}], [started], []) == []


def test_one_next_version_per_winner_the_most_urgent_first() -> None:
    rows = [row(), row("D", "hook_voiceover")]
    later = {**winner("CR1", 3), "rows": [{**row("E"), "item_id": "video:CR1-E"}]}
    found = board.next_versions([later, winner(rows=rows)], [], {})
    assert [i["id"] for i in found] == ["video:CR396-C", "video:CR1-E"]
    assert found[0]["why"] == "Its opening keeps fewer viewers than your usual video."


@pytest.mark.parametrize(
    ("first", "saved"),
    [
        (row("X", "christmas"), {}),
        (row("B", in_meta=True), {}),
        (row("B"), {"video:CR396-B": {"status": "in_progress"}}),
    ],
)
def test_the_next_version_skips_what_is_made_begun_or_christmas(
    first: dict[str, Any], saved: dict[str, Any]
) -> None:
    [found] = board.next_versions([winner(rows=[first, row()])], [], saved)
    assert found["id"] == "video:CR396-C"


def test_no_second_version_while_one_of_the_same_ad_is_being_made() -> None:
    w = winner(rows=[row(), row("D", "hook_voiceover")])
    assert board.next_versions([w], [card("making")], {}) == []
    [after] = board.next_versions([w], [card("dropped")], {})
    assert after["id"] == "video:CR396-D", "a dropped version is not suggested again"


@pytest.mark.parametrize("flag", ["cross", "sale_only"])
def test_only_winners_are_suggested(flag: str) -> None:
    assert board.next_versions([winner(**{flag: True})], [], {}) == []


@pytest.mark.parametrize(
    ("name", "suggested"),
    [
        ("CR493 | XMAS | Border", 0),
        ("CR396_E|xmas|Reel", 0),
        ("Merry Christmas table", 0),
        ("CR1 | Border | Reel", 1),
    ],
)
def test_a_christmas_ad_gets_no_suggested_version(name: str, suggested: int) -> None:
    assert len(board.next_versions([winner(name=name)], [], {})) == suggested


# ------------------------------------------------------------------------------------- new ads
def test_a_new_ad_can_be_a_video_or_a_static() -> None:
    concept = {"hook": "Guests?", "message": "Now $49.", "angle": "High ROAS. Hosting."}
    brief = board.concept_brief(concept, "video")
    assert brief["changes"] == [
        {"what": "Angle", "text": "Hosting."},
        {"what": "Message", "text": "Now $49."},
    ]
    static = board.as_kind(brief, "static")
    assert (static["kind"], static["firstSeconds"]) == ("static", None)
    assert static["sizes"] == board.NEW_SIZES["static"]
    assert board.as_kind(static, "video") == brief
    with pytest.raises(board.BoardError):
        board.as_kind(board.version_brief(winner(), row(), []), "static")
    with pytest.raises(board.BoardError):
        board.as_kind(brief, "poster")


def test_the_packs_notes_are_kept_without_what_its_test_costs() -> None:
    reel = {"reel": {"shots": [{"visual": "Table, $49 tag"}]}}
    test = {"variable": "hook", "success_metric": "CPA", "variants": ["A", "B"]}
    notes = board.production_notes(reel, test)
    assert notes["formats"] == reel
    assert notes["test"] == {"variable": "hook", "success_metric": "", "variants": ["A", "B"]}
    assert board.production_notes(None, None) == {"formats": {}, "test": None}
    assert (board.pack_kind(reel), board.pack_kind({})) == ("video", "static")

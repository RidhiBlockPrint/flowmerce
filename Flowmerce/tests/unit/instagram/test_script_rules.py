"""The shot plan's plain rules (modules/instagram/script_rules.py and script_checks.py): what a plan
may hold, what is marked wrong in it, and the older boxes it fills. No Claude, no database; the post
date is passed in."""

from __future__ import annotations

from copy import deepcopy
from datetime import date
from typing import Any

import pytest

from flowmerce.modules.instagram import script_checks, script_rules, script_write
from flowmerce.modules.instagram.service import TEXT_LIMITS

VINE = {"id": "vine", "title": "Vine Cloth"}
CHRISTMAS_WEEK, JANUARY = date(2026, 12, 23), date(2027, 1, 20)


def shot(start: int, end: int, **changes: Any) -> dict[str, Any]:
    return {
        "from": start, "to": end, "camera": "Eye height, 3 feet away", "movement": "Still",
        "action": "Hands smooth the cloth", "placement": "Over the whole table",
        "light": "Window on the left", "words": "", "voice": "", "sound": "Cloth moving",
        "products": [VINE], **changes,
    }  # fmt: skip


def plan(fmt: str = "reel", **changes: Any) -> dict[str, Any]:
    """A plan with nothing wrong in it."""
    rows = {
        "reel": [shot(0, 3, words="One cloth"), shot(3, 9, voice="It softens"), shot(9, 15)],
        "carousel": [shot(0, 0, words="Swipe"), shot(0, 0)],
        "image": [shot(0, 0), shot(0, 0)],
        "story": [shot(0, 0, words="Which one?", sticker="Poll: blue or red")],
    }[fmt]
    return {
        "format": fmt, "big_idea": "One cloth changes a room", "theme": "Quiet morning light",
        "caption": "One cloth. Link in our bio.", "length": 15 if fmt == "reel" else 0,
        "before": {"sizes": "The size that fits your table", "props": "Two plates", "place": "",
                   "time_of_day": "Morning", "people": "One pair of hands"},
        "openings": ["One cloth", "Look closer", "Start here"] if fmt == "reel" else [],
        "opening": 0, "rows": rows, **changes,
    }  # fmt: skip


def wrong(p: dict[str, Any], **known: Any) -> list[tuple[str, int | None]]:
    """The problems of a plan as (kind, row)."""
    facts = {
        "fmt": p["format"], "day": CHRISTMAS_WEEK, "in_shop": {"vine"}, "confirmed_claims": (),
        "limits": TEXT_LIMITS, "caption": p["caption"], **known,
    }  # fmt: skip
    found = script_checks.problems(p, script_checks.Known(**facts))
    return [(f["key"], f["row"]) for f in found]


# ---------------------------------------------------------------------------------- what is marked
@pytest.mark.parametrize("fmt", ["reel", "carousel", "image", "story"])
def test_a_good_plan_of_every_format_has_no_problem(fmt: str) -> None:
    assert wrong(plan(fmt)) == []


@pytest.mark.parametrize(
    ("rows", "length", "problem"),
    [
        ([shot(0, 3), shot(4, 9)], 9, ("seconds", 1)),  # a second nobody films
        ([shot(0, 3), shot(2, 9)], 9, ("seconds", 1)),  # two shots at once
        ([shot(1, 3), shot(3, 9)], 9, ("seconds", 0)),  # does not start at 0
        ([shot(0, 3), shot(3, 3)], 3, ("seconds", 1)),  # no length
        ([shot(0, 4), shot(4, 9)], 9, ("first_shot", 0)),
        ([shot(0, 3), shot(3, 9)], 12, ("length", None)),  # ends before the Reel does
        ([shot(0, 3), shot(3, 91)], 91, ("length", None)),
    ],
)
def test_the_seconds_run_from_zero_to_the_end(
    rows: list[dict[str, Any]], length: int, problem: tuple[str, int | None]
) -> None:
    assert problem in wrong(plan(rows=rows, length=length))


def test_a_ninety_second_reel_is_the_longest() -> None:
    assert wrong(plan(rows=[shot(0, 3), shot(3, 90)], length=90)) == []


def test_every_product_must_be_in_that_stores_catalogue() -> None:
    assert wrong(plan(), in_shop={"other"}) == [("product", 0), ("product", 1), ("product", 2)]
    made_up = [shot(0, 3, products=[{"id": "", "title": "P99"}])]
    assert wrong(plan(rows=made_up, length=3)) == [("product", 0)]


def test_a_catalogue_that_could_not_be_read_marks_no_product() -> None:
    assert wrong(plan(), in_shop=()) == []


@pytest.mark.parametrize("place", ["words", "voice"])
def test_an_unconfirmed_claim_is_marked_on_its_own_shot(place: str) -> None:
    rows = [shot(0, 3), shot(3, 9, **{place: "Free shipping today"})]
    p = plan(rows=rows, length=9)
    assert wrong(p) == [("claim:free_shipping", 1)]
    assert wrong(p, confirmed_claims={"free_shipping"}) == []


def test_openings_the_caption_and_a_sticker_are_read_too() -> None:
    claimed = ["Free shipping", "Look closer", "Start here"]
    assert wrong(plan(openings=claimed)) == [("claim:free_shipping", None)]
    late = "Order by December 20. Link in our bio."
    assert wrong(plan(caption=late), confirmed_claims={"date_promise"}) == [
        ("claim:date_promise", None)
    ]
    frame = shot(0, 0, words="Hello", sticker="Link: free shipping")
    assert wrong(plan("story", rows=[frame])) == [("claim:free_shipping", 0)]


def test_our_sales_are_never_said_in_public() -> None:
    p = plan(rows=[shot(0, 3), shot(3, 9, voice="Our best seller, softly laid")])
    assert ("sales_talk", 1) in wrong(p)


def test_the_posts_own_caption_is_checked_not_the_older_draft() -> None:
    assert wrong(plan(), caption="Free shipping") == [("claim:free_shipping", None)]


def test_five_hashtags_are_the_most() -> None:
    assert wrong(plan(), hashtags="#a1 #b2 #c3 #d4 #e5") == []
    assert wrong(plan(), hashtags="#a1 #b2 #c3 #d4 #e5 #f6") == [("hashtags", None)]


def test_a_season_that_is_over_is_marked_also_inside_a_hashtag() -> None:
    festive = plan(theme="A Christmas table")
    assert wrong(festive) == [] and wrong(festive, day=JANUARY) == [("season", None)]
    assert wrong(plan(), hashtags="#christmastable") == []
    assert wrong(plan(), hashtags="#christmastable", day=JANUARY) == [("season", None)]


def test_what_is_done_in_a_shot_is_read_for_protected_names() -> None:
    rows = [shot(0, 3, action="Guests watch the Super Bowl")]
    assert wrong(plan(rows=rows, length=3)) == [("protected", 0)]


def test_a_reel_needs_three_different_openings() -> None:
    assert wrong(plan(openings=["One cloth", "One cloth", "Look"])) == [("openings", None)]


def test_a_shot_says_what_happens_and_a_frame_what_is_written() -> None:
    assert wrong(plan(rows=[shot(0, 3, action="")], length=3)) == [("empty", 0)]
    assert wrong(plan("story", rows=[shot(0, 0, words="", sticker="")])) == [("empty", 0)]


def test_a_changed_format_and_too_many_rows_are_marked() -> None:
    assert wrong(plan(), fmt="carousel") == [("format", None)]
    frames = [shot(0, 0, words="Hi", sticker="") for _ in range(11)]
    assert wrong(plan("story", rows=frames)) == [("rows", None)]


# ----------------------------------------------------------------------------- the older boxes
def test_the_plan_fills_the_older_boxes_row_by_row() -> None:
    filled = script_rules.boxes(plan(opening=1))
    assert filled["hook"] == "Look closer"
    assert filled["voiceover"] == "Shot 2 (3-9 s): It softens"
    assert filled["on_screen_text"] == "Shot 1 (0-3 s): One cloth"
    first = filled["shot_list"].split("\n\n")[0].splitlines()
    assert first[:2] == ["Shot 1 (0-3 s)", "Camera: Eye height, 3 feet away"]
    assert "Place" not in filled["props"] and "Time of day: Morning" in filled["props"]


def test_a_storys_frames_come_from_the_plan() -> None:
    (frame,) = script_rules.boxes(plan("story"))["story_frames"]
    assert (frame["text"], frame["sticker"]) == ("Which one?", "Poll: blue or red")


def test_words_too_long_for_a_box_are_said_never_cut() -> None:
    long = plan(rows=[shot(0, 3), *[shot(3, 9, camera="c" * 600) for _ in range(9)]])
    filled = script_rules.boxes(long)
    stored = script_rules.fitting(filled, TEXT_LIMITS)
    assert stored["shot_list"] == script_rules.TOO_LONG and stored["script"] == filled["script"]
    assert ("long:shot_list", None) in wrong(long)


def test_a_box_holding_exactly_its_limit_is_not_too_long() -> None:
    assert script_rules.too_long({"hook": "h" * 1000}, {"hook": 1000}) == []
    assert script_rules.too_long({"hook": "h" * 1001}, {"hook": 1000}) == ["hook"]


def test_who_the_boxes_belong_to() -> None:
    wanted = {"hook": "New", "script": "New script"}
    old = {"hook": "Old", "script": "Old script"}
    state = script_rules.box_state
    assert state(wanted, wanted, None) == script_rules.SAME
    assert state({"hook": None, "script": ""}, wanted, None) == script_rules.BEHIND
    assert state(old, wanted, old) == script_rules.BEHIND
    assert state({**old, "hook": "Mine"}, wanted, old) == script_rules.CHANGED
    assert state(old, wanted, None) == script_rules.CHANGED


# -------------------------------------------------------------------------- a plan a person changed
def test_a_longer_shot_moves_the_ones_after_it() -> None:
    sent = plan()
    sent["rows"][1]["to"] = 11
    kept = script_rules.checked_plan(sent, plan())
    assert [(r["from"], r["to"]) for r in kept["rows"]] == [(0, 3), (3, 11), (11, 17)]
    assert kept["length"] == 17


def test_a_checked_plan_keeps_only_what_a_plan_has() -> None:
    sent = {**plan(), "cost": 1, "opening": 7}
    sent["rows"][0]["sticker"] = "not in a Reel"
    kept = script_rules.checked_plan(sent, plan())
    assert "cost" not in kept and "sticker" not in kept["rows"][0] and kept["opening"] == 0


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"rows": []}, "1 to 20"),
        ({"rows": [shot(0, 1)] * 21}, "1 to 20"),
        ({"rows": [shot(0, 0)]}, "Shot 1"),
        ({"rows": [shot(0, 61)]}, "Shot 1"),
        ({"rows": [shot(0, "x")]}, "Shot 1"),  # type: ignore[arg-type]
        ({"rows": [shot(0, 3), shot(3, 6, voice="v" * 501)]}, "Shot 2: Spoken words"),
        ({"rows": "all"}, "not complete"),
        ({"big_idea": "b" * 601}, "Big Idea"),
    ],
)
def test_a_plan_that_cannot_be_stored_is_refused_by_name(change: dict[str, Any], said: str) -> None:
    with pytest.raises(script_rules.PlanError, match=said):
        script_rules.checked_plan({**plan(), **change}, plan())


def test_changing_a_plan_keeps_the_filming_place_it_was_written_for() -> None:
    sent = {**plan(), "filming_place": "made_up"}
    kept = script_rules.checked_plan(sent, {**plan(), "filming_place": "kitchen"})
    assert kept["filming_place"] == "kitchen"
    assert script_rules.checked_plan(plan(), plan())["filming_place"] == ""  # written before places


def test_a_checked_plan_leaves_the_one_it_was_given_alone() -> None:
    sent = plan()
    before = deepcopy(sent)
    script_rules.checked_plan(sent, plan())
    assert sent == before


def test_a_code_claude_made_up_becomes_a_product_nobody_sells() -> None:
    row = {**shot(0, 3), "product_codes": ["P1", "P9"]}
    answer = {**plan(rows=[row]), "opening": 2}
    made = script_rules.written_plan(answer, "reel", {"P1": VINE})
    assert made["rows"][0]["products"] == [VINE, {"id": "", "title": "P9"}]
    assert made["opening"] == 1  # Claude counts from 1


def test_words_over_their_limit_are_marked_beside_their_shot() -> None:
    slow = {**plan()["before"], "time_of_day": "m" * 101}
    found = wrong(plan(rows=[shot(0, 3), shot(3, 9, sound="s" * 301)], length=9, before=slow))
    assert found == [("limit", 1), ("limit", None)]
    exact = {**slow, "time_of_day": "m" * 100}
    assert wrong(plan(before=exact)) == []


def test_two_shots_claude_got_wrong_can_be_put_right_one_at_a_time() -> None:
    long = {"voice": "v" * 501}
    stored = plan(rows=[shot(0, 3, **long), shot(3, 3), shot(3, 70), shot(9, 12, **long)])
    stored["before"] = {**stored["before"], "time_of_day": "m" * 101}
    sent = deepcopy(stored)
    sent["rows"][0]["voice"] = "Short"
    kept = script_rules.checked_plan(sent, stored)
    assert [r["to"] - r["from"] for r in kept["rows"]] == [3, 1, 60, 3]
    assert kept["rows"][0]["voice"] == "Short" and len(kept["rows"][3]["voice"]) == 501
    sent["rows"][0]["voice"] = "w" * 502
    with pytest.raises(script_rules.PlanError, match="Shot 1: Spoken words"):
        script_rules.checked_plan(sent, stored)


def test_a_story_puts_no_more_frames_in_the_post_than_it_holds() -> None:
    frames = [shot(0, 0, words=f"Frame {n}", sticker="") for n in range(12)]
    long = plan("story", rows=frames)
    assert len(script_rules.boxes(long)["story_frames"]) == 10
    assert ("rows", None) in wrong(long)


def test_a_plan_with_too_many_shots_can_lose_them_one_by_one() -> None:
    stored = plan(rows=[shot(n, n + 1) for n in range(23)])
    sent = {**stored, "rows": stored["rows"][1:]}
    assert len(script_rules.checked_plan(sent, stored)["rows"]) == 22


def test_a_shot_shows_each_product_once_and_five_at_most() -> None:
    codes = [f"P{n}" for n in (1, 1, 2, 3, 4, 5, 6)]
    answer = {**plan(rows=[{**shot(0, 3), "product_codes": codes}]), "opening": 1}
    made = script_rules.written_plan(answer, "reel", {})
    assert [p["title"] for p in made["rows"][0]["products"]] == ["P1", "P2", "P3", "P4", "P5"]


def test_claude_is_told_the_limits_the_panel_has() -> None:
    for key, limit in (("time_of_day", 100), ("place", 200), ("sound", 300), ("big_idea", 600)):
        assert f"{key} {limit}" in script_write._EVERY_PLAN

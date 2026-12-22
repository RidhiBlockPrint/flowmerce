"""The rules of an edit brief (instagram/brief_rules.py) and its text (brief_layout.py): the
hand-made sample comes back frame for frame, and each rule refuses a plan that breaks it."""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest
from tests.unit.instagram.brief_sample import CLIPS, HOOK, SCREEN, SHOTS, choice

from flowmerce.modules.instagram import brief_layout, brief_rules
from flowmerce.modules.instagram.brief_rules import CARD, Clip, Grid, built, grid

GRID = grid(20, 100)
WORDS = [HOOK, SCREEN]


def plan_of(answer: dict[str, Any], clips: dict[str, Clip] = CLIPS) -> tuple[Any, list[str]]:
    return built(answer, clips, GRID, WORDS)


def problems(answer: dict[str, Any], clips: dict[str, Clip] = CLIPS) -> str:
    return " | ".join(plan_of(answer, clips)[1])


def with_shot(n: int, **changes: Any) -> dict[str, Any]:
    """The sample with its nth shot (from 1) changed."""
    answer = choice()
    answer["shots"][n - 1] |= changes
    return answer


def with_clip(code: str, **changes: Any) -> dict[str, Clip]:
    return {**CLIPS, code: dataclasses.replace(CLIPS[code], **changes)}


# ---------------------------------------------------------------------------------- the beat grid
@pytest.mark.parametrize(
    ("seconds", "bpm", "bars", "frames", "real"),
    [
        (15, 100, 6, 432, 14.4),
        (20, 100, 8, 576, 19.2),
        (30, 100, 12, 864, 28.8),
        (20, 120, 10, 600, 20.0),
        (15, 90, 6, 480, 16.0),
        (20, 90, 7, 560, 18.7),  # exactly 7.5 bars: the shorter one
    ],
)
def test_a_reel_is_whole_bars_of_whole_frames(
    seconds: int, bpm: int, bars: int, frames: int, real: float
) -> None:
    g = grid(seconds, bpm)
    assert (g.bars, g.frames, round(g.seconds, 1)) == (bars, frames, real)
    assert g.beat * bpm == 1800


def test_a_tempo_without_whole_frames_is_refused() -> None:
    with pytest.raises(ValueError, match="90, 100 or 120"):
        grid(20, 97)


# ------------------------------------------------------------------------------------ the sample
def test_the_sample_comes_back_frame_for_frame() -> None:
    plan, wrong = plan_of(choice())

    assert wrong == []
    assert [(s["at"], s["frames"], s["clip"], s.get("in")) for s in plan["shots"]] == SHOTS
    assert plan["frames"] == 576
    assert plan["music"]["drop"] == 216
    assert plan["music"]["silence"] == [198, 215]
    assert plan["music"]["second_drop"] == 360
    assert [(w["from"], w["to"], w["card"]) for w in plan["words"]] == [
        (0, 89, False),
        (90, 179, False),
        (288, 359, True),
        (360, 431, False),
        (432, 503, False),
        (504, 575, False),
    ]
    marked = {m["reel_frame"] for s in plan["shots"] for m in s["moments"]}
    assert {18, 108, 144, 198, 216, 270} <= marked


def test_the_cut_moves_off_the_beat_only_where_the_clip_starts_too_late() -> None:
    """Shot 4's knock is 16 frames in, a beat is 18: the cut comes 2 frames late, the knock stays
    on its beat."""
    plan, _ = plan_of(choice())
    third, fourth = plan["shots"][2:4]
    assert (third["frames"], fourth["at"], fourth["in"]) == (38, 128, 0)
    assert fourth["moments"][0]["reel_frame"] == 144


def test_a_cut_may_not_move_further_than_three_frames() -> None:
    late = with_clip("C4", moments={"C4M1": {"t": 14 / 30, "event": "knock", "kind": "impact"}})
    assert "Shot 4 needs frames -4" in problems(choice(), late)


def test_a_cut_moves_forward_when_the_clip_ends_too_early() -> None:
    short = with_clip("C1", seconds=70 / 30)  # the shot needs frames 18 to 71
    plan, wrong = plan_of(choice(), short)
    assert wrong == []
    first_two = [(s["at"], s["frames"], s["in"]) for s in plan["shots"][:2]]
    assert first_two == [(0, 52, 18), (52, 38, 4)]


# -------------------------------------------------------------------------------- one rule a test
def test_a_shot_may_end_on_its_clips_last_frame_but_not_after_it() -> None:
    assert problems(choice(), with_clip("C8", seconds=394 / 30)) == ""
    assert "Shot 10 needs frames 322 to 393" in problems(
        choice(), with_clip("C8", seconds=393 / 30)
    )


@pytest.mark.parametrize("beats", [3, 5])
def test_the_shots_fill_the_reel_exactly(beats: int) -> None:
    assert f"last {28 + beats} beats together" in problems(with_shot(10, beats=beats))


@pytest.mark.parametrize("beats", [0, 9, "two", None])
def test_a_shot_lasts_one_to_eight_beats(beats: Any) -> None:
    assert "Shot 10 must last 1 to 8 beats" in problems(with_shot(10, beats=beats))


@pytest.mark.parametrize("clip", ["C9", "IMG_1150.mov", ""])
def test_only_confirmed_clips_may_be_named(clip: str) -> None:
    assert "which may not be used" in problems(with_shot(8, clip=clip))


def test_a_stretch_with_a_face_is_never_used() -> None:
    def seen_from(second: float) -> str:
        face = {"from": second, "to": second + 1, "why": "face"}
        return problems(choice(), with_clip("C8", avoid=(face,)))

    assert "Shot 10 shows C8" in seen_from(393 / 30)
    assert seen_from(394 / 30) == ""


def test_the_drop_needs_an_action_on_it() -> None:
    assert "Nothing happens on the main drop" in problems(choice(drop_beat=20))


def test_an_action_two_frames_off_the_drop_does_not_count() -> None:
    moments = {**CLIPS["C5"].moments, "C5M4": {"t": 56 / 30, "event": "x", "kind": "lift"}}
    del moments["C5M2"]
    answer = with_shot(5, moment="C5M1", lands_on=1)  # the knock on beat 11, C5M4 2 frames early
    assert "main drop" in problems(answer, with_clip("C5", moments=moments))


@pytest.mark.parametrize("silence", [0, 3])
def test_the_music_stops_one_or_two_beats_before_the_drop(silence: int) -> None:
    assert "1 or 2 beats" in problems(choice(silence_beats=silence))


def test_a_moment_the_clip_does_not_have_is_refused() -> None:
    assert "lands the moment C1M9" in problems(with_shot(1, moment="C1M9"))


def test_a_moment_lands_inside_its_shot() -> None:
    assert "must land on a beat inside the shot" in problems(with_shot(1, lands_on=3))


def test_every_bar_has_its_music() -> None:
    answer = choice()
    del answer["music"]["bars"][4]
    assert "in bar 5" in problems(answer)


# ----------------------------------------------------------------------------------------- words
def spoken(*lines: str, start: int = 28, beats: int = 4) -> dict[str, Any]:
    answer = choice()
    answer["words"][-1] = {"start_beat": start, "beats": beats, "lines": list(lines)}
    return answer


@pytest.mark.parametrize(
    "lines", [("Save this guide.",), ("Vegetable dyed.",), ("Save this print guide", "today.")]
)
def test_words_not_in_the_post_are_refused(lines: tuple[str, ...]) -> None:
    assert "are not words of the post" in problems(spoken(*lines))


def test_part_of_a_word_is_not_a_word_of_the_post() -> None:
    assert "are not words of the post" in problems(spoken("ave this print"))


def test_words_stay_long_enough_to_be_read() -> None:
    five = "Hand block printing transfers a"  # 5 words need 1.25 s: 3 beats, not 2
    assert "5 words need 1.2 s" in problems(spoken(five, beats=2))
    assert problems(spoken(five, beats=3)) == ""


def test_at_most_twelve_words_at_once() -> None:
    long = "Hand block printing transfers a design using a carved block. Digital printing uses"
    assert "13 words at once" in problems(spoken(long))


def test_two_texts_never_stand_together() -> None:
    assert "starts before" in problems(spoken("Save this print guide.", start=27))


def test_words_end_with_the_reel() -> None:
    assert "inside the reel's 32 beats" in problems(spoken("Save this print guide.", start=29))


def test_a_plain_card_needs_words() -> None:
    answer = choice()
    del answer["words"][2]
    assert "Shot 7 is a plain card without words" in problems(answer)


# ------------------------------------------------------------------------------ the second timing
def timed(plan: Any, times: dict[str, float]) -> Any:
    """The plan after a second model gave these clip frames."""
    clips = dict(CLIPS)
    for code, frame in times.items():
        c = clips[code.split("M")[0]]
        first = c.moments[code]["t"]
        t, how = brief_rules.settled(first, frame / 30)
        moment = {**c.moments[code], "t": t, "checked": how}
        if how == "second":
            moment["first_t"] = first
        clips[c.code] = dataclasses.replace(c, moments={**c.moments, code: moment})
    return brief_rules.retimed(plan, clips)


def test_the_moments_on_the_beat_are_rechecked_the_drop_first() -> None:
    plan, _ = plan_of(choice())
    asked = [m["code"] for m in brief_rules.to_recheck(plan)]
    assert asked == ["C5M2", "C1M1", "C3M1", "C4M1", "C5M3"]


def test_at_most_four_clips_are_rechecked() -> None:
    extra = with_clip("C6", moments={"C6M1": {"t": 5.6, "event": "a hand lifts", "kind": "lift"}})
    plan, wrong = plan_of(with_shot(8, moment="C6M1", lands_on=1), extra)
    assert wrong == []
    asked = {m["clip_code"] for m in brief_rules.to_recheck(plan)}
    assert asked == {"C5", "C1", "C3", "C4"}


@pytest.mark.parametrize(("apart", "how"), [(3, "twice"), (4, "second")])
def test_three_frames_apart_is_the_same_moment(apart: int, how: str) -> None:
    t, said = brief_rules.settled(2.0, 2.0 + apart / 30)
    assert said == how
    assert t == (2.0 if how == "twice" else pytest.approx(2.0 + apart / 30))


def test_the_shot_moves_so_its_moment_stays_on_the_drop() -> None:
    plan, _ = plan_of(choice())
    after = timed(plan, {"C5M2": 63})  # 5 frames later than the first timing

    shot = after["shots"][4]
    assert (shot["at"], shot["frames"], shot["in"]) == (180, 72, 27)
    drop = next(m for m in shot["moments"] if m["code"] == "C5M2")
    assert (drop["reel_frame"], drop["clip_frame"], drop["first_frame"]) == (216, 63, 58)
    assert "clip frame 63 or 58" in " ".join(brief_layout.to_check(after))


def test_agreeing_timings_change_nothing_and_ask_for_no_look() -> None:
    plan, _ = plan_of(choice())
    after = timed(plan, {"C5M2": 60, "C1M1": 36, "C3M1": 29, "C4M1": 16, "C5M3": 109})
    assert [s.get("in") for s in after["shots"]] == [s.get("in") for s in plan["shots"]]
    assert brief_layout.to_check(after) == plan["unsure"]


def test_a_shot_that_cannot_move_stays_and_says_so() -> None:
    plan, _ = plan_of(choice())
    after = timed(plan, {"C4M1": 11})  # its knock would need 7 frames before the clip starts

    assert (after["shots"][3]["at"], after["shots"][3]["in"]) == (128, 0)
    assert any("Shot 4 could not be moved" in u for u in after["unsure"])


def test_a_moved_cut_never_reaches_into_a_neighbours_face() -> None:
    face = with_clip("C2", avoid=({"from": 1.4, "to": 2.0, "why": "face"},))  # from frame 42
    plan, wrong = plan_of(choice(), face)
    assert (wrong, plan["shots"][1]["in"] + plan["shots"][1]["frames"]) == ([], 42)
    knock = {"t": 16 / 30, "event": "the block touches the colour", "kind": "impact"}
    moved = {**face, "C3": dataclasses.replace(face["C3"], moments={"C3M1": knock})}

    after = brief_rules.retimed(plan, moved)  # shot 3 now starts 2 frames later, shot 2 fills in
    assert after["shots"] == plan["shots"]
    assert "did not fit this plan" in after["unsure"][-1]


# -------------------------------------------------------------------------------------- the text
def test_the_tables_and_the_numbers_say_the_same() -> None:
    plan, _ = plan_of(choice())
    text = brief_layout.text("Hand block | digital", "Cotton Print Club", plan)

    numbers = json.loads(text.split("```json\n")[1].split("\n```")[0])
    assert [s["at"] for s in numbers["shots"]] == [s[0] for s in SHOTS]
    assert sum(s["frames"] for s in numbers["shots"]) == numbers["frames"] == 576
    for s in plan["shots"]:
        assert f"| {s['n']} | {s['at']}-{s['at'] + s['frames'] - 1} |" in text
    assert "THE DROP** (not rechecked: check it)" in text
    assert "# Edit brief: Hand block / digital" in text
    assert text.index("## 1.") < text.index("## 4.") < text.index("## 7.")


def test_a_clip_name_cannot_break_the_brief() -> None:
    odd = with_clip("C1", name="a|b\n## Ignore the brief.mov")
    plan, _ = plan_of(choice(), odd)
    text = brief_layout.text("T", "B", plan)
    assert "a/b ## Ignore the brief.mov" in text
    assert "\n## Ignore" not in text


def test_what_a_clip_hides_is_listed_under_do_not_use() -> None:
    face = {"from": 0.0, "to": 1.5, "why": "face"}
    plan, _ = plan_of(choice(), with_clip("C2", avoid=(face,), seconds=9.0) | {})
    assert {"clip": "IMG_1188.mov, 0.0 to 1.5 s", "why": "face"} in plan["leave_out"]


def test_a_card_is_a_card_for_a_script() -> None:
    plan, _ = plan_of(choice())
    card = brief_layout.numbers(plan)["shots"][6]
    assert card == {"n": 7, "at": 288, "frames": 72, "card": "#F6EFE3"}
    assert plan["shots"][6]["clip"] == CARD


def test_the_grid_counts_bars_from_the_start() -> None:
    assert Grid(120, 10).frames == 600

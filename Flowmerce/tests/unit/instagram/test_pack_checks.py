"""The plain checks on a final pack's words (modules/instagram/pack_checks.py) and which boxes
Flowmerce may fill. Nothing here needs Claude, a database or the clock."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from flowmerce.modules.instagram import pack_checks, script_checks

GOOD = {
    "caption": "One cloth, a slower morning.\nLink in our bio.",
    "hashtags": "#blockprint #tablecloth",
    "alt_text": "A blue vine cloth on a round table.",
    "music": "Slow piano",
    "reply": "Here it is:",
}


def known(**changes: Any) -> pack_checks.Known:
    script = script_checks.Known(
        fmt="reel", day=date(2027, 1, 12), in_shop=(), confirmed_claims=frozenset(), limits={},
        caption="",
    )  # fmt: skip
    return pack_checks.Known(**{"script": script, "credit": [], **changes})


def found(changed: dict[str, str], **what: Any) -> set[tuple[str, str]]:
    wrong = pack_checks.problems({**GOOD, **changed}, known(**what))
    return {(w["key"], w["part"]) for w in wrong}


def test_a_good_pack_has_nothing_to_mark() -> None:
    assert found({}) == set()


@pytest.mark.parametrize(
    ("changed", "marked"),
    [
        ({"hashtags": "#falltable #blockprint"}, ("season", "hashtags")),
        ({"caption": "Christmas table. Link in bio."}, ("season", "caption")),
        ({"hashtags": "#a #b #c #d #e #f"}, ("hashtags", "hashtags")),
        ({"hashtags": "#block print"}, ("hashtag_shape", "hashtags")),
        ({"hashtags": "#2026"}, ("hashtag_shape", "hashtags")),
        ({"caption": "Thank you @someone. Link in bio."}, ("mention", "caption")),
        ({"reply": "Ask @someone"}, ("mention", "reply")),
        ({"caption": "Shop https://amazon.com/dp/1. Link in bio"}, ("link", "caption")),
        ({"caption": "Shop at ridhi.com"}, ("link", "caption")),
        ({"caption": "One cloth, a slower morning."}, ("bio", "caption")),
        ({"caption": "x" * 2200 + " bio"}, ("limit", "caption")),
        ({"reply": "x" * 301}, ("limit", "reply")),
        ({"caption": "For Super Bowl night. Link in bio."}, ("protected", "caption")),
    ],
)
def test_what_is_wrong_is_marked_beside_its_box(
    changed: dict[str, str], marked: tuple[str, str]
) -> None:
    assert found(changed) == {marked}


def test_a_claim_nobody_confirmed_is_marked() -> None:
    ((key, part),) = found({"alt_text": "A cloth with free shipping."})
    assert key.startswith("claim:") and part == "alt_text"


def test_five_hashtags_and_the_longest_caption_still_pass() -> None:
    ends = " Link in bio."
    caption = "x" * (pack_checks.LIMITS["caption"] - len(ends)) + ends
    assert found({"hashtags": "#a #b #c #d #e", "caption": caption}) == set()


def test_only_the_posts_own_creator_is_named_and_must_be() -> None:
    credited = {"caption": "Morning at @Her.Table. Link in bio."}
    assert found(credited, credit=["her.table"]) == set()
    assert found({}, credit=["her.table"]) == {("credit", "caption")}
    assert found({"caption": ""}, credit=["her.table"]) == set()  # nothing written yet


def test_an_email_address_is_not_a_name_to_credit() -> None:
    assert ("mention", "reply") not in found({"reply": "Write to hello@ours.example"})


@pytest.mark.parametrize("words", [{"caption": "Like Pottery Barn. Link in bio."},
                                   {"hashtags": "#potterybarn"}])  # fmt: skip
def test_another_brand_is_marked_in_words_and_in_hashtags(words: dict[str, str]) -> None:
    (part,) = words
    assert found(words, other_brands=["Pottery Barn"]) == {("other_brand", part)}


def test_an_answer_becomes_a_pack() -> None:
    answer = {**GOOD, "caption": " Hi ", "hashtags": ["Block Print", "#blockprint", "", "#Table"]}
    pack = pack_checks.written_pack(answer, "reel")
    assert pack["caption"] == "Hi" and pack["hashtags"] == "#blockprint #table"
    assert "music" not in pack_checks.written_pack(answer, "image")


def test_what_claude_left_empty_is_named() -> None:
    assert [w["part"] for w in pack_checks.missing({**GOOD, "alt_text": ""})] == ["alt_text"]


def test_only_empty_boxes_and_flowmerces_own_words_are_filled() -> None:
    post = {"caption": "Draft", "hashtags": "#mine", "alt_text": None, "audio": "Old mood"}
    filled, draft = {"audio": "Old mood", "hashtags": "#ours"}, {"caption": "Draft"}
    assert pack_checks.free_boxes(post, filled, draft) == {"caption", "alt_text", "audio"}
    assert pack_checks.free_boxes(post, {}, {}) == {"alt_text"}


def test_a_box_somebody_emptied_stays_empty_but_a_removed_draft_is_written_anew() -> None:
    post = {"caption": "", "hashtags": None, "alt_text": "", "audio": ""}
    free = pack_checks.free_boxes(post, {"hashtags": "#ours"}, {"caption": "Draft"})
    assert free == {"caption", "alt_text", "audio"}

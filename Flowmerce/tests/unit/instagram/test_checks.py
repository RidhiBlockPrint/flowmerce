"""Instagram brand-rule warnings (modules/instagram/checks.py): claims in every word field, the
order-by wording that is never allowed, hashtags, the AI label and product, customer quotes and
the "Read" ticks. The confirmed claims are passed in, as Ads > Rules would give them."""

from __future__ import annotations

from typing import Any

import pytest

from flowmerce.modules.instagram import checks


def keys(post: dict[str, Any], confirmed: tuple[str, ...] = ()) -> list[str]:
    return [w["key"] for w in checks.warnings(post, confirmed)]


def test_a_plain_post_has_no_warnings() -> None:
    assert keys({"caption": "Our indigo runner, hand block printed in Jaipur."}) == []


@pytest.mark.parametrize("field", checks.WORD_FIELDS)
def test_an_unconfirmed_claim_is_found_in_every_word_field(field: str) -> None:
    assert "claim:hand_quilted" in keys({field: "Every quilt is hand quilted."})


def test_a_claim_the_brand_ticked_is_allowed() -> None:
    post = {"voiceover": "Every quilt is hand quilted."}

    assert "claim:hand_quilted" not in keys(post, ("hand_quilted",))


def test_a_claim_ticked_only_for_another_claim_still_warns() -> None:
    post = {"voiceover": "Every quilt is hand quilted."}

    assert "claim:hand_quilted" in keys(post, ("free_shipping",))


def test_an_order_by_date_warns_even_when_ticked() -> None:
    post = {"caption": "Order by Dec 15 to get it before Christmas."}

    assert "claim:date_promise" in keys(post, ("date_promise",))


def test_a_customer_quote_gets_the_permission_warning() -> None:
    found = checks.warnings({"on_screen_text": "Customers love it: 5 stars!"}, ())

    assert {"key": "claim:reviews", "text": checks.QUOTE_TEXT} in found


@pytest.mark.parametrize(("tags", "warns"), [(5, False), (6, True)])
def test_more_than_five_hashtags_warn(tags: int, warns: bool) -> None:
    post = {"hashtags": " ".join(f"#tag{i}" for i in range(tags))}

    assert ("hashtags" in keys(post)) is warns


def test_hashtags_in_the_caption_count_too() -> None:
    post = {"hashtags": "#a #b #c", "caption": "New print #d #e #f"}

    assert "hashtags" in keys(post)


def test_ai_media_needs_the_ai_label_and_a_product() -> None:
    assert keys({"ai_media": True}) == ["ai_label", "ai_product"]


def test_ai_media_with_label_and_product_is_fine() -> None:
    post = {"ai_media": True, "ai_label_on": True, "products": [{"id": "1", "title": "Quilt"}]}

    assert keys(post) == []


def test_a_post_without_ai_media_needs_no_product() -> None:
    assert "ai_product" not in keys({"ai_media": False})


def test_a_warning_ticked_read_is_left_out() -> None:
    post = {"ai_media": True, "read_warnings": ["ai_label"]}

    assert [w["key"] for w in checks.open_warnings(post, ())] == ["ai_product"]


# ---- the calendar sheets' boxes (owner, 18 Dec 2026; docs/plans/instagram-calendar-sheet-gaps.md)
def test_a_claim_only_in_the_pinned_comment_warns() -> None:
    assert "claim:hand_quilted" in keys({"pinned_comment": "Every quilt is hand quilted!"})


def test_a_claim_only_in_one_story_frame_warns() -> None:
    frames = [{"text": "New in"}, {"text": "Every quilt is hand quilted.", "sticker": "Poll"}]

    assert "claim:hand_quilted" in keys({"story_frames": frames})


def test_order_by_wording_on_a_story_sticker_warns() -> None:
    frames = [{"text": "Last call", "sticker": "Countdown: order by Dec 15 for Christmas"}]

    assert any(k.startswith("claim:") for k in keys({"story_frames": frames}))


def test_props_are_for_the_team_and_never_checked() -> None:
    assert keys({"props": "Every quilt is hand quilted (sample from the factory)."}) == []


def test_story_frames_that_are_not_a_list_are_read_as_none() -> None:
    assert keys({"story_frames": "not a list"}) == []

"""Researching a creator (modules/instagram/vetting.py): the score from ratings and the team's
weights, what the gates allow, the engagement and view rates, and each red flag at its edge. Plain
rules: today and the thresholds are inputs."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from flowmerce.modules.instagram import vetting

TODAY = date(2026, 12, 17)
CUT_OFFS = dict(vetting.STARTING_THRESHOLDS)
ALL_PASS = dict.fromkeys(vetting.GATES, "pass")


def creator(**numbers: Any) -> dict[str, Any]:
    return {"numbers_read_at": "2026-12-10", **numbers}


def flag_keys(c: dict[str, Any]) -> list[str]:
    return [f["key"] for f in vetting.red_flags(c, CUT_OFFS, TODAY)]


# ------------------------------------------------------------------------------------------ score
def test_ratings_give_points_by_the_weights() -> None:
    ratings = {"look_fit": 5, "audience_fit": 4, "engagement": 3, "reels": 2}

    # 25 + 16 + 12 + 6 = 59; the three criteria not rated count 0.
    assert vetting.score(ratings, vetting.STARTING_WEIGHTS) == 59


def test_every_criterion_at_five_scores_one_hundred() -> None:
    assert vetting.score(dict.fromkeys(vetting.CRITERIA, 5), vetting.STARTING_WEIGHTS) == 100


def test_nothing_rated_has_no_score_yet() -> None:
    assert vetting.score({}, vetting.STARTING_WEIGHTS) is None


def test_new_weights_re_total_the_stored_ratings() -> None:
    ratings = {"look_fit": 5, "disclosure": 5}
    heavier = {**vetting.STARTING_WEIGHTS, "look_fit": 5, "disclosure": 25}

    assert vetting.score(ratings, vetting.STARTING_WEIGHTS) == 30
    assert vetting.score(ratings, heavier) == 30
    assert vetting.score({"look_fit": 5}, heavier) == 5


def test_a_half_point_rounds_up_once() -> None:
    # 1 ÷ 5 × 10 = 2 plus 1 ÷ 5 × 5 = 1.
    assert vetting.score({"content": 1, "disclosure": 1}, vetting.STARTING_WEIGHTS) == 3
    weights = {**vetting.STARTING_WEIGHTS, "look_fit": 24, "not_oversponsored": 6}
    # 1 ÷ 5 × 6 = 1.2 and 2 ÷ 5 × 24 = 9.6: 10.8 rounds to 11, never 1 + 10 rounded apart.
    assert vetting.score({"not_oversponsored": 1, "look_fit": 2}, weights) == 11


def test_weights_must_add_up_to_one_hundred() -> None:
    with pytest.raises(ValueError, match="add up to 99"):
        vetting.check_weights({**vetting.STARTING_WEIGHTS, "look_fit": 24})
    with pytest.raises(ValueError, match="each of the seven"):
        vetting.check_weights({"look_fit": 100})
    with pytest.raises(ValueError, match="whole number"):
        vetting.check_weights({**vetting.STARTING_WEIGHTS, "look_fit": -5, "reels": 45})

    assert vetting.check_weights(vetting.STARTING_WEIGHTS) == vetting.STARTING_WEIGHTS


# ------------------------------------------------------------------------------------------ gates
def test_a_failed_gate_allows_only_found_or_drop() -> None:
    gates = {**ALL_PASS, "us_audience": "fail"}

    assert vetting.allowed_decisions(gates) == ("found", "drop")


def test_a_gate_not_known_allows_conditional_at_most() -> None:
    gates = {**ALL_PASS, "us_audience": "unknown"}

    assert vetting.allowed_decisions(gates) == ("found", "conditional", "drop")
    assert vetting.allowed_decisions({}) == ("found", "conditional", "drop")


def test_four_passed_gates_allow_proceed() -> None:
    assert "proceed" in vetting.allowed_decisions(ALL_PASS)


# ------------------------------------------------------------------------------------------ rates
def test_engagement_is_likes_and_comments_over_followers() -> None:
    c = {"followers": 20000, "median_likes": 380, "median_comments": 20}

    assert vetting.engagement_rate(c) == pytest.approx(0.02)


def test_no_followers_gives_no_rate_and_no_error() -> None:
    c = {"followers": 0, "median_likes": 10, "median_comments": 1, "median_reel_views": 50}

    assert vetting.engagement_rate(c) is None
    assert vetting.view_rate(c) is None
    assert flag_keys(creator(**c)) == []


def test_a_missing_median_gives_no_engagement_rate() -> None:
    assert vetting.engagement_rate({"followers": 1000, "median_likes": 30}) is None


# ------------------------------------------------------------------------------------------ flags
def test_engagement_just_under_point_two_percent_on_fifty_thousand_flags() -> None:
    assert flag_keys(creator(followers=50000, median_likes=99, median_comments=0)) == [
        "low_engagement"
    ]


def test_engagement_of_exactly_point_two_percent_does_not_flag() -> None:
    assert flag_keys(creator(followers=50000, median_likes=90, median_comments=10)) == []


def test_low_engagement_below_fifty_thousand_followers_does_not_flag() -> None:
    assert flag_keys(creator(followers=49999, median_likes=1, median_comments=0)) == []


def test_reel_views_under_two_percent_of_followers_flag() -> None:
    assert flag_keys(creator(followers=10000, median_reel_views=199)) == ["low_views"]
    assert flag_keys(creator(followers=10000, median_reel_views=200)) == []


def test_numbers_older_than_thirty_days_flag() -> None:
    assert flag_keys({"numbers_read_at": "2026-11-17"}) == []  # exactly 30 days
    assert flag_keys({"numbers_read_at": "2026-11-16"}) == ["old_numbers"]


def test_more_than_half_sponsored_flags() -> None:
    assert flag_keys(creator(sponsored_share=50)) == []
    assert flag_keys(creator(sponsored_share=51)) == ["over_sponsored"]


def test_ticked_flags_follow_the_worked_out_ones() -> None:
    c = creator(sponsored_share=80, red_flag_ticks=["wrong_country", "follower_jump"])

    assert flag_keys(c) == ["over_sponsored", "follower_jump", "wrong_country"]


def test_the_teams_cut_offs_are_used() -> None:
    stricter = {**CUT_OFFS, "views_min": 0.05}
    c = creator(followers=10000, median_reel_views=400)

    assert [f["key"] for f in vetting.red_flags(c, stricter, TODAY)] == ["low_views"]


# ------------------------------------------------------------------------------------------ handles
@pytest.mark.parametrize("typed", ["@Linen.Home", "linen.home", "  @linen.home ", "LINEN.HOME"])
def test_a_handle_is_one_whatever_its_capitals_or_at_sign(typed: str) -> None:
    assert vetting.normal_handle(typed) == "linen.home"


@pytest.mark.parametrize("typed", ["", "@", "linen home", "a" * 31, "linen/home"])
def test_something_that_is_not_a_handle_is_refused(typed: str) -> None:
    assert vetting.normal_handle(typed) == ""

"""The rules for researching one creator (owner, 17 Dec 2026; docs/plans/instagram-creators.md,
2.2).

Pure: no database, no clock. Today and the team's weights and thresholds are passed in.

A creator has four gates (pass, fail or not known), a person's rating of 0-5 for each of seven
criteria, and typed numbers. Flowmerce works out the score (rating ÷ 5 × the criterion's weight,
the weights adding up to 100), the engagement and view rates, and warnings. Warnings never block;
a failed gate does limit the decision: a fail allows only "found" or "drop", a gate not known yet
allows "conditional" at most. Nothing here is scored by AI.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date
from typing import Any, Final

GATES: Final = ("public_account", "us_audience", "no_fake_growth", "recent_post")
GATE_LABELS: Final = {
    "public_account": "Public business or creator account",
    "us_audience": "US or mostly US audience",
    "no_fake_growth": "No signs of fake growth",
    "recent_post": "A post in the last 30 days",
}
PASS, FAIL, UNKNOWN = "pass", "fail", "unknown"
GATE_STATES: Final = (PASS, FAIL, UNKNOWN)

# The playbook's seven criteria and its proposed weights (plan 2.2); the team re-weights them in
# Lists.
STARTING_WEIGHTS: Final[dict[str, int]] = {
    "look_fit": 25,
    "audience_fit": 20,
    "engagement": 20,
    "reels": 15,
    "content": 10,
    "disclosure": 5,
    "not_oversponsored": 5,
}
CRITERIA: Final = tuple(STARTING_WEIGHTS)
CRITERION_LABELS: Final = {
    "look_fit": "Look and niche fit",
    "audience_fit": "Audience fit",
    "engagement": "Engagement quality",
    "reels": "Reel performance",
    "content": "Content quality",
    "disclosure": "Disclosure habits",
    "not_oversponsored": "Not over-sponsored",
}
TOP_RATING: Final = 5
WEIGHTS_TOTAL: Final = 100

FOUND, PROCEED, CONDITIONAL, DROP = "found", "proceed", "conditional", "drop"
DECISIONS: Final = (FOUND, PROCEED, CONDITIONAL, DROP)

# Starting values (owner's decision 4), all changed in Lists. Only the 0.2% engagement cut-off comes
# from the playbook; the rest are Flowmerce's starting guesses.
STARTING_THRESHOLDS: Final[dict[str, float]] = {
    "engagement_min": 0.002,  # engagement under 0.2% ...
    "engagement_min_followers": 50000,  # ... on an account of 50,000 followers or more
    "views_min": 0.02,  # median Reel views under 2% of followers
    "numbers_max_age_days": 30,  # numbers older than 30 days
    "sponsored_max": 50,  # more than half of recent posts sponsored (a whole percent)
}
# The playbook's other red flags, which only a person can see.
TICKED_FLAGS: Final = {
    "follower_jump": "A sudden follower jump with no viral post",
    "generic_comments": "Generic comments or engagement groups",
    "wrong_country": "An audience mostly in the wrong country",
}
HANDLE: Final = re.compile(r"[a-z0-9._]{1,30}")


def normal_handle(text: Any) -> str:
    """An Instagram handle as stored: without "@", without spaces, in lower case. '' when it is not
    a handle (letters, digits, dots and underscores, at most 30)."""
    handle = str(text or "").strip().lstrip("@").strip().lower()
    return handle if HANDLE.fullmatch(handle) else ""


def check_weights(weights: Mapping[str, Any]) -> dict[str, int]:
    """The criteria's weights as whole numbers, each criterion given once; ValueError, saying why,
    unless they are 0 or more and add up to 100."""
    if set(weights) != set(CRITERIA):
        raise ValueError("Give a weight for each of the seven criteria.")
    out: dict[str, int] = {}
    for key in CRITERIA:
        value = weights[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(
                f"The weight of {CRITERION_LABELS[key]} must be a whole number, 0 or more."
            )
        out[key] = value
    total = sum(out.values())
    if total != WEIGHTS_TOTAL:
        raise ValueError(f"The weights add up to {total}: they must add up to {WEIGHTS_TOTAL}.")
    return out


def score(ratings: Mapping[str, Any], weights: Mapping[str, int]) -> int | None:
    """The score out of 100: each rating (0-5) ÷ 5 × its criterion's weight, added up and rounded
    once. A criterion not rated yet counts 0. None while nothing is rated."""
    rated = {k: v for k, v in ratings.items() if k in weights and isinstance(v, int)}
    if not rated:
        return None
    points = sum(min(max(v, 0), TOP_RATING) * weights[k] for k, v in rated.items()) / TOP_RATING
    return int(points + 0.5)


def allowed_decisions(gates: Mapping[str, Any]) -> tuple[str, ...]:
    """The decisions the gates allow: a failed gate, found or drop only; a gate not known, up to
    conditional; all four passed, any."""
    states = [gates.get(g, UNKNOWN) for g in GATES]
    if FAIL in states:
        return (FOUND, DROP)
    if UNKNOWN in states:
        return (FOUND, CONDITIONAL, DROP)
    return DECISIONS


def engagement_rate(creator: Mapping[str, Any]) -> float | None:
    """(median likes + median comments) ÷ followers; None without followers or without both
    medians."""
    likes, comments = creator.get("median_likes"), creator.get("median_comments")
    if likes is None or comments is None:
        return None
    return _per_follower(likes + comments, creator.get("followers"))


def view_rate(creator: Mapping[str, Any]) -> float | None:
    """Median Reel views ÷ followers; None without followers or without the median."""
    views = creator.get("median_reel_views")
    return None if views is None else _per_follower(views, creator.get("followers"))


def red_flags(
    creator: Mapping[str, Any], thresholds: Mapping[str, float], today: date
) -> list[dict[str, str]]:
    """The warnings for a creator, each {key, text}: the four Flowmerce works out from the typed
    numbers, then the ones a person ticked. A warning never blocks a decision."""
    out = []
    followers = creator.get("followers") or 0
    rate = engagement_rate(creator)
    if (
        rate is not None
        and followers >= thresholds["engagement_min_followers"]
        and rate < thresholds["engagement_min"]
    ):
        out.append(_flag("low_engagement", f"Engagement {rate:.2%} on {followers:,} followers."))
    views = view_rate(creator)
    if views is not None and views < thresholds["views_min"]:
        out.append(_flag("low_views", f"Median Reel views are {views:.1%} of followers."))
    read = creator.get("numbers_read_at")
    if read and (today - _as_date(read)).days > thresholds["numbers_max_age_days"]:
        out.append(_flag("old_numbers", f"The numbers are from {read}: read them again."))
    sponsored = creator.get("sponsored_share")
    if sponsored is not None and sponsored > thresholds["sponsored_max"]:
        out.append(_flag("over_sponsored", f"{sponsored}% of recent posts are sponsored."))
    ticked = set(creator.get("red_flag_ticks") or [])
    out += [_flag(k, text) for k, text in TICKED_FLAGS.items() if k in ticked]
    return out


def _per_follower(count: int, followers: Any) -> float | None:
    return count / followers if isinstance(followers, int) and followers > 0 else None


def _flag(key: str, text: str) -> dict[str, str]:
    return {"key": key, "text": text}


def _as_date(value: Any) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])

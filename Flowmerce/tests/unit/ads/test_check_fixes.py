"""The rules of "Mark fixed" on Ads > Checks (owner, 17 Dec 2026; ads/check_fixes.py): a marked
problem waits until a Meta read that started after the mark, and comes back if that read still
found it. Pure rules: times are passed in."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from flowmerce.modules.ads import check_fixes

MARKED_AT = datetime(2026, 12, 17, 11, 40, tzinfo=UTC)


def a_problem(problem_id: str = "page:a1:0", check: str = "page", **over: Any) -> dict[str, Any]:
    return {"id": problem_id, "check": check, "ad_id": "a1", "name": "Indigo quilt ad", **over}


def fixed_mark(at: datetime = MARKED_AT, by: str = "buyer@example.com") -> dict[str, Any]:
    return {"status": "done", "updated_at": at.isoformat(), "updated_by": by}


def marks_for(problem_id: str, mark: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {check_fixes.card_id(problem_id): mark}


# ------------------------------------------------------------------ which problems it settles
def test_the_mark_is_todays_card_for_the_same_problem() -> None:
    assert check_fixes.card_id("page:a1:0") == "setup:page:a1:0"


def test_read_again_settles_an_ads_own_page_offer_claim_and_pictures() -> None:
    for check in ("page", "offer", "claim", "vertical"):
        assert check_fixes.can_reread(a_problem(check=check))


def test_read_again_leaves_figures_and_whole_ad_sets_to_the_hourly_read() -> None:
    for check in ("page_load", "rule", "budget", "mix", "few_ads", "fresh"):
        assert not check_fixes.can_reread(a_problem(check=check))


def test_read_again_needs_an_ad() -> None:
    assert not check_fixes.can_reread(a_problem(check="page", ad_id=None))


# ------------------------------------------------------------------ when a mark has been outlived
def test_a_read_that_started_after_the_mark_outlives_it() -> None:
    assert check_fixes.outlived(fixed_mark(), MARKED_AT + timedelta(minutes=1), "page")


def test_a_read_that_started_before_the_mark_does_not() -> None:
    assert not check_fixes.outlived(fixed_mark(), MARKED_AT - timedelta(minutes=1), "page")


def test_a_read_that_started_at_the_same_moment_does_not() -> None:
    assert not check_fixes.outlived(fixed_mark(), MARKED_AT, "page")


def test_no_finished_read_yet_keeps_the_mark() -> None:
    assert not check_fixes.outlived(fixed_mark(), None, "page")


def test_only_a_fixed_mark_can_be_outlived() -> None:
    dismissed = {**fixed_mark(), "status": "skipped"}
    assert not check_fixes.outlived(dismissed, MARKED_AT + timedelta(days=1), "page")


def test_a_mark_without_a_readable_time_is_kept() -> None:
    for at in (None, "", "yesterday"):
        mark = {**fixed_mark(), "updated_at": at}
        assert not check_fixes.outlived(mark, MARKED_AT + timedelta(days=1), "page")


def test_a_picture_mark_waits_for_read_again_not_the_hourly_read() -> None:
    # The hourly read never reads an ad's saved pictures again, so it cannot confirm them.
    assert not check_fixes.outlived(fixed_mark(), MARKED_AT + timedelta(hours=2), "vertical")
    shown, waiting = check_fixes.sort_marked(
        [a_problem("vertical:a1:0", check="vertical")],
        marks_for("vertical:a1:0", fixed_mark()),
        MARKED_AT + timedelta(hours=2),
    )
    assert shown == [] and [p["id"] for p in waiting] == ["vertical:a1:0"]


def test_a_today_card_names_its_check() -> None:
    assert check_fixes.check_of("setup:vertical:a1:0") == "vertical"
    assert check_fixes.check_of("setup:offer:a1:3f9a0c1e") == "offer"


def test_database_times_with_a_z_are_read() -> None:
    assert check_fixes.moment("2026-12-17T11:40:00Z") == MARKED_AT


# ------------------------------------------------------------------ sorting the list
def test_an_unmarked_problem_shows() -> None:
    shown, waiting = check_fixes.sort_marked([a_problem()], {}, None)
    assert [p["id"] for p in shown] == ["page:a1:0"] and waiting == []


def test_a_marked_problem_waits_with_who_marked_it() -> None:
    shown, waiting = check_fixes.sort_marked(
        [a_problem()], marks_for("page:a1:0", fixed_mark()), MARKED_AT - timedelta(hours=1)
    )
    assert shown == []
    assert waiting[0]["marked"] == {"by": "buyer@example.com", "at": MARKED_AT.isoformat()}


def test_a_marked_problem_a_later_read_still_found_comes_back() -> None:
    shown, waiting = check_fixes.sort_marked(
        [a_problem()], marks_for("page:a1:0", fixed_mark()), MARKED_AT + timedelta(minutes=5)
    )
    assert waiting == []
    assert shown[0]["still_found"]["by"] == "buyer@example.com"


def test_a_dismissed_problem_still_shows_on_checks() -> None:
    mark = {**fixed_mark(), "status": "skipped"}
    shown, waiting = check_fixes.sort_marked([a_problem()], marks_for("page:a1:0", mark), None)
    assert len(shown) == 1 and "still_found" not in shown[0] and waiting == []


def test_a_mark_with_no_name_says_team() -> None:
    mark = {**fixed_mark(), "updated_by": None}
    _shown, waiting = check_fixes.sort_marked([a_problem()], marks_for("page:a1:0", mark), None)
    assert waiting[0]["marked"]["by"] == "team"


def test_the_order_is_kept_and_the_problems_are_not_changed() -> None:
    first, second = a_problem("page:a1:0"), a_problem("offer:a2:0", check="offer", ad_id="a2")
    shown, _waiting = check_fixes.sort_marked([first, second], {}, None)
    assert [p["id"] for p in shown] == ["page:a1:0", "offer:a2:0"]
    shown[0]["name"] = "changed"
    assert first["name"] == "Indigo quilt ad"


@pytest.mark.parametrize(("days", "back"), [(29, False), (30, True), (45, True)])
def test_a_picture_mark_shows_again_after_30_days_without_read_again(days: int, back: bool) -> None:
    """Owner, 18 Dec 2026: a "fixed" vertical-version mark no longer holds for good."""
    later = MARKED_AT + timedelta(days=days)
    assert check_fixes.outlived(fixed_mark(), later, "vertical") is back

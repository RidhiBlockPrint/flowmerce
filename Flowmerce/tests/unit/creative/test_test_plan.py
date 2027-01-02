"""The test of a card's ad (owner, 29 Dec 2026): the plan in words, the answer by both Ads rules at
$110, $183 and $220, the viewer figures and the lesson. Made-up figures; no network."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import Any

import pytest

from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.ads import metrics
from flowmerce.modules.creative import board, config, generate, test_plan
from flowmerce.modules.shipping.supabase import SupabaseError

NUMBERS = metrics.rules_for("ridhi", {})
TODAY = date(2026, 12, 31)
DAILY = test_plan.Rulebook(metrics.DAILY_TEST_RULE, NUMBERS, TODAY)
SHEET = test_plan.Rulebook(metrics.SHEET_TEST_RULE, NUMBERS, TODAY)
BRIEF = {
    "kind": "video",
    "type": "hook_first_shot",
    "change": "First shot",
    "ad": {"id": "11", "name": "CR396 | Tablecloth"},
}


def total(spend: float, roas: float, sold: float = 4, **more: Any) -> dict[str, Any]:
    sums = {"spend": spend, "value": spend * roas, "purchases": sold, "impressions": 5000}
    return {"sums": sums, "rates": {}, "firstDay": "2026-12-30", "marketplace": None, **more}


def ad(impressions: int = 5000, **rates: float) -> dict[str, Any]:
    return {"sums": {"impressions": impressions}, "rates": {"hookRate": None, **rates}}


# ------------------------------------------------------------------------------------- the answer
@pytest.mark.parametrize(
    ("spend", "roas", "sold", "stage", "again", "answer_from"),
    [
        (109, 0, 0, "testing", False, "2027-01-02"),
        (109, 2.5, 1, "testing", False, "2027-01-05"),  # it sold, so it runs on to $220
        (110, 0, 0, "failed", False, None),
        (110, 1.0, 1, "testing", False, "2027-01-05"),
        (183.4, 2.0, 3, "testing", False, "2027-01-05"),
        (220, 1.4, 3, "failed", False, None),
        (220, 2.0, 3, "failed", True, None),
        (220, 2.2, 3, "passed", False, None),
        (220, 2.2, 2, "testing", False, "2027-01-05"),  # two big orders are no proof yet
        (220, 2.2, 9, "passed", False, None),
        (220, 2.2, 10, "winner", False, None),
    ],
)
def test_the_daily_sheets_answer(
    spend: float, roas: float, sold: int, stage: str, again: bool, answer_from: str | None
) -> None:
    now = test_plan.judged(total(spend, roas, sold), DAILY)
    assert (now["stage"], now["again"], now["answerFrom"]) == (stage, again, answer_from)


@pytest.mark.parametrize(
    ("spend", "roas", "sold", "stage", "again", "answer_from"),
    [
        (109, 2.5, 1, "testing", False, "2027-01-02"),
        (110, 0, 0, "failed", False, None),
        (110, 1.7, 2, "failed", False, None),
        (110, 1.8, 2, "testing", False, "2027-01-04"),  # two more days
        (110, 2.2, 2, "passed", False, None),
        (183, 2.0, 3, "testing", False, "2027-01-04"),
        (183.4, 2.0, 3, "failed", True, None),
        (220, 2.0, 3, "failed", True, None),
        (220, 2.2, 3, "passed", False, None),
        (110, 2.2, 10, "winner", False, None),
    ],
)
def test_the_media_buyers_answer(
    spend: float, roas: float, sold: int, stage: str, again: bool, answer_from: str | None
) -> None:
    now = test_plan.judged(total(spend, roas, sold), SHEET)
    assert (now["stage"], now["again"], now["answerFrom"]) == (stage, again, answer_from)


def test_an_ad_nobody_has_seen_is_too_early_to_judge() -> None:
    assert test_plan.judged(total(0, 0, 0, firstDay=None), SHEET)["stage"] == "early"


def test_an_amazon_ad_that_did_not_win_is_unclear_but_a_winner_stays_one() -> None:
    assert test_plan.judged(total(220, 1.0, marketplace="Amazon"), SHEET)["stage"] == "unclear"
    assert test_plan.judged(total(220, 2.5, 12, marketplace="Amazon"), SHEET)["stage"] == "winner"


def test_ten_sales_on_too_little_spend_are_not_a_winner_yet() -> None:
    assert test_plan.judged(total(109, 5.0, 10), SHEET)["stage"] == "testing"


@pytest.mark.parametrize(
    ("kept", "fresh", "stage"),
    [
        ("passed", "failed", "passed"),  # it wore out later: it did not fail its test
        ("failed", "passed", "failed"),
        ("failed", "winner", "winner"),
        ("winner", "failed", "winner"),
        ("testing", "failed", "failed"),
        ("unclear", "passed", "passed"),
        (None, "testing", "testing"),
    ],
)
def test_an_answer_stands_unless_the_ad_becomes_a_winner(
    kept: str | None, fresh: str, stage: str
) -> None:
    now = {"stage": fresh, "again": False, "answerFrom": None}
    assert test_plan.settled({"stage": kept} if kept else {}, now)["stage"] == stage


# ------------------------------------------------------------------------------------- the plan
def test_the_plan_says_the_rule_in_use_with_the_teams_own_numbers() -> None:
    daily = " ".join(test_plan.budget_and_rule(DAILY))
    assert "$37 a day for 3 days ($110 in all)" in daily and "runs on to $220" in daily
    sheet = " ".join(test_plan.budget_and_rule(SHEET))
    assert "2 more days, to about $183" in sheet and "turned off under 1.8" in sheet
    own = test_plan.Rulebook(metrics.SHEET_TEST_RULE, {**NUMBERS, "test_spend": 150}, TODAY)
    assert "$50 a day for 3 days ($150 in all)" in test_plan.budget_and_rule(own)[0]


def test_when_the_first_answer_comes_names_no_money() -> None:
    late = "3 days after it starts, or after {} when it needs longer."
    assert test_plan.first_answer(DAILY) == late.format(6)
    assert test_plan.first_answer(SHEET) == late.format(5)
    assert not board.MONEY.search(test_plan.first_answer(SHEET))


@pytest.mark.parametrize(
    ("production", "said"),
    [
        (
            {"test": {"variable": "first_frame", "variants": ["the hem", "the table"]}},
            "First frame: the hem against the table",
        ),
        ({"test": {"variable": "hook", "variants": []}}, "Hook"),
        ({"test": {"variable": 5}}, "The idea itself: does this new ad sell."),
        (None, "The idea itself: does this new ad sell."),
    ],
)
def test_a_new_idea_tests_its_own_one_thing(production: Any, said: str) -> None:
    assert test_plan.tested({"type": "new_ad", "production": production}) == said


# ------------------------------------------------------------------------------------- the viewers
def test_the_changed_thing_stands_beside_the_original_and_the_usual() -> None:
    seen = test_plan.viewers(BRIEF, ad(hookRate=31.04), ad(hookRate=18.0))
    said = "Opening: 31% stay; the original 18%; 24.2% is usual here."
    assert test_plan.viewer_line(seen, 24.21) == said
    assert test_plan.viewer_line({**seen, "original": None}, None) == "Opening: 31% stay."


def test_a_figure_few_people_stand_behind_is_not_shown() -> None:
    few = test_plan.viewers(BRIEF, ad(999, hookRate=80.0), ad(hookRate=18.0))
    assert test_plan.viewer_line(few, 24.0) is None
    assert test_plan.viewers(BRIEF, ad(1000, hookRate=31.0), ad(999, hookRate=18.0)) == {
        "figure": "hookRate",
        "new": 31.0,
        "original": None,
    }


@pytest.mark.parametrize(
    ("brief", "figure"),
    [
        ({"type": "hook_text", "kind": "video"}, "hookRate"),
        ({"type": "short_cut", "kind": "video"}, "holdRate"),
        ({"type": "new_ad", "kind": "video"}, "hookRate"),
        ({"type": "new_ad", "kind": "static"}, "ctr"),
        ({"type": "motion_static", "kind": "video"}, "ctr"),  # its original is a picture
        ({"type": "print_swap", "kind": "static"}, "ctr"),
    ],
)
def test_each_change_is_looked_at_by_what_it_was_made_for(
    brief: dict[str, str], figure: str
) -> None:
    assert test_plan.figure_of(brief) == figure


def test_the_lesson_says_what_changed_and_what_came_of_it_without_money() -> None:
    card = {"title": "CR396-B: First shot", "brief": BRIEF}
    seen = {"figure": "hookRate", "new": 31.0, "original": 18.0}
    text = test_plan.lesson(card, "passed", seen)
    assert text == "Changed on CR396: First shot. Opening 18% to 31%, passed its test."
    new = {"title": "Hosting", "brief": {"type": "new_ad", "kind": "video", "ad": None}}
    unseen = {"figure": "hookRate", "new": None, "original": None}
    assert test_plan.lesson(new, "failed", unseen) == (
        'New video "Hosting". Did not pass its test.'
    )
    long = test_plan.lesson({**new, "title": "x" * 300}, "winner", seen)
    assert len(long) <= 500, "a history line holds 500"


# ------------------------------------------------------------------------------------- the copies
def linked(live: str | None, source: str = "version") -> dict[str, Any]:
    return {"source": source, "live_ad_id": live, "brief": {**BRIEF, "code": "CR396-B"}}


def test_every_copy_of_the_new_ad_is_counted() -> None:
    seen = {"codes": {"CR396-B": ["21", "22", "23"]}}
    assert test_plan.ad_ids(linked(None), seen, {}) == {"21", "22", "23"}
    same = {"31": "a", "32": "a", "33": "b", "11": "c"}
    assert test_plan.ad_ids(linked("31", "concept"), {"codes": {}}, same) == {"31", "32"}
    assert test_plan.ad_ids(linked("99", "concept"), {"codes": {}}, same) == {"99"}


def test_an_ad_named_like_the_original_never_brings_the_originals_figures() -> None:
    same = {"31": "a", "11": "a", "32": "a"}
    assert test_plan.ad_ids(linked("31", "concept"), {"codes": {}}, same) == {"31"}


@pytest.mark.parametrize(
    ("currency", "in_dollars", "spend"),
    [("INR", "on", 110.0), ("INR", "", 110.0), ("USD", "on", 9680.0), ("USD", "", 9680.0)],
)
def test_rupees_are_turned_into_dollars_whatever_creative_shows(
    monkeypatch: pytest.MonkeyPatch, currency: str, in_dollars: str, spend: float
) -> None:
    monkeypatch.setenv("CREATIVE_IN_DOLLARS", in_dollars)
    monkeypatch.setattr(ads_data, "account", lambda _k: {"currency": currency})
    monkeypatch.setattr(ads_data, "per_dollar", lambda *_: 88.0)
    rows = [{"ad_id": "1", "day": "2026-12-30", "impressions": 9, "spend": 9680.0}]
    ads = test_plan._ads("ridhi", {"1"}, lambda *_: rows)
    assert ads is not None and ads["1"]["sums"]["spend"] == pytest.approx(spend)


def test_an_account_that_fails_once_is_not_taken_for_a_dollar_account(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reads: list[str] = []

    def account(key: str) -> dict[str, str]:
        reads.append(key)
        if len(reads) == 1:
            raise SupabaseError("connection_failed", "gone")
        return {"currency": "INR"}

    monkeypatch.setenv("CREATIVE_IN_DOLLARS", "on")
    monkeypatch.setattr(ads_data, "account", account)
    monkeypatch.setattr(ads_data, "per_dollar", lambda *_: 88.0)
    assert test_plan._ads("ridhi", {"1"}, lambda *_: []) is None


def test_without_a_rate_nothing_is_judged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ads_data, "account", lambda _k: {"currency": "INR"})
    monkeypatch.setattr(ads_data, "per_dollar", lambda *_: None)
    never = lambda *_: pytest.fail("read for nothing")  # noqa: E731
    assert test_plan._ads("ridhi", {"1"}, never) is None


# ------------------------------------------------------------------------------------- once a day
@pytest.mark.parametrize(
    ("now", "read", "begun", "due"),
    [
        # Los Angeles is 8 hours behind: 07:30 UTC on the 31st is still the 30th there.
        ("2026-12-31T07:30:00", "2026-12-31T07:10:00", "2026-12-29", True),
        ("2026-12-31T07:30:00", "2026-12-31T07:10:00", "2026-12-30", False),
        ("2026-12-31T08:30:00", "2026-12-31T07:10:00", "2026-12-30", False),  # not read today yet
        ("2026-12-31T08:30:00", "2026-12-31T08:10:00", "2026-12-30", True),
        ("2026-12-31T08:30:00", None, None, False),
    ],
)
def test_the_day_is_the_ad_accounts_and_starts_with_its_first_read(
    monkeypatch: pytest.MonkeyPatch, now: str, read: str | None, begun: str | None, due: bool
) -> None:
    at = f"{read}+00:00" if read else None
    account = {"last_run_at": at, "timezone": "America/Los_Angeles"}
    monkeypatch.setattr(ads_data, "account", lambda _k: account)
    monkeypatch.setattr(generate, "_read", lambda _k: {"day": begun})
    moment = datetime.fromisoformat(now).replace(tzinfo=UTC)
    assert test_plan.is_due("ridhi", moment) is due


@pytest.mark.parametrize(
    ("plan", "to_make", "on"),
    [("", "on", False), ("off", "on", False), ("on", "", False), (" ON ", "on", True)],
)
def test_the_switch_needs_the_board(
    monkeypatch: pytest.MonkeyPatch, plan: str, to_make: str, on: bool
) -> None:
    monkeypatch.setenv("CREATIVE_TEST_PLAN", plan)
    monkeypatch.setenv("CREATIVE_TO_MAKE", to_make)
    assert config.test_plan_on() is on


def test_no_stored_word_can_name_money() -> None:
    for stage in test_plan.ANSWERS:
        seen = {"figure": "ctr", "new": 2.1, "original": 1.4}
        text = test_plan.lesson({"title": "t", "brief": BRIEF}, stage, seen)
        assert not re.search(r"[$₹]|roas|purchase|spen", text, re.IGNORECASE)

"""Fixes from the tester review of the Meta Ads module (18 Dec 2026), one idea per test."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest

from flowmerce.modules.ads import service
from flowmerce.modules.ads import today as today_rules

TODAY = date(2026, 12, 18)


def ctx() -> Any:
    return SimpleNamespace(today=TODAY, account={"timezone": "UTC"})


def mark(status: str, marked: str) -> dict[str, Any]:
    return {"status": status, "updated_at": f"{marked}T09:00:00+00:00"}


# --- Diagnosis: Done and Skip hold for a week, then a leak still found is open again ---
@pytest.mark.parametrize("status", ["done", "skipped"])
def test_a_diagnosis_mark_holds_within_the_week(status: str) -> None:
    assert service._dx_status(mark(status, "2026-12-12"), ctx()) == status


def test_a_diagnosis_mark_a_week_old_opens_the_finding_again() -> None:
    held = today_rules.MARK_HOLDS_DAYS
    assert held == 7
    assert service._dx_status(mark("done", "2026-12-11"), ctx()) == "open"


def test_a_finding_never_marked_is_open() -> None:
    assert service._dx_status(None, ctx()) == "open"


def test_a_mark_set_back_to_open_is_open() -> None:
    assert service._dx_status(mark("open", "2026-12-17"), ctx()) == "open"


# --- a page answer that a save overtook is not kept ----------------------------------------
def test_an_answer_worked_out_while_a_mark_was_saved_is_worked_out_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from flowmerce.modules.ads import data

    monkeypatch.setattr(data, "ANSWER_SECONDS", 300)
    data._changed()
    made: list[int] = []

    def make_while_saving() -> int:
        made.append(1)
        if len(made) == 1:
            data._changed()  # a mark saved while Today was being worked out
        return len(made)

    assert data.answer(("tester", "today"), make_while_saving) == 1
    assert data.answer(("tester", "today"), make_while_saving) == 2


def test_an_answer_with_no_save_meanwhile_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    from flowmerce.modules.ads import data

    monkeypatch.setattr(data, "ANSWER_SECONDS", 300)
    data._changed()
    made: list[int] = []

    def make() -> int:
        made.append(1)
        return len(made)

    assert data.answer(("tester", "kept"), make) == 1
    assert data.answer(("tester", "kept"), make) == 1


# --- a campaign with a lifetime budget is a CBO ---------------------------------------------------
def test_a_campaign_with_a_lifetime_budget_is_a_cbo() -> None:
    from flowmerce.modules.ads import metrics

    camp = {"name": "Quilts | Winter push", "lifetime_budget": 5000.0}
    assert (
        metrics.campaign_type(camp["name"], None, None, metrics.has_lifetime_budget(camp)) == "cbo"
    )


def test_a_lifetime_budget_of_zero_means_none() -> None:
    from flowmerce.modules.ads import metrics

    assert not metrics.has_lifetime_budget({"lifetime_budget": 0})
    assert metrics.campaign_type("Quilts | Testing", None, None, False) == "abo"


# --- product lines from campaign names: whole words, the item before the shape ---
@pytest.mark.parametrize(
    ("name", "line"),
    [
        ("Year-round Evergreen CBO", "all"),
        ("Ground cover ABO", "all"),
        ("Background test - Pillow", "pillow"),
        ("ABO Test Round 2 - Runner", "runner"),
        ("CBO - Stripe Runner", "runner"),
        ("CBO Scaling - Scalloped Tablecloth", "stripe"),
        ("TC_ABO_Testing", "rectangle"),
        ("ABO | Round Tablecloth", "round"),
        ("Oval tablecloths", "round"),
        ("Tree Skirts CBO", "skirt"),
        ("CBO | Sales | Quilt | #4", "quilt"),
    ],
)
def test_a_campaign_name_gives_its_product_line(name: str, line: str) -> None:
    from flowmerce.modules.ads import metrics

    assert metrics.product_line(name) == line


# --- Audiences: no sales at all is not "Nothing to fix" -------------------------------------
def view(spend: float, purchases: float, tones: list[str]) -> dict[str, Any]:
    return {
        "split": "age_gender",
        "spend": spend,
        "purchases": purchases,
        "segments": [
            {"tone": t, "roas": 0.0, "spend": 1.0, "label": "x", "share_pct": 1} for t in tones
        ],
    }


def test_spend_with_no_sales_says_so_instead_of_nothing_to_fix() -> None:
    from flowmerce.modules.ads import audiences

    waste = audiences.highlights([view(900.0, 0, ["unjudged", "unjudged"])], [])[2]
    assert (waste["reason"], waste["spend"]) == ("no_sales", 900.0)


def test_too_little_spend_everywhere_says_it_cannot_judge_yet() -> None:
    from flowmerce.modules.ads import audiences

    assert audiences.highlights([view(90.0, 2, ["unjudged"])], [])[2]["reason"] == "unjudged"


def test_groups_judged_and_none_flagged_is_nothing_to_fix() -> None:
    from flowmerce.modules.ads import audiences

    assert "reason" not in audiences.highlights([view(900.0, 20, ["above", "below"])], [])[2]


# --- Rules: a lower line above its upper line is refused ------------------------------------------
@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"gate_red": 9.0}, "'Red: MER below' cannot be above 'Green: 3-day"),
        ({"budget_down_7d": 9.0}, "'Lower: 7-day ROAS below'"),
        ({"budget_down_3d": 9.0}, "'Lower: 3-day ROAS below'"),
        ({"stop_roas": 9.0}, "'Stop: ROAS below'"),
    ],
)
def test_a_lower_line_above_its_upper_line_is_refused(change: dict[str, float], words: str) -> None:
    from flowmerce.modules.ads import metrics

    with pytest.raises(ValueError, match=words.replace("(", r"\(")):
        metrics.check_rule_changes(change, dict(metrics.DEFAULT_RULES))


def test_lines_that_meet_are_allowed() -> None:
    from flowmerce.modules.ads import metrics

    r = dict(metrics.DEFAULT_RULES)
    assert metrics.check_rule_changes({"stop_roas": r["scale_roas"]}, r) == {
        "stop_roas": r["scale_roas"]
    }


# --- Today: cards past six of a kind are counted, not dropped silently ---
def card(i: int, group: str = "stop", money: float = 10.0) -> dict[str, Any]:
    return {"id": f"{group}:{i}", "group": group, "money_per_day": money - i, "confidence": "high"}


def test_cards_past_six_of_a_kind_are_counted() -> None:
    from flowmerce.modules.ads import today

    cards = [card(i) for i in range(9)] + [card(0, "budget")]
    assert today.held_back(cards) == {"stop": 3}


def test_exactly_six_of_a_kind_hold_nothing_back() -> None:
    from flowmerce.modules.ads import today

    assert today.held_back([card(i) for i in range(6)]) == {}


def test_an_id_shown_under_another_kind_is_not_held_back() -> None:
    from flowmerce.modules.ads import today

    stops = [card(i) for i in range(6)]
    same_ad_as_budget = {**card(0), "group": "budget", "money_per_day": 1.0}
    assert today.held_back([*stops, same_ad_as_budget]) == {}


def test_a_repeated_card_is_not_counted_as_held_back() -> None:
    from flowmerce.modules.ads import today

    assert today.held_back([card(1), card(1), card(2)]) == {}


# --- owner decisions, 18 Dec 2026 -------------------------------------------------------------
def test_an_ad_with_a_stop_card_gets_no_add_card() -> None:
    from flowmerce.modules.ads import today

    cards = [card(1, "stop") | {"id": "stop:a3"}, card(2, "refresh") | {"id": "add:a3"}]
    assert [c["id"] for c in today.stop_wins(cards)] == ["stop:a3"]


def test_an_add_card_for_another_ad_stays() -> None:
    from flowmerce.modules.ads import today

    cards = [card(1, "stop") | {"id": "stop:a3"}, card(2, "refresh") | {"id": "add:a5"}]
    assert len(today.stop_wins(cards)) == 2


def weeks(this: tuple[float, float], before: tuple[float, float]) -> tuple[Any, Any]:
    """(last 7 days, last 14 days) from (spend, ROAS) for this week and the week before."""
    from flowmerce.modules.ads.metrics import Totals

    t7 = Totals(spend=this[0], purchases=1, value=this[0] * this[1])
    t14 = Totals(
        spend=this[0] + before[0], purchases=2, value=this[0] * this[1] + before[0] * before[1]
    )
    return t7, t14


@pytest.mark.parametrize(
    ("before", "kept"),
    [((300.0, 3.0), True), ((50.0, 0.5), True), ((300.0, 1.0), False)],
)
def test_a_proven_winner_is_stopped_only_after_two_weak_weeks(
    before: tuple[float, float], kept: bool
) -> None:
    from flowmerce.modules.ads import metrics

    r = dict(metrics.DEFAULT_RULES)
    life = metrics.Totals(spend=r["proven_spend"] * 3, purchases=100, value=r["proven_spend"] * 9)
    t7, t14 = weeks((r["test_spend"] + 10, r["stop_roas"] - 0.5), before)
    answer = metrics.verdict(t7, t7, life, False, r)
    assert answer[0] == "stop"
    assert (metrics.proven_winner_kept(answer, t7, t14, life, r)[0] == "hold") is kept


def test_an_ad_weak_over_its_whole_life_is_stopped_after_one_weak_week() -> None:
    from flowmerce.modules.ads import metrics

    r = dict(metrics.DEFAULT_RULES)
    life = metrics.Totals(spend=r["proven_spend"] * 3, purchases=10, value=r["proven_spend"] * 3)
    t7, t14 = weeks((r["test_spend"] + 10, 0.5), (300.0, 3.0))
    answer = metrics.verdict(t7, t7, life, False, r)
    assert metrics.proven_winner_kept(answer, t7, t14, life, r) == answer

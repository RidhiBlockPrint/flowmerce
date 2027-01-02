"""The media buyer's test rules (owner, 9 Dec 2026): reading test ad set names, which winners get a
copy or audience test, how each test is answered, the verdict by the sheet, and where a new version
is tested (Creative's briefs). Ads > Today shows the tests; the Tests page went on 11 Dec 2026. No
network: the Ads fake stands in for the database."""

from __future__ import annotations

from typing import Any

import pytest
from tests.unit.ads.test_sync_service import RATE, FakeData

from flowmerce.modules.ads import ad_tests, metrics, service
from flowmerce.modules.ads.metrics import Totals

R = metrics.rules_for("ridhi", {})


def ad(code: str, purchases: float, roas: float | None, **extra: Any) -> dict[str, Any]:
    """One ad row as service._ads gives it, with only what Tests reads."""
    spend = 500.0
    return {
        "id": extra.pop("id", f"id-{code}-{extra.get('ad_set', '')}"),
        "code": code,
        "name": f"{code} | Hook | Tablecloth",
        "status": "ACTIVE",
        "campaign": "ABO | Testing",
        "campaign_type": "abo",
        "product_line": "stripe",
        "ad_set": "V1 | Broad",
        "days_live": 10,
        "lifetime": {"spend": spend, "purchases": purchases, "roas": roas},
        **extra,
    }


def life(spend: float, roas: float, purchases: float = 3) -> Totals:
    return Totals(spend=spend, purchases=purchases, value=spend * roas)


# ------------------------------------------------------------------ reading ad set names
@pytest.mark.parametrize(
    ("name", "kind", "code", "test"),
    [
        ("CR396 | Copy test | 12-Dec-26", "copy", "CR396", ""),
        ("cr396 | copy test", "copy", "CR396", ""),
        ("CR396 | CONTROL | 12-Dec-26", "control", "CR396", ""),
        ("CR396 | TEST – Placements | 12-Dec-26", "test", "CR396", "placements"),
        ("CR372 | TEST - Optimise for Purchases | 1-Jan-27", "test", "CR372", "purchases"),
        ("CR208 | TEST: Audience suggestions | x", "test", "CR208", "suggestions"),
    ],
)
def test_test_ad_sets_are_read_from_their_names(name: str, kind: str, code: str, test: str) -> None:
    assert ad_tests.read_ad_set(name) == {"kind": kind, "code": code, "test": test}


@pytest.mark.parametrize(
    "name", ["V61-02 | Round tablecloth", "#4-1 | CBO", "Broad", "", "CR1 | Test"]
)
def test_ordinary_ad_sets_are_not_tests(name: str) -> None:
    assert ad_tests.read_ad_set(name) is None


# ------------------------------------------------------------------ copy tests
def test_a_copy_test_needs_enough_purchases_and_a_winning_roas() -> None:
    rows = [ad("CR1", 20, 2.2), ad("CR2", 19, 3.0), ad("CR3", 40, 2.19)]
    assert [a["code"] for a in ad_tests.copy_candidates(rows, R)] == ["CR1"]


def test_the_same_creative_counts_once_with_its_best_copy() -> None:
    rows = [ad("CR1", 25, 2.5, id="abo"), ad("CR1", 60, 2.4, id="cbo", campaign_type="cbo")]
    found = ad_tests.copy_candidates(rows, R)
    assert [a["id"] for a in found] == ["cbo"]


def test_paused_catalogue_and_tested_ads_are_left_out() -> None:
    rows = [
        ad("CR1", 50, 3.0, status="PAUSED"),
        ad("CR2", 50, 3.0, campaign_type="catalog"),
        ad("CR3", 50, 3.0),
        ad("CR3", 2, 1.0, ad_set="CR3 | Copy test | 1-Dec-26"),
        ad("CR4", 50, 3.0),
    ]
    assert [a["code"] for a in ad_tests.copy_candidates(rows, R)] == ["CR4"]


def test_an_ad_inside_another_test_is_not_offered_as_a_winner() -> None:
    rows = [ad("CR5", 50, 3.0, ad_set="CR5 | CONTROL | 1-Dec-26")]
    assert ad_tests.copy_candidates(rows, R) == []


def test_at_most_six_copy_tests_are_suggested_most_sales_first() -> None:
    rows = [ad(f"CR{n}", 20 + n, 3.0) for n in range(8)]
    found = [a["code"] for a in ad_tests.copy_candidates(rows, R)]
    assert found == ["CR7", "CR6", "CR5", "CR4", "CR3", "CR2"]


def texts(*figures: tuple[float, float | None]) -> list[dict[str, Any]]:
    return [
        {"id": str(i), "name": f"Text {i}", "spend": 110.0, "purchases": p, "roas": r}
        for i, (p, r) in enumerate(figures)
    ]


def test_a_copy_test_is_too_early_before_its_days() -> None:
    assert ad_tests.copy_answer(texts((9, 4.0)), 2, R)["state"] == "running"


def test_the_best_roas_with_enough_purchases_wins() -> None:
    out = ad_tests.copy_answer(texts((4, 5.0), (5, 3.1), (8, 2.0)), 3, R)
    assert out["state"] == "won" and out["answer"].startswith("Text 1 wins at ROAS 3.10")


def test_no_text_with_enough_purchases_is_no_winner() -> None:
    assert ad_tests.copy_answer(texts((4, 5.0), (0, None)), 5, R)["state"] == "unclear"


def test_running_copy_tests_are_grouped_by_ad_set() -> None:
    rows = [
        ad("CR9", 6, 3.0, id="a", ad_set="CR9 | Copy test | 1-Dec-26", days_live=4),
        ad("CR9", 2, 1.5, id="b", ad_set="CR9 | Copy test | 1-Dec-26", days_live=4),
        ad("CR9", 99, 3.0, id="c"),  # the winner itself keeps running elsewhere
    ]
    (test,) = ad_tests.copy_results(rows, R)
    assert test["code"] == "CR9" and [t["id"] for t in test["texts"]] == ["a", "b"]
    assert test["state"] == "won"


# ------------------------------------------------------------------ audience tests
def test_audience_tests_need_a_proven_winner() -> None:
    rows = [ad("CR1", 30, 2.2), ad("CR2", 29, 4.0), ad("CR3", 90, 2.1)]
    assert [a["code"] for a in ad_tests.audience_candidates(rows, R)] == ["CR1"]


def test_a_winner_with_a_test_running_is_not_suggested_again() -> None:
    rows = [ad("CR1", 80, 3.0), ad("CR1", 3, 2.0, ad_set="CR1 | CONTROL | 1-Dec-26")]
    assert ad_tests.audience_candidates(rows, R) == []
    assert ad_tests.running_audience_tests(rows) == 1


def figures(spend: float, purchases: float, roas: float | None) -> dict[str, Any]:
    return {"spend": spend, "purchases": purchases, "roas": roas}


def test_an_audience_test_is_too_early_before_its_days() -> None:
    out = ad_tests.audience_answer(figures(250, 10, 2.0), figures(250, 20, 9.0), 4, R)
    assert out["state"] == "running"


def test_the_test_copy_wins_at_15_percent_better_with_10_purchases() -> None:
    out = ad_tests.audience_answer(figures(250, 10, 2.0), figures(250, 10, 2.3), 5, R)
    assert out["state"] == "won"


@pytest.mark.parametrize(("purchases", "roas"), [(10, 2.29), (9, 3.0)])
def test_the_test_copy_loses_below_either_bar(purchases: float, roas: float) -> None:
    out = ad_tests.audience_answer(figures(250, 10, 2.0), figures(250, purchases, roas), 5, R)
    assert out["state"] == "lost"


def test_without_a_control_copy_there_is_no_answer() -> None:
    out = ad_tests.audience_answer(figures(0, 0, None), figures(250, 20, 3.0), 9, R)
    assert out["state"] == "unclear"


def test_running_audience_tests_compare_test_with_control() -> None:
    rows = [
        ad("CR1", 10, 2.0, id="c", ad_set="CR1 | CONTROL | 1-Dec-26", days_live=6),
        ad("CR1", 12, 2.6, id="t", ad_set="CR1 | TEST - Placements | 1-Dec-26", days_live=6),
    ]
    (test,) = ad_tests.audience_results(rows, R)
    assert (test["code"], test["test"], test["state"]) == ("CR1", "Placements", "won")


# ------------------------------------------------------------------ the sheet's judging rule
def by_sheet(spend: float, roas: float, is_test: bool = True) -> tuple[str, str]:
    t = life(spend, roas)
    return metrics.verdict_by_sheet(t, t, t, is_test, R)


def test_under_the_test_spend_the_ad_is_still_in_test() -> None:
    assert by_sheet(109, 5.0)[0] == "testing"


def test_a_test_ad_at_the_win_line_graduates() -> None:
    verdict, why = by_sheet(110, 2.2)
    assert verdict == "graduate" and "same post" in why


def test_a_winning_ad_already_scaling_keeps_running() -> None:
    assert by_sheet(110, 2.2, is_test=False)[0] == "continue"


def test_under_the_extend_line_the_ad_is_turned_off() -> None:
    assert by_sheet(110, 1.79)[0] == "stop"


def test_between_the_lines_it_gets_two_more_days_of_budget() -> None:
    verdict, why = by_sheet(110, 1.8)
    assert verdict == "continue" and "2 more days (about $73 more)" in why
    assert by_sheet(183.33, 2.0)[0] == "continue"
    assert by_sheet(183.34, 2.0)[0] == "iterate"


def test_from_the_proven_spend_the_daily_sheet_rules_stand() -> None:
    t = life(220, 1.0)
    assert metrics.verdict_by_sheet(t, t, t, True, R) == metrics.verdict(t, t, t, True, R)


def test_the_switch_picks_the_rule_for_every_verdict(
    fake: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    # a3 is a test (ABO) ad; at $150 lifetime and ROAS 2.5 the two rules answer differently.
    ads: list[dict[str, Any]] = fake.struct["ads"]  # type: ignore[assignment]
    ads[2] = {**ads[2], "lt_spend": 150 * RATE, "lt_purchases": 2, "lt_value": 375 * RATE}

    def verdict_of_a3() -> str:
        rows, _st, _w = service._ads(service._recent("ridhi"))
        return str(next(a["verdict"] for a in rows if a["id"] == "a3"))

    monkeypatch.delenv("ADS_SHEET_TEST_RULE", raising=False)
    assert verdict_of_a3() == "continue"  # the Daily sheet: purchases, continue to $220
    monkeypatch.setenv("ADS_SHEET_TEST_RULE", "on")
    assert verdict_of_a3() == "graduate"  # the media buyer's sheet: a win after $110


# ------------------------------------------------------------------ where new versions are tested
def test_the_launch_map_names_the_testing_and_the_busiest_scaling_campaign(fake: FakeData) -> None:
    out = service.launch_map("ridhi")
    assert out["win_roas"] == R["win_roas"]
    (row,) = out["launch"]
    assert (row["test_campaign_id"], row["scale_campaign_id"]) == ("c_abo", "c_cbo")
    assert row["line_label"] and row["spend_7d"] > 0


def test_winners_go_to_the_product_s_busiest_scaling_campaign(fake: FakeData) -> None:
    # Nobody picks it by hand any more (the Tests page's picker went on 11 Dec 2026): the launch
    # map and the ABO to CBO gap both name the product's CBO that spent the most.
    camps: list[dict[str, Any]] = fake.struct["campaigns"]  # type: ignore[assignment]
    camps.append({**camps[0], "id": "c_cbo2", "name": "CBO | Sales | Quilt | #9"})  # spent nothing
    (row,) = service.launch_map("ridhi")["launch"]
    assert row["scale_campaign_id"] == "c_cbo"
    pair = service.gap("ridhi")["pairs"][0]
    assert pair["scale_campaign"] == "CBO | Sales | Quilt | #4"
    assert "already" in {r["verdict"] for r in pair["rows"]}  # its post already runs in that CBO


def test_a_paused_testing_campaign_that_spent_nothing_is_no_place_to_launch(fake: FakeData) -> None:
    camps: list[dict[str, Any]] = fake.struct["campaigns"]  # type: ignore[assignment]
    old = {"id": "c_abo2", "name": "ABO | Sales | Old Testing", "status": "PAUSED"}
    camps.append({**camps[1], **old})
    assert [x["test_campaign_id"] for x in service.launch_map("ridhi")["launch"]] == ["c_abo"]


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"extend_roas": 2.3}, "cannot be above 'Win"),
        ({"extend_days": 3}, "must stay under the proven spend"),  # exactly $220
        ({"test_spend": 140}, "must stay under the proven spend"),
    ],
)
def test_rule_changes_that_would_break_the_media_buyer_s_rule_are_refused(
    change: dict[str, float], words: str
) -> None:
    with pytest.raises(ValueError, match=words):
        metrics.check_rule_changes(change, R)


def test_rule_changes_that_keep_the_lines_in_order_are_accepted() -> None:
    # 3 extra days ($110 + $110 = $220) fit once the proven spend is above $220.
    assert metrics.check_rule_changes(
        {"extend_roas": 2.2, "proven_spend": 221, "extend_days": 3}, R
    ) == {
        "extend_roas": 2.2,
        "proven_spend": 221.0,
        "extend_days": 3.0,
    }


# ------------------------------------------------------------------ the two rules in words
def test_the_words_of_each_rule_name_the_lines_it_judges_by() -> None:
    own = {**R, "test_spend": 90, "win_roas": 3, "extend_roas": 2, "extend_days": 1}
    words = " ".join(metrics.SHEET_TEST_RULE.words(own))
    assert "At $90: passed at ROAS 3 or more; turned off under 2" in words
    assert "1 more day, to about $120" in words
    daily = " ".join(metrics.DAILY_TEST_RULE.words(own))
    assert "At $90 with nothing sold: stop" in daily and "ROAS 3" not in daily
    assert "From $220: stop under ROAS 1.5; passed at 2.2 or more with 3 or more" in daily


def test_the_next_answer_comes_at_the_spend_the_rule_answers_at() -> None:
    def at(rule: metrics.AdTestRule, spend: float, sold: int) -> float:
        t = metrics.Totals(spend=spend, purchases=sold)
        return round(metrics.next_answer_spend(rule, t, R))

    assert [at(metrics.SHEET_TEST_RULE, s, 1) for s in (0, 109, 110, 150)] == [110, 110, 183, 183]
    assert [at(metrics.DAILY_TEST_RULE, 50, n) for n in (0, 1)] == [110, 220]
    assert [metrics.test_days(s, R) for s in (110, metrics.extended_spend(R), 220)] == [3, 5, 6]


def test_extra_days_past_the_proven_spend_end_there() -> None:
    long = {**R, "extend_days": 9}
    assert metrics.SHEET_TEST_RULE.longest_spend(long) == R["proven_spend"]

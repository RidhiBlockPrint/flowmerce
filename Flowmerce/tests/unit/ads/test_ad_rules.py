"""Rules for specific ads (owner, 17 Dec 2026; docs/plans/ads-ad-rules.md): which numbers an ad
uses, when a rule's conditions hold, and which rules can be saved. Pure, no database."""

from __future__ import annotations

from typing import Any

import pytest

from flowmerce.modules.ads import ad_rules, metrics
from flowmerce.modules.ads.metrics import Totals

BRAND = metrics.rules_for("ridhi", {})


def ad(**over: Any) -> dict[str, Any]:
    """A quilt test ad: $62 and no purchase in 3 days, $150 and 2 purchases in 7 days."""
    row = {
        "id": "a1",
        "ad_set_id": "s1",
        "campaign_id": "c1",
        "product_line": "quilt",
        "days_live": 9,
        "_d3": Totals(
            spend=62, purchases=0, value=0, impressions=4000, clicks=40, vimp=4000, v3=600
        ),
        "_d7": Totals(spend=150, purchases=2, value=300, impressions=9000, clicks=90),
        "_life": Totals(spend=400, purchases=5, value=900),
    }
    return {**row, **over}


def rule(kind: str = "ad", scope_id: str = "a1", **over: Any) -> dict[str, Any]:
    return {
        "id": f"r-{kind}-{scope_id}",
        "name": f"{kind} rule",
        "scope_kind": kind,
        "scope_id": scope_id,
        "numbers": {},
        "conditions": [],
        "action": None,
        "note": None,
        "enabled": True,
        **over,
    }


# ------------------------------------------------------------------ which numbers an ad uses
def test_without_rules_an_ad_uses_the_brand_rules() -> None:
    mine, used = ad_rules.numbers_for_ad(BRAND, [], ad())
    assert mine == BRAND and used == []


@pytest.mark.parametrize(
    ("kind", "scope_id"),
    [("ad", "a1"), ("ad_set", "s1"), ("campaign", "c1"), ("line", "quilt")],
)
def test_a_rule_for_the_ad_its_ad_set_campaign_or_line_changes_its_number(
    kind: str, scope_id: str
) -> None:
    mine, used = ad_rules.numbers_for_ad(
        BRAND, [rule(kind, scope_id, numbers={"test_spend": 200.0})], ad()
    )
    assert mine["test_spend"] == 200 and used == [
        {"id": f"r-{kind}-{scope_id}", "name": f"{kind} rule"}
    ]


def test_a_rule_for_other_ads_changes_nothing() -> None:
    rules = [
        rule("ad", "a2", numbers={"test_spend": 200.0}),
        rule("line", "round", numbers={"stop_roas": 1.0}),
    ]
    assert ad_rules.numbers_for_ad(BRAND, rules, ad())[0] == BRAND


def test_a_switched_off_rule_changes_nothing() -> None:
    off = rule(numbers={"test_spend": 200.0}, enabled=False)
    assert ad_rules.numbers_for_ad(BRAND, [off], ad())[0]["test_spend"] == BRAND["test_spend"]


def test_the_most_specific_rule_wins_number_by_number() -> None:
    rules = [
        rule("ad", "a1", numbers={"test_spend": 300.0}),
        rule("line", "quilt", numbers={"test_spend": 150.0, "stop_roas": 1.2}),
        rule("campaign", "c1", numbers={"test_spend": 200.0}),
    ]
    mine, used = ad_rules.numbers_for_ad(BRAND, rules, ad())
    assert (mine["test_spend"], mine["stop_roas"]) == (300, 1.2)
    assert [u["name"] for u in used] == ["line rule", "campaign rule", "ad rule"]


def test_budget_numbers_on_an_ad_rule_never_reach_the_ad() -> None:
    sneaked = rule(numbers={"budget_step_pct": 40.0})  # refused on save; a stored one is ignored
    assert ad_rules.numbers_for_ad(BRAND, [sneaked], ad())[0] == BRAND


def test_a_campaign_rule_sets_the_campaigns_budget_numbers() -> None:
    rules = [rule("campaign", "c1", numbers={"budget_step_pct": 10.0, "cbo_max_ads": 12.0})]
    mine, used = ad_rules.numbers_for_campaign(BRAND, rules, "c1", "quilt")
    assert (mine["budget_step_pct"], mine["cbo_max_ads"]) == (10, 12) and len(used) == 1
    assert ad_rules.numbers_for_campaign(BRAND, rules, "c2", "quilt")[0] == BRAND


def test_ad_and_ad_set_rules_never_judge_a_campaign() -> None:
    rules = [rule("ad_set", "s1", numbers={"test_spend": 200.0})]
    assert ad_rules.numbers_for_campaign(BRAND, rules, "c1", "quilt")[0] == BRAND


# ------------------------------------------------------------------ conditions
def stop_rule(*conds: dict[str, Any], **over: Any) -> dict[str, Any]:
    return rule(conditions=list(conds), action="stop", **over)


SPEND_3D_OVER_50 = {"measure": "spend", "window": "3d", "op": "above", "value": 50.0}
NO_SALE_3D = {"measure": "purchases", "window": "3d", "op": "below", "value": 1.0}


def test_conditions_that_all_hold_make_a_finding() -> None:
    (hit,) = ad_rules.condition_hits(
        [stop_rule(SPEND_3D_OVER_50, NO_SALE_3D, note="Ask Ravi")], ad()
    )
    assert hit["severity"] == "fix" and hit["rule"] == "ad rule"
    assert hit["problem"] == (
        "Rule “ad rule”: Spend last 3 days $62.00, above $50.00; Purchases last 3 days 0, below 1"
    )
    assert hit["fix"] == "Stop the ad. Ask Ravi"


def test_one_condition_failing_makes_no_finding() -> None:
    sold = ad(_d3=Totals(spend=62, purchases=1, value=90))
    assert ad_rules.condition_hits([stop_rule(SPEND_3D_OVER_50, NO_SALE_3D)], sold) == []


def test_exactly_at_the_value_is_neither_above_nor_below() -> None:
    at = {"measure": "spend", "window": "3d", "op": "above", "value": 62.0}
    assert ad_rules.condition_hits([stop_rule(at)], ad()) == []


def test_look_is_a_look_not_a_fix() -> None:
    (hit,) = ad_rules.condition_hits([rule(conditions=[SPEND_3D_OVER_50], action="look")], ad())
    assert hit["severity"] == "look" and hit["fix"] == "Look at the ad."


def test_a_rule_for_other_ads_or_switched_off_makes_no_finding() -> None:
    assert ad_rules.condition_hits([stop_rule(SPEND_3D_OVER_50, scope_id="a2")], ad()) == []
    assert ad_rules.condition_hits([stop_rule(SPEND_3D_OVER_50, enabled=False)], ad()) == []


@pytest.mark.parametrize(
    ("name", "window", "expected"),
    [
        ("spend", "life", 400.0),
        ("roas", "7d", 2.0),
        ("cpa", "7d", 75.0),
        ("cpa", "3d", None),  # no purchase: no figure (an "above" limit still holds, below)
        ("ctr", "3d", 1.0),
        ("cpc", "7d", 150 / 90),
        ("hook_rate", "3d", 15.0),
        ("hook_rate", "7d", None),  # a still picture has no hook rate
        ("days_live", None, 9.0),
    ],
)
def test_each_measure(name: str, window: str | None, expected: float | None) -> None:
    assert ad_rules.measure(ad(), name, window) == (
        pytest.approx(expected) if expected else expected
    )


def cpa_3d(op: str, value: float) -> dict[str, Any]:
    return {"measure": "cpa", "window": "3d", "op": op, "value": value}


def test_no_purchase_yet_costs_more_than_a_limit_the_spend_has_passed() -> None:
    (hit,) = ad_rules.condition_hits([stop_rule(cpa_3d("above", 50.0))], ad())
    assert hit["problem"] == (
        "Rule “ad rule”: Cost per purchase last 3 days: no purchase after $62.00, above $50.00"
    )


def test_no_purchase_yet_is_not_above_a_limit_the_spend_has_not_reached() -> None:
    assert ad_rules.condition_hits([stop_rule(cpa_3d("above", 62.0))], ad()) == []


def test_no_purchase_yet_is_never_below_a_cost_per_purchase() -> None:
    assert ad_rules.condition_hits([stop_rule(cpa_3d("below", 500.0))], ad()) == []


def test_no_click_yet_counts_for_a_cost_per_click_limit_too() -> None:
    no_click = ad(_d3=Totals(spend=62, impressions=900))
    cpc = {"measure": "cpc", "window": "3d", "op": "above", "value": 2.0}
    (hit,) = ad_rules.condition_hits([stop_rule(cpc)], no_click)
    assert "no click after $62.00" in hit["problem"]


def test_a_planned_ad_without_figures_matches_no_figure_condition() -> None:
    planned = {"id": "a1", "ad_set_id": "s1", "campaign_id": "c1"}
    assert ad_rules.condition_hits([stop_rule(SPEND_3D_OVER_50)], planned) == []


# ------------------------------------------------------------------ saving
def raw(**over: Any) -> dict[str, Any]:
    return {
        "name": "Quilt tests: stop early",
        "scope_kind": "line",
        "scope_id": "quilt",
        "numbers": {"test_spend": 130},
        "conditions": [],
        **over,
    }


def test_a_good_rule_is_saved_as_numbers() -> None:
    out = ad_rules.checked(raw(), BRAND, [])
    assert out["numbers"] == {"test_spend": 130.0} and out["enabled"] is True
    assert out["action"] is None and out["conditions"] == []


def test_a_rule_with_conditions_needs_an_action() -> None:
    with pytest.raises(ValueError, match="what to do"):
        ad_rules.checked(raw(numbers={}, conditions=[SPEND_3D_OVER_50]), BRAND, [])
    ok = ad_rules.checked(raw(numbers={}, conditions=[SPEND_3D_OVER_50], action="stop"), BRAND, [])
    assert ok["action"] == "stop" and ok["conditions"][0]["value"] == 50.0


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"name": "  "}, "name"),
        ({"name": "x" * 81}, "80 characters"),
        ({"scope_kind": "account"}, "what the rule is for"),
        ({"scope_id": ""}, "which ads"),
        ({"scope_id": "sofa"}, "Unknown product line"),
        ({"numbers": {}}, "at least one number or one condition"),
        ({"numbers": {"goal_daily_sales": 100}}, "brand rules"),
        ({"numbers": {"test_spend": -1}}, "between"),
        ({"numbers": {"test_spend": True}}, "between"),
        ({"numbers": {"test_spend": 300}}, "proven spend"),  # test spend must stay under proven
        (
            {"conditions": [{"measure": "reach", "op": "above", "value": 1}], "action": "stop"},
            "measure",
        ),
        (
            {
                "conditions": [{"measure": "ctr", "window": "life", "op": "above", "value": 1}],
                "action": "stop",
            },
            "last 3 days or last 7 days",
        ),
        (
            {
                "conditions": [{"measure": "spend", "window": "3d", "op": "equals", "value": 1}],
                "action": "stop",
            },
            "above or below",
        ),
        (
            {
                "conditions": [{"measure": "spend", "window": "3d", "op": "above", "value": -5}],
                "action": "stop",
            },
            "0 or more",
        ),
        ({"conditions": [SPEND_3D_OVER_50] * 4, "action": "stop"}, "at most 3"),
        ({"conditions": [SPEND_3D_OVER_50], "action": "pause"}, "what to do"),
        ({"enabled": "yes"}, "yes or no"),
    ],
)
def test_a_rule_that_cannot_be_saved_says_what_to_change(
    change: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        ad_rules.checked(raw(**change), BRAND, [])


def test_budget_numbers_need_a_campaign_or_line_rule() -> None:
    with pytest.raises(ValueError, match="whole campaign"):
        ad_rules.checked(
            raw(scope_kind="ad", scope_id="a1", numbers={"budget_step_pct": 10}), BRAND, []
        )
    assert ad_rules.checked(raw(numbers={"budget_step_pct": 10}), BRAND, [])["numbers"] == {
        "budget_step_pct": 10.0
    }


def test_two_rules_setting_the_same_number_for_the_same_ads_are_refused() -> None:
    other = rule("line", "quilt", name="Quilt numbers", numbers={"test_spend": 120.0})
    with pytest.raises(ValueError, match="Quilt numbers” already sets test_spend"):
        ad_rules.checked(raw(), BRAND, [other])


def test_other_numbers_or_switched_off_rules_on_the_same_ads_are_fine() -> None:
    other = rule("line", "quilt", numbers={"stop_roas": 1.2})
    off = rule("line", "quilt", numbers={"test_spend": 120.0}, enabled=False)
    assert ad_rules.checked(raw(), BRAND, [other, off])
    assert ad_rules.checked(
        raw(enabled=False), BRAND, [rule("line", "quilt", numbers={"test_spend": 1.0})]
    )


def test_conditions_never_clash() -> None:
    other = stop_rule(SPEND_3D_OVER_50, scope_kind="line", scope_id="quilt")
    new = raw(numbers={}, conditions=[SPEND_3D_OVER_50], action="look")
    assert ad_rules.checked(new, BRAND, [other])["action"] == "look"


def test_a_stored_row_this_version_cannot_read_is_skipped() -> None:
    assert ad_rules.readable({"id": "x", "scope_kind": "account"}) is None
    row = {
        "id": "r1",
        "name": "n",
        "scope_kind": "ad",
        "scope_id": "a1",
        "numbers": {"test_spend": 200, "unknown": 5, "stop_roas": "high"},
        "conditions": [{"measure": "reach"}, SPEND_3D_OVER_50],
        "action": "explode",
        "enabled": True,
    }
    out = ad_rules.readable(row)
    assert out is not None
    assert out["numbers"] == {"test_spend": 200.0}
    assert out["conditions"] == [SPEND_3D_OVER_50] and out["action"] is None

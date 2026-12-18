"""Losing ads in scaling campaigns (owner, 10 Dec 2026, step 6 of the media buyer's sheet): the rule
behind Ads > Today's Stop cards for scaling ads. The plan's other steps were pages of their own,
deleted on 11 Dec 2026."""

from __future__ import annotations

from typing import Any

import pytest

from flowmerce.modules.ads import metrics
from flowmerce.modules.ads.buyer_plan import losing_ads

TEST_SPEND = 110.0
WIN = 2.2


def ad(ad_id: str, **o: Any) -> dict[str, Any]:
    """One ad row as service._ads makes it, with only what the rule reads."""
    return {
        "id": ad_id,
        "name": o.get("name", f"CR{ad_id} | Hook | Quilt"),
        "code": o.get("code", f"CR{ad_id}"),
        "status": o.get("status", "ACTIVE"),
        "campaign_id": o.get("campaign_id", "c_abo"),
        "campaign": o.get("campaign", "ABO | Sales | Quilt Testing"),
        "_ctype": o.get("ctype", "abo"),
        "ad_set": o.get("ad_set", "V1 | Test"),
        "_life": metrics.Totals(spend=o.get("life", 500.0)),
        "spend_7d": o.get("spend_7d", 100.0),
        "roas_7d": o.get("roas_7d", 2.5),
        "purchases_7d": o.get("purchases_7d", 3),
    }


# ------------------------------------------------------------------ step 6: stop losing ads
def loser(ad_id: str = "9", **o: Any) -> dict[str, Any]:
    base = {"ctype": "cbo", "campaign_id": "c_cbo", "campaign": "CBO | Quilt | #4"}
    return ad(ad_id, **(base | {"spend_7d": 4000.0, "roas_7d": 1.18} | o))


def test_a_big_spender_at_a_low_roas_in_a_scaling_campaign_is_turned_off() -> None:
    (x,) = losing_ads([loser()], WIN, TEST_SPEND)
    assert x["item_id"] == "stop:9"
    assert x["todo"].startswith("Turn this AD off and lower the campaign's daily budget by 15-20%")
    assert "Never pause the campaign" in x["todo"]


@pytest.mark.parametrize(
    "o",
    [
        {"spend_7d": 499.99},  # under the spend line
        {"roas_7d": 1.5},  # exactly the line is not losing
        {"ctype": "abo"},  # testing ads have their own cards on Today
        {"status": "PAUSED"},
    ],
)
def test_ads_on_the_right_side_of_the_lines_are_kept(o: dict[str, Any]) -> None:
    assert losing_ads([loser(**o)], WIN, TEST_SPEND) == []


def test_exactly_500_dollars_just_under_1_5_is_losing() -> None:
    assert len(losing_ads([loser(spend_7d=500.0, roas_7d=1.49)], WIN, TEST_SPEND)) == 1


def test_no_roas_at_all_counts_as_losing() -> None:
    assert len(losing_ads([loser(roas_7d=None)], WIN, TEST_SPEND)) == 1


def test_a_winner_in_the_same_campaign_keeps_the_budget() -> None:
    rows = [
        loser(),
        loser("5", name="CR5 | Winner", spend_7d=800.0, roas_7d=2.7),
        loser("6", name="CR6 | Better but elsewhere", spend_7d=800.0, roas_7d=3.5, campaign_id="x"),
    ]
    (x,) = losing_ads(rows, WIN, TEST_SPEND)
    assert x["taker"] == "CR5 | Winner"
    assert x["todo"].startswith("Turn this AD off. Keep the campaign budget: CR5 | Winner (7-day")


def test_a_winner_without_its_test_spend_does_not_count() -> None:
    rows = [loser(), loser("5", spend_7d=109.0, roas_7d=4.0)]
    assert losing_ads(rows, WIN, TEST_SPEND)[0]["taker"] is None


def test_the_most_money_comes_first() -> None:
    rows = [loser("1", spend_7d=764.0, roas_7d=1.3), loser("2", spend_7d=4000.0)]
    assert [x["id"] for x in losing_ads(rows, WIN, TEST_SPEND)] == ["2", "1"]


# ------------------------------------------------------------------ own rules (owner, 18 Dec 2026)
OWN = [{"id": "r1", "name": "Hero quilt: stop below 1.0"}]


def test_an_ad_its_own_rule_keeps_running_is_not_a_losing_ad() -> None:
    assert losing_ads([{**loser(), "own_rules": OWN, "verdict": "hold"}], WIN, TEST_SPEND) == []


def test_an_ad_its_own_rule_stops_is_still_a_losing_ad() -> None:
    (x,) = losing_ads([{**loser(), "own_rules": OWN, "verdict": "stop"}], WIN, TEST_SPEND)
    assert x["item_id"].startswith("stop:")


def test_an_ad_without_its_own_rule_is_judged_by_the_sheet_line() -> None:
    assert len(losing_ads([{**loser(), "own_rules": [], "verdict": "hold"}], WIN, TEST_SPEND)) == 1


def proven(**o: Any) -> dict[str, Any]:
    """A losing week for an ad that is a proven winner over its life."""
    r = metrics.rules_for("ridhi", {})
    life = metrics.Totals(spend=r["proven_spend"] * 2, purchases=80, value=r["proven_spend"] * 6)
    return {**loser(), "_life": life, "_rules": r, **o}


def test_a_proven_winner_in_its_first_weak_week_is_not_a_losing_ad() -> None:
    assert losing_ads([proven(verdict="hold")], WIN, TEST_SPEND) == []


def test_a_proven_winner_in_its_second_weak_week_is_a_losing_ad() -> None:
    assert len(losing_ads([proven(verdict="stop")], WIN, TEST_SPEND)) == 1

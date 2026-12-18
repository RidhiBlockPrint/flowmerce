"""Ads > ABO to CBO (team feedback, 12 Dec 2026): which live test ads move to their product's
scaling campaign, and what each scaling campaign must change to take them. The rule is pure
(metrics.py); the answer runs on the Ads test fake: no network, no database."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from tests.unit.ads.test_sync_service import FakeData

from flowmerce.modules.ads import metrics, service
from flowmerce.modules.ads.metrics import Totals

R = metrics.rules_for("ridhi", {})


def life(purchases: float, roas: float) -> Totals:
    return Totals(spend=100.0, purchases=purchases, value=100.0 * roas)


def ad(i: str, roas_7d: float | None) -> dict[str, Any]:
    return {"id": i, "name": f"CR{i}", "roas_7d": roas_7d}


# ------------------------------------------------------------------ the rule
@pytest.mark.parametrize(
    ("purchases", "roas", "ready"),
    [
        (8, 2.5, True),
        (7, 4.0, False),  # one purchase short
        (8, 1.9, False),  # ROAS must be above 1.9, not equal
        (8, 1.91, True),
        (0, 0.0, False),
    ],
)
def test_eight_purchases_and_roas_above_1_9(purchases: int, roas: float, ready: bool) -> None:
    assert metrics.ready_for_cbo(life(purchases, roas), R) is ready


def test_the_team_can_change_both_numbers() -> None:
    mine = metrics.rules_for("ridhi", {"move_cbo_purchases": 15, "move_cbo_roas": 2.5})
    assert not metrics.ready_for_cbo(life(10, 3.0), mine)
    assert metrics.ready_for_cbo(life(15, 3.0), mine)


# ------------------------------------------------------------------ one scaling campaign's changes
def test_room_left_means_nothing_to_pause() -> None:
    move = metrics.cbo_move([ad("w", 3.0)], [ad(str(n), 2.0) for n in range(7)], 100.0, R)
    assert move["pause"] == [] and move["delivering"] == 7 and move["max_ads"] == 8


def test_a_full_campaign_pauses_its_weakest_first() -> None:
    running = [ad("a", 2.5), ad("b", 0.8), ad("c", None), *[ad(str(n), 3.0) for n in range(5)]]
    move = metrics.cbo_move([ad("w1", 3.0), ad("w2", 2.6)], running, 100.0, R)
    # 8 running + 2 winners = 10: two out, weakest 7-day ROAS first (no ROAS counts as none)
    assert [a["id"] for a in move["pause"]] == ["c", "b"]


def test_among_ads_with_no_sale_the_one_that_spent_most_goes_first() -> None:
    running = [{**ad(str(n), 3.0), "spend_7d": 50.0} for n in range(7)]
    running += [{**ad("small", 0.0), "spend_7d": 5.0}, {**ad("big", 0.0), "spend_7d": 90.0}]
    move = metrics.cbo_move([], running, 100.0, R)
    assert [a["id"] for a in move["pause"]] == ["big"]


def test_a_campaign_already_past_its_most_ads_is_told_even_with_nothing_to_add() -> None:
    move = metrics.cbo_move([], [ad(str(n), float(n)) for n in range(10)], 100.0, R)
    assert [a["id"] for a in move["pause"]] == ["0", "1"]
    assert move["budget"] is None  # no winners, no budget change


def test_the_budget_rises_by_one_budget_step() -> None:
    move = metrics.cbo_move([ad("w", 3.0)], [], 150.0, R)
    assert move["budget"] == {"now": 150.0, "to": 180.0, "pct": 20}


def test_an_unknown_budget_is_not_guessed() -> None:
    assert metrics.cbo_move([ad("w", 3.0)], [], None, R)["budget"] is None


# ------------------------------------------------------------------ the page's answer
def gap_rows(g: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for p in g["pairs"] for r in p["rows"]}


def test_the_winner_is_added_to_its_scaling_campaign_from_its_post(fake: FakeData) -> None:
    g = service.gap("ridhi")
    (move,) = g["moves"]
    assert move["campaign"] == "CBO | Sales | Quilt | #4"
    assert [(a["id"], a["post_id"]) for a in move["add"]] == [("a3", "p3")]
    assert move["add"][0]["test_campaign"] == "ABO | Sales | Quilt Testing"
    assert g["rule"] == {"roas": 1.9, "purchases": 8, "max_ads": 8}


def test_a_paused_test_ad_is_not_judged(fake: FakeData) -> None:
    next(a for a in fake.struct["ads"] if a["id"] == "a3")["status"] = "PAUSED"
    g = service.gap("ridhi")
    assert "a3" not in gap_rows(g) and g["missing"] == 0 and g["moves"] == []


def test_a_full_scaling_campaign_names_the_ad_to_pause(fake: FakeData) -> None:
    fake.saved_rules = {"cbo_max_ads": 1, "cbo_min_ads": 1}
    (move,) = service.gap("ridhi")["moves"]
    assert [a["id"] for a in move["pause"]] == ["a1"]  # the campaign's one delivering ad


def test_a_campaign_naming_no_product_says_there_is_nowhere_to_move(fake: FakeData) -> None:
    next(c for c in fake.struct["campaigns"] if c["id"] == "c_abo")["name"] = "ABO | Sales | BFS"
    (pair,) = service.gap("ridhi")["pairs"]
    assert pair["scale_campaign"] is None and "names no product" in pair["note"]


# ------------------------------------------------------------------ on Today
def scale_card() -> dict[str, Any]:
    from flowmerce.modules.ads import today_service

    (card,) = [c for c in today_service.today("ridhi")["cards"] if c["id"] == "add:a3"]
    return card


def test_todays_card_names_the_post_and_opens_abo_to_cbo(fake: FakeData) -> None:
    card = scale_card()
    assert card["where"] == "CBO | Sales | Quilt | #4 (new ad from post p3)"
    assert card["tab"] == "gap" and "keep the test ad running" in card["proposed"]
    assert "raise its daily budget by at most 20%" in card["evidence"]


def test_todays_card_says_what_to_pause_first_in_a_full_campaign(fake: FakeData) -> None:
    fake.saved_rules = {"cbo_max_ads": 1, "cbo_min_ads": 1}
    assert "First pause CR1 | Hook a1 | Quilt" in scale_card()["evidence"]


def test_an_ad_paused_today_is_neither_counted_nor_named(fake: FakeData) -> None:
    # a1 spent in the last 3 days but the team paused it: it is no longer delivering.
    fake.saved_rules = {"cbo_max_ads": 1, "cbo_min_ads": 1}
    next(a for a in fake.struct["ads"] if a["id"] == "a1")["status"] = "PAUSED"
    (move,) = service.gap("ridhi")["moves"]
    assert move["delivering"] == 0 and move["pause"] == []


def test_todays_card_without_a_post_says_so_instead_of_post_none(fake: FakeData) -> None:
    """Tester review, 18 Dec 2026: the card read "(new ad from post None)"."""
    next(a for a in fake.struct["ads"] if a["id"] == "a3")["post_id"] = None
    assert scale_card()["where"] == (
        "CBO | Sales | Quilt | #4 (a new ad: Meta gave no post for the test ad)"
    )


# ------------------------------------------------ 72 hours to settle (owner, 18 Dec 2026)
@pytest.mark.parametrize(
    ("age_days", "paused"),
    [(0.0, False), (2.0, False), (71 / 24, False), (73 / 24, True), (None, True)],
)
def test_an_ad_added_in_the_last_72_hours_is_never_the_one_to_pause(
    age_days: float | None, paused: bool
) -> None:
    running = [{**ad(str(n), 3.0), "age_days": 30.0} for n in range(7)]
    running.append({**ad("new", 0.0), "age_days": age_days})
    move = metrics.cbo_move([ad("w", 3.0)], running, 100.0, R)
    assert (move["pause"][0]["id"] == "new") is paused


def test_a_budget_changed_in_the_last_72_hours_is_left_alone(fake: FakeData) -> None:
    camp = next(c for c in fake.struct["campaigns"] if c["id"] == "c_cbo")
    camp["budget_changed_at"] = (datetime.now(UTC) - timedelta(hours=30)).isoformat()
    (move,) = service.gap("ridhi")["moves"]
    assert move["budget"] is None and move["budget_held"] is True
    assert "changed in the last 72 hours" in scale_card()["evidence"]


def test_a_budget_changed_four_days_ago_may_rise_with_the_move(fake: FakeData) -> None:
    camp = next(c for c in fake.struct["campaigns"] if c["id"] == "c_cbo")
    camp["budget_changed_at"] = (datetime.now(UTC) - timedelta(days=4)).isoformat()
    (move,) = service.gap("ridhi")["moves"]
    assert move["budget"] is not None


NOW = datetime(2026, 12, 18, 9, 30, tzinfo=UTC)


@pytest.mark.parametrize(("hours", "new"), [(48, True), (71, True), (73, False)])
def test_an_ads_age_is_counted_in_real_hours_from_its_start(hours: int, new: bool) -> None:
    started = (NOW - timedelta(hours=hours)).isoformat()
    assert metrics.is_new_ad({"age_days": service._days_since(started, NOW)}) is new


def test_an_unreadable_start_leaves_the_age_unknown() -> None:
    assert service._days_since("yesterday", NOW) is None
    assert service._days_since(None, NOW) is None
    assert service._days_since("2026-12-17T09:30:00", NOW) is None  # no time zone

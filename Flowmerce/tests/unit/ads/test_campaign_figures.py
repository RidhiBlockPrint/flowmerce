"""The Campaigns table's figures per campaign and ad set (team feedback, 12 Dec 2026: "more data
ad set wise and campaign wise ... which is must needed for judging a campaign's health"). No
network: the Ads fake stands in for the database."""

from __future__ import annotations

from typing import Any

import pytest
from tests.unit.ads.test_sync_service import FakeData

from flowmerce.modules.ads import metrics, service
from flowmerce.modules.ads.metrics import Totals

WEEK = Totals(
    spend=100.0,
    purchases=4,
    value=300.0,
    impressions=10_000,
    vimp=5_000,
    clicks=200,
    lpv=150,
    atc=30,
    v3=2_500,
    ic=10,
)


# ------------------------------------------------------------------ the rule
def test_every_figure_of_a_week() -> None:
    f = metrics.row_figures(WEEK)
    assert (f["spend"], f["value"], f["purchases"]) == (100.0, 300.0, 4)
    assert (f["roas"], f["cpa"], f["aov"]) == (3.0, 25.0, 75.0)
    assert (f["impressions"], f["cpm"], f["clicks"], f["ctr"], f["cpc"]) == (
        10_000,
        10.0,
        200,
        2.0,
        0.5,
    )
    assert (f["lpv"], f["atc"], f["ic"]) == (150, 30, 10)
    assert "lpv_rate" not in f  # page views can outnumber clicks on Meta
    assert (f["atc_rate"], f["ic_rate"], f["checkout_buy_rate"]) == (
        20.0,
        33.3,
        40.0,
    )
    assert f["cost_per_atc"] == 3.33 and f["hook_rate"] == 50.0


def test_nothing_spent_gives_dashes_not_a_crash() -> None:
    f = metrics.row_figures(Totals())
    assert (f["spend"], f["impressions"], f["clicks"], f["atc"]) == (0, 0, 0, 0)
    for key in ("roas", "cpa", "aov", "cpm", "ctr", "cpc", "atc_rate", "ic_rate"):
        assert f[key] is None, key
    assert f["checkout_buy_rate"] is None and f["cost_per_atc"] is None and f["hook_rate"] is None


def test_a_row_without_video_has_no_hook_rate() -> None:
    assert (
        metrics.row_figures(Totals(spend=10, impressions=1000, v3=0, vimp=0))["hook_rate"] is None
    )


def test_google_has_no_funnel_steps_but_keeps_its_clicks() -> None:
    f = metrics.figures_without_funnel(WEEK)
    assert all(f[k] is None for k in metrics.FUNNEL_FIGURES)
    assert f["clicks"] == 200 and f["ctr"] == 2.0 and f["roas"] == 3.0


def test_ads_add_up_field_by_field() -> None:
    two = metrics.add_up([WEEK, WEEK])
    assert two.spend == 200 and two.ic == 20 and two.vimp == 10_000 and two.purchases == 8
    assert metrics.add_up([]) == Totals()


# ------------------------------------------------------------------ on the Campaigns answer
def campaigns(compare: str | None = None) -> dict[str, dict[str, Any]]:
    rows = service.campaigns("ridhi", "meta", None, None, compare)["campaigns"]
    return {c["id"]: c for c in rows}


def test_a_campaign_carries_every_column_and_its_ctr(fake: FakeData) -> None:
    cbo = campaigns()["c_cbo"]
    for key in ("value", "aov", "impressions", "cpm", "clicks", "ctr", "cpc", "lpv", "atc", "ic"):
        assert key in cbo, key
    # Meta's CTR was always blank before 12 Dec 2026 although the clicks were saved.
    assert cbo["clicks"] > 0 and cbo["ctr"] == metrics.pct(cbo["clicks"], cbo["impressions"])


@pytest.mark.parametrize(
    "key", ["spend", "value", "purchases", "impressions", "clicks", "lpv", "atc"]
)
def test_the_ad_sets_add_up_to_their_campaign(fake: FakeData, key: str) -> None:
    for camp in campaigns().values():
        assert sum(g[key] for g in camp["groups"]) == pytest.approx(camp[key]), camp["id"]


def test_an_ad_set_has_the_same_figures_as_a_campaign(fake: FakeData) -> None:
    (group,) = campaigns()["c_abo"]["groups"]
    assert set(metrics.row_figures(Totals())) <= set(group)
    assert group["roas"] == metrics.ratio(group["value"], group["spend"])


def test_the_comparison_figures_come_only_with_a_comparison(fake: FakeData) -> None:
    with_prev = campaigns("previous")["c_cbo"]
    assert set(with_prev["prev"]) == set(metrics.row_figures(Totals()))
    assert with_prev["groups"][0]["prev"] is not None
    without = campaigns("none")["c_cbo"]
    assert without["prev"] is None and without["groups"][0]["prev"] is None

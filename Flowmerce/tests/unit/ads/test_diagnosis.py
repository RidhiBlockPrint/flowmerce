"""Root-cause diagnosis (modules/ads/diagnosis.py): step judging, the driver tree, money at stake
and every phase 1 rule. Pure functions: no database, no network."""

from __future__ import annotations

import pytest

from flowmerce.modules.ads import diagnosis as dx
from flowmerce.modules.ads.diagnosis import Entity, Funnel, StoreSide

# Ridhi Meta, 17-23 Oct 2026 (docs/plans/ads-module.md): spend $20,868, 415,775 impressions,
# 14,665 page views, 1,824 carts, 591 checkouts, 297 purchases, ROAS 1.67. Link clicks are not in
# the plan; 17,000 is a plausible figure (above the page views).
OCT = Funnel(
    spend=20868,
    value=20868 * 1.67,
    purchases=297,
    impressions=415775,
    link_clicks=17000,
    lpv=14665,
    atc=1824,
    ic=591,
)


def scaled(f: Funnel, k: float, **over: float) -> Funnel:
    """f with every figure times k (same rates), then the given fields replaced."""
    base = Funnel(**{n: getattr(f, n) * k for n in f.__dataclass_fields__})
    return Funnel(**{**base.__dict__, **over})


def codes(findings: list[dx.Finding]) -> list[str]:
    return [f.code for f in findings]


# ------------------------------------------------------------------ figures and statistics
def test_funnel_reads_saved_rows_and_adds_up() -> None:
    f = Funnel.of({"spend": "10", "impressions": 1000, "link_clicks": 30, "v3": 200}, video=True)
    assert f.spend == 10 and f.vimp == 1000 and f.v3 == 200
    assert (f + f).impressions == 2000 and (f - f - f).spend == 0  # never below zero
    assert Funnel.of(None) == Funnel()
    assert dx.total([f, f, f]).link_clicks == 90


def test_rates_and_missing_denominators() -> None:
    assert dx.rate(OCT, "checkout_rate") == pytest.approx(591 / 1824)
    assert dx.rate(Funnel(), "ctr") is None
    assert dx.cpm(OCT) == pytest.approx(50.19, abs=0.01)
    assert dx.aov(Funnel()) is None


def test_z_worse_two_samples_and_reference() -> None:
    assert dx.z_worse(50, 1000, 100, 1000) > 4  # 5% vs 10%: clearly worse
    assert dx.z_worse(100, 1000, 50, 1000) < 0  # better is negative
    assert abs(dx.z_worse(9, 100, 10, 100)) < 0.5  # small sample, small gap: no proof
    assert dx.z_worse(30, 1000, 0.06, None) > 3  # 3% vs a 6% reference line
    assert dx.z_worse(1, 0, 1, 1) == 0


# ------------------------------------------------------------------ judging a step
def test_step_needs_enough_data() -> None:
    j = dx.judge_step("checkout_rate", Funnel(atc=10, ic=1), None, None)
    assert j.state == "unknown" and j.source == "none"


def test_step_prefers_own_then_peer_then_reference() -> None:
    cur = Funnel(lpv=1000, atc=50)  # 5%
    own = Funnel(lpv=2000, atc=200)  # 10%
    peer = Funnel(lpv=5000, atc=600)
    assert dx.judge_step("atc_rate", cur, own, peer).source == "own"
    assert dx.judge_step("atc_rate", cur, Funnel(lpv=10, atc=1), peer).source == "peer"
    ref = dx.judge_step("atc_rate", Funnel(lpv=3000, atc=120), None, None)  # 4% vs the 6% line
    assert ref.source == "reference" and ref.baseline == 0.06 and ref.state == "red"


def test_step_red_amber_green() -> None:
    own = Funnel(lpv=2000, atc=200)  # 10%
    assert dx.judge_step("atc_rate", Funnel(lpv=1000, atc=50), own, None).state == "red"
    # 8.5% on 120 views: 15% worse, but not proven
    assert dx.judge_step("atc_rate", Funnel(lpv=120, atc=10.2), own, None).state == "amber"
    # 9.5%: only 5% worse, below the 10% minimum drop
    assert dx.judge_step("atc_rate", Funnel(lpv=5000, atc=475), own, None).state == "green"


def test_cpm_and_aov_judging() -> None:
    base = scaled(OCT, 1, spend=OCT.spend / 1.3)  # CPM was 30% lower
    assert dx.judge_cpm(OCT, base).state == "red"
    assert dx.judge_cpm(OCT, OCT).state == "green"
    assert dx.judge_cpm(OCT, None).state == "unknown"
    assert dx.judge_aov(OCT, scaled(OCT, 1, value=OCT.value * 1.2)).state == "red"


def test_health_strip_lists_every_step_in_order() -> None:
    keys = [j.key for j in dx.health(OCT, OCT)]
    assert keys == [
        "cpm",
        "hook",
        "ctr",
        "page_load",
        "atc_rate",
        "checkout_rate",
        "purchase_rate",
        "aov",
    ]
    assert dx.judged_dict(dx.health(OCT, OCT)[0])["state"] == "green"


# ------------------------------------------------------------------ driver tree
def test_roas_is_the_product_of_its_drivers() -> None:
    product = 1.0
    for key, _ in dx.DRIVERS:
        v = dx._factor(OCT, key)
        assert v is not None
        product *= v
    assert product == pytest.approx(OCT.roas)


def test_why_roas_moved_shares_add_up_and_name_the_cause() -> None:
    # Same week, but the base had 20% cheaper impressions and a 40% cart-to-checkout rate.
    base = scaled(
        OCT, 1, spend=OCT.spend * 0.8, ic=1824 * 0.40, purchases=297 * 0.40 / (591 / 1824)
    )
    base = scaled(base, 1, value=base.purchases * (OCT.value / OCT.purchases))
    out = dx.why_roas_moved(OCT, base)
    assert out is not None and out["change_pct"] < 0
    assert sum(d["share_pct"] for d in out["drivers"]) == pytest.approx(100, abs=0.5)
    top = {d["key"] for d in out["drivers"][:2]}
    assert top == {"cpm", "checkout_rate"}
    assert all(d["pushes"] in ("up", "down", "none") for d in out["drivers"])
    cpm = next(d for d in out["drivers"] if d["key"] == "cpm")
    assert cpm["change_pct"] == pytest.approx(25, abs=0.1)  # CPM up 25% ...
    assert cpm["effect_pct"] == pytest.approx(-20, abs=0.1)  # ... cuts ROAS by 20%


def test_a_small_roas_move_is_not_split_into_shares() -> None:
    """Ridhi, BFCM 2026: ROAS 1.83 -> 1.87 while CPM +52% and add to cart +51% cancelled out."""
    base = scaled(OCT, 1, spend=OCT.spend / 1.52, atc=OCT.atc / 1.51, ic=OCT.ic / 1.51)
    base = scaled(base, 1, purchases=base.ic * (OCT.purchases / OCT.ic))
    base = scaled(base, 1, value=base.purchases * (OCT.value / OCT.purchases))
    out = dx.why_roas_moved(OCT, base)
    assert out is not None and abs(out["change_pct"]) < 5 and out["split"] is False
    assert {d["key"] for d in out["drivers"][:2]} == {"atc_rate", "cpm"}
    assert all(d["share_pct"] is None for d in out["drivers"])


def test_why_roas_moved_needs_every_factor() -> None:
    same = dx.why_roas_moved(OCT, OCT)
    assert same is not None and same["split"] is False
    assert all(d["share_pct"] is None and d["pushes"] == "none" for d in same["drivers"])
    assert dx.why_roas_moved(OCT, scaled(OCT, 1, ic=0)) is None
    assert dx.why_roas_moved(Funnel(), OCT) is None


# ------------------------------------------------------------------ rules on one entity
def test_october_week_cart_to_checkout_leak_is_worth_about_8000() -> None:
    """The plan's worked example: against a normal of 40% cart-to-checkout the week loses ~$8k."""
    own = scaled(OCT, 4, ic=4 * 1824 * 0.40, purchases=4 * 1824 * 0.40 * (297 / 591))
    found = dx.diagnose(Entity("acct", "Ridhi Meta", "account", OCT, own), target_roas=2.2)
    f1 = [f for f in found if f.code == "F1"]
    assert len(f1) == 1 and f1[0].severity == "act" and f1[0].owner == "Website"
    assert f1[0].money_at_stake == pytest.approx(8180, rel=0.01)
    assert "Cart to checkout 32.4% vs 40.0%" in f1[0].evidence[0]


def test_landing_page_problem_when_clicks_are_fine_but_carts_are_not() -> None:
    """The owner's example: good click-through, low add to cart -> the landing page."""
    own = Funnel(
        impressions=100000,
        link_clicks=3000,
        lpv=2700,
        atc=300,
        ic=120,
        purchases=60,
        value=6000,
        spend=3000,
    )
    cur = Funnel(
        impressions=100000,
        link_clicks=3000,
        lpv=2700,
        atc=150,
        ic=60,
        purchases=30,
        value=3000,
        spend=3000,
    )
    found = dx.diagnose(Entity("ad1", "CR291 | Real product", "ad", cur, own))
    assert codes(found) == ["E1"]
    assert found[0].money_at_stake == pytest.approx(3000)
    assert found[0].step == "page" and found[0].severity == "act"


def test_product_line_cart_problem_is_e2() -> None:
    peer = Funnel(lpv=10000, atc=1000)
    cur = Funnel(lpv=1000, atc=40, value=2000, purchases=20)
    found = dx.diagnose(Entity("quilt", "Quilt", "line", cur, None, peer))
    assert "E2" in codes(found)


def test_clickbait_replaces_the_landing_page_finding() -> None:
    own = Funnel(impressions=50000, link_clicks=500, lpv=450, atc=45, value=900, purchases=9)
    cur = Funnel(impressions=50000, link_clicks=1000, lpv=900, atc=30, value=600, purchases=6)
    c = codes(dx.diagnose(Entity("ad2", "Bait", "ad", cur, own)))
    assert "C5" in c and "E1" not in c


def test_hook_and_click_on_a_new_video_use_the_reference() -> None:
    cur = Funnel(impressions=5000, vimp=5000, v3=500, link_clicks=20, value=100, purchases=1)
    found = dx.diagnose(Entity("ad3", "New video", "ad", cur, is_video=True, days_live=3))
    c = codes(found)
    assert "C1" in c and "C3" in c
    hook = next(f for f in found if f.code == "C1")
    assert hook.money_at_stake is None and hook.severity == "watch"  # hook has no money of its own


def test_hook_is_ignored_on_image_ads() -> None:
    cur = Funnel(impressions=5000, vimp=5000, v3=0, link_clicks=200)
    assert "C1" not in codes(dx.diagnose(Entity("img", "Image", "ad", cur)))


def test_fatigue_on_an_old_ad_whose_ctr_fell_against_its_own_past() -> None:
    own = Funnel(impressions=100000, link_clicks=3000, value=5000, purchases=50)
    cur = Funnel(impressions=50000, link_clicks=900, value=2000, purchases=20)
    old = codes(dx.diagnose(Entity("ad4", "Old", "ad", cur, own, days_live=30)))
    young = codes(dx.diagnose(Entity("ad4", "Young", "ad", cur, own, days_live=5)))
    assert "C4" in old and "C3" not in old
    assert "C3" in young and "C4" not in young


def test_slow_page_d1_and_checkout_completion_f2() -> None:
    own = Funnel(link_clicks=5000, lpv=4500, atc=450, ic=200, purchases=100, value=10000)
    cur = Funnel(link_clicks=5000, lpv=2500, atc=250, ic=110, purchases=30, value=3000)
    c = codes(dx.diagnose(Entity("c1", "Campaign", "campaign", cur, own)))
    assert "D1" in c and "F2" in c


def test_broken_events_stop_the_page_and_checkout_rules() -> None:
    own = Funnel(link_clicks=5000, lpv=4500, atc=450, ic=200, purchases=100, value=10000)
    cur = Funnel(link_clicks=1000, lpv=3000, atc=100, ic=40, purchases=60, value=6000)
    found = dx.diagnose(Entity("c2", "Odd", "campaign", cur, own))
    c = codes(found)
    assert c[0] == "A3"
    assert not {"D1", "E1", "F1", "F2"} & set(c)
    assert len(found[0].evidence) == 2


def test_cpm_rise_acts_only_below_target_roas() -> None:
    own = scaled(OCT, 2, spend=OCT.spend * 2 / 1.3)
    below = [f for f in dx.diagnose(Entity("a", "A", "account", OCT, own), 2.2) if f.code == "B1"]
    above = [f for f in dx.diagnose(Entity("a", "A", "account", OCT, own), 1.2) if f.code == "B1"]
    assert below[0].severity == "act" and above[0].severity == "watch"
    assert below[0].money_at_stake == pytest.approx(OCT.value * 0.3, rel=0.01)


def test_smaller_orders_f3_only_when_conversion_is_fine() -> None:
    own = scaled(OCT, 2, value=OCT.value * 2 * 1.25)
    found = [f for f in dx.diagnose(Entity("a", "A", "account", OCT, own), 2.2) if f.code == "F3"]
    assert len(found) == 1
    assert found[0].money_at_stake == pytest.approx(OCT.value * 0.25)


def test_small_money_is_watch_not_act() -> None:
    own = Funnel(lpv=2000, atc=200)
    cur = Funnel(lpv=1000, atc=50, value=50, purchases=1)
    f = next(x for x in dx.diagnose(Entity("x", "X", "ad", cur, own)) if x.code == "E1")
    assert f.severity == "watch" and f.money_at_stake == 50


def test_money_is_capped_when_a_rate_is_near_zero() -> None:
    own = Funnel(lpv=8000, atc=1000, ic=500, value=10000, purchases=100)
    cur = Funnel(lpv=8000, atc=1000, ic=0, value=1000, purchases=0)
    f = next(x for x in dx.diagnose(Entity("x", "X", "ad", cur, own)) if x.code == "F1")
    assert f.money_at_stake == pytest.approx(1000 * (dx.SETTINGS["money_cap"] - 1))


def test_healthy_entity_has_no_findings() -> None:
    assert dx.diagnose(Entity("a", "A", "account", OCT, scaled(OCT, 3)), 1.5) == []


# ------------------------------------------------------------------ rules across entities
def ad(i: int, spend: float, value: float, purchases: float) -> Entity:
    return Entity(f"ad{i}", f"Ad {i}", "ad", Funnel(spend=spend, value=value, purchases=purchases))


def test_cbo_concentration_b4() -> None:
    camp = Entity("c", "Scale CBO", "campaign", Funnel(), campaign_type="cbo")
    ads = [ad(1, 800, 800, 8), ad(2, 100, 300, 3), ad(3, 100, 300, 3)]
    f = dx.cbo_concentration(camp, ads)
    assert f is not None and f.code == "B4"
    assert f.money_at_stake == pytest.approx(800 * (3.0 - 1.0))
    assert "80%" in f.evidence[0]
    assert (
        dx.cbo_concentration(Entity("c", "ABO", "campaign", Funnel(), campaign_type="abo"), ads)
        is None
    )
    even = [ad(1, 400, 1200, 8), ad(2, 300, 900, 3), ad(3, 300, 900, 3)]
    assert dx.cbo_concentration(camp, even) is None


def test_sitewide_cart_drop_e3() -> None:
    before = [Funnel(lpv=500, atc=50, value=1000, purchases=10) for _ in range(4)]
    recent = [Funnel(lpv=400, atc=16, value=400, purchases=4) for _ in range(3)]
    recent.append(Funnel(lpv=400, atc=44, value=800, purchases=8))  # one ad held up
    f = dx.sitewide_drop(recent, before)
    assert f is not None and f.code == "E3" and "3 of 4 ads" in f.evidence[0]
    assert dx.sitewide_drop(before, before) is None
    assert dx.sitewide_drop(recent[:2], before[:2]) is None  # too few ads to call it site-wide


def test_tracking_check_a1_and_a2() -> None:
    base_meta = Funnel(purchases=280, value=30000)
    store_base = StoreSide(orders=400, sales=45000, days=7)
    # Meta sees 150 purchases, the store still has 390 orders.
    found = dx.tracking_check(
        Funnel(purchases=150, value=16000),
        base_meta,
        StoreSide(orders=390, sales=44000, days=7),
        store_base,
    )
    assert codes(found) == ["A1", "A2"]
    assert all(f.severity == "watch" and f.step == "tracking" for f in found)
    # Store orders fell just as much: a real drop, not tracking.
    assert (
        dx.tracking_check(
            Funnel(purchases=150, value=16000),
            base_meta,
            StoreSide(orders=210, sales=24000, days=7),
            store_base,
        )
        == []
    )
    # Too few orders to judge.
    assert dx.tracking_check(Funnel(), base_meta, StoreSide(10, 100, 7), store_base) == []


def test_account_wide_causes_are_not_repeated_on_campaigns_and_ads() -> None:
    s = dx.SETTINGS
    acct = Entity("account", "Whole account", "account", Funnel())
    camp = Entity("c", "C", "campaign", Funnel())
    found = [
        dx._make("B1", acct, 900, [], s),
        dx._make("B1", camp, 400, [], s),
        dx._make("E1", camp, 300, [], s),
        dx._make("F3", camp, 200, [], s),
    ]
    assert [(f.code, f.level) for f in dx.drop_repeats(found)] == [
        ("B1", "account"),
        ("E1", "campaign"),
        ("F3", "campaign"),
    ]


def test_rank_puts_tracking_then_act_then_money() -> None:
    e = Entity("x", "X", "ad", Funnel())
    s = dx.SETTINGS
    small = dx._make("E1", e, 150, [], s)
    big = dx._make("F1", e, 900, [], s)
    watch = dx._make("C3", e, 5000, [], s, proven=False)
    track = dx._make("A1", e, None, [], s, proven=False)
    assert [f.code for f in dx.rank([small, watch, big, track])] == ["A1", "F1", "E1", "C3"]
    d = big.as_dict()
    assert d["entity"]["level"] == "ad" and d["actions"] and d["severity"] == "act"


def test_every_rule_has_actions_and_an_owner() -> None:
    for code, r in dx.RULES.items():
        assert r.code == code and r.actions and r.owner and r.cause
    assert set(dx.STEP_RULE.values()) <= set(dx.RULES)
    assert set(dx.REFERENCE) == set(dx.STEP) | {"hold"}


# --- fewer false alarms and early findings (owner, 18 Dec 2026) -----------------------------------
def test_proof_is_shared_over_the_six_funnel_steps() -> None:
    assert dx.STEPS_TESTED == len(dx.STEPS)
    assert dx.SETTINGS["z"] == pytest.approx(2.394, abs=0.001)


def cart_rate_now(carts: int) -> dx.Judged:
    return dx.judge_step("atc_rate", Funnel(lpv=2000, atc=carts), OCT, None)


def test_a_drop_one_test_alone_would_call_proven_is_now_only_worse() -> None:
    j = cart_rate_now(218)  # 10.9% against 12.4%: z about 2.0
    assert 1.645 < j.z < dx.SETTINGS["z"] and j.state == "amber"


def test_a_clear_drop_is_still_proven() -> None:
    assert cart_rate_now(150).state == "red"  # 7.5% against 12.4%


@pytest.mark.parametrize(
    ("step", "days_ago", "early"),
    [("checkout", 3, True), ("checkout", 6, True), ("checkout", 7, False), ("page", 3, False)],
)
def test_a_purchase_finding_on_days_meta_is_still_filling_is_early(
    step: str, days_ago: int, early: bool
) -> None:
    from datetime import date, timedelta

    today = date(2026, 12, 18)
    assert dx.is_early(step, today - timedelta(days=days_ago), today) is early

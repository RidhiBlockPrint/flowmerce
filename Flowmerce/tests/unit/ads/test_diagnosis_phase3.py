"""Diagnosis phase 3 (docs/plans/ads-root-cause.md): the daily 7-day snapshot from Meta (reach,
frequency, ThruPlays, rankings, learning status), how the sync saves it, the rules that use it (B2,
B3, C2, fuller C4) and the page's answer. No network: Meta is an httpx.MockTransport and the data
is the in-memory fake of test_sync_service.py."""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from tests.unit.ads.test_meta import ACC
from tests.unit.ads.test_sync_service import TODAY, FakeData

from flowmerce.modules.ads import data, service, sync
from flowmerce.modules.ads import diagnosis as dx
from flowmerce.modules.ads.diagnosis import Delivery, Entity, Funnel
from flowmerce.modules.ads.meta import MetaClient, MetaError, snapshot_row
from flowmerce.modules.shipping.supabase import SupabaseError

S = dx.SETTINGS


# ------------------------------------------------------------------ Meta
def test_snapshot_row_reads_reach_frequency_thruplays_and_rankings() -> None:
    r = snapshot_row(
        "ad",
        "ad_id",
        {
            "ad_id": "9",
            "impressions": "18999",
            "reach": "11613",
            "frequency": "1.636011",
            "spend": "120.5",
            "inline_link_clicks": "400",
            "actions": [{"action_type": "video_view", "value": "5000"}],
            "video_thruplay_watched_actions": [{"action_type": "video_view", "value": "900"}],
            "quality_ranking": "BELOW_AVERAGE_35",
            "engagement_rate_ranking": "UNKNOWN",
        },
    )
    assert r["external_id"] == "9" and r["reach"] == 11613 and r["frequency"] == 1.636
    assert r["video_3s"] == 5000 and r["thruplays"] == 900 and r["link_clicks"] == 400
    assert r["quality_ranking"] == "BELOW_AVERAGE_35" and r["engagement_ranking"] is None
    # no frequency from Meta: impressions / reach
    assert (
        snapshot_row("ad", "ad_id", {"ad_id": "1", "impressions": "30", "reach": "10"})["frequency"]
        == 3.0
    )


def test_snapshot_reads_three_levels_and_learning_status_with_gets_only() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        q = request.url.params
        if request.url.path.endswith("/adsets"):
            assert json.loads(q["effective_status"]) == ["ACTIVE"]
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"id": "s1", "learning_stage_info": {"status": "FAIL"}},
                        {"id": "s2", "learning_stage_info": {"status": "LEARNING"}},
                    ]
                },
            )
        level = q["level"]
        assert json.loads(q["time_range"]) == {"since": "2026-11-20", "until": "2026-11-26"}
        rows = {
            "account": [{"account_id": "123", "impressions": "1000", "reach": "300"}],
            "adset": [{"adset_id": "s1", "impressions": "600", "reach": "200", "spend": "80"}],
            "ad": [{"ad_id": "a1", "impressions": "600", "reach": "250"}],
        }[level]
        if level == "ad":
            assert "quality_ranking" in q["fields"]
        return httpx.Response(200, json={"data": rows})

    m = MetaClient(ACC, transport=httpx.MockTransport(handler))
    out = m.snapshot(date(2026, 11, 20), date(2026, 11, 26))
    by = {(r["level"], r["external_id"]): r for r in out}
    assert set(by) == {("account", "123"), ("ad_set", "s1"), ("ad_set", "s2"), ("ad", "a1")}
    assert by[("ad_set", "s1")]["learning_status"] == "FAIL" and by[("ad_set", "s1")]["spend"] == 80
    # active but no delivery in the window: still listed with its learning status
    assert (
        by[("ad_set", "s2")]["learning_status"] == "LEARNING"
        and by[("ad_set", "s2")]["impressions"] == 0
    )


# ------------------------------------------------------------------ sync: once a day, never fatal
class FakeMeta:
    def __init__(self, fail: MetaError | None = None) -> None:
        self.calls: list[tuple[date, date]] = []
        self.fail = fail

    def snapshot(self, since: date, until: date) -> list[dict[str, Any]]:
        self.calls.append((since, until))
        if self.fail:
            raise self.fail
        return [{"level": "account", "external_id": "123"}]


def test_sync_reads_the_settled_7_days_once_a_day(monkeypatch: pytest.MonkeyPatch) -> None:
    saved: dict[date, list[dict[str, Any]]] = {}
    monkeypatch.setattr(data, "snapshot_saved", lambda key, end, c=None: end in saved)
    monkeypatch.setattr(
        data,
        "save_snapshot",
        lambda key, a, b, rows, c=None: saved.setdefault(b, rows) and len(rows),
    )
    m = FakeMeta()
    today = date(2026, 12, 2)
    assert sync.snapshot("meta:ridhi", m, today, None) == 1  # type: ignore[arg-type]
    assert m.calls == [(date(2026, 11, 23), date(2026, 11, 29))]  # 7 days ending 3 days ago
    assert sync.snapshot("meta:ridhi", m, today, None) == 0  # type: ignore[arg-type]
    assert len(m.calls) == 1  # not read again the same day


def test_a_snapshot_problem_never_fails_the_sync(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(data, "snapshot_saved", lambda key, end, c=None: False)
    m = FakeMeta(MetaError("rate_limited", "Meta's request limit"))
    assert sync.snapshot("meta:ridhi", m, date(2026, 12, 2), None) == 0  # type: ignore[arg-type]

    def missing(key: str, end: date, c: Any = None) -> bool:
        raise SupabaseError("schema_missing", "no table")

    monkeypatch.setattr(data, "snapshot_saved", missing)
    assert sync.snapshot("meta:ridhi", FakeMeta(), date(2026, 12, 2), None) == 0  # type: ignore[arg-type]


# ------------------------------------------------------------------ rules
def test_delivery_from_a_saved_row_in_dollars() -> None:
    d = Delivery.of(
        {
            "impressions": 1000,
            "reach": 400,
            "frequency": "2.5",
            "spend": 880,
            "learning_status": "FAIL",
        },
        rate=88,
    )
    assert d is not None and d.spend == 10 and d.frequency == 2.5 and d.cpm == 10
    assert Delivery.of(None) is None


def test_saturation_b2_acts_when_costs_or_clicks_show_it() -> None:
    now = Delivery(impressions=280000, reach=80000, frequency=3.5, spend=26000, link_clicks=11000)
    calm = Delivery(impressions=280000, reach=95000, frequency=2.9, spend=17000, link_clicks=10000)
    e = Entity("account", "Whole account", "account", Funnel(), delivery=now, delivery_base=calm)
    f = dx.saturation(e)
    assert f is not None and f.code == "B2" and f.severity == "act" and f.money_at_stake is None
    assert "Frequency 3.5" in f.evidence[0] and "2.9" in f.evidence[1] and "CPM" in f.evidence[2]
    same_cost = Entity("account", "A", "account", Funnel(), delivery=now, delivery_base=now)
    assert dx.saturation(same_cost).severity == "watch"  # type: ignore[union-attr]
    retarget = Entity(
        "ad_set:s", "RT", "ad_set", Funnel(), campaign_type="retargeting", delivery=now
    )
    assert dx.saturation(retarget) is None  # 3.5 is fine for retargeting (limit 6)
    assert dx.saturation(Entity("a", "Ad", "ad", Funnel(), delivery=now)) is None


def test_learning_limited_b3_counts_spend_share() -> None:
    acct = Entity("account", "Whole account", "account", Funnel())
    sets = [
        ("Quilt test", Delivery(spend=900, learning="FAIL")),
        ("Runner test", Delivery(spend=300, learning="FAIL")),
        ("Tiny", Delivery(spend=10, learning="FAIL")),
        ("Scale", Delivery(spend=2000, learning="SUCCESS")),
        ("New", Delivery(spend=400, learning="LEARNING")),
    ]
    f = dx.learning_limited(acct, sets)
    assert f is not None and f.code == "B3" and f.severity == "act"
    assert f.evidence[0].startswith(
        "3 of 5 active ad sets are learning limited; the 2 with $50+ spend took $1,200"
    )
    assert "Quilt test ($900)" in f.evidence[1]
    small = [
        ("A", Delivery(spend=60, learning="FAIL")),
        ("B", Delivery(spend=5000, learning="SUCCESS")),
    ]
    assert dx.learning_limited(acct, small).severity == "watch"  # type: ignore[union-attr]
    assert dx.learning_limited(acct, [("B", Delivery(spend=5000, learning="SUCCESS"))]) is None


def test_hold_rate_c2_on_videos() -> None:
    weak = Delivery(video_3s=4000, thruplays=300)  # 7.5% vs the 15% reference line
    f = dx.hold_rate(Entity("v", "Video", "ad", Funnel(), is_video=True, delivery=weak))
    assert f is not None and f.code == "C2" and f.severity == "watch" and "7.5%" in f.evidence[0]
    held = Delivery(video_3s=4000, thruplays=1000)
    assert dx.hold_rate(Entity("v", "V", "ad", Funnel(), is_video=True, delivery=held)) is None
    assert dx.hold_rate(Entity("i", "Image", "ad", Funnel(), delivery=weak)) is None
    # against its own week before
    before = Delivery(video_3s=4000, thruplays=1200)
    dropped = Delivery(video_3s=4000, thruplays=700)
    f = dx.hold_rate(
        Entity("v", "V", "ad", Funnel(), is_video=True, delivery=dropped, delivery_base=before)
    )
    assert f is not None and "the week before" in f.evidence[0]


def test_a_young_ad_seen_often_is_tired_and_rankings_are_added() -> None:
    own = Funnel(impressions=100000, link_clicks=3000, value=5000, purchases=50)
    cur = Funnel(impressions=50000, link_clicks=900, value=2000, purchases=20)
    seen = Delivery(frequency=2.8, engagement="BELOW_AVERAGE_20")
    e = Entity(
        "ad",
        "Young",
        "ad",
        cur,
        own,
        days_live=6,
        delivery=seen,
        delivery_base=Delivery(frequency=1.6),
    )
    f = next(x for x in dx.diagnose(e) if x.code == "C4")
    assert any("Seen 2.8 times per person in 7 days, 1.6 the week before." in x for x in f.evidence)
    assert any("engagement rate below average (bottom 20%)" in x for x in f.evidence)
    rare = replace_delivery(e, Delivery(frequency=1.2, engagement="ABOVE_AVERAGE"))
    found = dx.diagnose(rare)
    c3 = next(x for x in found if x.code == "C3")
    assert not any("Seen" in x or "Meta ranks" in x for x in c3.evidence)  # nothing worth saying


def replace_delivery(e: Entity, d: Delivery) -> Entity:
    from dataclasses import replace

    return replace(e, delivery=d, delivery_base=None)


def test_act_unpriced_needs_proof() -> None:
    e = Entity("account", "A", "account", Funnel())
    assert dx._make("B2", e, None, [], S, proven=True, act_unpriced=True).severity == "act"
    assert dx._make("B2", e, None, [], S, proven=False, act_unpriced=True).severity == "watch"
    assert dx._make("C1", e, None, [], S).severity == "watch"


# ------------------------------------------------------------------ the page
def snapshot_rows(end: date, freq: float, fail_spend: float) -> list[dict[str, Any]]:
    w = {"window_from": (end - timedelta(days=6)).isoformat(), "window_to": end.isoformat()}
    return [
        {
            **w,
            "level": "account",
            "external_id": "123",
            "impressions": 300000,
            "reach": 300000 / freq,
            "frequency": freq,
            "spend": 2000 * 88 * freq,
            "link_clicks": 9000,
        },
        {
            **w,
            "level": "ad_set",
            "external_id": "s1",
            "impressions": 1000,
            "reach": 200,
            "frequency": 5.0,
            "spend": fail_spend * 88,
            "learning_status": "FAIL",
        },
        {
            **w,
            "level": "ad_set",
            "external_id": "s2",
            "impressions": 1000,
            "reach": 900,
            "frequency": 1.1,
            "spend": 500 * 88,
            "learning_status": "SUCCESS",
        },
    ]


def test_page_uses_the_snapshot(fake: FakeData, monkeypatch: pytest.MonkeyPatch) -> None:
    end = TODAY - timedelta(days=3)
    rows = snapshot_rows(end, 3.6, 400) + snapshot_rows(end - timedelta(days=7), 2.4, 400)
    monkeypatch.setattr(
        data,
        "snapshots",
        lambda key, ends, c=None: [
            r for r in rows if r["window_to"] in {e.isoformat() for e in ends}
        ],
    )
    monkeypatch.setattr(service, "_rate_now", lambda c: 88.0)
    d = service.diagnosis("ridhi")
    assert d["delivery"]["frequency"] == 3.6 and d["delivery"]["frequency_base"] == 2.4
    assert d["delivery"]["learning_limited"] == 1 and d["delivery"]["ad_sets"] == 2
    codes = {(f["code"], f["entity"]["level"]) for f in d["findings"]}
    assert ("B2", "account") in codes and ("B3", "account") in codes
    assert ("B2", "ad_set") in codes  # s1: frequency 5 on $400
    b2 = next(f for f in d["findings"] if f["code"] == "B2" and f["entity"]["level"] == "account")
    assert b2["severity"] == "act"  # CPM rose with the frequency
    assert any("last 7 days" in n for n in d["notes"])


def test_page_without_the_snapshot_table_says_what_to_run(
    fake: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(key: str, ends: list[date], c: Any = None) -> list[dict[str, Any]]:
        raise SupabaseError("schema_missing", "no table")

    monkeypatch.setattr(data, "snapshots", missing)
    d = service.diagnosis("ridhi")
    assert d["delivery"] is None and any("ads_snapshot.sql" in n for n in d["notes"])
    assert not [f for f in d["findings"] if f["code"] in ("B2", "B3", "C2")]

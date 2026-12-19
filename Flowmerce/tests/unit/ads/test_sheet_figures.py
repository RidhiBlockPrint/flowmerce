"""The media buyer's sheet figures on the work lists (owner, 10 Dec 2026): hook rate (watched 25% ÷
impressions), hold rate (ThruPlays ÷ impressions), which ads have video figures, a funnel's drops
with what one person at each step cost, ThruPlays from Meta's daily read, and hooks tested."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from flowmerce.modules.ads import metrics, service
from flowmerce.modules.ads.meta import INSIGHT_FIELDS, daily_row
from flowmerce.modules.ads.metrics import Totals
from flowmerce.modules.creative.insights import hooks_tested


# ------------------------------------------------------------------ hook and hold rate
@pytest.mark.parametrize(
    ("watched_25", "impressions", "rate"),
    [
        (250, 1000, 25.0),
        (0, 1000, 0.0),  # a video nobody watched to 25%: 0%, not "unknown"
        (250, 0, None),  # no impressions: nothing to divide by
        (None, 0, None),
        (1, 3, 33.3),
    ],
)
def test_hook_rate_is_watched_25_of_impressions(
    watched_25: float | None, impressions: float, rate: float | None
) -> None:
    assert metrics.hook_rate(watched_25, impressions) == rate


@pytest.mark.parametrize(
    ("thruplays", "impressions", "rate"),
    [
        (120, 1000, 12.0),
        (0, 1000, 0.0),
        (120, 0, None),
        (None, 1000, None),  # ThruPlays not read for these days: never a guess
    ],
)
def test_hold_rate_is_thruplays_of_impressions(
    thruplays: float | None, impressions: float, rate: float | None
) -> None:
    assert metrics.hold_rate(thruplays, impressions) == rate


@pytest.mark.parametrize(
    ("fmt", "watched_25", "video"),
    [
        ("video", 0, True),
        ("image", 40, True),  # a carousel of several videos: Meta files it as an image
        ("image", 0, False),  # an image ad: no video figures at all, even when Meta counts plays
        (None, None, False),
    ],
)
def test_an_ad_with_video_figures_counts_as_video(
    fmt: str | None, watched_25: float | None, video: bool
) -> None:
    assert metrics.has_video(fmt, watched_25) is video


def test_hold_rate_counts_only_days_that_carry_thruplays() -> None:
    """10 days of impressions, ThruPlays only on the 3 newest: the base is those 3 days."""
    assert service._hold_rate({"thruplays": 30, "tp_impressions": 300, "impressions": 1000}) == 10.0
    assert service._hold_rate({"impressions": 1000}) is None  # before the SQL file: no column
    assert service._hold_rate({"thruplays": None, "tp_impressions": None}) is None


# ------------------------------------------------------------------ funnel
SUMS = {"impressions": 10000, "link_clicks": 200, "lpv": 150, "atc": 15, "ic": 6, "purchases": 3}


def test_each_step_has_its_people_kept_lost_and_cost_each() -> None:
    steps = {s["key"]: s for s in metrics.funnel_drops(SUMS, 300.0)}
    assert [s["key"] for s in metrics.funnel_drops(SUMS, 300.0)] == [
        "impressions", "link_clicks", "lpv", "atc", "ic", "purchases"
    ]
    assert steps["impressions"] | {} == {
        "key": "impressions",
        "label": "Impressions",
        "people": 10000.0,
        "kept_pct": None,  # the first step has no step before it
        "lost_pct": None,
        "cost_each": 0.03,
    }
    assert (steps["lpv"]["kept_pct"], steps["lpv"]["lost_pct"]) == (75.0, 25.0)
    assert steps["atc"]["cost_each"] == 20.0  # $300 ÷ 15 people
    assert steps["purchases"]["cost_each"] == 100.0


def test_a_funnel_nobody_entered_has_no_shares_and_no_costs() -> None:
    steps = metrics.funnel_drops({}, 0.0)
    assert all(s["people"] == 0 for s in steps)
    assert all(s["kept_pct"] is None and s["cost_each"] is None for s in steps)


def test_a_step_nobody_reached_costs_nothing_and_the_next_has_no_share() -> None:
    steps = {s["key"]: s for s in metrics.funnel_drops(SUMS | {"ic": 0, "purchases": 0}, 300.0)}
    assert steps["ic"]["kept_pct"] == 0.0 and steps["ic"]["lost_pct"] == 100.0
    assert steps["ic"]["cost_each"] is None
    assert steps["purchases"]["kept_pct"] is None


def test_the_account_funnel_and_a_group_funnel_use_the_same_steps() -> None:
    assert service.FUNNEL_META == list(metrics.FUNNEL_STEPS)


# ------------------------------------------------------------------ a group's funnel
def _window(**v: float) -> dict[str, Any]:
    return {"cur": {"spend": 0, "impressions": 0, "lpv": 0, "atc": 0, "ic": 0, "purchases": 0} | v}


@pytest.fixture
def fake_ads(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = service.Ctx(
        brand="ridhi",
        platform="meta",
        key="meta:ridhi",
        account={},
        today=date(2026, 12, 10),
        frm=date(2026, 12, 3),
        to=date(2026, 12, 9),
        cmp="previous",
        rules={},
    )
    monkeypatch.setattr(service, "context", lambda brand, platform="all": ctx)
    monkeypatch.setattr(service.data, "answer", lambda key, fn: fn())
    monkeypatch.setattr(
        service.data,
        "structure",
        lambda key: {
            "ads": [
                {"id": "1", "ad_set_id": "S"},
                {"id": "2", "ad_set_id": "S"},
                {"id": "3", "ad_set_id": "T"},
            ]
        },
    )
    windows = {
        "1": _window(spend=60, impressions=3000, link_clicks=60, clicks=50, lpv=40, atc=4),
        "2": _window(spend=40, impressions=2000, link_clicks=40, clicks=30, lpv=30, atc=1),
        "3": _window(spend=999, impressions=9, link_clicks=9, clicks=9, lpv=9, atc=9),
    }
    monkeypatch.setattr(service, "_windows", lambda c: windows)


@pytest.mark.usefixtures("fake_ads")
def test_an_ad_set_s_funnel_adds_up_only_its_own_ads() -> None:
    out = service.group_funnel.__wrapped__("ridhi", 7, "S")
    steps = {s["key"]: s for s in out["steps"]}
    assert (out["ads"], out["spend"], out["note"]) == (2, 100.0, None)
    assert (out["from"], out["to"]) == ("2026-12-03", "2026-12-09")
    assert steps["link_clicks"]["people"] == 100 and steps["atc"]["cost_each"] == 20.0


@pytest.mark.usefixtures("fake_ads")
def test_thirty_days_reach_back_thirty_days() -> None:
    out = service.group_funnel.__wrapped__("ridhi", 30, ads=("1",))
    assert (out["from"], out["to"], out["ads"]) == ("2026-11-10", "2026-12-09", 1)


@pytest.mark.parametrize(
    ("days", "ad_set", "ads"),
    [(14, "S", ()), (7, None, ()), (7, None, tuple(map(str, range(301))))],
)
def test_a_funnel_asked_wrongly_is_refused(
    days: int, ad_set: str | None, ads: tuple[str, ...]
) -> None:
    with pytest.raises(service.InputError):
        service.group_funnel.__wrapped__("ridhi", days, ad_set, ads)


def test_before_the_sql_file_the_clicks_are_outbound_and_said_so(
    fake_ads: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = {"1": {"cur": {"spend": 10, "impressions": 100, "clicks": 7}}}
    monkeypatch.setattr(service, "_windows", lambda c: old)
    out = service.group_funnel.__wrapped__("ridhi", 7, ads=("1",))
    assert out["steps"][1]["people"] == 7 and out["note"] == service.OUTBOUND_NOTE


# ------------------------------------------------------------------ Meta's daily read
def test_thruplays_come_with_the_same_daily_read() -> None:
    assert "video_thruplay_watched_actions" in INSIGHT_FIELDS.split(",")  # no new request
    row = daily_row(
        {
            "ad_id": "1",
            "date_start": "2026-12-09",
            "video_thruplay_watched_actions": [{"action_type": "video_view", "value": "42"}],
        }
    )
    assert row["thruplays"] == 42
    assert daily_row({"ad_id": "1", "date_start": "2026-12-09"})["thruplays"] == 0


# ------------------------------------------------------------------ hooks tested
def test_hooks_tested_counts_different_openings_once() -> None:
    assert hooks_tested(["soft as", "soft as", "made in jaipur", "", "gift"]) == 3
    assert hooks_tested([]) == 0


def _row(code: str, opening: str, spent: float = 50.0) -> dict[str, Any]:
    return {"code": code, "name": code, "opening": opening, "_life": Totals(spend=spent)}


def test_the_funnel_steps_have_ads_managers_names() -> None:
    """Home's Ad funnel reads as Ads Manager does (owner, 19 Dec 2026)."""
    steps = metrics.funnel_drops({"impressions": 1000.0, "link_clicks": 50.0}, 10.0)
    assert [s["label"] for s in steps] == [
        "Impressions",
        "Link clicks",
        "Landing page views",
        "Adds to cart",
        "Checkouts initiated",
        "Purchases",
    ]

"""The Overview's Meta against Google table (owner, 17 Dec 2026): the delivery figures each platform
row carries, the total row, and the "What it means" lines (metrics.platform_lines). Uses the
in-memory fake of test_sync_service.py; no network, no real keys."""

from __future__ import annotations

from typing import Any

import pytest
from tests.unit.ads.test_google import gfake  # noqa: F401 - the fixture with Google set up
from tests.unit.ads.test_sync_service import FakeData

from flowmerce.modules.ads import service
from flowmerce.modules.ads.metrics import WATCH_CHANGE_PCT, platform_lines


def platform(name: str, **figures: Any) -> dict[str, Any]:
    """One platform row as the Overview sends it, with a healthy previous period by default."""
    row = {
        "platform": name,
        "spend": 1000.0,
        "purchases": 50,
        "roas": 2.0,
        "cpa": 20.0,
        "prev_roas": 2.0,
        "prev_cpa": 20.0,
        "share_of_spend": 50.0,
    }
    return {**row, **figures}


# ------------------------------------------------------------------ the lines
def test_the_higher_return_is_named_with_its_share_of_spend() -> None:
    lines = platform_lines(
        [
            platform("meta", roas=2.84, share_of_spend=81.0),
            platform("google", roas=3.65, share_of_spend=19.0),
        ]
    )
    assert lines[0] == "Google returns more per $1 (3.65 against 2.84) on 19% of the spend."


def test_equal_returns_say_so() -> None:
    assert (
        platform_lines([platform("meta"), platform("google")])[0]
        == "Both return the same per $1 (2.00)."
    )


def test_most_purchases_with_how_its_cost_moved() -> None:
    lines = platform_lines(
        [
            platform("meta", purchases=912, cpa=20.0, prev_cpa=21.5),
            platform("google", purchases=228),
        ]
    )
    assert lines[1] == "Meta brings 80% of purchases; its cost per purchase fell 7%."


def test_without_a_previous_period_the_cost_itself_is_given_and_nothing_is_watched() -> None:
    rows = [
        platform("meta", purchases=90, cpa=18.5, prev_cpa=None, prev_roas=None),
        platform("google", purchases=10, prev_cpa=None, prev_roas=None),
    ]
    lines = platform_lines(rows)
    assert lines[1] == "Meta brings 90% of purchases, at $18.50 each."
    assert len(lines) == 2


def test_no_purchases_anywhere() -> None:
    rows = [platform("meta", purchases=0, cpa=None), platform("google", purchases=0, cpa=None)]
    assert platform_lines(rows)[1] == "No platform claims a purchase in these days."


def test_a_cost_rise_of_exactly_the_limit_is_watched() -> None:
    assert WATCH_CHANGE_PCT == 10.0
    lines = platform_lines([platform("meta"), platform("google", cpa=22.0, prev_cpa=20.0)])
    assert lines[2] == "Watch Google: its cost per purchase rose 10%."


def test_a_move_just_under_the_limit_is_not_watched() -> None:
    lines = platform_lines(
        [platform("meta"), platform("google", cpa=21.98, prev_roas=2.2, roas=1.99)]
    )
    assert len(lines) == 2


def test_the_biggest_bad_move_wins() -> None:
    rows = [
        platform("meta", roas=1.5, prev_roas=2.0),  # fell 25%
        platform("google", cpa=24.0, prev_cpa=20.0),  # rose 20%
    ]
    assert platform_lines(rows)[2] == "Watch Meta: its ROAS fell 25%."


def test_spend_that_sold_nothing_is_watched_as_a_full_fall() -> None:
    rows = [platform("meta"), platform("google", roas=0.0, purchases=0, cpa=None)]
    assert platform_lines(rows)[2] == "Watch Google: its ROAS fell 100%."


def test_good_moves_are_never_watched() -> None:
    rows = [platform("meta", roas=3.0, prev_roas=2.0), platform("google", cpa=15.0, prev_cpa=20.0)]
    assert len(platform_lines(rows)) == 2


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [platform("meta")],
        [platform("meta"), platform("google", spend=0.0)],
        [platform("meta"), platform("google", spend=None, roas=None, purchases=None)],
    ],
)
def test_fewer_than_two_platforms_spending_gives_no_lines(rows: list[dict[str, Any]]) -> None:
    assert platform_lines(rows) == []


# ------------------------------------------------------------------ the page's answer
def test_each_platform_row_has_its_delivery_figures(gfake: FakeData) -> None:  # noqa: F811
    o = service.overview("ridhi", "all", None, None, None)
    meta, google = o["platforms"]
    # The fake's day: Meta 50,000 impressions and 1,500 clicks for $1,000; Google 5,000 and 120
    # for $100.
    assert (meta["impressions"], meta["clicks"]) == (7 * 50000, 7 * 1500)
    assert (meta["ctr"], meta["cpm"], meta["cpc"]) == (3.0, 20.0, 0.67)
    assert (google["ctr"], google["cpm"], google["cpc"]) == (2.4, 20.0, 0.83)
    assert google["prev_purchases"] == 21 and google["prev_cpa"] == 33.33


def test_the_total_row_adds_up_every_platform(gfake: FakeData) -> None:  # noqa: F811
    t = service.overview("ridhi", "google", None, None, None)["ad_total"]
    # Google alone is chosen, but the total row is always every connected platform.
    assert (t["impressions"], t["clicks"]) == (7 * 55000, 7 * 1620)
    assert (t["ctr"], t["cpm"], t["cpc"]) == (2.9, 20.0, 0.68)


def test_the_page_carries_the_lines(gfake: FakeData) -> None:  # noqa: F811
    lines = service.overview("ridhi", "all", None, None, None)["platform_lines"]
    assert lines[0].startswith("Google returns more per $1")


def test_without_google_the_row_is_empty_and_there_are_no_lines(fake: FakeData) -> None:
    o = service.overview("ridhi", "all", None, None, None)
    google = o["platforms"][1]
    assert google["account"] == "Not connected yet" and google["ctr"] is None
    assert o["platform_lines"] == []

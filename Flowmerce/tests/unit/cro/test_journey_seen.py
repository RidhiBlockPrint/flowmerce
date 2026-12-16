"""Tests for the Overview journey's Impressions step (owner, 16 Dec 2026; CRO_JOURNEY_SEEN):
`service.seen_totals` (pure) and `service.journey_seen` with every outside read faked."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import data, service

RANGE = service.RangeQuery(frm="2026-12-01", to="2026-12-07")


def pages(*figures: dict[str, int]) -> dict[str, dict[str, Any]]:
    """Per-page figures as the reads give them, one page per dict."""
    return {f"/p{i}": f for i, f in enumerate(figures)}


# ----------------------------------------------------------------------------- seen_totals
def test_both_sources_add_up_with_the_share_clicked() -> None:
    search = pages({"impressions": 9_000, "clicks": 180}, {"impressions": 1_000, "clicks": 20})
    ads = pages({"impressions": 5_000, "lpv": 70})
    got = service.seen_totals(search, ads)
    assert (got["impressions"], got["clicks"]) == (15_000, 270)
    assert got["click_rate"] == 1.8  # 270 / 15,000
    assert got["sources"] == [
        {"key": "search", "read": True, "impressions": 10_000, "clicks": 200},
        {"key": "ads", "read": True, "impressions": 5_000, "clicks": 70},
    ]


def test_ad_clicks_are_landing_page_views_not_clicks() -> None:
    got = service.seen_totals(None, pages({"impressions": 1_000, "lpv": 30, "clicks": 90}))
    assert got["clicks"] == 30


def test_a_source_not_read_is_left_out_and_the_other_still_counts() -> None:
    got = service.seen_totals(pages({"impressions": 4_000, "clicks": 1}), None)
    assert (got["impressions"], got["clicks"], got["click_rate"]) == (4_000, 1, 0.03)
    assert got["sources"][1] == {"key": "ads", "read": False, "impressions": 0, "clicks": 0}


def test_nothing_read_gives_no_figures_and_no_share() -> None:
    got = service.seen_totals(None, None)
    assert (got["impressions"], got["clicks"], got["click_rate"]) == (None, None, None)


def test_read_with_no_showings_gives_zero_and_no_share() -> None:
    got = service.seen_totals({}, pages({"impressions": 0, "lpv": 0}))
    assert (got["impressions"], got["clicks"], got["click_rate"]) == (0, 0, None)
    assert [x["read"] for x in got["sources"]] == [True, True]


# ----------------------------------------------------------------------------- the service
@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """Search, Ads and Google's newest day faked; `state` says what each answers and keeps the
    days each read was asked for."""
    state: dict[str, Any] = {
        "search": pages({"impressions": 2_000, "clicks": 40}),
        "ads": pages({"impressions": 1_000, "lpv": 10}),
        "reach": service.GoogleReach(date(2026, 12, 7), known=True),
        "asked": [],
    }

    def answer(name: str) -> Any:
        def read(brand: str, w: tuple[date, date]) -> dict[str, Any]:
            state["asked"].append((name, w))
            if isinstance(state[name], Exception):
                raise state[name]
            return dict(state[name])

        read.__name__ = f"_{name}_impressions"
        return read

    monkeypatch.setenv("CRO_JOURNEY_SEEN", "true")
    monkeypatch.setattr(service, "store_timezone", lambda store: ZoneInfo("UTC"))
    monkeypatch.setattr(service, "_search_impressions", answer("search"))
    monkeypatch.setattr(service, "_ad_impressions", answer("ads"))
    monkeypatch.setattr(service, "_search_reaches", lambda store, today: state["reach"])
    data.forget_reads()
    yield state
    data.forget_reads()


@pytest.mark.parametrize("switch", ["", "false", "off"])
def test_switched_off_nothing_is_read(
    reads: dict[str, Any], monkeypatch: pytest.MonkeyPatch, switch: str
) -> None:
    monkeypatch.setenv("CRO_JOURNEY_SEEN", switch)
    assert service.journey_seen("ridhi", RANGE) == {"on": False}
    assert reads["asked"] == []


def test_switched_on_it_reads_the_chosen_days_once_per_source(reads: dict[str, Any]) -> None:
    got = service.journey_seen("ridhi", RANGE)
    week = (date(2026, 12, 1), date(2026, 12, 7))
    assert sorted(reads["asked"]) == [("ads", week), ("search", week)]
    assert (got["on"], got["impressions"], got["clicks"], got["click_rate"]) == (
        True,
        3_000,
        50,
        1.67,
    )
    assert got["window"]["from"] == "2026-12-01" and got["window"]["to"] == "2026-12-07"


def test_google_late_gives_the_last_day_it_reaches_and_on_time_gives_none(
    reads: dict[str, Any],
) -> None:
    assert service.journey_seen("ridhi", RANGE)["search_to"] is None  # reaches the last day
    reads["reach"] = service.GoogleReach(date(2026, 12, 6), known=True)
    assert service.journey_seen("ridhi", RANGE)["search_to"] == "2026-12-06"


def test_google_late_on_one_day_counts_meta_only_and_gives_its_estimate(
    reads: dict[str, Any],
) -> None:
    """The Overview's default: one day Google has not reached yet (its usual delay, an estimate)."""
    reads["search"] = {}
    reads["reach"] = service.GoogleReach(date(2026, 12, 4), known=False)
    one_day = service.RangeQuery(frm="2026-12-07", to="2026-12-07")
    got = service.journey_seen("ridhi", one_day)
    assert (got["impressions"], got["clicks"], got["search_to"]) == (1_000, 10, "2026-12-04")
    assert got["sources"][0] == {"key": "search", "read": True, "impressions": 0, "clicks": 0}


def test_meta_not_connected_shows_as_not_read_and_google_still_counts(
    reads: dict[str, Any],
) -> None:
    reads["ads"] = RuntimeError("The ridhi Meta ad account is not set")
    got = service.journey_seen("ridhi", RANGE)
    assert (got["impressions"], got["sources"][1]["read"]) == (2_000, False)


def test_a_source_with_no_showings_is_read_not_missing(reads: dict[str, Any]) -> None:
    reads["search"] = {}  # Google answered: nothing stored for these days
    got = service.journey_seen("ridhi", RANGE)
    assert got["sources"][0] == {"key": "search", "read": True, "impressions": 0, "clicks": 0}


def test_search_pages_say_whether_every_page_is_read(
    reads: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CRO_GSC_PAGE_READ", "true")
    assert service.journey_seen("ridhi", RANGE)["search_pages"] == "all"
    monkeypatch.setenv("CRO_GSC_PAGE_READ", "")
    assert service.journey_seen("ridhi", RANGE)["search_pages"] == "blogs"

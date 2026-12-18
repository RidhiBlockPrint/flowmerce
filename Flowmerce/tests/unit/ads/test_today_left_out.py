"""Headline changes leave out a still-running today (owner, 18 Dec 2026): a range that ends today is
compared on its finished days with as many days of the comparison, never a half day with a full
one. The fake's days are all alike except today, which has a tenth of a day's figures."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest
from tests.unit.ads.test_sync_service import TODAY, FakeData, iso

from flowmerce.modules.ads import service


@pytest.fixture
def morning(fake: FakeData, monkeypatch: pytest.MonkeyPatch) -> FakeData:
    """Today has only a tenth of a normal day's spend, sales and orders."""
    ads, store = fake.account_days, fake.store_days

    def tenth(rows: list[dict[str, Any]], keys: tuple[str, ...]) -> list[dict[str, Any]]:
        return [
            {**r, **{k: r[k] / 10 for k in keys}} if r["day"] == iso(TODAY) else r for r in rows
        ]

    def ad_days(key: str, since: date, until: date, c: Any = None) -> list[dict[str, Any]]:
        return tenth(ads(key, since, until, c), ("spend", "value", "purchases"))

    def store_days(*a: Any, **k: Any) -> list[dict[str, Any]]:
        return tenth(store(*a, **k), ("sales", "orders"))

    monkeypatch.setattr(service.data, "account_days", ad_days)
    monkeypatch.setattr(service.data, "store_days", store_days)
    monkeypatch.setattr(fake, "latest", TODAY)
    return fake


def week_to_today() -> dict[str, Any]:
    start = iso(TODAY - timedelta(days=6))
    return service.overview("ridhi", "all", start, iso(TODAY), "previous")


def test_a_week_ending_today_compares_its_six_finished_days(morning: FakeData) -> None:
    spend = week_to_today()["metrics"]["total_spend"]
    assert spend["value"] == pytest.approx(6 * 1000 + 100)  # the shown figure keeps today
    assert spend["compared_value"] == pytest.approx(6 * 1000)
    assert spend["baseline_value"] == pytest.approx(6 * 1000)
    assert spend["change_pct"] == 0  # not the -13% a half day against a full one would give


def test_the_platform_table_compares_the_same_finished_days(morning: FakeData) -> None:
    (meta,) = [p for p in week_to_today()["platforms"] if p["platform"] == "meta"]
    assert meta["compared"]["spend"] == pytest.approx(6000) == meta["prev_spend"]


def test_today_alone_shows_no_change(morning: FakeData) -> None:
    o = service.overview("ridhi", "all", iso(TODAY), iso(TODAY), "previous")
    assert o["metrics"]["total_spend"]["change_pct"] is None
    assert o["metrics"]["total_spend"]["baseline_value"] is None


def test_a_range_of_finished_days_is_compared_whole(morning: FakeData) -> None:
    end = TODAY - timedelta(days=1)
    o = service.overview("ridhi", "all", iso(end - timedelta(days=6)), iso(end), "previous")
    spend = o["metrics"]["total_spend"]
    assert spend["compared_value"] == spend["value"] == pytest.approx(7000)


def test_the_company_view_adds_up_the_finished_days_too(morning: FakeData) -> None:
    start = iso(TODAY - timedelta(days=6))
    m = service.company(start, iso(TODAY), "previous")["metrics"]["spend"]
    assert m["compared_value"] == pytest.approx(m["baseline_value"])
    assert m["change_pct"] == 0


@pytest.mark.parametrize("cmp", ["previous_year", "previous_year_dow"])
def test_last_year_comparisons_leave_out_today_too(morning: FakeData, cmp: str) -> None:
    start = iso(TODAY - timedelta(days=6))
    spend = service.overview("ridhi", "all", start, iso(TODAY), cmp)["metrics"]["total_spend"]
    assert spend["compared_value"] == pytest.approx(6000) == spend["baseline_value"]


def test_the_comparison_shown_ends_on_the_last_day_compared(morning: FakeData) -> None:
    cmp = week_to_today()["compare"]
    assert cmp["to"] == iso(TODAY - timedelta(days=8))  # 7 days back, less today's one
    assert cmp["label"] == "previous 7 days, today left out"


def test_today_alone_says_when_its_changes_show(morning: FakeData) -> None:
    cmp = service.overview("ridhi", "all", iso(TODAY), iso(TODAY), "previous")["compare"]
    assert "once it is over" in cmp["note"]


def test_the_platform_table_compares_roas_on_the_same_days(morning: FakeData) -> None:
    (meta,) = [p for p in week_to_today()["platforms"] if p["platform"] == "meta"]
    assert meta["compared"]["roas"] == pytest.approx(meta["prev_roas"])
    assert meta["compared"]["cpa"] == pytest.approx(meta["prev_cpa"])


def test_a_brand_on_today_alone_adds_nothing_to_the_company_change(
    morning: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In another time zone one brand can be on its today alone while the other has finished days:
    the company change is then the other brand's alone, never both brands against one."""
    whole = service.overview

    def overview(brand: str, *a: Any, **k: Any) -> dict[str, Any]:
        o = whole("ridhi", *a, **k)  # the fake has one account; CPC copies it, on today alone
        if brand != "cpc":
            return o
        alone = {"baseline_value": None, "change_pct": None}
        return {**o, "metrics": {key: {**b, **alone} for key, b in o["metrics"].items()}}

    monkeypatch.setattr(service, "overview", overview)
    start = iso(TODAY - timedelta(days=6))
    c = service.company(start, iso(TODAY), "previous")
    assert [b["brand"] for b in c["brands"] if b.get("ready", True)] == ["ridhi", "cpc"]
    assert c["metrics"]["spend"]["change_pct"] == 0

"""One ad's details for the dropdown on Video hooks."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.creative import about_ad, service
from flowmerce.modules.creative.products import NotFoundError

SINCE, UNTIL = date(2026, 11, 1), date(2026, 11, 30)


def row(ad_id: str, spend: float, value: float) -> dict[str, Any]:
    return {
        "ad_id": ad_id,
        "spend": spend,
        "purchase_value": value,
        "purchases": 1,
        "headline": "Made by hand",
        "link_url": "https://shop/products/oak-quilt",
    }


@pytest.fixture(autouse=True)
def kept(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [row("1", 100, 250), row("1", 100, 250), row("2", 200, 100), row("3", 50, 0)]
    monkeypatch.setattr(service, "_rows", lambda *_: (rows, "live", "INR"))
    ad = {"status": "ACTIVE", "created_time": "2026-10-02T00:00:00+00:00", "ad_set_id": "s"}
    structure = {
        "campaigns": [
            {"id": "c", "name": "V22", "objective": "OUTCOME_SALES", "status": "ACTIVE"},
        ],
        "ad_sets": [{"id": "s", "name": "Wide", "status": "PAUSED", "daily_budget": "2000"}],
        "ads": [
            {"id": "1", "campaign_id": "c", **ad},
            {"id": "2", "campaign_id": "c", **ad},
            {"id": "3", "campaign_id": "other", **ad},
        ],
    }
    monkeypatch.setattr(ads_data, "structure", lambda key: structure)


def test_an_ad_with_its_ad_set_and_campaign() -> None:
    d = about_ad.details("ridhi", "1", SINCE, UNTIL)
    assert d["figures"] == {"spend": 200, "value": 500, "roas": 2.5, "purchases": 2}
    assert d["adSet"] == {"name": "Wide", "status": "PAUSED", "dailyBudget": 2000}
    campaign = d["campaign"]
    assert (campaign["name"], campaign["objective"], campaign["ads"]) == ("V22", "OUTCOME_SALES", 2)
    assert campaign["dailyBudget"] is None
    assert campaign["figures"] == {"spend": 400, "value": 600, "roas": 1.5, "purchases": 3}
    assert (d["headline"], d["status"], d["currency"]) == ("Made by hand", "ACTIVE", "INR")


def test_an_ad_whose_campaign_is_not_kept_still_opens() -> None:
    d = about_ad.details("ridhi", "3", SINCE, UNTIL)
    assert d["campaign"] is None and d["figures"]["roas"] == 0


def test_an_ad_without_figures_is_not_found() -> None:
    with pytest.raises(NotFoundError):
        about_ad.details("ridhi", "9", SINCE, UNTIL)

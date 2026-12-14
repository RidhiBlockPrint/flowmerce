"""The two Competitors switches (owner, 10 Dec 2026): off by default, each hides only its own page
from the sidebar and makes its own routes answer 404 'switched_off'. No network."""

from __future__ import annotations

import pytest

from flowmerce.modules.creative import api as creative_api
from flowmerce.modules.cro import api as cro_api
from flowmerce.modules.seo.api import pages_off
from flowmerce.modules.seo.util import HttpError

SWITCHES = ("CRO_COMPETITORS", "CREATIVE_COMPETITOR_ADS")


@pytest.fixture
def both_off(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in SWITCHES:
        monkeypatch.delenv(name, raising=False)


def test_by_default_both_pages_are_hidden(both_off: None) -> None:
    off = pages_off()
    assert "croCompetitors" in off and "creativeCompetitorAds" in off


def test_each_switch_shows_only_its_own_page(
    both_off: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CRO_COMPETITORS", "on")
    off = pages_off()
    assert "croCompetitors" not in off and "creativeCompetitorAds" in off


@pytest.mark.parametrize("value", ["off", "0", "", "no"])
def test_anything_but_on_keeps_the_page_hidden(value: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CREATIVE_COMPETITOR_ADS", value)
    assert "creativeCompetitorAds" in pages_off()


def test_switched_off_the_routes_answer_switched_off(both_off: None) -> None:
    for guard in (cro_api._competitors_on, creative_api._competitor_ads_on):
        with pytest.raises(HttpError) as e:
            guard()
        assert e.value.status == 404 and e.value.code == "switched_off"

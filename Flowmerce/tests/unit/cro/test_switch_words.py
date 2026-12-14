"""Every CRO switch takes the same words (owner, 14 Dec 2026): CRO_BUNDLES=on once left bundles
off on the Droplet because three switches took only "true". No network."""

from __future__ import annotations

import pytest

from flowmerce.modules.cro.config import competitors_on, cro_config, team_tasks_on
from flowmerce.modules.cro.homepage_claude import switched_on as homepage_ideas_on
from flowmerce.modules.cro.homepage_ideas import switched_on as homepage_read_on

# The CroConfig fields read from a plain on/off setting, with the setting's name.
CONFIG_SWITCHES = {
    "clarity_read": "CRO_CLARITY_READ",
    "ga4_page_read": "CRO_GA4_PAGE_READ",
    "gsc_page_read": "CRO_GSC_PAGE_READ",
    "lab_test_read": "CRO_LAB_TEST_READ",
    "crux_read": "CRO_CRUX_READ",
    "journey_read": "CRO_JOURNEY_READ",
    "code_health": "CRO_CODE_HEALTH",
    "bundles": "CRO_BUNDLES",
    "goal_pace": "CRO_GOAL_PACE",
}


@pytest.fixture
def all_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    others = ["CRO_TEAM_TASKS", "CRO_COMPETITORS", "CRO_HOMEPAGE_READ", "CRO_HOMEPAGE_IDEAS"]
    for name in [*CONFIG_SWITCHES.values(), *others]:
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize("word", ["on", "ON", " true ", "1", "yes"])
@pytest.mark.parametrize("field", sorted(CONFIG_SWITCHES))
def test_each_switch_turns_on_with_any_on_word(
    all_unset: None, monkeypatch: pytest.MonkeyPatch, field: str, word: str
) -> None:
    monkeypatch.setenv(CONFIG_SWITCHES[field], word)
    assert getattr(cro_config(), field) is True


@pytest.mark.parametrize("word", ["", "off", "false", "0", "no", "maybe"])
@pytest.mark.parametrize("field", sorted(CONFIG_SWITCHES))
def test_anything_else_leaves_the_switch_off(
    all_unset: None, monkeypatch: pytest.MonkeyPatch, field: str, word: str
) -> None:
    monkeypatch.setenv(CONFIG_SWITCHES[field], word)
    assert getattr(cro_config(), field) is False


def test_unset_switches_are_off(all_unset: None) -> None:
    config = cro_config()
    assert not any(getattr(config, field) for field in CONFIG_SWITCHES)
    assert not team_tasks_on() and not competitors_on()
    assert not homepage_read_on() and not homepage_ideas_on()


@pytest.mark.parametrize("word", ["on", "true", "1", "yes"])
def test_team_tasks_competitors_and_the_homepage_read_take_the_same_words(
    all_unset: None, monkeypatch: pytest.MonkeyPatch, word: str
) -> None:
    monkeypatch.setenv("CRO_TEAM_TASKS", word)
    monkeypatch.setenv("CRO_COMPETITORS", word)
    monkeypatch.setenv("CRO_HOMEPAGE_READ", word)
    monkeypatch.setenv("CRO_HOMEPAGE_IDEAS", word)
    assert team_tasks_on() and competitors_on() and homepage_read_on() and homepage_ideas_on()


def test_the_hosted_warm_up_stays_on_unless_switched_off(
    all_unset: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # CRO_WARM_VIEWS is the one CRO setting that is on unless turned off: not an on-word switch.
    monkeypatch.delenv("CRO_WARM_VIEWS", raising=False)
    assert cro_config().warm_views is True
    monkeypatch.setenv("CRO_WARM_VIEWS", "false")
    assert cro_config().warm_views is False

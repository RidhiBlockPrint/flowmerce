"""Creative Strategist in US dollars (owner, 11 Dec 2026): with CREATIVE_IN_DOLLARS on, Ridhi's
rupee figures and spend floors show in dollars at the rate on Ads > Rules; the stored minimum spend
stays in rupees. One rate is used for everything: today's in the account's time zone, as Ads does.
No network: the Ads account, its rate and the stored rule are stand-ins."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest
from tests.unit.creative.test_tracking import day, idea, live  # noqa: F401

from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.ads import sync as ads_sync
from flowmerce.modules.creative import dollars, products, service
from flowmerce.modules.shipping.supabase import SupabaseError

ON = date(2026, 12, 10)
RUPEES = 88.0  # the rate the team keeps on Ads > Rules
FIRST_RATE = date(2026, 12, 1)  # the stand-in rate starts here; before it Ads answers 1
STORED = {"min_spend": 1000.0, "min_impressions": 1000.0, "target_roas": 2.0, "breakeven_roas": 1.0}


def ad_day(spend: float | None, value: float | None) -> dict[str, Any]:
    return {
        "ad_id": "11",
        "day": "2026-12-09",
        "spend": spend,
        "purchase_value": value,
        "impressions": 4000,
        "purchases": 2,
    }


@pytest.fixture
def ridhi_in_rupees(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Ridhi's Meta account in INR at ₹88 a dollar, with the switch on; edit `seen` to change it."""
    seen = SimpleNamespace(currency="INR", rate=RUPEES, rate_error=False, account_error=False)
    monkeypatch.setenv("CREATIVE_IN_DOLLARS", "on")

    def account(key: str) -> dict[str, Any]:
        if seen.account_error:
            raise SupabaseError("network", "timed out")
        return {"currency": seen.currency, "timezone": "Asia/Kolkata"}

    def fx_rate(currency: str, on: date) -> float:
        if seen.rate_error:
            raise SupabaseError("network", "timed out")
        return seen.rate if on >= FIRST_RATE else 1.0

    monkeypatch.setattr(ads_data, "account", account)
    monkeypatch.setattr(ads_sync, "account_today", lambda tz, now=None: ON)  # time is an input

    monkeypatch.setattr(ads_data, "fx_rate", fx_rate)
    return seen


# ------------------------------------------------------------------ the rate
def test_rupees_are_turned_into_dollars_at_the_ads_rate(ridhi_in_rupees: SimpleNamespace) -> None:
    assert dollars.rate("ridhi") == RUPEES


@pytest.mark.parametrize("flag", ["", "off", "false"])
def test_switched_off_keeps_the_accounts_own_currency(
    ridhi_in_rupees: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, flag: str
) -> None:
    monkeypatch.setenv("CREATIVE_IN_DOLLARS", flag)
    assert dollars.rate("ridhi") is None


def test_an_account_already_in_dollars_is_left_alone(ridhi_in_rupees: SimpleNamespace) -> None:
    ridhi_in_rupees.currency = "USD"
    assert dollars.rate("cpc") is None


def test_no_rate_on_ads_rules_keeps_rupees_and_logs_it(
    ridhi_in_rupees: SimpleNamespace, caplog: pytest.LogCaptureFixture
) -> None:
    ridhi_in_rupees.rate = 1.0  # what the Ads module answers when no rate was ever set
    assert dollars.rate("ridhi") is None
    assert "no INR rate from Ads > Rules; showing INR" in caplog.text


def test_a_rate_that_cannot_be_read_keeps_rupees_and_logs_it(
    ridhi_in_rupees: SimpleNamespace, caplog: pytest.LogCaptureFixture
) -> None:
    ridhi_in_rupees.rate_error = True
    assert dollars.rate("ridhi") is None
    assert "INR rate not read (network)" in caplog.text


def test_an_ad_account_that_cannot_be_read_keeps_rupees_and_logs_it(
    ridhi_in_rupees: SimpleNamespace, caplog: pytest.LogCaptureFixture
) -> None:
    ridhi_in_rupees.account_error = True
    assert dollars.rate("ridhi") is None
    assert "ad account not read (network)" in caplog.text


def test_a_period_before_the_first_rate_is_still_in_dollars_like_its_rule(
    ridhi_in_rupees: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Figures and rule use today's rate, so old ads are never judged in rupees against dollars.
    monkeypatch.setattr(
        service, "_read_rows", lambda b, s, u: ([ad_day(880.0, 0.0)], "live", "INR")
    )
    rows, _source, currency = service._rows_shown("ridhi", date(2025, 1, 1), date(2025, 1, 31))
    assert (rows[0]["spend"], currency) == (10.0, "USD")


# ------------------------------------------------------------------ the figures
def test_spend_and_revenue_are_divided_by_the_rate_and_nothing_else() -> None:
    row = ad_day(880.0, 1760.0)
    (out,) = dollars.rows_in_dollars([row], RUPEES)
    assert (out["spend"], out["purchase_value"]) == (10.0, 20.0)
    assert out["impressions"] == 4000 and out["purchases"] == 2  # counts are not money
    assert row["spend"] == 880.0  # the row given is not changed


def test_a_missing_figure_stays_missing() -> None:
    (out,) = dollars.rows_in_dollars([ad_day(None, None)], RUPEES)
    assert out["spend"] is None and out["purchase_value"] is None


def test_every_creative_page_reads_dollars(
    ridhi_in_rupees: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        service, "_read_rows", lambda b, s, u: ([ad_day(880.0, 0.0)], "live", "INR")
    )
    rows, source, currency = service._rows_shown("ridhi", ON, ON)
    assert (rows[0]["spend"], source, currency) == (10.0, "live", "USD")


def test_switched_off_every_page_reads_rupees_as_before(
    ridhi_in_rupees: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CREATIVE_IN_DOLLARS", "off")
    monkeypatch.setattr(
        service, "_read_rows", lambda b, s, u: ([ad_day(880.0, 0.0)], "live", "INR")
    )
    rows, _source, currency = service._rows_shown("ridhi", ON, ON)
    assert (rows[0]["spend"], currency) == (880.0, "INR")


def test_sample_figures_are_never_converted(
    ridhi_in_rupees: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        service, "_read_rows", lambda b, s, u: ([ad_day(880.0, 0.0)], "demo", "INR")
    )
    assert service._rows_shown("ridhi", ON, ON)[0][0]["spend"] == 880.0


def test_the_insights_spend_floor_is_in_dollars_too(ridhi_in_rupees: SimpleNamespace) -> None:
    assert service._spend_floor("ridhi", "live", "USD") == 11.36  # ₹1,000 at ₹88
    assert service._spend_floor("ridhi", "live", "INR") == 1000.0  # no rate: rupees, as shown


# ------------------------------------------------------------------ the minimum-spend rule
@pytest.fixture
def stored(ridhi_in_rupees: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Ridhi's rule as saved (₹1,000), live; returns the rows Save rules would upsert."""
    saved: list[Any] = []
    monkeypatch.setattr(service, "creative_config", lambda: SimpleNamespace(demo=False))
    monkeypatch.setattr(service, "stored_rule", lambda store: dict(STORED))
    monkeypatch.setattr(service, "_creative_rows", lambda table, store: [])
    monkeypatch.setattr(products, "require_live", lambda what: None)
    monkeypatch.setattr(
        products,
        "client",
        lambda: SimpleNamespace(upsert=lambda t, rows, on_conflict: saved.extend(rows)),
    )
    return saved


def test_the_rules_page_shows_the_minimum_spend_in_dollars(stored: list[Any]) -> None:
    out = service.rules("ridhi")
    assert out["rule"]["min_spend"] == 11.36 and out["currency"] == "USD"
    assert out["rule"]["target_roas"] == 2.0  # ratios are not money


def test_switched_off_the_rules_page_shows_rupees(
    stored: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CREATIVE_IN_DOLLARS", "off")
    ridhi_in_rupees_account_down(monkeypatch)  # switched off, Rules does not read the account
    out = service.rules("ridhi")
    assert out["rule"]["min_spend"] == 1000.0 and out["currency"] is None


def ridhi_in_rupees_account_down(monkeypatch: pytest.MonkeyPatch) -> None:
    def down(key: str) -> dict[str, Any]:
        raise SupabaseError("network", "timed out")

    monkeypatch.setattr(ads_data, "account", down)


def test_saving_other_rules_keeps_the_stored_rupees_exactly(stored: list[Any]) -> None:
    # The form sends every field: $11.36 back at ₹88 would be ₹999.68.
    service.save_rule(
        "ridhi", {**dollars.rule_in_dollars(STORED, RUPEES), "target_roas": 2.5}, "Asha"
    )
    assert stored[0]["min_spend"] == 1000.0 and stored[0]["target_roas"] == 2.5


def test_a_new_minimum_spend_in_dollars_is_saved_in_rupees(stored: list[Any]) -> None:
    service.save_rule("ridhi", {"min_spend": 20}, "Asha")
    assert stored[0]["min_spend"] == 1760.0


def test_switched_off_a_minimum_spend_is_saved_as_typed(
    stored: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CREATIVE_IN_DOLLARS", "off")
    service.save_rule("ridhi", {"min_spend": 20}, "Asha")
    assert stored[0]["min_spend"] == 20


def test_a_bad_minimum_spend_still_gets_the_rules_own_message(stored: list[Any]) -> None:
    with pytest.raises(Exception, match="min_spend"):
        service.save_rule("ridhi", {"min_spend": "lots"}, "Asha")
    assert stored == []


# ------------------------------------------------------------------ Tracking
def test_tracking_judges_and_shows_ideas_in_dollars(
    live: SimpleNamespace,  # noqa: F811
    ridhi_in_rupees: SimpleNamespace,
) -> None:
    from flowmerce.modules.creative import tracking

    tracking.link("ridhi", "1", ["12"], "me")
    live.days = [day("12", 8800, 26400)]  # rupees: $100 spend, $300 back
    out = tracking.overview("ridhi")
    made = idea(1, out)
    assert out["currency"] == "USD" and out["minSpend"] == round(100 / RUPEES, 2)  # RULE: ₹100
    assert made["result"]["spend"] == 100.0 and made["result"]["verdict"] == "winner"

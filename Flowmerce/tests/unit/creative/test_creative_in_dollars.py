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
from flowmerce.modules.creative import dollars, patterns, products, service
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


# ------------------------------------------------------------------ the one winner rule
@pytest.fixture
def stored(ridhi_in_rupees: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Ridhi's own saved rule, and $150 / ROAS 2.5 on Ads > Rules; the rows Save would upsert."""
    saved: list[Any] = []
    monkeypatch.setattr(service, "creative_config", lambda: SimpleNamespace(demo=False))
    monkeypatch.setattr(service, "stored_rule", lambda store: dict(STORED))
    monkeypatch.setattr(service, "_creative_rows", lambda table, store: [])
    monkeypatch.setattr(ads_data, "rules", lambda brand: {"test_spend": 150, "win_roas": 2.5})
    monkeypatch.setattr(products, "require_live", lambda what: None)
    monkeypatch.setattr(
        products,
        "client",
        lambda: SimpleNamespace(upsert=lambda t, rows, on_conflict: saved.extend(rows)),
    )
    return saved


def test_spend_and_roas_come_from_ads_rules_and_the_rest_from_the_store(stored: list[Any]) -> None:
    out = service.rules("ridhi")
    assert out["rule"] == {
        "min_spend": 150.0,
        "target_roas": 2.5,
        "min_impressions": 1000.0,
        "breakeven_roas": 1.0,
    }
    assert out["currency"] == "USD"


def test_the_ads_own_starting_values_hold_until_the_team_changes_them(
    stored: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ads_data, "rules", lambda brand: {})
    rule = service.judging_rule("ridhi")
    assert (rule["min_spend"], rule["target_roas"]) == (110.0, 2.2)


def test_switched_off_the_spend_is_in_rupees_like_the_figures(
    stored: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CREATIVE_IN_DOLLARS", "off")
    out = service.rules("ridhi")
    assert out["rule"]["min_spend"] == 150 * RUPEES and out["currency"] is None


def test_a_dollar_account_uses_the_spend_as_it_is(
    stored: list[Any], ridhi_in_rupees: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    ridhi_in_rupees.currency = "USD"
    monkeypatch.setenv("CREATIVE_IN_DOLLARS", "off")
    assert service.judging_rule("cpc")["min_spend"] == 150.0


@pytest.mark.parametrize("broken", ["account_error", "rate_error"])
def test_rupees_are_never_judged_against_dollars(
    stored: list[Any], ridhi_in_rupees: SimpleNamespace, broken: str
) -> None:
    # The rows stay in rupees when the account or its rate cannot be read: so does the limit.
    setattr(ridhi_in_rupees, broken, True)
    assert service.judging_rule("ridhi")["min_spend"] == 1000.0


def test_saving_keeps_the_stored_spend_and_roas_for_the_way_back(stored: list[Any]) -> None:
    service.save_rule("ridhi", {"min_impressions": 2000, "breakeven_roas": 1.2}, "Asha")
    assert stored[0] == {
        "store": "RBP",
        "min_spend": 1000.0,
        "target_roas": 2.0,
        "min_impressions": 2000,
        "breakeven_roas": 1.2,
        "updated_by": "Asha",
    }


def test_a_break_even_above_the_old_stored_target_can_be_saved(stored: list[Any]) -> None:
    # 2.1 is below the winning ROAS on Ads > Rules (2.5) but above the stored 2.0, and the table
    # refuses a row whose break-even is above its own target.
    service.save_rule("ridhi", {"breakeven_roas": 2.1}, "Asha")
    assert (stored[0]["breakeven_roas"], stored[0]["target_roas"]) == (2.1, 2.1)


def test_a_store_with_no_saved_rule_is_never_judged_after_110_rupees(
    stored: list[Any], ridhi_in_rupees: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "stored_rule", lambda store: patterns.rule_from_row(None))
    ridhi_in_rupees.rate_error = True
    assert service.judging_rule("ridhi")["min_spend"] == 1000.0


def test_the_shared_limits_cannot_be_saved_here(stored: list[Any]) -> None:
    with pytest.raises(Exception, match="min_spend is set on Ads > Rules"):
        service.save_rule("ridhi", {"min_spend": 20}, "Asha")
    assert stored == []


# ------------------------------------------------------------------ Tracking
def test_tracking_judges_and_shows_ideas_in_dollars(
    live: SimpleNamespace,  # noqa: F811
    ridhi_in_rupees: SimpleNamespace,
) -> None:
    from flowmerce.modules.creative import tracking

    tracking.link("ridhi", "1", ["12"], "me")
    live.days = [day("12", 8800, 26400, purchases=10)]  # rupees: $100 spend, $300 back
    out = tracking.overview("ridhi")
    made = idea(1, out)
    assert out["currency"] == "USD" and out["minSpend"] == 100.0  # RULE is in dollars
    assert made["result"]["spend"] == 100.0 and made["result"]["verdict"] == "winner"

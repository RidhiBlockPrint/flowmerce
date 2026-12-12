"""The two checks on Ads › Actions (owner, 9 Dec 2026): live ads with old sale text, and test ads
that never got their test spend. Dates are inputs, so the edges (the sale day itself, 26 December,
a season that has not come round yet) are fixed days, not today."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest
from tests.unit.ads.test_sync_service import RATE, TODAY, FakeData, iso

from flowmerce.modules.ads import metrics, service

LIVE_MAX = 70.0  # the owner's highest live discount, 9 Dec 2026


def reasons(text: str, today: date, max_pct: float = LIVE_MAX) -> list[str]:
    return metrics.stale_offer_reasons(text, today, max_pct)


# ------------------------------------------------------------------ sale days
def test_thanksgiving_is_the_fourth_thursday_of_november() -> None:
    assert metrics._thanksgiving(2026) == date(2026, 11, 26)
    assert metrics._thanksgiving(2027) == date(2027, 11, 25)


def test_black_friday_text_is_old_after_the_sale() -> None:
    assert reasons("BLACK FRIDAY deals are here!", date(2026, 12, 9)) == [
        'Says "Black Friday", which is over.'
    ]


def test_black_friday_text_is_fine_on_black_friday() -> None:
    assert reasons("Black Friday deals are here!", date(2026, 11, 27)) == []


def test_cyber_monday_is_over_the_day_after() -> None:
    assert reasons("Cyber Monday sale", date(2026, 11, 30)) == []
    assert reasons("Cyber Monday sale", date(2026, 12, 1)) == [
        'Says "Cyber Monday", which is over.'
    ]


def test_thanksgiving_ahead_is_current_but_last_years_is_not() -> None:
    assert reasons("Your Thanksgiving table", date(2026, 11, 1)) == []
    assert reasons("Your Thanksgiving table", date(2026, 7, 1)) == [
        'Says "Thanksgiving", which is over.'
    ]


def test_christmas_text_is_current_until_26_december() -> None:
    assert reasons("Your Christmas table", date(2026, 12, 20)) == []
    assert reasons("Your Christmas table", date(2026, 12, 26)) == []
    assert reasons("Your Christmas table", date(2026, 12, 27)) == [
        'Says "Christmas", which is over.'
    ]


def test_christmas_words_are_current_from_90_days_before() -> None:
    assert reasons("Your Christmas table", date(2026, 9, 27)) == []  # 90 days before 26 Dec
    assert reasons("Your Christmas table", date(2026, 9, 26)) == [
        'Says "Christmas", which is over.'
    ]


def test_new_years_day_flags_last_christmas() -> None:
    assert reasons("Xmas gifts", date(2027, 1, 1)) == ['Says "Christmas", which is over.']


def test_empty_text_has_nothing_to_flag() -> None:
    assert reasons("", date(2026, 12, 9)) == []


# ------------------------------------------------------------------ discounts
@pytest.mark.parametrize(
    "text",
    [
        "Up to 75% OFF sitewide",
        "CYBER MONDAY DEAL: Upto 75% OFF!",
        "Save up to 75% today",
        "75% off",
    ],
)
def test_a_bigger_discount_than_the_live_one_is_flagged(text: str) -> None:
    out = reasons(text, date(2026, 11, 29))
    assert out[-1] == "Offers 75% off; the store's highest live discount is 70%."


@pytest.mark.parametrize("text", ["Up to 70% off", "Now 46% OFF", "Flat 45% off round tablecloths"])
def test_a_discount_within_the_live_one_is_fine(text: str) -> None:
    assert reasons(text, date(2026, 12, 9)) == []


def test_cotton_is_not_a_discount() -> None:
    assert reasons("100% cotton, machine washable", date(2026, 12, 9)) == []


def test_the_discount_check_is_off_at_zero() -> None:
    assert reasons("Up to 75% off", date(2026, 12, 9), max_pct=0) == []


def test_old_sale_and_big_discount_give_both_reasons() -> None:
    assert len(reasons("Black Friday: up to 75% off", date(2026, 12, 9))) == 2


# ------------------------------------------------------------------ starved tests
def test_an_ad_that_reached_the_test_spend_is_not_starved() -> None:
    assert not metrics.is_starved("ACTIVE", 10, 110.0, 110.0)


def test_two_days_is_too_early_three_is_starved() -> None:
    assert not metrics.is_starved("ACTIVE", 2, 0.0, 110.0)
    assert metrics.is_starved("ACTIVE", 3, 0.0, 110.0)


def test_a_paused_ad_or_an_unknown_start_is_not_starved() -> None:
    assert not metrics.is_starved("PAUSED", 30, 4.0, 110.0)
    assert not metrics.is_starved("ACTIVE", None, 4.0, 110.0)


# ------------------------------------------------------------------ as cards for Ads > Today
def add_ad(fake: FakeData, ad_id: str, camp: str, spend: float, **extra: Any) -> None:
    adset = "s1" if camp == "c_cbo" else "s2"
    row = FakeData.ad(ad_id, camp, adset, f"p{ad_id}", "image", spend * RATE, 0, 0)
    ads: list[dict[str, Any]] = fake.struct["ads"]  # type: ignore[assignment]
    ads.append({**row, **extra})


def suggestions() -> list[dict[str, Any]]:
    """The rules' cards Ads > Today ranks (the switch and the Actions tab went on 11 Dec 2026)."""
    c = service._recent("ridhi")
    rows, _st, _w = service._ads(c)
    return service._action_cards(c, rows)


def cards(group: str) -> dict[str, dict[str, Any]]:
    return {a["id"]: a for a in suggestions() if a["group"] == group}


def test_the_checks_need_no_switch(fake: FakeData, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ADS_ACTION_CHECKS", raising=False)  # an old setting left in .env
    add_ad(fake, "a5", "c_abo", 40.0, primary_text="Up to 75% off")
    assert list(cards("offer")) == ["offer:a5"] and list(cards("test")) == ["test:a5"]


def test_a_live_ad_with_too_big_a_discount_gets_a_card(fake: FakeData) -> None:
    add_ad(fake, "a5", "c_cbo", 500.0, primary_text="Hand block printed", headline="Up to 75% off")
    add_ad(fake, "a6", "c_cbo", 500.0, primary_text="Up to 75% off", status="PAUSED")
    found = cards("offer")
    assert list(found) == ["offer:a5"]  # the headline counts; the paused ad does not
    assert found["offer:a5"]["current"] == "Old sale text"
    assert "75% off" in found["offer:a5"]["evidence"]


def test_a_starved_test_ad_gets_a_card_but_a_scaling_one_does_not(fake: FakeData) -> None:
    add_ad(fake, "a5", "c_abo", 40.0)
    add_ad(fake, "a6", "c_cbo", 40.0)
    found = cards("test")
    assert list(found) == ["test:a5"]
    card = found["test:a5"]
    # Launched 40 days before today; the card counts to the last day with figures (yesterday).
    assert card["current"] == "$40 of $110 after 40 days"
    assert card["daily_impact"] == 37  # the proposed new ad set: $110 over 3 days


def test_the_newest_starved_ads_come_first(fake: FakeData) -> None:
    add_ad(fake, "a5", "c_abo", 40.0)  # launched 40 days ago
    add_ad(
        fake, "a6", "c_abo", 10.0, created_time=iso(TODAY - timedelta(days=5)) + "T10:00:00+0000"
    )
    assert [a["id"] for a in suggestions() if a["group"] == "test"] == ["test:a6", "test:a5"]


def test_at_most_ten_starved_ads_are_shown(fake: FakeData) -> None:
    for n in range(12):
        add_ad(fake, f"s{n}", "c_abo", 5.0)
    assert len(cards("test")) == service.MOST_FAIR_TEST_CARDS == 10


def test_catalogue_ads_are_not_checked_for_old_sale_text(fake: FakeData) -> None:
    camps: list[dict[str, Any]] = fake.struct["campaigns"]  # type: ignore[assignment]
    camps.append({**camps[0], "id": "c_cat", "name": "Catalog | Sales | All products"})
    add_ad(fake, "a5", "c_cat", 500.0, primary_text="Black Friday: up to 75% off")
    add_ad(fake, "a6", "c_cbo", 500.0, primary_text="Black Friday: up to 75% off")
    assert list(cards("offer")) == ["offer:a6"]


def test_old_sale_cards_come_first(fake: FakeData) -> None:
    add_ad(fake, "a5", "c_cbo", 500.0, primary_text="Upto 75% OFF")
    assert suggestions()[0]["id"] == "offer:a5"

"""Ads > Checks' answer and its cards on Today (team feedback, 12 Dec 2026, with point 7's checks),
on the Ads test fake: no network, no database. The store's products and collections, the ads'
links and pictures, and Shopify's live codes are swapped in here."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from tests.unit.ads.test_sync_service import RATE, TODAY, FakeData, iso

from flowmerce.modules.ads import data, service, today_service
from flowmerce.modules.creative import products as store_products
from flowmerce.modules.cro import shopify as cro_shopify
from flowmerce.modules.shipping.supabase import SupabaseError

SHOP = "https://ridhihome.com"
PRODUCTS = {
    "indigo-quilt": {"title": "Indigo Kantha Quilt", "product_type": "Quilt", "active": True},
    "red-round-tablecloth": {"title": "Red Round Tablecloth", "active": True},
}


VERTICAL = [{"kind": "video", "media_key": "v1", "width": 1080, "height": 1920}]


@pytest.fixture
def shop(monkeypatch: pytest.MonkeyPatch, fake: FakeData) -> dict[str, Any]:
    """Every live ad opens the quilt page, says nothing about offers and has a vertical video; the
    quilt line got a new ad 10 days ago and one ad is enough in a scaling ad set (the fake's CBO
    holds one). Tests change one thing."""
    state: dict[str, Any] = {
        "links": {a["id"]: f"{SHOP}/products/indigo-quilt" for a in fake.struct["ads"]},
        "products": dict(PRODUCTS),
        "codes": [{"code": "XMAS20"}],
        "media": {a["id"]: list(VERTICAL) for a in fake.struct["ads"]},
    }
    # whatever the local .env says: with ADS_CHECK_FIX on, the page would read the team's "fixed"
    # marks from the database; those have their own tests (test_check_fix_service.py, 18 Dec 2026)
    monkeypatch.delenv("ADS_CHECK_FIX", raising=False)
    made(fake, "a1", 10)
    fake.saved_rules["scale_set_min_ads"] = 1
    monkeypatch.setattr(data, "ad_links", lambda key, c=None: state["links"])

    def media(key: str, c: Any = None) -> Any:
        if isinstance(state["media"], Exception):
            raise state["media"]
        return state["media"]

    monkeypatch.setattr(data, "ad_media", media)
    monkeypatch.setattr(store_products, "by_handle", lambda brand: state["products"])
    monkeypatch.setattr(store_products, "collections", lambda brand: {})

    def codes(store: str) -> list[dict[str, Any]]:
        if isinstance(state["codes"], Exception):
            raise state["codes"]
        return state["codes"]

    monkeypatch.setattr(cro_shopify, "live_discounts", codes)
    fake.offer = {"live_offer": "Up to 50% off sitewide"}
    return state


def made(fake: FakeData, ad_id: str, days_ago: int) -> None:
    """The ad was made in Meta `days_ago` days ago."""
    ad = next(a for a in fake.struct["ads"] if a["id"] == ad_id)
    ad["created_time"] = iso(TODAY - timedelta(days=days_ago)) + "T10:00:00+0000"


def text(fake: FakeData, ad_id: str, words: str) -> None:
    next(a for a in fake.struct["ads"] if a["id"] == ad_id)["primary_text"] = words


def new_abo_ad_set(fake: FakeData, dollars_a_day: float, days_old: int = 2) -> None:
    """The ABO ad set s2 made `days_old` days ago (its oldest ad's day) at this daily budget."""
    next(s for s in fake.struct["ad_sets"] if s["id"] == "s2")["daily_budget"] = (
        dollars_a_day * RATE
    )
    for a in fake.struct["ads"]:
        if a["ad_set_id"] == "s2":
            a["created_time"] = iso(TODAY - timedelta(days=days_old)) + "T10:00:00+0000"


def problems() -> list[dict[str, Any]]:
    return service.checks("ridhi")["problems"]


# ------------------------------------------------------------------ the page
def test_every_ad_on_its_product_page_is_clear(fake: FakeData, shop: dict[str, Any]) -> None:
    out = service.checks("ridhi")
    assert out["problems"] == []
    assert {a["id"] for a in out["clear"]} == {"a1", "a2", "a3", "a4"}
    assert out["checked_ads"] == 4 and out["notes"] == []


def test_a_quilt_ad_opening_a_tablecloth_is_listed(fake: FakeData, shop: dict[str, Any]) -> None:
    shop["links"]["a2"] = f"{SHOP}/products/red-round-tablecloth"
    (p,) = problems()
    assert (p["check"], p["severity"], p["ad_id"], p["level"]) == ("page", "fix", "a2", "ad")
    assert p["where"] == "ABO | Sales | Quilt Testing › V62 | Test"
    assert "a2" not in {a["id"] for a in service.checks("ridhi")["clear"]}


def test_ads_without_a_saved_link_are_counted_not_listed(
    fake: FakeData, shop: dict[str, Any]
) -> None:
    del shop["links"]["a3"], shop["links"]["a4"]
    out = service.checks("ridhi")
    assert out["problems"] == []
    assert "2 live ads have no saved link" in " ".join(out["notes"])


def test_a_fixed_ad_leaves_the_list_on_the_next_read(fake: FakeData, shop: dict[str, Any]) -> None:
    shop["links"]["a2"] = f"{SHOP}/products/red-round-tablecloth"
    assert problems()
    shop["links"]["a2"] = f"{SHOP}/products/indigo-quilt"
    assert problems() == []


def test_without_the_stores_products_pages_are_not_checked(
    fake: FakeData, shop: dict[str, Any]
) -> None:
    shop["products"] = {}
    shop["links"]["a2"] = f"{SHOP}/products/red-round-tablecloth"
    out = service.checks("ridhi")
    assert out["problems"] == []
    assert any("products have not been read" in n for n in out["notes"])


# ------------------------------------------------------------------ the offer and the code
def test_a_code_the_store_does_not_have_is_listed(fake: FakeData, shop: dict[str, Any]) -> None:
    text(fake, "a3", "Use code OLD40 at checkout")
    (p,) = problems()
    assert (p["check"], p["ad_id"]) == ("offer", "a3") and "OLD40" in p["problem"]


def test_shopify_not_read_skips_codes_and_says_so(fake: FakeData, shop: dict[str, Any]) -> None:
    text(fake, "a3", "Use code OLD40 at checkout")
    shop["codes"] = RuntimeError("Shopify is busy")
    out = service.checks("ridhi")
    assert out["problems"] == []
    assert any("codes are not checked" in n for n in out["notes"])


def test_a_bigger_discount_than_the_live_offer_is_listed(
    fake: FakeData, shop: dict[str, Any]
) -> None:
    text(fake, "a1", "Save up to 75% this week")
    (p,) = problems()
    assert (p["check"], p["severity"], p["ad_id"]) == ("offer", "fix", "a1")


# ------------------------------------------------------------------ the budget
def test_a_new_abo_ad_set_above_20_dollars_is_listed(fake: FakeData, shop: dict[str, Any]) -> None:
    new_abo_ad_set(fake, 30)
    (p,) = problems()
    assert (p["check"], p["level"], p["id"]) == ("budget", "ad_set", "budget:s2")
    assert "$30/day" in p["problem"]


def test_a_new_abo_ad_set_at_20_dollars_is_fine(fake: FakeData, shop: dict[str, Any]) -> None:
    new_abo_ad_set(fake, 20)
    assert problems() == []


def test_an_old_abo_ad_set_is_not_judged(fake: FakeData, shop: dict[str, Any]) -> None:
    new_abo_ad_set(fake, 30, days_old=8)
    assert problems() == []


# ------------------------------------------------------------------ on Today
def today_cards() -> list[dict[str, Any]]:
    return today_service.today("ridhi")["cards"]


def test_today_has_a_set_up_card_for_a_wrong_page(fake: FakeData, shop: dict[str, Any]) -> None:
    shop["links"]["a2"] = f"{SHOP}/products/red-round-tablecloth"
    (card,) = [c for c in today_cards() if c["group"] == "setup"]
    assert (card["ad_id"], card["tab"]) == ("a2", "checks")


def test_today_never_waits_for_shopifys_codes(fake: FakeData, shop: dict[str, Any]) -> None:
    text(fake, "a3", "Use code OLD40 at checkout")
    shop["codes"] = AssertionError("Today must not read Shopify")
    assert not [c for c in today_cards() if c["group"] in ("setup", "offer")]


def test_todays_offer_card_follows_the_live_offer(fake: FakeData, shop: dict[str, Any]) -> None:
    text(fake, "a1", "Save up to 75% this week")
    cards = today_cards()
    (card,) = [c for c in cards if c["group"] == "offer"]
    assert "75%" in card["evidence"] and "Up to 50% off" in card["evidence"]
    assert not [c for c in cards if c["group"] == "setup"], "one card per problem"


def test_today_reads_the_live_offer_once(
    fake: FakeData, shop: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    reads: list[str] = []
    read = data.offer_facts
    monkeypatch.setattr(
        data, "offer_facts", lambda brand, c=None: reads.append(brand) or read(brand)
    )
    monkeypatch.setattr(data, "ANSWER_SECONDS", 60)  # answers kept, as on the app
    today_cards()
    assert reads == ["ridhi"]


def test_a_database_failure_skips_the_page_check_and_says_so(
    fake: FakeData, shop: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(brand: str) -> dict[str, Any]:
        raise SupabaseError("unavailable", "the database did not answer")

    monkeypatch.setattr(store_products, "by_handle", down)
    shop["links"]["a2"] = f"{SHOP}/products/red-round-tablecloth"
    out = service.checks("ridhi")
    assert out["problems"] == []
    assert any("products could not be read" in n for n in out["notes"])


def test_a_coding_mistake_in_a_reader_is_not_hidden(
    fake: FakeData, shop: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(brand: str) -> dict[str, Any]:
        raise KeyError("title")

    monkeypatch.setattr(store_products, "by_handle", broken)
    with pytest.raises(KeyError):
        service.checks("ridhi")


# ------------------------------------------------------------------ point 7: planned ads
def planned_ad(fake: FakeData, ad_id: str, ad_set: str = "s2", days_ago: int = 3) -> None:
    """A quilt ad built in Meta `days_ago` days ago, paused and never spent."""
    camp = next(s["campaign_id"] for s in fake.struct["ad_sets"] if s["id"] == ad_set)
    fake.struct["ads"].append(
        {**FakeData.ad(ad_id, camp, ad_set, "p9", "image", 0, 0, 0), "status": "PAUSED"}
    )
    made(fake, ad_id, days_ago)


def test_a_planned_ad_opening_the_wrong_page_is_listed_as_not_live_yet(
    fake: FakeData, shop: dict[str, Any]
) -> None:
    planned_ad(fake, "a5")
    shop["links"]["a5"] = f"{SHOP}/products/red-round-tablecloth"
    out = service.checks("ridhi")
    (p,) = out["problems"]
    assert (p["check"], p["ad_id"], p["planned"], p["spend_7d"]) == ("page", "a5", True, 0.0)
    assert out["planned_ads"] == 1
    assert "a5" not in {a["id"] for a in out["clear"]}, "Clear lists live ads only"


def test_a_paused_ad_that_has_spent_is_not_checked(fake: FakeData, shop: dict[str, Any]) -> None:
    planned_ad(fake, "a5")
    fake.struct["ads"][-1]["lt_spend"] = 40 * RATE
    shop["links"]["a5"] = f"{SHOP}/products/red-round-tablecloth"
    out = service.checks("ridhi")
    assert (out["problems"], out["planned_ads"]) == ([], 0)


def test_an_ad_paused_today_after_spending_is_not_planned(
    fake: FakeData, shop: dict[str, Any]
) -> None:
    """a4 spent in the last days, but its lifetime total is not refreshed yet."""
    a4 = next(a for a in fake.struct["ads"] if a["id"] == "a4")
    a4.update(status="PAUSED", lt_spend=None)
    made(fake, "a4", 3)
    shop["links"]["a4"] = f"{SHOP}/products/red-round-tablecloth"
    out = service.checks("ridhi")
    assert (out["planned_ads"], out["problems"]) == (0, [])


def test_a_planned_ads_mistake_is_on_today_as_not_live_yet(
    fake: FakeData, shop: dict[str, Any]
) -> None:
    planned_ad(fake, "a5")
    shop["links"]["a5"] = f"{SHOP}/products/red-round-tablecloth"
    (card,) = [c for c in today_cards() if c["group"] == "setup"]
    assert card["ad_id"] == "a5" and card["where"].startswith("Not live yet · ")


def test_a_planned_new_ad_set_above_20_dollars_is_listed(
    fake: FakeData, shop: dict[str, Any]
) -> None:
    fake.struct["ad_sets"].append(
        {
            "id": "s3",
            "campaign_id": "c_abo",
            "name": "V63 | Test",
            "status": "PAUSED",
            "daily_budget": 35 * RATE,
        }
    )
    planned_ad(fake, "a5", "s3")
    (p,) = problems()
    assert (p["id"], p["planned"]) == ("budget:s3", True)


# ------------------------------------------------------------------ point 7: a vertical version
SQUARE = [{"kind": "image", "media_key": "h1", "width": 1080, "height": 1080}]


def test_an_ad_with_square_pictures_only_is_listed(fake: FakeData, shop: dict[str, Any]) -> None:
    shop["media"]["a3"] = list(SQUARE)
    (p,) = problems()
    assert (p["check"], p["ad_id"], p["severity"]) == ("vertical", "a3", "fix")


def test_a_missing_vertical_version_stays_off_today(fake: FakeData, shop: dict[str, Any]) -> None:
    shop["media"]["a3"] = list(SQUARE)
    assert not [c for c in today_cards() if c["group"] == "setup"]


def test_before_ads_media_sql_the_vertical_check_waits_and_says_so(
    fake: FakeData, shop: dict[str, Any]
) -> None:
    shop["media"] = SupabaseError("schema_missing", "no table ads_ad_media")
    out = service.checks("ridhi")
    assert out["problems"] == []
    assert any("starts once the ads' pictures are read" in n for n in out["notes"])


def test_ads_whose_pictures_are_not_read_yet_are_counted(
    fake: FakeData, shop: dict[str, Any]
) -> None:
    del shop["media"]["a3"]
    out = service.checks("ridhi")
    assert out["problems"] == []
    assert "Not checked for a vertical version: 1 ad whose pictures are not read yet" in " ".join(
        out["notes"]
    )


def test_ads_with_a_picture_meta_gave_no_size_for_are_named(
    fake: FakeData, shop: dict[str, Any]
) -> None:
    shop["media"]["a3"] = [{**SQUARE[0], "width": None, "height": None}]
    out = service.checks("ridhi")
    assert out["problems"] == []
    assert "1 ad with a picture Meta gave no size for" in " ".join(out["notes"])


# ------------------------------------------------------------------ point 7: page loads
def few_page_views(fake: FakeData, monkeypatch: pytest.MonkeyPatch, page_views: int) -> None:
    """a1's 420 clicks to the site in the last 7 days reach the page `page_views` times."""
    read = fake.ad_windows

    def windows(*args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        rows = read(*args, **kwargs)
        return [
            {**r, "lpv": page_views} if (r["ad_id"], r["w"]) == ("a1", "d7") else r for r in rows
        ]

    monkeypatch.setattr(data, "ad_windows", windows)


def test_an_ad_losing_half_its_clicks_is_looked_at_and_on_today(
    fake: FakeData, shop: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    few_page_views(fake, monkeypatch, 210)
    (p,) = problems()
    assert (p["check"], p["ad_id"], p["severity"]) == ("page_load", "a1", "look")
    assert "210 of 420 clicks" in p["problem"]
    (card,) = [c for c in today_cards() if c["group"] == "setup"]
    assert (card["ad_id"], card["confidence"]) == ("a1", "Medium")


def test_an_ad_with_70_percent_reaching_the_page_is_fine(
    fake: FakeData, shop: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    few_page_views(fake, monkeypatch, 294)
    assert problems() == []


# ------------------------------------------------------------------ point 7: scaling campaigns
def second_scaling_ad(fake: FakeData, shop: dict[str, Any], fmt: str) -> None:
    """A second live quilt ad (a6) in the CBO ad set s1, with a vertical picture."""
    fake.struct["ads"].append(FakeData.ad("a6", "c_cbo", "s1", "p8", fmt, 0, 0, 0))
    shop["media"]["a6"] = [{**VERTICAL[0], "kind": fmt}]
    shop["links"]["a6"] = f"{SHOP}/products/indigo-quilt"


def test_a_scaling_campaign_of_videos_only_is_listed(fake: FakeData, shop: dict[str, Any]) -> None:
    second_scaling_ad(fake, shop, "video")
    (p,) = problems()
    assert (p["id"], p["level"], p["where"]) == ("mix:c_cbo", "campaign", "Campaign")
    assert p["problem"] == "All 2 live ads are videos."
    assert not [c for c in today_cards() if c["group"] == "setup"], "the mix stays on Checks"


def test_a_scaling_campaign_with_a_still_is_fine(fake: FakeData, shop: dict[str, Any]) -> None:
    second_scaling_ad(fake, shop, "image")
    assert problems() == []


def test_a_scaling_ad_set_under_the_teams_minimum_is_listed_and_on_today(
    fake: FakeData, shop: dict[str, Any]
) -> None:
    fake.saved_rules["scale_set_min_ads"] = 3
    (p,) = problems()
    assert (p["id"], p["level"], p["name"]) == ("few_ads:s1", "ad_set", "#4-1 | CBO")
    assert p["spend_7d"] == 700.0
    assert [c["id"] for c in today_cards() if c["group"] == "setup"] == ["setup:few_ads:s1"]


def test_an_abo_test_ad_set_with_one_ad_is_left_alone(fake: FakeData, shop: dict[str, Any]) -> None:
    fake.saved_rules["scale_set_min_ads"] = 3
    for a in fake.struct["ads"]:
        if a["id"] in ("a2", "a4"):
            a["status"] = "PAUSED"
    assert [p["id"] for p in problems()] == ["few_ads:s1"]


# ------------------------------------------------------------------ point 7: fresh creative
def test_a_line_with_no_new_ad_in_30_days_is_listed(fake: FakeData, shop: dict[str, Any]) -> None:
    made(fake, "a1", 30)
    (p,) = problems()
    assert (p["id"], p["level"], p["name"], p["where"]) == (
        "fresh:quilt",
        "line",
        "Quilt",
        "Product line",
    )
    assert "No new ad in 30 days" in p["problem"]
    assert [c["id"] for c in today_cards() if c["group"] == "setup"] == ["setup:fresh:quilt"]


def test_a_new_ad_built_but_not_live_counts_as_fresh(fake: FakeData, shop: dict[str, Any]) -> None:
    made(fake, "a1", 40)
    planned_ad(fake, "a5", days_ago=5)
    assert problems() == []


def test_fresh_days_follow_the_rules(fake: FakeData, shop: dict[str, Any]) -> None:
    made(fake, "a1", 20)
    fake.saved_rules["fresh_ad_days"] = 14
    assert [p["id"] for p in problems()] == ["fresh:quilt"]


# ------------------------------------------------------------------ the claims guard (17 Dec 2026)
@pytest.fixture
def claims(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """The claims guard on; the brand has confirmed what the test puts in `marks`."""
    monkeypatch.setenv("ADS_CLAIMS_GUARD", "on")
    marks: dict[str, Any] = {}
    monkeypatch.setattr(
        data,
        "claim_marks",
        lambda brand, c=None: {"claims": dict(marks), "updated_by": None, "updated_at": None},
    )
    return marks


def test_a_live_ad_with_an_unconfirmed_claim_is_listed_and_on_today(
    fake: FakeData, shop: dict[str, Any], claims: dict[str, Any]
) -> None:
    text(fake, "a1", "Hand-quilted, free US shipping")
    out = service.checks("ridhi")
    assert out["claims_checked"] is True
    found = [(p["check"], p["severity"], p["ad_id"]) for p in out["problems"]]
    assert found == [("claim", "fix", "a1"), ("claim", "fix", "a1")]
    cards = [c for c in today_cards() if c["group"] == "setup"]
    assert [c["ad_id"] for c in cards] == ["a1", "a1"]
    assert "hand-quilted" in cards[0]["current"] or "hand-quilted" in cards[1]["current"]


def test_a_claim_the_owner_confirmed_is_not_listed(
    fake: FakeData, shop: dict[str, Any], claims: dict[str, Any]
) -> None:
    text(fake, "a1", "Free US shipping on every quilt")
    claims["free_shipping"] = True
    assert problems() == []


def test_with_the_guard_off_claims_are_not_checked(
    fake: FakeData, shop: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ADS_CLAIMS_GUARD", raising=False)  # whatever the local .env says
    text(fake, "a1", "Hand-quilted, free US shipping")
    out = service.checks("ridhi")
    assert out["problems"] == [] and out["claims_checked"] is False

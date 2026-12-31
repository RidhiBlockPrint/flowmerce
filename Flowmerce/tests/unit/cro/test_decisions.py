"""CRO > Action plan > Decisions (owner, 18 Dec 2026; docs/plans/cro-decisions.md): each of the five
checks fires on the stores' real case of that week and stays quiet at its edge; the message; the
reading, its days and its missing sources; the switch. No network: every source is a stand-in."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import api as cro_api
from flowmerce.modules.cro import data, shopify
from flowmerce.modules.cro import decisions as dc
from flowmerce.modules.cro import payment_alert as pa
from flowmerce.modules.cro import service as cro_service

NY = ZoneInfo("America/New_York")
TODAY = date(2026, 12, 18)


def bar(text: str) -> dict[str, Any]:
    return {"role": "top_bar", "kind": "announcement-bar", "text": text, "headings": []}


def part(kind: str, heading: str = "", text: str = "") -> dict[str, Any]:
    heads = [heading] if heading else []
    return {"role": "section", "kind": kind, "headings": heads, "buttons": [], "text": text}


def home(*sections: dict[str, Any], read_on: date = TODAY) -> dc.Home:
    return dc.Home(list(sections), read_on)


RIDHI_BAR = (
    "PRE-CHRISTMAS SALE UP TO 70% OFF Up to 70% OFF Sitewide Spend $500, Get 10% Off "
    "Spend $500 Get 10% OFF With Code: XMAS15 Extra 15% OFF: XMAS15 Free Worldwide Shipping"
)
NOW = dc.Period(orders=2000, visits=50_000, paid=16_646_000, net=15_000_000, discounts=3_800_000)
BEFORE = dc.Period(orders=1500, visits=60_000, paid=18_000_000, net=15_000_000, discounts=1_800_000)


def facts(**kw: Any) -> dc.Facts:
    """Ridhi in the week of 11-17 December."""
    base: dict[str, Any] = {
        "store": "Ridhi Block Print",
        "today": TODAY,
        "codes": [
            dc.Code("CYBER20", "2026-11-28", False),
            dc.Code("XMAS15", "2026-12-05", False),
            dc.Code("BLACK20", "2026-11-25", False),
            dc.Code("TIMELESS20", "2026-05-13", False),
        ],
        "use": dc.CodeUse(
            587,
            {"CYBER20": 196, "XMAS15": 133, "BLACK20": 24, "TIMELESS20": 5},
            {"CYBER20": 20.0, "XMAS15": 15.0},
        ),
        "home": home(bar(RIDHI_BAR)),
        "now": NOW,
        "before": BEFORE,
        "order_values": [80.0] * 97 + [500.0] * 3,
        "ships_to": ["GB", "US", "AE", "CA"],
    }
    return dc.Facts(**{**base, **kw})


def card(f: dc.Facts, key: str) -> dict[str, Any] | None:
    return next((c for c in dc.decide(f) if c["key"] == key), None)


def need(f: dc.Facts, key: str) -> dict[str, Any]:
    got = card(f, key)
    assert got is not None, f"no {key} card"
    return got


# --------------------------------------------------------------------------------- 1 old codes
def test_finished_sale_codes_are_stopped_and_the_advertised_one_kept() -> None:
    c = need(facts(), "old_codes")
    assert c["title"] == "Stop the old codes CYBER20 and BLACK20"  # most used first
    assert "220 of 587 orders used them" in c["why"] and "Our offer now is XMAS15" in c["why"]
    assert "Cyber Monday and Black Friday are over" in c["why"]
    assert c["sure"] and c["needs_yes"] and c["who"] == "Store team"
    assert c["facts"][0] == "CYBER20: 196 of 587 orders, 20% off on average"
    assert c["facts"][-1].startswith("XMAS15 (the one to keep): 133 of 587")
    assert any("Give XMAS15 an end date" in s for s in c["steps"])


def test_one_old_code_reads_as_one() -> None:
    f = facts(
        codes=[dc.Code("CYBER20", "2026-11-28", False), dc.Code("XMAS15", "2026-12-05", True)]
    )
    c = need(f, "old_codes")
    assert c["title"] == "Stop the old code CYBER20"
    assert "Cyber Monday is over, but this code still works and has no end date" in c["why"]
    assert "used it" in c["why"]
    assert not any("end date now" in s for s in c["steps"])  # XMAS15 has one already


@pytest.mark.parametrize(
    ("today", "over"),
    [(date(2026, 12, 7), False), (date(2026, 12, 8), True), (date(2026, 11, 30), False)],
)
def test_a_sale_code_is_old_only_after_its_sale(today: date, over: bool) -> None:
    assert (dc.past_season("CYBER20", today) is not None) is over


@pytest.mark.parametrize("code", ["BLACKROSE", "COTTON15", "SHOP75", "FREEFALL", "TIMELESS20"])
def test_a_code_without_a_sale_name_is_never_called_finished(code: str) -> None:
    assert dc.past_season(code, TODAY) is None


def test_a_code_with_an_end_date_or_hardly_used_is_left_alone() -> None:
    ends = [dc.Code("CYBER20", "2026-11-28", True), dc.Code("XMAS15", "2026-12-05", False)]
    assert card(facts(codes=ends), "old_codes") is None
    few = dc.CodeUse(587, {"CYBER20": dc.MIN_CODE_ORDERS - 1, "XMAS15": 133}, {})
    assert card(facts(use=few), "old_codes") is None
    enough = dc.CodeUse(587, {"CYBER20": dc.MIN_CODE_ORDERS, "XMAS15": 133}, {})
    assert card(facts(use=enough), "old_codes") is not None


def test_an_older_code_without_a_sale_name_is_not_sure() -> None:
    c = need(facts(), "other_codes")
    assert c["title"] == "Find out who uses TIMELESS20, then stop it if nobody needs it"
    assert not c["sure"] and "on purpose" in c["unsure"]


def test_a_code_newer_than_the_main_one_is_not_called_old() -> None:
    codes = [dc.Code("XMAS15", "2026-12-05", False), dc.Code("VIP25", "2026-12-06", False)]
    f = facts(codes=codes, use=dc.CodeUse(100, {"XMAS15": 20, "VIP25": 20}, {}))
    assert card(f, "other_codes") is None


def test_without_the_homepage_no_code_is_called_the_one_to_keep() -> None:
    f = facts(home=None)
    assert dc.main_code(f) is None
    assert "Our offer now" not in need(f, "old_codes")["why"]
    assert card(f, "other_codes") is None


def test_after_christmas_the_christmas_code_is_the_old_one() -> None:
    f = facts(today=date(2026, 12, 28), home=home(bar(RIDHI_BAR), read_on=date(2026, 12, 28)))
    assert dc.main_code(f) is None
    assert "XMAS15" in need(f, "old_codes")["title"]
    assert dc.main_code(replace(f, today=date(2026, 12, 27))) == "XMAS15"


def test_the_main_code_is_the_most_used_live_one_on_the_homepage() -> None:
    f = facts(home=home(bar("Use code TIMELESS20 or use code XMAS15 or use code GONE50")))
    assert dc.main_code(f) == "XMAS15"


def test_finished_sale_codes_are_found_beside_an_older_main_code() -> None:
    """January: the homepage is back on a code that is older than every sale's."""
    day = date(2027, 1, 10)
    f = facts(today=day, home=home(bar("Use code TIMELESS20"), read_on=day))
    assert dc.main_code(f) == "TIMELESS20"
    assert need(f, "old_codes")["title"] == "Stop the old codes CYBER20, XMAS15 and BLACK20"


def test_a_stopped_code_comes_off_the_homepage_first() -> None:
    day = date(2027, 1, 10)
    f = facts(today=day, home=home(bar("Extra 15% off with code XMAS15"), read_on=day))
    assert need(f, "old_codes")["steps"][0] == (
        "First take it off the homepage: the strip at the top."
    )
    assert "Christmas" in need(f, "past_season")["title"]  # "XMAS15" is a Christmas word too
    assert "First take" not in need(facts(), "old_codes")["steps"][0]


# Per season: its words, its code, and for each month (1st and 20th) whether it is over.
YEAR = {
    "New Year": ("New Year Sale", "NEWYEAR25", "01 11 11 11 11 11 11 11 11 11 10 00"),
    "Valentine's Day": ("Valentine's gifts", "VALENTINE10", "00 01 11 11 11 11 11 11 11 11 11 10"),
    "Mother's Day": ("For Mother's Day", "MOTHERSDAY", "11 11 10 00 01 11 11 11 11 11 11 11"),
    "July 4th": ("4th of July sale", "JULY4", "11 11 11 11 11 00 01 11 11 11 11 11"),
    "Halloween": ("Happy Halloween", "HALLOWEEN5", "11 11 11 11 11 11 11 00 00 00 01 11"),
    "Thanksgiving": (
        "Set your Thanksgiving table",
        "THANKSGIVING10",
        "11 11 11 11 11 11 11 11 00 00 00 11",
    ),
    "Fall": ("New Fall Collection", "FALL10", "11 11 11 11 11 11 11 00 00 00 00 11"),
    "Black Friday": (
        "Black Friday deals",
        "BLACKFRIDAY25",
        "11 11 11 11 11 11 11 11 11 00 00 01",
    ),
    "Cyber Monday": ("Cyber Week", "CYBER20", "11 11 11 11 11 11 11 11 11 00 00 01"),
    "Christmas": ("Christmas Collection", "XMAS15", "11 11 11 11 11 11 00 00 00 00 00 00"),
}


def test_every_season_is_in_the_year_table() -> None:
    assert {s.word for s in dc.SEASONS} == set(YEAR)


@pytest.mark.parametrize("season", list(YEAR))
def test_a_season_is_over_only_between_its_end_and_the_next_one_s_start(season: str) -> None:
    words, code, year = YEAR[season]
    flags = year.replace(" ", "")
    for n, flag in enumerate(flags):
        day = date(2027, n // 2 + 1, 20 if n % 2 else 1)
        got = card(facts(today=day, home=home(bar(words), read_on=day)), "past_season")
        assert (got is not None) is (flag == "1"), (day, words)
        assert dc.past_season(code, day) == (season if flag == "1" else None), (day, code)


def test_a_thank_you_code_is_not_thanksgiving_s() -> None:
    assert dc.past_season("THANKS10", date(2027, 1, 10)) is None


# ----------------------------------------------------------------------------- 4 spend offers
def test_a_spend_offer_far_above_the_average_order_is_taken_off() -> None:
    c = need(facts(), "spend_target")
    assert c["title"] == 'Take "Spend $500" off the homepage'
    assert "average order is $83, so $500 is 6 times that" in c["why"]
    assert "Only 3 of 100 orders reached $500" in c["why"]
    assert '"Spend $110, get $10 off" is a good first amount' in c["steps"][1]


def test_without_a_main_code_the_spend_offer_is_changed_instead() -> None:
    c = need(facts(codes=[]), "spend_target")
    assert c["title"] == 'Change "Spend $500" to "Spend $110, get $10 off"'


def test_a_smaller_spend_offer_is_not_advised_while_discounts_do_not_pay() -> None:
    f = facts(codes=[], before=replace(BEFORE, visits=50_000))
    assert card(f, "discount_return") is not None
    c = need(f, "spend_target")
    assert c["title"] == 'Take "Spend $500" off the homepage'
    assert c["steps"][1].startswith("Put no new offer there for the next 14 days.")


@pytest.mark.parametrize(("amount", "fires"), [(166, False), (167, True)])
def test_far_means_twice_the_average_order(amount: int, fires: bool) -> None:
    f = facts(
        home=home(bar(f"Spend ${amount}, get $10 off")), order_values=[80.0]
    )  # average $83.23
    assert (card(f, "spend_target") is not None) is fires


@pytest.mark.parametrize("values", [None, []])
def test_without_order_values_the_spend_offer_is_not_sure(values: list[float] | None) -> None:
    assert "could not be read" in need(facts(order_values=values), "spend_target")["unsure"]


def test_spend_offers_in_two_parts_are_both_opened() -> None:
    page = home(bar("Spend $500, get $10 off"), part("banner", "Spend $900, get $90 off"))
    step = need(facts(home=page), "spend_target")["steps"][0]
    assert "the strip at the top and part 2 of the homepage" in step


def test_several_spend_offers_are_judged_on_the_lowest() -> None:
    top = bar("Spend $900, Get $135 Off With Code XMAS15 Spend $150, Get $15 Off.")
    assert card(facts(home=home(top)), "spend_target") is None  # $150 is under twice $83
    top = bar("Spend $900, Get $135 Off With Code XMAS15 Spend $700, Get $105 Off.")
    c = need(facts(home=home(top), order_values=[80.0] * 50), "spend_target")
    assert c["title"] == 'Take "Spend $700" and "Spend $900" off the homepage'
    assert "None of the last 50 orders reached $700" in c["why"]


def test_a_spend_offer_shoppers_do_reach_stays() -> None:
    assert card(facts(order_values=[80.0] * 95 + [500.0] * 5), "spend_target") is None
    assert card(facts(order_values=[80.0] * 96 + [500.0] * 4), "spend_target") is not None


def test_free_shipping_from_an_amount_is_not_a_spend_offer() -> None:
    assert dc.spend_offers([bar("Spend $500 and get free shipping")]) == []
    assert dc.spend_offers([bar("Spend $500, and save 10%")])[0][0] == 500


@pytest.mark.parametrize(
    ("average", "want"),
    [(84.49, (110, 10)), (76.2, (100, 10)), (100.0, (130, 15)), (20.0, (30, 5))],
)
def test_the_reachable_amount_and_its_reward(average: float, want: tuple[int, int]) -> None:
    assert dc.reachable(average) == want


def test_too_few_orders_give_no_average_to_judge_by() -> None:
    assert card(facts(now=replace(NOW, orders=dc.MIN_ORDERS - 1)), "spend_target") is None


# ------------------------------------------------------------------------------ 2 many offers
def test_a_second_store_wide_discount_is_taken_off() -> None:
    f = facts(home=home(bar(RIDHI_BAR), part("custom_content", "Enjoy 45% Off Site Wide")))
    c = need(f, "many_offers")
    assert c["title"] == 'Take "45% off" off the homepage'
    assert '"up to 70% off" and the code XMAS15' in c["why"]
    assert "open part 2 of the homepage" in c["steps"][0]


def test_one_sale_and_its_code_are_not_many_offers() -> None:
    """The spend offer's 10% and XMAS15's own 15% are not further store-wide offers."""
    assert card(facts(), "many_offers") is None


def test_a_product_list_s_percent_is_not_an_offer_of_the_store() -> None:
    f = facts(home=home(bar(RIDHI_BAR), part("best_sellers", "Bestseller 45% off")))
    assert card(f, "many_offers") is None


def test_with_no_main_offer_the_choice_is_not_sure() -> None:
    f = facts(home=home(bar("20% off sitewide"), part("banner", "30% off everything")))
    c = need(f, "many_offers")
    assert c["title"] == 'Take "30% off" off the homepage' and not c["sure"]


@pytest.mark.parametrize(
    "heading",
    [
        "Join us and get 10% off your first order",
        "Use code XMAS15 and save 15%",
        "Extra 15% off sitewide with XMAS15",
        "Quilts up to 50% off",
        "30% off quilts",
        "Spend $500 - Get 10% off",
        "Spend $500: Get 10% off",
        "Get 10% off when you spend $500",
        "10% off orders over $500",
    ],
)
def test_other_percents_are_not_a_second_store_wide_offer(heading: str) -> None:
    f = facts(home=home(bar(RIDHI_BAR), part("custom_content", heading)))
    assert card(f, "many_offers") is None


def test_the_main_code_s_real_percent_is_used_when_its_name_has_none() -> None:
    far = "Extra 20% off sitewide for every room of your home this week only. With code FESTIVE"
    codes = [dc.Code("FESTIVE", "2026-12-05", False)]
    use = dc.CodeUse(100, {"FESTIVE": 50}, {"FESTIVE": 20.0})
    assert card(facts(codes=codes, use=use, home=home(bar(far))), "many_offers") is None


def test_an_old_homepage_read_makes_homepage_orders_not_sure() -> None:
    old = TODAY - timedelta(days=dc.HOME_OLD_DAYS + 1)
    page = home(bar(RIDHI_BAR), part("custom_content", "Enjoy 45% Off Site Wide"), read_on=old)
    f = facts(home=page)
    for key in ("old_codes", "spend_target", "many_offers"):
        assert "last read on 9 Dec" in need(f, key)["unsure"], key


# --------------------------------------------------------------------------------- 3 discounts
def test_more_discount_without_more_sales_per_visit() -> None:
    flat = replace(BEFORE, visits=50_000)  # $3.00 a visit before and now
    c = need(facts(before=flat), "discount_return")
    assert "$38,000 in discounts, up from $18,000" in c["why"]
    # the first sentence is all the card shows until it is opened, so the result is in it
    assert "$3.00" in c["why"].split(". ")[0]
    assert c["title"].endswith("XMAS15 is enough") and not c["sure"] and c["who"] == "Manager"


def test_a_visit_that_earns_more_needs_no_decision() -> None:
    assert card(facts(), "discount_return") is None  # Ridhi: $2.50 before, $3.00 now


@pytest.mark.parametrize(
    "change",
    [
        {"discounts": 3_200_000},  # up by less than a fifth
        {"orders": dc.MIN_ORDERS - 1},
        {"visits": dc.MIN_VISITS - 1, "net": 1},
        {"discounts": 0},
    ],
)
def test_small_or_thin_changes_are_not_judged(change: dict[str, int]) -> None:
    flat = replace(BEFORE, visits=50_000)
    assert card(facts(before=replace(flat, **change)), "discount_return") is None


@pytest.mark.parametrize(("net", "fires"), [(15_299_000, True), (15_300_000, False)])
def test_two_percent_more_per_visit_is_better(net: int, fires: bool) -> None:
    f = facts(before=replace(BEFORE, visits=50_000), now=replace(NOW, net=net))
    assert (card(f, "discount_return") is not None) is fires


# ------------------------------------------------------------------------------ 5 wrong words
def test_worldwide_shipping_against_the_countries_we_ship_to() -> None:
    c = need(facts(), "shipping_words")
    assert c["title"] == "Say where we really ship: the US, Canada, the UAE and the UK"
    assert 'says "Free Worldwide Shipping"' in c["why"] and not c["needs_yes"]


@pytest.mark.parametrize(
    "text",
    [
        "Free Shipping 50,000+ Happy Customers worldwide",
        "Fast Delivery Worldwide Customers Love Us",
        "Free shipping",
    ],
)
def test_other_uses_of_worldwide_are_not_a_shipping_promise(text: str) -> None:
    assert card(facts(home=home(bar(text))), "shipping_words") is None


def test_free_shipping_is_not_promised_when_the_page_does_not() -> None:
    f = facts(home=home(bar("We ship worldwide. Free US shipping over $100")))
    step = need(f, "shipping_words")["steps"][0]
    assert '"We ship to the US, Canada, the UAE and the UK"' in step and "Free" not in step
    assert '"Free shipping to the US' in need(facts(), "shipping_words")["steps"][0]


def test_a_store_that_ships_almost_everywhere_may_say_worldwide() -> None:
    many = [f"{a}{b}" for a in "ABCDEFGHIJ" for b in "ABCDEFGHIJ"]
    assert card(facts(ships_to=many), "shipping_words") is None
    assert "99 countries" in need(facts(ships_to=many[:99]), "shipping_words")["title"]
    assert card(facts(ships_to=None), "shipping_words") is None


def test_words_of_a_season_that_is_over() -> None:
    head = "Collections for Your Fall and Thanksgiving Celebration"
    f = facts(home=home(bar(RIDHI_BAR), part("collection_list", head)))
    c = need(f, "past_season")
    assert c["title"] == "Change the Thanksgiving and Fall words on the homepage"
    assert c["why"].count(head) == 1 and c["why"].startswith("Part 2 of the homepage says")
    assert card(replace(f, today=date(2026, 11, 20)), "past_season") is None


@pytest.mark.parametrize("kind", ["reviews", "journal", "best_sellers"])
def test_reviews_articles_and_products_may_name_any_season(kind: str) -> None:
    f = facts(home=home(bar(RIDHI_BAR), part(kind, "Lovely for Thanksgiving")))
    assert card(f, "past_season") is None


def test_an_old_homepage_read_is_not_sure() -> None:
    old = facts(home=home(bar(RIDHI_BAR), read_on=TODAY - timedelta(days=dc.HOME_OLD_DAYS + 1)))
    assert "last read on 9 Dec" in need(old, "shipping_words")["unsure"]
    young = facts(home=home(bar(RIDHI_BAR), read_on=TODAY - timedelta(days=dc.HOME_OLD_DAYS)))
    assert need(young, "shipping_words")["sure"]


# ------------------------------------------------------------------------------- all together
def test_sure_decisions_come_first_and_nothing_known_gives_none() -> None:
    got = [c["key"] for c in dc.decide(facts())]
    assert got == ["old_codes", "spend_target", "shipping_words", "other_codes"]
    assert dc.decide(dc.Facts(store="Ridhi Block Print", today=TODAY)) == []


def test_the_message_can_be_sent_as_it_is() -> None:
    sure, unsure = need(facts(), "old_codes")["message"], need(facts(), "other_codes")["message"]
    assert sure.startswith("Ridhi Block Print: Stop the old codes CYBER20 and BLACK20\n\nWhy: ")
    assert "\n1. In Shopify, open Discounts" in sure
    assert sure.endswith("Please reply yes or no before anyone changes it.")
    assert "Not sure yet: " in unsure and "Not sure yet" not in sure
    assert "reply yes" not in need(facts(), "shipping_words")["message"]


def test_what_is_too_thin_or_too_old_to_judge_is_said() -> None:
    assert dc.not_judged(facts()) == []
    old = home(bar("Hello"), read_on=TODAY - timedelta(days=20))
    few = replace(NOW, orders=dc.MIN_ORDERS - 1)
    got = dc.not_judged(facts(home=old, now=few))
    assert got[0] == "today's homepage (last read on 28 Nov)"
    assert "names no code" in got[1] and "too few orders" in got[2]
    assert "too few visits" in dc.not_judged(facts(now=replace(NOW, visits=0)))[0]


# -------------------------------------------------------------------------------- the reading
def together(*calls: Any) -> list[Any]:
    return [c() for c in calls]


def order(day: str, subtotal: float, discounts: float, cancelled: bool = False) -> data.Order:
    at = datetime.fromisoformat(day).replace(tzinfo=NY).astimezone(UTC)
    return data.Order(
        id=1,
        name="#1",
        placed_at=at,
        cancelled_at=at if cancelled else None,
        financial_status="paid",
        currency="USD",
        total=subtotal,
        subtotal=subtotal,
        discounts=discounts,
        shipping=0.0,
        tax=0.0,
        refunded=0.0,
    )


@pytest.fixture
def sources(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Every source answers; a test changes one."""
    seen: dict[str, Any] = {"read_at": "2026-12-18T03:00:00+00:00"}  # the 17th in New York
    live = [
        {"code": "cyber20", "codes_count": 1, "starts_at": "2026-11-28T05:00:00Z", "ends_at": None},
        {"code": "SOON10", "codes_count": 1, "starts_at": None, "ends_at": "2026-12-31T05:00:00Z"},
        {"code": "ONE", "codes_count": 1, "usage_limit": 1},
    ]

    def sales(store: str, first: date, last: date) -> dict[str, dict[str, float]]:
        seen["sales"] = (first, last)
        days = [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]
        row = {"orders": 10.0, "gross": 1000.0, "discounts": -100.0, "net": 850.0}
        return {d: {**row, "orders": 20.0} if d >= "2026-11-20" else row for d in days}

    def visits(store: str, first: date, last: date, today: date) -> list[dict[str, Any]]:
        return [{"date": "2026-11-19", "sessions": 70}, {"date": "2026-11-20", "sessions": 90}]

    def codes(store: str, week: Any, base: Any) -> dict[str, Any]:
        seen["week"] = (week, base)
        row = {"code": "CYBER20", "orders": 7, "discount_pct": 20.0}
        return {"total_orders": 50, "codes": [row]}

    def select(table: str, params: Any, limit: int) -> Any:
        seen["home_query"] = dict(params)
        rows = [{"read_at": seen["read_at"], "sections": [bar("Hello")]}]
        return SimpleNamespace(rows=rows)

    monkeypatch.setattr(dc.shopify, "live_discounts", lambda store: live)
    monkeypatch.setattr(dc.shopify, "ships_to", lambda store: ["US"])
    site = dc.SiteFacts("", 20, 0)
    monkeypatch.setattr(dc.store_gaps, "read_site", lambda store, today: site)
    seen["flow"], seen["payments"] = pa.OrderFlow(None), pa.PaymentReport(None)
    monkeypatch.setattr(pa, "read_orders", lambda store, tz: seen["flow"])
    monkeypatch.setattr(pa, "read_payments", lambda store, tz, today: seen["payments"])
    monkeypatch.setattr(dc.products, "discount_codes", codes)
    monkeypatch.setattr(dc.conversion, "sales_daily", sales)
    monkeypatch.setattr(dc.conversion, "daily_between", visits)
    monkeypatch.setattr(dc, "cro_client", lambda: SimpleNamespace(select=select))
    monkeypatch.setattr(dc, "is_new_db", lambda c: True)
    monkeypatch.setattr(dc.data, "store_row", lambda store, c: {"id": "s1"})
    orders = [
        order("2026-11-19T23:59", 1.0, 0.0),  # the day before the 28 days
        order("2026-11-20T00:00", 90.0, 10.0),
        order("2026-12-17T23:59", 50.0, 0.0),
        order("2026-12-18T00:00", 2.0, 0.0),  # today
        order("2026-12-01T12:00", 3.0, 0.0, cancelled=True),
    ]
    snap = SimpleNamespace(orders=orders)
    monkeypatch.setattr(dc.data, "snapshot_since", lambda store, since: snap)
    return seen


def test_the_facts_are_read_for_complete_store_days(sources: dict[str, Any]) -> None:
    f, missing = dc.read_facts("RBP", NY, TODAY, together)
    assert missing == [] and f.store == "Ridhi Block Print"
    assert f.code == "RBP" and f.site == dc.SiteFacts("", 20, 0)
    assert f.flow is sources["flow"] and f.payments is sources["payments"]
    assert sources["week"] == ((date(2026, 12, 11), date(2026, 12, 17)), None)
    assert sources["sales"] == (date(2026, 10, 23), date(2026, 12, 17))
    assert f.codes == [dc.Code("CYBER20", "2026-11-28", False), dc.Code("SOON10", "", True)]
    assert f.now and f.before
    assert (f.now.orders, f.before.orders) == (28 * 20, 28 * 10)
    assert (f.now.visits, f.before.visits) == (90, 70)
    assert (f.now.paid, f.now.discounts) == (28 * 90_000, 28 * 10_000)
    assert f.order_values == [100.0, 50.0]  # before the discount; cancelled and other days out
    assert f.home and f.home.read_on == date(2026, 12, 17)
    assert sources["home_query"]["is_ours"] == "eq.true"
    assert sources["home_query"]["status"] == "eq.read"


@pytest.mark.parametrize(
    ("read", "name", "left"),
    [
        ("read_orders", "orders of the last hours", "payments"),
        ("read_payments", "failed payments", "flow"),
    ],
)
def test_one_payment_alert_works_without_the_other(
    sources: dict[str, Any], monkeypatch: pytest.MonkeyPatch, read: str, name: str, left: str
) -> None:
    def down(*args: Any) -> Any:
        raise RuntimeError("503")

    monkeypatch.setattr(pa, read, down)
    f, missing = dc.read_facts("RBP", NY, TODAY, together)
    assert missing == [name] and getattr(f, left) is sources[left]


def test_a_source_that_fails_is_named_and_the_rest_still_counts(
    sources: dict[str, Any], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def down(store: str) -> Any:
        raise RuntimeError("Shopify 503")

    monkeypatch.setattr(dc.shopify, "live_discounts", down)
    sources["read_at"] = "2026-11-20T12:00:00+00:00"  # four weeks old: not used
    out = dc.decisions("RBP", NY, TODAY, together)
    assert out["not_checked"][:2] == ["live discount codes", "our homepage"]
    assert out["complete"] is False and "Shopify 503" in caplog.text


@pytest.mark.parametrize(("day", "used"), [("2026-11-27", True), ("2026-11-26", False)])
def test_a_homepage_read_is_used_for_three_weeks(
    sources: dict[str, Any], day: str, used: bool
) -> None:
    sources["read_at"] = f"{day}T12:00:00+00:00"
    f, _ = dc.read_facts("RBP", NY, TODAY, together)
    assert (f.home is not None) is used


def test_shopify_is_asked_for_the_end_date_and_the_countries() -> None:
    node = {"codeDiscount": {"endsAt": "2026-12-31T05:00:00Z", "codes": {"nodes": []}}}
    assert "endsAt" in shopify.LIVE_CODES_QUERY
    assert shopify.live_discount(node)["ends_at"] == "2026-12-31T05:00:00Z"
    asked: list[str] = []

    def gql(query: str, variables: Any = None) -> dict[str, Any]:
        asked.append(query)
        return {"shop": {"shipsToCountries": ["US", "CA"]}}

    assert shopify.ships_to("RBP", gql) == ["US", "CA"]
    assert "mutation" not in asked[0]


# --------------------------------------------------------------------------------- the switch
@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    data.forget_reads()
    calls: list[str] = []
    monkeypatch.setattr(
        cro_service, "_ctx", lambda b: ("RBP", NY, datetime(2026, 12, 18, 4, tzinfo=UTC))
    )

    def fake(store: str, tz: ZoneInfo, today: date, run: Any) -> dict[str, Any]:
        calls.append(today.isoformat())
        first = len(calls) == 1
        missing = ["our homepage"] if first else []
        done = not first
        return {"on": True, "decisions": [], "not_checked": missing, "complete": done}

    monkeypatch.setattr(cro_service.decisions, "decisions", fake)
    monkeypatch.setattr(cro_service.data, "rec_statuses", lambda store: {})
    return calls


def test_switched_off_nothing_is_read(served: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CRO_DECISIONS", raising=False)
    assert cro_service.decisions_part("ridhi") == {"on": False}
    assert served == []


def test_a_full_answer_is_kept_and_a_part_one_is_not(
    served: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CRO_DECISIONS", "on")
    assert cro_service.decisions_part("ridhi")["not_checked"] == ["our homepage"]
    assert cro_service.decisions_part("ridhi")["not_checked"] == []  # read again, now full
    cro_service.decisions_part("ridhi")
    assert served == ["2026-12-17", "2026-12-17"]  # 4:00 UTC is still the 17th in New York
    data.forget_reads()


def test_the_route_needs_view_access(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []
    monkeypatch.setattr(cro_api, "require_perm", lambda request, perm: asked.append(perm))
    monkeypatch.setattr(cro_api.service, "decisions_part", lambda brand: {"on": True, "b": brand})
    assert cro_api.decisions_part(None, "cpc") == {"on": True, "b": "cpc"}  # type: ignore[arg-type]
    assert asked == ["view"]

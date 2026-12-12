"""CRO Homepage ideas, "They do it, we don't" (cro/homepage_signals.py, owner 12 Dec 2026): the ten
signals read from stored homepage sections, and the gap count against the watched brands. The words
are taken from the homepages read on 12 Dec 2026. Pure functions: no network, no database.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

from flowmerce.modules.cro import homepage_signals as hs


def sec(
    text: str = "",
    *,
    role: str = "section",
    kind: str = "rich_text",
    headings: list[str] | None = None,
    buttons: list[str] | None = None,
    prices: list[str] | None = None,
) -> dict[str, Any]:
    """One stored section as homepage_read.parse keeps it."""
    return {
        "id": f"shopify-section-{kind}",
        "kind": kind,
        "role": role,
        "headings": headings or [],
        "buttons": buttons or [],
        "prices": prices or [],
        "images": 1,
        "text": text,
    }


def bar(text: str) -> dict[str, Any]:
    return sec(text, role="top_bar", kind="announcement-bar")


def found(sections: list[dict[str, Any]], key: str) -> dict[str, Any] | None:
    return hs.signals(sections)[key]


# ----------------------------------------------------------------------------- each signal
@pytest.mark.parametrize(
    "words",
    [
        # August Table
        "Free napkin set with any $100+ order · Order by Dec 14 for Christmas delivery",
        "ORDER BY 12/16 TO ARRIVE BY CHRISTMAS",  # Furbish Studio
        "Order by December 17th for Christmas Delivery",  # Juliska
        "Holiday Shipping Cut Off For guaranteed delivery by Christmas",  # Kim Seybert
        "Get Gifts in Time for Christmas Order by 12/19 at 6 AM PT",  # Pottery Barn
        "Christmas Standard Shipping - Order by Dec. 14",  # Pomegranate
        "Order now to receive your package in time for the holidays.",
        "See our shipping deadlines",
        "Order by: 12/14",
        "Christmas delivery cut-off: Dec 15",
        "Last day to order for Christmas delivery",
    ],
)
def test_order_by_date_is_found(words: str) -> None:
    hit = found([bar(words), sec("Shop")], "order_by")
    assert hit is not None and hit["top_bar"] is True and hit["at"] == 1


@pytest.mark.parametrize(
    "words",
    [
        "PRE-CHRISTMAS SALE EXTRA 15% OFF: XMAS15 24 Hrs : 00 Mins",  # Ridhi: a countdown, no date
        "Free shipping by Christmas on all orders",
        "Order now",
        "Sort by price",
    ],
)
def test_no_order_by_date(words: str) -> None:
    assert found([bar(words)], "order_by") is None


def test_gift_card_and_gift_guide_are_apart() -> None:
    # Pomegranate's last section: a gift card is not a gift guide.
    s = [sec("Free shipping on orders over $150 New styles Pom Perks Rewards Gift cards")]
    assert found(s, "gift_card") is not None
    assert found(s, "gift_guide") is None
    guide = [sec("The 2026 Holiday Gift Guide Gifts for Every Table")]
    assert found(guide, "gift_guide") is not None
    assert found(guide, "gift_card") is None
    assert found([sec("Too late to ship? Give an e-gift card.")], "gift_card") is not None
    assert found([sec("Gifting Made Easy: our favorite finds under $50")], "gift_guide") is not None


def test_shop_the_look_in_buttons() -> None:
    colors = sec(
        "Bring Color to the Table",
        kind="colors",
        buttons=["Dark Salmon Pink Collection 13 pieces Shop the look Shop"],
    )
    assert found([colors], "shop_look") is not None
    assert found([sec("Shop by Room Dining Room Bedroom")], "shop_look") is None


def test_heading_on_the_first_screen() -> None:
    ridhi = [
        bar("SALE"),
        sec("", kind="hero"),
        sec("Shop by Categories", headings=["Shop by Categories"]),
    ]
    assert found(ridhi, "hero_heading") is None  # our hero: a picture, no words
    robshaw = [
        bar("FREE GROUND SHIPPING"),
        sec("A Fresh Take on White", kind="slideshow", headings=["A Fresh Take on White"]),
    ]
    hit = found(robshaw, "hero_heading")
    assert hit is not None and hit["words"] == "A Fresh Take on White" and hit["at"] == 2
    assert found([sec("x", headings=["  "])], "hero_heading") is None
    no_bar = [sec("Hand-printed linens", headings=["Hand-printed linens for the table"])]
    assert found(no_bar, "hero_heading") is not None


def test_craft_counts_only_near_the_top() -> None:
    late = [
        bar("Sale"),
        sec("hero"),
        sec("trust"),
        sec("categories"),
        sec("Handcrafted pieces for the holidays", kind="banners"),
    ]
    assert found(late, "craft_top") is None  # Ridhi: the 4th section after the top bar
    early = [bar("Sale"), sec("hero"), sec("trust"), sec("Block-printed by hand in India")]
    hit = found(early, "craft_top")
    assert hit is not None and hit["at"] == 4
    assert (
        found([bar("Hand-drawn patterns, hand block printed in Jaipur")], "craft_top") is not None
    )
    assert found([sec("Made in India by artisans")], "craft_top") is not None
    assert found([sec("Aircraft and handbags")], "craft_top") is None


def test_rating_is_the_store_not_one_product() -> None:
    trust = sec("100% Cotton 4.9/5 Rating 2,265 Reviews 90-day returns", kind="trust")
    assert found([trust], "rating") is not None
    grid = sec(
        "Best Sellers 45% off 4.5 out of 5 stars, 14 reviews $36.99",
        kind="best_sellers",
        prices=["$36.99", "$67.25", "$97.99"],
    )
    assert found([grid], "rating") is None
    assert found([sec("Over 2,000 5-Star Reviews From Pattern Lovers")], "rating") is not None
    assert found([sec("More than 12,000 positive reviews")], "rating") is not None
    assert found([sec("Customer Reviews I love the napkins")], "rating") is None
    assert found([sec("Sale ends 1/5, 3/5 sold")], "rating") is None  # dates, not ratings
    assert found([sec("Customers rate us 4.9/5 based on 2265 reviews.")], "rating") is not None
    assert found([sec("175k+ 5-star reviews don't lie")], "rating") is not None
    assert found([sec("10K+ reviews")], "rating") is not None
    assert found([sec("Rated 4.9 stars by our customers")], "rating") is not None
    assert (
        found([sec("\u2605\u2605\u2605\u2605\u2605 Love it - Sarah")], "rating") is None
    )  # one review


@pytest.mark.parametrize(
    ("words", "shown"),
    [
        ("Free napkin set with any $100+ order", True),
        ("Gift with purchase over $75", True),
        ("A free gift in every box", True),
        ("Free shipping with any order", False),
        ("FREE Ground SHIPPING ON ALL ORDERS OVER $250", False),
        ("Free returns with every order", False),
        ("Spend $500, Get 10% Off", False),
        ("25% off Paper Goods with Purchase", False),
        # reviewer, 12 Dec 2026: a service before "with" is no gift
        ("Free express shipping with your order", False),
        ("free UPS shipping with every order", False),
        ("free international shipping with every order", False),
        ("Free next-day delivery with orders over $200", False),
        ("Free gift wrapping with every order", False),
        ("Free Monogramming with every purchase", False),
    ],
)
def test_free_gift(words: str, shown: bool) -> None:
    assert (found([bar(words)], "free_gift") is not None) is shown


def test_loyalty_and_press() -> None:
    assert found([bar("Double Points Weekend 2X points")], "loyalty") is not None
    assert found([sec("Earn 10% in rewards with a Pottery Barn Visa")], "loyalty") is not None
    assert found([sec("A rewarding gift")], "loyalty") is None
    assert found([sec("Pom Perks Rewards Gift cards")], "loyalty") is not None
    assert found([sec("Join our rewards club")], "loyalty") is not None
    for words in (
        "It's time to reward yourself",
        "The perks of linen",
        "Talking points",
        "Points of view",
        "Rewards of a slow morning",
    ):
        assert found([sec(words)], "loyalty") is None, words
    assert found([sec("Featured in our new collection")], "press") is None
    assert found([sec("Featured on our blog")], "press") is None
    assert found([sec("Featured in Vogue")], "press") is not None
    assert found([sec("Recognized By", headings=["Recognized By"])], "press") is not None
    assert found([sec("As Seen In")], "press") is not None
    assert found([sec("Featured on")], "press") is not None
    assert found([sec("Press and hold")], "press") is None


def test_words_and_place_are_kept() -> None:
    long = "x " * 60 + "Order by Dec 14 for Christmas delivery" + " y" * 60
    hit = found([sec("hero"), sec(long)], "order_by")
    assert hit is not None
    assert hit["at"] == 2 and hit["top_bar"] is False
    assert hit["words"].startswith("\u2026") and hit["words"].endswith("\u2026")
    assert "Order by Dec 14" in hit["words"] and len(hit["words"]) < 140


def test_first_section_wins() -> None:
    s = [sec("hero"), sec("Gift cards", kind="a"), sec("Gift card sale", kind="b")]
    hit = found(s, "gift_card")
    assert hit is not None and hit["at"] == 2


def test_empty_page() -> None:
    assert hs.signals([]) == {s.key: None for s in hs.SIGNALS}
    assert hs.signals([bar("")]) == {s.key: None for s in hs.SIGNALS}


# ----------------------------------------------------------------------------- the gap count
def view(
    site: str, sections: list[dict[str, Any]], *, ours: bool = False, status: str = "read"
) -> dict[str, Any]:
    return {
        "site": site,
        "is_ours": ours,
        "status": status,
        "week_start": "2026-12-07",
        "signals": hs.signals(sections) if status == "read" else {},
    }


RIDHI = [bar("PRE-CHRISTMAS SALE 70% OFF"), sec("", kind="hero"), sec("4.9/5 Rating 2,265 Reviews")]
POM = [
    bar("Christmas Standard Shipping - Order by Dec. 14"),
    sec("Gifts for Every Table", headings=["Gifts for Every Table"]),
    sec("Pom Perks Rewards Gift cards"),
]
AUGUST = [
    bar("Order by Dec 14 for Christmas delivery"),
    sec("Hand-printed linens", headings=["Hand-printed linens for the table you'll remember"]),
]


def test_gaps_come_first_most_brands_first() -> None:
    g = hs.gaps(
        [view("ridhi.com", RIDHI, ours=True), view("pom.com", POM), view("august.com", AUGUST)]
    )
    keys = [r["key"] for r in g["rows"]]
    assert keys[:2] == ["order_by", "hero_heading"]  # two brands each, in SIGNALS order
    assert [r["key"] for r in g["rows"] if r["gap"]] == keys[: g["gaps"]]
    assert g["gaps"] == 6  # order_by, hero_heading, gift_card, gift_guide, craft_top, loyalty
    order_by = g["rows"][0]
    assert [b["site"] for b in order_by["brands"]] == ["pom.com", "august.com"]
    assert order_by["brands"][0]["words"].startswith("Christmas Standard Shipping")
    rating = next(r for r in g["rows"] if r["key"] == "rating")
    assert rating["ours"] is not None and rating["brands"] == [] and rating["gap"] is False
    assert keys.index("rating") > keys.index("loyalty")  # ours alone, after the gaps
    assert keys[-1] in ("shop_look", "free_gift", "press")  # nobody shows it: last
    assert g["read"] == 2 and g["ours_read"] is True and g["weeks"] == ["2026-12-07"]


def test_unread_sites_do_not_count() -> None:
    g = hs.gaps(
        [
            view("ridhi.com", RIDHI, ours=True),
            view("pom.com", POM, status="refused"),
            view("august.com", AUGUST, status="failed"),
        ]
    )
    assert g["read"] == 0 and g["gaps"] == 0
    assert all(r["brands"] == [] for r in g["rows"])


def test_no_gap_without_our_own_read() -> None:
    # Our homepage not read: their signals still show, but nothing is called a gap.
    g = hs.gaps([view("ridhi.com", RIDHI, ours=True, status="failed"), view("pom.com", POM)])
    assert g["ours_read"] is False and g["gaps"] == 0
    assert all(r["ours"] is None for r in g["rows"])
    assert g["rows"][0]["brands"]


def test_our_old_signals_are_not_used_when_this_read_failed() -> None:
    ours = {**view("ridhi.com", RIDHI, ours=True), "status": "failed"}
    assert ours["signals"]["rating"] is not None  # left over from an earlier shape of the row
    g = hs.gaps([ours, view("pom.com", POM)])
    assert all(r["ours"] is None for r in g["rows"])


def test_gaps_with_nothing() -> None:
    g = hs.gaps([])
    assert g["read"] == 0 and g["gaps"] == 0 and g["ours_read"] is False
    assert [r["key"] for r in g["rows"]] == [s.key for s in hs.SIGNALS]


def test_every_signal_says_in_plain_words_why_and_what_to_do() -> None:
    for signal in hs.SIGNALS:
        assert signal.label and signal.hint and signal.todo, signal.key
        # no inside words such as "section 7" or "top_bar"
        assert not re.search(r"section \d|_", signal.hint + signal.todo), signal.key
    rows = hs.gaps(
        [view("ours.example", RIDHI, ours=True), view("a.example", [sec("As seen in Vogue")])]
    )
    press = next(r for r in rows["rows"] if r["key"] == "press")
    assert press["todo"] == next(x.todo for x in hs.SIGNALS if x.key == "press")

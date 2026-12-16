"""Matching designs on Bundles (owner, 16 Dec 2026; docs/plans/cro-basket-analysis.md phase 2,
CRO_BASKET_DESIGNS): the design name read from real titles of both stores, and the orders with two
products in one design. No network."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import data, designs, products, service
from flowmerce.modules.cro.data import Line, Order, Snapshot
from flowmerce.modules.cro.periods import days_window

NY = ZoneInfo("America/New_York")
NOV = days_window(date(2026, 11, 1), date(2026, 11, 30), NY)  # ends on the last day of a month
NOW = datetime(2026, 12, 2, tzinfo=UTC)

QUILT = (1, "Dark Salmon Pink Quilt")
COVER = (2, "Dark Salmon Pink Bed Pillow Cover")
CLOTH = (3, "Cotton Block Print Tablecloth – Autumn Vine")
NAPKINS = (4, "Cotton Embroidery Napkins - Autumn Vine")
ROUND = (5, "Round Block Print Tablecloth – Autumn Vine")
MIXED = (6, "Mixed Border Napkins")


# ------------------------------------------------------------------------------- the name
@pytest.mark.parametrize(
    ("title", "name"),
    [
        ("Cotton Block Print Tablecloth – Autumn Vine", "Autumn Vine"),  # CPC, en dash
        ("Cotton Cloth Napkins - Agate Green", "Agate Green"),  # CPC, hyphen
        ("Quilt - Citrine Yellow", "Citrine Yellow"),
        ("Chair Cushions - Emerald Green (Pack of 2)", "Emerald Green"),
        ("Quilt - Agate Green & Emerald Green Reversible", "Agate Green & Emerald Green"),
        ("Block Print Cotton Scallop Tablecloth - Slate Blue Stripe", "Slate Blue Stripe"),
        ("Dark Salmon Pink Quilt", "Dark Salmon Pink"),  # Ridhi, no dash
        ("Dark Salmon Pink Bed Pillow Cover", "Dark Salmon Pink"),
        ("Columbia Blue Piping Pillow Cover", "Columbia Blue"),
        ("Ruby Red Stripe With Red Scallop Pipping Round Tablecloth", "Ruby Red Stripe"),
        ("Garnet Red Square & Rectangle Tablecloth", "Garnet Red"),
        ("Biscotti Yellow square & Rectangle Tablecloth", "Biscotti Yellow"),
        ("Ruby Red Stripe Embroidery Napkins", "Ruby Red Stripe"),
        ("Asparagus Green Plain Napkins", "Asparagus Green"),  # plain napkins keep their colour
        ("Slate Blue Stripe Round / Square / Rectangle / Placemats", "Slate Blue Stripe"),
        ("Asparagus Green Tissue Box Cover", "Asparagus Green"),
        ("Pigeon Blue and Flamingo Pink Round Tablecloth", "Pigeon Blue & Flamingo Pink"),
        ('Olive Green  Hand Block Printed 100% Cotton Napkins18x18"', "Olive Green"),
        ("Quilted Cosmetic Bag - Basil Green", "Basil Green"),
        ("Cotton Printed Tablecloth - Amber Fleur-De-Lis", "Amber Fleur-de-lis"),
        # set counts, sizes and glued hyphens (reviewer, 16 Dec 2026; the first two are real titles)
        ("100% Cotton Heart Hanging Ornaments, Set of 4", "Heart"),
        ("100% Cotton Christmas Hanging Ornaments - Set of 4", "Christmas"),
        ("Block Print Desk Organizer Set of 3 - Asparagus Green", "Asparagus Green"),
        ("Rectangle 100% Cotton Reversible Placemat Set – Yellow Citrine", "Yellow Citrine"),
        ("Boho Cotton Pillow Covers - Indigo Blue (Set of 2)", "Indigo Blue"),
        ("Rose Vine Napkin Set", "Rose Vine"),
        ("Rose Vine Placemats Set of 6", "Rose Vine"),
        ("Rose Vine Tablecloth - Large", "Rose Vine"),
        ("Rose Vine Tablecloth - 60x90", "Rose Vine"),
        ("Embroidered Napkins-Rose Vine", "Rose Vine"),
        ("Queen Blue Quilt", "Queen Blue"),  # a size word inside a print name stays
        ("Tablecloth - Rose Vine - 60x90", "Rose Vine"),  # two dashes (reviewer, 16 Dec 2026)
        ("Quilt - Agate Green - King", "Agate Green"),
        ("Embroidered Napkins-Rose Vine - Set of 4", "Rose Vine"),
    ],
)
def test_the_design_is_read_from_real_titles(title: str, name: str) -> None:
    assert designs.design_name(designs.design_words(title)).lower() == name.lower()


@pytest.mark.parametrize(
    "title",
    [
        "Ridhi Mix Hand Block Print Cotton Kitchen Towels",
        "Mixed Border Napkins",
        "Assorted Plain Napkins",
        "Multi Colored Plain Napkins",
        "White Bed Pillow Insert - Twin/Queen/King",
        "Cotton Cloth Napkins - Mixed Prints",
        "Custom listing for a shopper",
        "Cotton Tablecloth",  # only product words
        "Block Print Desk Organizer Set of 3",  # reviewer, 16 Dec 2026
        "Cotton Napkins - Set of 6",
        "Large Tablecloth",
        "",
    ],
)
def test_mixed_plain_custom_and_insert_products_have_no_design(title: str) -> None:
    assert designs.design_words(title) == ()


def test_one_design_whatever_the_word_order_or_the_joining_word() -> None:
    def key(t: str) -> str:
        return designs.design_key(designs.design_words(t))

    assert key("Quilt - Citrine Yellow") == key("Cotton Block Print Tablecloth – Yellow Citrine")
    assert key("Apple Red & green Square & Rectangle Tablecloth") == key(
        "Apple Red and Green Round / Square / Rectangle / Placemats"
    )
    assert key("Garnet Red Round Tablecloth") != key("Garnet Blue Round Tablecloth")


# ---------------------------------------------------------------------------- the figures
def at(day: int, hour: int = 12, minute: int = 0, month: int = 11) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=NY).astimezone(UTC)


def order(oid: int, when: datetime, *, cancelled: bool = False) -> Order:
    return Order(oid, f"#{oid}", when, when if cancelled else None, "paid", "USD",
                 100.0, 100.0, 0.0, 0.0, 0.0, 0.0)  # fmt: skip


def shop(*baskets_: tuple[tuple[int, str], ...], when: datetime | None = None) -> Snapshot:
    """One order per basket of (product id, title), each line 1 x $50."""
    orders, lines = [], []
    for oid, items in enumerate(baskets_, start=1):
        placed = when or at(10)
        orders.append(order(oid, placed))
        lines += [Line(oid, placed, pid, title, "", "", 1, 50.0) for pid, title in items]
    return snapshot(orders, lines)


def snapshot(orders: list[Order], lines: list[Line]) -> Snapshot:
    return Snapshot("RBP", tuple(orders), tuple(lines), NOW, NOW - timedelta(days=63))


def run(snap: Snapshot) -> dict[str, Any]:
    return designs.matching(snap, NOV, products.category)


def test_no_orders_gives_zeros_and_no_share() -> None:
    out = run(snapshot([], []))
    assert out["orders"] == out["multi_product_orders"] == out["matching_orders"] == 0
    assert out["share"] is None and out["named_line_share"] is None and out["designs"] == []


def test_an_order_with_two_products_of_one_print_is_matching() -> None:
    out = run(shop((QUILT, COVER), (CLOTH, QUILT), (QUILT,)))
    assert out["orders"] == 3 and out["multi_product_orders"] == 2
    assert out["matching_orders"] == 1 and out["share"] == 50.0
    (row,) = out["designs"]
    assert row["design"] == "Dark Salmon Pink" and row["orders"] == 1
    assert row["combination"] == "Pillow covers + Quilts" and row["combination_orders"] == 1


def test_two_lines_of_one_product_are_not_a_match() -> None:
    lines = [Line(1, at(10), 1, QUILT[1], "", "", 1, 120.0),
             Line(1, at(10), 1, QUILT[1], "", "", 1, 140.0)]  # fmt: skip
    out = run(snapshot([order(1, at(10))], lines))
    assert out["multi_product_orders"] == 0 and out["matching_orders"] == 0


def test_two_products_sharing_one_title_stay_two_products() -> None:
    twin = (8, CLOTH[1])  # another product id with the same title
    out = run(shop((CLOTH, twin)))
    assert out["multi_product_orders"] == 1 and out["matching_orders"] == 1


def test_two_products_of_one_type_in_one_print_still_match() -> None:
    (row,) = run(shop((CLOTH, ROUND)))["designs"]
    assert row["design"] == "Autumn Vine" and row["combination"] == "Tablecloths"


def test_an_order_with_two_matching_prints_counts_once_but_in_both_designs() -> None:
    out = run(shop((QUILT, COVER, CLOTH, NAPKINS)))
    assert out["matching_orders"] == 1 and out["share"] == 100.0
    assert {r["design"] for r in out["designs"]} == {"Dark Salmon Pink", "Autumn Vine"}


def test_revenue_counts_only_the_designs_own_products_in_its_matching_orders() -> None:
    out = run(shop((QUILT, COVER, CLOTH), (QUILT,)))
    (row,) = out["designs"]
    assert row["revenue"] == 100.0  # the quilt and cover, not the tablecloth nor the lone quilt


def test_the_usual_combination_is_the_most_common_one() -> None:
    out = run(shop((CLOTH, NAPKINS), (CLOTH, NAPKINS), (CLOTH, ROUND)))
    (row,) = out["designs"]
    assert row["orders"] == 3
    assert row["combination"] == "Napkins + Tablecloths" and row["combination_orders"] == 2


def test_products_without_a_design_never_match_and_show_in_the_named_share() -> None:
    mixed_twice = ((MIXED[0], MIXED[1]), (7, "Assorted Plain Napkins"))
    out = run(shop(mixed_twice, (QUILT, COVER)))
    assert out["matching_orders"] == 1 and out["named_line_share"] == 50.0


def test_cancelled_orders_and_days_outside_the_range_are_left_out() -> None:
    lines = [
        Line(o, at(10), pid, t, "", "", 1, 50.0) for o in (1, 2, 3) for pid, t in (QUILT, COVER)
    ]
    orders = [order(1, at(10)), order(2, at(10), cancelled=True), order(3, at(1, month=12))]
    out = run(snapshot(orders, lines))
    assert out["orders"] == 1 and out["matching_orders"] == 1


def test_orders_at_the_last_minute_of_the_range_count() -> None:
    assert run(shop((QUILT, COVER), when=at(30, 23, 59)))["matching_orders"] == 1
    assert run(shop((QUILT, COVER), when=at(1, 0, 0, month=12)))["orders"] == 0


def test_the_name_shown_is_the_most_sold_spelling() -> None:
    a = (10, "Quilt - Citrine Yellow")
    b = (11, "Cotton Block Print Tablecloth – Yellow Citrine")
    c = (12, "Round Block Print Tablecloth – Yellow Citrine")
    (row,) = run(shop((a, b), (b, c)))["designs"]
    assert row["design"] == "Yellow Citrine" and row["orders"] == 2


def test_fifteen_designs_shown_most_matching_orders_first_but_all_counted() -> None:
    prints = [f"Shade {chr(65 + i)} Green" for i in range(17)]
    baskets = [
        ((2 * i, f"{p} Quilt"), (2 * i + 1, f"{p} Pillow Cover")) for i, p in enumerate(prints)
    ]
    out = run(shop(*baskets, baskets[3]))
    assert out["design_count"] == 17 and len(out["designs"]) == 15
    assert out["designs"][0]["design"] == "Shade D Green" and out["designs"][0]["orders"] == 2
    names = [r["design"] for r in out["designs"][1:]]
    assert names == sorted(names)  # ties: same orders and revenue, by name


# ------------------------------------------------------------------------------ the switch
@pytest.mark.parametrize(("switch", "shown"), [("true", True), ("on", True), ("", False)])
def test_the_products_tab_adds_matching_designs_only_when_switched_on(
    monkeypatch: pytest.MonkeyPatch, switch: str, shown: bool
) -> None:
    snap = shop((QUILT, COVER), (QUILT, COVER))
    monkeypatch.setenv("CRO_BUNDLES", "true")
    monkeypatch.setenv("CRO_BASKET_DESIGNS", switch)
    monkeypatch.setattr(service, "store_timezone", lambda store: NY)
    monkeypatch.setattr(service, "_orders_for", lambda store, p: snap)
    monkeypatch.setattr(service.products_mod, "insights", lambda *a, **k: {})
    monkeypatch.setattr(service, "_order_data", lambda store: {})
    data.forget_reads()
    try:
        got = service.product_insights(
            "ridhi", service.RangeQuery(frm="2026-11-01", to="2026-11-30")
        )
    finally:
        data.forget_reads()
    assert ("designs" in got["baskets"]) is shown
    if shown:
        assert got["baskets"]["designs"]["matching_orders"] == 2

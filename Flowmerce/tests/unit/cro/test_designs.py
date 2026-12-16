"""Matching designs (owner, 16 Dec 2026; CRO_BASKET_RULES phase 2): the design name read from a
product title, and the orders holding two or more products of one design. No network."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import designs, products
from flowmerce.modules.cro.data import Line, Order, Snapshot
from flowmerce.modules.cro.periods import days_window

NY = ZoneInfo("America/New_York")
NOV = days_window(date(2026, 11, 1), date(2026, 11, 30), NY)  # ends on the last day of a month
NOW = datetime(2026, 12, 2, tzinfo=UTC)


# ------------------------------------------------------------------------------- design names
@pytest.mark.parametrize(
    ("title", "design"),
    [
        # CPC: the design follows an en dash or " - "
        ("Cotton Block Print Tablecloth – Agate Green", "Agate Green"),
        ("Cotton Cloth Napkins - Agate Green", "Agate Green"),
        ("Round Block Print Tablecloth – Autumn Vine", "Autumn Vine"),
        ("Piping Throw Pillow Covers - Royal Blue (Set of 2)", "Royal Blue"),
        ("Chair Cushions - Agate Green (Pack of 2)", "Agate Green"),
        ("Embroidered Scalloped Cotton Placemats - Coral Pink (Set of 4)", "Coral Pink"),
        ("100% Cotton Hand Block Printed Tissue Box Cover - Apatite Blue", "Apatite Blue"),
        ("Quilt - Lotus Meadow", "Lotus Meadow"),
        ("Ruffle Throw Pillow Covers -  Emerald Green", "Emerald Green"),  # two spaces
        # Ridhi: the design comes first, the product words after it
        ("Dark Salmon Pink Quilt", "Dark Salmon Pink"),
        ("Dark Salmon Pink Bed Pillow Cover", "Dark Salmon Pink"),
        ("Asparagus Green Square & Rectangle Cotton Tablecloth", "Asparagus Green"),
        ("Asparagus Green Tissue Box Cover", "Asparagus Green"),
        ("Asparagus Green Round / Square / Rectangle / Placemats", "Asparagus Green"),
        ("Columbia Blue Piping Pillow Cover", "Columbia Blue"),
        ("Slate Blue Stripe Embroidery Napkins", "Slate Blue Stripe"),
        ("Block Print Cotton Scallop Tablecloth - Slate Blue Stripe", "Slate Blue Stripe"),
        ("Ruffle Rectangle & Square Tablecloth - Oak Brown", "Oak Brown"),
        (
            "Oatmeal Brown Stripe With Blush Beige Scallop Pipping Round Tablecloth",
            "Oatmeal Brown Stripe",
        ),
        ("Hand Block Print Cotton Cloth Napkin - White with Champagne Gold Edge", "White"),
        ("Asparagus Green Plain Napkins", "Asparagus Green"),
        # a hyphen with a space on one side is a dash; one inside a word is not
        ("Block Print Ruffle Tissue Box Cover- Asparagus Green", "Asparagus Green"),
        ("Amber Fleur-de-lis Quilt", "Amber Fleur-de-lis"),
        # "Striped" matches "Stripe"; "and" is "&"; an "&" between colours stays
        ("Forest Green Striped Cotton Piping Pillow Cover", "Forest Green Stripe"),
        ("Pigeon Blue and Flamingo Pink Tissue Box Cover", "Pigeon Blue & Flamingo Pink"),
        ("Pigeon Blue & Flamingo Pink Quilt", "Pigeon Blue & Flamingo Pink"),
        ("Dark Blue & White Square & Rectangle Tablecloth", "Dark Blue & White"),
        # a part after a dash that names nothing falls back to the next one, then to the head
        ("Ruffle Throw Pillow Covers - Square", None),
        ("Biscotti Yellow square & Rectangle Tablecloth", "Biscotti Yellow"),
        # the part after the dash wins over what is left before it
        ("Christmas Tree Skirt - Red Gingham", "Red Gingham"),
        # "Floral" stays in the name, so a floral print never matches a plain colour
        ("Blue Floral Ruffle Tissue Box Cover", "Blue Floral"),
        # sizes are never a design
        ("Indigo Floral Tablecloth - 60x90", "Indigo Floral"),
        ("GREEN STRIPE WITH GREEN PIPING 20 NAPKIN 20X20 INCHES", "Green Stripe"),
        (
            "Asparagus Green Hand Block Print Cotton Waffle Dish Cloths (12x12 Inch)",
            "Asparagus Green",
        ),
        ("4 tablecloth, 20 napkin", None),
    ],
)
def test_the_design_is_read_from_real_titles_of_both_stores(title: str, design: str | None) -> None:
    assert designs.design_of(title) == design


@pytest.mark.parametrize(
    "title",
    [
        "Mix Random Embroidery Napkins",
        "Ridhi Mix Hand Block Print Cotton Kitchen Towels",
        "Cotton Cloth Napkins - Mixed Prints (Set of 6)",
        "Cotton Cloth Napkins - Striped Border Mix",
        "Assorted Hand Block Print waffle Cotton Kitchen Towels, Set of 6 (16x28 Inch)",
        "Random Mix Plain Napkins",
        "White Bed Pillow Insert - Twin/Queen/King",
        "Cotton Cloth Napkins (Set of 6)",
        "Cotton Block Print Tablecloth – Rectangle – Handmade & Washable",
        "",
    ],
)
def test_mixed_and_plain_products_have_no_design(title: str) -> None:
    assert designs.design_of(title) is None


@pytest.mark.parametrize(
    "title",
    [
        "Custom listing for Jane Example",
        "Order for  Jane Example",
        "Mix order for jane",
        "COSTOM LISTING FOR JANE",  # misspelt, as one was in Ridhi's copy
        "Custom order - Jane Doe",
        "Custom Tablecloth for Jane Doe",
        "Indigo - Custom made for Jane",
        "Personalized Napkins - Jane",
        "Indigo Quilt for Jane",
    ],
)
def test_a_custom_order_title_never_gives_a_shopper_name_as_a_design(title: str) -> None:
    assert designs.design_of(title) is None


def test_the_product_words_come_from_the_one_family_list() -> None:
    """A new family word in products.FAMILIES is a product word here too (one list of kinds). Pillow
    inserts are plain fillers, so they have no design at all."""
    for word, _ in products.FAMILIES:
        if word == "pillow insert":
            assert designs.design_of("Agate Green Pillow Insert") is None
            continue
        assert designs.design_of(f"Agate Green {word.strip().title()}") == "Agate Green", word


# ---------------------------------------------------------------------------- matching orders
def at(day: int, hour: int = 12, minute: int = 0, month: int = 11) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=NY).astimezone(UTC)


def snapshot(orders: list[Order], lines: list[Line]) -> Snapshot:
    return Snapshot("RBP", tuple(orders), tuple(lines), NOW, NOW - timedelta(days=63))


def order(oid: int, when: datetime, *, cancelled: bool = False) -> Order:
    return Order(oid, f"#{oid}", when, when if cancelled else None, "paid", "USD",
                 100.0, 100.0, 0.0, 0.0, 0.0, 0.0)  # fmt: skip


def shop(*baskets: tuple[tuple[int, str], ...], when: datetime | None = None) -> Snapshot:
    """One order per basket of (product id, title), each line 1 x $50."""
    orders, lines = [], []
    for oid, items in enumerate(baskets, start=1):
        placed = when or at(10)
        orders.append(order(oid, placed))
        lines += [Line(oid, placed, pid, title, "", "", 1, 50.0) for pid, title in items]
    return snapshot(orders, lines)


def run(snap: Snapshot) -> dict[str, object]:
    return designs.matching(snap, NOV, products.category)


QUILT = (1, "Dark Salmon Pink Quilt")
PILLOW = (2, "Dark Salmon Pink Bed Pillow Cover")
OTHER_QUILT = (3, "Columbia Blue Quilt")
TABLECLOTH = (4, "Cotton Block Print Tablecloth – Agate Green")
NAPKINS = (5, "Cotton Cloth Napkins - Agate Green")
MIX = (6, "Mix Random Embroidery Napkins")


def test_no_orders_gives_empty_figures_and_no_division_by_zero() -> None:
    out = run(snapshot([], []))
    assert out == {"orders": 0, "multi_product_orders": 0, "matching_orders": 0,
                   "matching_share": None, "named_share": None, "design_count": 0,
                   "rows": []}  # fmt: skip


def test_two_products_of_one_design_in_one_order_are_a_matching_order() -> None:
    out = run(shop((QUILT, PILLOW), (QUILT, OTHER_QUILT), (QUILT,), (TABLECLOTH, NAPKINS, MIX)))
    assert out["orders"] == 4 and out["multi_product_orders"] == 3
    assert out["matching_orders"] == 2 and out["matching_share"] == 66.7
    # one order each: by revenue, then by name
    assert [r["design"] for r in out["rows"]] == ["Agate Green", "Dark Salmon Pink"]
    salmon = out["rows"][1]
    assert salmon == {"design": "Dark Salmon Pink", "orders": 1, "combo": "Pillow covers + Quilts",
                      "combo_orders": 1, "revenue": 100.0}  # fmt: skip
    assert out["rows"][0]["revenue"] == 100.0  # the mixed napkins are not part of the match


def test_two_lines_of_one_product_are_one_product_not_a_match() -> None:
    lines = [Line(1, at(10), 1, "Dark Salmon Pink Quilt", "", "", 1, 120.0),
             Line(1, at(10), 1, "Dark Salmon Pink Quilt", "", "", 1, 100.0)]  # fmt: skip
    out = run(snapshot([order(1, at(10))], lines))
    assert out["multi_product_orders"] == 0 and out["matching_orders"] == 0 and out["rows"] == []


def test_two_products_sharing_one_title_stay_two_products() -> None:
    out = run(shop(((7, "Oak Brown Round Tablecloth"), (8, "Oak Brown Round Tablecloth"))))
    assert out["matching_orders"] == 1
    assert out["rows"][0]["combo"] == "Tablecloths ×2"


def test_the_money_is_rounded_once_per_line_and_adds_every_line_of_the_design() -> None:
    lines = [Line(1, at(10), 1, "Dark Salmon Pink Quilt", "", "", 2, 100.005),
             Line(1, at(10), 1, "Dark Salmon Pink Quilt", "", "", 1, 0.004),
             Line(1, at(10), 2, "Dark Salmon Pink Bed Pillow Cover", "", "", 1, 30.0)]  # fmt: skip
    out = run(snapshot([order(1, at(10))], lines))
    assert out["rows"][0]["revenue"] == 230.01  # 20001 + 0 + 3000 cents


def test_cancelled_orders_and_orders_outside_the_days_are_left_out() -> None:
    orders = [order(1, at(10), cancelled=True), order(2, at(30, 23, 59)),
              order(3, at(1, 0, 0, month=12)), order(4, at(1, 0, 0))]  # fmt: skip
    lines = [
        Line(o.id, o.placed_at, pid, t, "", "", 1, 50.0)
        for o in orders
        for pid, t in (QUILT, PILLOW)
    ]
    out = run(snapshot(orders, lines))
    assert out["orders"] == 2 and out["matching_orders"] == 2  # 30 Nov 23:59 and 1 Nov 00:00 count


def test_the_usual_combination_is_the_most_common_one_then_by_name() -> None:
    cushion = (9, "Dark Salmon Pink Cushion")
    out = run(
        shop(
            (QUILT, PILLOW), (QUILT, PILLOW), (QUILT, cushion), (PILLOW, cushion), (PILLOW, cushion)
        )
    )
    row = out["rows"][0]
    assert (
        row["orders"] == 5
        and row["combo"] == "Cushions + Pillow covers"
        and row["combo_orders"] == 2
    )


def test_a_tie_in_combinations_takes_the_first_by_name() -> None:
    cushion = (9, "Dark Salmon Pink Cushion")
    out = run(shop((QUILT, PILLOW), (QUILT, cushion)))
    assert out["rows"][0]["combo"] == "Cushions + Quilts"


def test_three_products_of_one_design_are_one_matching_order_with_all_three() -> None:
    cushion = (9, "Dark Salmon Pink Cushion")
    out = run(shop((QUILT, PILLOW, cushion)))
    assert out["matching_orders"] == 1
    assert (
        out["rows"][0]["combo"] == "Cushions + Pillow covers + Quilts"
        and out["rows"][0]["revenue"] == 150
    )


def test_an_order_with_two_matching_designs_counts_once_in_the_share_but_in_both_rows() -> None:
    out = run(shop((QUILT, PILLOW, TABLECLOTH, NAPKINS)))
    assert out["matching_orders"] == 1 and out["matching_share"] == 100.0
    assert {r["design"] for r in out["rows"]} == {"Dark Salmon Pink", "Agate Green"}


def test_the_named_share_counts_sold_lines_with_a_design() -> None:
    out = run(shop((QUILT, MIX), (TABLECLOTH,), (NAPKINS,)))
    assert out["named_share"] == 75.0


def test_fifteen_rows_most_orders_first_then_revenue_and_every_design_counted() -> None:
    baskets = []
    for i in range(17):
        colour = f"Colour{i:02d} Green"
        pair = ((100 + 2 * i, f"{colour} Quilt"), (101 + 2 * i, f"{colour} Bed Pillow Cover"))
        baskets += [pair] * (1 + (i == 16))  # the last design in two orders
    out = run(shop(*baskets))
    assert out["design_count"] == 17 and len(out["rows"]) == designs.LIST_LIMIT == 15
    assert (
        out["rows"][0]["design"] == "Colour16 Green"
        and out["rows"][1]["design"] == "Colour00 Green"
    )


def test_more_revenue_wins_a_tie_in_orders() -> None:
    lines = [Line(1, at(10), 1, "Dark Salmon Pink Quilt", "", "", 1, 10.0),
             Line(1, at(10), 2, "Dark Salmon Pink Bed Pillow Cover", "", "", 1, 10.0),
             Line(2, at(10), 3, "Zinnia Red Quilt", "", "", 1, 90.0),
             Line(2, at(10), 4, "Zinnia Red Bed Pillow Cover", "", "", 1, 90.0)]  # fmt: skip
    out = run(snapshot([order(1, at(10)), order(2, at(10))], lines))
    assert [r["design"] for r in out["rows"]] == ["Zinnia Red", "Dark Salmon Pink"]

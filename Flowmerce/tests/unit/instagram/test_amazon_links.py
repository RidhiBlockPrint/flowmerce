"""Which Amazon link a post offers (modules/instagram/amazon_links.py): the product's own while
Amazon holds some of it, the store's page otherwise, always with the reason."""

from __future__ import annotations

from typing import Any

import pytest

from flowmerce.modules.instagram import amazon_links

VINE = {"id": "vine", "title": "Vine Cloth"}
ROSE = {"id": "rose", "title": "Rose Napkins"}
PAGE = "https://www.amazon.com/stores/ours"
TAGGED = "https://www.amazon.com/dp/B000000002?maas=x"


def size(asin: str, held: int | None, handle: str = "vine") -> dict[str, Any]:
    return {"handle": handle, "asin": asin, "fulfillable": held}


def links(products: list[Any], sizes: list[Any], pasted: dict[str, str] | None = None) -> Any:
    return amazon_links.links(products, sizes, pasted or {"": PAGE}, "Ridhi Block Print")


def test_the_size_amazon_holds_most_of_is_opened() -> None:
    sizes = [size("B000000001", 3), size("B000000002", 4), size("B000000002", 5)]
    found = links([VINE], sizes)
    assert found["main"] == {"url": "https://www.amazon.com/dp/B000000002", "title": "Vine Cloth"}
    assert found["why"] == ""


@pytest.mark.parametrize(
    ("sizes", "why"),
    [
        ([], "no product number"),  # none, or none read in the last days
        ([size("B000000001", 0), size("B000000002", None)], "none of Vine Cloth to sell"),
        ([size("not a number", 9)], "no product number"),
        ([size("B000000001", 9, "rose")], "no product number"),
    ],
)
def test_without_stock_or_a_number_the_store_page_is_used_and_says_why(
    sizes: list[Any], why: str
) -> None:
    found = links([VINE], sizes)
    assert found["main"]["url"] == PAGE and why in found["why"]


def test_the_first_product_amazon_can_sell_is_the_main_link() -> None:
    found = links([VINE, ROSE], [size("B000000001", 0), size("B000000009", 1, "rose")])
    assert found["main"]["title"] == "Rose Napkins" and found["why"] == ""
    assert [p["url"] is None for p in found["products"]] == [True, False]


def test_a_tagged_link_takes_the_products_place_only_while_amazon_can_sell_it() -> None:
    pasted = {"": PAGE, "vine": TAGGED}
    assert links([VINE], [size("B000000001", 1)], pasted)["main"]["url"] == TAGGED
    waiting = links([VINE], [size("B000000001", 0)], pasted)
    assert waiting["main"]["url"] == PAGE and waiting["products"][0]["pasted"] == TAGGED
    assert "tagged link is kept" in waiting["why"]
    assert "tagged link" not in links([VINE], [size("B000000001", 0)])["why"]


def test_no_store_page_yet_says_to_add_it() -> None:
    found = links([], [], {"vine": TAGGED})
    assert found["main"] is None and "Add the Amazon store page of Ridhi" in found["why"]
    assert found["why"].startswith("No product is chosen")


@pytest.mark.parametrize(
    ("url", "ours"),
    [
        ("https://www.amazon.com/dp/B000000001", True),
        ("https://amazon.com/stores/x", True),
        ("https://amzn.to/abc", True),
        ("https://a.co/d/abc", True),
        ("http://www.amazon.com/dp/B000000001", False),
        ("https://www.amazon.com.evil.example/dp/1", False),
        ("https://evilamazon.com/dp/1", False),
        ("https://www.amazon.in/dp/B000000001", False),
        ("https://www.amazon.com@evil.example/", False),
        ("https://evil.example\\.amazon.com/x", False),
        ("https://evil.example\\@www.amazon.com/x", False),
        ("javascript:alert(1)", False),
    ],
)
def test_only_amazons_own_us_addresses_are_accepted(url: str, ours: bool) -> None:
    assert amazon_links.is_amazon(url) is ours

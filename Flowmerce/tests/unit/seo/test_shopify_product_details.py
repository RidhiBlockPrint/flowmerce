"""One product's price, sizes and photos from Shopify (owner, 22 Dec 2026). Made up; no network."""

from __future__ import annotations

from typing import Any

import pytest

from flowmerce.modules.seo.integrations import shopify

ANSWER: dict[str, Any] = {
    "shop": {"currencyCode": "USD"},
    "productByIdentifier": {
        "id": "gid://shopify/Product/7",
        "priceRangeV2": {
            "minVariantPrice": {"amount": "34.99"},
            "maxVariantPrice": {"amount": "129.99"},
        },
        "variants": {
            "pageInfo": {"hasNextPage": True},
            "nodes": [
                {
                    "title": "60x90",
                    "price": "89.99",
                    "selectedOptions": [{"name": "Size", "value": "60x90"}],
                }
            ],
        },
        "media": {
            "nodes": [
                {"preview": {"image": {"url": "https://x/1.jpg"}}},
                {"preview": None},
                {"preview": {"image": None}},
            ]
        },
    },
}


def test_the_product_as_the_brief_needs_it(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[Any] = []
    monkeypatch.setattr(shopify, "_gql", lambda b, q, v: asked.append((q, v)) or ANSWER)
    found = shopify.product_details("ridhi", "floral")  # type: ignore[arg-type]
    assert asked == [(shopify.PRODUCT_DETAILS, {"handle": "floral"})]
    assert found == {
        "id": "gid://shopify/Product/7",
        "currency": "USD",
        "photos": ["https://x/1.jpg"],
        "priceFrom": "34.99",
        "priceTo": "129.99",
        "more": True,
        "variants": [
            {"title": "60x90", "price": "89.99", "options": [{"name": "Size", "value": "60x90"}]}
        ],
    }


def test_a_product_the_store_does_not_have(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shopify, "_gql", lambda *_: {**ANSWER, "productByIdentifier": None})
    assert shopify.product_details("ridhi", "gone") is None  # type: ignore[arg-type]


def test_it_only_reads() -> None:
    assert (
        shopify.PRODUCT_DETAILS.lstrip().startswith("query")
        and "mutation" not in shopify.PRODUCT_DETAILS
    )

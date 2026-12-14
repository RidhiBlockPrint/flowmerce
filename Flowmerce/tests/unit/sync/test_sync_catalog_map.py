"""The catalog, stock, refund and return rows the sync saves: the same shapes the Firebase backend
sent, and no customer words."""

from __future__ import annotations

from typing import Any

import pytest

from flowmerce.modules.sync.catalog_map import (
    amount,
    map_collection,
    map_location,
    map_product,
    map_refund_orders,
    map_shop,
    weight_grams,
)


def a_product(**changes: Any) -> dict[str, Any]:
    product: dict[str, Any] = {
        "id": "gid://shopify/Product/1",
        "handle": "indigo-quilt",
        "title": "Indigo quilt",
        "productType": "Quilt",
        "vendor": "",
        "tags": ["quilt", "indigo"],
        "status": "ACTIVE",
        "onlineStoreUrl": None,
        "createdAt": "2025-01-02T03:04:05Z",
        "updatedAt": "2026-12-14T05:00:00Z",
        "seo": {"title": "", "description": "Hand block printed"},
        "featuredMedia": {"preview": {"image": {"url": "https://cdn/x.jpg"}}},
        "media": {
            "nodes": [
                {
                    "id": "gid://shopify/MediaImage/7",
                    "alt": "",
                    "image": {"url": "https://cdn/a.jpg"},
                },
                {"id": "gid://shopify/Video/9", "alt": "Film"},  # a video: no image
                {
                    "id": "gid://shopify/MediaImage/8",
                    "alt": "Back",
                    "image": {"url": "https://cdn/b.jpg"},
                },
            ]
        },
        "collections": {"nodes": [{"id": "gid://shopify/Collection/3"}]},
        "variants": {
            "nodes": [
                {
                    "id": "gid://shopify/ProductVariant/11",
                    "sku": "",
                    "barcode": None,
                    "title": "Queen",
                    "price": "120.50",
                    "compareAtPrice": None,
                    "inventoryItem": {
                        "id": "gid://shopify/InventoryItem/21",
                        "unitCost": {"amount": "30.00"},
                        "measurement": {"weight": {"value": 1.2345, "unit": "KILOGRAMS"}},
                        "inventoryLevels": {
                            "nodes": [
                                {
                                    "location": {"id": "gid://shopify/Location/5"},
                                    "quantities": [
                                        {"name": "available", "quantity": 4},
                                        {"name": "on_hand", "quantity": 6},
                                        {"name": "committed", "quantity": 2},
                                    ],
                                }
                            ]
                        },
                    },
                }
            ]
        },
    }
    product.update(changes)
    return product


def test_a_product_with_its_variant_stock_pictures_and_collections() -> None:
    row = map_product(a_product(), "USD")
    assert row["external_id"] == "gid://shopify/Product/1"
    assert row["status"] == "active"
    assert row["vendor"] is None and row["seo_title"] is None  # blank text is saved as empty
    assert row["seo_description"] == "Hand block printed"
    assert row["featured_image_url"] == "https://cdn/x.jpg"
    assert row["collections"] == ["gid://shopify/Collection/3"]
    variant = row["variants"][0]
    assert variant["sku"] is None and variant["barcode"] is None
    assert (
        variant["price"] == 120.5
        and variant["cost"] == 30.0
        and variant["compare_at_price"] is None
    )
    assert (
        variant["currency"] == "USD"
        and variant["inventory_item_id"] == "gid://shopify/InventoryItem/21"
    )
    assert variant["weight_grams"] == 1235
    assert variant["levels"] == [
        {
            "location_external_id": "gid://shopify/Location/5",
            "available": 4,
            "on_hand": 6,
            "committed": 2,
            "incoming": None,  # not given: unknown, not 0
        }
    ]


def test_only_pictures_are_kept_numbered_from_one() -> None:
    images = map_product(a_product(), "USD")["images"]
    assert [(i["external_id"], i["position"], i["alt_text"]) for i in images] == [
        ("gid://shopify/MediaImage/7", 1, None),
        ("gid://shopify/MediaImage/8", 2, "Back"),
    ]


def test_a_product_with_no_variants_media_or_status() -> None:
    row = map_product({"id": "gid://shopify/Product/2", "status": None}, "EUR")
    assert row["status"] == "active" and row["variants"] == [] and row["images"] == []
    assert row["handle"] == "" and row["tags"] == [] and row["featured_image_url"] is None


def test_a_variant_without_an_inventory_item() -> None:
    product = a_product(variants={"nodes": [{"id": "gid://shopify/ProductVariant/12"}]})
    variant = map_product(product, "USD")["variants"][0]
    assert variant["inventory_item_id"] is None and variant["levels"] == []
    assert variant["weight_grams"] is None and variant["cost"] is None


@pytest.mark.parametrize(
    ("weight", "grams"),
    [
        ({"value": 0.0025, "unit": "KILOGRAMS"}, 3),  # 2.5 g rounds up, as before
        ({"value": 2.5, "unit": "GRAMS"}, 3),
        ({"value": 1, "unit": "POUNDS"}, 454),
        ({"value": 1, "unit": "OUNCES"}, 28),
        ({"value": 7, "unit": "STONES"}, 7),  # an unknown unit counts as grams
        ({"value": 0, "unit": "GRAMS"}, 0),
        ({"value": None, "unit": "GRAMS"}, None),
        (None, None),
    ],
)
def test_weights_in_whole_grams(weight: dict[str, Any] | None, grams: int | None) -> None:
    assert weight_grams(weight) == grams


@pytest.mark.parametrize(
    ("given", "number"),
    [("12.50", 12.5), ("0", 0.0), (7, 7.0), ("", None), (None, None), ("abc", None), ("inf", None)],
)
def test_amounts(given: Any, number: float | None) -> None:
    assert amount(given) == number


def test_collections_locations_and_shop() -> None:
    assert (
        map_collection({"id": "c1", "handle": "h", "title": "T", "ruleSet": {"x": 1}})["kind"]
        == "smart"
    )
    custom = map_collection({"id": "c2", "ruleSet": None, "seo": {"title": "S"}})
    assert custom["kind"] == "custom" and custom["seo_title"] == "S" and custom["handle"] == ""
    assert map_location({"id": "l1", "name": "Jaipur"})["is_active"] is True
    assert map_location({"id": "l2", "isActive": False, "address": {"countryCode": "IN"}}) == {
        "external_id": "l2",
        "name": "",
        "kind": "shopify_location",
        "country": "IN",
        "is_active": False,
    }

    shop = map_shop(
        {
            "id": "s",
            "myshopifyDomain": "x.myshopify.com",
            "primaryDomain": {"host": "x.com"},
            "plan": {"displayName": "Shopify"},
            "currencyCode": "USD",
        }
    )
    assert shop["primary_domain"] == "x.com" and shop["plan_name"] == "Shopify"
    assert shop["timezone"] is None and shop["name"] == ""


@pytest.mark.parametrize(
    ("service", "kind"),
    [
        ({"serviceName": "Amazon Fulfillment"}, "amazon_fba"),
        ({"serviceName": "ShipBob"}, "3pl"),
        ({"serviceName": None}, "shopify_location"),
        (None, "shopify_location"),
    ],
)
def test_a_location_says_who_holds_the_stock(service: object, kind: str) -> None:
    assert map_location({"id": "l", "fulfillmentService": service})["kind"] == kind


def an_order_with_a_refund_and_return() -> dict[str, Any]:
    return {
        "id": "gid://shopify/Order/9",
        "updatedAt": "2026-12-14T05:00:00Z",
        "refunds": [
            {
                "id": "gid://shopify/Refund/1",
                "createdAt": "2026-12-13T10:00:00Z",
                "note": "Customer said the colour was wrong, call her",
                "totalRefundedSet": {"shopMoney": {"amount": "45.00", "currencyCode": "USD"}},
                "refundLineItems": {
                    "nodes": [
                        {
                            "quantity": 1,
                            "restockType": "RETURN",
                            "subtotalSet": {"shopMoney": {"amount": "45.00"}},
                            "lineItem": {"id": "gid://shopify/LineItem/3"},
                        },
                        {
                            "quantity": None,
                            "restockType": None,
                            "lineItem": {"id": "gid://shopify/LineItem/4"},
                        },
                    ]
                },
            }
        ],
        "returns": {
            "nodes": [
                {
                    "id": "gid://shopify/Return/2",
                    "status": "OPEN",
                    "closedAt": None,
                    "returnLineItems": {"nodes": [{}, {"returnReason": "SIZE_TOO_SMALL"}]},
                    "reverseFulfillmentOrders": {
                        "nodes": [
                            {
                                "reverseDeliveries": {
                                    "nodes": [
                                        {
                                            "deliverable": {
                                                "tracking": {"number": "", "carrierName": "X"}
                                            }
                                        },
                                        {
                                            "deliverable": {
                                                "tracking": {
                                                    "number": "1Z999",
                                                    "carrierName": "UPS",
                                                }
                                            }
                                        },
                                    ]
                                }
                            }
                        ]
                    },
                }
            ]
        },
    }


def test_a_refund_never_keeps_the_customers_note() -> None:
    refunds, _ = map_refund_orders([an_order_with_a_refund_and_return()])
    assert refunds[0]["reason"] is None
    assert "colour" not in repr(refunds)


def test_a_refund_with_its_lines() -> None:
    refund = map_refund_orders([an_order_with_a_refund_and_return()])[0][0]
    assert refund["order_external_id"] == "gid://shopify/Order/9"
    assert refund["amount"] == 45.0 and refund["currency"] == "USD"
    assert refund["lines"] == [
        {
            "line_external_id": "gid://shopify/LineItem/3",
            "quantity": 1,
            "subtotal": 45.0,
            "restock_type": "return",
        },
        {
            "line_external_id": "gid://shopify/LineItem/4",
            "quantity": 0,
            "subtotal": None,
            "restock_type": None,
        },
    ]


def test_a_return_takes_the_first_reason_and_the_first_parcel_with_a_number() -> None:
    returned = map_refund_orders([an_order_with_a_refund_and_return()])[1][0]
    assert returned["status"] == "open" and returned["reason"] == "size_too_small"
    assert returned["return_tracking_number"] == "1Z999" and returned["return_carrier"] == "UPS"
    assert returned["created_at"] is None


def test_an_order_with_nothing_refunded_or_returned() -> None:
    assert map_refund_orders([{"id": "o", "refunds": [], "returns": {"nodes": []}}]) == ([], [])
    returned = map_refund_orders([{"id": "o", "returns": {"nodes": [{"id": "r"}]}}])[1][0]
    assert returned["status"] == "open" and returned["reason"] is None
    assert returned["return_tracking_number"] is None

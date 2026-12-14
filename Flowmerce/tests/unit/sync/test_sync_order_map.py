"""A Shopify order becomes the database row the shared sync has always written
(sync/order_map.py)."""

from __future__ import annotations

import copy
import json
from typing import Any

from flowmerce.modules.sync.order_map import map_order, note_facts, order_number


def money(amount: str, shopper: str | None = None) -> dict[str, Any]:
    return {
        "shopMoney": {"amount": amount, "currencyCode": "USD"},
        "presentmentMoney": {"amount": shopper or amount, "currencyCode": "CAD"},
    }


def made_up_order(**changes: Any) -> dict[str, Any]:
    """A made-up delivered order: one quilt line, one DHL parcel, a note with a phone number."""
    order: dict[str, Any] = {
        "id": "gid://shopify/Order/9001",
        "name": "#RBP9001",
        "createdAt": "2026-11-20T10:00:00Z",
        "updatedAt": "2026-11-23T10:00:00Z",
        "processedAt": "2026-11-20T10:00:00Z",
        "cancelledAt": None,
        "cancelReason": None,
        "test": False,
        "displayFinancialStatus": "PAID",
        "displayFulfillmentStatus": "FULFILLED",
        "tags": ["vip"],
        "sourceName": "web",
        "note": "Replacement for #rbp8800 - call Test Person on 555-0100. DONE",
        "discountCodes": ["BF10"],
        "currencyCode": "USD",
        "presentmentCurrencyCode": "CAD",
        "subtotalPriceSet": money("80.00"),
        "totalDiscountsSet": money("10.00"),
        "totalShippingPriceSet": money("5.00"),
        "totalTaxSet": money("0.00"),
        "totalPriceSet": money("75.00", "102.50"),
        "totalRefundedSet": money("0.00"),
        "shippingLine": {"title": "Express"},
        "shippingAddress": {"city": "Austin", "provinceCode": "TX", "countryCodeV2": "US"},
        "customerJourneySummary": {
            "firstVisit": {
                "landingPage": "/products/q?utm_source=facebook&utm_campaign=bfcm",
                "referrerUrl": "https://facebook.com",
                "utmParameters": None,
            }
        },
        "lineItems": {
            "nodes": [
                {
                    "id": "gid://shopify/LineItem/1",
                    "sku": "RBP-QLT-01",
                    "title": "Quilt",
                    "variantTitle": "King",
                    "quantity": 2,
                    "currentQuantity": 2,
                    "unfulfilledQuantity": 0,
                    "originalUnitPriceSet": {"shopMoney": {"amount": "40.00"}},
                    "totalDiscountSet": {"shopMoney": {"amount": "10.00"}},
                    "product": {"id": "gid://shopify/Product/5", "productType": "Quilt"},
                    "variant": {"id": "gid://shopify/ProductVariant/7"},
                }
            ]
        },
        "fulfillments": [
            {
                "id": "gid://shopify/Fulfillment/11",
                "status": "SUCCESS",
                "displayStatus": "DELIVERED",
                "createdAt": "2026-11-21T08:00:00Z",
                "updatedAt": "2026-11-23T09:00:00Z",
                "inTransitAt": None,
                "estimatedDeliveryAt": None,
                "deliveredAt": "2026-11-23T09:00:00Z",
                "service": {"serviceName": "Manual"},
                "trackingInfo": [
                    {"company": None, "number": None, "url": None},
                    {"company": "DHL Express", "number": "1234567890", "url": "https://dhl/x"},
                ],
                "fulfillmentLineItems": {
                    "nodes": [
                        {"quantity": 2, "lineItem": {"id": "gid://shopify/LineItem/1"}},
                        {"quantity": 1, "lineItem": None},
                    ]
                },
                "events": {
                    "nodes": [
                        {
                            "id": "gid://shopify/FulfillmentEvent/111",
                            "status": "DELIVERED",
                            "happenedAt": "2026-11-23T09:00:00Z",
                            "city": "Austin",
                            "country": "US",
                        }
                    ]
                },
            }
        ],
    }
    order.update(changes)
    return order


def test_money_is_kept_in_both_currencies() -> None:
    row = map_order(made_up_order())
    assert (row["total"], row["p_total"]) == (75.0, 102.5)
    assert (row["subtotal"], row["discounts"], row["shipping"], row["tax"]) == (
        80.0,
        10.0,
        5.0,
        0.0,
    )
    assert row["presentment_currency"] == "CAD"


def test_missing_money_is_zero_in_shop_currency_and_unknown_in_shopper_currency() -> None:
    row = map_order(
        made_up_order(totalRefundedSet=None, totalTaxSet={"shopMoney": {"amount": "n/a"}})
    )
    assert (row["total_refunded"], row["p_total_refunded"]) == (0, None)
    assert (row["tax"], row["p_tax"]) == (0, None)


def test_order_number_comes_from_the_name() -> None:
    assert map_order(made_up_order())["order_number"] == 9001
    assert order_number("#CPC1234") == 1234
    assert order_number("#1001 ") == 1001
    assert order_number(None) is None
    assert order_number("draft") is None


def test_utms_come_from_the_landing_page_when_shopify_has_none() -> None:
    row = map_order(made_up_order())
    assert (row["utm_source"], row["utm_campaign"], row["utm_medium"]) == ("facebook", "bfcm", None)


def test_shopify_utms_win_over_the_landing_page() -> None:
    visit = {
        "landingPage": "/?utm_source=facebook",
        "referrerUrl": None,
        "utmParameters": {"source": "google", "medium": "cpc"},
    }
    row = map_order(made_up_order(customerJourneySummary={"firstVisit": visit}))
    assert (row["utm_source"], row["utm_medium"]) == ("google", "cpc")


def test_no_visit_means_no_utms() -> None:
    row = map_order(made_up_order(customerJourneySummary=None))
    assert row["utm_source"] is None and row["landing_site"] is None


def test_lines_and_parcels() -> None:
    row = map_order(made_up_order())
    line = row["lines"][0]
    assert (line["unit_price"], line["discount"], line["quantity"], line["fulfilled_quantity"]) == (
        40.0,
        10.0,
        2,
        2,
    )
    parcel = row["fulfillments"][0]
    assert parcel["carrier_name_raw"] == "DHL Express"  # the first tracking entry has no company
    assert parcel["tracking_numbers"] == ["1234567890"]
    assert parcel["lines"] == [{"line_external_id": "gid://shopify/LineItem/1", "quantity": 2}]
    assert parcel["events"][0]["status"] == "DELIVERED"


def test_an_open_line_counts_only_what_was_sent() -> None:
    open_line = dict(made_up_order()["lineItems"]["nodes"][0], unfulfilledQuantity=1)
    row = map_order(made_up_order(lineItems={"nodes": [open_line]}))
    assert row["lines"][0]["fulfilled_quantity"] == 1


def test_a_cancelled_order_has_nothing_left_to_ship() -> None:
    open_line = dict(made_up_order()["lineItems"]["nodes"][0], unfulfilledQuantity=2)
    row = map_order(
        made_up_order(cancelledAt="2026-11-21T00:00:00Z", lineItems={"nodes": [open_line]})
    )
    assert row["lines"][0]["fulfilled_quantity"] == 2


def test_a_removed_line_counts_its_current_quantity() -> None:
    edited = dict(
        made_up_order()["lineItems"]["nodes"][0],
        quantity=3,
        currentQuantity=1,
        unfulfilledQuantity=1,
    )
    line = map_order(made_up_order(lineItems={"nodes": [edited]}))["lines"][0]
    assert (line["quantity"], line["fulfilled_quantity"]) == (3, 0)


def test_the_note_never_leaves_only_its_facts() -> None:
    row = map_order(made_up_order())
    assert (row["is_reship"], row["reship_of_order_name"], row["note_done"]) == (
        True,
        "#RBP8800",
        True,
    )
    sent = json.dumps(row)
    assert "Test Person" not in sent and "555-0100" not in sent
    assert "note" not in row["raw"]


def test_the_order_handed_in_is_not_changed() -> None:
    order = made_up_order()
    before = copy.deepcopy(order)
    map_order(order)
    assert order == before


def test_note_facts() -> None:
    assert note_facts("", ["Reship"]) == {
        "is_reship": True,
        "reship_of_order_name": None,
        "note_done": False,
    }
    assert note_facts("resend of # CPC1234", [])["reship_of_order_name"] == "#CPC1234"
    assert note_facts(None, ["vip"]) == {
        "is_reship": False,
        "reship_of_order_name": None,
        "note_done": False,
    }
    assert note_facts("packed. DONE", [])["note_done"] is True
    assert note_facts("not done yet", [])["note_done"] is False
    assert note_facts("UNDONE", [])["note_done"] is False
    assert note_facts("shipment delayed", [])["is_reship"] is False


def test_blank_text_is_saved_as_no_value() -> None:
    parcel = dict(made_up_order()["fulfillments"][0], service={"serviceName": ""})
    parcel["events"] = {
        "nodes": [
            {
                "id": "e1",
                "status": "IN_TRANSIT",
                "happenedAt": "2026-11-22T09:00:00Z",
                "city": "",
                "message": "",
                "province": "",
                "country": "",
            }
        ]
    }
    visit = {"landingPage": "", "referrerUrl": "", "utmParameters": None}
    row = map_order(
        made_up_order(
            fulfillments=[parcel],
            customerJourneySummary={"firstVisit": visit},
            sourceName="",
            shippingAddress={"city": "", "provinceCode": "", "countryCodeV2": ""},
        )
    )
    assert (row["landing_site"], row["referring_site"], row["source_name"]) == (None, None, None)
    assert (row["ship_city"], row["ship_province"], row["ship_country"]) == (None, None, None)
    assert row["fulfillments"][0]["service"] is None
    scan = row["fulfillments"][0]["events"][0]
    assert (scan["city"], scan["message"], scan["province"], scan["country"]) == (
        None,
        None,
        None,
        None,
    )

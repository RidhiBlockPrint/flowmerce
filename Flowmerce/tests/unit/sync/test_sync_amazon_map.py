"""Amazon's answers as database rows: stock counts, MCF orders with items and parcels, and parcel
tracking with nothing personal kept. Made-up data."""

from __future__ import annotations

import pytest

from flowmerce.modules.sync.amazon_map import (
    clean_tracking,
    map_detail,
    map_headers,
    map_stock_page,
    map_tracking,
    moment,
    whole,
)


def test_stock_adds_the_three_inbound_counts() -> None:
    [row] = map_stock_page(
        [
            {
                "sellerSku": " RBP-TC-60 ",
                "fnSku": "X00TEST",
                "asin": "B0TEST",
                "inventoryDetails": {
                    "fulfillableQuantity": 25,
                    "inboundWorkingQuantity": 4,
                    "inboundShippedQuantity": 3,
                    "inboundReceivingQuantity": 2,
                    "reservedQuantity": {"totalReservedQuantity": 1},
                    "unfulfillableQuantity": {"totalUnfulfillableQuantity": 0},
                },
            }
        ]
    )
    assert row == {
        "seller_sku": "RBP-TC-60",
        "fnsku": "X00TEST",
        "asin": "B0TEST",
        "fulfillable": 25,
        "inbound": 9,
        "reserved": 1,
        "unfulfillable": 0,
    }


def test_stock_without_a_seller_sku_is_left_out() -> None:
    assert map_stock_page([{"sellerSku": "  ", "inventoryDetails": {}}]) == []


@pytest.mark.parametrize(
    ("given", "count"), [(None, 0), ("", 0), (-3, 0), ("7", 7), (2.6, 3), ("nan", 0), ("inf", 0)]
)
def test_a_count_is_a_whole_number_never_below_zero(given: object, count: int) -> None:
    assert whole(given) == count


def test_an_order_header_keeps_known_speeds_only() -> None:
    [h] = map_headers(
        [
            {
                "sellerFulfillmentOrderId": "MCF-1001",
                "displayableOrderId": "#1001",
                "fulfillmentOrderStatus": "COMPLETE",
                "shippingSpeedCategory": "Overnight-ish",
                "receivedDate": "2026-12-13T10:00:00Z",
            }
        ]
    )
    assert h["shipping_speed"] is None
    assert h["status"] == "COMPLETE"
    assert h["received_at"] == "2026-12-13T10:00:00.000Z"


def test_an_order_without_its_id_is_left_out() -> None:
    assert map_headers([{"displayableOrderId": "#1"}]) == []


def test_detail_has_items_and_every_parcel_of_every_shipment() -> None:
    d = map_detail(
        {
            "fulfillmentOrder": {"fulfillmentOrderStatus": "COMPLETE"},
            "fulfillmentOrderItems": [{"sellerSku": "SKU-A", "quantity": 2}, {"quantity": 1}],
            "fulfillmentShipments": [
                {
                    "amazonShipmentId": "S1",
                    "shippingDate": "2026-12-12T08:00:00Z",
                    "fulfillmentShipmentStatus": "SHIPPED",
                    "fulfillmentShipmentPackage": [
                        {"packageNumber": 11, "trackingNumber": "1z 99 ab", "carrierCode": "UPS"},
                        {"trackingNumber": "no number, left out"},
                    ],
                },
                {"fulfillmentShipmentPackage": [{"packageNumber": 12}]},
            ],
        },
        "MCF-1001",
    )
    assert d["seller_fulfillment_order_id"] == "MCF-1001"  # Amazon's answer had none
    assert [i["seller_sku"] for i in d["items"]] == ["SKU-A"]
    assert [p["package_number"] for p in d["packages"]] == [11, 12]
    assert d["packages"][0]["tracking_number"] == "1Z99AB"
    assert d["packages"][0]["shipped_at"] == "2026-12-12T08:00:00.000Z"


def test_tracking_takes_the_newest_scan_and_only_city_and_state() -> None:
    row = map_tracking(
        "MCF-1001",
        11,
        {
            "currentStatus": "DELIVERED",
            "trackingEvents": [
                {"eventDate": "2026-12-10T09:00:00Z", "eventDescription": "Shipped"},
                {
                    "eventDate": "2026-12-12T15:30:00Z",
                    "eventDescription": "Delivered",
                    "eventAddress": {"city": "Springfield", "state": "IL", "postalCode": "00000"},
                },
                {"eventDescription": "no date, ignored"},
            ],
            "shipToAddress": {"name": "Made Up Person", "line1": "1 Test Street"},
        },
    )
    assert row["delivered_at"] == row["last_scan_at"] == "2026-12-12T15:30:00.000Z"
    assert row["last_scan_text"] == "Delivered"
    assert row["last_scan_place"] == "Springfield, IL"
    assert "Made Up Person" not in str(row) and "Test Street" not in str(row)


def test_a_parcel_on_its_way_has_no_delivery_moment() -> None:
    row = map_tracking(
        "MCF-1", 1, {"currentStatus": "IN_TRANSIT", "trackingEvents": [{"eventDate": "2026-12-12"}]}
    )
    assert row["delivered_at"] is None
    assert row["last_scan_at"] == "2026-12-12T00:00:00.000Z"
    assert row["last_scan_place"] is None


def test_small_values() -> None:
    assert clean_tracking(None) is None
    assert moment("not a date") is None
    assert moment("2026-12-13T23:30:00-08:00") == "2026-12-14T07:30:00.000Z"

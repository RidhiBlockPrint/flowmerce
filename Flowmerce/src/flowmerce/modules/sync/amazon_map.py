"""Amazon's answers turned into the rows the database functions take (`cat_ingest` kind "fba",
`mcf_ingest`, `mcf_package_update`), as the Firebase backend's fba.ts and mcf.ts did.

Nothing personal is kept: no names, no addresses. A parcel's scan place is only "city, state".
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

SPEEDS = {"Standard", "Expedited", "Priority", "ScheduledDelivery"}
SCAN_TEXT_CHARS = 300
DELIVERED = "DELIVERED"


# ---------------------------------------------------------------------------- FBA stock
def map_stock(summary: dict[str, Any]) -> dict[str, Any]:
    """One seller SKU's stock at Amazon: fulfillable, inbound (working + shipped + receiving),
    reserved and unfulfillable."""
    d = summary.get("inventoryDetails") or {}
    inbound = sum(
        whole(d.get(k))
        for k in ("inboundWorkingQuantity", "inboundShippedQuantity", "inboundReceivingQuantity")
    )
    return {
        "seller_sku": str(summary.get("sellerSku") or "").strip(),
        "fnsku": summary.get("fnSku") or None,
        "asin": summary.get("asin") or None,
        "fulfillable": whole(d.get("fulfillableQuantity")),
        "inbound": inbound,
        "reserved": whole((d.get("reservedQuantity") or {}).get("totalReservedQuantity")),
        "unfulfillable": whole(
            (d.get("unfulfillableQuantity") or {}).get("totalUnfulfillableQuantity")
        ),
    }


def map_stock_page(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A page of stock rows; a summary without a seller SKU is left out."""
    return [row for row in map(map_stock, summaries) if row["seller_sku"]]


def whole(v: object) -> int:
    """A count as a whole number, never below 0; 0 when Amazon sent nothing usable."""
    try:
        return max(0, round(float(str(v))))
    except ValueError, OverflowError:
        return 0


# ---------------------------------------------------------------------------- MCF orders
def map_header(o: dict[str, Any]) -> dict[str, Any]:
    """An MCF order as listed: its ids, status, speed and dates."""
    speed = o.get("shippingSpeedCategory")
    return {
        "seller_fulfillment_order_id": str(o.get("sellerFulfillmentOrderId") or ""),
        "amazon_order_id": text(o.get("displayableOrderId")),
        "marketplace_id": text(o.get("marketplaceId")),
        "status": text(o.get("fulfillmentOrderStatus")) or "UNKNOWN",
        "shipping_speed": speed if speed in SPEEDS else None,
        "received_at": moment(o.get("receivedDate")),
        "status_updated_at": moment(o.get("statusUpdatedDate")),
    }


def map_headers(orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A page of listed orders; one without its id is left out."""
    return [h for h in map(map_header, orders) if h["seller_fulfillment_order_id"]]


def map_detail(payload: dict[str, Any], order_id: str) -> dict[str, Any]:
    """getFulfillmentOrder's answer: the order header with its items and parcels. The id asked
    for stands in when Amazon's answer has none."""
    header = map_header(payload.get("fulfillmentOrder") or {})
    header["seller_fulfillment_order_id"] = header["seller_fulfillment_order_id"] or order_id
    items = [
        {
            "seller_sku": str(i.get("sellerSku") or ""),
            "quantity": whole(i.get("quantity")),
            "cancelled_quantity": whole(i.get("cancelledQuantity")),
            "unfulfillable_quantity": whole(i.get("unfulfillableQuantity")),
        }
        for i in payload.get("fulfillmentOrderItems") or []
    ]
    packages = [
        _package(shipment, pk)
        for shipment in payload.get("fulfillmentShipments") or []
        for pk in shipment.get("fulfillmentShipmentPackage") or []
        if pk.get("packageNumber") is not None
    ]
    return {**header, "items": [i for i in items if i["seller_sku"]], "packages": packages}


def _package(shipment: dict[str, Any], pk: dict[str, Any]) -> dict[str, Any]:
    return {
        "package_number": int(pk["packageNumber"]),
        "amazon_shipment_id": text(shipment.get("amazonShipmentId")),
        "carrier_code": text(pk.get("carrierCode")),
        "tracking_number": clean_tracking(pk.get("trackingNumber")),
        "estimated_arrival_at": moment(
            pk.get("estimatedArrivalDate") or shipment.get("estimatedArrivalDate")
        ),
        "shipped_at": moment(shipment.get("shippingDate")),
        "status": text(shipment.get("fulfillmentShipmentStatus")),
    }


# ---------------------------------------------------------------------------- MCF tracking
def map_tracking(order_id: str, package_number: int, t: dict[str, Any]) -> dict[str, Any]:
    """getPackageTrackingDetails' answer as one parcel update. The newest scan gives the last
    scan; a delivered parcel's delivery moment is that scan. The delivery address is never
    read."""
    scans = sorted(
        (e for e in t.get("trackingEvents") or [] if moment(e.get("eventDate"))),
        key=lambda e: str(moment(e.get("eventDate"))),
        reverse=True,
    )
    newest = scans[0] if scans else {}
    status = text(t.get("currentStatus"))
    last_scan_at = moment(newest.get("eventDate"))
    return {
        "seller_fulfillment_order_id": order_id,
        "package_number": package_number,
        "tracking_status": status,
        "tracking_number": clean_tracking(t.get("trackingNumber")),
        "carrier_code": text(t.get("carrierCode")),
        "estimated_arrival_at": moment(t.get("estimatedArrivalDate")),
        "delivered_at": last_scan_at if status == DELIVERED else None,
        "last_scan_at": last_scan_at,
        "last_scan_text": (text(newest.get("eventDescription")) or "")[:SCAN_TEXT_CHARS] or None,
        "last_scan_place": scan_place(newest.get("eventAddress") or {}),
    }


def checked_without_tracking(order_id: str, package_number: int) -> dict[str, Any]:
    """Amazon has nothing for this parcel: marked as checked so it is not asked every run."""
    return {"seller_fulfillment_order_id": order_id, "package_number": package_number}


def scan_place(address: dict[str, Any]) -> str | None:
    """Only the city and state of a scan; nothing finer."""
    parts = [str(address[k]) for k in ("city", "state") if address.get(k)]
    return ", ".join(parts) or None


# ---------------------------------------------------------------------------- small values
def clean_tracking(v: object) -> str | None:
    """A tracking number as on the label: upper case, no spaces."""
    t = "".join(str(v or "").upper().split())
    return t or None


def moment(v: object) -> str | None:
    """Amazon's date as a UTC moment with milliseconds; None when missing or unreadable."""
    if not v:
        return None
    try:
        parsed = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def text(v: object) -> str | None:
    """A value as text; None when empty."""
    return str(v) if v not in (None, "") else None

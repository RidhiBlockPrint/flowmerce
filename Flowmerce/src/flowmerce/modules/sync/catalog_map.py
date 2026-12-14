"""Turning Shopify's catalog, stock, refunds and returns into the rows the database's `cat_ingest`
function saves. A port of the Firebase backend's catalog.ts mapping (owner, 14 Dec 2026), kept to
the same shapes so the rows come out the same as before.

Pure functions only: no Shopify or database calls. No customer data is passed on: refund notes are
never kept (they can hold the customer's words) and no names or addresses are asked for.

Money stays as Shopify's decimal amount in the store's currency, as the Firebase backend sent it;
the database keeps it as a number.
"""

from __future__ import annotations

import math
from typing import Any

GRAMS_PER_UNIT = {"GRAMS": 1.0, "KILOGRAMS": 1000.0, "OUNCES": 28.3495, "POUNDS": 453.592}


def map_product(p: dict[str, Any], currency: str) -> dict[str, Any]:
    """One product with its variants (and their stock per location), pictures and collections."""
    image = (((p.get("featuredMedia") or {}).get("preview") or {}).get("image") or {}).get("url")
    seo = p.get("seo") or {}
    return {
        "external_id": _gid(p.get("id")),
        "handle": p.get("handle") or "",
        "title": p.get("title") or "",
        "product_type": p.get("productType") or None,
        "vendor": p.get("vendor") or None,
        "tags": p.get("tags") or [],
        "status": str(p.get("status") or "ACTIVE").lower(),
        "online_store_url": p.get("onlineStoreUrl") or None,
        "featured_image_url": image or None,
        "seo_title": seo.get("title") or None,
        "seo_description": seo.get("description") or None,
        "src_created_at": p.get("createdAt") or None,
        "src_updated_at": p.get("updatedAt") or None,
        "variants": [_variant(v, currency) for v in _nodes(p.get("variants"))],
        "images": _images(_nodes(p.get("media"))),
        "collections": [_gid(c.get("id")) for c in _nodes(p.get("collections"))],
    }


def _variant(v: dict[str, Any], currency: str) -> dict[str, Any]:
    item = v.get("inventoryItem") or {}
    return {
        "external_id": _gid(v.get("id")),
        "inventory_item_id": _gid(item.get("id")) or None,
        "sku": v.get("sku") or None,
        "barcode": v.get("barcode") or None,
        "title": v.get("title") or "",
        "price": amount(v.get("price")),
        "compare_at_price": amount(v.get("compareAtPrice")),
        "cost": amount((item.get("unitCost") or {}).get("amount")),
        "currency": currency,
        "weight_grams": weight_grams((item.get("measurement") or {}).get("weight")),
        "levels": [_level(level) for level in _nodes(item.get("inventoryLevels"))],
    }


def _level(level: dict[str, Any]) -> dict[str, Any]:
    """Stock at one location: available, on hand, committed and incoming (None when not given)."""
    counts = {q.get("name"): q.get("quantity") for q in level.get("quantities") or []}
    return {
        "location_external_id": _gid((level.get("location") or {}).get("id")),
        "available": counts.get("available"),
        "on_hand": counts.get("on_hand"),
        "committed": counts.get("committed"),
        "incoming": counts.get("incoming"),
    }


def _images(media: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pictures only (videos and 3D models have no image), numbered from 1 in Shopify's order."""
    pictures = [m for m in media if ((m.get("image") or {}).get("url"))]
    return [
        {
            "external_id": _gid(m.get("id")),
            "url": m["image"]["url"],
            "alt_text": m.get("alt") or None,
            "position": i,
        }
        for i, m in enumerate(pictures, start=1)
    ]


def weight_grams(weight: dict[str, Any] | None) -> int | None:
    """The weight in whole grams, rounded half up as the Firebase backend did; None when unknown.
    An unknown unit counts as grams."""
    if not weight:
        return None
    value = amount(weight.get("value"))
    if value is None:
        return None
    return math.floor(value * GRAMS_PER_UNIT.get(str(weight.get("unit")), 1.0) + 0.5)


def map_collection(c: dict[str, Any]) -> dict[str, Any]:
    seo = c.get("seo") or {}
    return {
        "external_id": _gid(c.get("id")),
        "handle": c.get("handle") or "",
        "title": c.get("title") or "",
        "kind": "smart" if c.get("ruleSet") else "custom",
        "seo_title": seo.get("title") or None,
        "seo_description": seo.get("description") or None,
    }


def map_location(loc: dict[str, Any]) -> dict[str, Any]:
    return {
        "external_id": _gid(loc.get("id")),
        "name": loc.get("name") or "",
        "kind": location_kind(loc),
        "country": (loc.get("address") or {}).get("countryCode") or None,
        "is_active": loc.get("isActive") is not False,
    }


def location_kind(loc: dict[str, Any]) -> str:
    """Stock held by Amazon (Shopify's Amazon fulfilment service) is told apart from our own."""
    service = ((loc.get("fulfillmentService") or {}).get("serviceName") or "").lower()
    if "amazon" in service:
        return "amazon_fba"
    return "3pl" if service else "shopify_location"


def map_shop(s: dict[str, Any]) -> dict[str, Any]:
    return {
        "external_id": _gid(s.get("id")),
        "name": s.get("name") or "",
        "myshopify_domain": s.get("myshopifyDomain") or "",
        "primary_domain": (s.get("primaryDomain") or {}).get("host") or None,
        "timezone": s.get("ianaTimezone") or None,
        "currency": s.get("currencyCode") or None,
        "plan_name": (s.get("plan") or {}).get("displayName") or None,
    }


def map_refund_orders(
    orders: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The refunds (with their lines) and the returns of one page of orders."""
    refunds = [_refund(o, r) for o in orders for r in o.get("refunds") or []]
    returns = [_return(o, t) for o in orders for t in _nodes(o.get("returns"))]
    return refunds, returns


def _refund(order: dict[str, Any], r: dict[str, Any]) -> dict[str, Any]:
    """One refund. Its note is never kept: the reason column stays empty."""
    total = (r.get("totalRefundedSet") or {}).get("shopMoney") or {}
    return {
        "external_id": _gid(r.get("id")),
        "order_external_id": _gid(order.get("id")),
        "created_at": r.get("createdAt") or None,
        "amount": amount(total.get("amount")),
        "currency": total.get("currencyCode") or None,
        "reason": None,
        "lines": [
            {
                "line_external_id": _gid((line.get("lineItem") or {}).get("id")),
                "quantity": line.get("quantity") if line.get("quantity") is not None else 0,
                "subtotal": amount(
                    ((line.get("subtotalSet") or {}).get("shopMoney") or {}).get("amount")
                ),
                "restock_type": str(line["restockType"]).lower()
                if line.get("restockType")
                else None,
            }
            for line in _nodes(r.get("refundLineItems"))
        ],
    }


def _return(order: dict[str, Any], t: dict[str, Any]) -> dict[str, Any]:
    """One return with the first reason given and the first return parcel that has a number."""
    tracking = next(
        (
            track
            for rfo in _nodes(t.get("reverseFulfillmentOrders"))
            for delivery in _nodes(rfo.get("reverseDeliveries"))
            if (track := ((delivery.get("deliverable") or {}).get("tracking") or {})).get("number")
        ),
        {},
    )
    reason = next(
        (x.get("returnReason") for x in _nodes(t.get("returnLineItems")) if x.get("returnReason")),
        None,
    )
    return {
        "external_id": _gid(t.get("id")),
        "order_external_id": _gid(order.get("id")),
        "status": str(t.get("status") or "OPEN").lower(),
        "reason": str(reason).lower() if reason else None,
        "return_tracking_number": tracking.get("number") or None,
        "return_carrier": tracking.get("carrierName") or None,
        "created_at": None,
        "closed_at": t.get("closedAt") or None,
    }


def amount(value: Any) -> float | None:
    """A Shopify amount ("12.50") as a number; None when missing or not a number."""
    if value is None or value == "":
        return None
    try:
        n = float(value)
    except TypeError, ValueError:
        return None
    return n if math.isfinite(n) else None


def _gid(value: Any) -> str:
    return "" if value is None else str(value)


def _nodes(connection: Any) -> list[dict[str, Any]]:
    return [n for n in ((connection or {}).get("nodes") or []) if n]

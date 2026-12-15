"""A Shopify order (Admin GraphQL) as the row `flowmerce.ingest_shopify_orders()` expects: keys are
the database's column names. Same shape as the Firebase backend's map.ts, which wrote these rows
until 14 Dec 2026, so both writers agree.

Blank text from Shopify is saved as null (no value), as map.ts did.

Privacy: no customer name, email, phone, street address or note text is ever passed on. The note is
read only for two yes/no facts (reship, "DONE"); the text itself is dropped, also from the raw copy.
"""

from __future__ import annotations

import math
import re
from typing import Any
from urllib.parse import parse_qs, urljoin, urlsplit

RESHIP_WORD = re.compile(r"\b(re-?ship(ment|ped)?|replacement|resend|re-?send)\b", re.IGNORECASE)
ORDER_REF = re.compile(r"#\s?([A-Z]{0,5}\d{3,})", re.IGNORECASE)
DONE_WORD = re.compile(r"(^|\W)DONE(\W|$)")  # the team writes DONE in capitals
UTM_KEYS = ("source", "medium", "campaign", "content", "term")


def map_order(o: dict[str, Any]) -> dict[str, Any]:
    """One Shopify order as a database row, with its lines and parcels."""
    tags: list[Any] = o["tags"] if isinstance(o.get("tags"), list) else []
    visit = (o.get("customerJourneySummary") or {}).get("firstVisit") or {}
    addr = o.get("shippingAddress") or {}
    utm = _utm(visit)
    raw = {k: v for k, v in o.items() if k != "note"}
    return {
        "external_id": o.get("id"),
        "name": o.get("name"),
        "order_number": order_number(o.get("name")),
        "src_created_at": o.get("createdAt"),
        "src_updated_at": o.get("updatedAt") or None,
        "processed_at": o.get("processedAt") or None,
        "cancelled_at": o.get("cancelledAt") or None,
        "cancel_reason": o.get("cancelReason") or None,
        "is_test": bool(o.get("test")),
        "financial_status": o.get("displayFinancialStatus") or None,
        "fulfillment_status": o.get("displayFulfillmentStatus") or None,
        "tags": tags,
        "source_name": o.get("sourceName") or None,
        "channel": None,
        "landing_site": visit.get("landingPage") or None,
        "referring_site": visit.get("referrerUrl") or None,
        **{f"utm_{k}": utm[k] for k in UTM_KEYS},
        "discount_codes": o.get("discountCodes")
        if isinstance(o.get("discountCodes"), list)
        else [],
        "shipping_method": (o.get("shippingLine") or {}).get("title") or None,
        "ship_city": addr.get("city") or None,
        "ship_province": addr.get("provinceCode") or None,
        "ship_country": addr.get("countryCodeV2") or None,
        "currency": o.get("currencyCode") or "USD",
        **_money_fields(o),
        "presentment_currency": o.get("presentmentCurrencyCode") or None,
        **note_facts(o.get("note"), tags),
        "raw": raw,
        "lines": [_line(o, li) for li in _nodes(o.get("lineItems"))],
        "fulfillments": [_parcel(f) for f in o.get("fulfillments") or []],
    }


# our column (shop currency; "p_" + column is the shopper's currency): Shopify field
MONEY_FIELDS = {
    "subtotal": "subtotalPriceSet",
    "discounts": "totalDiscountsSet",
    "shipping": "totalShippingPriceSet",
    "tax": "totalTaxSet",
    "total": "totalPriceSet",
    "total_refunded": "totalRefundedSet",
}


def _money_fields(o: dict[str, Any]) -> dict[str, float | None]:
    """The order's totals in the shop's currency (0 when missing) and the shopper's (None when
    missing)."""
    out: dict[str, float | None] = {}
    for col, field in MONEY_FIELDS.items():
        out[col] = _amount(o.get(field), "shopMoney") or 0
        out["p_" + col] = _amount(o.get(field), "presentmentMoney")
    return out


def _line(o: dict[str, Any], li: dict[str, Any]) -> dict[str, Any]:
    """One order line. A cancelled order has nothing left to ship, so all of it counts as
    fulfilled."""
    current = int(_first(li.get("currentQuantity"), li.get("quantity"), 0))
    still_open = (
        0 if o.get("cancelledAt") else min(int(li.get("unfulfilledQuantity") or 0), current)
    )
    return {
        "external_id": li.get("id"),
        "product_external_id": (li.get("product") or {}).get("id"),
        "variant_external_id": (li.get("variant") or {}).get("id"),
        "sku": li.get("sku") or None,
        "title": li.get("title") or "Item",
        "variant_title": li.get("variantTitle") or None,
        "product_type": (li.get("product") or {}).get("productType") or None,
        "tags": [],
        "quantity": int(li.get("quantity") or 0),
        "unit_price": _amount(li.get("originalUnitPriceSet"), "shopMoney") or 0,
        "discount": _amount(li.get("totalDiscountSet"), "shopMoney") or 0,
        "fulfilled_quantity": max(current - still_open, 0),
        "currency": o.get("currencyCode") or None,
    }


def _parcel(f: dict[str, Any]) -> dict[str, Any]:
    """One fulfillment (parcel) with its tracking numbers, lines and carrier scans."""
    info = [t for t in f.get("trackingInfo") or [] if t]
    return {
        "external_id": f.get("id"),
        "status": f.get("status") or None,
        "display_status": f.get("displayStatus") or None,
        "service": (f.get("service") or {}).get("serviceName") or None,
        "carrier_name_raw": next((t["company"] for t in info if t.get("company")), None),
        "tracking_numbers": [t["number"] for t in info if t.get("number")],
        "tracking_urls": [t["url"] for t in info if t.get("url")],
        "src_created_at": f.get("createdAt") or None,
        "in_transit_at": f.get("inTransitAt") or None,
        "estimated_delivery_at": f.get("estimatedDeliveryAt") or None,
        "delivered_at": f.get("deliveredAt") or None,
        "src_updated_at": f.get("updatedAt") or None,
        "lines": [
            {"line_external_id": x["lineItem"]["id"], "quantity": int(x.get("quantity") or 0)}
            for x in _nodes(f.get("fulfillmentLineItems"))
            if (x.get("lineItem") or {}).get("id")
        ],
        "events": [
            {
                "external_id": e.get("id"),
                "status": e.get("status") or None,
                "happened_at": e.get("happenedAt") or None,
                "message": e.get("message") or None,
                "city": e.get("city") or None,
                "province": e.get("province") or None,
                "country": e.get("country") or None,
            }
            for e in _nodes(f.get("events"))
        ],
    }


def order_number(name: Any) -> int | None:
    """ "#RBP9361" -> 9361; None when the name ends in no number."""
    m = re.search(r"(\d+)\s*$", str(name or ""))
    return int(m.group(1)) if m else None


def note_facts(note: Any, tags: list[Any]) -> dict[str, Any]:
    """Reship / replacement and "DONE" facts from the tags and the note. Facts only, never the
    note."""
    text, tag_text = str(note or ""), " ".join(str(t) for t in tags)
    is_reship = bool(RESHIP_WORD.search(tag_text) or RESHIP_WORD.search(text))
    reship_of = None
    if is_reship:
        m = ORDER_REF.search(text) or ORDER_REF.search(tag_text)
        reship_of = "#" + m.group(1).upper() if m else None
    return {
        "is_reship": is_reship,
        "reship_of_order_name": reship_of,
        "note_done": bool(DONE_WORD.search(text)),
    }


def _utm(visit: dict[str, Any]) -> dict[str, str | None]:
    """UTM values from Shopify's journey summary, else from the landing page address."""
    given = visit.get("utmParameters") or {}
    from_url = _utm_from_url(visit.get("landingPage"))
    return {k: given.get(k) or from_url.get(k) or None for k in UTM_KEYS}


def _utm_from_url(url: Any) -> dict[str, str]:
    """utm_* values in a (possibly relative) landing page address; empty when none."""
    if not url:
        return {}
    try:
        query = parse_qs(urlsplit(urljoin("https://x.invalid/", str(url))).query)
    except ValueError:  # not an address: no UTMs
        return {}
    return {k: query["utm_" + k][0] for k in UTM_KEYS if query.get("utm_" + k)}


def _amount(money: Any, which: str) -> float | None:
    """A Shopify MoneyBag amount as a number; None when missing or unreadable."""
    raw = ((money or {}).get(which) or {}).get("amount")
    if raw is None or raw == "":
        return None
    try:
        n = float(raw)
    except TypeError, ValueError:
        return None
    return n if math.isfinite(n) else None


def _first(*values: Any) -> Any:
    """The first value that is not None."""
    return next((v for v in values if v is not None), None)


def _nodes(connection: Any) -> list[dict[str, Any]]:
    """The items of a GraphQL connection ({nodes: [...]}) or of a plain list."""
    if isinstance(connection, list):
        return connection
    return list((connection or {}).get("nodes") or [])

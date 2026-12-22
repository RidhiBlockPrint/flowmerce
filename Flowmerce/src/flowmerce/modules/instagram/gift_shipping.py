"""Gifts as Shipping shows them (owner, 22 Dec 2026; plan: docs/plans/instagram-gift-go-live.md,
2.4 and 4.3): the Gift items list under Shipping > Shipments, and the gifts the order search finds.
Read only. Shipping calls this file; the gifts and their tracking stay Instagram's records, read
from the same view as Instagram > Gift orders, so the two never disagree. Customers' orders never
pass through here.

A gift is listed from the moment Amazon has it until it is delivered or cancelled: Shipping never
shows delivered orders (they stay in Instagram > Gift orders). The search finds every real gift. No
price, fee or worth is given: Shipping may be open to people who do not see money.

Errors: loud. A read that fails is raised, never answered as an empty list or as "With Amazon" for a
gift that may have arrived; the Shipping route says what happened.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Final

from ..shipping.amazon_mcf import carrier_name, track_url
from . import gift_data as gdata
from . import gifts, service

LISTED_STATES: Final = ("problem", "cancelling", "with_amazon", "shipped")


def gift_items_page(brand: str, typed: str, page: int) -> dict[str, Any]:
    """A page of the brand's gifts on their way (both brands on All): the ones with a problem
    first, then the one sent longest ago. `typed` keeps those whose number or tracking holds it.
    A page past the end answers the last one: the list shortens as gifts arrive."""
    on_the_way = [g for g in _real_gifts(brand) if g["listed"] and _holds(g, typed)]
    ordered = sorted(on_the_way, key=lambda g: (g["state"] != "problem", g["sent_at"] or ""))
    page = min(page, max(len(ordered) - 1, 0) // service.PAGE_SIZE)
    start = page * service.PAGE_SIZE
    return {
        "gifts": ordered[start : start + service.PAGE_SIZE],
        "total": len(ordered),
        "page": page,
        "page_size": service.PAGE_SIZE,
    }


def find_gifts(brand: str, typed: str, limit: int) -> list[dict[str, Any]]:
    """The newest gifts whose number or tracking number holds the text, delivered ones too."""
    return [g for g in reversed(_real_gifts(brand)) if _holds(g, typed)][:limit]


def _real_gifts(brand: str) -> list[dict[str, Any]]:
    """Every gift ever sent, or being sent, for the brand, oldest first, with Amazon's parcels."""
    orders = gdata.real_gifts([s["id"] for s in service._stores(brand)])
    by_order: dict[str, list[dict[str, Any]]] = {}
    for p in gdata.all_parcels() if orders else []:
        by_order.setdefault(p["order_id"], []).append(p)
    return [_gift(o, by_order.get(o["id"], [])) for o in orders]


def _gift(order: Mapping[str, Any], parcels: list[dict[str, Any]]) -> dict[str, Any]:
    collab = order.get("collab") or {}
    state = gifts.shown_state(order, parcels)
    return {
        "number": order["order_ref"],
        "brand": service._brand_of(order["store_id"]),
        "handle": (collab.get("creator") or {}).get("handle"),
        "round": collab.get("round"),
        "items": [{k: x.get(k) for k in ("product", "size", "quantity")} for x in order["items"]],
        "state": state,
        "listed": state in LISTED_STATES,
        "reason": order.get("reason"),
        "sent_at": order.get("accepted_at"),
        "parcels": [_parcel(p) for p in parcels if gifts.has_left(p)],
    }


def _parcel(p: Mapping[str, Any]) -> dict[str, Any]:
    number = p.get("tracking_number") or ""  # Amazon can ship a parcel before it gives a number
    return {
        "carrier": carrier_name(p.get("carrier_code")),
        "tracking_number": number,
        "url": track_url(number) if number else "",
        "status": str(p.get("tracking_status") or "").replace("_", " ").lower(),
        "last_scan_at": p.get("last_scan_at"),
        "delivered_at": p.get("delivered_at"),
    }


def _holds(gift: Mapping[str, Any], typed: str) -> bool:
    """Whether the gift's number, or one of its tracking numbers, holds the letters and digits
    typed."""
    wanted = _plain(typed)
    numbers = [gift["number"], *(p["tracking_number"] for p in gift["parcels"])]
    return any(wanted in _plain(n) for n in numbers)


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())

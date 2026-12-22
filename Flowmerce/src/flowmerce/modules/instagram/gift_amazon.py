"""What Gift orders asks Amazon (owner, 22 Dec 2026; plan: docs/plans/instagram-gift-go-live.md):
stock now, today's listed price, a fee quote per speed, placing a gift, looking one up, cancelling.
Everything goes through sync/amazon_sp.py, whose guard refuses any write that is not a gift's.

A person is waiting, so each call has a short limit and reads are asked twice at most; placing an
order is never repeated. Errors are AmazonError; `in_words` says them for the person. Amazon's own
text can repeat an address, so it is shown to the sender and never logged or stored.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Final
from urllib.parse import quote

import httpx

from ..sync.amazon import MARKETPLACE, STOCK, stock_query
from ..sync.amazon_map import map_stock_page
from ..sync.amazon_sp import MCF_ORDERS, AmazonError, SellingPartner, amazon_login
from .gifts import SPEEDS
from .service import InputError

PERSON_SECONDS: Final = 12.0
PERSON_TRIES: Final = 2
PRICES: Final = "/products/pricing/v0/price"
STOCK_AT_ONCE: Final = 50  # seller SKUs in one stock question
PRICES_AT_ONCE: Final = 20

_web = httpx.Client()  # one for all gift calls, so a stock read and its quote share a connection


def store_amazon(store_code: str) -> SellingPartner:
    """The store's Amazon; refused loudly on a computer without its keys (only the live server
    has them)."""
    login = amazon_login(store_code)
    if login is None:
        raise InputError(
            f"{store_code}: this Flowmerce has no Amazon login. Amazon can be asked only from the "
            "live Flowmerce."
        )
    return SellingPartner(login, _web, timeout=PERSON_SECONDS, tries=PERSON_TRIES)


def stock_now(amazon: SellingPartner, skus: list[str]) -> dict[str, int]:
    """Units Amazon can ship now, per seller SKU; one Amazon does not list is left out."""
    out: dict[str, int] = {}
    for some in _listed(skus, STOCK_AT_ONCE):
        query = {**stock_query(None), "sellerSkus": ",".join(some)}
        answer = amazon.get("Amazon gift stock", STOCK, query)
        rows = map_stock_page((answer.get("payload") or {}).get("inventorySummaries") or [])
        out |= {
            r["seller_sku"]: int(r["fulfillable"] or 0) for r in rows if r["seller_sku"] in some
        }
    return out


def prices_now(amazon: SellingPartner, skus: list[str]) -> dict[str, tuple[int, str]]:
    """Our listed price of one unit on Amazon today, any promotion included: {sku: (cents,
    currency)}. A SKU without a price is left out."""
    out: dict[str, tuple[int, str]] = {}
    for some in _listed(skus, PRICES_AT_ONCE):
        query = {"MarketplaceId": MARKETPLACE, "ItemType": "Sku", "Skus": ",".join(some)}
        answer = amazon.get("Amazon gift prices", PRICES, query)
        for row in answer.get("payload") or []:
            price = _listed_price(row)
            if price:
                out[str(row.get("SellerSKU"))] = price
    return out


def _listed(skus: list[str], size: int) -> list[list[str]]:
    """The SKUs in lists Amazon takes at once; one with a comma would be read as two, so it is
    left out (its stock is then unknown and its price typed)."""
    askable = sorted({s for s in skus if s and "," not in s})
    return [askable[i : i + size] for i in range(0, len(askable), size)]


def _listed_price(row: Mapping[str, Any]) -> tuple[int, str] | None:
    offers = (row.get("Product") or {}).get("Offers") or []
    for offer in offers:
        if offer.get("SellerSKU") not in (None, row.get("SellerSKU")):
            continue
        listed = (offer.get("BuyingPrice") or {}).get("ListingPrice") or offer.get("RegularPrice")
        cents = _cents((listed or {}).get("Amount"))
        if cents:
            return cents, str(listed.get("CurrencyCode") or "")
    return None


def quotes(
    amazon: SellingPartner, address: Mapping[str, str], lines: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Amazon's fee and arrival dates per speed: {speed: {ok, fee_cents, currency, arrive_from,
    arrive_by, why}}. ok is False, with the reason, when Amazon cannot ship it or names no fee."""
    body = {
        "marketplaceId": MARKETPLACE,
        "address": _address(address),
        "items": _items(lines),
        "shippingSpeedCategories": list(SPEEDS),
    }
    payload = amazon.quote(body).get("payload") or {}
    found = {p.get("shippingSpeedCategory"): p for p in payload.get("fulfillmentPreviews") or []}
    return {s: _quote(found.get(s)) for s in SPEEDS}


def _quote(preview: Mapping[str, Any] | None) -> dict[str, Any]:
    preview = preview or {}
    fee, currency = _fee(preview.get("estimatedFees") or [])
    parcels = preview.get("fulfillmentPreviewShipments") or []
    first = [str(p["earliestArrivalDate"])[:10] for p in parcels if p.get("earliestArrivalDate")]
    last = [str(p["latestArrivalDate"])[:10] for p in parcels if p.get("latestArrivalDate")]
    ships = bool(preview.get("isFulfillable"))
    why = None if ships and fee is not None else _why_not(preview, ships)
    return {
        "ok": why is None,
        "fee_cents": fee,
        "currency": currency,
        "arrive_from": min(first, default=None),
        "arrive_by": max(last, default=None),
        "why": why,
    }


def _why_not(preview: Mapping[str, Any], ships: bool) -> str:
    if ships:
        return "Amazon gave no fee"
    if not preview:
        return "Amazon does not offer this speed"
    items = preview.get("unfulfillablePreviewItems") or []
    codes = [r for i in items for r in i.get("itemUnfulfillableReasons") or []]
    codes += preview.get("orderUnfulfillableReasons") or []
    said = ", ".join(sorted({str(c) for c in codes}))
    return f"Amazon cannot ship this{f' ({said})' if said else ''}"


def _fee(fees: list[Mapping[str, Any]]) -> tuple[int | None, str | None]:
    """All of Amazon's fees added, rounded once to cents; none at all, or mixed currencies, is no
    fee (never $0)."""
    amounts = [f.get("amount") or {} for f in fees]
    money = {a.get("currencyCode") for a in amounts}
    values = [_decimal(a.get("value")) for a in amounts]
    if len(money) != 1 or None in values:
        return None, None
    return _whole_cents(sum((v for v in values if v is not None), Decimal(0))), str(money.pop())


def place(
    amazon: SellingPartner, order: Mapping[str, Any], address: Mapping[str, str], note: str
) -> None:
    """Send the gift order to Amazon, once. FillOrKill: Amazon ships all of it or nothing."""
    amazon.create_gift_order(
        {
            "marketplaceId": MARKETPLACE,
            "sellerFulfillmentOrderId": order["order_ref"],
            "displayableOrderId": order["order_ref"],
            "displayableOrderDate": f"{str(order['created_at'])[:10]}T00:00:00Z",
            "displayableOrderComment": note,
            "shippingSpeedCategory": order["speed"],
            "fulfillmentAction": "Ship",
            "fulfillmentPolicy": "FillOrKill",
            "destinationAddress": _address(address),
            "items": _items(order["items"]),
        }
    )


def find(amazon: SellingPartner, order_ref: str) -> dict[str, Any] | None:
    """The gift as Amazon has it: {status, items: {seller_sku: quantity}}; None when Amazon has no
    order with this number."""
    try:
        answer = amazon.get("Amazon gift lookup", f"{MCF_ORDERS}/{quote(order_ref, safe='')}")
    except AmazonError as e:
        if e.gone():
            return None
        raise
    payload = answer.get("payload") or {}
    status = (payload.get("fulfillmentOrder") or {}).get("fulfillmentOrderStatus")
    if not status:
        raise AmazonError("Amazon gift lookup", 0, "the answer held no order")
    items: dict[str, int] = {}
    for line in payload.get("fulfillmentOrderItems") or []:
        sku = str(line.get("sellerSku") or "")
        items[sku] = items.get(sku, 0) + int(line.get("quantity") or 0)
    return {"status": str(status).upper(), "items": items}


def in_words(e: AmazonError) -> str:
    """What went wrong at Amazon and what to do, for the person who pressed the button."""
    if e.status == 0:
        return "Amazon did not answer. Try again in a minute."
    if e.status in (401, 403):
        return (
            f"Amazon does not allow this ({e.status}). The Flowmerce app's role in Seller Central "
            "has to allow it."
        )
    if e.status == 429 or e.status >= 500:
        return f"Amazon is busy ({e.status}). Try again in a minute."
    return f"Amazon refused it: {e.reason}"


def _address(a: Mapping[str, str]) -> dict[str, str]:
    asked = {
        "name": a["name"],
        "addressLine1": a["line1"],
        "addressLine2": a["line2"],
        "city": a["city"],
        "stateOrRegion": a["state"],
        "postalCode": a["zip"],
        "countryCode": "US",
        "phone": a["phone"],
    }
    return {k: v for k, v in asked.items() if v}


def _items(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "sellerSku": x["seller_sku"],
            "sellerFulfillmentOrderItemId": str(n),
            "quantity": x["quantity"],
        }
        for n, x in enumerate(lines, start=1)
    ]


def _decimal(value: Any) -> Decimal | None:
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() and number >= 0 else None


def _cents(value: Any) -> int | None:
    number = _decimal(value)
    return None if number is None else _whole_cents(number)


def _whole_cents(amount: Decimal) -> int:
    return int((amount * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))

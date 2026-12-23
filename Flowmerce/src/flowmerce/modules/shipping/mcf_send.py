"""Shipping > Send to Amazon (MCF): Shopify orders that Amazon's own stock (FBA) can ship, Amazon's price and date for
each speed, the Send itself, and the tracking of every MCF order. Ported from the Apps Script flow the team used
(Pricing-API Mcf.gs: preview, create, status; McfTrack.gs: the flags) and the R1 ERP Shopify-orders screen (ready /
part / no stock / sent).

Rules kept from those tools:
* The MCF order id is "SHOP-" + the Shopify order name in capitals, letters and digits only (#5798 -> SHOP-5798), so a
  second Send of the same order is refused by Amazon as a duplicate and counted as "already sent". When the only MCF
  orders under that id were cancelled or could not be shipped, the next Send uses SHOP-5798-2, -3...
* An order ships only from its own store's Amazon account (Ridhi's from Ridhi's, CPC's from CPC's), never the other.
* Amazon's own MCF list decides whether an order was sent; cancelled, invalid and unfulfillable do not count.
* Address limits: name 50, lines 60, city 50, state 150, postcode 20, country 2, phone 20 characters.
* A refunded order is never offered or sent; partly refunded counts as refunded (owner, 5 Dec 2026). The Send asks
  Shopify again, because the list can be older than the refund.
* Nothing is written back to Shopify (Shopify is read-only for Shipping). Amazon fulfils; the shared Shopify sync and
  the Amazon MCF sync bring the result back.

Where the data comes from: the list reads flowmerce.shop_order / order_line (the shared Shopify sync), flowmerce.
fba_stock and the view flowmerce.amazon_mcf_packages (the Amazon sync). Preview and Send read the order once more from
Shopify (the address is never stored, never logged and never sent to the browser beyond city, state and country) and
call Amazon's Fulfillment Outbound API (2020-07-01). Track asks Amazon live for one MCF order.

Error strategy (PROJECT_RULES): the Send fails loudly with Amazon's own reason (money and stock). That reason can repeat
the customer's address, so the log and the audit history keep only Amazon's status and code. The list falls back
quietly: an unreadable MCF or stock source shows the orders with that part marked unavailable, and the reason goes to
the log. Only the new database (schema flowmerce) has the tables; on the old one the page says so.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

from ..seo.util import HttpError
from .board import STORE_BRAND, brand_stores, iso, shopify_url, ts
from .supabase import SupabaseClient, SupabaseError

log = logging.getLogger(__name__)

MARKETPLACE = "ATVPDKIKX0DER"  # amazon.com
OUTBOUND = "/fba/outbound/2020-07-01"
SPEEDS = ("Standard", "Expedited", "Priority")
WINDOW_DAYS = 60  # Shopify orders this recent are offered
TRACK_DAYS = 60  # MCF orders this recent are tracked on the page
PAGE_ROWS = 1000
MAX_ROWS = 6000  # per source, so one request can never read a whole table
JUST_SENT_SECONDS = 45 * 60  # until the 5-minute Amazon sync has the order
DEFAULT_COMMENT = "Thank you for your order."
US_TIME = ZoneInfo(
    "America/New_York"
)  # "late" is judged on the US calendar day, where the customer is
LIMITS = {
    "name": 50,
    "addressLine1": 60,
    "addressLine2": 60,
    "city": 50,
    "stateOrRegion": 150,
    "postalCode": 20,
    "countryCode": 2,
    "phone": 20,
}
CLOSED = {
    "cancelled",
    "invalid",
    "unfulfillable",
}  # an MCF order in these states did not send the order
PROBLEM_WORDS = (
    "RETURN",
    "UNDELIVER",
    "LOST",
    "DAMAGE",
    "EXCEPTION",
    "ATTEMPT",
    "PICKUP",
    "CUSTOMER_ACTION",
    "DELAY",
    "HOLD",
    "ADDRESS",
    "REFUSED",
)

# flag -> (label, tone, rank: lower is worse). McfTrack.gs order, worst first.
FLAGS: dict[str, tuple[str, str, int]] = {
    "problem": ("Carrier problem", "crit", 0),
    "cannot_ship": ("Amazon cannot ship", "crit", 1),
    "late": ("Late", "crit", 2),
    "stuck": ("No scan for 3+ days", "warn", 3),
    "not_shipped": ("Not shipped after 2 days", "warn", 4),
    "no_tracking_info": ("Tracking not available", "warn", 5),
    "no_number": ("No tracking number yet", "info", 6),
    "check_by_hand": ("Check by hand (30+ days)", "warn", 7),
    "waiting": ("Waiting to ship", "info", 8),
    "on_the_way": ("On the way", "ok", 9),
    "delivered": ("Delivered", "ok", 10),
    "cancelled": ("Cancelled", "neutral", 11),
}
NEEDS_ACTION = {
    "problem",
    "cannot_ship",
    "late",
    "stuck",
    "not_shipped",
    "no_tracking_info",
    "check_by_hand",
}

ORDER_COLUMNS = (
    "id,store_id,external_id,name,order_number,src_created_at,financial_status,fulfillment_status,ship_city,"
    "ship_province,ship_country,currency,total,"
    "order_line(external_id,sku,title,variant_title,quantity,fulfilled_quantity,variant_id)"
)
STOCK_COLUMNS = "store_id,seller_sku,variant_id,fulfillable,inbound,reserved,as_of"
PACKAGE_COLUMNS = (
    "sfo_id,store,displayable_order_id,order_status,received_at,shipment_status,shipped_at,package_number,"
    "tracking_number,carrier_code,estimated_arrival,tracking_status,tracking_status_text,delivered_at,last_event_at,"
    "last_event_text"
)
CLOSED_FINANCE = {"REFUNDED", "PARTIALLY_REFUNDED", "VOIDED"}


# ------------------------------------------------------------------------------------------------ pure rules
def order_key(order_name: str) -> str:
    """The Shopify order name in capitals, letters and digits only: "#5798" -> "5798", "#RBP-12" -> "RBP12"."""
    return re.sub(r"[^A-Za-z0-9]", "", order_name or "").upper()


def mcf_id(order_name: str, n: int = 1) -> str:
    """The MCF order id for a Shopify order: SHOP-5798, or SHOP-5798-2 for the second try."""
    key = order_key(order_name)
    if not key:
        raise HttpError(400, "The order has no usable order number.", "bad_request")
    return f"SHOP-{key}" if n <= 1 else f"SHOP-{key}-{n}"


def matches_order(p: dict[str, Any], store: str, order_name: str, order_number: Any) -> bool:
    """Whether an MCF row belongs to this Shopify order: its id is SHOP-<key>(-n), or (same store) Amazon's
    displayed order number is the Shopify number. `p` is a view row (sfo_id, displayable_order_id) or a grouped MCF
    order (sfoId, shown)."""
    key = order_key(order_name)
    sfo = str(p.get("sfo_id") or p.get("sfoId") or "").upper()
    if key and re.fullmatch(rf"SHOP-?{re.escape(key)}(-\d+)?", sfo):
        return True
    shown = re.sub(r"\D", "", str(p.get("displayable_order_id") or p.get("shown") or ""))
    number = re.sub(r"\D", "", str(order_number or ""))
    return bool(number) and shown == number and (p.get("store") or store) == store


def file_by_order(mcf: list[dict[str, Any]]) -> dict[str, dict[int, dict[str, Any]]]:
    """The MCF orders, each with its place in the list, filed under the Shopify order its id names and under Amazon's
    displayed number. Comparing every order with every MCF order took 14 of the page's 18 seconds on live (23 Dec 2026)."""
    filed: dict[str, dict[int, dict[str, Any]]] = {}
    for i, m in enumerate(mcf):
        named = re.fullmatch(r"SHOP-?([A-Z0-9]+)(-\d+)?", str(m.get("sfoId") or "").upper())
        shown = re.sub(r"\D", "", str(m.get("shown") or ""))
        for key in {named[1] if named else "", shown} - {""}:
            filed.setdefault(key, {})[i] = m
    return filed


def mcf_of_order(
    filed: dict[str, dict[int, dict[str, Any]]], store: str, order: dict[str, Any]
) -> list[dict[str, Any]]:
    """The MCF orders of one Shopify order, in the order they were read. The filing (file_by_order) only narrows the
    search: matches_order decides."""
    name, number = order.get("name") or "", order.get("order_number")
    keys = (order_key(name), re.sub(r"\D", "", str(number or "")))
    found = {i: m for key in keys for i, m in filed.get(key, {}).items()}
    return [found[i] for i in sorted(found) if matches_order(found[i], store, name, number)]


def next_mcf_id(order_name: str, existing: Iterable[str]) -> str:
    """The first free MCF id for the order: SHOP-<key>, then -2, -3... after ids already used (closed ones)."""
    used = {s.upper() for s in existing}
    n = 1
    while mcf_id(order_name, n) in used:
        n += 1
    return mcf_id(order_name, n)


def cents(value: Any) -> int | None:
    """An Amazon amount ("4.95", 4.95) in whole cents, rounded once; None when it is not a number."""
    try:
        return int((Decimal(str(value)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    except InvalidOperation, ValueError:
        return None


def clip(field_name: str, value: Any) -> str:
    """One address field, trimmed to Amazon's limit."""
    return str(value or "").strip()[: LIMITS[field_name]]


def address_of(a: dict[str, Any] | None) -> dict[str, str]:
    """Shopify's shipping address in Amazon's shape. Raises when Shopify gave no street or no name (the app may lack
    Shopify's permission for customer details)."""
    a = a or {}
    name = (
        a.get("name")
        or " ".join(x for x in (a.get("firstName"), a.get("lastName")) if x)
        or a.get("company")
    )
    if not a.get("address1") or not name:
        raise HttpError(
            422,
            "Shopify did not give this order's shipping name and street. Check the order has a shipping address; if it "
            "does, the Shopify app needs access to customer details (protected customer data).",
            "no_address",
        )
    out = {
        "name": clip("name", name),
        "addressLine1": clip("addressLine1", a.get("address1")),
        "city": clip("city", a.get("city")),
        "stateOrRegion": clip("stateOrRegion", a.get("provinceCode") or a.get("province")),
        "postalCode": clip("postalCode", a.get("zip")),
        "countryCode": clip("countryCode", a.get("countryCodeV2") or "US"),
    }
    if a.get("address2"):
        out["addressLine2"] = clip("addressLine2", a["address2"])
    if a.get("phone"):
        out["phone"] = clip("phone", a["phone"])
    return out


@dataclass
class Line:
    """One open line of a Shopify order, with the Amazon stock that can ship it."""

    line_id: str
    sku: str | None
    title: str
    variant: str
    need: int  # still to send
    amazon_sku: str | None = None  # Amazon's seller SKU (may differ from the Shopify SKU)
    fulfillable: int | None = None  # None: Amazon has no stock row for it
    inbound: int = 0

    @property
    def ok(self) -> bool:
        """Amazon has enough sellable stock for this line."""
        return bool(self.amazon_sku) and (self.fulfillable or 0) >= self.need

    def view(self) -> dict[str, Any]:
        """The line as the page shows it."""
        return {
            "lineId": self.line_id,
            "sku": self.sku,
            "amazonSku": self.amazon_sku,
            "title": self.title,
            "variant": self.variant,
            "need": self.need,
            "fulfillable": self.fulfillable,
            "inbound": self.inbound,
            "ok": self.ok,
        }


def open_lines(rows: Iterable[dict[str, Any]]) -> list[Line]:
    """The order's lines with something left to send."""
    out = []
    for r in rows:
        need = int(r.get("quantity") or 0) - int(r.get("fulfilled_quantity") or 0)
        if need > 0:
            out.append(
                Line(
                    str(r.get("external_id") or ""),
                    r.get("sku") or None,
                    r.get("title") or "Item",
                    r.get("variant_title") or "",
                    need,
                )
            )
    return out


def match_stock(
    lines: list[Line], stock: list[dict[str, Any]], variant_of: dict[str, Any] | None = None
) -> None:
    """Fills each line's Amazon SKU and stock from the store's FBA rows, matched by seller SKU = Shopify SKU or by
    the same product variant. With several rows the one with the most sellable stock wins."""
    variant_of = variant_of or {}
    for ln in lines:
        variant = variant_of.get(ln.line_id)
        rows = [
            s
            for s in stock
            if (ln.sku and s.get("seller_sku") == ln.sku)
            or (variant and s.get("variant_id") == variant)
        ]
        if not rows:
            continue
        best = max(
            rows, key=lambda s: (int(s.get("fulfillable") or 0), s.get("seller_sku") == ln.sku)
        )
        ln.amazon_sku = best.get("seller_sku") or None
        ln.fulfillable = int(best.get("fulfillable") or 0)
        ln.inbound = int(best.get("inbound") or 0)


def verdict(lines: list[Line], sent: bool) -> str:
    """sent (an open MCF order exists), ready (Amazon can ship every line), part (some lines), no_sku (no line has a
    SKU at all) or no_stock."""
    if sent:
        return "sent"
    ok = sum(1 for ln in lines if ln.ok)
    if lines and ok == len(lines):
        return "ready"
    if ok:
        return "part"
    if lines and not any(ln.sku for ln in lines):
        return "no_sku"
    return "no_stock"


def flag(order: dict[str, Any], now: datetime) -> str:
    """The MCF order's state for the team (McfTrack.gs rules). `order` has status, receivedAt and packages
    [{status, trackingNumber, shipped, eta, lastEventAt, lastEventText}]."""
    status = (order.get("status") or "").lower()
    packages = order.get("packages") or []
    if status == "cancelled":
        return "cancelled"
    if packages and all((p.get("status") or "").upper() == "DELIVERED" for p in packages):
        return "delivered"
    texts = " ".join(
        f"{p.get('status') or ''} {p.get('lastEventText') or ''}" for p in packages
    ).upper()
    if any(w in texts for w in PROBLEM_WORDS):
        return "problem"
    if status in ("unfulfillable", "invalid"):
        return "cannot_ship"
    today_us = now.astimezone(US_TIME).date()
    open_parcels = [p for p in packages if (p.get("status") or "").upper() != "DELIVERED"]
    if any((eta := _day(p.get("eta"))) and eta < today_us for p in open_parcels):
        return "late"
    received = ts(order.get("receivedAt"))
    shipped = [p for p in open_parcels if p.get("shipped") or p.get("trackingNumber")]
    if shipped and all(_older(p.get("lastEventAt") or p.get("shipped"), now, 3) for p in shipped):
        return "stuck"
    if (
        not shipped
        and status not in ("complete", "completepartialled")
        and _older(received, now, 2)
    ):
        return "not_shipped"
    if shipped and any(
        (p.get("status") or "").upper() in ("NOT_AVAILABLE", "UNKNOWN") for p in shipped
    ):
        return "no_tracking_info"
    if any(p.get("shipped") and not p.get("trackingNumber") for p in open_parcels):
        return "no_number"
    if _older(received, now, 30):
        return "check_by_hand"
    if not shipped:
        return "waiting"
    return "on_the_way"


def _day(v: Any) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def _older(v: Any, now: datetime, days: int) -> bool:
    d = v if isinstance(v, datetime) else ts(v)
    return d is not None and now - d > timedelta(days=days)


def group_packages(rows: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """amazon_mcf_packages rows (one per package, or one per order with no package yet) -> one entry per MCF order."""
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        sfo = str(r.get("sfo_id") or "")
        if not sfo:
            continue
        o = out.setdefault(
            sfo,
            {
                "sfoId": sfo,
                "store": r.get("store"),
                "shown": r.get("displayable_order_id"),
                "status": r.get("order_status") or "",
                "receivedAt": r.get("received_at"),
                "packages": [],
            },
        )
        if r.get("package_number") or r.get("tracking_number"):
            o["packages"].append(
                {
                    "number": r.get("package_number"),
                    "trackingNumber": r.get("tracking_number") or None,
                    "carrier": r.get("carrier_code") or "",
                    "status": r.get("tracking_status") or "",
                    "statusText": r.get("tracking_status_text") or "",
                    "shipped": r.get("shipped_at"),
                    "eta": r.get("estimated_arrival"),
                    "deliveredAt": r.get("delivered_at"),
                    "lastEventAt": r.get("last_event_at"),
                    "lastEventText": r.get("last_event_text") or "",
                }
            )
    return out


def with_flag(o: dict[str, Any], now: datetime) -> dict[str, Any]:
    """An MCF order with its flag, label and tone."""
    f = flag(o, now)
    label, tone, rank = FLAGS[f]
    return {
        **o,
        "flag": f,
        "flagLabel": label,
        "tone": tone,
        "rank": rank,
        "needsAction": f in NEEDS_ACTION,
        "closed": (o.get("status") or "").lower() in CLOSED,
    }


def mcf_body(
    order: dict[str, Any],
    address: dict[str, str],
    lines: list[Line],
    speed: str,
    sfo_id: str,
    comment: str = "",
    preview: bool = False,
) -> dict[str, Any]:
    """Amazon's request body (Mcf.gs mcfBody_): the lines Amazon can ship, by Amazon's seller SKU."""
    items = [
        {
            "sellerSku": ln.amazon_sku,
            "sellerFulfillmentOrderItemId": str(i + 1),
            "quantity": ln.need,
        }
        for i, ln in enumerate(x for x in lines if x.ok)
    ]
    if not items:
        raise HttpError(409, "Amazon has no stock for any item of this order.", "no_stock")
    if preview:
        return {
            "marketplaceId": MARKETPLACE,
            "address": address,
            "items": items,
            "shippingSpeedCategories": list(SPEEDS),
        }
    if speed not in SPEEDS:
        raise HttpError(400, "Choose Standard, Expedited or Priority.", "bad_request")
    placed = ts(order.get("createdAt")) or datetime.now(UTC)
    return {
        "marketplaceId": MARKETPLACE,
        "sellerFulfillmentOrderId": sfo_id,
        "displayableOrderId": str(order.get("name") or sfo_id).lstrip("#")[:40],
        "displayableOrderDate": placed.strftime("%Y-%m-%dT00:00:00Z"),
        "displayableOrderComment": (comment.strip() or DEFAULT_COMMENT)[:1000],
        "shippingSpeedCategory": speed,
        "destinationAddress": address,
        "items": items,
    }


def read_preview(answer: dict[str, Any]) -> list[dict[str, Any]]:
    """Amazon's preview answer -> one option per speed: can ship, fee in cents, arrival dates, what it cannot ship."""
    previews = ((answer.get("payload") or {}).get("fulfillmentPreviews")) or []
    out = []
    for p in previews:
        fees = p.get("estimatedFees") or []
        amounts = [cents((f.get("amount") or {}).get("value")) for f in fees]
        currency = next(
            ((f.get("amount") or {}).get("currencyCode") for f in fees if f.get("amount")), "USD"
        )
        shipments = p.get("fulfillmentPreviewShipments") or []
        weight = p.get("estimatedShippingWeight") or {}
        out.append(
            {
                "speed": p.get("shippingSpeedCategory"),
                "fulfillable": bool(p.get("isFulfillable")),
                "feeCents": sum(a for a in amounts if a is not None)
                if fees and None not in amounts
                else None,
                "currency": currency,
                "fees": [
                    {"name": f.get("name"), "cents": cents((f.get("amount") or {}).get("value"))}
                    for f in fees
                ],
                "earliestArrival": min(
                    (
                        s.get("earliestArrivalDate")
                        for s in shipments
                        if s.get("earliestArrivalDate")
                    ),
                    default=None,
                ),
                "latestArrival": max(
                    (s.get("latestArrivalDate") for s in shipments if s.get("latestArrivalDate")),
                    default=None,
                ),
                "weight": f"{weight.get('value')} {weight.get('unit', '').lower()}".strip()
                if weight.get("value")
                else None,
                "unfulfillable": [
                    {
                        "sku": u.get("sellerSku"),
                        "quantity": u.get("quantity"),
                        "reasons": u.get("itemUnfulfillableReasons") or [],
                    }
                    for u in p.get("unfulfillablePreviewItems") or []
                ],
            }
        )
    order = {s: i for i, s in enumerate(SPEEDS)}
    return sorted(out, key=lambda o: order.get(o["speed"] or "", 9))


def read_status(answer: dict[str, Any]) -> dict[str, Any]:
    """Amazon's getFulfillmentOrder answer -> the order status and its parcels."""
    p = answer.get("payload") or {}
    fo = p.get("fulfillmentOrder") or {}
    parcels = []
    for s in p.get("fulfillmentShipments") or []:
        for pk in s.get("fulfillmentShipmentPackage") or []:
            parcels.append(
                {
                    "number": pk.get("packageNumber"),
                    "trackingNumber": pk.get("trackingNumber"),
                    "carrier": pk.get("carrierCode") or "",
                    "shipment": s.get("fulfillmentShipmentStatus"),
                    "shipped": s.get("shippingDate"),
                    "eta": pk.get("estimatedArrivalDate") or s.get("estimatedArrivalDate"),
                }
            )
    return {
        "sfoId": fo.get("sellerFulfillmentOrderId"),
        "status": fo.get("fulfillmentOrderStatus") or "",
        "receivedAt": fo.get("receivedDate"),
        "updatedAt": fo.get("statusUpdatedDate"),
        "speed": fo.get("shippingSpeedCategory"),
        "parcels": parcels,
    }


def read_tracking(answer: dict[str, Any]) -> dict[str, Any]:
    """Amazon's package tracking answer -> status, ETA and the scans, newest first. No street address."""
    p = answer.get("payload") or {}
    events = [
        {
            "at": e.get("eventDate"),
            "code": e.get("eventCode"),
            "text": e.get("eventDescription") or "",
            "city": (e.get("eventAddress") or {}).get("city"),
            "state": (e.get("eventAddress") or {}).get("state"),
        }
        for e in p.get("trackingEvents") or []
    ]
    events.sort(key=lambda e: str(e["at"] or ""), reverse=True)
    return {
        "status": p.get("currentStatus") or "",
        "statusText": p.get("currentStatusDescription") or "",
        "eta": p.get("estimatedArrivalDate"),
        "link": p.get("customerTrackingLink") or None,
        "signedBy": bool(p.get("signedForBy")),
        "events": events[:40],
    }


def is_duplicate(e: Exception) -> bool:
    """Amazon refused a create because that MCF order id already exists."""
    text = str(e).lower()
    return "duplicate" in text or "already exists" in text


# ------------------------------------------------------------------------------------------------ the list
@dataclass
class Sources:
    """What the list reads, once per request."""

    stores: dict[str, str]  # code -> store id
    orders: list[dict[str, Any]]
    stock: list[dict[str, Any]] | None  # None: unreadable
    packages: list[dict[str, Any]] | None
    problems: list[str] = field(default_factory=list)


def _all(c: SupabaseClient, table: str, params: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Every row up to MAX_ROWS, a page at a time. `params` must sort the rows without ties, or a row on the edge of a
    page can come twice or not at all."""
    rows: list[dict[str, Any]] = []
    while len(rows) < MAX_ROWS:
        page = c.select(table, params, offset=len(rows), limit=PAGE_ROWS).rows
        rows.extend(page)
        if len(page) < PAGE_ROWS:
            break
    return rows


def _cut_short(what: str, rows: list[dict[str, Any]]) -> list[str]:
    """The page's warning when a source reached MAX_ROWS, so a row that is missing is never silent."""
    if len(rows) < MAX_ROWS:
        return []
    log.warning("MCF send: only the first %d rows of %s were read", MAX_ROWS, what)
    return [
        f"only the first {MAX_ROWS:,} rows of {what} were read, so an order's state can be wrong"
    ]


def store_ids(c: SupabaseClient, stores: tuple[str, ...]) -> dict[str, str]:
    """Store code -> store id in the new database."""
    rows = c.select(
        "store", [("select", "id,code"), ("code", f"in.({','.join(stores)})")], limit=20
    ).rows
    return {str(r["code"]): str(r["id"]) for r in rows if r.get("code") in stores}


def read_sources(c: SupabaseClient, brand: str, now: datetime) -> Sources:
    """The open Shopify orders, the stores' Amazon stock and the recent MCF orders. Orders failing to read raises
    (the page has nothing to show); stock or MCF failing is marked unavailable and logged."""
    stores = store_ids(c, brand_stores(brand))
    if not stores:
        return Sources({}, [], [], [])
    ids = ",".join(stores.values())
    since = (now - timedelta(days=WINDOW_DAYS)).isoformat()
    orders = _all(
        c,
        "shop_order",
        [
            ("select", ORDER_COLUMNS),
            ("store_id", f"in.({ids})"),
            ("cancelled_at", "is.null"),
            ("is_test", "is.false"),
            ("src_created_at", f"gte.{since}"),
            ("or", "(fulfillment_status.is.null,fulfillment_status.not.in.(FULFILLED,RESTOCKED))"),
            ("order", "src_created_at.desc,id"),  # the id: no order twice or missed between pages
        ],
    )
    src = Sources(stores, orders, None, None)
    try:
        src.stock = _all(
            c,
            "fba_stock",
            [
                ("select", STOCK_COLUMNS),
                ("store_id", f"in.({ids})"),
                ("or", "(fulfillable.gt.0,inbound.gt.0)"),
                ("order", "seller_sku,store_id"),
            ],
        )
        src.problems += _cut_short("Amazon stock", src.stock)
    except SupabaseError as e:
        log.warning("MCF send: Amazon stock could not be read: %s", e)
        src.problems.append("Amazon stock could not be read")
    track_since = (now - timedelta(days=TRACK_DAYS)).isoformat()
    try:
        src.packages = _all(
            c,
            "amazon_mcf_packages",
            [
                ("select", PACKAGE_COLUMNS),
                ("store", f"in.({','.join(stores)})"),
                ("received_at", f"gte.{track_since}"),
                ("order", "received_at.desc,store,sfo_id,package_number,tracking_number"),
            ],
        )
        src.problems += _cut_short("Amazon's MCF orders", src.packages)
    except SupabaseError as e:
        log.warning("MCF send: Amazon MCF orders could not be read: %s", e)
        src.problems.append("Amazon's MCF orders could not be read")
    return src


def build_list(
    src: Sources,
    now: datetime,
    accounts: dict[str, bool],
    just_sent: dict[tuple[str, str], tuple[str, float]] | None = None,
) -> dict[str, Any]:
    """The page: open orders with their verdict, the MCF orders with their tracking flag, and counts."""
    code_of = {v: k for k, v in src.stores.items()}
    mcf = [with_flag(o, now) for o in group_packages(src.packages or []).values()]
    filed = file_by_order(mcf)
    just_sent = just_sent or {}
    by_store: dict[str, list[dict[str, Any]]] = {}
    for s in src.stock or []:
        by_store.setdefault(str(s.get("store_id")), []).append(s)
    rows = []
    for o in src.orders:
        if closed_by_payment(o.get("financial_status")):
            continue
        store = code_of.get(str(o.get("store_id")), "")
        lines = open_lines(o.get("order_line") or [])
        if not lines:
            continue
        variants = {
            str(r.get("external_id")): r.get("variant_id") for r in o.get("order_line") or []
        }
        match_stock(lines, by_store.get(str(o.get("store_id")), []), variants)
        mine = sorted(
            mcf_of_order(filed, store, o),
            key=lambda m: str(m.get("receivedAt") or ""),
            reverse=True,
        )
        marker = just_sent.get((store, str(o.get("name"))))
        if marker and not any(m["sfoId"] == marker[0] for m in mine):
            mine.insert(
                0,
                with_flag(
                    {
                        "sfoId": marker[0],
                        "store": store,
                        "status": "sent",
                        "receivedAt": iso(datetime.fromtimestamp(marker[1], UTC)),
                        "packages": [],
                    },
                    now,
                ),
            )
        live = [m for m in mine if not m["closed"]]
        placed = ts(o.get("src_created_at"))
        rows.append(
            {
                "key": f"{store}|{o.get('name')}",
                "store": store,
                "brand": STORE_BRAND.get(store),
                "order": o.get("name"),
                "placedAt": iso(placed),
                "days": max(0, (now - placed).days) if placed else None,
                "city": o.get("ship_city"),
                "state": o.get("ship_province"),
                "country": o.get("ship_country"),
                "totalCents": cents(o.get("total")),
                "currency": o.get("currency") or "USD",
                "financial": o.get("financial_status"),
                "fulfillment": o.get("fulfillment_status"),
                "verdict": verdict(lines, bool(live)),
                "lines": [ln.view() for ln in lines],
                "mcf": mine,
                "account": accounts.get(store, False),
                "shopifyUrl": shopify_url(
                    {"store": store, "order_id": re.sub(r"\D", "", str(o.get("external_id") or ""))}
                ),
            }
        )
    tracked = sorted(mcf, key=lambda m: (m["rank"], str(m.get("receivedAt") or "")))
    counts = {
        k: sum(1 for r in rows if r["verdict"] == k)
        for k in ("ready", "part", "no_stock", "no_sku", "sent")
    }
    counts["problems"] = sum(1 for m in tracked if m["needsAction"])
    counts["tracked"] = len(tracked)
    stock_times = [t for t in (ts(s.get("as_of")) for s in src.stock or []) if t is not None]
    return {
        "orders": rows,
        "tracked": tracked,
        "counts": counts,
        "accounts": accounts,
        "stockAsOf": iso(max(stock_times)) if stock_times else None,
        "windowDays": WINDOW_DAYS,
        "capped": len(src.orders) >= MAX_ROWS,
        "unavailable": src.problems,
        "asOf": iso(now),
    }


# ------------------------------------------------------------------------------------------------ one order
ORDER_QUERY = """
query McfOrder($q: String!) {
  orders(first: 2, query: $q) {
    nodes {
      id name createdAt cancelledAt test displayFinancialStatus displayFulfillmentStatus
      shippingAddress { name firstName lastName company address1 address2 city province provinceCode zip
                        countryCodeV2 phone }
      lineItems(first: 100) { nodes { id sku title variantTitle quantity unfulfilledQuantity } }
    }
  }
}"""


def closed_by_payment(financial_status: str | None) -> bool:
    """Refunded (partly counts too) or voided: its goods must not go out."""
    return (financial_status or "").upper() in CLOSED_FINANCE


def shopify_order(
    store: str,
    order_name: str,
    ask: Callable[[Any, str, dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """The order as Shopify has it now (read only): address and what is still unfulfilled. Raises when the store is not
    set up, the order is not found, or it was cancelled, refunded or voided."""
    from ..seo.config import config
    from ..seo.integrations import shopify

    b = config.brands.get(STORE_BRAND.get(store, ""))
    if b is None or not shopify.configured(b):
        raise HttpError(412, f"Shopify is not set up for {store}.", "pending_setup")
    name = order_name if order_name.startswith("#") else f"#{order_name}"
    data = (ask or shopify._gql)(b, ORDER_QUERY, {"q": f'name:"{name}"'})
    nodes = [n for n in ((data.get("orders") or {}).get("nodes") or []) if n.get("name") == name]
    if not nodes:
        raise HttpError(404, f"Order {name} was not found in Shopify ({store}).", "not_found")
    o: dict[str, Any] = nodes[0]
    if o.get("cancelledAt"):
        raise HttpError(409, f"Order {name} is cancelled in Shopify.", "cancelled")
    if closed_by_payment(o.get("displayFinancialStatus")):
        raise HttpError(
            409, f"Order {name} is refunded or voided in Shopify, so it is not sent.", "refunded"
        )
    if o.get("test"):
        raise HttpError(409, f"Order {name} is a test order.", "test_order")
    return o


def live_lines(o: dict[str, Any]) -> list[Line]:
    """Shopify's lines still unfulfilled now."""
    out = []
    for li in (o.get("lineItems") or {}).get("nodes") or []:
        need = int(li.get("unfulfilledQuantity") or 0)
        if need > 0:
            out.append(
                Line(
                    str(li.get("id") or ""),
                    li.get("sku") or None,
                    li.get("title") or "Item",
                    li.get("variantTitle") or "",
                    need,
                )
            )
    return out


def db_order(c: SupabaseClient, store: str, order_name: str) -> tuple[str, list[dict[str, Any]]]:
    """The order's store id and its lines' variants from the database (to find the Amazon seller SKU)."""
    stores = store_ids(c, (store,))
    sid = stores.get(store)
    if not sid:
        raise HttpError(404, f"Store {store} is not in the database.", "not_found")
    rows = c.select(
        "shop_order",
        [
            ("select", "id,order_line(external_id,variant_id)"),
            ("store_id", f"eq.{sid}"),
            ("name", f"eq.{order_name}"),
        ],
        limit=1,
    ).rows
    return sid, (rows[0].get("order_line") or []) if rows else []


def store_stock(
    c: SupabaseClient, store_id: str, lines: list[Line], variants: dict[str, Any]
) -> list[dict[str, Any]]:
    """The store's FBA rows for these lines' SKUs and variants only."""
    skus = sorted({ln.sku for ln in lines if ln.sku})
    vids = sorted({str(v) for v in variants.values() if v})
    ors = []
    if skus:
        ors.append("seller_sku.in.(" + ",".join(_quoted(s) for s in skus) + ")")
    if vids:
        ors.append("variant_id.in.(" + ",".join(vids) + ")")
    if not ors:
        return []
    return c.select(
        "fba_stock",
        [("select", STOCK_COLUMNS), ("store_id", f"eq.{store_id}"), ("or", f"({','.join(ors)})")],
        limit=500,
    ).rows


def _quoted(s: str) -> str:
    """A value inside a PostgREST in.(...) list: quoted when it holds a comma, bracket or quote."""
    return '"' + s.replace('"', '\\"') + '"' if re.search(r'[,()"\s]', s) else s


def mcf_for_order(c: SupabaseClient, store: str, order_name: str) -> list[dict[str, Any]]:
    """The MCF orders already made for this Shopify order (any age), from the Amazon sync's view."""
    key = order_key(order_name)
    rows = c.select(
        "amazon_mcf_packages",
        [("select", PACKAGE_COLUMNS), ("store", f"eq.{store}"), ("sfo_id", f"ilike.SHOP*{key}*")],
        limit=200,
    ).rows
    number = re.sub(r"\D", "", order_name)
    if number:
        rows += c.select(
            "amazon_mcf_packages",
            [
                ("select", PACKAGE_COLUMNS),
                ("store", f"eq.{store}"),
                ("displayable_order_id", f"eq.{number}"),
            ],
            limit=200,
        ).rows
    groups = group_packages(r for r in rows if matches_order(r, store, order_name, number))
    return list(groups.values())


# ------------------------------------------------------------------------------------------------ guards
_locks: dict[tuple[str, str], threading.Lock] = {}
_locks_guard = threading.Lock()
just_sent: dict[
    tuple[str, str], tuple[str, float]
] = {}  # (store, order) -> (MCF id, when), until the sync has it


def order_lock(store: str, order_name: str) -> threading.Lock:
    """One Send at a time per order (a double click waits, then finds the order already sent)."""
    with _locks_guard:
        return _locks.setdefault((store, order_name), threading.Lock())


def recent_sends(
    clock: Callable[[], float] = time.time,
) -> dict[tuple[str, str], tuple[str, float]]:
    """The sends of the last JUST_SENT_SECONDS; older markers are dropped."""
    cutoff = clock() - JUST_SENT_SECONDS
    for k in [k for k, v in just_sent.items() if v[1] < cutoff]:
        just_sent.pop(k, None)
    return dict(just_sent)


# ------------------------------------------------------------------------------------------------ Amazon calls
def accounts() -> dict[str, bool]:
    """Which stores have their Amazon keys set (the send uses only the order's own store's account)."""
    from ..sync.amazon_sp import amazon_login

    return {s: amazon_login(s) is not None for s in STORE_BRAND}


def partner(store: str) -> Any:
    """The store's own Amazon account (tests replace this)."""
    from ..sync.amazon_sp import SellingPartner, amazon_login

    login = amazon_login(store)
    if login is None:
        raise HttpError(
            412,
            f"The Amazon account of {store} is not connected (set AMAZON_{store}_CLIENT_ID, "
            f"_CLIENT_SECRET and _REFRESH_TOKEN).",
            "amazon_not_connected",
        )
    return SellingPartner(login)


class AmazonRefusedError(HttpError):
    """Amazon's refusal: `message` is for the person on screen and can repeat the customer's address; `to_store` is what
    the log and the audit history may keep."""

    def __init__(self, what: str, e: Exception) -> None:
        super().__init__(502, f"Amazon refused the {what}: {e}", "amazon_error")
        self.to_store = _without_address(e)


def _without_address(e: Exception) -> str:
    """Amazon's status and code, or the kind of failure; never Amazon's text."""
    status = getattr(e, "status", None)
    if status is None:
        return type(e).__name__
    return f"Amazon {status or 'no answer'} {getattr(e, 'code', '')}".strip()


def reason_to_store(e: HttpError) -> str:
    """Why a send failed, as the audit history may keep it: our own words, or Amazon's status and code."""
    return e.to_store if isinstance(e, AmazonRefusedError) else e.message[:160]


def _amazon_failed(what: str, e: Exception) -> AmazonRefusedError:
    refused = AmazonRefusedError(what, e)
    log.warning("MCF %s: %s", what, refused.to_store)
    return refused


@dataclass
class Prepared:
    """One order made ready for Amazon: the Shopify order, its address and its lines with Amazon SKUs."""

    order: dict[str, Any]
    address: dict[str, str]
    lines: list[Line]
    existing: list[dict[str, Any]]


def prepare(
    c: SupabaseClient,
    store: str,
    order_name: str,
    ask: Callable[[Any, str, dict[str, Any]], dict[str, Any]] | None = None,
) -> Prepared:
    """Reads the order from Shopify (now) and the database (Amazon SKUs, MCF orders already made)."""
    if store not in STORE_BRAND:
        raise HttpError(400, "Unknown store.", "bad_request")
    o = shopify_order(store, order_name, ask)
    lines = live_lines(o)
    if not lines:
        raise HttpError(
            409, f"Order {o.get('name')} has nothing left to send in Shopify.", "nothing_open"
        )
    sid, db_lines = db_order(c, store, str(o.get("name")))
    variants = {str(r.get("external_id")): r.get("variant_id") for r in db_lines}
    match_stock(lines, store_stock(c, sid, lines, variants), variants)
    return Prepared(
        o, address_of(o.get("shippingAddress")), lines, mcf_for_order(c, store, str(o.get("name")))
    )


def preview(
    c: SupabaseClient,
    store: str,
    order_name: str,
    amazon: Any = None,
    ask: Callable[[Any, str, dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Amazon's price and dates for each speed, for the lines Amazon has stock for. Creates nothing."""
    p = prepare(c, store, order_name, ask)
    body = mcf_body(p.order, p.address, p.lines, "", "", preview=True)
    sp = amazon or partner(store)
    try:
        answer = sp.post(
            f"MCF preview for {p.order.get('name')}", f"{OUTBOUND}/fulfillmentOrders/preview", body
        )
    except Exception as e:  # AmazonError, and anything else from the outside call
        raise _amazon_failed(f"price check for {p.order.get('name')}", e) from None
    live = [m for m in p.existing if (m.get("status") or "").lower() not in CLOSED]
    return {
        "store": store,
        "order": p.order.get("name"),
        "options": read_preview(answer),
        "lines": [ln.view() for ln in p.lines],
        "sending": sum(1 for ln in p.lines if ln.ok),
        "of": len(p.lines),
        "to": {
            "city": p.address.get("city"),
            "state": p.address.get("stateOrRegion"),
            "country": p.address.get("countryCode"),
        },
        "mcfId": next_mcf_id(str(p.order.get("name")), (m["sfoId"] for m in p.existing)),
        "alreadySent": [m["sfoId"] for m in live],
    }


def send(
    c: SupabaseClient,
    store: str,
    order_name: str,
    speed: str,
    comment: str = "",
    *,
    allow_part: bool = False,
    amazon: Any = None,
    clock: Callable[[], float] = time.time,
    ask: Callable[[Any, str, dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Creates the MCF order at Amazon (Amazon charges its fee). Refuses when an open MCF order exists for the order,
    when only some lines can ship and `allow_part` is not set, or when Amazon has no stock. Safe to repeat: the same
    order id is refused by Amazon as a duplicate, which is answered as "already sent"."""
    with order_lock(store, order_name):
        marker = recent_sends(clock).get((store, order_name))
        if marker:
            return {
                "state": "already_sent",
                "mcfId": marker[0],
                "store": store,
                "order": order_name,
            }
        p = prepare(c, store, order_name, ask)
        live = [m for m in p.existing if (m.get("status") or "").lower() not in CLOSED]
        if live:
            return {
                "state": "already_sent",
                "mcfId": live[0]["sfoId"],
                "store": store,
                "order": p.order.get("name"),
            }
        ok = [ln for ln in p.lines if ln.ok]
        if ok and len(ok) < len(p.lines) and not allow_part:
            raise HttpError(
                409,
                f"Amazon can ship {len(ok)} of {len(p.lines)} items. Confirm sending only those.",
                "part_only",
            )
        sfo = next_mcf_id(str(p.order.get("name")), (m["sfoId"] for m in p.existing))
        body = mcf_body(p.order, p.address, p.lines, speed, sfo, comment)
        sp = amazon or partner(store)
        state = "sent"
        try:
            sp.post(f"MCF create {sfo}", f"{OUTBOUND}/fulfillmentOrders", body)
        except Exception as e:
            if not is_duplicate(e):
                raise _amazon_failed(f"order {p.order.get('name')}", e) from None
            state = "already_sent"
        just_sent[(store, str(p.order.get("name")))] = (sfo, clock())
        return {
            "state": state,
            "mcfId": sfo,
            "store": store,
            "order": p.order.get("name"),
            "speed": speed,
            "items": len(body["items"]),
            "of": len(p.lines),
        }


def track(
    store: str, sfo_id: str, amazon: Any = None, now: datetime | None = None
) -> dict[str, Any]:
    """Amazon's live word on one MCF order: its status, parcels and each parcel's scans."""
    if store not in STORE_BRAND or not re.fullmatch(r"[A-Za-z0-9._-]{1,40}", sfo_id or ""):
        raise HttpError(400, "Unknown store or MCF order id.", "bad_request")
    sp = amazon or partner(store)
    try:
        status = read_status(
            sp.get(f"MCF status {sfo_id}", f"{OUTBOUND}/fulfillmentOrders/{sfo_id}")
        )
    except Exception as e:
        if getattr(e, "gone", lambda: False)():
            raise HttpError(
                404, f"Amazon has no MCF order {sfo_id} in the {store} account.", "not_found"
            ) from None
        raise _amazon_failed(f"status of {sfo_id}", e) from None
    parcels = []
    for pk in status["parcels"]:
        detail: dict[str, Any] | None = None
        if pk.get("number"):
            try:
                detail = read_tracking(
                    sp.get(
                        f"MCF tracking {sfo_id}",
                        f"{OUTBOUND}/tracking",
                        {"packageNumber": str(pk["number"])},
                    )
                )
            except (
                Exception
            ) as e:  # one parcel's scans missing is not a failure of the whole answer
                log.info(
                    "MCF tracking %s package %s: %s", sfo_id, pk.get("number"), _without_address(e)
                )
        parcels.append({**pk, "tracking": detail})
    view = {
        "status": status["status"],
        "receivedAt": status["receivedAt"],
        "packages": [
            {
                "status": (p["tracking"] or {}).get("status") or "",
                "trackingNumber": p.get("trackingNumber"),
                "shipped": p.get("shipped"),
                "eta": (p["tracking"] or {}).get("eta") or p.get("eta"),
                "lastEventAt": ((p["tracking"] or {}).get("events") or [{}])[0].get("at"),
                "lastEventText": ((p["tracking"] or {}).get("events") or [{}])[0].get("text"),
            }
            for p in parcels
        ],
    }
    f = with_flag(view, now or datetime.now(UTC))
    return {
        **status,
        "parcels": parcels,
        "flag": f["flag"],
        "flagLabel": f["flagLabel"],
        "tone": f["tone"],
    }

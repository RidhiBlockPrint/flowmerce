"""Amazon Multi-Channel Fulfillment (MCF) data on the Shipping board.

Amazon does not tell Shopify when it ships or delivers an MCF order. Flowmerce reads Amazon's data only from
Supabase, the flattened view ops.amazon_mcf_packages (109 + 111): the team's MCF tracking Google Sheet is copied there
every morning by mcf_sync.py. It lays that data over the board rows before the rules run:

  * a parcel whose tracking number Amazon knows takes Amazon's status (Amazon wins over Shopify, which never hears
    from Amazon): DELIVERED means delivered, with Amazon's time, source "amazon";
  * an order Shopify shows as unfulfilled, with an MCF order for it, becomes one parcel per Amazon package (or one
    "with Amazon, not shipped yet" row), replacing the hub's older copy of the same thing;
  * a second MCF order sent RESHIP_GAP_DAYS or more after the first marks the first one's undelivered parcels as
    reshipped (MCF orders created on the same day are one order split into several parcels, not a reship);
  * an Amazon parcel for an order Shopify already shows fulfilled with other tracking numbers is added as an extra
    parcel ("amazon_extra"): its tracking number is missing from the Shopify order. Except when it is the same box
    under another number (same carrier, shipped within a day, Shopify's number unknown to Amazon): then Amazon's word
    goes on that Shopify parcel instead ("amazon_same_parcel", # RBP8023);
  * with SHIPPING_MCF_ONE_TRACKING on (owner, 12 Dec 2026), a box Amazon handed to a delivery partner is one parcel
    too: one side says Amazon Logistics, the other names the partner (FedEx, DHL, USPS, UPS...). The partner's number
    is kept, because its carrier gives the exact tracking; Amazon's number stays on the parcel as a reference
    ("amazon_hand_off"). Two different partners are never paired. The error strategy is unchanged: Amazon's data
    missing leaves the board as Shopify has it.

The view holds no names, street addresses, phone numbers or e-mails.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..sync.amazon_sp import is_gift_number
from .supabase import SupabaseError, client

COLUMNS = (
    "sfo_id,store,displayable_order_id,order_status,received_at,order_status_at,amazon_shipment_id,shipment_status,"
    "shipped_at,package_number,tracking_number,carrier_code,estimated_arrival,tracking_status,tracking_status_text,"
    "delivered_at,last_event_at,last_event_text,last_event_city,last_event_state,events,fetched_at"
)

# Amazon's package status -> Flowmerce tracking status
STATUS = {
    "DELIVERED": "delivered",
    "IN_TRANSIT": "in_transit",
    "AVAILABLE_FOR_PICKUP": "out_for_delivery",
    "OUT_FOR_DELIVERY": "out_for_delivery",
    # a delivery that failed (no access code, nobody home): a problem to act on, not "still moving" (# RBP8489)
    "DELIVERY_ATTEMPTED": "exception",
    "DELAYED": "exception",
    "UNDELIVERABLE": "exception",
    "CUSTOMER_ACTION": "exception",
    "RETURNING": "returned",
    "RETURNED": "returned",
}
CLOSED_ORDER = {"cancelled", "invalid", "unfulfillable"}
RESHIP_GAP_DAYS = 3
CARRIER = {
    "USPS": "USPS",
    "UPS": "UPS",
    "FEDEX": "FedEx",
    "DHL": "DHL Express",
    "AMZL": "Amazon Logistics US",
    "AMZL_US": "Amazon Logistics US",
    "AMAZON": "Amazon Logistics US",
    "AMAZON LOGISTICS": "Amazon Logistics US",
    "ONTRAC": "OnTrac",
}


def load() -> list[dict[str, Any]] | None:
    """All Amazon MCF packages from Supabase, or None when 109 has not been run (the page works without them).
    With 111 run, each row says where it came from (source: 'sheet' or 'amazon_api')."""
    try:
        rows = _read(COLUMNS + ",source,synced_at")
    except SupabaseError:
        try:
            rows = _read(COLUMNS)  # 111 not run yet
        except SupabaseError:
            return None
    return with_aftn(without_gifts(rows), _aftn_links())


def without_gifts(packages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The packages of customers' orders: gifts to creators (Instagram > Gift orders, owner, 22 Dec
    2026) are never counted, linked or shown among them."""
    return [p for p in packages if not is_gift_number(p.get("sfo_id"))]


def _aftn_links() -> list[dict[str, Any]]:
    """AFTN -> MCF id + parcel from ops.amazon_mcf_aftn (119); [] when it has not been run."""
    try:
        c = client()
        out: list[dict[str, Any]] = []
        offset = 0
        while True:
            params = [("select", "aftn,sfo_id,package_key"), ("order", "aftn.asc")]
            page = c.select("amazon_mcf_aftn", params, offset=offset, limit=1000).rows
            out += page
            if len(page) < 1000:
                return out
            offset += 1000
    except SupabaseError:
        return []


def with_aftn(packages: list[dict[str, Any]], links: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each package with its AFTN number (TikTok Shop orders: Shopify knows only that number).
    A link to an MCF order that had not been packed yet ('' parcel) goes to the order's only
    package once it has one."""
    if not links:
        return packages
    by_parcel = {(x["sfo_id"], x.get("package_key") or ""): x["aftn"] for x in links}
    count: dict[str, int] = {}
    for p in packages:
        count[p["sfo_id"]] = count.get(p["sfo_id"], 0) + 1
    out = []
    for p in packages:
        a = by_parcel.get((p["sfo_id"], p.get("package_number") or ""))
        if a is None and count[p["sfo_id"]] == 1:
            a = by_parcel.get((p["sfo_id"], ""))
        out.append(dict(p, aftn=a) if a else p)
    return out


def _read(columns: str) -> list[dict[str, Any]]:
    c = client()
    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        page = c.select(
            "amazon_mcf_packages",
            [("select", columns), ("order", "sfo_id.asc,package_number.asc.nullsfirst")],
            offset=offset,
            limit=1000,
        ).rows
        rows += page
        if len(page) < 1000:
            return [dict(p, _source=p.get("source") or "amazon_api") for p in rows]
        offset += 1000


def _day(text: str | None) -> date | None:
    try:
        return date.fromisoformat(str(text)[:10]) if text else None
    except ValueError:
        return None


def _digits(text: str | None) -> str:
    return "".join(ch for ch in (text or "") if ch.isdigit())


def _store_of(p: dict[str, Any]) -> str | None:
    if p.get("store"):
        return str(p["store"])
    text = f"{p.get('displayable_order_id') or ''} {p.get('sfo_id') or ''}".upper()
    return "RBP" if re.search(r"RBP|SHOP-R", text) else None


def carrier_name(code: str | None) -> str:
    c = (code or "").strip().upper()
    return CARRIER.get(c, code or "Amazon Logistics US")


def overlay(
    rows: list[dict[str, Any]], packages: list[dict[str, Any]] | None, hand_off: bool = False
) -> list[dict[str, Any]]:
    """The board rows with Amazon's word applied. Returns a new list; input rows are not changed. `hand_off`
    (SHIPPING_MCF_ONE_TRACKING) pairs a box Amazon handed to another carrier with its Shopify parcel."""
    if not packages:
        return rows
    by_tracking = {
        str(p["tracking_number"]).strip().upper(): p for p in packages if p.get("tracking_number")
    }
    # TikTok Shop parcels: Shopify has only the AFTN number
    by_tracking.update({p["aftn"]: p for p in packages if p.get("aftn")})

    # which Shopify order each MCF order belongs to: store + order number digits (store guessed when not loaded)
    orders: dict[tuple[str, str], list[dict[str, Any]]] = {}
    numbers_per_store: dict[str, set[str]] = {}
    for r in rows:
        numbers_per_store.setdefault(r.get("store") or "", set()).add(_digits(r.get("order_name")))
    for p in packages:
        d = _digits(p.get("displayable_order_id"))
        if not d:
            continue
        store = _store_of(p)
        if store is None:  # no store given: use it only if exactly one store has this order number
            owners = [s for s, nums in numbers_per_store.items() if d in nums]
            if len(owners) != 1:
                continue
            store = owners[0]
        orders.setdefault((store, d), []).append(p)

    out: list[dict[str, Any]] = []
    copy_of: dict[int, dict[str, Any]] = {}  # id(input row) -> its copy in `out`
    replaced: set[tuple[str, str]] = set()
    for r in rows:
        key = (r.get("store") or "", _digits(r.get("order_name")))
        if r["row_kind"] in ("order", "amazon") and key in orders:
            replaced.add(key)  # rebuilt from Amazon's own data below
            continue
        r2 = dict(r)
        pkg = by_tracking.get(str(r.get("tracking_number") or "").strip().upper())
        # a fulfilment row that reads a shared parcel's number gets Amazon's word too (owner's rule, 30 Nov 2026: a
        # parcel any source calls delivered is closed)
        if pkg and r["row_kind"] in ("tracking", "shipment"):
            _apply(r2, pkg)
        copy_of[id(r)] = r2
        out.append(r2)

    template = {
        (r.get("store") or "", _digits(r.get("order_name"))): r
        for r in rows
        if r["row_kind"] in ("order", "amazon")
    }
    for key in replaced:
        base = template[key]
        mcf = sorted(
            orders[key], key=lambda p: (p.get("received_at") or "", p.get("package_number") or "")
        )
        live = [p for p in mcf if (p.get("order_status") or "").lower() not in CLOSED_ORDER]
        for p in live:
            row = _amazon_row(base, p)
            later = _reshipped_by(p, live)
            if later and row["status"] != "delivered":
                row["_mcf_superseded"] = {
                    "order": base.get("order_name"),
                    "tracking": later.get("tracking_number"),
                    "carrier": carrier_name(later.get("carrier_code")),
                    "at": later.get("received_at"),
                    "ref": later.get("sfo_id"),
                }
            out.append(row)
        if (
            not live
        ):  # every MCF order cancelled or unfulfillable: the order is back to "not dispatched"
            why = {(p.get("order_status") or "").lower() for p in mcf}
            out.append(
                dict(
                    base,
                    row_kind="order",
                    amazon_status="Amazon cannot ship it (unfulfillable)"
                    if "unfulfillable" in why
                    else "Amazon order cancelled",
                )
            )

    # Amazon parcels the Shopify order does not list: Shopify shows it fulfilled, but with other tracking numbers
    on_board = set(by_tracking) & {
        str(r.get("tracking_number") or "").strip().upper() for r in rows
    }
    shopify: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in rows:
        if r["row_kind"] in ("tracking", "shipment"):
            shopify.setdefault((r.get("store") or "", _digits(r.get("order_name"))), []).append(r)
    for key, mcf in orders.items():
        if key in replaced or key not in shopify:
            continue
        base = shopify[key][0]
        live = [p for p in mcf if (p.get("order_status") or "").lower() not in CLOSED_ORDER]
        paired: set[int] = set()
        for p in mcf:
            t = str(p.get("tracking_number") or "").strip().upper()
            closed = (p.get("order_status") or "").lower() in CLOSED_ORDER
            if not t or t in on_board or p.get("aftn") in on_board or closed:
                continue
            twin = _same_parcel(p, shopify[key], by_tracking, paired, hand_off)
            if twin is not None:
                paired.add(id(twin))
                r2 = copy_of[id(twin)]
                if _is_hand_off(p, twin):
                    _one_tracking(r2, p)
                    continue
                _apply(r2, p)
                r2["amazon_same_parcel"] = True
                r2["track_url"] = track_url(p.get("tracking_number")) or r2.get("track_url")
                continue
            row = _amazon_row(base, p)
            later = _reshipped_by(
                p, live
            )  # a second MCF order re-sent it (e.g. #7254: 29 Sep, again 16 Oct)
            if later and row["status"] != "delivered":
                row["_mcf_superseded"] = {
                    "order": base.get("order_name"),
                    "tracking": later.get("tracking_number"),
                    "carrier": carrier_name(later.get("carrier_code")),
                    "at": later.get("received_at"),
                    "ref": later.get("sfo_id"),
                }
            row["row_id"] = (
                f"{base.get('order_id')}:mcf-extra:{p.get('sfo_id')}:{p.get('package_number') or 0}"
            )
            row["amazon_extra"] = sorted(
                {
                    f"{x.get('carrier_name') or 'Unknown'} {x.get('tracking_number') or ''}".strip()
                    for x in shopify[key]
                }
            )
            out.append(row)
        # an MCF request Amazon has not shipped yet, for an order Shopify already shows sent another way (part from
        # India, part from Amazon; or a request nobody cancelled): one "with Amazon, not shipped" row per MCF order, so
        # the board can list it once Amazon is late (# RBP9829, 5 Dec 2026). Without it the stuck part was never shown.
        shipped_ids = {
            p.get("sfo_id") for p in mcf if p.get("tracking_number") or p.get("shipped_at")
        }
        for p in live:
            sfo = p.get("sfo_id")
            if sfo in shipped_ids or p.get("tracking_number") or p.get("shipped_at"):
                continue
            shipped_ids.add(sfo)  # one row per MCF order
            row = _amazon_row(base, p)
            row["row_id"] = f"{base.get('order_id')}:mcf-extra:{sfo}:0"
            row["amazon_extra"] = sorted(
                {
                    f"{x.get('carrier_name') or 'Unknown'} {x.get('tracking_number') or ''}".strip()
                    for x in shopify[key]
                }
            )
            out.append(row)
    return out


SAME_PARCEL_HOURS = 24


def _when(text: Any) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(text).replace("Z", "+00:00")) if text else None
    except ValueError:
        return None
    return d.replace(tzinfo=UTC) if d and d.tzinfo is None else d


def _same_parcel(
    p: dict[str, Any],
    shop_rows: list[dict[str, Any]],
    by_tracking: dict[str, Any],
    paired: set[int],
    hand_off: bool = False,
) -> dict[str, Any] | None:
    """The Shopify parcel that IS this Amazon package under another tracking number, or None.

    Sometimes the number typed into the Shopify fulfilment is not the one Amazon shipped under (# RBP8023: Shopify
    9361289739070460026488, Amazon 9361289739070506789506, same box, shipped 5 minutes apart, one item). Without this
    the board showed two parcels, one delivered and one stuck "in transit" forever. A Shopify parcel counts as the
    same one when Amazon does not know its number, it is an Amazon parcel (sent from the Amazon location, or the hub
    links the order to Amazon), the carrier is the same and it was dispatched within SAME_PARCEL_HOURS of Amazon's
    shipment. The closest in time wins. A later MCF order (a reship) is days apart and stays a parcel of its own."""
    shipped = _when(p.get("shipped_at"))
    if shipped is None:
        return None
    carrier = carrier_name(p.get("carrier_code"))
    best: tuple[float, dict[str, Any]] | None = None
    for r in shop_rows:
        own = str(r.get("tracking_number") or "").strip().upper()
        if id(r) in paired or not own or own in by_tracking or own.startswith("AFTN"):
            continue
        if not (r.get("kind") == "mcf" or r.get("amazon_ref")):
            continue
        if not _carriers_match(
            carrier, r.get("carrier_name") or "", hand_off and r.get("kind") == "mcf"
        ):
            continue
        at = _when(r.get("shipped_at"))
        if at is None:
            continue
        gap = abs((at - shipped).total_seconds())
        if gap <= SAME_PARCEL_HOURS * 3600 and (best is None or gap < best[0]):
            best = (gap, r)
    return best[1] if best else None


def _carriers_match(amazon_carrier: str, shopify_carrier: str, hand_off: bool) -> bool:
    """Whether Amazon's and Shopify's carriers can be the same box: the same carrier, or (hand_off) one of them Amazon's
    own and the other a named delivery partner. Two different partners never match, nor does a blank carrier.

    The caller passes hand_off only for a Shopify parcel sent from Amazon's location (kind "mcf"): the hub puts the
    order's Amazon word on every parcel of the order (amazon_ref), so a FedEx or DHL parcel sent from India the same
    day would otherwise swallow Amazon's own part of a split order (reviewer, 12 Dec 2026: 22 of 26 first pairings)."""
    a, s = amazon_carrier.strip().lower(), shopify_carrier.strip().lower()
    if a == s:
        return True
    if not hand_off:
        return False
    return (_is_amazon_own(a) and _is_partner(s)) or (_is_amazon_own(s) and _is_partner(a))


def _is_amazon_own(carrier: str) -> bool:
    """Amazon's own delivery network (Amazon Logistics, with or without "US"), not a delivery partner."""
    return carrier.strip().lower().startswith("amazon")


def _is_partner(carrier: str) -> bool:
    """A named delivery partner with its own tracking (FedEx, DHL, USPS, UPS...): not Amazon, not blank or "other"."""
    c = carrier.strip().lower()
    return bool(c) and not _is_amazon_own(c) and c not in _NO_CARRIER


_NO_CARRIER = ("other", "unknown", "unknown carrier")


def _is_hand_off(p: dict[str, Any], shop_row: dict[str, Any]) -> bool:
    """Whether a paired Amazon package and Shopify parcel name different carriers: a box handed to a partner."""
    return (
        carrier_name(p.get("carrier_code")).strip().lower()
        != (shop_row.get("carrier_name") or "").strip().lower()
    )


def _one_tracking(r: dict[str, Any], p: dict[str, Any]) -> None:
    """A box Amazon handed to a delivery partner, as one parcel with the partner's tracking (owner, 12 Dec 2026).

    Shopify names the partner: its number and carrier stay, Amazon's number is kept as a reference, and Amazon's word
    only closes the parcel when Amazon says delivered (any source's delivered closes a parcel, owner 30 Nov 2026).
    Amazon names the partner: the parcel takes Amazon's partner number, carrier and status, and Shopify's Amazon number
    becomes the reference."""
    shopify_number = r.get("tracking_number")
    if _is_amazon_own(r.get("carrier_name") or ""):
        _apply(r, p)
        r["tracking_number"] = p.get("tracking_number")
        r["carrier_name"] = carrier_name(p.get("carrier_code"))
        r["track_url"] = track_url(p.get("tracking_number"))
        r["amazon_tracking"] = shopify_number
        # Amazon named the partner: its scans belong to the number shown
        r["amazon_hand_off"] = "amazon"
        return
    kept = {k: r.get(k) for k in _CARRIER_WORD}
    _apply(r, p)
    if r.get("status") != "delivered":
        r.update(kept)  # the partner's own scans win; Amazon's word stays as a reference line
    r["amazon_hand_off"] = "shopify"


# the parcel's own carrier word, kept when Amazon's word must not replace it (_one_tracking)
_CARRIER_WORD = (
    "status",
    "raw_status",
    "source",
    "last_scan_at",
    "last_scan_text",
    "last_scan_place",
    "delivered_at",
    "eta",
)


def _reshipped_by(p: dict[str, Any], live: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The MCF order that re-sent this one: a later MCF order for the same Shopify order received RESHIP_GAP_DAYS or
    more after it. Same-day MCF orders are a split shipment."""
    mine = _day(p.get("received_at"))
    if not mine:
        return None
    later = [
        x
        for x in live
        if (_day(x.get("received_at")) or mine) - mine >= timedelta(days=RESHIP_GAP_DAYS)
    ]
    return max(later, key=lambda x: x.get("received_at") or "") if later else None


def _apply(r: dict[str, Any], p: dict[str, Any]) -> None:
    """Amazon's package status on a Shopify parcel with the same tracking number."""
    status = STATUS.get((p.get("tracking_status") or "").upper())
    r["amazon_status"] = (
        p.get("tracking_status_text")
        or p.get("tracking_status")
        or p.get("shipment_status")
        or p.get("order_status")
    )
    r["amazon_at"] = p.get("last_event_at") or p.get("order_status_at")
    r["amazon_ref"] = p.get("sfo_id")
    r["amazon_tracking"] = p.get("tracking_number")
    r["amazon_events"] = p.get("events") or []
    if not status:
        return
    newer = not r.get("last_scan_at") or (p.get("last_event_at") or "") >= (
        r.get("last_scan_at") or ""
    )
    if (
        status == "delivered"
        or newer
        or (r.get("status") or "pending") in ("pending", "info_received")
    ):
        r["status"] = status
        r["raw_status"] = p.get("tracking_status")
        r["source"] = "amazon"
        r["last_scan_at"] = p.get("last_event_at") or r.get("last_scan_at")
        r["last_scan_text"] = (
            p.get("last_event_text") or p.get("tracking_status_text") or r.get("last_scan_text")
        )
        place = ", ".join(x for x in (p.get("last_event_city"), p.get("last_event_state")) if x)
        r["last_scan_place"] = place or r.get("last_scan_place")
        if status == "delivered":
            r["delivered_at"] = p.get("delivered_at") or p.get("last_event_at")
        if p.get("estimated_arrival") and not r.get("eta"):
            r["eta"] = str(p["estimated_arrival"])[:10]


def track_url(number: str | None) -> str | None:
    n = (number or "").strip()
    if not n:
        return None
    if n.upper().startswith("TBA"):
        return f"https://track.amazon.com/tracking/{n}"
    if re.fullmatch(r"9[2-5]\d{18,24}", n):
        return f"https://tools.usps.com/go/TrackConfirmAction?tLabels={n}"
    if n.upper().startswith("1Z"):
        return f"https://www.ups.com/track?tracknum={n}"
    return None


def _amazon_row(base: dict[str, Any], p: dict[str, Any]) -> dict[str, Any]:
    """One parcel built from Amazon's data for an order Shopify shows as unfulfilled."""
    shipped = (
        p.get("shipped_at")
        if (p.get("shipment_status") or "").upper() == "SHIPPED" or p.get("tracking_number")
        else None
    )
    row = dict(base)
    row.update(
        {
            "row_kind": "amazon",
            "row_id": f"{base.get('order_id')}:mcf:{p.get('sfo_id')}:{p.get('package_number') or 0}",
            "tracking_id": None,
            "shipment_id": None,
            "kind": "mcf",
            "carrier_name": carrier_name(p.get("carrier_code"))
            if p.get("tracking_number") or p.get("carrier_code")
            else "Amazon Logistics US",
            "tracking_number": p.get("tracking_number"),
            "track_url": track_url(p.get("tracking_number")),
            "status": "pending",
            "raw_status": p.get("order_status"),
            "source": "amazon",
            "shipped_at": shipped,
            "last_scan_at": None,
            "last_scan_place": None,
            "last_scan_text": f"Amazon: {p.get('shipment_status') or p.get('order_status') or 'order received'}",
            "delivered_at": None,
            "eta": str(p["estimated_arrival"])[:10] if p.get("estimated_arrival") else None,
            "last_check_ok_at": p.get("fetched_at"),
            "team_mark": None,
            "team_mark_at": None,
            "open_exceptions": 0,
            "amazon_status": p.get("order_status"),
            "amazon_at": p.get("order_status_at") or p.get("received_at"),
            "amazon_ref": p.get("sfo_id"),
            "amazon_tracking": p.get("tracking_number"),
            "amazon_checked_at": p.get("fetched_at"),
            # when Amazon got the request: the board lists a request Amazon has not shipped after a few days (owner, 4 Dec)
            "amazon_requested_at": p.get("received_at"),
        }
    )
    if p.get("tracking_number"):
        _apply(row, p)
    return row

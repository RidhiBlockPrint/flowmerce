"""Instagram > Gift orders: the social media team makes a gift order for a creator's gift round,
as Amazon MCF will take it (owner, 21 Dec 2026; plan: docs/plans/instagram-gift-orders.md, approved
"as recommended"). This file holds the list, the form's choices and TEST orders: there is no Amazon
call here; a test order is saved as a test and the round's Gift sent stays empty (decision M1).
Real gifts are sent by gift_send.py, which uses the round, number and history helpers here.

A test order's delivery address and packing-slip note are checked (gifts.py), then dropped: never
stored, logged, put in history or in the audit log. The order number is the store code, GIFT, the
store's date and that day's count, never a creator's name.

Errors (owner rule, 7 Dec 2026): a save or cancel that does not go through fails loudly, naming the
round or the order number. As everywhere in Instagram, the order is saved first and the round's
history line just after; if that line fails the order stands, the answer says so and the log says
why (naming the order number only). Saving again with the same order id gives the same order. A
round's sizes and Amazon stock come from one read (the ig_gift_stock view), so a failed read also
fails loudly, with Try again: with no sizes there is nothing to pick. The one quiet fallback: when
Amazon's parcels cannot be read, the list shows each real gift's stored state, and the log says why.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any, Final
from zoneinfo import ZoneInfo

from ..shipping.amazon_mcf import track_url
from ..shipping.supabase import SupabaseError
from . import creator_frame as cf
from . import data, gifts, service
from . import gift_data as gdata
from .collabs import STAGE_LABELS
from .config import gift_amazon_on, gift_send_on
from .service import InputError

log = logging.getLogger(__name__)

# The handle search: Instagram handles are letters, digits, dots and underscores (30 at most).
HANDLE_PART: Final = re.compile(r"[a-z0-9._]{2,30}")
NUMBER_TRIES: Final = 3


def gift_orders_page(brand: str, page: int) -> dict[str, Any]:
    """A page of the brand's gift orders (both brands on All), newest first, with the form's
    limits."""
    stores = service._stores(brand)
    found = gdata.gift_orders(
        [s["id"] for s in stores], offset=page * service.PAGE_SIZE, limit=service.PAGE_SIZE
    )
    parcels = _parcels(found.rows)
    return {
        "test_mode": not gift_send_on(),
        "ask_amazon": gift_amazon_on(),
        "orders": [order_view(r, parcels.get(r["id"], [])) for r in found.rows],
        "total": found.total or 0,
        "page": page,
        "page_size": service.PAGE_SIZE,
        **_limits(),
    }


def rounds_for_gift(brand: str, typed: str) -> dict[str, Any]:
    """Open rounds of the brand (both on All) whose creator's handle contains what was typed."""
    handle = typed.strip().lstrip("@").lower()
    if not HANDLE_PART.fullmatch(handle):
        raise InputError("Type at least 2 letters of the creator's handle.")
    stores = service._stores(brand)
    rows = gdata.open_rounds([s["id"] for s in stores], handle, service.PAGE_SIZE)
    return {"rounds": [_round_view(r) for r in rows]}


def gift_choices(collab_id: str) -> dict[str, Any]:
    """What the form needs once a round is chosen: the round, and each size of its prints with
    Amazon's stock per seller SKU. A round that cannot get a gift says why."""
    collab = round_for_gift(collab_id)
    return {
        "round": _round_view(collab),
        "choices": choices_of(collab),
        "earlier": _earlier_gifts(collab["id"]),
        **_limits(),
    }


def _earlier_gifts(collab_id: str) -> list[str]:
    """The numbers of real gifts already going to this round, so the last check can say so."""
    if not gift_amazon_on():
        return []
    orders = gdata.live_orders_of_rounds([collab_id])
    return [o["order_ref"] for o in orders if gifts.on_its_way(o)]


def _parcels(orders: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Amazon's status and parcels of the real gifts listed, by order id."""
    live = [o["id"] for o in orders if o["mode"] == "live"]
    if not live or not gift_amazon_on():
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    try:
        for p in gdata.parcels(live):
            out.setdefault(p["order_id"], []).append(p)
    except SupabaseError as e:
        log.warning("Instagram gifts: parcels not read (%s); stored states shown.", e.state)
    return out


def create_gift_order(body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Make a TEST gift order: every field is checked as Amazon will check it, the address and the
    note are dropped, and the order is saved with the next number of the store's day. Its id comes
    from the page, so the same click saved twice gives one order."""
    order_id = service._id(body.get("id"), "gift order")
    same = gdata.gift_order(order_id)
    if same is not None:
        return {"order": order_view(same)}
    if gift_send_on():
        raise InputError("Gifts are sent for real now: reload the page, then Send gift to Amazon.")
    collab = round_for_gift(body.get("collab_id"))
    gifts.check_address(body.get("address"))
    gifts.check_note(body.get("note"))
    row = {
        "id": order_id,
        "workspace_id": collab["workspace_id"],
        "store_id": collab["store_id"],
        "collab_id": collab["id"],
        "mode": "test",
        "state": "test",
        "items": gifts.items(body.get("items"), choices_of(collab), who(collab)),
        "speed": gifts.speed(body.get("speed")),
        "checked": True,
        "created_by": by,
    }
    saved, made_now = insert_numbered(row, store_day(collab["store_id"], now))
    if not made_now:
        return {"order": order_view(saved)}
    history_written = history(saved, {"gift_order": saved["order_ref"], "test": True}, by)
    return {"order": order_view(saved), "history_written": history_written}


def cancel_gift_order(order_id: str, body: dict[str, Any], by: str) -> dict[str, Any]:
    """Cancel a test gift order (at go-live: at Amazon, while Amazon still allows it). Cancelling
    one already cancelled changes nothing."""
    current = gdata.gift_order(service._id(order_id, "gift order"))
    if current is None:
        cf.missing("gift order", order_id)
    if current["state"] == "cancelled":
        return {"order": order_view(current)}
    saved = gdata.cancel_gift_order(
        current["id"],
        service._version(body),
        {"cancelled_by": by, "cancelled_at": data.now_iso()},
    )
    if saved is None:
        raise cf.conflict(current["order_ref"], gdata.gift_order(current["id"]) or current)
    fresh = gdata.gift_order(current["id"]) or {**current, **saved}
    history_written = history(fresh, {"gift_order": fresh["order_ref"], "cancelled": True}, by)
    return {"order": order_view(fresh), "history_written": history_written}


def round_for_gift(value: Any) -> dict[str, Any]:
    """The round, read fresh; refused when it cannot get a gift."""
    collab_id = service._id(value, "gift round")
    collab = gdata.collab_for_gift(collab_id) or cf.missing("gift round", collab_id)
    why = gifts.why_no_gift(collab)
    if why:
        raise InputError(f"{who(collab)}: no gift order, because {why}.")
    return collab


def choices_of(collab: dict[str, Any]) -> list[dict[str, Any]]:
    """Each size of the round's prints, one per Amazon seller SKU; prints no longer in the store
    come once, marked so."""
    prints = [p for p in collab.get("products") or [] if isinstance(p, dict) and p.get("id")]
    rows = gdata.sizes(collab["store_id"], [str(p["id"]) for p in prints])
    found = {r["handle"] for r in rows}
    gone = [
        {"handle": p["id"], "product_title": p.get("title") or p["id"], "gone": True}
        for p in prints
        if p["id"] not in found
    ]
    return [{**r, "at_amazon": bool(r.get("seller_sku"))} for r in rows] + gone


def insert_numbered(row: dict[str, Any], store_day: tuple[str, Any]) -> tuple[dict[str, Any], bool]:
    """Save the order with the day's next number; when someone took that number meanwhile, take
    the next (three tries). Returns the saved order and whether this call made it (False when the
    same id was saved meanwhile, by a second click)."""
    code, day = store_day
    prefix = gifts.ref_prefix(code, day)
    for _ in range(NUMBER_TRIES):
        ref = gifts.order_ref(code, day, gifts.next_count(gdata.refs_starting(prefix), prefix))
        try:
            gdata.insert_gift_order({**row, "order_ref": ref})
        except SupabaseError as e:
            if e.state != "conflict":
                raise
            same = gdata.gift_order(row["id"])
            if same is not None:
                return same, False
            continue
        return gdata.gift_order(row["id"]) or {**row, "order_ref": ref, "version": 1}, True
    raise SupabaseError(
        "conflict", f"{code}: another gift order took the next number; press the button again."
    )


def store_day(store_id: str, now: datetime) -> tuple[str, Any]:
    """The store's code and today's date on the store's own clock."""
    store = service._store_by_id(store_id)
    return str(store["code"]), now.astimezone(ZoneInfo(store["timezone"])).date()


def history(order: dict[str, Any], change: dict[str, Any], by: str) -> bool:
    """The round's history line for a gift order; False (logged) when it could not be written."""
    try:
        data.add_history(order["workspace_id"], "collab", order["collab_id"], change, by)
    except SupabaseError as e:
        log.warning(
            "Instagram gift order %s: the round's history line was not written (%s).",
            order["order_ref"],
            e.state,
        )
        return False
    return True


def who(collab: dict[str, Any]) -> str:
    handle = (collab.get("creator") or {}).get("handle")
    return (
        f"Round {collab.get('round')} with @{handle}" if handle else f"Round {collab.get('round')}"
    )


def _round_view(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": r["id"],
        "brand": service._brand_of(r["store_id"]),
        "round": r.get("round"),
        "handle": (r.get("creator") or {}).get("handle"),
        "stage": STAGE_LABELS.get(r.get("stage") or "", r.get("stage")),
        "prints": len(r.get("products") or []),
    }


def order_view(r: dict[str, Any], parcels: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """The order as the page shows it: its round, its state moved on by Amazon's parcels, and what
    it is worth. `locked`: Amazon may have it, so it can only be sent again unchanged."""
    collab = r.get("collab") or {}
    lines = r.get("items") or []
    return {
        **{k: v for k, v in r.items() if k not in ("workspace_id", "collab")},
        "brand": service._brand_of(r["store_id"]),
        "round": collab.get("round"),
        "handle": (collab.get("creator") or {}).get("handle"),
        "units": sum(int(x.get("quantity") or 0) for x in lines),
        **(_live_view(r, parcels or []) if r["mode"] == "live" else {}),
    }


def _live_view(r: dict[str, Any], parcels: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "shown_state": gifts.shown_state(r, parcels),
        "locked": gifts.may_be_at_amazon(r),
        "parcels": [
            {
                "carrier": p.get("carrier_code"),
                "tracking_number": p["tracking_number"],
                "url": track_url(p["tracking_number"]),
                "delivered_at": p.get("delivered_at"),
                "last_scan_at": p.get("last_scan_at"),
            }
            for p in parcels
            if p.get("tracking_number")
        ],
        **gifts.worth(r),
    }


def _limits() -> dict[str, Any]:
    return {
        "speeds": list(gifts.SPEEDS),
        "default_speed": gifts.DEFAULT_SPEED,
        "max_lines": gifts.MAX_LINES,
        "max_each": gifts.MAX_EACH,
        "note_limit": gifts.NOTE_LIMIT,
        "field_limits": gifts.FIELD_LIMITS,
    }

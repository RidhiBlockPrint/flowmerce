"""A round's "Arrival checked" date, filled in from Amazon's own delivery date (owner, 24 Dec 2026:
the team should not type what Flowmerce already knows). Part of the 5-minute gift job.

Load: one small read a round, and three or four more only while a gift arrived in the last two
weeks.
Errors: nothing is shown to a person; a date that could not be saved is logged and tried again on
the next round. A date somebody typed, or a Skipped tick, is never changed, and a date somebody
cleared is not filled in again: each gift fills its round once (its history line says so).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any, Final
from zoneinfo import ZoneInfo

from . import collabs, data, gift_send, gifts, service
from . import gift_data as gdata
from . import gift_service as gs

# How far back a delivery is still filled in, so a stop of the job loses nothing.
LOOK_BACK_DAYS: Final = 14
Row = dict[str, Any]


def fill(now: datetime) -> int:
    """Date the rounds whose gift Amazon has delivered; how many were filled."""
    since = (now - timedelta(days=LOOK_BACK_DAYS)).isoformat()
    ids = sorted({p["order_id"] for p in gdata.parcels_delivered_since(since)})
    if not ids:
        return 0
    parcels = gdata.parcels(ids)
    filled = 0
    for order in gdata.gifts_with_stages(ids):
        mine = [p for p in parcels if p["order_id"] == order["id"]]
        if gifts.shown_state(order, mine) != "delivered":
            continue
        day = _arrived_on(order, mine)
        stages = (order.get("collab") or {}).get("stages") or {}
        if _wanted(stages, day) and not _filled_before(order):
            filled += _fill_round(order, day)
    return filled


def _fill_round(order: Row, day: str) -> bool:
    def fill_in(stages: Row) -> Row | None:
        return {**stages, "arrival_checked": {"on": day}} if _wanted(stages, day) else None

    by = str(order.get("sent_by") or order.get("created_by") or "")
    changed = bool(gift_send.change_stages(order, fill_in, by))
    if changed:
        gs.history(order, {"gift_order": order["order_ref"], "arrived": day}, by)
    return changed


def _filled_before(order: Row) -> bool:
    lines = data.history([order["collab_id"]])
    return any(
        h["change"].get("arrived") and h["change"].get("gift_order") == order["order_ref"]
        for h in lines
    )


def _wanted(stages: Mapping[str, Any], day: str) -> bool:
    """The gift is dated as sent, not later than it arrived, and nobody answered yet whether it
    arrived."""
    sent = collabs.gift_sent_on(stages)
    in_order = sent is not None and sent.isoformat() <= day
    return in_order and not collabs.done(stages, "arrival_checked")


def _arrived_on(order: Row, parcels: list[Row]) -> str:
    """The store's own date on which the last parcel arrived."""
    zone = ZoneInfo(service._store_by_id(order["store_id"])["timezone"])
    moments = [datetime.fromisoformat(str(p["delivered_at"])) for p in parcels if p["delivered_at"]]
    return max(moments).astimezone(zone).date().isoformat()

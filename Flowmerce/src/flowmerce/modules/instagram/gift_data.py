"""Reads and writes of Instagram > Gift orders (new-database-sql/instagram_gift_orders.sql): the
ig_gift_order table, the read-only ig_gift_stock view (each live size with Amazon's stock per seller
SKU) and the open rounds a gift can go to. Plan: docs/plans/instagram-gift-orders.md.

Safe to repeat as everywhere in Instagram (data.py): a gift order carries an id the page made, and
cancelling first claims the order's version in one database step. No function here ever receives an
address or a packing-slip note. Every function raises SupabaseError 'schema_missing' while the table
is not there; the service decides what is loud.
"""

from __future__ import annotations

from typing import Any, Final

from ..shipping.supabase import Page, SupabaseClient
from .creator_data import COLLAB, COLLAB_COLUMNS, CREATOR, CREATOR_ON_COLLAB
from .data import _client
from .gifts import ENDED_STAGES

GIFT, STOCK = "ig_gift_order", "ig_gift_stock"
GIFT_COLUMNS: Final = (
    "id,workspace_id,store_id,collab_id,order_ref,mode,state,items,speed,checked,version,"
    "created_by,created_at,cancelled_by,cancelled_at"
)
ROUND_ON_GIFT: Final = f"collab:{COLLAB}(round,creator:{CREATOR}(handle))"
STOCK_COLUMNS: Final = "handle,product_title,variant_id,size,sku,seller_sku,fulfillable,as_of"
# Enough for every size of a round's prints (a round has a few prints, a print a few sizes).
STOCK_ROWS: Final = 300


def gift_orders(
    store_ids: list[str], offset: int, limit: int, c: SupabaseClient | None = None
) -> Page:
    """A page of gift orders, newest first, each with its round's number and creator's handle."""
    params = [
        ("select", f"{GIFT_COLUMNS},{ROUND_ON_GIFT}"),
        ("store_id", f"in.({','.join(store_ids)})"),
        ("order", "created_at.desc,id.desc"),
    ]
    return _client(c).select(GIFT, params, count=True, offset=offset, limit=limit)


def gift_order(order_id: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """One gift order with its round, read fresh."""
    rows = (
        _client(c)
        .select(
            GIFT, [("select", f"{GIFT_COLUMNS},{ROUND_ON_GIFT}"), ("id", f"eq.{order_id}")], limit=1
        )
        .rows
    )
    return rows[0] if rows else None


def refs_starting(prefix: str, c: SupabaseClient | None = None) -> list[str]:
    """The order numbers already made that start with `prefix` (one store's one day)."""
    params = [("select", "order_ref"), ("order_ref", f"like.{prefix}*")]
    return [r["order_ref"] for r in _client(c).select(GIFT, params, limit=1000).rows]


def insert_gift_order(row: dict[str, Any], c: SupabaseClient | None = None) -> None:
    """Add a gift order (its id comes from the page; its number must be new)."""
    _client(c).insert(GIFT, row)


def cancel_gift_order(
    order_id: str, version: int, values: dict[str, Any], c: SupabaseClient | None = None
) -> dict[str, Any] | None:
    """Cancel a test order only while it is still a test at `version`; None when someone was first
    or it is already cancelled."""
    rows = _client(c).update_returning(
        GIFT,
        [("id", f"eq.{order_id}"), ("version", f"eq.{version}"), ("state", "eq.test")],
        {**values, "state": "cancelled", "version": version + 1},
    )
    return rows[0] if rows else None


def open_rounds(
    store_ids: list[str], handle: str, limit: int, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """Rounds a gift can go to whose creator's handle contains `handle`: not archived, not ended,
    the creator neither forgotten nor marked Do not work with. Newest change first."""
    creator = f"creator:{CREATOR}!inner(handle,display_name,do_not_work)"
    params = [
        ("select", f"id,store_id,round,stage,stages,archived,creator_id,products,{creator}"),
        ("store_id", f"in.({','.join(store_ids)})"),
        ("archived", "eq.false"),
        ("stage", f"not.in.({','.join(ENDED_STAGES)})"),
        ("creator.do_not_work", "eq.false"),
        ("creator.handle", f"ilike.*{handle}*"),
        ("order", "updated_at.desc"),
    ]
    return _client(c).select(COLLAB, params, limit=limit).rows


def collab_for_gift(collab_id: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """The round a gift is for, with its creator, read fresh."""
    params = [("select", f"{COLLAB_COLUMNS},{CREATOR_ON_COLLAB}"), ("id", f"eq.{collab_id}")]
    rows = _client(c).select(COLLAB, params, limit=1).rows
    return rows[0] if rows else None


def sizes(
    store_id: str, handles: list[str], c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """Every live size of these products of one store, one row per Amazon seller SKU (a size Amazon
    does not hold comes once, with an empty seller SKU)."""
    if not handles:
        return []
    quoted = ",".join('"' + h.replace('"', "") + '"' for h in handles)
    params = [
        ("select", STOCK_COLUMNS),
        ("store_id", f"eq.{store_id}"),
        ("handle", f"in.({quoted})"),
        ("order", "product_title.asc,size.asc,seller_sku.asc"),
    ]
    return _client(c).select(STOCK, params, limit=STOCK_ROWS).rows

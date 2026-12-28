"""Reads and writes of Instagram > Gift orders (new-database-sql/instagram_gift_orders.sql): the
ig_gift_order table, the read-only ig_gift_stock view (each live size with Amazon's stock per seller
SKU) and the open rounds a gift can go to. For real orders (instagram_gift_go_live.sql) also the
held address (encrypted before it gets here, gift_hold.py) and the ig_gift_parcel view, and the
creators' address links (instagram_gift_address.sql). Plans:
docs/plans/instagram-gift-orders.md, instagram-gift-go-live.md.

Safe to repeat as everywhere in Instagram (data.py): a gift order carries an id the page made, and
every change first claims the order's version and state in one database step. No function here ever
receives a readable address or packing-slip note. Every function raises SupabaseError
'schema_missing' while the table is not there; the service decides what is loud.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Final

from ..shipping.supabase import Page, SupabaseClient, SupabaseError
from .config import gift_amazon_on
from .creator_data import COLLAB, COLLAB_COLUMNS, CREATOR, CREATOR_ON_COLLAB
from .data import _client
from .gifts import ENDED_STAGES

GIFT, STOCK = "ig_gift_order", "ig_gift_stock"
HELD, PARCEL = "ig_gift_held", "ig_gift_parcel"
ADDRESS = "ig_gift_address"
GIFT_COLUMNS: Final = (
    "id,workspace_id,store_id,collab_id,order_ref,mode,state,items,speed,checked,version,"
    "created_by,created_at,cancelled_by,cancelled_at"
)
# Real orders' columns, read only while INSTAGRAM_GIFT_AMAZON is on: the test page goes on working
# before instagram_gift_go_live.sql is run.
LIVE_COLUMNS: Final = (
    "fee_cents,currency,arrive_from,arrive_by,sent_by,claimed_at,posted_at,accepted_at,reason,"
    "filled_sent_on"
)
PARCEL_COLUMNS: Final = (
    "order_id,order_status,package_number,shipped_at,tracking_number,carrier_code,tracking_status,"
    "estimated_arrival_at,delivered_at,last_scan_at,synced_at"
)
UNDEFINED_COLUMN: Final = "42703"  # Postgres: no such column
# More open sends or gifts of one round than this never happen (one person presses one button).
FEW_ORDERS: Final = 100
ROUND_ON_GIFT: Final = f"collab:{COLLAB}(round,creator:{CREATOR}(handle))"
STOCK_COLUMNS: Final = "handle,product_title,variant_id,size,sku,seller_sku,fulfillable,as_of"
# Enough for every size of a round's prints (a round has a few prints, a print a few sizes).
STOCK_ROWS: Final = 300


def gift_orders(
    store_ids: list[str], offset: int, limit: int, c: SupabaseClient | None = None
) -> Page:
    """A page of gift orders, newest first, each with its round's number and creator's handle."""
    params = [
        ("select", _columns()),
        ("store_id", f"in.({','.join(store_ids)})"),
        ("order", "created_at.desc,id.desc"),
    ]
    return _client(c).select(GIFT, params, count=True, offset=offset, limit=limit)


def gift_order(order_id: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """One gift order with its round, read fresh."""
    params = [("select", _columns()), ("id", f"eq.{order_id}")]
    rows = _client(c).select(GIFT, params, limit=1).rows
    return rows[0] if rows else None


def _columns() -> str:
    live = f",{LIVE_COLUMNS}" if gift_amazon_on() else ""
    return f"{GIFT_COLUMNS}{live},{ROUND_ON_GIFT}"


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


# ------------------------------------------------------------------------------------ real orders
def not_set_up(e: SupabaseError) -> bool:
    """Whether instagram_gift_go_live.sql has not been run: a table or a column is not there."""
    return e.state == "schema_missing" or e.code == UNDEFINED_COLUMN


def claim_gift(
    order: dict[str, Any], values: dict[str, Any], c: SupabaseClient | None = None
) -> dict[str, Any] | None:
    """Change a real order only while its state and version are still those of `order`; None when
    someone (or the 5-minute check) was first."""
    filters = [
        ("id", f"eq.{order['id']}"),
        ("version", f"eq.{order['version']}"),
        ("state", f"eq.{order['state']}"),
    ]
    rows = _client(c).update_returning(GIFT, filters, {**values, "version": order["version"] + 1})
    return {**order, **rows[0]} if rows else None


def orders_in(states: tuple[str, ...], c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """Real orders in these states, oldest first."""
    return _live_orders([("state", f"in.({','.join(states)})")], c)


def unclear_since(moment: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """Not sent orders that left for Amazon since `moment`, so may still turn up there."""
    return _live_orders([("state", "eq.not_sent"), ("posted_at", f"gte.{moment}")], c)


def undated_since(moment: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """Orders Amazon took since `moment` for which no Gift sent date was filled."""
    no_date = [("filled_sent_on", "is.null"), ("accepted_at", f"gte.{moment}")]
    return _live_orders([("state", "eq.with_amazon"), *no_date], c)


def _live_orders(filters: list[tuple[str, str]], c: SupabaseClient | None) -> list[dict[str, Any]]:
    params = [("select", _columns()), ("mode", "eq.live"), *filters, ("order", "created_at.asc")]
    return _client(c).select(GIFT, params, limit=FEW_ORDERS).rows


def live_orders_of_rounds(
    collab_ids: list[str], c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """The real orders of these rounds, oldest first."""
    if not collab_ids:
        return []
    params = [
        ("select", f"{GIFT_COLUMNS},{LIVE_COLUMNS}"),
        ("mode", "eq.live"),
        ("collab_id", f"in.({','.join(collab_ids)})"),
        ("order", "created_at.asc"),
    ]
    return _client(c).select(GIFT, params, limit=FEW_ORDERS).rows


def parcels(order_ids: list[str], c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """Amazon's order status and parcels of these gifts, as the MCF job last read them."""
    if not order_ids:
        return []
    params = [("select", PARCEL_COLUMNS), ("order_id", f"in.({','.join(order_ids)})")]
    return _client(c).select(PARCEL, [*params, ("order", "package_number.asc")], limit=1000).rows


def parcels_delivered_since(moment: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """The gifts with a parcel Amazon delivered since `moment`."""
    params = [("select", "order_id"), ("delivered_at", f"gte.{moment}")]
    return _client(c).select(PARCEL, params, limit=1000).rows


def gifts_with_stages(
    order_ids: list[str], c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """These real gifts, each with its round's dated stages."""
    params = [
        ("select", f"{GIFT_COLUMNS},{LIVE_COLUMNS},collab:{COLLAB}(stages)"),
        ("mode", "eq.live"),
        ("id", f"in.({','.join(order_ids)})"),
    ]
    return _client(c).select(GIFT, params, limit=1000).rows


PAGE_ROWS: Final = 1000  # Supabase answers at most this many rows a read


def real_gifts(store_ids: list[str], c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """Every real gift of these stores, oldest first, with its round's number and creator's
    handle."""
    params = [
        ("select", f"id,store_id,order_ref,state,items,reason,accepted_at,{ROUND_ON_GIFT}"),
        ("mode", "eq.live"),
        ("store_id", f"in.({','.join(store_ids)})"),
        ("order", "created_at.asc,id.asc"),
    ]
    return _every_row(lambda at: _client(c).select(GIFT, params, offset=at, limit=PAGE_ROWS))


def all_parcels(c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """Amazon's order status and parcels of every real gift."""
    params = [("select", PARCEL_COLUMNS), ("order", "order_id.asc,package_number.asc")]
    return _every_row(lambda at: _client(c).select(PARCEL, params, offset=at, limit=PAGE_ROWS))


def _every_row(read: Callable[[int], Page]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    while True:
        page = read(len(rows)).rows
        rows += page
        if len(page) < PAGE_ROWS:
            return rows


def hold(order_id: str, secret: str, now_iso: str, c: SupabaseClient | None = None) -> None:
    """Keep the order's encrypted address and note (replacing an earlier one)."""
    row = {"order_id": order_id, "secret": secret, "created_at": now_iso}
    _client(c).upsert(HELD, [row], "order_id")


def held(order_id: str, c: SupabaseClient | None = None) -> str | None:
    """The order's encrypted address and note, or None once deleted."""
    params = [("select", "secret"), ("order_id", f"eq.{order_id}")]
    rows = _client(c).select(HELD, params, limit=1).rows
    return str(rows[0]["secret"]) if rows else None


def held_orders(c: SupabaseClient | None = None) -> list[str]:
    """The orders whose address is still held."""
    return [r["order_id"] for r in _client(c).select(HELD, [("select", "order_id")]).rows]


def drop_held(order_ids: list[str], c: SupabaseClient | None = None) -> None:
    """Delete these orders' held address and note for good."""
    if order_ids:
        _client(c).delete_returning(HELD, [("order_id", f"in.({','.join(order_ids)})")])


def drop_held_before(moment: str, c: SupabaseClient | None = None) -> int:
    """Delete every held address and note older than `moment`; how many there were."""
    return len(_client(c).delete_returning(HELD, [("created_at", f"lt.{moment}")]))


# --------------------------------------------------------------------------------- address links
def address_link(collab_id: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """The round's address link, its received address still encrypted."""
    return _address_row(("collab_id", f"eq.{collab_id}"), c)


def address_link_by(fingerprint: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """The link with this fingerprint."""
    return _address_row(("fingerprint", f"eq.{fingerprint}"), c)


def _address_row(which: tuple[str, str], c: SupabaseClient | None) -> dict[str, Any] | None:
    rows = _client(c).select(ADDRESS, [("select", "*"), which], limit=1).rows
    return rows[0] if rows else None


def address_links(c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """Every round with a link, and when it was made."""
    return _client(c).select(ADDRESS, [("select", "collab_id,created_at")]).rows


def insert_address_link(row: dict[str, Any], c: SupabaseClient | None = None) -> None:
    """Add a round's link; a conflict when it has one."""
    _client(c).insert(ADDRESS, row)


def fill_address_link(
    fingerprint: str, secret: str, now_iso: str, c: SupabaseClient | None = None
) -> bool:
    """Keep the encrypted address, only while the link is unused and has not run out."""
    still_open = [
        ("fingerprint", f"eq.{fingerprint}"),
        ("used_at", "is.null"),
        ("expires_at", f"gt.{now_iso}"),
    ]
    values = {"secret": secret, "used_at": now_iso}
    return bool(_client(c).update_returning(ADDRESS, still_open, values))


def drop_address_link(
    collab_id: str, *, received_too: bool, c: SupabaseClient | None = None
) -> None:
    """Delete the round's link; one that already brought an address only with `received_too`."""
    unused = [] if received_too else [("used_at", "is.null")]
    _client(c).delete_returning(ADDRESS, [("collab_id", f"eq.{collab_id}"), *unused])


def drop_address_links(collab_ids: list[str], c: SupabaseClient | None = None) -> None:
    """Delete these rounds' links and addresses for good."""
    if collab_ids:
        filters = [("collab_id", f"in.({','.join(collab_ids)})")]
        _client(c).delete_returning(ADDRESS, filters)


def drop_address_link_made_before(
    collab_id: str, moment: str, c: SupabaseClient | None = None
) -> None:
    """Delete the round's link and address unless the link was made after `moment`."""
    filters = [("collab_id", f"eq.{collab_id}"), ("created_at", f"lt.{moment}")]
    _client(c).delete_returning(ADDRESS, filters)


def drop_old_address_links(now_iso: str, received_before: str) -> int:
    """Delete unused links that ran out and addresses received too long ago; how many."""
    ran_out = [("used_at", "is.null"), ("expires_at", f"lte.{now_iso}")]
    too_old = [("used_at", f"lt.{received_before}")]
    client = _client(None)
    return sum(len(client.delete_returning(ADDRESS, f)) for f in (ran_out, too_old))

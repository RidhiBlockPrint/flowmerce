"""Stock for each item of an order, for the order journey (owner, 12 Dec 2026): in India and at Amazon (FBA).

Read from the read-only view flowmerce.order_stock (new-database-sql/shipping_order_stock.sql), one row per Shopify
order line, matched by SKU (India: planning.india_stock) and by variant or seller SKU (Amazon: flowmerce.fba_stock of
the order's own store). The owner chose those two tables on 12 Dec 2026.

Each figure carries the date of its source, because the sources are not live: India stock is a one-time copy from the
ERP (14 Nov 2026, checked 12 Dec) and the owner chose to show it with its date rather than hide it. A SKU missing from
a source shows "not found", never 0: not listed is not the same as none in stock. India `qty` is whole sellable units
(sets for an item sold in sets: checked 12 Dec 2026), the figure to set beside the order's quantity; `status` is the
listing state, not a stock state. A figure added up from more than one stock row says how many (`rows`).

Errors: nothing here fails loudly. When the view cannot be read (not created yet, or Supabase down), the journey shows
no stock and says it could not be read; the reason goes to the log (api._read_order_stock). Nothing is written.
"""

from __future__ import annotations

from typing import Any

from .board import iso, ts

COLUMNS = (
    "line_id,sku,title,variant_title,quantity,fulfilled_quantity,india_qty,india_pack,india_pieces,india_status,"
    "india_as_of,india_rows,"
    "amazon_fulfillable,amazon_inbound,amazon_reserved,amazon_as_of,amazon_rows"
)


def stock_card(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The journey's stock card: each item of the order with its India and Amazon stock, items in a steady order (by
    product, then SKU). An order with no lines in the view gives no items."""
    items = [_item(r) for r in rows]
    return {"items": sorted(items, key=lambda i: (i["title"].lower(), i["sku"] or ""))}


def _item(r: dict[str, Any]) -> dict[str, Any]:
    """One order line with its stock in each place."""
    return {
        "sku": r.get("sku") or None,
        "title": r.get("title") or "Item without a name",
        "variant": r.get("variant_title") or "",
        "quantity": int(r.get("quantity") or 0),
        "sent": int(r.get("fulfilled_quantity") or 0),
        "india": _india(r),
        "amazon": _amazon(r),
    }


def _india(r: dict[str, Any]) -> dict[str, Any] | None:
    """India stock of the line's SKU, with the date of the copy; None when the SKU is not in the India list."""
    if not r.get("india_rows"):
        return None
    return {
        "qty": int(r.get("india_qty") or 0),
        "pack": int(r.get("india_pack") or 1),
        "pieces": int(r.get("india_pieces") or 0),
        "status": r.get("india_status") or "",
        "asOf": iso(ts(r.get("india_as_of"))),
        "rows": int(r["india_rows"]),
    }


def _amazon(r: dict[str, Any]) -> dict[str, Any] | None:
    """Amazon (FBA) stock of the line's product in the order's own store, with Amazon's own time; None when Amazon
    has no stock row for it."""
    if not r.get("amazon_rows"):
        return None
    return {
        "fulfillable": int(r.get("amazon_fulfillable") or 0),
        "inbound": int(r.get("amazon_inbound") or 0),
        "reserved": int(r.get("amazon_reserved") or 0),
        "asOf": iso(ts(r.get("amazon_as_of"))),
        "rows": int(r["amazon_rows"]),
    }

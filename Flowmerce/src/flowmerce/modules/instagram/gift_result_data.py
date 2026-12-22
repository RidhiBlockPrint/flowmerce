"""Reads and writes of the gift totals and Amazon's link sales (new-database-sql/
instagram_gift_results.sql; owner, 22 Dec 2026, part 4 of docs/plans/instagram-gift-go-live.md).

Every function raises SupabaseError; not_set_up() tells whether that SQL file has not been run. The
one with a promise of its own is save_report: the check that no other period overlaps and the save
are one database step, so the same report twice gives the same figures.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Final

from ..shipping.supabase import Page, SupabaseClient, SupabaseError
from .creator_data import COLLAB, CREATOR, CREATOR_ON_COLLAB, RESULT_COLUMNS
from .data import _client
from .gift_data import GIFT, PAGE_ROWS, _every_row
from .gift_data import not_set_up as not_set_up

IDS_AT_ONCE: Final = 100  # ids in one address, well under its length limit
LINK, SALES, TOTAL, REPORT = (
    "ig_gift_link",
    "ig_gift_link_sales",
    "ig_gift_link_total",
    "ig_gift_link_report",
)
SAVE_REPORT: Final = "ig_save_link_report"
SQL_FILE: Final = "new-database-sql/instagram_gift_results.sql"
Row = dict[str, Any]


def gifts_of(store_ids: list[str], c: SupabaseClient | None = None) -> list[Row]:
    """Every real gift of these stores, oldest first, with what it cost and its round's creator."""
    columns = (
        "id,store_id,collab_id,order_ref,mode,state,items,fee_cents,currency,posted_at,accepted_at,"
        f"created_at,collab:{COLLAB}(creator_id,discount_code,creator:{CREATOR}(handle))"
    )
    params = [
        ("select", columns),
        ("mode", "eq.live"),
        ("store_id", _any_of(store_ids)),
        ("order", "created_at.asc,id.asc"),
    ]
    return _every_row(lambda at: _client(c).select(GIFT, params, offset=at, limit=PAGE_ROWS))


def rounds_of(ids: list[str], c: SupabaseClient | None = None) -> list[Row]:
    """These rounds with what the results use of them (the same columns as cdata.collabs_gifted)."""
    rows: list[Row] = []
    for i in range(0, len(ids), IDS_AT_ONCE):
        params = [
            ("select", f"{RESULT_COLUMNS},{CREATOR_ON_COLLAB}"),
            ("id", _any_of(ids[i : i + IDS_AT_ONCE])),
            ("order", "id.asc"),
        ]
        rows += _client(c).select(COLLAB, params, limit=IDS_AT_ONCE).rows
    return rows


def typed_costs(
    store_ids: list[str], first: date, last: date, c: SupabaseClient | None = None
) -> list[Row]:
    """The rounds whose gift was sent from `first` to `last` and whose cost was typed by hand."""
    params = [
        ("select", "id,store_id,creator_id,gift_cost_cents,gift_cost_same"),
        ("store_id", _any_of(store_ids)),
        ("gift_cost_cents", "not.is.null"),
        ("gift_sent_on", f"gte.{first.isoformat()}"),
        ("gift_sent_on", f"lte.{last.isoformat()}"),
        ("order", "id.asc"),
    ]
    return _every_row(lambda at: _client(c).select(COLLAB, params, offset=at, limit=PAGE_ROWS))


def typed_cost(collab_id: str, c: SupabaseClient | None = None) -> Row | None:
    """The round's typed gift cost and whether it is the same gift as its real order."""
    params = [("select", "id,gift_cost_cents,gift_cost_same"), ("id", f"eq.{collab_id}")]
    rows = _client(c).select(COLLAB, params, limit=1).rows
    return rows[0] if rows else None


# ----------------------------------------------------------------------------------------- links
def links(order_ids: list[str] | None = None, c: SupabaseClient | None = None) -> dict[str, str]:
    """The saved Amazon link of each of these gifts (of every gift without a list), by gift id."""
    if order_ids == []:
        return {}
    params = [("select", "order_id,url"), ("order", "order_id.asc")]
    if order_ids:
        params.append(("order_id", _any_of(order_ids)))
    rows = _every_row(lambda at: _client(c).select(LINK, params, offset=at, limit=PAGE_ROWS))
    return {r["order_id"]: r["url"] for r in rows}


def save_link(row: Row, c: SupabaseClient | None = None) -> None:
    """Keep the gift's link, replacing an earlier one; a conflict when another gift has it."""
    _client(c).upsert(LINK, [row], "order_id")


def drop_link(order_id: str, c: SupabaseClient | None = None) -> None:
    _client(c).delete_returning(LINK, [("order_id", f"eq.{order_id}")])


# --------------------------------------------------------------------------------------- reports
def link_totals(order_ids: list[str] | None = None, c: SupabaseClient | None = None) -> list[Row]:
    """What Amazon reported so far per gift."""
    if order_ids == []:
        return []
    columns = "order_id,store_id,clicks,purchases,units,sales_cents,last_day"
    params = [("select", columns), ("order", "order_id.asc")]
    if order_ids:
        params.append(("order_id", _any_of(order_ids)))
    return _every_row(lambda at: _client(c).select(TOTAL, params, offset=at, limit=PAGE_ROWS))


def gift_ids(store_id: str, numbers: list[str], c: SupabaseClient | None = None) -> dict[str, str]:
    """The ids of the store's real gifts with these numbers, by number."""
    mine = [("store_id", f"eq.{store_id}"), ("mode", "eq.live"), ("order", "order_ref.asc")]
    found: dict[str, str] = {}
    for at in range(0, len(numbers), 100):
        params = [("select", "id,order_ref"), *mine, ("order_ref", _any_of(numbers[at : at + 100]))]
        found |= {r["order_ref"]: r["id"] for r in _client(c).select(GIFT, params, limit=100).rows}
    return found


def gift_numbers(order_ids: list[str], c: SupabaseClient | None = None) -> dict[str, str]:
    """The gift numbers of these gifts, by id."""
    found: dict[str, str] = {}
    for at in range(0, len(order_ids), 100):
        params = [("select", "id,order_ref"), ("id", _any_of(order_ids[at : at + 100]))]
        found |= {r["id"]: r["order_ref"] for r in _client(c).select(GIFT, params, limit=100).rows}
    return found


def save_report(
    store_id: str,
    first: date,
    last: date,
    rows: list[Row],
    by: str,
    c: SupabaseClient | None = None,
) -> tuple[str, str] | None:
    """Save the report, replacing one of the same days; the days of the saved report it overlaps
    (then nothing is saved), or None."""
    args = {
        "p_store": store_id,
        "p_first": first.isoformat(),
        "p_last": last.isoformat(),
        "p_rows": rows,
        "p_by": by,
    }
    out = _client(c).rpc(SAVE_REPORT, args)
    if isinstance(out, dict) and out.get("clash_first"):
        return str(out["clash_first"]), str(out["clash_last"])
    if not isinstance(out, dict) or out.get("saved") != len(rows):
        raise SupabaseError("bad_response", "The database did not confirm the report was saved.")
    return None


def reports(store_ids: list[str], offset: int, limit: int, c: SupabaseClient | None = None) -> Page:
    """A page of saved reports, the latest period first."""
    columns = "store_id,first_day,last_day,names,matched,sales_cents,uploaded_by,uploaded_at"
    params = [
        ("select", columns),
        ("store_id", _any_of(store_ids)),
        ("order", "last_day.desc,store_id.asc"),
    ]
    return _client(c).select(REPORT, params, count=True, offset=offset, limit=limit)


def drop_report(store_id: str, first: date, last: date, c: SupabaseClient | None = None) -> int:
    """Remove one saved report; how many rows it had."""
    filters = [
        ("store_id", f"eq.{store_id}"),
        ("first_day", f"eq.{first.isoformat()}"),
        ("last_day", f"eq.{last.isoformat()}"),
    ]
    return len(_client(c).delete_returning(SALES, filters))


def names_by_hand(store_ids: list[str], c: SupabaseClient | None = None) -> list[Row]:
    """The report rows without a gift, and those a person linked to one."""
    columns = "store_id,name,order_id,by_hand,purchases,sales_cents,last_day"
    params = [
        ("select", columns),
        ("store_id", _any_of(store_ids)),
        ("name", "not.is.null"),
        ("or", "(order_id.is.null,by_hand.eq.true)"),
        ("order", "id.asc"),
    ]
    return _every_row(lambda at: _client(c).select(SALES, params, offset=at, limit=PAGE_ROWS))


def link_name(
    store_id: str, name: str, order_id: str | None, c: SupabaseClient | None = None
) -> int:
    """Link every report row of this name to a gift, or to none again; how many rows. A row whose
    own name holds its gift's number is never touched."""
    rows = [
        ("store_id", f"eq.{store_id}"),
        ("name", f"eq.{name}"),
        ("or", "(order_id.is.null,by_hand.eq.true)"),
    ]
    values = {"order_id": order_id, "by_hand": order_id is not None}
    return len(_client(c).update_returning(SALES, rows, values))


def forget(order_ids: list[str], handle: str, c: SupabaseClient | None = None) -> None:
    """Forget a creator: their gifts' links are deleted, and the report names of their gifts or with
    their handle in them are emptied; the figures stay for the totals. Without this file's tables
    there is nothing to do."""
    whole = rf"(^|[^a-z0-9._]){re.escape(handle)}([^a-z0-9._]|$)"
    try:
        if order_ids:
            _client(c).delete_returning(LINK, [("order_id", _any_of(order_ids))])
            _client(c).update_returning(SALES, [("order_id", _any_of(order_ids))], {"name": None})
        _client(c).update_returning(SALES, [("name", f"imatch.{whole}")], {"name": None})
    except SupabaseError as e:
        if not not_set_up(e):
            raise


def _any_of(values: list[str]) -> str:
    return f"in.({','.join(values)})"

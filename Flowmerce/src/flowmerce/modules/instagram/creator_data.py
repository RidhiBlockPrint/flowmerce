"""Reads and writes of Instagram part 2 (new-database-sql/instagram_creator_work.sql):
ig_creator and ig_collab, part 1's history and settings rows they share, and the discount-code
sales the Sync job already stores (sq_discount_sales_daily). Plan: docs/plans/instagram-creators.md.

Safe to repeat and safe with two people at once, as in part 1 (data.py): a new creator or round
carries an id the page made, and every change first claims the record's version in one database
step, so a save made from an older copy changes nothing. Lists are paged on the server (50).
Logs name a creator by id, never by handle or email (plan 7). Every function raises SupabaseError
'schema_missing' while the tables are not there; the service decides what is quiet and what is loud.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from ..shipping.supabase import Page, SupabaseClient, SupabaseError
from .data import HISTORY, MAX_ROWS, SETTING, _client, now_iso

log = logging.getLogger(__name__)

CREATOR, COLLAB, SALES = "ig_creator", "ig_collab", "sq_discount_sales_daily"
# The one history line Forget leaves on a creator (at most one a creator, so a read never cuts it).
FORGOTTEN = [("entity", "eq.creator"), ("change->>forgotten", "eq.true")]
# The store column of the Sync job's sales table (made by the Sync backend's SQL; checked on the ERP
# database 17 Dec 2026). If it ever changes, sales read as "not available" and say why.
SALES_STORE_COLUMN = "store_id"
CREATOR_COLUMNS = (
    "id,workspace_id,handle,display_name,region,brands,niche_tags,found_via,contact_channel,"
    "contact_email,follows_us,is_customer,gates,ratings,red_flag_ticks,decision,decision_note,"
    "recheck_on,do_not_work,do_not_work_reason,followers,median_likes,median_comments,"
    "median_reel_views,sponsored_share,past_partners,audience_us_share,numbers_read_at,"
    "numbers_source,notes,owner_id,archived,version,updated_by,updated_at"
)
COLLAB_COLUMNS = (
    "id,workspace_id,creator_id,store_id,round,stage,stages,owner_id,channel,products,gift_sent_on,"
    "content_due_on,posted_url,posted_format,content_file_url,disclosure_ok,partnership_label_ok,not_posted_reason,"
    "reshare_post_id,rights_until,ad_code_received,close_outcome,discount_code,gift_cost_cents,notes,"
    "kept_code_orders,kept_code_net_cents,kept_currency,archived,version,updated_by,updated_at"
)
# What the period results and Instagram > Sales use of a round: the year of rounds is read on
# every open of those pages, so it carries no notes or other long text (about 600 rounds since the
# outreach sheets were imported, 18 Dec 2026).
RESULT_COLUMNS = (
    "id,creator_id,store_id,stages,gift_sent_on,discount_code,gift_cost_cents,"
    "kept_code_orders,kept_code_net_cents,kept_currency"
)
# What the weekly outreach card counts of a round (owner, 18 Dec 2026): its brand, its number and
# its dated steps; nothing else.
WEEK_COLUMNS = "id,store_id,round,stages"
# What a round shows of its creator (a forgotten creator leaves this empty); the numbers give the
# results table its engagement column.
CREATOR_ON_COLLAB = (
    f"creator:{CREATOR}(handle,display_name,do_not_work,followers,median_likes,median_comments)"
)
# How many of a creator's rounds had their gift sent, read beside each creator of the list only for
# the creator ring of the new look (docs/plans/instagram-look.md, 2.5; owner, 21 Dec 2026): a round
# still at Shortlisted or reaching out has no Gift sent date and does not count.
GIFTED_ROUNDS = f"gifted:{COLLAB}(count)"
GIFTED_ONLY = ("gifted.gift_sent_on", "not.is.null")


@dataclass(frozen=True)
class ListExtra:
    """What the creators list reads beside each creator: an embed for the select, its filters."""

    embed: str = ""
    filters: tuple[tuple[str, str], ...] = ()


NO_EXTRA = ListExtra()
GIFTED_COUNT = ListExtra(f",{GIFTED_ROUNDS}", (GIFTED_ONLY,))
SALES_LIMIT = 1000
# Rounds the period results read at most, in pages of PAGE (the database answers at most 1,000 rows
# a request): a year of the team's past gifts was about 600 rounds when the outreach sheets were
# imported (18 Dec 2026).
RESULTS_LIMIT, PAGE = 2000, 1000
# Rows per request when the past-creators import reads or adds many at once (keeps each address and
# each request small).
CHUNK = 100


# ---------------------------------------------------------------------------------------- creators
def creators(
    workspace_id: str,
    *,
    brand: str | None,
    search: str,
    decision: str,
    archived: bool,
    offset: int,
    limit: int,
    extra: ListExtra = NO_EXTRA,
    c: SupabaseClient | None = None,
) -> Page:
    """A page of creators, newest change first: for the brand or both brands (any when None), the
    handle containing `search`, with the decision named ('do_not_work' for the flagged ones), plus
    what `extra` reads beside each (GIFTED_COUNT: the count of their rounds whose gift was sent)."""
    params = [
        ("select", CREATOR_COLUMNS + extra.embed),
        ("workspace_id", f"eq.{workspace_id}"),
        ("archived", f"eq.{str(archived).lower()}"),
        ("order", "updated_at.desc"),
    ]
    if brand:
        params.append(("brands", f"in.({brand},both)"))
    if search:
        params.append(("handle", f"ilike.*{search}*"))
    if decision == "do_not_work":
        params.append(("do_not_work", "eq.true"))
    elif decision:
        params += [("decision", f"eq.{decision}"), ("do_not_work", "eq.false")]
    params += extra.filters
    return _client(c).select(CREATOR, params, count=True, offset=offset, limit=limit)


def creator(creator_id: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """One creator, read fresh."""
    return _one(CREATOR, CREATOR_COLUMNS, [("id", f"eq.{creator_id}")], c)


def handles_reshared_in(post_id: str, c: SupabaseClient | None = None) -> list[str]:
    """The creators whose round this post reshares, each once, without @ (a forgotten creator is
    left out)."""
    params = [("select", f"creator:{CREATOR}(handle)"), ("reshare_post_id", f"eq.{post_id}")]
    rows = _client(c).select(COLLAB, params, limit=10).rows
    return sorted({str(r["creator"]["handle"]) for r in rows if r.get("creator")})


def creator_by_handle(
    workspace_id: str, handle: str, c: SupabaseClient | None = None
) -> dict[str, Any] | None:
    """The creator with this handle (stored lower case, without @), if the team has one."""
    filters = [("workspace_id", f"eq.{workspace_id}"), ("handle", f"eq.{handle}")]
    return _one(CREATOR, CREATOR_COLUMNS, filters, c)


def insert_creator(row: dict[str, Any], c: SupabaseClient | None = None) -> None:
    """Add a creator (its id comes from the page; a second identical save is a 'conflict')."""
    _client(c).insert(CREATOR, row)


def claim_creator(
    creator_id: str, version: int, values: dict[str, Any], c: SupabaseClient | None = None
) -> dict[str, Any] | None:
    """Change the creator only while its version is still `version`; None when someone was first."""
    return _claim(CREATOR, creator_id, version, values, c)


def delete_creator(creator_id: str, c: SupabaseClient | None = None) -> None:
    """Delete the creator's row for good (Forget)."""
    _client(c).delete_returning(CREATOR, [("id", f"eq.{creator_id}")])


def rechecks_due(
    workspace_id: str, until: date, owner: str | None, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """Creators whose re-check is due by `until` (not archived, not "do not work with")."""
    params = [
        ("select", "id,handle,brands,owner_id,recheck_on"),
        ("workspace_id", f"eq.{workspace_id}"),
        ("archived", "eq.false"),
        ("do_not_work", "eq.false"),
        ("recheck_on", f"lte.{until.isoformat()}"),
        ("order", "recheck_on.asc"),
        *_owner(owner),
    ]
    return _client(c).select(CREATOR, params, limit=MAX_ROWS).rows


def creator_ids_by_handle(
    workspace_id: str, handles: list[str], c: SupabaseClient | None = None
) -> dict[str, str]:
    """{handle: creator id} for the handles the team already has (the past-creators import)."""
    out: dict[str, str] = {}
    for part in _chunks(handles):
        params = [
            ("select", "id,handle"),
            ("workspace_id", f"eq.{workspace_id}"),
            ("handle", f"in.({','.join(part)})"),
        ]
        out |= {r["handle"]: r["id"] for r in _client(c).select(CREATOR, params, limit=CHUNK).rows}
    return out


def stored_creator_ids(creator_ids: list[str], c: SupabaseClient | None = None) -> set[str]:
    """Which of these creator ids are already stored (a creator the team renamed keeps its id)."""
    out: set[str] = set()
    for part in _chunks(creator_ids):
        params = [("select", "id"), ("id", f"in.({','.join(part)})")]
        out |= {str(r["id"]) for r in _client(c).select(CREATOR, params, limit=CHUNK).rows}
    return out


def forgotten_creator_ids(creator_ids: list[str], c: SupabaseClient | None = None) -> set[str]:
    """Which of these creators were forgotten at their request (Forget leaves one history line
    saying so): the past-creators import never adds them back."""
    out: set[str] = set()
    for part in _chunks(creator_ids):
        params = [("select", "entity_id"), *FORGOTTEN, ("entity_id", f"in.({','.join(part)})")]
        out |= {str(r["entity_id"]) for r in _client(c).select(HISTORY, params, limit=CHUNK).rows}
    return out


def forgotten_count(workspace_id: str, c: SupabaseClient | None = None) -> int:
    """How many creators of the workspace were forgotten at their request. Forget keeps no handle,
    so the import cannot recognise one the team added by hand: the rehearsal shows this count."""
    params = [("select", "entity_id"), *FORGOTTEN, ("workspace_id", f"eq.{workspace_id}")]
    page = _client(c).select(HISTORY, params, count=True, limit=1)
    return page.total or 0


def add_creators(rows: list[dict[str, Any]], c: SupabaseClient | None = None) -> None:
    """Add many new creators in batches (the past-creators import). The caller sends only ids not
    stored yet (`stored_creator_ids`, `forgotten_creator_ids`), so no record the team keeps is
    changed."""
    for part in _chunks(rows):
        _client(c).upsert(CREATOR, part, on_conflict="id")


# ------------------------------------------------------------------------------------------ rounds
def collabs(
    store_ids: list[str],
    *,
    stages: tuple[str, ...],
    archived: bool,
    offset: int,
    limit: int,
    c: SupabaseClient | None = None,
) -> Page:
    """A page of gift rounds in the given stages, newest change first, each with its creator."""
    params = [
        ("select", f"{COLLAB_COLUMNS},{CREATOR_ON_COLLAB}"),
        ("store_id", f"in.({','.join(store_ids)})"),
        ("archived", f"eq.{str(archived).lower()}"),
        ("stage", f"in.({','.join(stages)})"),
        ("order", "updated_at.desc"),
    ]
    return _client(c).select(COLLAB, params, count=True, offset=offset, limit=limit)


def collab(collab_id: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """One gift round with its creator, read fresh."""
    return _one(COLLAB, f"{COLLAB_COLUMNS},{CREATOR_ON_COLLAB}", [("id", f"eq.{collab_id}")], c)


def collabs_of_creator(creator_id: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """Every round with this creator (archived too), oldest first."""
    params = [
        ("select", COLLAB_COLUMNS),
        ("creator_id", f"eq.{creator_id}"),
        ("order", "created_at.asc"),
    ]
    return _client(c).select(COLLAB, params, limit=MAX_ROWS).rows


def open_collabs(
    store_ids: list[str], owner: str | None, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """The rounds that can still remind (not archived, not closed), with their creator."""
    params = [
        ("select", f"{COLLAB_COLUMNS},{CREATOR_ON_COLLAB}"),
        ("store_id", f"in.({','.join(store_ids)})"),
        ("archived", "eq.false"),
        ("stage", "neq.closed"),
        *_owner(owner),
    ]
    rows = _client(c).select(COLLAB, params, limit=MAX_ROWS).rows
    if len(rows) >= MAX_ROWS:
        log.warning(
            "Instagram: %d open gift rounds; Today reads the first %d.", len(rows), MAX_ROWS
        )
    return rows


def collabs_gifted(
    store_ids: list[str], first: date, last: date, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """The rounds (archived too) whose gift was sent from `first` to `last`, with their creator."""
    params = [
        ("select", f"{RESULT_COLUMNS},{CREATOR_ON_COLLAB}"),
        ("store_id", f"in.({','.join(store_ids)})"),
        ("gift_sent_on", f"gte.{first.isoformat()}"),
        ("gift_sent_on", f"lte.{last.isoformat()}"),
        ("order", "gift_sent_on.asc"),
    ]
    params.append(("order", "id.asc"))
    rows: list[dict[str, Any]] = []
    while len(rows) < RESULTS_LIMIT:
        page = _client(c).select(COLLAB, params, offset=len(rows), limit=PAGE).rows
        rows += page
        if len(page) < PAGE:
            return rows
    log.warning("Instagram: results read the first %d gift rounds only.", RESULTS_LIMIT)
    return rows


def collabs_changed_since(
    store_ids: list[str], first: date, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """The rounds (archived too) the weekly outreach card counts: changed on or after `first`, or
    with a gift sent from then. Dating a step changes the round, so every step dated from `first`
    is in here; only a step typed ahead of time and never touched since would be missed. The day
    before `first` is read too: `updated_at` is a UTC moment and `first` a day in India."""
    since = (first - timedelta(days=1)).isoformat()
    params = [
        ("select", WEEK_COLUMNS),
        ("store_id", f"in.({','.join(store_ids)})"),
        ("or", f"(updated_at.gte.{since},gift_sent_on.gte.{first.isoformat()})"),
        ("order", "id.asc"),
    ]
    rows: list[dict[str, Any]] = []
    while len(rows) < RESULTS_LIMIT:
        page = _client(c).select(COLLAB, params, offset=len(rows), limit=PAGE).rows
        rows += page
        if len(page) < PAGE:
            return rows
    log.warning("Instagram: the weekly outreach card read the first %d rounds only.", RESULTS_LIMIT)
    return rows


def collabs_with_codes(
    store_id: str, codes: list[str], c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """Every round of the store using one of these codes, any capitals (their windows cut each
    other's)."""
    if not codes:
        return []
    params = [
        ("select", COLLAB_COLUMNS),
        ("store_id", f"eq.{store_id}"),
        ("or", _codes_filter("discount_code", codes)),
    ]
    return _client(c).select(COLLAB, params, limit=MAX_ROWS).rows


def known_collabs(
    collab_ids: list[str], creator_ids: list[str], c: SupabaseClient | None = None
) -> tuple[set[str], dict[tuple[str, str], int]]:
    """For the past-creators import: which of these round ids are already there, and how many
    rounds each of these creators already has per store."""
    known: set[str] = set()
    for part in _chunks(collab_ids):
        params = [("select", "id"), ("id", f"in.({','.join(part)})")]
        known |= {str(r["id"]) for r in _client(c).select(COLLAB, params, limit=CHUNK).rows}
    counts: dict[tuple[str, str], int] = {}
    for part in _chunks(creator_ids):
        params = [("select", "creator_id,store_id"), ("creator_id", f"in.({','.join(part)})")]
        for r in _client(c).select(COLLAB, params, limit=MAX_ROWS).rows:
            key = (str(r["creator_id"]), str(r["store_id"]))
            counts[key] = counts.get(key, 0) + 1
    return known, counts


def add_collabs(rows: list[dict[str, Any]], c: SupabaseClient | None = None) -> None:
    """Add many new gift rounds in batches (the past-creators import). The caller sends only ids not
    stored yet (`known_collabs`)."""
    for part in _chunks(rows):
        _client(c).upsert(COLLAB, part, on_conflict="id")


def insert_collab(row: dict[str, Any], c: SupabaseClient | None = None) -> None:
    """Add a gift round (its id comes from the page)."""
    _client(c).insert(COLLAB, row)


def claim_collab(
    collab_id: str, version: int, values: dict[str, Any], c: SupabaseClient | None = None
) -> dict[str, Any] | None:
    """Change the round only while its version is still `version`; None when someone was first."""
    return _claim(COLLAB, collab_id, version, values, c)


# ------------------------------------------------------------------------------------------- sales
def code_sales(
    store_id: str, codes: list[str], first: date, last: date, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """The store's daily orders and net sales for these discount codes (any capitals), from `first`
    to `last`, each {store_id, day, discount_code, orders, net_cents, currency}. Net sales are read
    in the shop's own currency and turned into cents here, once."""
    if not codes:
        return []
    params = [
        ("select", "day,discount_code,orders,net_sales,currency"),
        (SALES_STORE_COLUMN, f"eq.{store_id}"),
        ("day", f"gte.{first.isoformat()}"),
        ("day", f"lte.{last.isoformat()}"),
        ("or", _codes_filter("discount_code", codes)),
    ]
    rows = _client(c).select(SALES, params, limit=SALES_LIMIT).rows
    if len(rows) >= SALES_LIMIT:
        log.warning("Instagram: code sales for store %s reached %d rows.", store_id, SALES_LIMIT)
    return [
        {
            "store_id": store_id,
            "day": str(r["day"])[:10],
            "discount_code": str(r.get("discount_code") or ""),
            "orders": int(r.get("orders") or 0),
            "net_cents": cents(r.get("net_sales")),
            "currency": str(r.get("currency") or ""),
        }
        for r in rows
    ]


def cents(amount: Any) -> int:
    """An amount in the shop's currency as whole cents, rounded half up; 0 for no number."""
    try:
        value = Decimal(str(amount if amount is not None else 0))
    except InvalidOperation:
        return 0
    return int((value * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


# ----------------------------------------------------------------------------------------- history
def delete_history(entity: str, entity_ids: list[str], c: SupabaseClient | None = None) -> None:
    """Delete every history line of these records for good (Forget)."""
    if entity_ids:
        filters = [("entity", f"eq.{entity}"), ("entity_id", f"in.({','.join(entity_ids)})")]
        _client(c).delete_returning(HISTORY, filters)


def post_history(post_id: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """Every history line of one post, with its id (Forget renames a reshare post in them)."""
    params = [
        ("select", "id,change"),
        ("entity", "in.(post,step)"),
        ("entity_id", f"eq.{post_id}"),
    ]
    return _client(c).select(HISTORY, params, limit=MAX_ROWS).rows


def set_history_change(
    line_id: int, change: dict[str, Any], c: SupabaseClient | None = None
) -> None:
    """Replace one history line's change (Forget only: a creator's handle taken out)."""
    _client(c).update(HISTORY, [("id", f"eq.{line_id}")], {"change": change})


# ---------------------------------------------------------------------------------------- settings
def claim_setting_version(
    workspace_id: str, key: str, version: int, by: str, c: SupabaseClient | None = None
) -> bool:
    """Claim a save guarded by the setting row `key`: raise its version by one only while it is
    still `version`, in one step. False when someone saved first. The row is made on first use."""
    cl = _client(c)
    if version == 0:
        _make_setting(cl, workspace_id, key)
    rows = cl.update_returning(
        SETTING,
        [
            ("workspace_id", f"eq.{workspace_id}"),
            ("key", f"eq.{key}"),
            ("version", f"eq.{version}"),
        ],
        {"version": version + 1, "updated_by": by, "updated_at": now_iso()},
    )
    return bool(rows)


def _make_setting(cl: SupabaseClient, workspace_id: str, key: str) -> None:
    """The guard row, made by the first save; a second person making it at once is fine."""
    try:
        cl.insert(SETTING, {"workspace_id": workspace_id, "key": key, "value": {}})
    except SupabaseError as e:
        if e.state != "conflict":
            raise


# ----------------------------------------------------------------------------------------- helpers
def _one(
    table: str, columns: str, filters: list[tuple[str, str]], c: SupabaseClient | None
) -> dict[str, Any] | None:
    rows = _client(c).select(table, [("select", columns), *filters], limit=1).rows
    return rows[0] if rows else None


def _claim(
    table: str, row_id: str, version: int, values: dict[str, Any], c: SupabaseClient | None
) -> dict[str, Any] | None:
    rows = _client(c).update_returning(
        table,
        [("id", f"eq.{row_id}"), ("version", f"eq.{version}")],
        {**values, "version": version + 1},
    )
    return rows[0] if rows else None


def _owner(owner: str | None) -> list[tuple[str, str]]:
    return [("owner_id", f"eq.{owner}")] if owner else []


def _chunks(items: list[Any]) -> list[list[Any]]:
    return [items[i : i + CHUNK] for i in range(0, len(items), CHUNK)]


def _codes_filter(column: str, codes: list[str]) -> str:
    """Codes any capitals: case-blind equality (codes hold only letters, digits and dashes, so
    nothing in them is a wildcard)."""
    return "(" + ",".join(f"{column}.ilike.{code}" for code in codes) + ")"

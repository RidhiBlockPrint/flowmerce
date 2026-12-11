"""Reads and writes of schema `cro` in Supabase, and the in-memory order snapshot the CRO pages use.

The snapshot holds the last SNAPSHOT_DAYS of one store's orders and line items. It is reloaded after
every sync. Once older than `snapshot_seconds` it is still served at once while a background thread
reloads it, so a page only waits when there is no copy yet (or it is older than MAX_STALE_SECONDS).
Small reads the pages repeat (sync state, settings, rules, alerts) are kept for READ_CACHE_SECONDS
and forgotten whenever this module writes to them.

New database (SHIPPING_SCHEMA=flowmerce, the client's schema is `flowmerce`): the same functions
read and write the new tables instead, and hand the rest of CRO rows in the old shape, so the pages,
alarms and reports do not change:

* orders: flowmerce.shop_order + order_line, filled by the shared Shopify sync (CRO copies nothing);
* sync state: that sync's flowmerce.sync_job (stream shopify.orders) and its last sync_run;
* settings: flowmerce.setting rows (keys cro_alarms_enabled, cro_free_shipping_threshold);
* cro_alarm_rule, cro_alert, cro_change_log, cro_experiment, cro_recommendation.

Stores there are uuids (flowmerce.store, looked up by code 'RBP' / 'CPC'), every new row carries
workspace_id and store_id, and row ids are uuids (text), not numbers. The new design keeps people as
user ids, so the name of who logged a change or an experiment is not stored there (the app's audit
log still records it); an alarm rule's `updated_by` and the `owner` fields are text and kept.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..shipping.supabase import SupabaseClient, SupabaseError
from .config import SNAPSHOT_DAYS, cro_client, cro_config, is_new_db

ORDER_COLUMNS = (
    "id,name,placed_at,cancelled_at,financial_status,currency,total,subtotal,discounts,shipping,tax,"
    "refunded"
)
LINE_COLUMNS = "order_id,placed_at,product_id,title,product_type,tags,quantity,unit_price"
PAGE = 1000
MAX_STALE_SECONDS = 1800  # a copy older than this is reloaded before answering
READ_CACHE_SECONDS = 120.0  # every write in this app forgets them at once

RowId = int | str  # bigint ids in schema `cro`, uuids (text) in the new database

log = logging.getLogger(__name__)
# Separate pools so a task never waits on a task queued in its own pool: tables (orders, lines)
# submit to the page pool only.
_table_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="cro-table")
_page_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="cro-page")


def parse_ts(value: Any) -> datetime | None:
    """An ISO timestamp from Supabase or Shopify as an aware UTC datetime."""
    if not value:
        return None
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _num(value: Any) -> float:
    try:
        return float(value or 0)
    except TypeError, ValueError:
        return 0.0


@dataclass(frozen=True)
class Order:
    """One order as the reports use it (no customer data)."""

    id: int
    name: str
    placed_at: datetime
    cancelled_at: datetime | None
    financial_status: str
    currency: str
    total: float
    subtotal: float
    discounts: float
    shipping: float
    tax: float
    refunded: float


@dataclass(frozen=True)
class Line:
    """One line item."""

    order_id: int
    placed_at: datetime
    product_id: int | None
    title: str
    product_type: str
    tags: str
    quantity: int
    unit_price: float


@dataclass(frozen=True)
class Snapshot:
    """A store's recent orders and line items, loaded at `loaded_at`."""

    store: str
    orders: tuple[Order, ...]
    lines: tuple[Line, ...]
    loaded_at: datetime
    since: datetime


def order_from_row(r: dict[str, Any]) -> Order:
    """A cro.orders row -> Order."""
    placed = parse_ts(r.get("placed_at"))
    if placed is None:
        raise ValueError("order row without placed_at")
    return Order(
        id=int(r["id"]),
        name=str(r.get("name") or ""),
        placed_at=placed,
        cancelled_at=parse_ts(r.get("cancelled_at")),
        financial_status=str(r.get("financial_status") or "").lower(),
        currency=str(r.get("currency") or "USD"),
        total=_num(r.get("total")),
        subtotal=_num(r.get("subtotal")),
        discounts=_num(r.get("discounts")),
        shipping=_num(r.get("shipping")),
        tax=_num(r.get("tax")),
        refunded=_num(r.get("refunded")),
    )


def line_from_row(r: dict[str, Any]) -> Line:
    """A cro.order_lines row -> Line."""
    placed = parse_ts(r.get("placed_at"))
    if placed is None:
        raise ValueError("line row without placed_at")
    pid = r.get("product_id")
    return Line(
        order_id=int(r["order_id"]),
        placed_at=placed,
        product_id=int(pid) if pid is not None else None,
        title=str(r.get("title") or ""),
        product_type=str(r.get("product_type") or ""),
        tags=str(r.get("tags") or ""),
        quantity=int(r.get("quantity") or 0),
        unit_price=_num(r.get("unit_price")),
    )


def _all(c: SupabaseClient, table: str, params: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Every matching row. The first page also asks for the total; the other pages are then read
    at the same time (kept in order), so a large read costs about two round trips instead of one
    per page."""
    first = c.select(table, params, count=True, limit=PAGE)
    rows = list(first.rows)
    if len(first.rows) < PAGE:
        return rows
    if first.total is None:  # no total reported: read on page by page
        offset = PAGE
        while True:
            page = c.select(table, params, offset=offset, limit=PAGE).rows
            rows.extend(page)
            if len(page) < PAGE:
                return rows
            offset += PAGE
    offsets = range(PAGE, first.total, PAGE)
    for page_rows in _page_pool.map(
        lambda o: c.select(table, params, offset=o, limit=PAGE).rows, offsets
    ):
        rows.extend(page_rows)
    return rows


def load_snapshot(
    store: str,
    now: datetime | None = None,
    c: SupabaseClient | None = None,
    since: datetime | None = None,
) -> Snapshot:
    """Read one store's orders and line items placed since `since` (default: the last
    SNAPSHOT_DAYS)."""
    c = c or cro_client()
    now = now or datetime.now(UTC)
    since = since or now - timedelta(days=SNAPSHOT_DAYS)
    if is_new_db(c):
        return _n_load_snapshot(store, now, c, since)
    filt = [("store", f"eq.{store}"), ("placed_at", f"gte.{since.isoformat()}")]
    orders_f = _table_pool.submit(
        _all, c, "orders", [("select", ORDER_COLUMNS), *filt, ("order", "placed_at.asc,id.asc")]
    )
    lines_f = _table_pool.submit(
        _all,
        c,
        "order_lines",
        [("select", LINE_COLUMNS), *filt, ("order", "placed_at.asc,order_id.asc,line_no.asc")],
    )
    orders, lines = orders_f.result(), lines_f.result()
    return Snapshot(
        store=store,
        orders=tuple(order_from_row(r) for r in orders),
        lines=tuple(line_from_row(r) for r in lines),
        loaded_at=now,
        since=since,
    )


_snapshots: dict[str, tuple[float, Snapshot]] = {}
_snap_lock = threading.Lock()  # guards the dictionaries below; never held during a load
_load_locks: dict[str, threading.Lock] = {}
_refreshing: set[str] = set()


def _load_lock(store: str) -> threading.Lock:
    with _snap_lock:
        return _load_locks.setdefault(store, threading.Lock())


def _reload(store: str, force: bool = False) -> Snapshot:
    """Load a store's snapshot, one load per store at a time. Unless forced, a caller that waited
    on another caller's load gets that result instead of loading again."""
    asked = datetime.now(UTC)
    with _load_lock(store):
        with _snap_lock:
            cached = _snapshots.get(store)
        if cached and not force and cached[1].loaded_at >= asked:
            return cached[1]
        snap = load_snapshot(store)
        with _snap_lock:
            _snapshots[store] = (time.monotonic() + cro_config().snapshot_seconds, snap)
        return snap


def _background_reload(store: str) -> None:
    try:
        _reload(store)
    except Exception:  # noqa: BLE001 - the old copy stays in use
        log.warning("CRO: background reload of the %s order copy failed", store, exc_info=True)
    finally:
        with _snap_lock:
            _refreshing.discard(store)


def snapshot(store: str, force: bool = False) -> Snapshot:
    """The store's snapshot. A copy older than `snapshot_seconds` is returned at once and reloaded
    in the background; without a copy, when the copy is older than MAX_STALE_SECONDS or when
    forced, it is loaded before returning."""
    if not force:
        with _snap_lock:
            cached = _snapshots.get(store)
            if cached:
                snap = cached[1]
                if cached[0] > time.monotonic():
                    return snap
                if (datetime.now(UTC) - snap.loaded_at).total_seconds() < MAX_STALE_SECONDS:
                    if store not in _refreshing:
                        _refreshing.add(store)
                        threading.Thread(
                            target=_background_reload, args=(store,), name="cro-reload", daemon=True
                        ).start()
                    return snap
    return _reload(store, force)


def warm(stores: list[str]) -> None:
    """Load the given stores' snapshots at the same time (start-up), logging failures."""
    futures = [(s, _table_pool.submit(snapshot, s)) for s in stores]
    for store, f in futures:
        try:
            f.result()
        except Exception:  # noqa: BLE001 - the first page visit will try again
            log.warning("CRO: could not load the %s order copy at start-up", store, exc_info=True)


_wide: dict[tuple[str, str], tuple[float, Snapshot]] = {}


def snapshot_since(store: str, since: datetime) -> Snapshot:
    """Orders since `since`: the cached snapshot when it reaches back far enough, otherwise a wider
    read (cached per store and start day for `snapshot_seconds`, at most 4 kept)."""
    snap = snapshot(store)
    if since >= snap.since:
        return snap
    key = (store, since.date().isoformat())
    with _snap_lock:
        hit = _wide.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]
    wide = load_snapshot(store, since=datetime.combine(since.date(), datetime.min.time(), UTC))
    with _snap_lock:
        if len(_wide) >= 4:
            _wide.pop(next(iter(_wide)))
        _wide[key] = (time.monotonic() + cro_config().snapshot_seconds, wide)
    return wide


_first: dict[str, tuple[float, str | None]] = {}


def first_order_day(store: str, c: SupabaseClient | None = None) -> str | None:
    """The day (YYYY-MM-DD, UTC) of the oldest order in CRO's copy, cached for an hour."""
    hit = _first.get(store)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    c = c or cro_client()
    if is_new_db(c):
        rows = c.select(
            "shop_order",
            [
                ("select", "src_created_at"),
                ("store_id", f"eq.{_store_id(store, c)}"),
                ("is_test", "is.false"),
                ("order", "src_created_at.asc"),
            ],
            limit=1,
        ).rows
        day = str(rows[0]["src_created_at"])[:10] if rows else None
    else:
        rows = c.select(
            "orders",
            [("select", "placed_at"), ("store", f"eq.{store}"), ("order", "placed_at.asc")],
            limit=1,
        ).rows
        day = str(rows[0]["placed_at"])[:10] if rows else None
    _first[store] = (time.monotonic() + 3600, day)
    return day


def forget_snapshots() -> None:
    """Drop every cached snapshot (tests, or after a failed reload)."""
    with _snap_lock:
        _snapshots.clear()
        _wide.clear()
        _stores.clear()
    forget_reads()


# ------------------------------------------------------------------------------------------ short
# cache of the small reads the pages repeat
_reads: dict[tuple[str, ...], tuple[float, Any]] = {}
READS_MAX = 150  # kept reads and page answers together (a page answer is about 2-70 KB)
_reads_lock = threading.Lock()
_building: dict[tuple[str, ...], threading.Lock] = {}  # one load at a time per key (see recent)


def recent[T](
    key: tuple[str, ...], load: Callable[[], T], seconds: float = READ_CACHE_SECONDS
) -> T:
    """`load()`, reused for `seconds` (READ_CACHE_SECONDS unless a caller keeps an answer longer).
    For page reads only: alarm checks and the sync lock always read the database. Keys must include
    the store, so forget_reads(store) clears them after a write.

    Requests that ask for the same key at the same time wait for one load instead of each running
    it: running the recommendations build twice at once dropped one action from one of the answers
    (found 2 Dec 2026), and it halves the work."""
    with _reads_lock:
        hit = _reads.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]  # type: ignore[no-any-return]
        building = _building.setdefault(key, threading.Lock())
    with building:
        with _reads_lock:
            hit = _reads.get(key)
            if hit and hit[0] > time.monotonic():
                return hit[1]  # type: ignore[no-any-return]
        try:
            value = load()
            with _reads_lock:
                now = time.monotonic()
                _reads[key] = (now + seconds, value)
                if len(_reads) > READS_MAX:
                    # Memory is small on the hosted server (512 MB): drop what has run out, then
                    # the oldest.
                    for k in [k for k, (until, _v) in _reads.items() if until <= now]:
                        _reads.pop(k, None)
                    while len(_reads) > READS_MAX:
                        _reads.pop(next(iter(_reads)))
        finally:
            with _reads_lock:
                if _building.get(key) is building:
                    _building.pop(key, None)
    return value


def forget_reads(store: str | None = None) -> None:
    """Forget the cached small reads (of one store, or all) after a write."""
    with _reads_lock:
        for k in [k for k in _reads if store is None or store in k]:
            _reads.pop(k, None)


# ------------------------------------------------------------------------------------------ sync
# state
def sync_state(store: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """The store's cro.sync_state row, or None before the first sync. On the new database: the
    shared Shopify sync's state in the same shape (see _n_sync_state)."""
    c = c or cro_client()
    if is_new_db(c):
        return _n_sync_state(store, c)
    rows = c.select("sync_state", [("select", "*"), ("store", f"eq.{store}")], limit=1).rows
    return rows[0] if rows else None


def db_timezone(store: str, c: SupabaseClient | None = None) -> str:
    """The store's timezone as the database keeps it (ops.stores; flowmerce.store on the new
    database). Raises SupabaseError, IndexError or KeyError when it cannot be read.

    Read once per process (`store_row`), so a timezone corrected in the database reaches the app
    on its next restart."""
    c = c or cro_client()
    if is_new_db(c):
        return str(store_row(store, c)["timezone"])
    from ..shipping.supabase import client

    rows = client().select("stores", [("select", "timezone"), ("id", f"eq.{store}")], limit=1).rows
    return str(rows[0]["timezone"])


# ------------------------------------------------------------------------------------------
# settings
def alarms_enabled(store: str, c: SupabaseClient | None = None) -> bool:
    """Whether CRO alarms run for this store. A store without a settings row has them on."""
    c = c or cro_client()
    if is_new_db(c):
        found, value = _n_setting(store, ALARMS_KEY, c)
        return value not in (False, "false") if found else True
    rows = c.select(
        "store_settings", [("select", "alarms_enabled"), ("store", f"eq.{store}")], limit=1
    ).rows
    return bool(rows[0]["alarms_enabled"]) if rows else True


def set_alarms_enabled(store: str, enabled: bool, by: str, c: SupabaseClient | None = None) -> None:
    """Switch CRO alarms on or off for a store."""
    forget_reads(store)
    c = c or cro_client()
    if is_new_db(c):
        _n_put_setting(store, ALARMS_KEY, bool(enabled), c)
        return
    c.upsert(
        "store_settings",
        [{"store": store, "alarms_enabled": enabled, "updated_by": by[:200]}],
        on_conflict="store",
    )


# ------------------------------------------------------------------------------------------ alarm
# rules
RULE_COLUMNS = (
    "id,store,kind,title,threshold,product_keyword,is_active,last_checked_at,updated_by,updated_at"
)


def alarm_rules(store: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """Every alarm rule of a store, oldest first."""
    c = c or cro_client()
    if is_new_db(c):
        rows = c.select(
            "cro_alarm_rule",
            [
                ("select", N_RULE_COLUMNS),
                ("store_id", f"eq.{_store_id(store, c)}"),
                ("order", "created_at.asc,id.asc"),
            ],
        ).rows
        rules = [_n_rule_out(r, store) for r in rows]
        return [r for r in rules if r["kind"] in RULE_KINDS]  # rules of other tools are skipped
    return c.select(
        "alarm_rules", [("select", RULE_COLUMNS), ("store", f"eq.{store}"), ("order", "id.asc")]
    ).rows


def alarm_rule(
    store: str, rule_id: RowId, c: SupabaseClient | None = None
) -> dict[str, Any] | None:
    """One rule of this store, or None."""
    c = c or cro_client()
    if not _valid_id(c, rule_id):
        return None
    if is_new_db(c):
        rows = c.select(
            "cro_alarm_rule",
            [
                ("select", N_RULE_COLUMNS),
                ("store_id", f"eq.{_store_id(store, c)}"),
                ("id", f"eq.{rule_id}"),
            ],
            limit=1,
        ).rows
        return _n_rule_out(rows[0], store) if rows else None
    rows = c.select(
        "alarm_rules",
        [("select", RULE_COLUMNS), ("store", f"eq.{store}"), ("id", f"eq.{rule_id}")],
        limit=1,
    ).rows
    return rows[0] if rows else None


def create_rule(row: dict[str, Any], c: SupabaseClient | None = None) -> dict[str, Any]:
    """Insert a rule; returns the stored row. A duplicate (store, kind, keyword) raises
    SupabaseError 'conflict'.
    """
    forget_reads(str(row.get("store")))
    c = c or cro_client()
    if is_new_db(c):
        return _n_create_rule(row, c)
    return c.insert_returning("alarm_rules", row)


def update_rule(
    store: str, rule_id: RowId, values: dict[str, Any], c: SupabaseClient | None = None
) -> None:
    """Change a rule of this store."""
    forget_reads(store)
    c = c or cro_client()
    if not _valid_id(c, rule_id):
        return
    if is_new_db(c):
        c.update(
            "cro_alarm_rule",
            [("id", f"eq.{rule_id}"), ("store_id", f"eq.{_store_id(store, c)}")],
            _n_rule_values(values),
        )
        return
    c.update("alarm_rules", [("id", f"eq.{rule_id}"), ("store", f"eq.{store}")], values)


def mark_checked(rule_id: RowId, at: datetime, c: SupabaseClient | None = None) -> None:
    """Record when a rule was last evaluated."""
    c = c or cro_client()
    table = "cro_alarm_rule" if is_new_db(c) else "alarm_rules"
    c.update(table, [("id", f"eq.{rule_id}")], {"last_checked_at": at.isoformat()})


# ------------------------------------------------------------------------------------------ alerts
ALERT_COLUMNS = "id,rule_id,store,period_date,message,details,triggered_at,resolved_at"


def open_alert(rule_id: RowId, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """The rule's open alert, if any (the database allows at most one)."""
    c = c or cro_client()
    if is_new_db(c):
        rows = c.select(
            "cro_alert",
            [
                ("select", N_ALERT_COLUMNS),
                ("rule_id", f"eq.{rule_id}"),
                ("status", f"in.({','.join(OPEN_ALERT_STATUSES)})"),
            ],
            limit=1,
        ).rows
        return _n_alert_out(rows[0]) if rows else None
    rows = c.select(
        "alerts",
        [("select", ALERT_COLUMNS), ("rule_id", f"eq.{rule_id}"), ("resolved_at", "is.null")],
        limit=1,
    ).rows
    return rows[0] if rows else None


def alerts(store: str, limit: int = 50, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """The store's most recent alerts."""
    c = c or cro_client()
    if is_new_db(c):
        rows = c.select(
            "cro_alert",
            [
                ("select", N_ALERT_COLUMNS),
                ("store_id", f"eq.{_store_id(store, c)}"),
                ("order", "opened_at.desc"),
            ],
            limit=limit,
        ).rows
        return [_n_alert_out(r, store) for r in rows]
    return c.select(
        "alerts",
        [("select", ALERT_COLUMNS), ("store", f"eq.{store}"), ("order", "triggered_at.desc")],
        limit=limit,
    ).rows


def insert_alert(row: dict[str, Any], c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """Insert an alert; None when the database refuses it as a duplicate (already open, or already
    raised that day).
    """
    forget_reads(str(row.get("store")))
    c = c or cro_client()
    try:
        if is_new_db(c):
            return _n_insert_alert(row, c)
        return c.insert_returning("alerts", row)
    except SupabaseError as e:
        if e.state == "conflict":
            return None
        raise


def resolve_alert(alert_id: RowId, at: datetime, c: SupabaseClient | None = None) -> None:
    """Close an open alert."""
    forget_reads()
    c = c or cro_client()
    if is_new_db(c):
        c.update(
            "cro_alert",
            [("id", f"eq.{alert_id}"), ("status", f"in.({','.join(OPEN_ALERT_STATUSES)})")],
            {"status": "resolved", "resolved_at": at.isoformat()},
        )
        return
    c.update(
        "alerts",
        [("id", f"eq.{alert_id}"), ("resolved_at", "is.null")],
        {"resolved_at": at.isoformat()},
    )


# ------------------------------------------------------------------------------------------ change
# log
CHANGE_COLUMNS = "id,store,entry_date,change,area,owner,created_by,created_at"


def change_log(store: str, since: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """Change-log entries of a store on or after `since` (YYYY-MM-DD), newest first."""
    c = c or cro_client()
    if is_new_db(c):
        tz = _store_tz(store, c)
        start = datetime.combine(date.fromisoformat(since[:10]), dtime(0), tz)
        rows = c.select(
            "cro_change_log",
            [
                ("select", N_CHANGE_COLUMNS),
                ("store_id", f"eq.{_store_id(store, c)}"),
                ("changed_at", f"gte.{start.isoformat()}"),
                ("order", "changed_at.desc,id.desc"),
            ],
        ).rows
        return [_n_change_out(r, store, tz) for r in rows]
    return c.select(
        "change_log",
        [
            ("select", CHANGE_COLUMNS),
            ("store", f"eq.{store}"),
            ("entry_date", f"gte.{since}"),
            ("order", "entry_date.desc,id.desc"),
        ],
    ).rows


def add_change(row: dict[str, Any], c: SupabaseClient | None = None) -> dict[str, Any]:
    """Insert a change-log entry; returns the stored row."""
    store = str(row.get("store"))
    forget_reads(store)
    c = c or cro_client()
    if is_new_db(c):
        tz = _store_tz(store, c)
        saved = c.insert_returning(
            "cro_change_log",
            {
                **_owner_ids(store, c),
                "changed_at": _day_ts(str(row["entry_date"]), tz),
                "description": row["change"],
                "area": row.get("area") or "other",
                "owner": row.get("owner"),
            },
        )
        return _n_change_out(saved, store, tz)
    return c.insert_returning("change_log", row)


def delete_change(store: str, entry_id: RowId, c: SupabaseClient | None = None) -> bool:
    """Remove one entry of this store (via cro.delete_change_log). True when a row was deleted."""
    forget_reads(store)
    c = c or cro_client()
    if not _valid_id(c, entry_id):
        return False
    if is_new_db(c):
        return bool(
            c.delete_returning(
                "cro_change_log",
                [("id", f"eq.{entry_id}"), ("store_id", f"eq.{_store_id(store, c)}")],
            )
        )
    return bool(c.rpc("delete_change_log", {"p_store": store, "p_id": entry_id}))


# ------------------------------------------------------------------------------------------ 114:
# free-shipping amount, recommendation status, experiments
def free_shipping(store: str, c: SupabaseClient | None = None) -> float | None:
    """The store's free-shipping amount (cro.store_settings), or None: not set, or 114 not run."""
    c = c or cro_client()
    try:
        if is_new_db(c):
            found, value = _n_setting(store, FREE_SHIPPING_KEY, c)
            ok = found and isinstance(value, int | float) and not isinstance(value, bool)
            return float(value) if ok else None
        rows = c.select(
            "store_settings",
            [("select", "free_shipping_threshold"), ("store", f"eq.{store}")],
            limit=1,
        ).rows
    except SupabaseError:
        return None
    value = rows[0].get("free_shipping_threshold") if rows else None
    return float(value) if value is not None else None


def set_free_shipping(
    store: str, amount: float | None, by: str, c: SupabaseClient | None = None
) -> None:
    """Save (or clear, with None) the store's free-shipping amount."""
    forget_reads(store)
    c = c or cro_client()
    if is_new_db(c):
        _n_put_setting(store, FREE_SHIPPING_KEY, amount, c)
        return
    c.upsert(
        "store_settings",
        [{"store": store, "free_shipping_threshold": amount, "updated_by": by[:200]}],
        on_conflict="store",
    )


REC_BASE_COLUMNS = "rec_key,status,updated_by,updated_at"
# True once Supabase said cro.recommendation_status has no owner / due_date yet (122 not run).
owner_columns_missing = False
MISSING_COLUMN_CODES = ("42703", "PGRST204")  # undefined column (select / write)


def rec_statuses(store: str, c: SupabaseClient | None = None) -> dict[str, dict[str, Any]]:
    """The team's status per recommendation key for a store (keys without a row are open), with
    its owner and due date once db/central/122_cro_action_owner.sql has added them."""
    global owner_columns_missing
    client = c or cro_client()
    if is_new_db(client):
        return _n_rec_statuses(store, client)
    if not owner_columns_missing:
        try:
            rows = client.select(
                "recommendation_status",
                [("select", f"{REC_BASE_COLUMNS},owner,due_date"), ("store", f"eq.{store}")],
            ).rows
            return {str(r["rec_key"]): r for r in rows}
        except SupabaseError as e:
            if e.code not in MISSING_COLUMN_CODES:
                raise
            owner_columns_missing = True
            log.warning(
                "CRO: run db/central/122_cro_action_owner.sql to save owners and due dates."
            )
    rows = client.select(
        "recommendation_status", [("select", REC_BASE_COLUMNS), ("store", f"eq.{store}")]
    ).rows
    return {str(r["rec_key"]): r for r in rows}


def set_rec_owner(
    store: str,
    key: str,
    owner: str | None,
    due: str | None,
    by: str,
    c: SupabaseClient | None = None,
) -> None:
    """Save who does one recommendation and by when. A recommendation without a status row gets
    one (status open). Raises SupabaseError('schema_missing') before 122 has been run."""
    global owner_columns_missing
    forget_reads(store)
    client = c or cro_client()
    if is_new_db(client):
        _n_set_rec_owner(store, key[:300], owner, due, client)
        return
    try:
        client.upsert(
            "recommendation_status",
            [
                {
                    "store": store,
                    "rec_key": key[:300],
                    "owner": owner,
                    "due_date": due,
                    "updated_by": by[:200],
                    "updated_at": datetime.now(UTC).isoformat(),
                }
            ],
            on_conflict="store,rec_key",
        )
        owner_columns_missing = False
    except SupabaseError as e:
        if e.code not in MISSING_COLUMN_CODES:
            raise
        owner_columns_missing = True
        raise SupabaseError(
            "schema_missing",
            "Owners and due dates cannot be saved yet: run db/central/122_cro_action_owner.sql in "
            "Supabase.",
            e.status,
            e.code,
        ) from None


def set_rec_status(
    store: str, key: str, status: str, by: str, c: SupabaseClient | None = None
) -> None:
    """Save the status of one recommendation."""
    forget_reads(store)
    c = c or cro_client()
    if is_new_db(c):
        _n_set_rec_status(store, key[:300], status, c)
        return
    c.upsert(
        "recommendation_status",
        [
            {
                "store": store,
                "rec_key": key[:300],
                "status": status,
                "updated_by": by[:200],
                "updated_at": datetime.now(UTC).isoformat(),
            }
        ],
        on_conflict="store,rec_key",
    )


EXPERIMENT_COLUMNS = (
    "id,store,name,hypothesis,metric,page_path,start_date,end_date,owner,rec_key,created_by,"
    "created_at,updated_at"
)


def experiments(store: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """A store's experiments, newest start first."""
    c = c or cro_client()
    if is_new_db(c):
        tz = _store_tz(store, c)
        rows = c.select(
            "cro_experiment",
            [
                ("select", N_EXPERIMENT_COLUMNS),
                ("store_id", f"eq.{_store_id(store, c)}"),
                ("order", "started_at.desc.nullslast,id.desc"),
            ],
        ).rows
        out = [_n_experiment_out(r, store, tz) for r in rows]
        # CRO can only show its own kind: a start day and one of its metrics
        return [e for e in out if e["start_date"] and e["metric"] in EXPERIMENT_METRICS]
    return c.select(
        "experiments",
        [
            ("select", EXPERIMENT_COLUMNS),
            ("store", f"eq.{store}"),
            ("order", "start_date.desc,id.desc"),
        ],
    ).rows


def experiment(store: str, exp_id: RowId, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """One experiment of this store, or None."""
    c = c or cro_client()
    if not _valid_id(c, exp_id):
        return None
    if is_new_db(c):
        rows = c.select(
            "cro_experiment",
            [
                ("select", N_EXPERIMENT_COLUMNS),
                ("id", f"eq.{exp_id}"),
                ("store_id", f"eq.{_store_id(store, c)}"),
            ],
            limit=1,
        ).rows
        return _n_experiment_out(rows[0], store, _store_tz(store, c)) if rows else None
    rows = c.select(
        "experiments",
        [("select", EXPERIMENT_COLUMNS), ("id", f"eq.{exp_id}"), ("store", f"eq.{store}")],
        limit=1,
    ).rows
    return rows[0] if rows else None


def add_experiment(row: dict[str, Any], c: SupabaseClient | None = None) -> dict[str, Any]:
    """Insert an experiment; returns the stored row."""
    store = str(row.get("store"))
    forget_reads(store)
    c = c or cro_client()
    if is_new_db(c):
        tz = _store_tz(store, c)
        values = {**_owner_ids(store, c), **_n_experiment_values(row, tz)}
        saved = _n_experiment_write(lambda: c.insert_returning("cro_experiment", values), values)
        return _n_experiment_out(saved, store, tz)
    return c.insert_returning("experiments", row)


def update_experiment(
    store: str, exp_id: RowId, values: dict[str, Any], c: SupabaseClient | None = None
) -> None:
    """Change an experiment of this store."""
    forget_reads(store)
    c = c or cro_client()
    if not _valid_id(c, exp_id):
        return
    if is_new_db(c):
        new = {
            **_n_experiment_values(values, _store_tz(store, c)),
            "updated_at": datetime.now(UTC).isoformat(),
        }
        filters = [("id", f"eq.{exp_id}"), ("store_id", f"eq.{_store_id(store, c)}")]
        _n_experiment_write(lambda: c.update("cro_experiment", filters, new), new)
        return
    c.update("experiments", [("id", f"eq.{exp_id}"), ("store", f"eq.{store}")], values)


def delete_experiment(store: str, exp_id: RowId, c: SupabaseClient | None = None) -> bool:
    """Remove one experiment of this store (cro.delete_experiment). True when one was deleted."""
    forget_reads(store)
    c = c or cro_client()
    if not _valid_id(c, exp_id):
        return False
    if is_new_db(c):
        return bool(
            c.delete_returning(
                "cro_experiment",
                [("id", f"eq.{exp_id}"), ("store_id", f"eq.{_store_id(store, c)}")],
            )
        )
    return bool(c.rpc("delete_experiment", {"p_store": store, "p_id": exp_id}))


# ================================================================================== new database
# (SHIPPING_SCHEMA=flowmerce). Everything below translates between the new tables and the row
# shapes above; it is only reached when the client's schema is `flowmerce`.
ORDER_STREAM = "shopify.orders"  # the shared Shopify sync's stream in flowmerce.sync_job
ALARMS_KEY = "cro_alarms_enabled"  # flowmerce.setting keys (one row per store and key)
FREE_SHIPPING_KEY = "cro_free_shipping_threshold"
RULE_KINDS = ("cvr_drop", "no_product_orders")
OPEN_ALERT_STATUSES = ("open", "acknowledged", "snoozed")
EXPERIMENT_METRICS = ("conversion_rate", "added_to_cart_rate", "bounce_rate", "aov")
# CRO's names <-> cro_experiment.primary_metric (aov needs new-database-sql/cro_experiment_aov.sql)
METRIC_TO_NEW = {"added_to_cart_rate": "atc_rate"}
METRIC_FROM_NEW = {v: k for k, v in METRIC_TO_NEW.items()}
# CRO's recommendation statuses <-> cro_recommendation.status
REC_STATUS_TO_NEW = {
    "open": "new",
    "in_progress": "in_progress",
    "done": "done",
    "ignored": "dismissed",
}
REC_STATUS_FROM_NEW = {
    "new": "open",
    "accepted": "in_progress",
    "in_progress": "in_progress",
    "done": "done",
    "dismissed": "ignored",
}
N_ORDER_COLUMNS = (
    "external_id,name,src_created_at,cancelled_at,financial_status,currency,total,subtotal,"
    "discounts,shipping,tax,total_refunded"
)
N_LINE_COLUMNS = (
    "external_id,product_external_id,title,product_type,tags,quantity,unit_price,"
    "shop_order!inner(external_id,src_created_at)"
)
N_RULE_COLUMNS = (
    "id,code,description,threshold,product_keyword,is_active,last_checked_at,updated_by,updated_at"
)
N_ALERT_COLUMNS = "id,store_id,rule_id,period_date,title,details,opened_at,resolved_at"
N_CHANGE_COLUMNS = "id,changed_at,description,area,owner"
N_EXPERIMENT_COLUMNS = (
    "id,name,hypothesis,primary_metric,page_path,started_at,ended_at,owner,rec_key,created_at,"
    "updated_at"
)
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

_stores: dict[str, dict[str, Any]] = {}


def store_row(store: str, c: SupabaseClient | None = None) -> dict[str, Any]:
    """A store code's flowmerce.store row (id, workspace_id, code, timezone), kept for the life of
    the process. Raises SupabaseError 'not_found' for a code the new database does not have."""
    hit = _stores.get(store)
    if hit is not None:
        return hit
    rows = (
        (c or cro_client())
        .select(
            "store", [("select", "id,workspace_id,code,timezone"), ("code", f"eq.{store}")], limit=1
        )
        .rows
    )
    if not rows:
        raise SupabaseError(
            "not_found", f"Store {store} is not set up in the new database (flowmerce.store)."
        )
    _stores[store] = rows[0]
    return rows[0]


def _store_id(store: str, c: SupabaseClient) -> str:
    return str(store_row(store, c)["id"])


def _owner_ids(store: str, c: SupabaseClient) -> dict[str, str]:
    """The two columns every new row needs."""
    row = store_row(store, c)
    return {"workspace_id": str(row["workspace_id"]), "store_id": str(row["id"])}


def _store_code(store_id: Any) -> str | None:
    """The code of a store id already looked up (alerts read by rule carry only the id)."""
    return next((code for code, r in _stores.items() if str(r["id"]) == str(store_id)), None)


def _store_tz(store: str, c: SupabaseClient) -> ZoneInfo:
    try:
        return ZoneInfo(str(store_row(store, c).get("timezone") or "UTC"))
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def store_zone(store: str) -> ZoneInfo:
    """The store's own timezone, from the database (owner, 10 Dec 2026: pages never ask Shopify).
    UTC when it cannot be read, said in the log, because local days then may not match Shopify's."""
    try:
        return ZoneInfo(db_timezone(store))
    except SupabaseError, IndexError, KeyError, ValueError, ZoneInfoNotFoundError:
        log.warning("CRO: no timezone for %s in the database; using UTC", store)
        return ZoneInfo("UTC")


def _day_ts(day: str, tz: ZoneInfo) -> str:
    """A store-local day as the timestamp the new tables keep: noon store time, so the day reads
    the same in any timezone a reader uses."""
    return datetime.combine(date.fromisoformat(day[:10]), dtime(12), tz).isoformat()


def _ts_day(value: Any, tz: ZoneInfo) -> str | None:
    """A timestamp from the new tables as the store-local day (YYYY-MM-DD)."""
    ts = parse_ts(value)
    return ts.astimezone(tz).date().isoformat() if ts else None


def _gid_int(value: Any) -> int | None:
    """Shopify's number from a global id ('gid://shopify/Order/123' -> 123)."""
    tail = str(value or "").rsplit("/", 1)[-1]
    return int(tail) if tail.isdigit() else None


def _valid_id(c: SupabaseClient, value: Any) -> bool:
    """A row id this database could have: a uuid on the new database, a number on the old."""
    text = str(value)
    return bool(_UUID.fullmatch(text)) if is_new_db(c) else text.isdigit()


# ------------------------------------------------------------------ orders (shop_order, order_line)
def _n_order_row(r: dict[str, Any]) -> dict[str, Any] | None:
    """A shop_order row in the cro.orders shape (None without a Shopify order number)."""
    oid = _gid_int(r.get("external_id"))
    if oid is None:
        return None
    return {
        "id": oid,
        "name": r.get("name"),
        "placed_at": r.get("src_created_at"),
        "cancelled_at": r.get("cancelled_at"),
        "financial_status": r.get("financial_status"),
        "currency": r.get("currency"),
        "total": r.get("total"),
        "subtotal": r.get("subtotal"),
        "discounts": r.get("discounts"),
        "shipping": r.get("shipping"),
        "tax": r.get("tax"),
        "refunded": r.get("total_refunded"),
    }


def _n_line_row(r: dict[str, Any]) -> dict[str, Any] | None:
    """An order_line row (with its order) in the cro.order_lines shape."""
    order = r.get("shop_order") or {}
    oid = _gid_int(order.get("external_id"))
    if oid is None:
        return None
    tags = r.get("tags")
    return {
        "order_id": oid,
        "placed_at": order.get("src_created_at"),
        "product_id": _gid_int(r.get("product_external_id")),
        "title": r.get("title"),
        "product_type": r.get("product_type"),
        "tags": ", ".join(str(t) for t in tags) if isinstance(tags, list) else tags,
        "quantity": r.get("quantity"),
        "unit_price": r.get("unit_price"),
    }


def _n_load_snapshot(store: str, now: datetime, c: SupabaseClient, since: datetime) -> Snapshot:
    """Orders and lines from shop_order / order_line (the shared Shopify sync fills them; test
    orders are left out, as CRO's own copy did)."""
    sid = _store_id(store, c)
    after = since.isoformat()
    orders_f = _table_pool.submit(
        _all,
        c,
        "shop_order",
        [
            ("select", N_ORDER_COLUMNS),
            ("store_id", f"eq.{sid}"),
            ("is_test", "is.false"),
            ("src_created_at", f"gte.{after}"),
            ("order", "src_created_at.asc,external_id.asc"),
        ],
    )
    lines_f = _table_pool.submit(
        _all,
        c,
        "order_line",
        [
            ("select", N_LINE_COLUMNS),
            ("store_id", f"eq.{sid}"),
            ("shop_order.is_test", "is.false"),
            ("shop_order.src_created_at", f"gte.{after}"),
            ("order", "external_id.asc"),
        ],
    )
    orders = [o for o in map(_n_order_row, orders_f.result()) if o is not None]
    lines = [line_from_row(ln) for ln in map(_n_line_row, lines_f.result()) if ln is not None]
    lines.sort(key=lambda ln: (ln.placed_at, ln.order_id))  # stable: line order kept per order
    return Snapshot(
        store=store,
        orders=tuple(order_from_row(r) for r in orders),
        lines=tuple(lines),
        loaded_at=now,
        since=since,
    )


# ------------------------------------------------------------------ sync state (sync_job, sync_run)
def _n_sync_state(store: str, c: SupabaseClient) -> dict[str, Any] | None:
    """The shared Shopify sync's state in the cro.sync_state shape: its incremental job's cursor
    and lock, and its last finished run (ok / partial / failed). The cursor stays empty while the
    first load (the backfill job) is not done. None when the store has no such job."""
    jobs = c.select(
        "sync_job",
        [
            ("select", "id,mode,cursor,locked_until,last_run_at,last_ok_at"),
            ("store_id", f"eq.{_store_id(store, c)}"),
            ("stream", f"eq.{ORDER_STREAM}"),
        ],
        limit=10,
    ).rows
    inc = next((j for j in jobs if j.get("mode") == "incremental"), None)
    if inc is None:
        return None
    back = next((j for j in jobs if j.get("mode") == "backfill"), None)
    runs = c.select(
        "sync_run",
        [
            ("select", "status,started_at,finished_at,rows_written,error"),
            ("sync_job_id", f"eq.{inc['id']}"),
            ("status", "in.(ok,partial,failed)"),
            ("order", "started_at.desc"),
        ],
        limit=1,
    ).rows
    run = runs[0] if runs else {}
    cur = inc.get("cursor")
    cursor = (cur.get("updated_at") if isinstance(cur, dict) else None) or inc.get("last_ok_at")
    back_cur = back.get("cursor") if back else None
    if back is not None and not (isinstance(back_cur, dict) and back_cur.get("done")):
        cursor = None  # the first load is still running
    locked = parse_ts(inc.get("locked_until"))
    status = run.get("status")
    error = run.get("error")
    if status == "partial" and not error:
        error = "Some orders were not copied in the last run."
    return {
        "store": store,
        "source": "shared_shopify_sync",
        "cursor": cursor,
        "running_since": inc.get("last_run_at") if locked and locked > datetime.now(UTC) else None,
        "last_run_at": run.get("finished_at") or run.get("started_at"),
        "last_status": None if not status else "ok" if status == "ok" else "failed",
        "last_error": error,
        "last_orders": run.get("rows_written"),
    }


# ------------------------------------------------------------------ settings (setting)
def _n_setting(store: str, key: str, c: SupabaseClient) -> tuple[bool, Any]:
    """(found, value) of one of the store's flowmerce.setting rows."""
    rows = c.select(
        "setting",
        [("select", "value"), ("store_id", f"eq.{_store_id(store, c)}"), ("key", f"eq.{key}")],
        limit=1,
    ).rows
    return (True, rows[0].get("value")) if rows else (False, None)


def _n_put_setting(store: str, key: str, value: Any, c: SupabaseClient) -> None:
    """Save one setting row of the store (None removes it). Its unique key is an expression, which
    an upsert cannot name, so: update, else insert (and update if another process inserted
    first)."""
    ids = _owner_ids(store, c)
    filters = [
        ("workspace_id", f"eq.{ids['workspace_id']}"),
        ("store_id", f"eq.{ids['store_id']}"),
        ("key", f"eq.{key}"),
    ]
    if value is None:
        c.delete_returning("setting", filters)
        return
    if c.update_returning("setting", filters, {"value": value}):
        return
    try:
        c.insert("setting", {**ids, "key": key, "value": value})
    except SupabaseError as e:
        if e.state != "conflict":
            raise
        c.update("setting", filters, {"value": value})


# ------------------------------------------------------------------ alarm rules (cro_alarm_rule)
def _rule_code(kind: str, keyword: str | None) -> str:
    """cro_alarm_rule.code, unique per store like the old (store, kind, keyword) index."""
    return f"{kind}:{keyword.strip().lower()}" if keyword else kind


def _n_rule_out(r: dict[str, Any], store: str) -> dict[str, Any]:
    code = str(r.get("code") or "")
    return {
        "id": r["id"],
        "store": store,
        "kind": code.split(":", 1)[0],
        "title": r.get("description") or code,
        "threshold": r.get("threshold"),
        "product_keyword": r.get("product_keyword"),
        "is_active": r.get("is_active"),
        "last_checked_at": r.get("last_checked_at"),
        "updated_by": r.get("updated_by"),
        "updated_at": r.get("updated_at"),
    }


def _n_create_rule(row: dict[str, Any], c: SupabaseClient) -> dict[str, Any]:
    store, kind = str(row["store"]), str(row["kind"])
    keyword = row.get("product_keyword")
    cvr = kind == "cvr_drop"
    values: dict[str, Any] = {
        **_owner_ids(store, c),
        "code": _rule_code(kind, keyword),
        "description": row["title"],
        "metric": "conversion_rate" if cvr else "hours_since_product_order",
        "comparison": "drop_pct" if cvr else "above",
        "threshold": row["threshold"],
        "product_keyword": keyword,
        "is_active": bool(row.get("is_active", True)),
        "updated_by": row.get("updated_by"),
    }
    if cvr:
        values["window_days"] = 28  # the same weekday in the 4 weeks before
    return _n_rule_out(c.insert_returning("cro_alarm_rule", values), store)


def _n_rule_values(values: dict[str, Any]) -> dict[str, Any]:
    """A rule change in cro_alarm_rule's columns (a new keyword changes the code too)."""
    out = {k: v for k, v in values.items() if k not in ("title", "product_keyword")}
    if "title" in values:
        out["description"] = values["title"]
    if "product_keyword" in values:
        out["product_keyword"] = values["product_keyword"]
        out["code"] = _rule_code("no_product_orders", values["product_keyword"])
    out["updated_at"] = datetime.now(UTC).isoformat()
    return out


# ------------------------------------------------------------------ alerts (cro_alert)
def _n_alert_out(r: dict[str, Any], store: str | None = None) -> dict[str, Any]:
    return {
        "id": r["id"],
        "rule_id": r.get("rule_id"),
        "store": store or _store_code(r.get("store_id")),
        "period_date": r.get("period_date"),
        "message": r.get("title"),
        "details": r.get("details") or {},
        "triggered_at": r.get("opened_at"),
        "resolved_at": r.get("resolved_at"),
    }


def _n_insert_alert(row: dict[str, Any], c: SupabaseClient) -> dict[str, Any] | None:
    """One open alert per rule (the dedupe key; the database refuses a second) and, for a
    conversion-rate drop, one alert per rule and day (checked here: the new table has no such
    index)."""
    store, rule_id, day = str(row["store"]), row["rule_id"], row.get("period_date")
    if day:
        seen = c.select(
            "cro_alert",
            [("select", "id"), ("rule_id", f"eq.{rule_id}"), ("period_date", f"eq.{day}")],
            limit=1,
        ).rows
        if seen:
            return None
    saved = c.insert_returning(
        "cro_alert",
        {
            **_owner_ids(store, c),
            "rule_id": rule_id,
            "title": str(row["message"])[:2000],
            "details": row.get("details") or {},
            "dedupe_key": f"rule:{rule_id}",
            "severity": "warning",
            "period_date": day,
        },
    )
    return _n_alert_out(saved, store)


# ------------------------------------------------------------------ change log (cro_change_log)
def _n_change_out(r: dict[str, Any], store: str, tz: ZoneInfo) -> dict[str, Any]:
    return {
        "id": r["id"],
        "store": store,
        "entry_date": _ts_day(r.get("changed_at"), tz),
        "change": r.get("description"),
        "area": r.get("area"),
        "owner": r.get("owner"),
        "created_by": None,  # a user id in the new design; Flowmerce's names are not kept there
        "created_at": None,
    }


# ------------------------------------------------------------------ recommendations
N_REC_BASE_COLUMNS = "code,status,status_at"


def _n_rec_statuses(store: str, c: SupabaseClient) -> dict[str, dict[str, Any]]:
    """`rec_statuses` on the new database: cro_recommendation, with owner and due date once
    new-database-sql/main_catch_up.sql has added them."""
    global owner_columns_missing
    where = ("store_id", f"eq.{_store_id(store, c)}")
    rows: list[dict[str, Any]] | None = None
    if not owner_columns_missing:
        try:
            rows = c.select(
                "cro_recommendation", [("select", f"{N_REC_BASE_COLUMNS},owner,due_date"), where]
            ).rows
        except SupabaseError as e:
            if e.code not in MISSING_COLUMN_CODES:
                raise
            owner_columns_missing = True
            log.warning("CRO: run new-database-sql/main_catch_up.sql to save owners and due dates.")
    if rows is None:
        rows = c.select("cro_recommendation", [("select", N_REC_BASE_COLUMNS), where]).rows
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        row: dict[str, Any] = {
            "rec_key": str(r["code"]),
            "status": REC_STATUS_FROM_NEW.get(str(r.get("status")), "open"),
            "updated_by": None,
            "updated_at": r.get("status_at"),
        }
        if "owner" in r:
            row["owner"] = r.get("owner")
            row["due_date"] = r.get("due_date")
        out[str(r["code"])] = row
    return out


def _n_set_rec_owner(
    store: str, key: str, owner: str | None, due: str | None, c: SupabaseClient
) -> None:
    """`set_rec_owner` on the new database: update the recommendation's row, else add one
    (status new, its title is the key, as in `_n_set_rec_status`)."""
    global owner_columns_missing
    values = {"owner": owner, "due_date": due}
    filters = [("store_id", f"eq.{_store_id(store, c)}"), ("code", f"eq.{key}")]
    try:
        if not c.update_returning("cro_recommendation", filters, values):
            try:
                c.insert(
                    "cro_recommendation",
                    {**_owner_ids(store, c), "code": key, "title": key, "status": "new", **values},
                )
            except SupabaseError as e:
                if e.state != "conflict":
                    raise
                c.update("cro_recommendation", filters, values)
        owner_columns_missing = False
    except SupabaseError as e:
        if e.code not in MISSING_COLUMN_CODES:
            raise
        owner_columns_missing = True
        raise SupabaseError(
            "schema_missing",
            "Owners and due dates cannot be saved yet: run new-database-sql/main_catch_up.sql in "
            "Supabase.",
            e.status,
            e.code,
        ) from None


def _n_set_rec_status(store: str, key: str, status: str, c: SupabaseClient) -> None:
    """Update the recommendation's row, else add one (its title is the key: CRO's titles are
    worked out on every read)."""
    values = {"status": REC_STATUS_TO_NEW[status], "status_at": datetime.now(UTC).isoformat()}
    filters = [("store_id", f"eq.{_store_id(store, c)}"), ("code", f"eq.{key}")]
    if c.update_returning("cro_recommendation", filters, values):
        return
    try:
        c.insert(
            "cro_recommendation", {**_owner_ids(store, c), "code": key, "title": key, **values}
        )
    except SupabaseError as e:
        if e.state != "conflict":
            raise
        c.update("cro_recommendation", filters, values)


# ------------------------------------------------------------------ experiments (cro_experiment)
def _n_experiment_out(r: dict[str, Any], store: str, tz: ZoneInfo) -> dict[str, Any]:
    metric = str(r.get("primary_metric") or "")
    return {
        "id": r["id"],
        "store": store,
        "name": r.get("name") or str(r.get("hypothesis") or "")[:200],
        "hypothesis": r.get("hypothesis"),
        "metric": METRIC_FROM_NEW.get(metric, metric),
        "page_path": r.get("page_path"),
        "start_date": _ts_day(r.get("started_at"), tz),
        "end_date": _ts_day(r.get("ended_at"), tz),
        "owner": r.get("owner"),
        "rec_key": r.get("rec_key"),
        "created_by": None,  # a user id in the new design; Flowmerce's names are not kept there
        "created_at": r.get("created_at"),
        "updated_at": r.get("updated_at"),
    }


def _n_experiment_values(fields: dict[str, Any], tz: ZoneInfo) -> dict[str, Any]:
    """CRO's experiment fields (experiments.clean) in cro_experiment's columns. The status follows
    the end day: running without one, concluded with one."""
    out: dict[str, Any] = {
        k: fields[k] for k in ("name", "hypothesis", "page_path", "owner", "rec_key") if k in fields
    }
    if "metric" in fields:
        out["primary_metric"] = METRIC_TO_NEW.get(fields["metric"], fields["metric"])
    if "start_date" in fields:
        out["started_at"] = _day_ts(str(fields["start_date"]), tz)
    if "end_date" in fields:
        end = fields["end_date"]
        out["ended_at"] = _day_ts(str(end), tz) if end else None
        out["status"] = "concluded" if end else "running"
    return out


def _n_experiment_write[T](write: Callable[[], T], values: dict[str, Any]) -> T:
    """Run an insert or update; an 'average order value' experiment refused by the new table's
    metric list gets a message that says what to run."""
    try:
        return write()
    except SupabaseError as e:
        if e.code == "23514" and values.get("primary_metric") == "aov":
            raise SupabaseError(
                "bad_request",
                "The new database does not accept 'Average order value' experiments yet: run "
                "new-database-sql/cro_experiment_aov.sql in Supabase first.",
                e.status,
                e.code,
            ) from None
        raise


# ------------------------------------------------------------------------------------------
# product list (owner, 10 Dec 2026: pages read the database, never Shopify)
CATALOG_SECONDS = 3600  # the shared sync refreshes flowmerce.product every hour
CATALOG_REFRESH_LEFT = 1800  # read again when less is left: longer than one 15-minute job round
_catalogs: dict[str, tuple[float, dict[int, dict[str, Any]]]] = {}


def product_catalog(store: str, c: SupabaseClient | None = None) -> dict[int, dict[str, Any]]:
    """Every product's title, handle, type and lowest variant price ("from $X"), by Shopify product
    number, from flowmerce.product and flowmerce.variant (kept by the shared Shopify sync). Removed
    products and variants are left out. Kept in memory for CATALOG_SECONDS. Raises SupabaseError
    when it cannot be read (and 'not_found' on the old database, which has no product table)."""
    cached = _catalogs.get(store)
    if cached and cached[0] > time.monotonic():
        return cached[1]
    c = c or cro_client()
    if not is_new_db(c):
        raise SupabaseError("not_found", "The product list is only kept in the new database.")
    rows = _all(
        c,
        "product",
        [
            ("select", "id,external_id,title,handle,product_type,variant(price,removed_at)"),
            ("store_id", f"eq.{_store_id(store, c)}"),
            ("removed_at", "is.null"),
            ("order", "id"),
        ],
    )
    out = {pid: _catalog_entry(r) for r in rows if (pid := _gid_int(r.get("external_id")))}
    _catalogs[store] = (time.monotonic() + CATALOG_SECONDS, out)
    return out


def _catalog_entry(row: dict[str, Any]) -> dict[str, Any]:
    """One product in the shape the Products tab uses; the price is the lowest live variant's."""
    prices = [
        p
        for v in row.get("variant") or []
        if not v.get("removed_at") and (p := _price(v.get("price"))) is not None
    ]
    return {
        "title": str(row.get("title") or ""),
        "handle": row.get("handle"),
        "product_type": str(row.get("product_type") or ""),
        "price": round(min(prices), 2) if prices else None,
    }


def _price(value: Any) -> float | None:
    """A variant price, or None when it is missing or unreadable (never a made-up $0)."""
    try:
        return float(value) if value is not None else None
    except TypeError, ValueError:
        return None


def warm_catalog(store: str, c: SupabaseClient | None = None) -> bool:
    """Keep the product list fresh (called by the background job), so no page waits for it: read
    again when the kept copy has less than CATALOG_REFRESH_LEFT left. True when it was read now."""
    cached = _catalogs.get(store)
    if cached and cached[0] - time.monotonic() > CATALOG_REFRESH_LEFT:
        return False
    _catalogs.pop(store, None)
    product_catalog(store, c)
    return True

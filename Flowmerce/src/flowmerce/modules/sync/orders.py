"""The Shopify orders job: every SYNC_ORDERS_MINUTES (default 15), for Ridhi then Cotton Print Club,
copy the orders that changed since the last run into the shared database (stream `shopify.orders`,
mode `incremental`). Moved from the Firebase backend's orders.ts (owner, 14 Dec 2026).

One run for one store:
1. `job_start`: the database's lock and run log; refused while another copy runs.
2. Pages of orders changed since the cursor, minus a 10-minute overlap so nothing slips through.
3. `ingest_shopify_orders` once per page, in one transaction; the cursor moves only after the page
   is saved.
4. `job_finish` with the cursor and counts.
A run stops by itself after RUN_SECONDS and the next one carries on from the cursor. The first run
ever reads the last FIRST_RUN_DAYS days.

Errors: nothing here is shown to a person. A failed page ends the run as "failed" (or "partial"
when earlier pages were saved) in `flowmerce.sync_run`, with the message, and in the log; the next
round starts again from the last saved page. Off unless NEW_DB_FLOWMERCE_FILLS lists
"shopify.orders"; a store without the sync app's keys is skipped, and the log says which keys.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from ..shipping.config import flowmerce_fills, is_new_db, shipping_config
from ..shipping.supabase import client
from .job_runs import (
    BackgroundJob,
    Database,
    finish_job,
    iso,
    minutes_setting,
    run_status,
    seconds,
    start_job,
)
from .order_map import map_order
from .shopify_orders import OrderReader
from .shopify_store import STORES, asker, sync_app, warn_missing_keys

log = logging.getLogger(__name__)

STREAM = "shopify.orders"
MODE = "incremental"
OVERLAP = timedelta(minutes=10)
FIRST_RUN_DAYS = 3
RUN_SECONDS = 240  # per store per round, well inside the 15-minute round
DEFAULT_MINUTES = 15


@dataclass
class RunResult:
    store: str
    status: str  # ok | partial | failed | skipped
    pages: int = 0
    read: int = 0
    written: int = 0
    note: str = ""
    cursor: dict[str, Any] = field(default_factory=dict)


def run_store(
    db: Database,
    reader: OrderReader,
    store: str,
    owner: str,
    *,
    now: Callable[[], float] = time.time,
) -> RunResult:
    """One run of the orders job for one store. Never raises for a Shopify or save failure: it is
    recorded in the run log instead."""
    started = now()
    job = start_job(db, store, STREAM, MODE, owner)
    if not job.get("ok"):
        return RunResult(store, "skipped", note=str(job.get("reason") or "refused by job_start"))
    res = RunResult(store, "ok", cursor=dict(job.get("cursor") or {}))
    error, finished, after = None, False, None
    try:
        since = changed_since(res.cursor, started)  # inside: an unreadable cursor ends the run
        while now() - started < RUN_SECONDS:
            page = reader.changed_since(since, after)
            res.pages += 1
            _save_page(db, store, job["run_id"], page.orders, res)
            if not page.has_next:
                finished = True
                break
            after = page.end_cursor
    except Exception as e:  # noqa: BLE001 - background job boundary: recorded in the run log below
        error = f"{type(e).__name__}: {e}"
        log.warning("Shopify orders %s: page %d failed: %s", store, res.pages, error[:300])
    if finished and not error and not res.cursor.get("updated_at"):
        res.cursor["updated_at"] = iso(started)
    res.status = run_status(error, res.written, finished)
    res.note = error or ""
    counts = (res.read, res.written, reader.calls)
    finish_job(db, job, owner, res.status, res.cursor, counts, error)
    return res


def _save_page(
    db: Database, store: str, run_id: str, orders: list[dict[str, Any]], res: RunResult
) -> None:
    """Save one page, then move the cursor to its newest change (only after the save worked)."""
    res.read += len(orders)
    if not orders:
        return
    saved = (
        db.rpc(
            "ingest_shopify_orders",
            {"p_store": store, "p_orders": [map_order(o) for o in orders], "p_run": run_id},
        )
        or {}
    )
    res.written += int(saved.get("orders") or 0)
    newest = max(str(o.get("updatedAt") or "") for o in orders)
    if newest > str(res.cursor.get("updated_at") or ""):
        res.cursor["updated_at"] = newest


def save_one(db: Database, reader: OrderReader, store: str, order_id: str) -> int:
    """Re-reads one order and saves it the same way as a run (no run log): used when Shopify says
    an order changed. Returns the orders saved (0 when Shopify no longer has it)."""
    found = reader.one(order_id)
    if not found:
        return 0
    saved = db.rpc(
        "ingest_shopify_orders", {"p_store": store, "p_orders": [map_order(found)], "p_run": None}
    )
    return int((saved or {}).get("orders") or 0)


def changed_since(cursor: dict[str, Any], now_ts: float) -> str:
    """Where this run starts: the last saved change minus the overlap; FIRST_RUN_DAYS back the
    first time."""
    last = cursor.get("updated_at")
    if last:
        return iso(seconds(str(last)) - OVERLAP.total_seconds())
    moment = datetime.fromtimestamp(now_ts, UTC) - timedelta(days=FIRST_RUN_DAYS)
    return iso(moment.timestamp())


def run_round(db: Database | None = None) -> list[RunResult]:
    """One round: every store that has the sync app's keys, one after the other."""
    db = db or client()
    owner = f"{MODE}:flowmerce:{os.getpid()}:{int(time.time() * 1000)}"
    out = []
    for store in STORES:
        app = sync_app(store)
        if app is None:
            warn_missing_keys("Shopify orders", store)
            continue
        try:
            res = run_store(db, OrderReader(asker(app)), store, owner)
        except Exception:  # noqa: BLE001 - run log unwritable; the other store still runs
            log.exception("Shopify orders %s: the run could not be started or finished", store)
            continue
        log.info(
            "Shopify orders %s: %s, %d pages, %d read, %d saved %s",
            store,
            res.status,
            res.pages,
            res.read,
            res.written,
            res.note,
        )
        out.append(res)
    return out


# ------------------------------------------------------------------------------ the background job
def minutes() -> int:
    """SYNC_ORDERS_MINUTES; 0 or less turns the job off."""
    return minutes_setting("SYNC_ORDERS_MINUTES", DEFAULT_MINUTES)


def should_start() -> bool:
    """Only on the new database, with "shopify.orders" in NEW_DB_FLOWMERCE_FILLS and a round
    length."""
    return (
        flowmerce_fills(STREAM)
        and minutes() > 0
        and shipping_config().configured
        and is_new_db(client())
    )


_job = BackgroundJob("sync-shopify-orders", lambda: run_round(), minutes)


def start() -> bool:
    """Start the background job (one thread per process); False when it is switched off."""
    if _job.running() or not should_start():
        return False
    _job.start()
    log.info("Shopify orders: copying changed orders every %d minutes", minutes())
    return True


def stop() -> None:
    _job.stop()

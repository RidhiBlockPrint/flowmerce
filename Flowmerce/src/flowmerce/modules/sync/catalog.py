"""The Shopify catalog and refunds jobs, moved from the Firebase backend's catalog.ts (owner,
14 Dec 2026). Every SYNC_CATALOG_MINUTES (default 5) a round looks at Ridhi then Cotton Print
Club; each job decides itself whether it is due, as before:

* `shopify.catalog` (about hourly): the shop, its locations and collections; then products with
  variants, pictures, collections and stock. Once a day that is a full pass (one that runs out of
  time carries on next round) after which products the pass did not see are marked removed;
  in between only products changed since the last run. Then order lines are linked to their
  product and variant, and orders from a Meta or Google link get their attribution row.
* `shopify.refunds` (about every 25 minutes): orders with a refund or a return, oldest change
  first: refunds with their lines, and returns.

Both carry on from the cursor the Firebase backend left in `flowmerce.sync_job`. Every write goes
through the database's `cat_ingest`; `job_start`'s lock refuses a second copy.

Errors: nothing here is shown to a person. In the catalog job one part failing (say a permission
the app lacks) does not stop the others; each reason is kept. Failures end the run as "failed" (or
"partial" when something was saved) in `flowmerce.sync_run`, with the message, and in the log; the
next round tries again. Off unless NEW_DB_FLOWMERCE_FILLS lists "shopify.catalog" and/or
"shopify.refunds"; a store without the sync app's keys is skipped, and the log says which keys.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..shipping.config import flowmerce_fills, is_new_db, shipping_config
from ..shipping.supabase import client
from .catalog_map import (
    map_collection,
    map_location,
    map_product,
    map_refund_orders,
    map_shop,
)
from .job_runs import (
    ERROR_CHARS,
    BackgroundJob,
    Database,
    finish_job,
    iso,
    minutes_setting,
    run_status,
    seconds,
    start_job,
)
from .shopify_catalog import CatalogReader
from .shopify_store import STORES, asker, sync_app, warn_missing_keys

log = logging.getLogger(__name__)

CATALOG = "shopify.catalog"
REFUNDS = "shopify.refunds"
MODE = "incremental"
CATALOG_EVERY = 55 * 60
FULL_PASS_EVERY = 24 * 3600
REFUNDS_EVERY = 25 * 60
OVERLAP_SECONDS = 10 * 60
NEEDS_SECONDS = 12  # a page is not started with less time left than this
CATALOG_SECONDS = 60  # per store per round, as in Firebase; a full pass carries on next round
REFUNDS_SECONDS = 30
DEFAULT_MINUTES = 5
DEFAULT_CURRENCY = "USD"
REFUNDS_FROM_THE_START = "2020-01-01T00:00:00Z"
REFUND_FILTER = (
    "(financial_status:refunded OR financial_status:partially_refunded OR "
    "return_status:return_requested OR return_status:in_progress OR return_status:returned)"
)
PART_ERROR_CHARS = 300


@dataclass
class RunResult:
    store: str
    stream: str
    status: str  # ok | partial | failed | skipped
    written: int = 0
    note: str = ""
    cursor: dict[str, Any] = field(default_factory=dict)


@dataclass
class _Run:
    """What one run has done so far."""

    db: Database
    reader: CatalogReader
    store: str
    started: float
    budget: float
    now: Callable[[], float]
    cursor: dict[str, Any]
    written: int = 0
    errors: list[str] = field(default_factory=list)

    def time_left(self) -> float:
        return self.budget - (self.now() - self.started)

    def save(self, kind: str, rows: list[dict[str, Any]]) -> None:
        """Saves rows of one kind; an empty list is not sent."""
        if rows:
            self.written += int(self.db.rpc("cat_ingest", _ingest(self.store, kind, rows)) or 0)

    def part(self, name: str, step: Callable[[], object]) -> object:
        """Runs one part and gives back its answer; a failure is kept as a reason (the answer is
        then None) and the next part still runs."""
        try:
            return step()
        except Exception as e:  # noqa: BLE001 - kept in the run log; the other parts still run
            reason = f"{name}: {str(e)[:PART_ERROR_CHARS]}"
            log.warning("Shopify catalog %s: %s", self.store, reason)
            self.errors.append(reason)
            return None

    def error(self) -> str | None:
        return " | ".join(self.errors)[:ERROR_CHARS] if self.errors else None


def _ingest(store: str, kind: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {"p_store": store, "p_kind": kind, "p_rows": rows}


# ---------------------------------------------------------------------------- shopify.catalog
def run_catalog(
    db: Database,
    reader: CatalogReader,
    store: str,
    owner: str,
    *,
    budget: float = CATALOG_SECONDS,
    now: Callable[[], float] = time.time,
) -> RunResult:
    """One run of the catalog job for one store. Never raises for a Shopify or save failure."""
    started = now()
    job = start_job(db, store, CATALOG, MODE, owner)
    if not job.get("ok"):
        return RunResult(store, CATALOG, "skipped", note=str(job.get("reason") or "refused"))
    run = _Run(db, reader, store, started, budget, now, dict(job.get("cursor") or {}))
    if not catalog_due(run.cursor, started):
        finish_job(db, job, owner, "skipped", run.cursor, (0, 0, 0), None)
        return RunResult(store, CATALOG, "skipped", note="not due", cursor=run.cursor)

    run.part("shop", lambda: _shop(run))
    run.part(
        "locations", lambda: run.save("location", [map_location(x) for x in reader.locations()])
    )
    run.part("collections", lambda: _collections(run))
    products_read = run.part("products", lambda: _products(run)) is True
    run.part("link", lambda: _link(run))

    if "pass" not in run.cursor and (products_read or not run.errors):
        run.cursor["synced_at"] = iso(started)
    done = "pass" not in run.cursor
    status = run_status(run.error(), run.written, done)
    counts = (run.written, run.written, reader.calls)
    finish_job(db, job, owner, status, run.cursor, counts, run.error())
    return RunResult(store, CATALOG, status, run.written, run.error() or "", run.cursor)


def catalog_due(cursor: dict[str, Any], now_ts: float) -> bool:
    """Due when a full pass is unfinished, on the first run, or an hour (55 min) after the last."""
    synced = cursor.get("synced_at")
    return "pass" in cursor or not synced or now_ts - seconds(str(synced)) >= CATALOG_EVERY


def full_pass_due(cursor: dict[str, Any], now_ts: float) -> bool:
    """A full pass carries on when unfinished, and starts a day after the last one."""
    full_at = cursor.get("full_at")
    return "pass" in cursor or not full_at or now_ts - seconds(str(full_at)) >= FULL_PASS_EVERY


def _shop(run: _Run) -> None:
    shop = run.reader.shop()
    run.save("shop", [map_shop(shop)])
    run.cursor["currency"] = shop.get("currencyCode") or run.cursor.get("currency") or ""


def _collections(run: _Run) -> None:
    after: str | None = None
    while True:
        page = run.reader.collections(after)
        run.save("collection", [map_collection(c) for c in page.nodes])
        if not page.has_next:
            return
        after = page.end_cursor


def _products(run: _Run) -> bool:
    """Products, page by page; True when every page was read. A full pass remembers its place in
    the cursor so a pass that runs out of time carries on next round."""
    cursor, started_iso = run.cursor, iso(run.started)
    full = full_pass_due(cursor, run.started)
    if full and "pass" not in cursor:
        cursor["pass"] = {"after": None, "started": started_iso}
    search = None if full else changed_products_search(cursor)
    after = cursor["pass"]["after"] if full else None
    currency = str(cursor.get("currency") or DEFAULT_CURRENCY)
    while True:
        if run.time_left() < NEEDS_SECONDS:
            return False
        page = run.reader.products(search, after)
        run.save("product", [map_product(p, currency) for p in page.nodes])
        after = page.end_cursor
        if full:
            cursor["pass"]["after"] = after
        if not page.has_next:
            break
    if full:
        # Products, variants and collections the pass did not touch are marked removed.
        run.db.rpc(
            "cat_ingest", _ingest(run.store, "sweep", [{"before": cursor["pass"]["started"]}])
        )
        cursor["full_at"] = cursor.pop("pass")["started"]
    cursor["since"] = started_iso
    return True


def changed_products_search(cursor: dict[str, Any]) -> str:
    """Products changed since the last run (or the last full pass), minus the overlap."""
    since = seconds(str(cursor.get("since") or cursor["full_at"])) - OVERLAP_SECONDS
    return f"updated_at:>='{iso(since)}'"


def _link(run: _Run) -> None:
    """Order lines get their product and variant; Meta and Google orders their attribution."""
    run.db.rpc("cat_ingest", _ingest(run.store, "link", []))
    run.db.rpc("cat_ingest", _ingest(run.store, "attribution", []))


# ---------------------------------------------------------------------------- shopify.refunds
def run_refunds(
    db: Database,
    reader: CatalogReader,
    store: str,
    owner: str,
    *,
    budget: float = REFUNDS_SECONDS,
    now: Callable[[], float] = time.time,
) -> RunResult:
    """One run of the refunds job for one store. Never raises for a Shopify or save failure."""
    started = now()
    job = start_job(db, store, REFUNDS, MODE, owner)
    if not job.get("ok"):
        return RunResult(store, REFUNDS, "skipped", note=str(job.get("reason") or "refused"))
    run = _Run(db, reader, store, started, budget, now, dict(job.get("cursor") or {}))
    if not refunds_due(run.cursor, started):
        finish_job(db, job, owner, "skipped", run.cursor, (0, 0, 0), None)
        return RunResult(store, REFUNDS, "skipped", note="not due", cursor=run.cursor)
    done, error = False, None
    try:
        done = _refund_pages(run)
    except Exception as e:  # noqa: BLE001 - background job boundary: recorded in the run log below
        error = str(e)[:ERROR_CHARS]
        log.warning("Shopify refunds %s failed: %s", store, error[:300])
    if not error:
        if done:
            run.cursor["caught_up_at"] = iso(started)
        else:
            run.cursor.pop("caught_up_at", None)
    status = run_status(error, run.written, done)
    finish_job(db, job, owner, status, run.cursor, (run.written, run.written, reader.calls), error)
    return RunResult(store, REFUNDS, status, run.written, error or "", run.cursor)


def refunds_due(cursor: dict[str, Any], now_ts: float) -> bool:
    """Due unless the last run read everything less than 25 minutes ago."""
    caught_up = cursor.get("caught_up_at")
    return not caught_up or now_ts - seconds(str(caught_up)) >= REFUNDS_EVERY


def refunds_search(cursor: dict[str, Any]) -> str:
    """Orders with a refund or return changed since the cursor minus the overlap; all of them the
    first time."""
    last = cursor.get("updated_at")
    since = iso(seconds(str(last)) - OVERLAP_SECONDS) if last else REFUNDS_FROM_THE_START
    return f"updated_at:>='{since}' AND {REFUND_FILTER}"


def _refund_pages(run: _Run) -> bool:
    """Pages of refunded or returned orders; True when every page was read. The cursor moves to
    the newest change after each saved page."""
    search, after = refunds_search(run.cursor), None
    while run.time_left() >= NEEDS_SECONDS:
        page = run.reader.refunded_orders(search, after)
        refunds, returns = map_refund_orders(page.nodes)
        run.save("refund", refunds)
        run.save("return", returns)
        if page.nodes and page.nodes[-1].get("updatedAt"):
            run.cursor["updated_at"] = page.nodes[-1]["updatedAt"]
        if not page.has_next:
            return True
        after = page.end_cursor
    return False


# ---------------------------------------------------------------------------- one round
def run_round(db: Database | None = None) -> list[RunResult]:
    """One round: for each store with the sync app's keys, the catalog then the refunds job,
    each only when switched on."""
    streams = [s for s in (CATALOG, REFUNDS) if flowmerce_fills(s)]
    if not streams:
        return []
    db = db or client()
    owner = f"catalog:flowmerce:{os.getpid()}:{int(time.time() * 1000)}"
    out = []
    for store in STORES:
        app = sync_app(store)
        if app is None:
            warn_missing_keys("Shopify catalog/refunds", store)
            continue
        for stream in streams:
            out.extend(_one(stream, db, CatalogReader(asker(app)), store, owner))
    return out


def _one(
    stream: str, db: Database, reader: CatalogReader, store: str, owner: str
) -> list[RunResult]:
    """One job for one store; a run log that can't be written is logged and the round goes on."""
    try:
        res = JOBS[stream](db, reader, store, owner)
    except Exception:  # noqa: BLE001 - run log unwritable; the other jobs still run
        log.exception("%s %s: the run could not be started or finished", stream, store)
        return []
    if res.status != "skipped":
        log.info("%s %s: %s, %d saved %s", stream, store, res.status, res.written, res.note)
    return [res]


JOBS: dict[str, Callable[..., RunResult]] = {CATALOG: run_catalog, REFUNDS: run_refunds}


# ---------------------------------------------------------------------------- the background job
def minutes() -> int:
    """SYNC_CATALOG_MINUTES; 0 or less turns both jobs off."""
    return minutes_setting("SYNC_CATALOG_MINUTES", DEFAULT_MINUTES)


def should_start() -> bool:
    """Only on the new database, with "shopify.catalog" or "shopify.refunds" in
    NEW_DB_FLOWMERCE_FILLS and a round length."""
    return (
        (flowmerce_fills(CATALOG) or flowmerce_fills(REFUNDS))
        and minutes() > 0
        and shipping_config().configured
        and is_new_db(client())
    )


_job = BackgroundJob("sync-shopify-catalog", lambda: run_round(), minutes)


def start() -> bool:
    """Start the background job (one thread per process); False when it is switched off."""
    if _job.running() or not should_start():
        return False
    _job.start()
    log.info("Shopify catalog/refunds: checking every %d minutes", minutes())
    return True


def stop() -> None:
    _job.stop()

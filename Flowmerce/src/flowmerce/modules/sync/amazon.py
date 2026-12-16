"""The Amazon MCF and FBA stock jobs, moved from the Firebase backend's mcf.ts and fba.ts (owner,
14 Dec 2026). Every SYNC_AMAZON_MINUTES (default 5) a round looks at Ridhi then Cotton Print Club:

* `amazon.mcf` (every round): MCF orders Amazon changed since the cursor (10-minute overlap; the
  first run ever reads from 1 Jun 2026), then the items and parcels of orders with no detail yet
  or changed since, then the tracking of parcels not delivered yet. The database keeps the to-do
  lists (`mcf_need_detail`, `mcf_need_tracking`), so a run that stops on its time limit carries on
  where it was. Detail and tracking share the time left, so delivery news never waits for every
  order's detail.
* `amazon.fba` (every 6 hours): stock per seller SKU, all pages, into `fba_stock`.

Fixed on the way (found 14 Dec 2026): the Firebase FBA job asked for the stock details on the
first page only, so every later page was saved as 0 units (Ridhi showed 2 units at Amazon while
Shopify's Amazon location showed about 28,000), and its 40-second limit was too short for
Ridhi's ~60 pages, so it never finished and read everything again every 5 minutes (about 768,000
rows a day). Now every page asks for the details and the job has FBA_SECONDS to finish.

Both carry on from the cursor the Firebase backend left in `flowmerce.sync_job`; `job_start`'s
lock refuses a second copy.

Errors: nothing here is shown to a person. A failure ends the run as "failed" (or "partial" when
something was saved) in `flowmerce.sync_run`, with Amazon's reason, and in the log; the next
round tries again. Off unless NEW_DB_FLOWMERCE_FILLS lists "amazon.mcf" and/or "amazon.fba"; a
store without its Amazon keys is skipped, and the log says which keys.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import quote

import httpx

from ..shipping.config import flowmerce_fills, is_new_db, shipping_config
from ..shipping.supabase import client
from .amazon_map import (
    checked_without_tracking,
    map_detail,
    map_headers,
    map_stock_page,
    map_tracking,
)
from .amazon_sp import AmazonError, SellingPartner, amazon_login, warn_missing_amazon_keys
from .catalog import RunResult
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
from .shopify_store import STORES

log = logging.getLogger(__name__)

MCF = "amazon.mcf"
FBA = "amazon.fba"
MODE = "incremental"
MARKETPLACE = "ATVPDKIKX0DER"  # amazon.com
OUTBOUND = "/fba/outbound/2020-07-01"
STOCK = "/fba/inventory/v1/summaries"
MCF_FROM = "2026-06-01T00:00:00.000Z"
OVERLAP_SECONDS = 10 * 60
MCF_SECONDS = 60  # per store per round
LIST_SHARE = 0.7  # the order list stops while 30% of the time is left, for detail and tracking
FINISH_SPARE_SECONDS = 6  # left to save and close the run
QUEUE_SIZE = 20
SAVE_EVERY = 10
FBA_EVERY = 6 * 3600
FBA_SECONDS = 180  # Ridhi has about 60 pages; at ~2 calls a second that is well inside
FBA_NEEDS_SECONDS = 8  # a page is not started with less time left than this
FBA_PAGE_LIMIT = 200  # safety: 10,000 SKUs
DEFAULT_MINUTES = 5


class Amazon(Protocol):
    calls: int

    def get(self, what: str, path: str, query: dict[str, str] | None = None) -> dict[str, Any]: ...


# ---------------------------------------------------------------------------- amazon.fba
def run_fba(
    db: Database,
    amazon: Amazon,
    store: str,
    owner: str,
    *,
    budget: float = FBA_SECONDS,
    now: Callable[[], float] = time.time,
) -> RunResult:
    """One run of the FBA stock job for one store. Never raises for an Amazon or save failure."""
    started = now()
    job = start_job(db, store, FBA, MODE, owner)
    if not job.get("ok"):
        return RunResult(store, FBA, "skipped", note=str(job.get("reason") or "refused"))
    cursor = dict(job.get("cursor") or {})
    if not fba_due(cursor, started):
        finish_job(db, job, owner, "skipped", cursor, (0, 0, 0), None)
        return RunResult(store, FBA, "skipped", note="not due", cursor=cursor)
    written, done, error = 0, False, None
    try:
        for rows in _stock_pages(amazon, lambda: budget - (now() - started)):
            written += int(db.rpc("cat_ingest", fba_rows(store, rows)) or 0)
        done = True
    except _OutOfTimeError:
        pass
    except Exception as e:  # noqa: BLE001 - background job boundary: recorded in the run log below
        error = str(e)[:ERROR_CHARS]
        log.warning("Amazon FBA %s failed: %s", store, error[:300])
    if done:
        cursor["at"] = iso(started)
    status = run_status(error, written, done)
    finish_job(db, job, owner, status, cursor, (written, written, amazon.calls), error)
    return RunResult(store, FBA, status, written, error or "", cursor)


def fba_due(cursor: dict[str, Any], now_ts: float) -> bool:
    """Due six hours after the last complete read, and until one completes."""
    at = cursor.get("at")
    return not at or now_ts - seconds(str(at)) >= FBA_EVERY


def fba_rows(store: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {"p_store": store, "p_kind": "fba", "p_rows": rows}


class _OutOfTimeError(Exception):
    """The run's time ran out before the last page."""


def _stock_pages(amazon: Amazon, time_left: Callable[[], float]) -> Iterator[list[dict[str, Any]]]:
    """Every page of stock rows. Each page asks for the details: without them Amazon sends no
    quantities (the Firebase job's 0 units). Raises _OutOfTimeError when time runs out first."""
    token: str | None = None
    for _ in range(FBA_PAGE_LIMIT):
        if time_left() < FBA_NEEDS_SECONDS:
            raise _OutOfTimeError
        answer = amazon.get("Amazon FBA stock", STOCK, stock_query(token))
        rows = map_stock_page((answer.get("payload") or {}).get("inventorySummaries") or [])
        if rows:
            yield rows
        token = (answer.get("pagination") or {}).get("nextToken")
        if not token:
            return
    raise _OutOfTimeError


def stock_query(token: str | None) -> dict[str, str]:
    """The same question on every page, with the page's token after the first."""
    query = {
        "details": "true",
        "granularityType": "Marketplace",
        "granularityId": MARKETPLACE,
        "marketplaceIds": MARKETPLACE,
    }
    return {**query, "nextToken": token} if token else query


# ---------------------------------------------------------------------------- amazon.mcf
@dataclass
class _Mcf:
    """What one MCF run has done so far."""

    db: Database
    amazon: Amazon
    store: str
    run_id: str
    now: Callable[[], float]
    listed: int = 0
    detailed: int = 0
    tracked: int = 0
    empty: set[str] = field(default_factory=set)  # "detail", "track": nothing left to do

    def save_orders(self, rows: list[dict[str, Any]]) -> None:
        if rows:
            self.db.rpc("mcf_ingest", {"p_store": self.store, "p_rows": rows, "p_run": self.run_id})

    def written(self) -> int:
        return self.listed + self.detailed + self.tracked


def run_mcf(
    db: Database,
    amazon: Amazon,
    store: str,
    owner: str,
    *,
    budget: float = MCF_SECONDS,
    now: Callable[[], float] = time.time,
) -> RunResult:
    """One run of the MCF job for one store. Never raises for an Amazon or save failure."""
    started = now()
    job = start_job(db, store, MCF, MODE, owner)
    if not job.get("ok"):
        return RunResult(store, MCF, "skipped", note=str(job.get("reason") or "refused"))
    cursor = dict(job.get("cursor") or {})
    run = _Mcf(db, amazon, store, str(job.get("run_id")), now)
    listed_all, error = False, None
    try:
        listed_all = _list(run, cursor, started + budget * LIST_SHARE)
        _detail_and_track(run, started + budget - FINISH_SPARE_SECONDS)
    except Exception as e:  # noqa: BLE001 - background job boundary: recorded in the run log below
        error = str(e)[:ERROR_CHARS]
        log.warning("Amazon MCF %s failed: %s", store, error[:300])
    if listed_all:
        cursor["updated_at"] = iso(started)
    finished = listed_all and run.empty == {"detail", "track"}
    status = run_status(error, run.written(), finished)
    counts = (run.written(), run.written(), amazon.calls)
    finish_job(db, job, owner, status, cursor, counts, error)
    note = f"listed {run.listed}, detail {run.detailed}, tracking {run.tracked} {error or ''}"
    return RunResult(store, MCF, status, run.written(), note.strip(), cursor)


def list_since(cursor: dict[str, Any]) -> str:
    """Orders changed since the cursor minus the overlap; from 1 Jun 2026 the first time."""
    last = cursor.get("updated_at")
    return iso(seconds(str(last)) - OVERLAP_SECONDS) if last else MCF_FROM


def _list(run: _Mcf, cursor: dict[str, Any], until: float) -> bool:
    """Saves the changed orders' headers page by page; True when the whole list was read (only
    then does the cursor move, so a half-read list is read again)."""
    query: dict[str, str] = {"queryStartDate": list_since(cursor)}
    while run.now() < until:
        answer = run.amazon.get("Amazon MCF list", f"{OUTBOUND}/fulfillmentOrders", query)
        payload = answer.get("payload") or {}
        rows = map_headers(payload.get("fulfillmentOrders") or [])
        run.save_orders(rows)
        run.listed += len(rows)
        token = payload.get("nextToken")
        if not token:
            return True
        query = {"nextToken": str(token)}
    return False


def _detail_and_track(run: _Mcf, stop_at: float) -> None:
    """Detail for half the time left, tracking for the rest; time one leaves unused goes to the
    other."""
    middle = run.now() + max(0.0, stop_at - run.now()) / 2
    _detail(run, middle)
    _track(run, stop_at)
    if "track" in run.empty and "detail" not in run.empty:
        _detail(run, stop_at)
    if "detail" in run.empty and "track" not in run.empty:
        _track(run, stop_at)


def _detail(run: _Mcf, until: float) -> None:
    """Items and parcels of orders the database lists as needing them, newest first."""
    while run.now() < until:
        ids = run.db.rpc("mcf_need_detail", {"p_store": run.store, "p_limit": QUEUE_SIZE}) or []
        if not ids:
            run.empty.add("detail")
            return
        pending: list[dict[str, Any]] = []
        missing: list[str] = []
        for order_id in ids:
            if run.now() >= until:
                break
            detail = _order_detail(run, str(order_id))
            if detail is None:
                missing.append(str(order_id))
                continue
            pending.append(detail)
            run.detailed += 1
            if len(pending) >= SAVE_EVERY:
                run.save_orders(pending)
                pending = []
        run.save_orders(pending)
        if missing:
            run.db.rpc("mcf_mark_detail", {"p_store": run.store, "p_ids": missing})


def _order_detail(run: _Mcf, order_id: str) -> dict[str, Any] | None:
    """One order's detail; None when Amazon has nothing for it."""
    try:
        path = f"{OUTBOUND}/fulfillmentOrders/{quote(order_id, safe='')}"
        answer = run.amazon.get("Amazon MCF order", path)
    except AmazonError as e:
        if e.gone():
            return None
        # Amazon's own message is left out: an MCF order id can be a customer's name.
        raise AmazonError("Amazon MCF order", e.status, "refused") from None
    return map_detail(answer.get("payload") or {}, order_id)


def _track(run: _Mcf, until: float) -> None:
    """Tracking of parcels not delivered yet that were never checked or not for a while."""
    while run.now() < until:
        work = run.db.rpc("mcf_need_tracking", {"p_store": run.store, "p_limit": QUEUE_SIZE})
        if not work:
            run.empty.add("track")
            return
        rows = []
        for parcel in work:
            if run.now() >= until:
                break
            rows.append(_parcel_tracking(run, str(parcel["o"]), int(parcel["n"])))
        if rows:
            run.db.rpc("mcf_package_update", {"p_store": run.store, "p_rows": rows})


def _parcel_tracking(run: _Mcf, order_id: str, package_number: int) -> dict[str, Any]:
    """One parcel's update; Amazon having nothing marks it checked."""
    try:
        answer = run.amazon.get(
            "Amazon MCF tracking", f"{OUTBOUND}/tracking", {"packageNumber": str(package_number)}
        )
    except AmazonError as e:
        if e.gone():
            return checked_without_tracking(order_id, package_number)
        raise
    run.tracked += 1
    return map_tracking(order_id, package_number, answer.get("payload") or {})


# ---------------------------------------------------------------------------- one round
def run_round(
    db: Database | None = None,
    amazon_for: Callable[[str], Amazon | None] | None = None,
) -> list[RunResult]:
    """One round: for each store with Amazon keys, MCF then FBA, each only when switched on."""
    streams = [s for s in (MCF, FBA) if flowmerce_fills(s)]
    if not streams:
        return []
    db = db or client()
    with httpx.Client() as http:  # one connection pool per round, closed after it
        ask = amazon_for or (lambda store: store_amazon(store, http))
        return _round(db, streams, ask)


def _round(
    db: Database, streams: list[str], amazon_for: Callable[[str], Amazon | None]
) -> list[RunResult]:
    owner = f"amazon:flowmerce:{os.getpid()}:{int(time.time() * 1000)}"
    out = []
    for store in STORES:
        for stream in streams:
            amazon = amazon_for(store)
            if amazon is None:
                warn_missing_amazon_keys("Amazon MCF/FBA", store)
                break
            out.extend(_one(stream, db, amazon, store, owner))
    return out


def store_amazon(store: str, http: httpx.Client) -> Amazon | None:
    """The store's Amazon with its own call count; None without its keys."""
    login = amazon_login(store)
    return SellingPartner(login, http) if login else None


def _one(stream: str, db: Database, amazon: Amazon, store: str, owner: str) -> list[RunResult]:
    """One job for one store; a run log that can't be written is logged and the round goes on."""
    try:
        res = JOBS[stream](db, amazon, store, owner)
    except Exception:  # noqa: BLE001 - run log unwritable; the other jobs still run
        log.exception("%s %s: the run could not be started or finished", stream, store)
        return []
    if res.status != "skipped":
        log.info("%s %s: %s, %d saved %s", stream, store, res.status, res.written, res.note)
    return [res]


JOBS: dict[str, Callable[..., RunResult]] = {MCF: run_mcf, FBA: run_fba}


# ---------------------------------------------------------------------------- the background job
def minutes() -> int:
    """SYNC_AMAZON_MINUTES; 0 or less turns both jobs off."""
    return minutes_setting("SYNC_AMAZON_MINUTES", DEFAULT_MINUTES)


def should_start() -> bool:
    """Only on the new database, with "amazon.mcf" or "amazon.fba" in NEW_DB_FLOWMERCE_FILLS and
    a round length."""
    return (
        (flowmerce_fills(MCF) or flowmerce_fills(FBA))
        and minutes() > 0
        and shipping_config().configured
        and is_new_db(client())
    )


_job = BackgroundJob("sync-amazon", lambda: run_round(), minutes)


def start() -> bool:
    """Start the background job (one thread per process); False when it is switched off."""
    if _job.running() or not should_start():
        return False
    _job.start()
    log.info("Amazon MCF/FBA: checking every %d minutes", minutes())
    return True


def stop() -> None:
    _job.stop()

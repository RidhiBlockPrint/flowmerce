"""The Shopify analytics job, moved from the Firebase backend's analytics.ts (owner, 14-15 Dec
2026): Shopify's own reports (ShopifyQL, the language behind Shopify Analytics) into the `sq_*`
tables, so Flowmerce pages read the database instead of asking Shopify on every view.

Every SYNC_ANALYTICS_MINUTES (default 5) a round looks at Ridhi then Cotton Print Club. Per table,
in the order of `REPORTS`, until the store's ANALYTICS_SECONDS are used:

1. History: 13 months back, in chunks, oldest first, up to 4 days ago. Those days are final and
   never read again; the cursor keeps how far each table got, so a run that stops on time carries
   on next round. It carries on from the cursor the Firebase backend left (all tables were done
   up to 10 Dec 2026).
2. Refresh: the last 3 days and today are read again once the last refresh is 5.5 hours old.
   Site search keeps its last 14 days open, as Shopify fills that report in late (15 Dec 2026).

Errors: nothing here is shown to a person. Each table fails on its own and Shopify's reason is kept
in the cursor; a failed table is tried again after 24 hours (20 minutes when Shopify only said slow
down), so a report the store lacks is not asked every 5 minutes. A failing required table makes the
run "failed" (or "partial" when something was saved) in `flowmerce.sync_run`, with the reason, and
in the log; optional tables only keep their reason. Off unless NEW_DB_FLOWMERCE_FILLS lists
"shopify.analytics"; a store without the sync app's keys is skipped and the log names the keys.

READS ONLY from Shopify; every write goes through the database's `sq_ingest`. No customer data.
"""

from __future__ import annotations

import dataclasses
import logging
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from ..cro.shopify import shopifyql
from ..shipping.config import flowmerce_fills, is_new_db, shipping_config
from ..shipping.supabase import client
from .analytics_map import (
    FINAL_AFTER_DAYS,
    REPORTS,
    ROW_LIMIT,
    Ctx,
    Report,
    Row,
    add_days,
    add_landing_sales,
    dedupe,
    human_check_question,
    landing_sales_question,
    whole,
)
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
from .shopify_store import STORES, ShopifyReader, asker, sync_app, warn_missing_keys

log = logging.getLogger(__name__)

STREAM = "shopify.analytics"
MODE = "incremental"
HISTORY_DAYS = 396  # about 13 months
REFRESH_EVERY = 5.5 * 3600
RETRY_FAILED = 24 * 3600
RETRY_SLOWED = 20 * 60  # Shopify only said slow down: not a broken question, try again soon
# Per store per round. Firebase gave each store a share of what was left of 300 s after its other
# feeds (120 s was its unused default); a fixed time keeps runs alike.
ANALYTICS_SECONDS = 120
NEEDS_SECONDS = 8  # a question is not started with less time left than this
DEFAULT_MINUTES = 5
DEFAULT_CURRENCY = "USD"
HUMAN_SPELLINGS = ("human", "Human")
SLOWED = re.compile(r"throttled|slow down", re.I)
TABLE_ERROR_CHARS = 400
SHOP_CURRENCY_QUERY = "{ shop { currencyCode } }"


class TooManyRowsError(RuntimeError):
    """A ShopifyQL answer was cut at ROW_LIMIT, so some rows would be missing."""


@dataclass
class AnalyticsResult:
    store: str
    status: str  # ok, partial, failed or skipped
    written: int = 0
    calls: int = 0
    tables: dict[str, int] = field(default_factory=dict)  # rows saved per table this run
    error: str | None = None


class ReportReader:
    """Asks one store's Shopify for reports through the sync app's shared waits and retries."""

    def __init__(self, reader: ShopifyReader) -> None:
        self._reader = reader

    @property
    def calls(self) -> int:
        return self._reader.calls

    def rows(self, question: str) -> list[Row]:
        """One ShopifyQL answer as rows keyed by column name; Shopify's reason when refused."""
        return shopifyql(lambda q, v: self._reader.data(q, v or {}), question)

    def currency(self) -> str:
        shop = self._reader.data(SHOP_CURRENCY_QUERY, {}).get("shop") or {}
        return str(shop.get("currencyCode") or DEFAULT_CURRENCY)

    def human_spelling(self, today: str) -> str | None:
        """How this shop spells a human visit: the spelling that returns sessions last week."""
        for spelling in HUMAN_SPELLINGS:
            found = self.rows(human_check_question(spelling, add_days(today, -7), today))
            if any((whole(r.get("sessions")) or 0) > 0 for r in found):
                return spelling
        return None


# ---------------------------------------------------------------------------- one store
@dataclass
class _Run:
    """One store's run: what it may still spend and what it has saved."""

    db: Database
    shop: ReportReader
    store: str
    started: float
    clock: Callable[[], float]
    today: str
    ctx: Ctx
    tables: dict[str, dict[str, Any]]
    result: AnalyticsResult
    out_of_time: bool = False

    def time_left(self) -> float:
        return ANALYTICS_SECONDS - (self.clock() - self.started)


def run_store(
    db: Database,
    shop: ReportReader,
    store: str,
    owner: str,
    *,
    clock: Callable[[], float] = time.time,
) -> AnalyticsResult:
    """One run for one store: history then refresh for every table, until its time is used.

    Steps: take the job's lock (a second copy is refused), read the shop's currency and the way it
    spells a human visit (both kept in the cursor), fill each table, then close the run with its
    status and the cursor."""
    job = start_job(db, store, STREAM, MODE, owner)
    if not job.get("ok"):
        return AnalyticsResult(store, "skipped", error=str(job.get("reason") or ""))
    started = clock()
    cursor: dict[str, Any] = dict(job.get("cursor") or {})
    tables = saved_tables(cursor)
    today = datetime.fromtimestamp(started, UTC).date().isoformat()  # UTC, as in Firebase
    run = _Run(
        db,
        shop,
        store,
        started,
        clock,
        today,
        Ctx(DEFAULT_CURRENCY, add_days(today, 1 - FINAL_AFTER_DAYS), cursor.get("human") or ""),
        tables,
        AnalyticsResult(store, "ok"),
    )
    errors: list[str] = []
    try:
        cursor["currency"] = cursor.get("currency") or shop.currency()
        run.ctx = Ctx(cursor["currency"], run.ctx.final_before, run.ctx.human)
        for report in REPORTS:
            problem = _fill(run, report, cursor)
            if problem and report.required:
                errors.append(f"{report.table}: {problem}")
    except Exception as e:  # noqa: BLE001 - kept as the run's reason, the lock is still released
        errors.append(str(e)[:TABLE_ERROR_CHARS])
    cursor["tables"] = tables
    res = run.result
    res.calls = shop.calls
    res.error = " | ".join(errors) or None
    res.status = run_status(res.error, res.written, not run.out_of_time)
    finish_job(db, job, owner, res.status, cursor, (res.written, res.written, res.calls), res.error)
    return res


def _fill(run: _Run, report: Report, cursor: dict[str, Any]) -> str | None:
    """Brings one table up to date; returns the reason it failed (now or still waiting to retry)."""
    if run.time_left() < NEEDS_SECONDS:
        run.out_of_time = True
        return None
    state = run.tables.setdefault(report.table, {})
    if waiting_to_retry(state, run.clock()):
        return str(state.get("error") or "")
    try:
        if report.humans_only and not run.ctx.human:
            _learn_human_spelling(run, cursor)
        if not _history(run, report, state) or not _refresh(run, report, state):
            run.out_of_time = True
            return None
    except Exception as e:  # noqa: BLE001 - one table failing never stops the others
        reason = str(e)[:TABLE_ERROR_CHARS]
        state.update(failed_at=iso(run.clock()), error=reason)
        log.warning("Shopify analytics %s %s: %s", run.store, report.table, reason)
        return reason
    state.pop("failed_at", None)
    state.pop("error", None)
    return None


def waiting_to_retry(state: dict[str, Any], now: float) -> bool:
    """A table that failed waits 24 hours (20 minutes after a slow-down) before it is asked
    again."""
    if not state.get("failed_at"):
        return False
    wait = RETRY_SLOWED if SLOWED.search(str(state.get("error") or "")) else RETRY_FAILED
    return now - seconds(state["failed_at"]) < wait


def _learn_human_spelling(run: _Run, cursor: dict[str, Any]) -> None:
    """When no spelling returns sessions, the documented one is used and nothing is kept."""
    spelling = run.shop.human_spelling(run.today)
    if spelling:
        cursor["human"] = spelling
    run.ctx = Ctx(run.ctx.currency, run.ctx.final_before, spelling or HUMAN_SPELLINGS[0])


def _history(run: _Run, report: Report, state: dict[str, Any]) -> bool:
    """Final days, oldest first, in chunks; False when time ran out before the end."""
    last_final = add_days(run.today, -report.final_after_days)
    since = add_days(state["done"], 1) if state.get("done") else add_days(run.today, -HISTORY_DAYS)
    while since <= last_final:
        if run.time_left() <= NEEDS_SECONDS:
            return False
        until = min(add_days(since, report.chunk_days - 1), last_final)
        _save(run, report, _complete(_ask(run, report, since, until), since, until), since, until)
        state["done"] = until
        since = add_days(until, 1)
    return True


def _refresh(run: _Run, report: Report, state: dict[str, Any]) -> bool:
    """The days that are not final yet, again once the last refresh is 5.5 hours old; False when
    there was no time for it."""
    if state.get("refreshed_at") and run.clock() - seconds(state["refreshed_at"]) < REFRESH_EVERY:
        return True
    if run.time_left() <= NEEDS_SECONDS:
        return False
    since = add_days(run.today, 1 - report.final_after_days)
    # Firebase's 4 open days are not checked against the row limit: they stay far below it (Ridhi's
    # landing pages: 989 rows for 8-9 Dec 2026), and a failed table would stop refreshing for a day.
    # Its landing-page sales answer is still checked, as there. A report kept open longer (site
    # search, 14 days, about 4,700 rows at early-December's busiest) is checked, so a cut answer
    # is never saved as whole.
    found = _ask(run, report, since, run.today)
    if report.final_after_days > FINAL_AFTER_DAYS:
        found = _complete(found, since, run.today)
    _save(run, report, found, since, run.today)
    state["refreshed_at"] = iso(run.clock())
    return True


def _ask(run: _Run, report: Report, since: str, until: str) -> list[Row]:
    return run.shop.rows(report.question(since, until, run.ctx))


def _save(run: _Run, report: Report, found: list[Row], since: str, until: str) -> None:
    """Shapes one span's answer, adds page sales where needed, and saves it with `sq_ingest`."""
    ctx = dataclasses.replace(
        run.ctx, final_before=add_days(run.today, 1 - report.final_after_days)
    )
    rows = dedupe([r for r in (report.row(x, ctx) for x in found) if r], report.key)
    if rows and report.landing_sales:
        sales = _complete(run.shop.rows(landing_sales_question(since, until)), since, until)
        rows = add_landing_sales(rows, sales)
    if not rows:
        return
    run.db.rpc("sq_ingest", {"p_store": run.store, "p_table": report.table, "p_rows": rows})
    run.result.written += len(rows)
    run.result.tables[report.table] = run.result.tables.get(report.table, 0) + len(rows)


def _complete(rows: list[Row], since: str, until: str) -> list[Row]:
    """An answer cut at the row limit would save a part as if it were the whole."""
    if len(rows) >= ROW_LIMIT:
        raise TooManyRowsError(
            f"more than {ROW_LIMIT} rows in {since}..{until}: make the chunk smaller"
        )
    return rows


def saved_tables(cursor: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Each table's saved progress, copied; an entry that is not an object starts again (a damaged
    cursor must not stop the run before its lock is released)."""
    found = cursor.get("tables")
    if not isinstance(found, dict):
        return {}
    return {k: dict(v) for k, v in found.items() if isinstance(v, dict)}


# ---------------------------------------------------------------------------- one round
def run_round(db: Database | None = None) -> list[AnalyticsResult]:
    """One round: each store with the sync app's keys; one store failing never stops the
    other."""
    db = db or client()
    owner = f"analytics:flowmerce:{os.getpid()}:{int(time.time() * 1000)}"
    out = []
    for store in STORES:
        app = sync_app(store)
        if app is None:
            warn_missing_keys("Shopify analytics", store)
            continue
        try:
            res = run_store(db, ReportReader(ShopifyReader(asker(app))), store, owner)
        except Exception:  # noqa: BLE001 - run log unwritable; the next store still runs
            log.exception("Shopify analytics %s: the run could not be started or finished", store)
            continue
        if res.status != "skipped":
            log.info("Shopify analytics %s: %s, %d rows saved", store, res.status, res.written)
        out.append(res)
    return out


# ---------------------------------------------------------------------------- the background job
def minutes() -> int:
    """SYNC_ANALYTICS_MINUTES; 0 or less turns the job off."""
    return minutes_setting("SYNC_ANALYTICS_MINUTES", DEFAULT_MINUTES)


def should_start() -> bool:
    """Only on the new database, with "shopify.analytics" in NEW_DB_FLOWMERCE_FILLS and a round
    length."""
    return (
        flowmerce_fills(STREAM)
        and minutes() > 0
        and shipping_config().configured
        and is_new_db(client())
    )


_job = BackgroundJob("sync-shopify-analytics", lambda: run_round(), minutes)


def start() -> bool:
    """Start the background job (one thread per process); False when it is switched off."""
    if _job.running() or not should_start():
        return False
    _job.start()
    log.info("Shopify analytics: checking every %d minutes", minutes())
    return True


def stop() -> None:
    _job.stop()

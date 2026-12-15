"""What every sync job shares: the database's run log and lock (`job_start` / `job_finish`), the
run's final status, Shopify-style moments, and the background thread that repeats a round.

`job_start` refuses while another copy of the same job holds the lock, so two copies never save
the same rows at once; `job_finish` releases it and writes the cursor, the counts and any error to
`flowmerce.sync_run`.
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol

log = logging.getLogger(__name__)

START_DELAY_SECONDS = 60  # let the server finish starting first
ERROR_CHARS = 1500


class Database(Protocol):
    def rpc(self, fn: str, args: dict[str, Any]) -> Any: ...


def start_job(db: Database, store: str, stream: str, mode: str, owner: str) -> dict[str, Any]:
    """Takes the job's lock and opens its run; the answer has ok, job_id, run_id and cursor, or
    ok false with the reason."""
    job = db.rpc(
        "job_start",
        {
            "p_store": store,
            "p_stream": stream,
            "p_mode": mode,
            "p_owner": owner,
            "p_trigger": "schedule",
        },
    )
    return dict(job or {})


def finish_job(
    db: Database,
    job: dict[str, Any],
    owner: str,
    status: str,
    cursor: dict[str, Any],
    counts: tuple[int, int, int],
    error: str | None,
) -> None:
    """Closes the run with its status, cursor and counts (rows read, rows written, Shopify calls),
    and releases the lock."""
    read, written, calls = counts
    db.rpc(
        "job_finish",
        {
            "p_job": job["job_id"],
            "p_run": job["run_id"],
            "p_owner": owner,
            "p_status": status,
            "p_cursor": cursor,
            "p_rows_read": read,
            "p_rows_written": written,
            "p_api_calls": calls,
            "p_error": error[:ERROR_CHARS] if error else None,
        },
    )


def run_status(error: str | None, written: int, finished: bool) -> str:
    """ok: everything read; partial: stopped on time, or failed after saving something;
    failed: nothing saved."""
    if error:
        return "partial" if written else "failed"
    return "ok" if finished else "partial"


def iso(ts: float) -> str:
    """A moment as Shopify's search wants it: UTC with milliseconds (2026-12-14T05:43:00.000Z)."""
    return datetime.fromtimestamp(ts, UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def seconds(moment: str) -> float:
    """A stored moment (2026-12-14T05:43:00Z, with or without milliseconds) as a timestamp."""
    return datetime.fromisoformat(moment.replace("Z", "+00:00")).timestamp()


def minutes_setting(name: str, default: int) -> int:
    """A round length in minutes from the environment; 0 or less turns the job off."""
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        log.warning("%s is not a number; using %d", name, default)
        return default


class BackgroundJob:
    """Repeats one round in its own thread until stopped. One per job, one thread per process."""

    def __init__(
        self, name: str, round_once: Callable[[], object], every_minutes: Callable[[], int]
    ):
        self.name = name
        self._round = round_once
        self._minutes = every_minutes
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Starts the thread unless it already runs; the caller has checked the switch."""
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name=self.name, daemon=True)
        self._thread.start()

    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        if self._stop.wait(START_DELAY_SECONDS):
            return
        while not self._stop.is_set():
            try:
                self._round()
            except Exception:  # never let the thread die
                log.exception("%s: round crashed", self.name)
            if self._stop.wait(self._minutes() * 60):
                return

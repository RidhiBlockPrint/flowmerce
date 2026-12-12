"""Reads and writes of the team task tables (new-database-sql/team_tasks.sql): flowmerce.team_task,
team_task_history and team_person. Only the new database has them; on any other database every
function raises SupabaseError('schema_missing'), and the Action plan works as before.

Safe to repeat (owner rule, 7 Dec 2026), with this computer and the Droplet both writing:
  * one task per card (primary key store + module + card key): Assign adds the row, or, when it is
    already there, changes only its role, person and due date (the copy of the card is kept);
  * Done is one step that only succeeds while the task is not Done yet (`mark_done`), and each of
    its side steps (the Change log line, the check) is claimed in one step too (`claim`), so a
    double click or two devices give one Change log line and one check (rules in tasks.py).
The board's reads are kept KEEP_SECONDS on this server and forgotten by every write here; a change
made on the other server shows after at most that long.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal

from ..shipping.supabase import SupabaseClient, SupabaseError
from .config import cro_client, is_new_db
from .data import store_row
from .tasks import CLAIM_PREFIX, MODULE, claim_token, stale_before

TASK = "team_task"
HISTORY = "team_task_history"
PEOPLE = "team_person"
TASK_COLUMNS = (
    "source_key,title,page_path,evidence,suggested_fix,money_at_stake_cents,role,person,due_date,"
    "status,done_on,change_log_id,experiment_id,updated_by,updated_at,created_at"
)
SideStep = Literal["change_log_id", "experiment_id"]  # the Done side steps, by their column
KEEP_SECONDS = 60.0

_kept: dict[tuple[str, ...], tuple[float, Any]] = {}
_kept_lock = threading.Lock()


def _client(c: SupabaseClient | None) -> SupabaseClient:
    client = c or cro_client()
    if not is_new_db(client):
        raise SupabaseError(
            "schema_missing", "Team tasks are kept only in the new database (schema flowmerce)."
        )
    return client


def _ids(store: str, c: SupabaseClient) -> dict[str, str]:
    row = store_row(store, c)
    return {"workspace_id": str(row["workspace_id"]), "store_id": str(row["id"])}


def _task_filter(store: str, key: str, c: SupabaseClient) -> list[tuple[str, str]]:
    return [
        ("store_id", f"eq.{_ids(store, c)['store_id']}"),
        ("module", f"eq.{MODULE}"),
        ("source_key", f"eq.{key}"),
    ]


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _keep[T](key: tuple[str, ...], load: Callable[[], T]) -> T:
    with _kept_lock:
        hit = _kept.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]  # type: ignore[no-any-return]
    value = load()
    with _kept_lock:
        _kept[key] = (time.monotonic() + KEEP_SECONDS, value)
    return value


def forget(store: str | None = None) -> None:
    """Forget the kept board reads (of one store's tasks and the team list, or all)."""
    with _kept_lock:
        for k in [k for k in _kept if store is None or store in k or k[0] == PEOPLE]:
            _kept.pop(k, None)


# ------------------------------------------------------------------------------------------ tasks
def tasks(store: str, done_since: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """The store's CRO tasks: every one not Done, and the Done ones from `done_since`
    (YYYY-MM-DD) on."""

    def load() -> list[dict[str, Any]]:
        cl = _client(c)
        return cl.select(
            TASK,
            [
                ("select", TASK_COLUMNS),
                ("store_id", f"eq.{_ids(store, cl)['store_id']}"),
                ("module", f"eq.{MODULE}"),
                ("or", f"(status.neq.done,done_on.gte.{done_since})"),
            ],
        ).rows

    return _keep((TASK, store, done_since), load)


def task(store: str, key: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """One task, read from the database (never the kept copy)."""
    cl = _client(c)
    rows = cl.select(TASK, [("select", TASK_COLUMNS), *_task_filter(store, key, cl)], limit=1).rows
    return rows[0] if rows else None


def assign(
    store: str,
    key: str,
    copy: dict[str, Any],
    assignment: dict[str, Any],
    by: str,
    c: SupabaseClient | None = None,
) -> tuple[dict[str, Any], bool]:
    """Give a card to someone: add its task (with the copy of the card), or change the role,
    person and due date of the task it already has. (stored row, whether it was new)."""
    cl = _client(c)
    ids = _ids(store, cl)
    stamp = {"updated_by": by[:200], "updated_at": _now()}
    row = _insert_new(
        cl,
        {
            **ids,
            "module": MODULE,
            "source_key": key,
            **copy,
            **assignment,
            "created_by": by[:200],
            **stamp,
        },
    )
    created = row is not None
    if row is None:
        changed = cl.update_returning(TASK, _task_filter(store, key, cl), {**assignment, **stamp})
        if not changed:
            raise SupabaseError("not_found", "The task was removed while saving: try again.")
        row = changed[0]
    _history(cl, ids, row, by)
    return row, created


def _insert_new(cl: SupabaseClient, row: dict[str, Any]) -> dict[str, Any] | None:
    """Add a task row; None when the card already has one (the database refused a second)."""
    try:
        return cl.insert_returning(TASK, row)
    except SupabaseError as e:
        if e.state != "conflict":
            raise
        return None


def mark_done(
    store: str, key: str, done_on: str, by: str, c: SupabaseClient | None = None
) -> tuple[dict[str, Any] | None, bool]:
    """Mark a task Done in one step that only succeeds while it is not Done yet. (stored row or
    None when there is no such task, whether this call made it Done)."""
    cl = _client(c)
    values = {"status": "done", "done_on": done_on, "updated_by": by[:200], "updated_at": _now()}
    changed = cl.update_returning(
        TASK, [*_task_filter(store, key, cl), ("status", "neq.done")], values
    )
    if changed:
        _history(cl, _ids(store, cl), changed[0], by)
        return changed[0], True
    forget(store)
    return task(store, key, cl), False


def set_status(
    store: str, key: str, status: str, by: str, c: SupabaseClient | None = None
) -> dict[str, Any] | None:
    """Move a task back to To do or Doing (its Done day is cleared; the Change log line and the
    check it started stay). The stored row, or None when there is no such task."""
    cl = _client(c)
    values = {"status": status, "done_on": None, "updated_by": by[:200], "updated_at": _now()}
    changed = cl.update_returning(TASK, _task_filter(store, key, cl), values)
    if not changed:
        return None
    _history(cl, _ids(store, cl), changed[0], by)
    return changed[0]


def claim(
    store: str, key: str, step: SideStep, moment: datetime, c: SupabaseClient | None = None
) -> str | None:
    """Claim a Done task's side step in one step: its claim for the one caller that may write it
    (the step is not written yet, or its last claim went stale), else None."""
    cl = _client(c)
    token = claim_token(moment)
    done = [*_task_filter(store, key, cl), ("status", "eq.done")]
    fresh = [*done, (step, "is.null")]
    # every claim sorts at or after the bare prefix; a stored id (digits or hex) sorts before it
    stale = [*done, (step, f"gte.{CLAIM_PREFIX}"), (step, f"lt.{stale_before(moment)}")]
    claimed = cl.update_returning(TASK, fresh, {step: token}) or cl.update_returning(
        TASK, stale, {step: token}
    )
    return token if claimed else None


def finish(
    store: str,
    key: str,
    step: SideStep,
    claimed: str,
    value: str | None,
    c: SupabaseClient | None = None,
) -> None:
    """Save a side step's id over this caller's own claim, or (None) give the claim back after a
    failure so the next Done press tries again. A claim another request took over is left alone."""
    cl = _client(c)
    cl.update(TASK, [*_task_filter(store, key, cl), (step, f"eq.{claimed}")], {step: value})
    forget(store)


def _history(cl: SupabaseClient, ids: dict[str, str], row: dict[str, Any], by: str) -> None:
    """One history line for a changed task, and the kept board reads forgotten."""
    cl.insert(
        HISTORY,
        {
            **ids,
            "module": MODULE,
            "source_key": row.get("source_key"),
            "status": row.get("status"),
            "role": row.get("role"),
            "person": row.get("person"),
            "due_date": row.get("due_date"),
            "by_user": by[:200],
        },
    )
    forget()


# ------------------------------------------------------------------------------------------ people
def people(store: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """The team list (both brands share one workspace), active people first by name."""

    def load() -> list[dict[str, Any]]:
        cl = _client(c)
        return cl.select(
            PEOPLE,
            [
                ("select", "name,roles,active"),
                ("workspace_id", f"eq.{_ids(store, cl)['workspace_id']}"),
                ("order", "active.desc,name.asc"),
            ],
        ).rows

    return _keep((PEOPLE, store), load)


def set_people(
    store: str, team: list[dict[str, Any]], by: str, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """Save the team list: everyone on it is active with their roles; people left off are kept
    but marked inactive, so tasks already given to them still read their name."""
    cl = _client(c)
    workspace = _ids(store, cl)["workspace_id"]
    stamp = {"updated_by": by[:200], "updated_at": _now()}
    rows = [{"workspace_id": workspace, **p, "active": True, **stamp} for p in team]
    cl.upsert(PEOPLE, rows, on_conflict="workspace_id,name")
    names = {p["name"] for p in team}
    forget()
    for old in people(store, cl):
        if old["name"] not in names and old.get("active"):
            filters = [("workspace_id", f"eq.{workspace}"), ("name", f"eq.{old['name']}")]
            cl.update(PEOPLE, filters, {"active": False, **stamp})
    forget()
    return people(store, cl)

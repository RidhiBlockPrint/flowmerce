"""Reads and writes of a post's script and shot plan (new-database-sql/instagram_script.sql:
ig_script, at most one row a post; owner, 22 Dec 2026, part B of
docs/plans/instagram-content-engine.md).

Safe to repeat and safe with two people or two copies of Flowmerce at once:
  * every change names the version it was read at and raises it, in one database step;
  * writing starts by claiming the row with a new try id. All a try stores later names that id, so
    an answer from an older try changes nothing, and a person's change ends the try before it.
Until the SQL is run every function raises SupabaseError (engine_data.not_set_up tells that case).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import data, workflow

Row = dict[str, Any]
SQL_FILE: Final = "new-database-sql/instagram_script.sql"
SCRIPT: Final = "ig_script"
NONE, WRITING, READY, FAILED = "none", "writing", "ready", "failed"
FIRST, REWRITE = "first", "rewrite"
COLUMNS: Final = (
    "post_id,workspace_id,state,kind,ask,try_id,started_at,finished_at,plan,filled,earlier,notes,"
    "rewrites,cost_usd,error,good_at,good_by,version,updated_by"
)
OPEN_COLUMNS: Final = (
    "post_id,state,kind,started_at,post:ig_post(title,format,store_id,publish_day,archived,"
    "steps:ig_post_step(step,state))"
)
AFTER_SCRIPT: Final = workflow.STEPS[workflow.STEPS.index("script") + 1 :]
# One Claude call may take 10 minutes and is retried up to twice: after this a try was cut off.
STALE_AFTER: Final = timedelta(minutes=35)


def is_writing(row: Row | None, now: datetime) -> bool:
    """Whether Flowmerce is writing now; a try older than STALE_AFTER was cut off."""
    return bool(
        row
        and row["state"] == WRITING
        and now - datetime.fromisoformat(str(row["started_at"])) < STALE_AFTER
    )


def script(post_id: str) -> Row | None:
    """The post's script row, read fresh; None when it never had one."""
    params = [("select", COLUMNS), ("post_id", f"eq.{post_id}")]
    rows = data._client().select(SCRIPT, params, limit=1).rows
    return rows[0] if rows else None


def open_scripts(workspace_id: str) -> list[Row]:
    """The scripts nobody has called good to shoot yet, each with its post, the newest change
    first; one that waits for nobody any more is left out."""
    rows = (
        data._client()
        .select(
            SCRIPT,
            [
                ("select", OPEN_COLUMNS),
                ("workspace_id", f"eq.{workspace_id}"),
                ("good_at", "is.null"),
                ("state", f"in.({WRITING},{READY},{FAILED})"),
                ("order", "updated_at.desc"),
            ],
            limit=data.MAX_ROWS,
        )
        .rows
    )
    return [r for r in rows if _waits(r)]


def _waits(row: Row) -> bool:
    """Whether the script still waits for Flowmerce or for somebody: not once the post is archived,
    filmed or posted, nor when the team closed the Script step itself. A rewrite is to be read
    again although the step was closed before it; a Story's Script is skipped from the start."""
    post = row["post"]
    if post["archived"]:
        return False
    if row["state"] == WRITING:
        return True
    state = {s["step"]: s["state"] for s in post.get("steps") or []}
    if any(state.get(step) == workflow.DONE for step in AFTER_SCRIPT):
        return False
    closed = state.get("script", workflow.TODO) != workflow.TODO
    skipped_anyway = "script" in workflow.SKIPPED_AT_START.get(post["format"], ())
    return row["kind"] == REWRITE or skipped_anyway or not closed


def claim(stored: Row | None, new: Row, order: Row, by: str, now: datetime) -> Row | None:
    """Start a try for `order` ({kind, ask}); the row as claimed, or None when somebody else
    changed it first. `stored` is the row as just read; None when there is none yet, and `new`
    ({post_id, workspace_id}) names the one to make."""
    values = {
        **order,
        "state": WRITING,
        "try_id": str(uuid.uuid4()),
        "started_at": now.isoformat(),
        "error": None,
        **_stamp(by),
    }
    if stored is not None:
        return change(stored, stored["version"], values)
    try:
        return {**_blank(), **data._client().insert_returning(SCRIPT, {**new, **values})}
    except SupabaseError as e:
        if e.state == "conflict":
            return None
        raise


def _blank() -> Row:
    """What the database fills in for a new row."""
    return {"plan": None, "filled": None, "earlier": [], "notes": [], "rewrites": 0,
            "cost_usd": 0, "good_at": None, "good_by": None, "version": 1}  # fmt: skip


def change(stored: Row, version: int, values: Row) -> Row | None:
    """Change the row only while it is at `version`, and raise it; None when somebody was first."""
    mine = [("post_id", f"eq.{stored['post_id']}"), ("version", f"eq.{version}")]
    values = {**values, "version": version + 1}
    rows = data._client().update_returning(SCRIPT, mine, values)
    return {**stored, **values} if rows else None


def by_person(by: str) -> Row:
    """What a person's change always carries: who, when, and a new try id, so an answer still on
    its way from an older try is ignored."""
    return {"try_id": str(uuid.uuid4()), **_stamp(by)}


def _stamp(by: str) -> Row:
    return {"updated_by": by, "updated_at": data.now_iso()}


def save_try(claimed: Row, values: Row) -> bool:
    """Write to the row only while it still belongs to this try; False when it does not."""
    mine = [("post_id", f"eq.{claimed['post_id']}"), ("try_id", f"eq.{claimed['try_id']}")]
    return bool(data._client().update_returning(SCRIPT, mine, values))


def fill_post(post: Row, values: Row) -> bool:
    """Put the plan's words in the post while it is at the version just read; False when somebody
    saved it meanwhile. The version stays: nobody's open page is made old by it."""
    mine = [("id", f"eq.{post['id']}"), ("version", f"eq.{post['version']}")]
    return bool(data._client().update_returning(data.POST, mine, values))

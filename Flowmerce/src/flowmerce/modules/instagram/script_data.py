"""Reads and writes of a post's script and shot plan (new-database-sql/instagram_script.sql:
ig_script, at most one row a post; owner, 22 Dec 2026, part B of
docs/plans/instagram-content-engine.md).

How the row is claimed and changed safely is written_row.py, shared with the final pack.
Until the SQL is run every function raises SupabaseError (engine_data.not_set_up tells that case).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Final

from . import data, workflow
from .written_row import FAILED, READY, WRITING, WrittenRow

Row = dict[str, Any]
SQL_FILE: Final = "new-database-sql/instagram_script.sql"
SCRIPT: Final = "ig_script"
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


def _blank() -> Row:
    """What the database fills in for a new row."""
    return {"plan": None, "filled": None, "earlier": [], "notes": [], "rewrites": 0,
            "cost_usd": 0, "good_at": None, "good_by": None, "version": 1}  # fmt: skip


TABLE: Final = WrittenRow(SCRIPT, COLUMNS, _blank)
script = TABLE.read
change = TABLE.change
save_try = TABLE.save_try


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
    return [r for r in rows if waits(r)]


def since(workspace_id: str, moment: datetime) -> list[Row]:
    """What each script started since then has cost in all, for the week's Google limit."""
    params = [
        ("select", "post_id,state,cost_usd"),
        ("workspace_id", f"eq.{workspace_id}"),
        ("started_at", f"gte.{moment.isoformat()}"),
    ]
    return list(data._client().select(SCRIPT, params, limit=data.MAX_ROWS).rows)


def waits(row: Row) -> bool:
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

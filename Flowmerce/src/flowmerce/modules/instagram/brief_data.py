"""Reads and writes of Instagram's edit briefs (new-database-sql/instagram_edit_brief.sql):
ig_edit_brief, one row a version of a post's brief, and ig_clip_log, what is known about a clip
(owner, 22 Dec 2026; docs/plans/instagram-edit-brief.md, section 7).

Safe to repeat and safe with two people at once; the database decides, not this code:
  * the page makes a brief's id, and a post has at most one brief waiting or running, so a double
    press makes one (`add` answers False);
  * one brief at a time runs on each copy of Flowmerce (`claim`); `place` says which copy a brief
    was asked on, and only that copy works on it;
  * everything a run writes names its try number. A brief given up as stopped gets a new number, so
    a late answer changes nothing (`save_try` answers False).
Until the SQL is run every function raises SupabaseError; `not_set_up` tells that case.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any, Final

from ..seo.config import config as seo_config
from ..shipping.supabase import SupabaseError
from . import data

Row = dict[str, Any]
SQL_FILE: Final = "new-database-sql/instagram_edit_brief.sql"
BRIEF, CLIP = "ig_edit_brief", "ig_clip_log"
QUEUED, RUNNING, READY, FAILED = "queued", "running", "ready", "failed"
MAX_VERSIONS: Final = 50
PEEK: Final = (
    "id,version,state,step,asked_by,asked_at,finished_at,change,error,words,touched_at,place"
)
COLUMNS: Final = (
    f"{PEEK},workspace_id,store_id,post_id,folder,confirmed_by,confirmed_at,clips,options,"
    "based_on,try_id,tries,choice,plan,calls,held"
)


def not_set_up(e: SupabaseError) -> bool:
    """Whether a read failed because the SQL file was not run."""
    return e.state in ("schema_missing", "bad_request")


def here() -> str:
    """Which copy of Flowmerce this is: the live one runs the jobs, an office computer does not."""
    return "live" if seo_config.scheduler else "local"


# ---------------------------------------------------------------------------------------- briefs
def versions(post_id: str) -> list[Row]:
    """A post's briefs, the newest first, without their long parts."""
    return _briefs([("select", PEEK), ("post_id", f"eq.{post_id}"), ("order", "version.desc")])


def brief(brief_id: str) -> Row | None:
    """One brief with everything stored on it, read fresh."""
    rows = _briefs([("select", COLUMNS), ("id", f"eq.{brief_id}")], 1)
    return rows[0] if rows else None


def since(start: datetime) -> list[Row]:
    """The briefs that count for the week that began at `start`: changed since, or still open."""
    changed = f"(touched_at.gte.{_stamp(start)},state.in.({QUEUED},{RUNNING}))"
    return _briefs([("select", "id,state,asked_at,calls,held"), ("or", changed)], data.MAX_ROWS)


def _stamp(at: datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M:%SZ")


def _briefs(params: list[tuple[str, str]], limit: int = MAX_VERSIONS) -> list[Row]:
    return data._client().select(BRIEF, params, limit=limit).rows


def add(row: Row) -> bool:
    """Put a new brief in line; False when the same press, or another open brief, is there."""
    try:
        data._client().insert(BRIEF, row)
        return True
    except SupabaseError as e:
        if e.state == "conflict":
            return False
        raise


def give_up(state: str, now: datetime, minutes: int, error: str) -> None:
    """Briefs in this state that said nothing for so long were cut off, on either copy: show why,
    and free the line. The new try number shuts out an answer that still comes."""
    before = now - timedelta(minutes=minutes)
    data._client().update_returning(
        BRIEF,
        [
            ("state", f"eq.{state}"),
            ("touched_at", f"lt.{_stamp(before)}"),
        ],
        {"state": FAILED, "step": "", "error": error, "try_id": str(uuid.uuid4())},
    )


def next_in_line() -> Row | None:
    """The brief this copy should start with: the one waiting longest."""
    rows = _briefs(
        [
            ("select", COLUMNS),
            ("place", f"eq.{here()}"),
            ("state", f"eq.{QUEUED}"),
            ("order", "asked_at.asc"),
        ],
        1,
    )
    return rows[0] if rows else None


def claim(waiting: Row, now: datetime) -> Row | None:
    """Start a waiting brief; None when another one runs on this copy or somebody was first."""
    values = {
        "state": RUNNING,
        "try_id": str(uuid.uuid4()),
        "tries": int(waiting["tries"]) + 1,
        "touched_at": now.isoformat(),
        "error": None,
    }
    try:
        rows = data._client().update_returning(
            BRIEF, [("id", f"eq.{waiting['id']}"), ("state", f"eq.{QUEUED}")], values
        )
    except SupabaseError as e:
        if e.state == "conflict":
            return None
        raise
    return {**waiting, **values} if rows else None


def ask_again(stopped: Row, held: dict[str, float], now: datetime) -> bool:
    """Put a failed brief back in line; False when somebody just did, or a newer one is open."""
    try:
        return bool(
            data._client().update_returning(
                BRIEF,
                [("id", f"eq.{stopped['id']}"), ("state", f"eq.{FAILED}")],
                {
                    "state": QUEUED,
                    "step": "",
                    "error": None,
                    "held": held,
                    "place": here(),
                    "touched_at": now.isoformat(),
                },
            )
        )
    except SupabaseError as e:
        if e.state == "conflict":
            return False
        raise


def save_try(claimed: Row, values: Row, now: datetime) -> bool:
    """Write to a brief only while it still belongs to this try; False when it does not."""
    mine = [("id", f"eq.{claimed['id']}"), ("try_id", f"eq.{claimed['try_id']}")]
    stamped = {**values, "touched_at": now.isoformat()}
    return bool(data._client().update_returning(BRIEF, mine, stamped))


def new_version(older: list[Row]) -> int:
    return max((int(r["version"]) for r in older), default=0) + 1


# ----------------------------------------------------------------------------------------- clips
def logs(workspace_id: str, hashes: list[str]) -> dict[str, Row]:
    """What is known about these clips, by Dropbox's fingerprint of the file."""
    if not hashes:
        return {}
    params = [
        ("select", "hash,seconds,seen,moments,avoid,looked"),
        ("workspace_id", f"eq.{workspace_id}"),
        ("hash", f"in.({','.join(hashes)})"),
    ]
    rows = data._client().select(CLIP, params, limit=len(hashes)).rows
    return {r["hash"]: r for r in rows}


def save_logs(workspace_id: str, rows: list[Row], now: datetime) -> None:
    """Keep what was learnt about some clips; the same clip twice gives one row."""
    if rows:
        stamped = [{**r, "workspace_id": workspace_id, "updated_at": now.isoformat()} for r in rows]
        data._client().upsert(CLIP, stamped, "workspace_id,hash")

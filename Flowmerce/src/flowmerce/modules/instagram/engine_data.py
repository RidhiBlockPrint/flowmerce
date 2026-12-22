"""Reads and writes of the Instagram content engine (new-database-sql/instagram_content_engine.sql):
ig_research, one row a week, and the engine's columns on ig_idea (owner, 22 Dec 2026).

Safe to repeat and safe with two copies of Flowmerce at once:
  * one research row a week. A read starts by claiming it (`claim_week`): a new row, or the stored
    one taken over in one step while its try id is still the one read. Everything the read writes
    later names its try id, so a late answer from an older try changes nothing;
  * a read's ideas are written in one request with ids made from the try, so a repeat writes the
    same rows; only then do the older ideas nobody touched retire;
  * one store's list can be written again from the week's study (`claim_rewrite`). The week stays
    ready meanwhile, so the weekly job never starts because of it; an empty finished_at says that it
    is being written;
  * a confirmed study is stored before the ideas are written, so a try after a failure starts from
    it instead of paying for it again (`saved_study`).
Until the SQL is run every function raises SupabaseError (`not_set_up` tells that case).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Final

from ..shipping.supabase import SupabaseClient, SupabaseError
from . import data

Row = dict[str, Any]
SQL_FILE: Final = "new-database-sql/instagram_content_engine.sql"
RESEARCH: Final = "ig_research"
RUNNING, READY, FAILED = "running", "ready", "failed"
PROPOSED, APPROVED, PASSED, RETIRED = "proposed", "approved", "passed", "retired"
BY: Final = "Flowmerce"
# The labels in an approved post's notes that are for the team only (engine_ideas.py writes them,
# script.py leaves them out of what the script is written from).
OUR_FIGURE: Final = "Our own figure (for the team, not for the post)"
SOURCES: Final = "Sources"
MAX_IDEAS: Final = 60  # two stores' new ideas plus the ones the team changed and left open
IDEA_EXTRA: Final = (
    "engine_state,week,who_for,why_now,pattern,difference,own_figure,sources,suggestion,"
    "pass_reason,proposed_day,post_id"
)
IDEA_COLUMNS: Final = f"workspace_id,{data.IDEA_COLUMNS},{IDEA_EXTRA}"
# The idea bank while the engine is off: without the ideas Flowmerce wrote, told by their source, a
# column that is there before the SQL file is run.
TEAMS_ONLY: Final = [("and", f"(or(source.is.null,source.neq.{BY}))")]
# The idea bank while the engine is on: the team's own ideas, and in the archive the passed ones.
BANK_ONLY: Final = [("engine_state", "is.null")]
ARCHIVE_ONLY: Final = [("and", f"(or(engine_state.is.null,engine_state.eq.{PASSED}))")]
WEEK_COLUMNS: Final = (
    "id,week,state,try_id,tries,started_at,finished_at,dropped,notes,cost_usd,error,asked_by"
)


def not_set_up(e: SupabaseError) -> bool:
    """Whether the read failed because the SQL file was not run: no table, or no such column (which
    PostgREST answers as a bad request)."""
    return e.state in ("schema_missing", "bad_request")


# ------------------------------------------------------------------------------- the week's read
def week(workspace_id: str, monday: date, c: SupabaseClient | None = None) -> Row | None:
    """The week's research row, without its long notes."""
    rows = (
        data._client(c)
        .select(
            RESEARCH,
            [
                ("select", WEEK_COLUMNS),
                ("workspace_id", f"eq.{workspace_id}"),
                ("week", f"eq.{monday.isoformat()}"),
            ],
            limit=1,
        )
        .rows
    )
    return rows[0] if rows else None


def claim_week(
    stored: Row | None, workspace_id: str, monday: date, by: str, now: datetime
) -> Row | None:
    """Take the week for a new try; None when somebody else took it first. `stored` is the row as
    just read (None: there is none yet). After a finished read the new one studies the web afresh;
    after a failed one the study it stored is kept."""
    values = {
        "state": RUNNING,
        "try_id": str(uuid.uuid4()),
        "tries": int((stored or {}).get("tries") or 0) + 1,
        "started_at": now.isoformat(),
        "error": None,
        "asked_by": by,
    }
    if stored and stored["state"] == READY:
        values["findings"] = None
    client = data._client()
    if stored is None:
        new = {
            "id": str(uuid.uuid4()),
            "workspace_id": workspace_id,
            "week": monday.isoformat(),
            "cost_usd": 0,
            **values,
        }
        try:
            client.insert(RESEARCH, new)
        except SupabaseError as e:
            if e.state == "conflict":
                return None
            raise
        return new
    mine = [("id", f"eq.{stored['id']}"), ("try_id", f"eq.{stored['try_id']}")]
    rows = client.update_returning(RESEARCH, mine, values)
    return {**stored, **values} if rows else None


def claim_rewrite(stored: Row, by: str, now: datetime) -> Row | None:
    """Take a finished week for writing one store's ideas again; None when somebody else took it
    first. Its study, its state and its number of tries stay as they are."""
    values = {
        "try_id": str(uuid.uuid4()),
        "started_at": now.isoformat(),
        "finished_at": None,
        "error": None,
        "asked_by": by,
    }
    as_read = [
        ("id", f"eq.{stored['id']}"),
        ("try_id", f"eq.{stored['try_id']}"),
        ("state", f"eq.{READY}"),
    ]
    rows = data._client().update_returning(RESEARCH, as_read, values)
    return {**stored, **values} if rows else None


def save_try(claimed: Row, values: Row) -> bool:
    """Write to the week only while it still belongs to this try; False when it does not."""
    mine = [("id", f"eq.{claimed['id']}"), ("try_id", f"eq.{claimed['try_id']}")]
    return bool(data._client().update_returning(RESEARCH, mine, values))


def saved_study(claimed: Row) -> Row | None:
    """The confirmed study stored for the week; None when there is none."""
    columns = "trend_notes,pattern_notes,findings,dropped,notes"
    params = [("select", columns), ("id", f"eq.{claimed['id']}")]
    rows = data._client().select(RESEARCH, params, limit=1).rows
    return rows[0] if rows and rows[0]["findings"] else None


# ----------------------------------------------------------------------------------------- ideas
def idea_id(claimed: Row, brand: str, n: int) -> str:
    """The same try, store and place always give the same idea id."""
    return str(uuid.uuid5(uuid.UUID(claimed["try_id"]), f"{brand}|{n}"))


def add_ideas(rows: list[Row]) -> None:
    """Store a read's ideas, all or none."""
    data._client().upsert(data.IDEA, rows, "id")


def retire_untouched(store_id: str, keep: list[str]) -> None:
    """The store's earlier proposed ideas nobody changed or commented on make room for the new ones
    (`keep`): out of the way, never deleted. A changed idea has a higher version and stays. The
    version is left alone, so a person's change that was still open brings the idea back
    (engine_ideas.change_idea)."""
    data._client().update_returning(
        data.IDEA,
        [
            ("store_id", f"eq.{store_id}"),
            ("engine_state", f"eq.{PROPOSED}"),
            ("version", "eq.1"),
            ("id", f"not.in.({','.join(keep)})"),
        ],
        {"engine_state": RETIRED, "archived": True},
    )


def open_ideas(store_ids: list[str]) -> list[Row]:
    """The ideas waiting for the team, in posting order: proposed ones, and any approved one whose
    post was not stored (pressing Approve again finishes it)."""
    waiting = f"(engine_state.eq.{PROPOSED},and(engine_state.eq.{APPROVED},post_id.is.null))"
    return (
        data._client()
        .select(
            data.IDEA,
            [
                ("select", IDEA_COLUMNS),
                ("store_id", f"in.({','.join(store_ids)})"),
                ("archived", "eq.false"),
                ("or", waiting),
                ("order", "proposed_day.asc"),
            ],
            limit=MAX_IDEAS,
        )
        .rows
    )


def recent_ideas(store: Row, since: date) -> list[Row]:
    """The store's ideas (and those for both brands) changed since a date, archived ones too: what
    new ideas must not repeat."""
    return (
        data._client()
        .select(
            data.IDEA,
            [
                ("select", "title,description,engine_state,pass_reason,week,version"),
                ("workspace_id", f"eq.{store['workspace_id']}"),
                ("or", f"(store_id.is.null,store_id.eq.{store['id']})"),
                ("updated_at", f"gte.{since.isoformat()}"),
                ("order", "updated_at.desc"),
            ],
            limit=data.MAX_ROWS,
        )
        .rows
    )


def idea(wanted: str) -> Row | None:
    """One idea with the engine's columns, read fresh."""
    params = [("select", IDEA_COLUMNS), ("id", f"eq.{wanted}")]
    rows = data._client().select(data.IDEA, params, limit=1).rows
    return rows[0] if rows else None


def link_post(wanted: str, post_id: str) -> None:
    """Note on an approved idea which post it became; it then leaves the list."""
    data._client().update_returning(data.IDEA, [("id", f"eq.{wanted}")], {"post_id": post_id})

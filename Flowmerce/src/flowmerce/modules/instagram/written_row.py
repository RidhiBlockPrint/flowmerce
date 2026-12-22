"""A post's row that Flowmerce writes in the background: its script (script_data.py) or its final
pack (pack_data.py). At most one row a post in each table (owner, 22 Dec 2026;
docs/plans/instagram-content-engine.md, parts B and C).

Safe to repeat and safe with two people or two copies of Flowmerce at once:
  * every change names the version it was read at and raises it, in one database step;
  * writing starts by claiming the row with a new try id. All a try stores later names that id, so
    an answer from an older try changes nothing, and a person's change ends the try before it.
Until the table's SQL is run every read and write raises SupabaseError (engine_data.not_set_up tells
that case).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import data

Row = dict[str, Any]
NONE, WRITING, READY, FAILED = "none", "writing", "ready", "failed"
# One Claude call may take 10 minutes and is retried up to twice: after this a try was cut off.
STALE_AFTER: Final = timedelta(minutes=35)


def is_writing(row: Row | None, now: datetime) -> bool:
    """Whether Flowmerce is writing now; a try older than STALE_AFTER was cut off."""
    return bool(
        row
        and row["state"] == WRITING
        and now - datetime.fromisoformat(str(row["started_at"])) < STALE_AFTER
    )


def settled(row: Row) -> str:
    """The row's state when nothing is being written: a try that was cut off has failed."""
    state = str(row.get("state") or NONE)
    return FAILED if state == WRITING else state


def state_now(row: Row, now: datetime) -> str:
    """none, writing, ready or failed, for the page; `row` may be empty."""
    return WRITING if is_writing(row, now) else settled(row)


def by_person(by: str) -> Row:
    """What a person's change always carries: who, when, and a new try id, so an answer still on
    its way from an older try is ignored."""
    return {"try_id": str(uuid.uuid4()), "updated_by": by, "updated_at": data.now_iso()}


@dataclass(frozen=True)
class WrittenRow:
    """One such table: its name, the columns read, and what the database fills in for a new row."""

    table: str
    columns: str
    blank: Callable[[], Row]

    def read(self, post_id: str) -> Row | None:
        """The post's row, read fresh; None when it never had one."""
        params = [("select", self.columns), ("post_id", f"eq.{post_id}")]
        rows = data._client().select(self.table, params, limit=1).rows
        return rows[0] if rows else None

    def claim(self, stored: Row | None, new: Row, order: Row, by: str, now: datetime) -> Row | None:
        """Start a try for `order` (what is asked); the row as claimed, or None when somebody else
        changed it first. `stored` is the row as just read; None when there is none yet, and `new`
        ({post_id, workspace_id}) names the one to make."""
        values = {
            **order,
            "state": WRITING,
            "started_at": now.isoformat(),
            "error": None,
            **by_person(by),
        }
        if stored is not None:
            return self.change(stored, stored["version"], values)
        try:
            row = data._client().insert_returning(self.table, {**new, **values})
        except SupabaseError as e:
            if e.state == "conflict":
                return None
            raise
        return {**self.blank(), **row}

    def change(self, stored: Row, version: int, values: Row) -> Row | None:
        """Change the row only while it is at `version`, and raise it; None when somebody was
        first."""
        mine = [("post_id", f"eq.{stored['post_id']}"), ("version", f"eq.{version}")]
        values = {**values, "version": version + 1}
        rows = data._client().update_returning(self.table, mine, values)
        return {**stored, **values} if rows else None

    def save_try(self, claimed: Row, values: Row) -> bool:
        """Write to the row only while it still belongs to this try; False when it does not."""
        mine = [("post_id", f"eq.{claimed['post_id']}"), ("try_id", f"eq.{claimed['try_id']}")]
        return bool(data._client().update_returning(self.table, mine, values))


def fill_post(post: Row, values: Row) -> bool:
    """Put Flowmerce's words in the post while it is at the version just read; False when somebody
    saved it meanwhile. The version stays: nobody's open page is made old by it."""
    mine = [("id", f"eq.{post['id']}"), ("version", f"eq.{post['version']}")]
    return bool(data._client().update_returning(data.POST, mine, values))

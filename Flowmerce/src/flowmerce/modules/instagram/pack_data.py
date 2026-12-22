"""Reads and writes of a post's final pack (new-database-sql/instagram_final_pack.sql: ig_pack, at
most one row a post; owner, 22 Dec 2026, part C of docs/plans/instagram-content-engine.md).

How the row is claimed and changed safely is written_row.py, shared with the script. Until the SQL
is run every function raises SupabaseError (engine_data.not_set_up tells that case), but `owed_usd`:
nothing is kept for packs that cannot be written yet.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any, Final

from ..seo.services import ai_budget
from ..shipping.supabase import SupabaseError
from . import data, engine_budget, engine_data, script_rules, workflow
from .config import BRANDS, TEAM_TIMEZONE
from .written_row import READY, WrittenRow

log = logging.getLogger(__name__)

Row = dict[str, Any]
SQL_FILE: Final = "new-database-sql/instagram_final_pack.sql"
PACK: Final = "ig_pack"
COLUMNS: Final = (
    "post_id,workspace_id,state,ask,try_id,started_at,finished_at,pack,filled,notes,writes,"
    "cost_usd,error,version,updated_by"
)
OWED_DAYS: Final = 7  # money is kept for the packs of posts going out within a week
OWED_COLUMNS: Final = (
    "id,format,script:ig_script!inner(post_id),pack:ig_pack(state),steps:ig_post_step(step,state)"
)


def _blank() -> Row:
    """What the database fills in for a new row."""
    return {"pack": None, "filled": None, "notes": [], "writes": 0, "cost_usd": 0, "version": 1}


TABLE: Final = WrittenRow(PACK, COLUMNS, _blank)
pack = TABLE.read
save_try = TABLE.save_try


def owed_usd(now: datetime) -> float:
    """What the week still owes to final packs: the posts with a Flowmerce script that go out from
    today to a week on, whose pack is not written yet (owner, 22 Dec 2026: packs come before
    scripts, rewrites and the Monday read). 0, and logged, while the table is missing."""
    today = workflow.team_today(now, TEAM_TIMEZONE)
    try:
        posts = _going_out(today, today + timedelta(days=OWED_DAYS))
    except SupabaseError as e:
        if not engine_data.not_set_up(e):
            raise
        log.info("Instagram final pack: no money kept, its table is missing (%s)", e.message)
        return 0.0
    return round(sum(map(_waits, posts)) * ai_budget.ESTIMATE_USD[engine_budget.PACK], 2)


def _going_out(first: date, last: date) -> list[Row]:
    stores = ",".join(str(data.store(b)["id"]) for b in BRANDS)
    params = [
        ("select", OWED_COLUMNS),
        ("store_id", f"in.({stores})"),
        ("publish_day", f"gte.{first.isoformat()}"),
        ("publish_day", f"lte.{last.isoformat()}"),
        ("archived", "eq.false"),
    ]
    return data._client().select(data.POST, params, limit=data.MAX_ROWS).rows


def _waits(post: Row) -> bool:
    """Whether the post still needs a paid pack: not a Story, not checked or posted, none there."""
    if not script_rules.shape_of(post["format"]).captioned:
        return False
    if post["pack"] and post["pack"]["state"] == READY:
        return False
    return not is_checked(post)


def is_checked(post: Row) -> bool:
    """Whether a person approved the post's words, or they went out: from then on only a person
    changes them."""
    state = {s["step"]: s["state"] for s in post["steps"]}
    return any(state.get(s) == workflow.DONE for s in ("verification", workflow.POST_STEP))

"""The month's focus on Instagram > Content (owner, 22 Dec 2026: "Approve as recommended, build
phase A"; docs/plans/instagram-content-planner-fixes.md, section 3.1): what a store has coming, the
products to push and how many posts to film a week. One row per store and month
(new-database-sql/instagram_month_plan.sql); everything in it is optional.

What it is used for: engine_inputs.py gives it to the week's read, week_plan.py takes the number.

Error strategy
  * loud: a save that did not happen, naming the store and month: a wrong value, a month gone by, or
    somebody who saved first (the version decides, in one step);
  * quiet, logged and said on the page: a focus that cannot be read (`rows`); the ideas are then
    written without it.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import data, service, workflow
from .config import BRANDS, TEAM_TIMEZONE
from .service import InputError

log = logging.getLogger(__name__)

Row = dict[str, Any]
FOCUS: Final = "ig_focus"
SQL_FILE: Final = "new-database-sql/instagram_month_plan.sql"
COMING_LIMIT: Final = 1000
MOST_A_WEEK: Final = 7  # one post a day
COLUMNS: Final = "store_id,month,coming,products,posts_a_week,version,updated_by,updated_at"


def rows(store_ids: list[str], first: date, last: date) -> tuple[list[Row], str]:
    """The stores' saved focus for the months that start from `first` to `last`, and why there is
    none ('' when they were read)."""
    params = [
        ("select", COLUMNS),
        ("store_id", f"in.({','.join(store_ids)})"),
        ("month", f"gte.{first.isoformat()}"),
        ("month", f"lte.{last.isoformat()}"),
    ]
    try:
        return data._client().select(FOCUS, params, limit=data.MAX_ROWS).rows, ""
    except SupabaseError as e:
        log.warning("Instagram: the month's focus was not read (%s)", e.message)
        if e.state == "schema_missing":
            return [], f"Run {SQL_FILE} in Supabase, then reload."
        return [], "The month's focus could not be read just now."


def shown(brand: str, month: date, saved: list[Row]) -> Row:
    """One month's focus as the page and a save answer it; empty, version 0, while nobody saved."""
    store_id = data.store(brand)["id"]
    row = next((r for r in saved if r["store_id"] == store_id and _is_month(r, month)), {})
    return {
        "brand": brand,
        "month": f"{month:%Y-%m}",
        "coming": row.get("coming") or "",
        "products": row.get("products") or [],
        "posts_a_week": row.get("posts_a_week"),
        "version": int(row.get("version") or 0),
        "updated_by": row.get("updated_by"),
    }


def save(body: Row, by: str, now: datetime) -> Row:
    """Store one store's month and answer it as saved."""
    brand = str(body.get("brand") or "")
    if brand not in BRANDS:
        raise InputError("Choose Ridhi or Cotton Print Club for this focus.")
    month = service._month_start(str(body.get("month") or ""))
    if month < workflow.team_today(now, TEAM_TIMEZONE).replace(day=1):
        raise InputError("That month has passed: choose this month or a later one.")
    values = {
        "coming": service._text(body.get("coming"), "what is coming", COMING_LIMIT),
        "products": service._links(body.get("products") or [], "products", ("id", "title")),
        "posts_a_week": _a_week(body.get("posts_a_week")),
        "updated_by": by,
        "updated_at": data.now_iso(),
    }
    store = data.store(brand)
    saved = _store_row(store["id"], month, service._version(body), values)
    what = {"focus": f"{month:%Y-%m}", "posts_a_week": values["posts_a_week"]}
    service._then_write(
        lambda: data.add_history(store["workspace_id"], "setting", f"focus {brand}", what, by),
        f"The focus of {month:%B} is saved; only its history line could not be stored.",
    )
    return shown(brand, month, [saved])


def _store_row(store_id: str, month: date, version: int, values: Row) -> Row:
    """Write the month only while it is as the person saw it: not there yet, or still `version`."""
    key = {"store_id": store_id, "month": month.isoformat()}
    if version == 0:
        try:
            data._client().insert(FOCUS, {**key, "version": 1, **values})
            return {**key, "version": 1, **values}
        except SupabaseError as e:
            if e.state != "conflict":
                raise
        raise _saved_first(month)
    mine = [("store_id", f"eq.{store_id}"), ("month", f"eq.{month.isoformat()}")]
    written = data._client().update_returning(
        FOCUS, [*mine, ("version", f"eq.{version}")], {**values, "version": version + 1}
    )
    if not written:
        raise _saved_first(month)
    return written[0]


def _saved_first(month: date) -> SupabaseError:
    return SupabaseError(
        "conflict",
        f"Someone saved the focus of {month:%B} a moment ago: copy what you typed, reload, then "
        "save again.",
    )


def _a_week(value: Any) -> int | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not str(value).isdigit() or int(value) > MOST_A_WEEK:
        raise InputError(f"Posts to film a week: a whole number from 0 to {MOST_A_WEEK}, or empty.")
    return int(value)


def _is_month(row: Row, month: date) -> bool:
    return str(row["month"])[:10] == month.isoformat()

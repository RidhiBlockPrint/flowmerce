"""Instagram routes, mounted under /api/instagram (plan: docs/plans/instagram-calendar.md).

Each page opening is one GET; each save is one POST or PATCH that answers with the fresh record,
so the page needs no second read. Who may do what: the section lock in seo/section_access.py
(Hidden / View only / Full for the "instagram" section) refuses every change from View only before
a route runs; each route also checks the `view` permission like the rest of Flowmerce. Every save
leaves a line in the shared audit log and in ig_history.

Errors the page can explain come back with a `code`: 400 bad_request, 404 not_found (also while
INSTAGRAM_CALENDAR is off), 409 conflict (someone else saved first), 503 schema_missing (run
new-database-sql/instagram_calendar.sql).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Body, Request

from ..seo.audit import audit
from ..seo.auth import require_perm
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import service
from .config import calendar_on

instagram = APIRouter(prefix="/api/instagram")

_BODY: Any = Body(default={})
_SUPABASE_STATUS = {
    "not_configured": 503,
    "schema_missing": 503,
    "permission_denied": 503,
    "connection_failed": 503,
    "bad_request": 400,
    "not_found": 404,
    "conflict": 409,
}
MISSING_TABLES = (
    "The Instagram tables are not in the database yet: run new-database-sql/instagram_calendar.sql "
    "in Supabase, then reload."
)


def _call[T](fn: Callable[[], T]) -> T:
    """Run a service call and turn its known failures into explained HTTP errors."""
    if not calendar_on():
        raise HttpError(
            404, "The Instagram module is switched off (INSTAGRAM_CALENDAR).", "not_found"
        )
    try:
        return fn()
    except service.InputError as e:
        raise HttpError(400, str(e), "bad_request") from None
    except SupabaseError as e:
        message = MISSING_TABLES if e.state == "schema_missing" else e.message
        raise HttpError(_SUPABASE_STATUS.get(e.state, 502), message, e.state) from None


def _now() -> datetime:
    return datetime.now(UTC)


def _who(user: dict[str, Any]) -> str:
    return str(user.get("email") or user.get("name") or "team")


def _brand(idea: dict[str, Any]) -> str:
    """The audit log's brand for an idea: none for an idea meant for both brands."""
    return "" if idea["brand"] == "both" else str(idea["brand"])


def _page(value: str) -> int:
    try:
        return max(0, min(1000, int(value)))
    except TypeError, ValueError:
        return 0


# ------------------------------------------------------------------------------------------ pages
@instagram.get("/today")
def today(request: Request, brand: str = "all", person: str = "") -> dict[str, Any]:
    """Today: what is late, due today and due this week; one person's or everyone's."""
    require_perm(request, "view")
    return _call(lambda: service.today_page(brand, person[:40], _now()))


@instagram.get("/calendar")
def calendar(request: Request, month: str, brand: str = "all") -> dict[str, Any]:
    """One month of posts with their steps."""
    require_perm(request, "view")
    return _call(lambda: service.calendar_page(brand, month[:7], _now()))


@instagram.get("/work/{kind}")
def work(request: Request, kind: str, brand: str = "all", page: str = "0") -> dict[str, Any]:
    """Scripting, Shoot & edit or Verification: the open steps of that kind."""
    require_perm(request, "view")
    return _call(lambda: service.work_page(brand, kind, _page(page), _now()))


@instagram.get("/ideas")
def ideas(
    request: Request, brand: str = "all", archived: str = "", page: str = "0"
) -> dict[str, Any]:
    """The idea bank, a page at a time."""
    require_perm(request, "view")
    return _call(lambda: service.ideas_page(brand, archived == "1", _page(page), _now()))


@instagram.get("/posts/{post_id}")
def post(request: Request, post_id: str) -> dict[str, Any]:
    """One post with its words, steps, warnings and history."""
    require_perm(request, "view")
    return _call(lambda: service.post_page(post_id, _now()))


@instagram.get("/lists")
def lists(request: Request) -> dict[str, Any]:
    """The team's lists, lead times and days off."""
    require_perm(request, "view")
    return _call(lambda: service.lists_page(_now()))


# ------------------------------------------------------------------------------------------ saves
@instagram.post("/posts")
def create_post(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Put a post in the calendar with its six steps."""
    user = require_perm(request, "view")
    out = _call(lambda: service.create_post(body, _who(user), _now()))
    p = out["post"]
    audit(user, "instagram.post_create", "ig_post", p["id"], p["brand"], summary=p["title"][:120])
    return out


@instagram.patch("/posts/{post_id}")
def update_post(request: Request, post_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Change a post's fields or date, tick a warning as read, or archive it."""
    user = require_perm(request, "view")
    out = _call(lambda: service.update_post(post_id, body, _who(user), _now()))
    p = out["post"]
    fields = ", ".join(sorted(k for k in body if k != "version"))[:200]
    audit(user, "instagram.post_change", "ig_post", p["id"], p["brand"], summary=fields)
    return out


@instagram.patch("/posts/{post_id}/steps/{step}")
def save_step(
    request: Request, post_id: str, step: str, body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Mark a step Done, Skipped or To do, give it an owner or a date."""
    user = require_perm(request, "view")
    out = _call(lambda: service.save_step(post_id, step, body, _who(user), _now()))
    p = out["post"]
    audit(user, "instagram.step_change", "ig_post", p["id"], p["brand"], summary=step)
    return out


@instagram.post("/posts/{post_id}/send-back")
def send_back(request: Request, post_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Verification sends the post back to Script or Editing with a note."""
    user = require_perm(request, "view")
    out = _call(lambda: service.send_back(post_id, body, _who(user), _now()))
    p = out["post"]
    audit(
        user,
        "instagram.send_back",
        "ig_post",
        p["id"],
        p["brand"],
        summary=str(body.get("to"))[:20],
    )
    return out


@instagram.post("/ideas")
def create_idea(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Add an idea to the bank."""
    user = require_perm(request, "view")
    out = _call(lambda: service.create_idea(body, _who(user), _now()))
    i = out["idea"]
    audit(user, "instagram.idea_create", "ig_idea", i["id"], _brand(i), summary=i["title"][:120])
    return out


@instagram.patch("/ideas/{idea_id}")
def update_idea(request: Request, idea_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Change an idea, or archive / bring it back."""
    user = require_perm(request, "view")
    out = _call(lambda: service.update_idea(idea_id, body, _who(user), _now()))
    i = out["idea"]
    fields = ", ".join(sorted(k for k in body if k != "version"))[:200]
    audit(user, "instagram.idea_change", "ig_idea", i["id"], _brand(i), summary=fields)
    return out


@instagram.put("/lists")
def save_lists(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Save the team's purposes, pillars, formats, lead times or days off."""
    user = require_perm(request, "view")
    out = _call(lambda: service.save_lists(body, _who(user), _now()))
    audit(
        user, "instagram.lists_save", "ig_list", "lists", "", summary=", ".join(sorted(body))[:200]
    )
    return out

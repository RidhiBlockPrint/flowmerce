"""This week's ideas on Instagram > Content: showing them, and what a person does with one (owner,
22 Dec 2026; docs/plans/instagram-content-engine.md, section 3).

  * Approve makes the post in one press: its Idea step is Done, its notes carry why, for whom and
    the links, and Flowmerce starts writing its script (script.py). The post's id comes from the
    idea's, so a double press, or two people, make one post;
  * Change and "Add a suggestion" are saves of the idea itself; a changed idea stays when new ones
    come, with the day it was given, even when new ones came while it was being changed;
  * Pass puts it away with an optional reason, which the next read is told. "Bring back" in the
    archive makes it an ordinary idea of the team's.

Error strategy: loud: an approval or change that did not save (naming the idea and what to do), an
idea somebody else changed first, a past date. Quiet: the SQL file not run yet comes back inside the
answer (available false, naming the file), logged, and the rest of Content works as before.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime
from typing import Any, Final

from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import (
    data,
    engine,
    engine_budget,
    engine_data,
    pack_data,
    script,
    script_data,
    script_service,
    service,
    workflow,
)
from .config import BRANDS, TEAM_TIMEZONE
from .service import InputError
from .side_by_side import together

log = logging.getLogger(__name__)

Row = dict[str, Any]
POST_TIME: Final = "10:00"  # the New post form's own default; the team moves it on the post
TEAMS_SOURCE: Final = "team"  # as the New idea form saves it
EXTRA_LIMITS: Final = {"who_for": 500, "suggestion": 1000}


# --------------------------------------------------------------------------------------- the page
def content_page(brand: str, now: datetime) -> dict[str, Any]:
    """Content with this week's ideas, still one answer: they come as `engine` inside the ideas
    column, which the page files and refreshes with it."""
    columns, part = together(
        lambda: service.content_page(brand, now), lambda: _engine_part(brand, now)
    )
    if part["available"]:
        part["ideas"] = _with_good_days(part["ideas"], columns["ideas"])
    return {**columns, "ideas": {**columns["ideas"], "engine": part}}


def _engine_part(brand: str, now: datetime) -> dict[str, Any]:
    stores = service._stores(brand)
    monday = engine.monday_of(now)
    try:
        week, ideas, open_scripts, packs = together(
            lambda: engine_data.week(stores[0]["workspace_id"], monday),
            lambda: engine_data.open_ideas([s["id"] for s in stores]),
            lambda: _open_scripts(stores[0]["workspace_id"]),
            lambda: _owed_packs(now),
        )
    except SupabaseError as e:
        if not engine_data.not_set_up(e):
            raise
        log.warning("Instagram ideas: not set up yet (%s)", e.message)
        return {"available": False, "why": f"Run {engine_data.SQL_FILE} in Supabase, then reload."}
    running = engine.is_running(week, now)
    return {
        "available": True,
        "week": monday.isoformat(),
        "running": running,
        "ready": bool(week and week["state"] == engine_data.READY),
        "finished_at": (week or {}).get("finished_at"),
        "error": None if running else _failure(week),
        "left_out": len((week or {}).get("dropped") or []),
        "notes": (week or {}).get("notes") or [],
        "cannot_read": _why_not(packs + script.promised_usd(open_scripts, now)),
        "budget": engine_budget.state(),
        "ideas": [{**i, "brand": service._brand_of(i["store_id"])} for i in ideas],
        "scripts": script_service.open_part(open_scripts, stores, now),
    }


def _open_scripts(workspace_id: str) -> list[Row]:
    """The posts whose script waits for somebody; none, and logged, when they cannot be read."""
    try:
        return script_data.open_scripts(workspace_id)
    except SupabaseError as e:
        log.warning("Instagram ideas: the scripts were not read (%s)", e.message)
        return []


def _owed_packs(now: datetime) -> float:
    """The money kept for final packs; 0, and logged, when it cannot be read (the press asks
    again)."""
    try:
        return pack_data.owed_usd(now)
    except SupabaseError as e:
        log.warning("Instagram ideas: the final packs were not read (%s)", e.message)
        return 0.0


def _failure(week: Row | None) -> str | None:
    if week is None or week["state"] == engine_data.READY:
        return None
    return str(week.get("error") or engine.CUT_OFF)


def _why_not(promised: float) -> str:
    """Why a read cannot be started now, for the button; '' when it can."""
    try:
        engine.check_can_read(promised)
    except HttpError as e:
        return str(e.message)
    return ""


def _with_good_days(ideas: list[Row], frame: Row) -> list[Row]:
    """An idea that waited so long that its steps would start late gets the next free day, shown but
    not stored: Approve sends back the day the person saw. An idea somebody changed or commented on
    keeps the day the card showed then (both saves carry it), however short the notice, until that
    day has passed."""
    today = date.fromisoformat(frame["today"])
    on_time = service._on_time(frame, today)
    late = {
        i["id"]
        for i in ideas
        if _day_of(i, today) < today
        or (int(i["version"]) == 1 and not on_time(_day_of(i, today), str(i["format"])))
    }
    if not late:
        return ideas
    taken = {
        b: [str(i["proposed_day"]) for i in ideas if i["brand"] == b and i["id"] not in late]
        for b in BRANDS
    }
    days = {b: engine.posting_days(b, frame, taken[b]) for b in {i["brand"] for i in ideas}}
    out = []
    for i in ideas:
        if i["id"] in late and (day := days[i["brand"]].free_day(str(i["format"]))):
            days[i["brand"]].taken.add(day.isoformat())
            i = {**i, "proposed_day": day.isoformat()}
        out.append(i)
    return out


def _day_of(idea: Row, today: date) -> date:
    return date.fromisoformat(str(idea["proposed_day"])) if idea.get("proposed_day") else today


# ------------------------------------------------------------------------------ what a person does
def approve(idea_id: str, body: Row, by: str, now: datetime) -> dict[str, Any]:
    """Make the idea's post on the day the person saw; {post_id, brand, title, publish_day}. Pressed
    again it answers the same post, and finishes one that was not stored the first time."""
    idea = _engine_idea(idea_id)
    if idea["engine_state"] == engine_data.APPROVED and idea.get("post_id"):
        return _approved(idea, str(idea["post_id"]))
    _must_be(idea, (engine_data.PROPOSED, engine_data.APPROVED))
    frame = service._frame(service._stores("all"), now)
    post = _post_request(idea, body, frame)
    first = False  # whether this press is the one that approved it
    if idea["engine_state"] == engine_data.PROPOSED:
        chosen = {"engine_state": engine_data.APPROVED, "proposed_day": post["publish_day"]}
        saved = _claim(idea, body, chosen, by)
        if saved is None:  # the same press twice, or a colleague's: go on with theirs
            idea = _engine_idea(idea_id)
            if idea["engine_state"] != engine_data.APPROVED:
                raise service._conflict("idea", idea)
            if idea.get("post_id"):
                return _approved(idea, str(idea["post_id"]))
            post = _post_request(idea, {"publish_day": idea["proposed_day"]}, frame)
        else:
            idea, first = {**idea, **chosen}, True
    title = idea["title"][:60]
    service._then_write(
        lambda: _add_post(post, frame, by),
        f"{title}: approved, but its post could not be stored. Press Approve again to add it.",
    )
    service._then_write(
        lambda: engine_data.link_post(idea["id"], post["id"]),
        f"{title}: its post is in the calendar, but the idea is still on the list. Press Approve "
        "again to clear it; no second post is made.",
    )
    if first:
        service._then_write(
            lambda: data.add_history(
                idea["workspace_id"], "idea", idea["id"], {"approved": True}, by
            ),
            f"{title}: approved and in the calendar; only its history line could not be stored.",
        )
    return _approved({**idea, "proposed_day": post["publish_day"]}, post["id"])


def approve_and_write(idea_id: str, body: Row, by: str, now: datetime) -> dict[str, Any]:
    """Approve, then have the post's script written in the background (part B). `no_script` says why
    it was not started ('' when it was): the approval stands, and the post offers it again."""
    out = approve(idea_id, body, by, now)
    return {**out, "no_script": script.start_for_new_post(out["post_id"], by, now)}


def _add_post(post: Row, frame: Row, by: str) -> None:
    service._insert_post(post, frame, by, done=("idea",))


def pass_on(idea_id: str, body: Row, by: str) -> dict[str, Any]:
    """Put a proposed idea away, with an optional reason the next read is told."""
    idea = _engine_idea(idea_id)
    if idea["engine_state"] == engine_data.PASSED:
        return {"id": idea["id"], "brand": service._brand_of(idea["store_id"])}
    _must_be(idea, (engine_data.PROPOSED,))
    reason = service._text(body.get("reason"), "reason", 500)
    values = {"engine_state": engine_data.PASSED, "pass_reason": reason, "archived": True}
    if _claim(idea, body, values, by) is None:
        raise service._conflict("idea", _engine_idea(idea_id))
    data.add_history(idea["workspace_id"], "idea", idea["id"], {"passed": True}, by, reason or None)
    return {"id": idea["id"], "brand": service._brand_of(idea["store_id"])}


def change_idea(idea_id: str, body: Row, by: str, now: datetime) -> dict[str, Any]:
    """A save of any idea while the engine is on: who it is for, the suggestion and the date too;
    a passed idea brought back becomes one of the team's own."""
    extra: Row = {
        k: service._text(body[k], k, limit) for k, limit in EXTRA_LIMITS.items() if k in body
    }
    if "proposed_day" in body:
        extra["proposed_day"] = _not_past(body["proposed_day"], now).isoformat()
    extra |= _state_after_change(_state(idea_id), body)
    return service.update_idea(idea_id, body, by, now, extra)


# --------------------------------------------------------------------------------------- helpers
def _engine_idea(idea_id: str) -> Row:
    idea = engine_data.idea(service._id(idea_id, "idea")) or service._missing("idea", idea_id)
    if not idea["engine_state"]:
        raise InputError("This is one of the team's own ideas: use Put in calendar.")
    return dict(idea)


def _must_be(idea: Row, states: tuple[str, ...]) -> None:
    if idea["engine_state"] not in states:
        raise InputError(f"{idea['title'][:60]} was already put away; reload the page.")


def _state_after_change(state: str | None, body: Row) -> Row:
    """What a person's save does to the idea's place. A proposed idea is named proposed again:
    if new ideas retired it while the person was typing, their change brings it back."""
    if state in (engine_data.PROPOSED, engine_data.RETIRED):
        return {"engine_state": engine_data.PROPOSED, "archived": False}
    if state == engine_data.PASSED and body.get("archived") is False:
        return {"engine_state": None, "source": TEAMS_SOURCE}
    return {}


def _state(idea_id: str) -> str | None:
    """Where one of Flowmerce's ideas stands; None for the team's own."""
    try:
        idea = engine_data.idea(service._id(idea_id, "idea"))
    except SupabaseError as e:
        if not engine_data.not_set_up(e):
            raise
        log.warning("Instagram ideas: not set up yet (%s)", e.message)
        return None
    return idea["engine_state"] if idea else None


def _claim(idea: Row, body: Row, values: Row, by: str) -> Row | None:
    who = {"updated_by": by, "updated_at": data.now_iso()}
    return data.claim_idea(idea["id"], service._version(body), {**values, **who})


def _not_past(value: Any, now: datetime) -> date:
    day = service._day(value, "post date")
    if day < workflow.team_today(now, TEAM_TIMEZONE):
        raise InputError("That post date has passed: choose a later one.")
    return day


def _post_request(idea: Row, body: Row, frame: Row) -> Row:
    """The create-post request of an approved idea, checked before anything is stored."""
    brand = service._brand_of(idea.get("store_id"))
    if brand not in BRANDS:
        raise InputError("Choose Ridhi or Cotton Print Club for this idea first (Change).")
    day = service._day(body.get("publish_day"), "post date")
    if day < date.fromisoformat(frame["today"]):
        raise InputError("That post date has passed: choose a later one.")
    request = {
        "id": str(uuid.uuid5(uuid.UUID(idea["id"]), "post")),
        "idea_id": idea["id"],
        "brand": brand,
        "title": idea["title"],
        "format": idea["format"],
        "purpose": idea["purpose"],
        "publish_day": day.isoformat(),
        "publish_time": POST_TIME,
        "products": idea.get("products") or [],
        "notes": _notes(idea),
    }
    service._post_fields(request, frame, creating=True)
    return request


def _notes(idea: Row) -> str:
    """Why this post is made, for whoever scripts and films it."""
    said = (
        ("What happens", idea.get("description")),
        ("Who it is for", idea.get("who_for")),
        ("Why now", idea.get("why_now")),
        (engine_data.OUR_FIGURE, idea.get("own_figure")),
        ("What similar brands do", idea.get("pattern")),
        ("What we do differently", idea.get("difference")),
        ("The team's suggestion", idea.get("suggestion")),
        (engine_data.SOURCES, "\n".join(s["url"] for s in idea.get("sources") or [])),
    )
    text = "\n\n".join(f"{label}: {words}" for label, words in said if words)
    return text[: service.TEXT_LIMITS["notes"]]


def _approved(idea: Row, post_id: str) -> dict[str, Any]:
    return {
        "post_id": post_id,
        "brand": service._brand_of(idea["store_id"]),
        "title": idea["title"],
        "publish_day": str(idea["proposed_day"]),
    }

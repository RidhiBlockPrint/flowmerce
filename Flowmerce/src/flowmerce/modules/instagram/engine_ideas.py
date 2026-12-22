"""This week's ideas on Instagram > Content: showing them, and what a person does with one (owner,
22 Dec 2026; docs/plans/instagram-content-engine.md, section 3).

  * Approve makes the post in one press: its Idea step is Done, its notes carry why, for whom and
    the links, and Flowmerce starts writing its script (script.py). The post's id comes from the
    idea's, so a double press, or two people, make one post. A post that Fill month put on that
    day and nobody touched is filled in instead (owner, 22 Dec 2026;
    docs/plans/instagram-content-planner-fixes.md, 3.2);
  * Change and "Add a suggestion" are saves of the idea itself; a changed idea stays when new ones
    come, with the day it was given, even when new ones came while it was being changed;
  * Pass puts it away with an optional reason, which the next read is told. "Bring back" in the
    archive makes it an ordinary idea of the team's.

An untouched idea keeps its day while its script can still be on time; after that it is shown on the
next open day of the weekly series with its format, or as too late. The page also carries each
store's next days, the focus of the coming months, and why a store with a full calendar gets none.

Error strategy: loud: an approval or change that did not save (naming the idea and what to do), an
idea somebody else changed first, a past date. Quiet: the SQL file not run yet comes back inside the
answer (available false, naming the file), logged, and the rest of Content works as before.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta
from typing import Any, Final

from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import (
    data,
    engine,
    engine_budget,
    engine_data,
    engine_inputs,
    focus,
    pack_data,
    script,
    script_data,
    script_service,
    service,
    week_plan,
    week_series,
    workflow,
)
from .config import BRANDS, TEAM_TIMEZONE
from .service import InputError
from .side_by_side import together

log = logging.getLogger(__name__)

Row = dict[str, Any]
POST_TIME: Final = "10:00"  # the New post form's own default; the team moves it on the post
TEAMS_SOURCE: Final = "team"  # as the New idea form saves it
APPROVED_STEPS: Final = ("idea",)  # what an approval closes on the post
EXTRA_LIMITS: Final = {"who_for": 500, "suggestion": 1000}


# --------------------------------------------------------------------------------------- the page
def content_page(brand: str, now: datetime) -> dict[str, Any]:
    """Content with this week's ideas, still one answer: they come as `engine` inside the ideas
    column, which the page files and refreshes with it."""
    columns, read = together(lambda: service.content_page(brand, now), lambda: _reads(now))
    frame = columns["ideas"]
    if read is None:
        why = f"Run {engine_data.SQL_FILE} in Supabase, then reload."
        return {**columns, "ideas": {**frame, "engine": {"available": False, "why": why}}}
    return {**columns, "ideas": {**frame, "engine": _engine_part(brand, read, frame, now)}}


def _reads(now: datetime) -> tuple[Row | None, engine_inputs.Ahead, list[Row], float] | None:
    """The week's row, what is planned, the scripts waiting and the money for final packs; None
    while the engine's SQL file is not run."""
    workspace = data.store(BRANDS[0])["workspace_id"]
    today = workflow.team_today(now, TEAM_TIMEZONE)
    try:
        week, seen, scripts, packs = together(
            lambda: engine_data.week(workspace, engine.monday_of(now)),
            lambda: engine_inputs.ahead(today),
            lambda: _open_scripts(workspace),
            lambda: _owed_packs(now),
        )
    except SupabaseError as e:
        if not engine_data.not_set_up(e):
            raise
        log.warning("Instagram ideas: not set up yet (%s)", e.message)
        return None
    return week, seen, scripts, packs


def _engine_part(brand: str, read: Any, frame: Row, now: datetime) -> dict[str, Any]:
    week, seen, open_scripts, packs = read
    stores = service._stores(brand)
    monday, today = engine.monday_of(now), date.fromisoformat(frame["today"])
    running = engine.is_running(week, now)
    need = engine.needs(seen, frame, monday, today)
    promised = packs + script.promised_usd(open_scripts, now)
    ideas = [{**i, "brand": service._brand_of(i["store_id"])} for i in seen.ideas]
    shown = [b for b in BRANDS if data.store(b)["id"] in {s["id"] for s in stores}]
    return {
        "available": True,
        "week": monday.isoformat(),
        "running": running,
        "ready": bool(week and week["state"] == engine_data.READY),
        "studied": bool(week and _is_read(week) and week["cost_usd"]),
        "rewriting": running and week is not None and engine.is_rewrite(week),
        "finished_at": (week or {}).get("finished_at") or (week or {}).get("started_at"),
        "error": None if running else _failure(week),
        "left_out": len((week or {}).get("dropped") or []),
        "notes": (week or {}).get("notes") or [],
        "cannot_read": _why_not(promised, need),
        "budget": engine_budget.state(len(need.stores)),
        "stores": _next_ideas(shown, seen, frame, monday, bool(week) and _is_read(week)),
        "no_focus": seen.no_focus,
        "ideas": _with_good_days([i for i in ideas if i["brand"] in shown], seen, frame, monday),
        "scripts": script_service.open_part(open_scripts, stores, now),
    }


def _is_read(week: Row) -> bool:
    return bool(week["state"] == engine_data.READY)


def _next_ideas(
    brands: list[str], seen: engine_inputs.Ahead, frame: Row, monday: date, read: bool
) -> dict[str, Row]:
    """For each store: when its next ideas are written and for which days, or why there are none,
    and the focus of every month from this one to the one after those days."""
    today = date.fromisoformat(frame["today"])
    reading = monday + timedelta(days=7) if read else monday
    need = engine.needs(seen, frame, reading, max(reading, today))
    out = {}
    for b in brands:
        days = [d.day for d in need.stores.get(b, [])]
        month = (days[0] if days else _next_week(b, seen, frame, reading)).replace(day=1)
        out[b] = {
            "reading": reading.isoformat(),
            "days": [d.isoformat() for d in days],
            "why_not": need.why_not.get(b, ""),
            "month": f"{month:%Y-%m}",
            "focus": [focus.shown(b, m, seen.focus) for m in _months(today, _after(month))],
        }
    return out


def _next_week(brand: str, seen: engine_inputs.Ahead, frame: Row, reading: date) -> date:
    """The week a store that needs nothing now gets ideas for next."""
    store = engine_inputs.calendar(brand, seen, frame)
    opens = week_plan.next_open_week(store, reading, seen.until)
    return opens[1] if opens else reading + week_plan.FIRST_WEEK * week_plan.A_WEEK


def _months(first: date, last: date) -> list[date]:
    """The first day of every month from `first`'s to `last`."""
    month, out = first.replace(day=1), []
    while month <= last:
        out.append(month)
        month = _after(month)
    return out


def _after(month: date) -> date:
    return (month + timedelta(days=31)).replace(day=1)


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
    """Why the week's read, or writing one store's ideas again, did not finish."""
    if week is None:
        return None
    if _is_read(week):
        return week.get("error") or (engine.REWRITE_CUT_OFF if engine.is_rewrite(week) else None)
    return str(week.get("error") or engine.CUT_OFF)


def _why_not(promised: float, need: engine.Needs) -> str:
    """Why a read cannot be started now, for the button; '' when it can."""
    if not need.stores:
        return " ".join(need.why_not.values())
    try:
        engine.check_can_read(promised, engine_budget.read_kinds(len(need.stores)))
    except HttpError as e:
        return str(e.message)
    return ""


def _with_good_days(
    ideas: list[Row], seen: engine_inputs.Ahead, frame: Row, monday: date
) -> list[Row]:
    """Each idea with the day to show. One whose script could no longer be on time gets the next
    open day of the weekly series with its format, shown but not stored: Approve sends back the day
    the person saw. Without such a day it is marked `too_late`. An idea somebody changed or
    commented on keeps the day the card showed then (both saves carry it), however short the notice,
    until that day has passed."""
    today = date.fromisoformat(frame["today"])
    script_on_time = service.script_on_time(frame)

    def is_late(i: Row) -> bool:
        day = _day_of(i, today)
        too_short = not script_on_time(day, str(i["format"]), today)
        return day < today or (int(i["version"]) == 1 and too_short)

    late = [i for i in ideas if is_late(i)]
    held = {(i["brand"], str(i["proposed_day"])) for i in ideas if i not in late}
    moved: dict[str, Row] = {}
    for i in late:
        brand = i["brand"]
        calendar = engine_inputs.calendar(brand, seen, frame)
        day = week_plan.later_day(
            calendar, str(i["format"]), monday, today, {d for b, d in held if b == brand}
        )
        held.add((brand, str(day)))
        moved[i["id"]] = {**i, "proposed_day": day.isoformat()} if day else {**i, "too_late": True}
    return [moved.get(i["id"], i) for i in ideas]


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
    post_id = service._then_write(
        lambda: _add_post(post, frame, by),
        f"{title}: approved, but its post could not be stored. Press Approve again to add it.",
    )
    service._then_write(
        lambda: engine_data.link_post(idea["id"], post_id),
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
    return _approved({**idea, "proposed_day": post["publish_day"]}, post_id)


def approve_and_write(idea_id: str, body: Row, by: str, now: datetime) -> dict[str, Any]:
    """Approve, then have the post's script written in the background (part B). `no_script` says why
    it was not started ('' when it was): the approval stands, and the post offers it again."""
    out = approve(idea_id, body, by, now)
    return {**out, "no_script": script.start_for_new_post(out["post_id"], by, now)}


def _add_post(post: Row, frame: Row, by: str) -> str:
    """Store an approved idea's post; its id. A post Fill month made for that day and nobody touched
    is filled in, the one with the idea's format first; otherwise a new post is made."""
    if there := _filled_in(post, frame, by) or _filled_in(post, frame, by):
        return there  # the second look finds the post another press filled in meanwhile
    return service._insert_post(post, frame, by, done=APPROVED_STEPS)


def _filled_in(post: Row, frame: Row, by: str) -> str | None:
    """The id of the post Fill month made that now holds the idea; None when there is none, or when
    somebody took it first. The untouched posts are read before the idea's own: a press that fills
    one in between is then seen, and no second one is filled."""
    waiting = _waiting_post(post)
    fill = data.post_of_idea(post["idea_id"]) or waiting
    if fill is None or fill["id"] == post["id"]:
        return None
    worked_on = int(fill["version"]) > week_series.AS_FILLED + 1
    if worked_on or service.fill_in_post(fill["id"], post, frame, by, APPROVED_STEPS):
        return str(fill["id"])
    return None


def _waiting_post(post: Row) -> Row | None:
    brand, day = post["brand"], date.fromisoformat(post["publish_day"])
    there = data.days_held([data.store(brand)["id"]], day, day)
    waiting = [p for p in there if week_series.is_untouched(p, brand)]
    return min(waiting, key=lambda p: (p["format"] != post["format"], p["id"]), default=None)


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
    """Why this post is made, for whoever scripts and films it. The team's own plan has no link."""
    sources = idea.get("sources") or []
    said = (
        ("What happens", idea.get("description")),
        ("Who it is for", idea.get("who_for")),
        ("Why now", idea.get("why_now")),
        (engine_data.OUR_FIGURE, idea.get("own_figure")),
        ("What similar brands do", idea.get("pattern")),
        ("What we do differently", idea.get("difference")),
        ("The team's suggestion", idea.get("suggestion")),
        (engine_data.SOURCES, "\n".join(url for s in sources if (url := s.get("url")))),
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

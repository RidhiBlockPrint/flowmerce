"""The Instagram pages' answers and saves (plan: docs/plans/instagram-calendar.md, section 2).

Each page opening is one request, so each answer carries what the page needs: its rows plus the
team's lists, lead times, days off, the Team list and today's date in team time ("the frame").
The frame is read once per request: a save checks its input against it and answers with it.
The current moment is passed in by the route, so the rules can be tested at any date.

Errors (owner rule, 7 Dec 2026):
  * loud: a bad input (InputError, with what to do), a save from an older copy (refused, naming who
    changed it first), and a write that fails after its claim (the post named, what was saved and
    what to do next);
  * quiet, logged: missing list/setting tables (starting values), an unreadable Team list (nobody to
    pick), unreadable stored days off or lead times (Sunday off, 0 days), unreadable Ads claims
    (nothing counts as confirmed, so the warnings show more, never less).
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Final
from zoneinfo import ZoneInfo

from ..shipping.supabase import Page, SupabaseError
from . import (
    brief_data,
    checks,
    data,
    engine_data,
    people,
    week_series,
    work_tasks,
    workflow,
)
from .config import (
    BRANDS,
    TEAM_TIMEZONE,
    content_engine_on,
    creator_work_on,
    day_plan_on,
    edit_brief_on,
    new_look_on,
    scripts_on,
    stage_panel_on,
    storefront,
    work_page_on,
)
from .side_by_side import together

log = logging.getLogger(__name__)

# Every long Instagram list shows 15 rows a page (owner, 21 Dec 2026: "10 or 15 items").
PAGE_SIZE: Final = 15
# Today shows at most this many late steps, most recent first, and says how many there are in all.
LATE_SHOWN: Final = 200
WORK_PAGES: Final = {
    "scripting": ("script",),
    "shoot": ("shoot", "editing"),
    "verification": ("verification",),
}
TEXT_LIMITS: Final = {
    "title": 300,
    "pillar": 60,
    "hook": 1000,
    "script": 5000,
    "shot_list": 5000,
    "voiceover": 5000,
    "on_screen_text": 2000,
    "caption": 5000,
    "cta": 300,
    "hashtags": 500,
    "audio": 300,
    "alt_text": 1000,
    "notes": 5000,
    "props": 1000,  # the calendar sheets' boxes (owner, 18 Dec 2026; sheet-gaps plan)
    "pinned_comment": 1000,
    "edit_prompts": 10000,  # one prompt a shot or slide (owner, 31 Dec 2026)
}
# A post's Story frames (sheet-gaps plan): at most this many, each with words, sticker and picture.
MAX_FRAMES: Final = 10
FRAME_LIMITS: Final = {"text": 500, "sticker": 300, "asset": 300}
IDEA_TEXT_LIMITS: Final = {
    "title": 300,
    "description": 5000,
    "format": 60,
    "pillar": 60,
    "purpose": 60,
    "shoot_needs": 2000,
    "season": 100,
    "source": 100,
}
MAX_LINKS: Final = 10
MAX_HOOKS: Final = 5
WORK_STEP_HORIZON_DAYS: Final = 366
BIO_LINK: Final = "bio_link"  # ig_setting: what each store's bio link was last set to
WEEK_NOT_SET_UP: Final = (
    " A weekly series is saved only after"
    " new-database-sql/instagram_series_best_sellers.sql is run."
)
LIST_KEY: Final = re.compile(r"[a-z0-9_]{1,40}")
COLOUR: Final = re.compile(r"#[0-9a-fA-F]{6}")
WHEN: Final = re.compile(r"\d{2}:\d{2}")
MONTH: Final = re.compile(r"\d{4}-\d{2}")


class InputError(ValueError):
    """A request value that cannot be used; the message says why and what to do."""


# ------------------------------------------------------------------------------------------ pages
def today_page(brand: str, person: str, now: datetime) -> dict[str, Any]:
    """Today: the open steps due up to a week ahead, in Late / Today / This week, for one person
    (their Team id) or everyone ('' or 'all'), each with its open warnings, plus this month's AI
    share per brand. Late work is read apart, so a pile of old steps never pushes today's out;
    `late_total` says how many are late when more than LATE_SHOWN are."""
    stores = _stores(brand)
    store_ids = [s["id"] for s in stores]
    owner = None if person in ("", "all") else _id(person, "person")
    stored = data.settings(stores[0]["workspace_id"])
    frame = _frame(stores, now, stored)
    today = date.fromisoformat(frame["today"])
    until = today + timedelta(days=workflow.TODAY_HORIZON_DAYS)
    extra = _step_dots_read()
    late = data.late_steps(store_ids, today, owner=owner, limit=LATE_SHOWN, post_extra=extra)
    coming = data.open_steps(store_ids, until, since=today, owner=owner, post_extra=extra)
    item = _step_reader(today)
    groups = workflow.today_groups([item(r) for r in late.rows + coming.rows], today)
    month_posts = data.posts_between(store_ids, today.replace(day=1), _month_end(today))
    return {
        **frame,
        **_work_or_today(groups, frame),
        "late_total": late.total or len(late.rows),
        "ai": _ai_by_brand(month_posts, stores),
        "creators": _creator_reminders(stores, owner, today, {**frame, "stored": stored}),
    }


def _work_or_today(
    groups: dict[str, list[dict[str, Any]]], frame: dict[str, Any]
) -> dict[str, Any]:
    """Today's groups as they are; while Work is on, as tasks in plain words with how many there
    are of each kind. What to collect for a shoot is added by props_stock.with_props."""
    if not work_page_on():
        return {"groups": groups}
    tasks = work_tasks.in_words(groups, date.fromisoformat(frame["today"]), frame["days_off"])
    return {"groups": tasks, "kinds": work_tasks.counts(tasks)}


def removed_page(brand: str, page: int) -> dict[str, Any]:
    """Calendar > Removed: the archived posts, the last one removed first."""
    stores = _stores(brand)
    found = data.removed_posts([s["id"] for s in stores], offset=page * PAGE_SIZE, limit=PAGE_SIZE)
    posts = [{**p, "brand": _brand_of(p["store_id"])} for p in found.rows]
    total = found.total or len(posts)
    return {"posts": posts, "total": total, "page": page, "page_size": PAGE_SIZE}


def _step_dots_read() -> str:
    """While the new look is on, the work lists also read each post's steps for its step dots."""
    return data.POST_STEP_DOTS if new_look_on() else ""


def _creator_reminders(
    stores: list[dict[str, Any]], owner: str | None, today: date, frame: Mapping[str, Any]
) -> dict[str, list[dict[str, Any]]] | None:
    """Part 2's Creators group (docs/plans/instagram-creators.md, 2.5), read apart from the steps
    so it never pushes them off the page; None while INSTAGRAM_CREATOR_WORK is off. The settings
    already read for the page carry the team's timings, so they are not read twice."""
    if not creator_work_on():
        return None
    from . import collab_service  # part 2 builds on this module, so it is imported here

    return collab_service.today_groups(
        stores, owner, today, {"days_off": frame["days_off"], "stored": frame["stored"]}
    )


def calendar_page(brand: str, month: str, now: datetime) -> dict[str, Any]:
    """One month: its posts with their steps, and the steps of later posts that fall in it (for
    "All work"), the purpose mix and the AI share of the month's posts."""
    first = _month_start(month)
    last = _month_end(first)
    stores = _stores(brand)
    frame = _frame(stores, now)
    today = date.fromisoformat(frame["today"])
    reach = max(max(v.values()) for v in frame["lead_times"].values())
    rows = data.posts_between([s["id"] for s in stores], first, last + timedelta(days=reach))
    posts = [_post_brief(p, today) for p in rows]
    in_month = [p for p in posts if first.isoformat() <= p["publish_day"] <= last.isoformat()]
    return {
        **frame,
        "month": first.isoformat()[:7],
        "posts": posts,
        "mix": workflow.purpose_mix(in_month),
        "counts": workflow.month_counts(in_month),
        "ai": _ai_by_brand(in_month, stores),
    }


def work_page(brand: str, kind: str, page: int, now: datetime) -> dict[str, Any]:
    """Scripting, Shoot & edit or Verification: the open steps of that kind, soonest first."""
    _work_steps(kind)
    stores = _stores(brand)
    frame = _frame(stores, now)
    return {**frame, **_work_part(stores, frame, kind, page)}


def ideas_page(brand: str, archived: bool, page: int, now: datetime) -> dict[str, Any]:
    """A page of the idea bank: the brand's ideas and those for both brands (every idea on All)."""
    stores = _stores(brand)
    frame = _frame(stores, now)
    return {**frame, **_ideas_part(stores, archived, page)}


def content_page(brand: str, now: datetime) -> dict[str, Any]:
    """Content (owner, 21 Dec 2026; docs/plans/instagram-content-board.md): the first page of the
    idea bank and of each work list, as one answer. The frame is read once; each column comes back
    shaped exactly as its own address answers it, so the page files it there and pages it alone."""
    stores = _stores(brand)
    frame = _frame(stores, now)
    ideas, *work = together(
        lambda: _ideas_part(stores, False, 0),
        *(lambda k=kind: _work_part(stores, frame, k, 0) for kind in WORK_PAGES),
    )
    columns = {"ideas": ideas, **dict(zip(WORK_PAGES, work, strict=True))}
    return {key: {**frame, **part} for key, part in columns.items()}


def _work_steps(kind: str) -> tuple[str, ...]:
    steps = WORK_PAGES.get(kind)
    if steps is None:
        raise InputError(f"Unknown work list '{kind}': use scripting, shoot or verification.")
    return steps


def _work_part(
    stores: list[dict[str, Any]], frame: dict[str, Any], kind: str, page: int
) -> dict[str, Any]:
    """One page of a work list's open steps, soonest first, without the frame."""
    today = date.fromisoformat(frame["today"])
    found = data.open_steps(
        [s["id"] for s in stores],
        today + timedelta(days=WORK_STEP_HORIZON_DAYS),
        _work_steps(kind),
        offset=page * PAGE_SIZE,
        limit=PAGE_SIZE,
        post_extra=_step_dots_read(),
    )
    items = [_step_reader(today)(r) for r in found.rows]
    total = found.total or len(items)
    return {"kind": kind, "items": items, "total": total, "page": page, "page_size": PAGE_SIZE}


def _ideas_part(stores: list[dict[str, Any]], archived: bool, page: int) -> dict[str, Any]:
    """One page of the idea bank, newest change first, without the frame."""
    found = _bank(stores, archived, page)
    ideas = [{**i, "brand": _brand_of(i.get("store_id"))} for i in found.rows]
    total = found.total or len(ideas)
    return {"ideas": ideas, "total": total, "page": page, "page_size": PAGE_SIZE}


def _bank(stores: list[dict[str, Any]], archived: bool, page: int) -> Page:
    """The idea bank's rows. The content engine's own ideas are shown above the board instead
    (engine_ideas.py): off, none of them is in the bank; on, the passed ones are in the archive."""

    def read(also: list[tuple[str, str]]) -> Page:
        return data.ideas(
            stores[0]["workspace_id"],
            stores[0]["id"] if len(stores) == 1 else None,
            archived=archived,
            offset=page * PAGE_SIZE,
            limit=PAGE_SIZE,
            also=also,
        )

    if not content_engine_on():
        return read(engine_data.TEAMS_ONLY)
    try:
        return read(engine_data.ARCHIVE_ONLY if archived else engine_data.BANK_ONLY)
    except SupabaseError as e:
        if not engine_data.not_set_up(e):
            raise
        log.warning("Instagram: %s is not run yet; Content works without it.", engine_data.SQL_FILE)
        return read(engine_data.TEAMS_ONLY)


def post_page(post_id: str, now: datetime) -> dict[str, Any]:
    """One post: every field, its steps with their flags, the open brand-rule warnings, a safe new
    post date while it is at risk, and its history."""
    return _post_answer(_id(post_id, "post"), _frame(_stores("all"), now))


def lists_page(now: datetime) -> dict[str, Any]:
    """Lists: the team's purposes, pillars and formats, lead times, days off and their version."""
    return _frame(_stores("all"), now)


def _post_answer(post_id: str, frame: dict[str, Any]) -> dict[str, Any]:
    post = data.post(post_id) or _missing("post", post_id)
    today = date.fromisoformat(frame["today"])
    brief = _post_brief(post, today)
    return {
        **frame,
        "post": {**brief, **_post_words(post), "move_to": _move_to(brief, frame, today)},
        "warnings": checks.open_warnings(post, checks.confirmed_for(brief["brand"])),
        "history": data.history([post["id"]]),
        **_edit_brief(post),
    }


def _edit_brief(post: dict[str, Any]) -> dict[str, Any]:
    """Whether a Reel has an edit brief, for the box on the post (brief.py answers the rest when it
    is opened). Nothing while the switch is off; a read that fails only leaves the state empty."""
    if not edit_brief_on() or post["format"] != "reel":
        return {}
    try:
        newest = next(iter(brief_data.versions(post["id"])), None)
    except SupabaseError as e:
        log.warning("Instagram: a post's edit briefs could not be read (%s)", e.state)
        newest = None
    keys = ("version", "state")
    return {"edit_brief": {k: newest[k] for k in keys} if newest else {}}


def _move_to(post: dict[str, Any], frame: dict[str, Any], today: date) -> str | None:
    """While a post is at risk: the first later post date that gives its open steps their lead
    times (plan 2.1), offered on the post; None otherwise."""
    if not post["at_risk"]:
        return None
    day = workflow.earliest_safe_day(
        post["steps"], today, lambda d: _due_dates(d, post["format"], frame)
    )
    return day.isoformat() if day and day.isoformat() > post["publish_day"] else None


# ------------------------------------------------------------------------------------------ saves
def create_post(body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """A new post with its six steps, due dates counted back from the post date. Its id comes from
    the page, so the same click saved twice gives one post."""
    frame = _frame(_stores("all"), now)
    return _post_answer(_insert_post(body, frame, by), frame)


def fill_month(body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Fill a month from the brand's weekly series (week_series.py): one Idea-stage post per series
    on each matching day after today that does not have it yet. With `write` false it only counts
    (the page shows the count before the team confirms). Pressing it twice adds nothing twice."""
    store = _one_store(body.get("brand"))
    brand = str(body["brand"])
    first = _month_start(str(body.get("month") or ""))
    frame = _frame(_stores("all"), now)
    series = frame["week_series"][brand]
    if not series:
        raise InputError("Set up this brand's weekly series on Instagram > Lists first.")
    today = date.fromisoformat(frame["today"])
    days = week_series.fill_days(first, _month_end(first), today)
    if days is None:
        return _filled(brand, first, [], 0, None, written=False)
    plan = week_series.planned_posts(
        brand, series, days, data.posts_between([store["id"]], *days), _on_time(frame, today)
    )
    stored = data.post_ids([p["id"] for p in plan.posts])
    planned = [p for p in plan.posts if p["id"] not in stored]
    written = body.get("write") is True
    for request in planned if written else []:
        _insert_post(request, frame, by)
    return _filled(brand, first, planned, plan.too_soon, days[0], written)


def _on_time(frame: dict[str, Any], today: date) -> Callable[[date, str], bool]:
    """Whether a new post of a format on a day would have no step late at once."""
    return lambda day, fmt: week_series.steps_on_time(_due_dates(day, fmt, frame), today)


def _due_dates(day: date, fmt: str, frame: Mapping[str, Any]) -> dict[str, date]:
    """The automatic step dates of a post of a format on `day`: its lead times counted back in
    working days while the day plan is on (owner, 29 Dec 2026), in plain days otherwise."""
    lead = workflow.lead_times_for(fmt, frame["lead_times"])
    rule = workflow.working_due_dates if day_plan_on() else workflow.due_dates
    return rule(day, lead, frame["days_off"])


def script_on_time(frame: dict[str, Any]) -> Callable[[date, str, date], bool]:
    """Whether the script of a new post of a format on a day would be due `today` or later."""

    def on_time(day: date, fmt: str, today: date) -> bool:
        return _due_dates(day, fmt, frame)["script"] >= today

    return on_time


def _filled(
    brand: str, first: date, planned: list[Any], too_soon: int, from_day: date | None, written: bool
) -> dict[str, Any]:
    return {
        "brand": brand,
        "month": first.isoformat()[:7],
        "added": len(planned),
        "first_day": min((p["publish_day"] for p in planned), default=None),
        "from_day": from_day.isoformat() if from_day else None,
        "too_soon": too_soon,
        "written": written,
    }


def _insert_post(
    body: dict[str, Any], frame: dict[str, Any], by: str, done: tuple[str, ...] = ()
) -> str:
    """Store a new post and its six steps (create_post, fill_month and an approved idea, whose Idea
    step is already `done`); its id. Each step starts with the person sent for it, else with the one
    who usually does it (people.py). With the calmer panel on, a Story's Script starts Skipped
    (workflow.SKIPPED_AT_START)."""
    post_id = _id(body.get("id"), "post")
    store = _one_store(body.get("brand"))
    fields = _post_fields(body, frame, creating=True)
    moment, day = _publish(body, store)
    due = _due_dates(day, fields["format"], frame)
    sent = body.get("owners")
    usual = people.usual(str(body["brand"]), frame)
    owners = {**usual, **(sent if isinstance(sent, dict) else {})}
    calmer = stage_panel_on()
    row = {
        **fields,
        "id": post_id,
        "workspace_id": store["workspace_id"],
        "store_id": store["id"],
        "idea_id": _optional_id(body.get("idea_id"), "idea"),
        "publish_at": moment.isoformat(),
        "publish_day": day.isoformat(),
        "created_by": by,
        "updated_by": by,
    }
    steps = [
        {
            "post_id": post_id,
            "step": s,
            "due_on": due[s].isoformat(),
            "owner_id": _optional_id(owners.get(s), "person"),
            "state": _starting_state(fields["format"], s, calmer, done),
            "done_on": frame["today"] if s in done else None,
            "updated_by": by,
        }
        for s in workflow.STEPS
    ]
    try:
        data.insert_post(row)
    except SupabaseError as e:
        if e.state != "conflict":
            raise
        data.add_missing_steps(steps)  # the same click saved twice: finish the stored post
        return post_id
    _then_write(
        lambda: data.add_missing_steps(steps),
        f"{fields['title'][:60]}: saved, but its steps could not be stored. Press the same button "
        "again to add them.",
    )
    data.add_history(store["workspace_id"], "post", post_id, {"created": fields["title"]}, by)
    return post_id


def fill_in_post(
    post_id: str, body: dict[str, Any], frame: dict[str, Any], by: str, done: tuple[str, ...]
) -> bool:
    """Put an approved idea in a post Fill month made and nobody touched since: its words, format
    and purpose, with steps dated for that format. Its day, time, pillar and people stay; a step
    without a person gets the usual one. False when somebody changed the post meanwhile; pressed
    again it only finishes the steps."""
    fields = _post_fields(body, frame, creating=True)
    values = {
        **fields,
        "idea_id": _optional_id(body.get("idea_id"), "idea"),
        "updated_by": by,
        "updated_at": data.now_iso(),
    }
    post = data.post(post_id)
    if post is None:
        return False
    if post["idea_id"] != values["idea_id"]:
        if data.claim_post(post_id, week_series.AS_FILLED, values) is None:
            return False
        change = {"filled_in": fields["title"]}
        data.add_history(post["workspace_id"], "post", post_id, change, by)
    due = _due_dates(date.fromisoformat(str(post["publish_day"])), fields["format"], frame)
    calmer = stage_panel_on()
    usual = people.usual(str(body["brand"]), frame)
    rows = [
        {
            **_step_row(post_id, {**s, "due_on": due[s["step"]]}, by),
            "owner_id": s.get("owner_id") or usual.get(s["step"]),
            "state": _starting_state(fields["format"], s["step"], calmer, done),
            "done_on": frame["today"] if s["step"] in done else None,
        }
        for s in _with_all_steps(post, frame)["steps"]
    ]
    data.save_steps(rows)
    return True


def _starting_state(fmt: str, step: str, calmer: bool, done: tuple[str, ...]) -> str:
    if step in done:
        return workflow.DONE
    return workflow.starting_state(fmt, step) if calmer else workflow.TODO


def update_post(post_id: str, body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Change a post's fields (title, words, purpose, products, AI flags, "Read" ticks, archive). A
    new post date re-dates the open steps that were not set by hand."""
    post = _post_for_change(post_id)
    store = _store_by_id(post["store_id"])
    frame = _frame(_stores("all"), now)
    post = _with_all_steps(post, frame)
    values = _post_fields(body, frame, creating=False)
    steps: list[dict[str, Any]] = []
    if "publish_day" in body or "publish_time" in body:
        moment, day = _publish({**_when_of(post, store), **body}, store)
        values |= {"publish_at": moment.isoformat(), "publish_day": day.isoformat()}
        fmt = values.get("format") or post["format"]
        steps = workflow.redate(post["steps"], _due_dates(day, fmt, frame))
    if content_engine_on() and values.get("instagram_url"):
        steps = _closed_by_the_link(steps or post["steps"], date.fromisoformat(frame["today"]))
        if _goes_out_now(post, steps):
            values["posted_at"] = now.astimezone(UTC).isoformat()
    if not values:
        raise InputError("Nothing to change: send at least one field of the post.")
    _claim(post, _version(body), {**values, "updated_by": by, "updated_at": data.now_iso()})
    if steps:
        rows = [_step_row(post["id"], s, by) for s in steps]
        _then_write(lambda: data.save_steps(rows), _steps_failed(post["title"], "its steps"))
    data.add_history(store["workspace_id"], "post", post["id"], _changed(values), by)
    return _post_answer(post["id"], frame)


def _closed_by_the_link(steps: list[dict[str, Any]], today: date) -> list[dict[str, Any]]:
    """The post is on Instagram: the Post step and every making step still open are Done (owner, 22
    Dec 2026; content engine, part C). Verification is not: nobody checked it. Skipped stays."""
    open_still = [s for s in workflow.STEPS if s != "verification"]
    closed = {s["step"]: s for s in workflow.closed(steps, open_still, today)}
    return [closed.get(s["step"], s) for s in steps]


def _goes_out_now(post: dict[str, Any], steps: list[dict[str, Any]]) -> bool:
    """Whether these steps close the post's Post step, which was open."""
    before = next(s for s in post["steps"] if s["step"] == workflow.POST_STEP)
    after = next(s for s in steps if s["step"] == workflow.POST_STEP)
    return bool(before["state"] != after["state"])


def save_step(
    post_id: str, step: str, body: dict[str, Any], by: str, now: datetime
) -> dict[str, Any]:
    """Change one step: its state (To do / Done / Skipped), owner, or date (a date set by hand stays
    when the post moves; `due_auto` gives the step its automatic date back)."""
    if step not in workflow.STEPS:
        raise InputError(f"Unknown step '{step}'.")
    post = _post_for_change(post_id)
    store = _store_by_id(post["store_id"])
    frame = _frame(_stores("all"), now)
    post = _with_all_steps(post, frame)
    current = next(s for s in post["steps"] if s["step"] == step)
    row = {**current, **_step_changes(body, post, frame, step)}
    if row == current:
        raise InputError("Nothing to change: send a state, an owner or a date.")
    if step == workflow.POST_STEP and row.get("state") == workflow.DONE:
        values: dict[str, Any] = {"posted_at": now.astimezone(UTC).isoformat()}
    else:
        values = {}
    _claim(post, _version(body), {**values, "updated_by": by, "updated_at": data.now_iso()})
    step_row = _step_row(post["id"], row, by)
    _then_write(
        lambda: data.save_steps([step_row]), _steps_failed(post["title"], f"the {step} step")
    )
    data.add_history(
        store["workspace_id"], "step", post["id"], {"step": step, **_changed(row, current)}, by
    )
    return _post_answer(post["id"], frame)


def send_back(post_id: str, body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Verification sends a post back to Script or Editing with a note; skipped steps stay so.
    With the calmer panel on, the note is required (owner, 18 Dec 2026; decision 5 of
    docs/plans/instagram-post-panel.md), so whoever gets it back knows what to change."""
    post = _post_for_change(post_id)
    store = _store_by_id(post["store_id"])
    to_step = str(body.get("to") or "")
    note = _text(body.get("note"), "note", 2000)
    frame = _frame(_stores("all"), now)
    earliest = workflow.next_working_day(date.fromisoformat(frame["today"]), frame["days_off"])
    try:
        steps = workflow.send_back(post["steps"], to_step, earliest)
    except ValueError as e:
        raise InputError(str(e)) from None
    if not note and stage_panel_on():
        raise InputError(
            f"{post['title'][:60]}: write what to change before sending it back, so whoever gets "
            "it knows what to fix."
        )
    _claim(post, _version(body), {"updated_by": by, "updated_at": data.now_iso()})
    rows = [_step_row(post["id"], s, by) for s in steps]
    _then_write(lambda: data.save_steps(rows), _steps_failed(post["title"], "the reopened steps"))
    data.add_history(store["workspace_id"], "step", post["id"], {"sent_back_to": to_step}, by, note)
    return _post_answer(post["id"], frame)


def create_idea(body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """A new idea (only the title is needed). Its id comes from the page: saved twice, one idea."""
    idea_id = _id(body.get("id"), "idea")
    stores = _stores("all")
    fields = _idea_fields(body, creating=True)
    row = {
        **fields,
        "id": idea_id,
        "workspace_id": stores[0]["workspace_id"],
        "store_id": _idea_store(body.get("brand")),
        "created_by": by,
        "updated_by": by,
    }
    try:
        data.insert_idea(row)
    except SupabaseError as e:
        if e.state != "conflict":
            raise
        return _idea_answer(idea_id)
    data.add_history(stores[0]["workspace_id"], "idea", idea_id, {"created": fields["title"]}, by)
    return _idea_answer(idea_id)


def update_idea(
    idea_id: str,
    body: dict[str, Any],
    by: str,
    now: datetime,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Change an idea's fields, its brand, or archive / bring it back. `extra` holds the content
    engine's own fields, already checked (engine_ideas.change_idea)."""
    stores = _stores("all")
    idea = data.idea(_id(idea_id, "idea")) or _missing("idea", idea_id)
    values = {**_idea_fields(body, creating=False), **(extra or {})}
    if "brand" in body:
        values["store_id"] = _idea_store(body.get("brand"))
    if not values:
        raise InputError("Nothing to change: send at least one field of the idea.")
    saved = data.claim_idea(
        idea["id"], _version(body), {**values, "updated_by": by, "updated_at": data.now_iso()}
    )
    if saved is None:
        raise _conflict("idea", data.idea(idea["id"]) or idea)
    data.add_history(stores[0]["workspace_id"], "idea", idea["id"], _changed(values), by)
    return _idea_answer(idea["id"])


def save_lists(body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Save the team's lists (each kind given in full: a row left out is archived), lead times, days
    off, weekly series and who usually does each step. Anyone with Full access to Instagram may
    (owner's decision 6). The save carries the lists' version it was read at, so a save from an
    older copy never archives a newer item."""
    stores = _stores("all")
    workspace = stores[0]["workspace_id"]
    frame = _frame(stores, now)
    rows = [
        r
        for kind in _starting_lists()
        if kind in body
        for r in _list_rows(kind, body[kind], frame, workspace, by)
    ]
    lead = _lead_times(body["lead_times"]) if "lead_times" in body else None
    off = _days_off(body["days_off"]) if "days_off" in body else None
    week = _week(body["week_series"], _lists_after(body, frame)) if "week_series" in body else None
    usual = (
        people.checked(body[people.SETTING], frame[people.SETTING], frame["people"])
        if people.SETTING in body
        else None
    )
    settings = _settings_sent(lead, off, week, usual)
    if not rows and not settings:
        raise InputError(
            "Nothing to save: send a list, the lead times, the days off, the weekly series or who "
            "usually does each step."
        )
    if not data.claim_lists(workspace, _lists_version(body), by):
        who = data.settings(workspace).get("lists", {}).get("updated_by") or "someone"
        raise SupabaseError(
            "conflict", f"The lists were saved by {who} a moment ago: reload them, then try again."
        )
    _then_write(
        lambda: _write_lists(workspace, rows, settings, by),
        "The lists could not be stored (part may be saved). Reload them, check and save again."
        + (WEEK_NOT_SET_UP if week is not None else ""),
    )
    data.add_history(
        workspace, "list", "lists", {"saved": sorted(k for k in body if k != "lists_version")}, by
    )
    return {**frame, **_list_parts(workspace)}


def _write_lists(
    workspace: str, rows: list[dict[str, Any]], settings: Mapping[str, Any], by: str
) -> None:
    """Store each setting that was sent, then the list rows."""
    for key, value in settings.items():
        data.save_setting(workspace, key, value, by)
    if rows:
        data.save_list_items(rows)


def _settings_sent(lead: Any, off: list[int] | None, week: Any, usual: Any) -> dict[str, Any]:
    """The settings that were sent (None = not sent), first those the database refuses until their
    SQL file is run: then nothing else is half-saved."""
    sent = {people.SETTING: usual, "week_series": week, "lead_times": lead, "days_off": off}
    return {key: value for key, value in sent.items() if value is not None}


def _lists_after(body: dict[str, Any], frame: dict[str, Any]) -> dict[str, Any]:
    """The lists as they will be after this save: each kind sent replaces the stored one."""
    return {
        kind: body[kind] if isinstance(body.get(kind), list) else items
        for kind, items in frame["lists"].items()
    }


def _week(value: Any, lists: dict[str, Any]) -> week_series.Week:
    """The weekly series sent from Lists, checked against the lists as they will be after the save
    (a series may use a pillar added in the same save, and not one taken out in it)."""
    try:
        return week_series.checked(value, lists, BRANDS)
    except week_series.SeriesError as e:
        raise InputError(str(e)) from None


# ------------------------------------------------------------------------------------------ frame
def _frame(
    stores: list[dict[str, Any]], now: datetime, stored: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """What every page needs besides its rows: lists, lead times, days off, people and today.
    `stored` is the settings when the page has read them already (Today), so they are read once."""
    workspace = stores[0]["workspace_id"]
    return {
        "today": workflow.team_today(now, TEAM_TIMEZONE).isoformat(),
        "team_timezone": TEAM_TIMEZONE,
        "brands": {
            _brand_of(s["id"]): {
                "timezone": s["timezone"],
                "storefront": storefront(_brand_of(s["id"])),
            }
            for s in stores
        },
        **_list_parts(workspace, stored),
        "day_plan": day_plan_on(),
        "people": data.team(workspace),
        "steps": [{"key": s, "label": workflow.STEP_LABELS[s]} for s in workflow.STEPS],
    }


def _list_parts(workspace: str, stored: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The team's lists, lead times, days off, weekly series, usual people and lists' version, as
    stored now."""
    if stored is None:
        stored, items = together(
            lambda: data.settings(workspace), lambda: data.list_items(workspace)
        )
    else:
        items = data.list_items(workspace)
    lists = _lists(items)
    week = stored.get("week_series", {}).get("value")
    return {
        "lists": lists,
        "lead_times": _merged_lead_times(stored.get("lead_times", {}).get("value")),
        "days_off": _stored_days_off(stored.get("days_off", {}).get("value")),
        "week_series": week_series.stored(week, lists, BRANDS),
        people.SETTING: people.stored(stored.get(people.SETTING, {}).get("value")),
        **(_engine_parts(stored, lists) if content_engine_on() else {}),
        "lists_version": int(stored.get("lists", {}).get("version") or 0),
    }


def _engine_parts(stored: Mapping[str, Any], lists: dict[str, Any]) -> dict[str, Any]:
    """What the pages need besides while the content engine is on: a week to start a series from,
    and what each store's bio link was last set to (pack_service.py)."""
    return {"suggested_week": week_series.suggested(lists), BIO_LINK: stored.get(BIO_LINK, {})}


def _lists(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Each kind's live items: the team's own rows, or the starting list while it has none."""
    out: dict[str, list[dict[str, Any]]] = {}
    for kind, starting in _starting_lists().items():
        own = [r for r in rows if r["kind"] == kind]
        if own:
            out[kind] = [
                {"key": r["key"], "label": r["label"], "colour": r.get("colour")}
                for r in sorted(own, key=lambda r: r.get("sort") or 0)
                if not r.get("archived")
            ]
        else:
            out[kind] = [{"key": k, "label": label, "colour": c} for k, label, c in starting]
    return out


def _starting_lists() -> dict[str, list[tuple[str, str, str]]]:
    """Every kind of list with its starting items; the filming places with the scripts."""
    places = workflow.STARTING_PLACES if scripts_on() else {}
    return {**workflow.STARTING_LISTS, **places}


def filming_places(workspace: str) -> dict[str, str]:
    """The team's filming places, key to name, as they are now (while scripts are on)."""
    return {p["key"]: p["label"] for p in _lists(data.list_items(workspace))["place"]}


def _merged_lead_times(stored: Any) -> dict[str, dict[str, int]]:
    if stored is not None and not isinstance(stored, dict):
        log.warning(
            "Instagram: stored lead times %r are not per format; starting ones used.", stored
        )
    own = stored if isinstance(stored, dict) else {}
    formats = set(workflow.STARTING_LEAD_TIMES) | set(own)
    return {f: workflow.lead_times_for(f, own) for f in sorted(formats)}


def _stored_days_off(stored: Any) -> list[int]:
    if stored is None:
        return list(workflow.STARTING_DAYS_OFF)
    try:
        return _days_off(stored)
    except InputError:
        log.warning("Instagram: stored days off %r are not weekdays; Sunday used.", stored)
        return list(workflow.STARTING_DAYS_OFF)


# ------------------------------------------------------------------------------------------ shapes
def _post_brief(post: dict[str, Any], today: date) -> dict[str, Any]:
    steps = _in_order(post.get("steps") or [])
    return {
        **{k: post.get(k) for k in data.POST_BRIEF.split(",")},
        "brand": _brand_of(post["store_id"]),
        "steps": [{**s, "flag": workflow.flag(s, today)} for s in steps],
        "at_risk": workflow.at_risk(steps, today) and not post.get("archived"),
    }


def _in_order(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A post's steps in workflow order (Idea first), whatever order the database gave them."""
    return sorted(steps, key=lambda s: workflow.STEPS.index(s["step"]))


def _post_words(post: dict[str, Any]) -> dict[str, Any]:
    keep = set(data.post_columns().split(",")) - set(data.POST_BRIEF.split(","))
    return {k: post.get(k) for k in sorted(keep)}


def _step_reader(today: date) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Turns stored step rows into list items; each brand's confirmed claims are read once."""
    confirmed: dict[str, frozenset[str]] = {}

    def item(row: dict[str, Any]) -> dict[str, Any]:
        brand = _brand_of(row["post"]["store_id"])
        if brand not in confirmed:
            confirmed[brand] = checks.confirmed_for(brand)
        return _step_item(row, today, confirmed[brand])

    return item


def _step_item(row: dict[str, Any], today: date, confirmed: frozenset[str]) -> dict[str, Any]:
    """One open step as the work lists show it; with the post's own steps when they were read
    (the new look's step dots), each as step, state and due day."""
    post = row["post"]
    steps = {"steps": _in_order(post["steps"])} if "steps" in post else {}
    if steps and len(steps["steps"]) < len(workflow.STEPS):
        # Quiet fallback (docs/plans/instagram-look.md, 5): the dots show the steps there are.
        log.warning(
            "Instagram post %s has %d of its %d steps; its step dots show only those.",
            row["post_id"],
            len(steps["steps"]),
            len(workflow.STEPS),
        )
    return {
        "post_id": row["post_id"],
        "step": row["step"],
        "step_label": workflow.STEP_LABELS[row["step"]],
        "owner_id": row.get("owner_id"),
        "due_on": row["due_on"],
        "state": row["state"],
        "flag": workflow.flag(row, today),
        "title": post["title"],
        "format": post["format"],
        "purpose": post["purpose"],
        "publish_day": post["publish_day"],
        "publish_at": post["publish_at"],
        "version": post["version"],
        "brand": _brand_of(post["store_id"]),
        "warnings": len(checks.open_warnings(post, confirmed)),
        **steps,
    }


def _ai_by_brand(posts: list[dict[str, Any]], stores: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        _brand_of(s["id"]): workflow.ai_share(p for p in posts if p["store_id"] == s["id"])
        for s in stores
    }


def _idea_answer(idea_id: str) -> dict[str, Any]:
    idea = data.idea(idea_id) or _missing("idea", idea_id)
    return {
        "idea": {**idea, "brand": _brand_of(idea.get("store_id"))},
        "history": data.history([idea_id]),
    }


# ------------------------------------------------------------------------------------------ input
def _post_fields(body: dict[str, Any], frame: dict[str, Any], creating: bool) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for field, limit in TEXT_LIMITS.items():
        if field in body:
            out[field] = _text(body.get(field), field, limit)
    for kind in ("format", "purpose"):
        if creating or kind in body:
            out[kind] = _list_key(body.get(kind), kind, frame)
    if "place" in body and scripts_on():
        place = body.get("place")
        out["place"] = _list_key(place, "place", frame) if place else None
    if creating and not out.get("title"):
        raise InputError("Give the post a title.")
    if "title" in out and not out["title"]:
        raise InputError("A post's title cannot be empty.")
    for flag in ("ai_media", "ai_label_on", "archived"):
        if flag in body:
            out[flag] = bool(body.get(flag))
    if "products" in body:
        out["products"] = _links(body.get("products"), "products", ("id", "title"))
    if "assets" in body:
        out["assets"] = _links(body.get("assets"), "footage links", ("label", "url"))
    if "story_frames" in body:
        out["story_frames"] = _story_frames(body.get("story_frames"))
    if "read_warnings" in body:
        out["read_warnings"] = _keys(body.get("read_warnings"))
    if "instagram_url" in body:
        out["instagram_url"] = _instagram_url(body.get("instagram_url"))
    return out


def _idea_fields(body: dict[str, Any], creating: bool) -> dict[str, Any]:
    out: dict[str, Any] = {
        f: _text(body.get(f), f, n) for f, n in IDEA_TEXT_LIMITS.items() if f in body
    }
    if creating and not out.get("title"):
        raise InputError("Give the idea a title.")
    if "title" in out and not out["title"]:
        raise InputError("An idea's title cannot be empty.")
    if "hooks" in body:
        hooks = body.get("hooks")
        if not isinstance(hooks, list) or len(hooks) > MAX_HOOKS:
            raise InputError(f"Hooks must be a list of at most {MAX_HOOKS}.")
        out["hooks"] = [h for h in (_text(x, "hook", 300) for x in hooks) if h]
    if "products" in body:
        out["products"] = _links(body.get("products"), "products", ("id", "title"))
    if "archived" in body:
        out["archived"] = bool(body.get("archived"))
    return out


def _step_changes(
    body: dict[str, Any], post: dict[str, Any], frame: dict[str, Any], step: str
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "state" in body:
        state = str(body.get("state") or "")
        if state not in workflow.STATES:
            raise InputError("A step is To do, Done or Skipped.")
        today = date.fromisoformat(frame["today"])
        out |= {"state": state, "done_on": today.isoformat() if state == workflow.DONE else None}
    if "owner_id" in body:
        out["owner_id"] = _optional_id(body.get("owner_id"), "person")
    if body.get("due_auto"):
        due = _due_dates(date.fromisoformat(post["publish_day"]), post["format"], frame)
        out |= {"due_on": due[step].isoformat(), "due_by_hand": False}
    elif "due_on" in body:
        out |= {"due_on": _day(body.get("due_on"), "due date").isoformat(), "due_by_hand": True}
    return out


def _list_rows(
    kind: str, items: Any, frame: dict[str, Any], workspace: str, by: str
) -> list[dict[str, Any]]:
    """A whole list as rows: the items in order, and every earlier item left out marked archived."""
    if not isinstance(items, list) or not items:
        raise InputError(f"The {kind} list needs at least one item.")
    rows, seen = [], set()
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            raise InputError(f"Each {kind} item needs a key and a name.")
        key = str(it.get("key") or "")
        if not LIST_KEY.fullmatch(key) or key in seen:
            raise InputError(
                f"{kind.capitalize()} key '{key}' must be unique: a-z, 0-9 and _ only."
            )
        seen.add(key)
        label = _text(it.get("label"), "label", 60)
        if not label:
            raise InputError(f"Give the {kind} '{key}' a name.")
        colour = it.get("colour") or None
        if colour is not None and not COLOUR.fullmatch(str(colour)):
            raise InputError(f"The colour of '{label}' must look like #2f6fb0.")
        rows.append(_list_row(workspace, kind, key, label, colour, i, False, by))
    gone = [x for x in frame["lists"][kind] if x["key"] not in seen]
    rows += [
        _list_row(workspace, kind, x["key"], x["label"], x.get("colour"), 999, True, by)
        for x in gone
    ]
    return rows


def _list_row(
    workspace: str, kind: str, key: str, label: str, colour: Any, sort: int, archived: bool, by: str
) -> dict[str, Any]:
    return {
        "workspace_id": workspace,
        "kind": kind,
        "key": key,
        "label": label,
        "colour": colour,
        "sort": sort,
        "archived": archived,
        "updated_by": by,
        "updated_at": data.now_iso(),
    }


def _lead_times(value: Any) -> dict[str, dict[str, int]]:
    if not isinstance(value, dict) or not value:
        raise InputError("Lead times are days per step for each format.")
    out = {}
    for fmt, steps in value.items():
        if not LIST_KEY.fullmatch(str(fmt)) or not isinstance(steps, dict):
            raise InputError(f"Lead times for '{fmt}' must give days per step.")
        out[str(fmt)] = {s: _days(steps.get(s), fmt, s) for s in workflow.WORK_STEPS} | {
            workflow.POST_STEP: 0
        }
    return out


def _days(value: Any, fmt: str, step: str) -> int:
    try:
        days = int(value)
    except TypeError, ValueError:
        raise InputError(f"Give a number of days for {fmt} · {step}.") from None
    if not 0 <= days <= workflow.MAX_LEAD_DAYS:
        raise InputError(f"{fmt} · {step}: days must be from 0 to {workflow.MAX_LEAD_DAYS}.")
    return days


def _days_off(value: Any) -> list[int]:
    if not isinstance(value, list) or not all(isinstance(d, int) and 1 <= d <= 7 for d in value):
        raise InputError("Days off are weekdays 1 (Monday) to 7 (Sunday).")
    days = sorted(set(value))
    if len(days) >= 7:
        raise InputError("At least one day of the week must be a working day.")
    return days


def _publish(body: dict[str, Any], store: dict[str, Any]) -> tuple[datetime, date]:
    """The post moment (UTC) and its date from the date and time the person gave in the store's
    own time zone."""
    day = _day(body.get("publish_day"), "post date")
    when = str(body.get("publish_time") or "")
    if not WHEN.fullmatch(when):
        raise InputError("Give the post time as HH:MM (the store's own time).")
    try:
        local = datetime.combine(day, time.fromisoformat(when), ZoneInfo(store["timezone"]))
    except ValueError:
        raise InputError("Give the post time as HH:MM (the store's own time).") from None
    return local.astimezone(UTC), day


def _when_of(post: dict[str, Any], store: dict[str, Any]) -> dict[str, str]:
    local = workflow.store_moment(datetime.fromisoformat(post["publish_at"]), store["timezone"])
    return {"publish_day": local.date().isoformat(), "publish_time": local.strftime("%H:%M")}


def _list_key(value: Any, kind: str, frame: dict[str, Any]) -> str:
    key = str(value or "")
    if key not in {x["key"] for x in frame["lists"][kind]}:
        raise InputError(f"Choose the post's {kind} from the list.")
    return key


def _links(value: Any, what: str, fields: tuple[str, str]) -> list[dict[str, str]]:
    if not isinstance(value, list) or len(value) > MAX_LINKS:
        raise InputError(f"{what.capitalize()}: a list of at most {MAX_LINKS}.")
    out = []
    for it in value:
        if not isinstance(it, dict):
            raise InputError(f"Each of the {what} needs {' and '.join(fields)}.")
        row = {f: _text(it.get(f), f, 500) for f in fields}
        if not all(row.values()):
            raise InputError(f"Each of the {what} needs {' and '.join(fields)}.")
        if "url" in row and not row["url"].startswith("https://"):
            raise InputError(f"Links must start with https:// ('{row['url'][:60]}').")
        out.append(row)
    return out


def _story_frames(value: Any) -> list[dict[str, str]]:
    """The post's Story frames, each {text, sticker, asset}; a frame left blank is dropped, and a
    frame with a sticker or picture but no words is refused (the words are what the checks read)."""
    if not isinstance(value, list) or len(value) > MAX_FRAMES:
        raise InputError(f"Story frames: a list of at most {MAX_FRAMES}.")
    out = []
    for i, it in enumerate(value, 1):
        if not isinstance(it, dict):
            raise InputError(f"Story frame {i} needs its words.")
        row = {f: _text(it.get(f), f"story frame {i} {f}", n) for f, n in FRAME_LIMITS.items()}
        if not any(row.values()):
            continue
        if not row["text"]:
            raise InputError(f"Story frame {i} needs its words.")
        out.append(row)
    return out


def _keys(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 50:
        raise InputError("Read ticks: a list of warning keys.")
    return sorted({_text(v, "warning key", 100) for v in value} - {""})


def _instagram_url(value: Any) -> str | None:
    url = _text(value, "Instagram link", 500)
    if url and not re.fullmatch(r"https://(www\.)?instagram\.com/\S+", url):
        raise InputError("The Instagram link must start with https://www.instagram.com/.")
    return url or None


def _https_url(value: Any, what: str) -> str | None:
    """A link the team pastes (a Dropbox or Drive file, for example): https only, at most 500
    characters; None for nothing."""
    url = _text(value, what, 500)
    if url and not re.fullmatch(r"https://\S+", url):
        raise InputError(f"The {what} must start with https://.")
    return url or None


def _text(value: Any, what: str, limit: int) -> str:
    text = "" if value is None else str(value).strip()
    if len(text) > limit:
        raise InputError(f"The {what.replace('_', ' ')} is too long: at most {limit:,} characters.")
    return text


def _day(value: Any, what: str) -> date:
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError:
        raise InputError(f"Give the {what} as YYYY-MM-DD.") from None


def _id(value: Any, what: str) -> str:
    try:
        return str(uuid.UUID(str(value or "")))
    except ValueError:
        raise InputError(f"That {what} id is not valid; reload the page.") from None


def _optional_id(value: Any, what: str) -> str | None:
    return _id(value, what) if value else None


def _lists_version(body: dict[str, Any]) -> int:
    try:
        return int(body.get("lists_version"))  # type: ignore[arg-type]
    except TypeError, ValueError:
        raise InputError("Send the lists' version you read, so no one's change is lost.") from None


def _version(body: dict[str, Any]) -> int:
    try:
        return int(body.get("version"))  # type: ignore[arg-type]
    except TypeError, ValueError:
        raise InputError("Send the version you read, so no one's change is overwritten.") from None


# ------------------------------------------------------------------------------------------ helpers
def _stores(brand: str) -> list[dict[str, Any]]:
    if brand == "all":
        return [data.store(b) for b in BRANDS]
    if brand not in BRANDS:
        raise InputError("Choose a brand: ridhi, cpc or all.")
    return [data.store(brand)]


def _one_store(brand: Any) -> dict[str, Any]:
    if brand not in BRANDS:
        raise InputError("Choose the post's brand (Ridhi or Cotton Print Club) in the top bar.")
    return data.store(str(brand))


def _store_by_id(store_id: str) -> dict[str, Any]:
    return next(s for s in _stores("all") if s["id"] == store_id)


def _brand_of(store_id: Any) -> str:
    """The brand id of a store id ('both' for an idea with no store); '' for an unknown store."""
    if not store_id:
        return "both"
    return next((b for b in BRANDS if data.store(b)["id"] == store_id), "")


def _idea_store(brand: Any) -> str | None:
    if brand in (None, "", "both"):
        return None
    return str(_one_store(brand)["id"])


def _with_all_steps(post: dict[str, Any], frame: dict[str, Any]) -> dict[str, Any]:
    """A post whose steps were not all stored when it was made (the save failed half-way) gets the
    missing ones with their automatic dates, so the next save on it works; the post, read again."""
    if len(post["steps"]) == len(workflow.STEPS):
        return post
    log.warning(
        "Instagram: post %s had %d of 6 steps; the rest added.", post["id"], len(post["steps"])
    )
    due = _due_dates(date.fromisoformat(post["publish_day"]), post["format"], frame)
    usual = people.usual(_brand_of(post["store_id"]), frame)
    data.add_missing_steps(
        [
            {
                "post_id": post["id"],
                "step": s,
                "due_on": due[s].isoformat(),
                "owner_id": usual.get(s),
            }
            for s in workflow.STEPS
        ]
    )
    return _post_for_change(post["id"])


def _post_for_change(post_id: str) -> dict[str, Any]:
    return data.post(_id(post_id, "post")) or _missing("post", post_id)


def _then_write[T](write: Callable[[], T], failed: str) -> T:
    """A write that follows a claimed version. If it fails, the person reads `failed` (what was
    saved and what to do); saving again repeats the write, as steps and list rows are stored by
    key."""
    try:
        return write()
    except SupabaseError as e:
        log.error("Instagram: a write after a claim failed (%s): %s", e.state, failed)
        raise SupabaseError(e.state, failed) from e


def _close(post: dict[str, Any], steps: tuple[str, ...], by: str, today: date) -> None:
    """Mark these steps of the post Done where they are still To do; a Skipped one stays Skipped."""
    rows = [_step_row(post["id"], s, by) for s in workflow.closed(post["steps"], steps, today)]
    if rows:
        data.save_steps(rows)


def _steps_failed(title: str, what: str) -> str:
    return (
        f"{title[:60]}: saved, but {what} could not be stored. Reload, check the steps and save "
        "them again (Auto gives a step its date back)."
    )


def _claim(post: dict[str, Any], version: int, values: dict[str, Any]) -> None:
    if data.claim_post(post["id"], version, values) is None:
        raise _conflict("post", data.post(post["id"]) or post)


def _conflict(what: str, fresh: dict[str, Any]) -> SupabaseError:
    who = fresh.get("updated_by") or "someone"
    return SupabaseError(
        "conflict",
        f"This {what} was changed by {who} a moment ago: reload to see it, then try again.",
    )


def _missing(what: str, wanted: str) -> Any:
    raise SupabaseError(
        "not_found", f"No {what} {wanted}: it may have been archived; reload the page."
    )


def _step_row(post_id: str, s: dict[str, Any], by: str) -> dict[str, Any]:
    due = s["due_on"]
    return {
        "post_id": post_id,
        "step": s["step"],
        "owner_id": s.get("owner_id"),
        "due_on": due.isoformat() if isinstance(due, date) else str(due),
        "due_by_hand": bool(s.get("due_by_hand")),
        "state": s.get("state") or workflow.TODO,
        "done_on": s.get("done_on"),
        "updated_by": by,
        "updated_at": data.now_iso(),
    }


def _changed(new: dict[str, Any], old: dict[str, Any] | None = None) -> dict[str, Any]:
    """The history line's change: the fields given (long texts shortened), or those that differ."""
    return {
        k: (v[:80] if isinstance(v, str) else v)
        for k, v in new.items()
        if k not in ("updated_by", "updated_at") and (old is None or old.get(k) != v)
    }


def _month_start(month: str) -> date:
    if not MONTH.fullmatch(month or ""):
        raise InputError("Give the month as YYYY-MM.")
    try:
        return date.fromisoformat(f"{month}-01")
    except ValueError:
        raise InputError("Give the month as YYYY-MM.") from None


def _month_end(day: date) -> date:
    following = (day.replace(day=28) + timedelta(days=4)).replace(day=1)
    return following - timedelta(days=1)

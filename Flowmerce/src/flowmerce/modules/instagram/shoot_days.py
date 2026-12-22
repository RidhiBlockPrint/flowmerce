"""Shoot days: what is filmed on which day, and where (owner, 22 Dec 2026: "Build phase C";
docs/plans/instagram-content-planner-fixes.md, section 3.4). Shown while the content engine is on.

The shoot day is the due date of a post's Shoot step, so there is nothing new to keep up to date.

What the page answers
  * the late shoots (first page only), then one card a day for the next four weeks, soonest first;
    a day is never cut in two, so its list is complete;
  * on each day one list of what to have ready, the two stores' products apart, and one part per
    filming place; a post whose script is not ready is there too, with the reason;
  * posts of one place that could be filmed on one day (`offers`);
  * for each post what a new date must keep to: its unfinished script and its next step.

Error strategy
  * loud: a day in the past, and every post that could not be moved, named with the reason; the
    others stay moved, and pressing again moves nothing twice;
  * quiet, logged: a moved date without its history line.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import groupby
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import (
    data,
    script,
    script_data,
    script_rules,
    script_service,
    service,
    workflow,
    written_row,
)
from .config import TEAM_TIMEZONE
from .service import InputError
from .side_by_side import together

log = logging.getLogger(__name__)

Row = dict[str, Any]
STEP: Final = "shoot"
DAYS_AHEAD: Final = 28
SHARED_WITHIN: Final = timedelta(days=7)
POSTS_A_PAGE: Final = 15  # about: a day is never cut in two
MOVED_AT_ONCE: Final = 50
AFTER_SHOOT: Final = workflow.STEPS[workflow.STEPS.index(STEP) + 1 :]
# What the printed day shows of a post without a shot plan.
WORDS: Final = (
    "hook", "script", "shot_list", "props", "voiceover", "on_screen_text", "story_frames"
)  # fmt: skip
WAITS_FOR: Final = {
    written_row.WRITING: "Flowmerce is still writing its script.",
    written_row.READY: "Its script is not read yet: open the post and press Good to shoot.",
    written_row.FAILED: "Its script was not written: open the post to try again.",
}


@dataclass(frozen=True)
class Shoot:
    """One post to film: `shown` is what the page gets, `needs` what to have ready for it, `plan`
    its shot plan when that is the master copy, `post` the post as read."""

    day: date
    shown: Row
    needs: dict[str, list[str]]
    plan: Row | None
    post: Row

    @property
    def place(self) -> str:
        return str(self.shown["place"])

    @property
    def script_due(self) -> date | None:
        """When its script is due, while that is unfinished."""
        due = self.shown["script_due"]
        return date.fromisoformat(due) if due else None


# ------------------------------------------------------------------------------------------ pages
def page(brand: str, number: int, now: datetime) -> Row:
    """One page of shoot days, whole days only; the late shoots and the offers on the first."""
    stores = service._stores(brand)
    ids = [s["id"] for s in stores]
    today = workflow.team_today(now, TEAM_TIMEZONE)
    last = today + timedelta(days=DAYS_AHEAD - 1)
    frame, late, coming = together(
        lambda: service._frame(stores, now),
        lambda: data.late_steps(
            ids, today, (STEP,), limit=service.LATE_SHOWN, post_extra=data.POST_SHOT_PLAN
        ),
        lambda: _shoots(ids, today, last, now),
    )
    places = [p["key"] for p in frame["lists"]["place"]]
    pages = paged(by_day(coming))
    number = min(number, len(pages) - 1)
    first = number == 0
    return {
        **frame,
        "until": last.isoformat(),
        "total": len(coming),
        "late": [_read(r, now).shown for r in late.rows] if first else [],
        "late_total": late.total or len(late.rows),
        "offers": offers(coming) if first else [],
        "days": [_card(day, shoots, places) for day, shoots in pages[number]],
        "page": number,
        "pages": len(pages),
    }


def paper(brand: str, day_text: str, now: datetime) -> Row:
    """One day for the printer: its list, then every post with its shot plan, or the team's own
    words while it has none."""
    stores = service._stores(brand)
    day = service._day(day_text, "shoot day")
    names, shoots = together(
        lambda: service.filming_places(stores[0]["workspace_id"]),
        lambda: _shoots([s["id"] for s in stores], day, day, now),
    )
    in_order = [s for _, some in by_place(shoots, [*names]) for s in some]
    return {**_card(day, shoots, [*names]), "posts": [_on_paper(s) for s in in_order]}


def _shoots(store_ids: list[str], first: date, last: date, now: datetime) -> list[Shoot]:
    found = data.open_steps(
        store_ids, last, (STEP,), since=first, post_extra=data.POST_SHOT_PLAN
    ).rows
    return [_read(r, now) for r in found]


# --------------------------------------------------------------------------------- days and places
def by_day(shoots: Iterable[Shoot]) -> list[tuple[date, list[Shoot]]]:
    """The shoots of each day, soonest day first; within it the next post to go out first."""
    in_order = sorted(shoots, key=lambda s: (s.day, s.shown["publish_day"], s.shown["title"]))
    return [(day, [*some]) for day, some in groupby(in_order, key=lambda s: s.day)]


def paged(days: Sequence[tuple[date, list[Shoot]]]) -> list[list[tuple[date, list[Shoot]]]]:
    """Whole days, about POSTS_A_PAGE posts a page; one empty page when there is nothing."""
    pages: list[list[tuple[date, list[Shoot]]]] = [[]]
    for day in days:
        on_page = sum(len(shoots) for _, shoots in pages[-1])
        if on_page and on_page + len(day[1]) > POSTS_A_PAGE:
            pages.append([])
        pages[-1].append(day)
    return pages


def by_place(shoots: Iterable[Shoot], places: Sequence[str]) -> list[tuple[str, list[Shoot]]]:
    """A day's shoots by filming place, in the order of the team's list; then places no longer on
    it; those without a place ('') last."""
    order = {key: n for n, key in enumerate(places)}

    def rank(place: str) -> tuple[bool, int, str]:
        return not place, order.get(place, len(order)), place

    in_order = sorted(shoots, key=lambda s: rank(s.place))
    return [(place, [*some]) for place, some in groupby(in_order, key=lambda s: s.place)]


def _card(day: date, shoots: list[Shoot], places: Sequence[str]) -> Row:
    return {
        "day": day.isoformat(),
        "ready": have_ready(shoots),
        "places": [
            {"place": place, "shoots": [s.shown for s in some]}
            for place, some in by_place(shoots, places)
        ],
    }


def have_ready(shoots: Sequence[Shoot]) -> Row:
    """One list for the whole day, each line once: the products of each store apart, then what both
    share."""
    brands = _once(s.shown["brand"] for s in shoots)
    of_brand = {b: [s for s in shoots if s.shown["brand"] == b] for b in brands}
    return {
        "stores": [
            {"brand": b, **{k: _all(k, some) for k in ("products", "sizes")}}
            for b, some in of_brand.items()
        ],
        **{k: _all(k, shoots) for k in ("props", "people", "times")},
    }


def _all(what: str, shoots: Iterable[Shoot]) -> list[str]:
    return _once(line for s in shoots for line in s.needs[what])


def _once(lines: Iterable[str]) -> list[str]:
    """Each line once, however it is capitalised, in the order they came; empty ones left out."""
    kept: dict[str, str] = {}
    for line in lines:
        kept.setdefault(line.strip().casefold(), line.strip())
    return [line for line in kept.values() if line]


# ----------------------------------------------------------------------- could be filmed together
def offers(coming: list[Shoot]) -> list[Row]:
    """Posts of one place whose shoots are at most SHARED_WITHIN apart, with the day they could all
    be filmed: the earliest of their own. So nothing moves later than it stands now, and never to a
    day before an unfinished script of theirs is due; `coming` holds no late shoot, so never to a
    day that is past either. A post is offered once."""
    out = []
    for place in _once(s.place for s in coming):  # never '', a post without a place
        waiting = [s for _, some in by_day(s for s in coming if s.place == place) for s in some]
        while waiting:
            near = [s for s in waiting if s.day - waiting[0].day <= SHARED_WITHIN]
            if _can_share_the_first_day(near):
                shown = [s.shown for s in near]
                out.append({"place": place, "day": near[0].day.isoformat(), "shoots": shown})
                waiting = waiting[len(near) :]
            else:
                waiting = waiting[1:]
    return sorted(out, key=lambda o: str(o["day"]))


def _can_share_the_first_day(near: list[Shoot]) -> bool:
    day = near[0].day
    scripts_done = all(s.script_due is None or s.script_due <= day for s in near)
    return scripts_done and any(s.day != day for s in near)


# --------------------------------------------------------------------------------- reading one post
def _read(row: Row, now: datetime) -> Shoot:
    """One stored Shoot step with its post and its script."""
    post, written = row["post"], row["post"].get("written")
    plan = written["plan"] if written and _plan_counts(post, written) else None
    steps = {s["step"]: s for s in post["steps"]}
    open_script = steps.get("script", {}).get("state") == workflow.TODO
    shown = {
        "post_id": row["post_id"],
        "brand": service._brand_of(post["store_id"]),
        "title": post["title"],
        "format": post["format"],
        "place": post.get("place") or "",
        "due_on": row["due_on"],
        "publish_day": post["publish_day"],
        "version": post["version"],
        "owner_id": row.get("owner_id"),
        "shots": _size(plan) if plan else None,
        "not_ready": not_ready(post, written, now),
        "script_due": steps["script"]["due_on"] if open_script else None,
        "next_step": _next_step(steps),
    }
    return Shoot(date.fromisoformat(row["due_on"]), shown, _needs(post, plan), plan, post)


def _plan_counts(post: Row, written: Row) -> bool:
    """Whether the shot plan is the master copy: nobody changed the post's own boxes since."""
    if not written["plan"]:
        return False
    return script.plan_state(post, written) != script_rules.CHANGED


def not_ready(post: Row, written: Row | None, now: datetime) -> str:
    """Why the post cannot be filmed yet; '' when it can. A script nobody called good to shoot
    waits, unless the team closed the Script step itself."""
    if written and not written["good_at"] and script_data.waits({**written, "post": post}):
        reason = WAITS_FOR.get(written_row.state_now(written, now))
        if reason:
            return reason
    step = next((s for s in post["steps"] if s["step"] == "script"), None)
    if step is None or step["state"] != workflow.TODO:
        return ""
    due = date.fromisoformat(step["due_on"])
    return f"Its script is not done yet. It is due {due.day} {due:%b}."


def _next_step(steps: dict[str, Row]) -> Row | None:
    """The open step after the shoot that is due first: a shoot after that day makes it late."""
    waiting = [steps[s] for s in AFTER_SHOOT if s in steps and steps[s]["state"] == workflow.TODO]
    if not waiting:
        return None
    first = min(waiting, key=lambda s: str(s["due_on"]))
    return {"label": workflow.STEP_LABELS[first["step"]], "due_on": first["due_on"]}


def _size(plan: Row) -> Row:
    shape = script_rules.shape_of(plan["format"])
    return {"name": shape.row_name, "count": len(plan["rows"]), "seconds": plan["length"]}


def _needs(post: Row, plan: Row | None) -> dict[str, list[str]]:
    """What to have ready for one post: from its shot plan, else its own products and props."""
    if plan is None:
        products = post.get("products") or []
        return {
            "products": [p["title"] for p in products],
            "sizes": [],
            "props": [post.get("props") or ""],
            "people": [],
            "times": [],
        }
    before = plan["before"]
    return {
        "products": [p["title"] for r in plan["rows"] for p in r["products"]],
        "sizes": [before.get("sizes", "")],
        "props": [before.get("props", "")],
        "people": [before.get("people", "")],
        "times": [before.get("time_of_day", "")],
    }


def _on_paper(shoot: Shoot) -> Row:
    script_part = None
    if shoot.plan:
        script_part = {"plan": shoot.plan, "form": script_service._form(shoot.post, shoot.plan)}
    words = {} if shoot.plan else {w: shoot.post[w] for w in WORDS if shoot.post.get(w)}
    return {**shoot.shown, "script": script_part, "words": words}


# ------------------------------------------------------------------------------------- moving posts
def move(body: Row, by: str, now: datetime) -> Row:
    """Give the chosen posts one shoot day. Each is its own save, from the version the person saw;
    `not_moved` names those that stayed and why."""
    day = service._day(body.get("day"), "shoot day")
    if day < workflow.team_today(now, TEAM_TIMEZONE):
        raise InputError("That day is past: choose today or a later day to film.")
    chosen = _chosen(body.get("posts"))
    tried = together(*(lambda c=c: _try_to_move(c, day, by) for c in chosen))
    stayed = [t for t in tried if t["why"]]
    return {"day": day.isoformat(), "moved": len(tried) - len(stayed), "not_moved": stayed}


def _chosen(sent: Any) -> list[Row]:
    if not isinstance(sent, list) or not sent:
        raise InputError("Tick at least one post to move.")
    if len(sent) > MOVED_AT_ONCE:
        raise InputError(f"Move at most {MOVED_AT_ONCE} posts at once.")
    if not all(isinstance(s, dict) for s in sent):
        raise InputError("Reload the page and tick the posts again.")
    once = {service._id(s.get("post_id"), "post"): service._version(s) for s in sent}
    return [{"post_id": post_id, "version": version} for post_id, version in once.items()]


def _try_to_move(chosen: Row, day: date, by: str) -> Row:
    title = "A post"
    try:
        post = service._post_for_change(chosen["post_id"])
        title = post["title"]
        _move(post, chosen["version"], day, by)
    except (InputError, SupabaseError) as e:
        return {"post_id": chosen["post_id"], "title": title, "why": _why(e)}
    return {"post_id": chosen["post_id"], "title": title, "why": ""}


def _why(e: InputError | SupabaseError) -> str:
    return e.message if isinstance(e, SupabaseError) else str(e)


def _move(post: Row, version: int, day: date, by: str) -> None:
    """Date the post's Shoot step by hand, as on the post itself."""
    step = next((s for s in post["steps"] if s["step"] == STEP), None)
    if post["archived"] or step is None or step["state"] != workflow.TODO:
        raise InputError("It is not waiting to be filmed any more: reload the page.")
    if step["due_on"] == day.isoformat():
        return
    service._claim(post, version, {"updated_by": by, "updated_at": data.now_iso()})
    dated = {**step, "due_on": day.isoformat(), "due_by_hand": True}
    service._then_write(
        lambda: data.save_steps([service._step_row(post["id"], dated, by)]),
        service._steps_failed(post["title"], "its shoot day"),
    )
    _note(post, {"step": STEP, **service._changed(dated, step)}, by)


def _note(post: Row, change: Row, by: str) -> None:
    """The post's history line; losing one never undoes a date that was saved."""
    workspace = service._store_by_id(post["store_id"])["workspace_id"]
    try:
        data.add_history(workspace, "step", post["id"], change, by)
    except SupabaseError as e:
        log.error("Instagram: shoot of post %s moved, no history line: %s", post["id"], e.message)

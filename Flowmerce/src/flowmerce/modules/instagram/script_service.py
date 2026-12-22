"""The script and shot plan on a post's panel, and what a person does with it (owner, 22 Dec 2026:
"Build part B"; docs/plans/instagram-content-engine.md, section 4). script.py writes the plan.

While a plan counts, the post's older boxes (Script, Shot list, Voiceover ...) are filled from it
and read-only. If somebody changed them while the engine was off, the boxes count until a person
chooses: rebuild the plan from those words, put the plan's words back, or put the plan away.

Buttons (`ACTIONS`): write (the first script, Try again, "Change it" with a request, or a rebuild),
save the plan a person changed row by row, good to shoot (closes Idea and Script), put the plan's
words in the boxes, put the plan away, and bring an earlier version back.

Error strategy
  * loud: every save that did not happen (naming the post and what to do), a save from an older
    copy, a change while Flowmerce is writing, a third rewrite, words typed by a person that a new
    script would replace without their yes;
  * quiet and logged: a script that cannot be read, or whose table is not in the database yet,
    never breaks the post; the panel says why (`available` false).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime
from typing import Any, Final

from ..seo.services import ai_budget
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import data, engine_data, script, script_checks, script_data, script_rules, service, workflow
from .config import TEAM_TIMEZONE
from .service import InputError
from .side_by_side import together

log = logging.getLogger(__name__)

Row = dict[str, Any]
MAX_REWRITES: Final = 2  # a post (owner, 22 Dec 2026)
ASK_LIMIT: Final = 500
OPEN_SHOWN: Final = 15  # the owner's rule for lists


# ------------------------------------------------------------------------------ what a page shows
def post_page(post_id: str, now: datetime) -> Row:
    """One post with its script, read side by side."""
    answer, (stored, why) = together(
        lambda: service.post_page(post_id, now), lambda: _read(service._id(post_id, "post"))
    )
    return _joined(answer, stored, why, now)


def with_script(answer: Row, now: datetime) -> Row:
    """A post's answer after a save, with its script added."""
    return _joined(answer, *_read(answer["post"]["id"]), now)


def _read(post_id: str) -> tuple[Row | None, str]:
    """The post's script, or why it cannot be read: that never breaks the post."""
    try:
        return script_data.script(post_id), ""
    except SupabaseError as e:
        log.warning("Instagram script: not read for post %s (%s)", post_id, e.message)
        if engine_data.not_set_up(e):
            return None, f"Run {script_data.SQL_FILE} in Supabase, then reload."
        return None, f"The script could not be read ({e.message}). Reload to try again."


def _joined(answer: Row, stored: Row | None, why: str, now: datetime) -> Row:
    if why:
        return {**answer, "script": {"available": False, "why": why}}
    return {**answer, "script": _part(answer["post"], stored, now)}


def _part(post: Row, stored: Row | None, now: datetime) -> Row:
    writing = script_data.is_writing(stored, now)
    row = stored or {}
    plan = row.get("plan")
    counts = _counts(post, stored)
    order = _order(post, stored)
    return {
        "available": True,
        "version": row.get("version", 0),
        "state": script_data.WRITING if writing else _settled(row),
        "error": None if writing else _failure(row),
        "ask": row.get("ask"),
        "plan": plan,
        "counts": counts,
        # Same, behind (never filled in) or changed by a person: only while a plan is there.
        "boxes_are": script.plan_state(post, row) if plan else None,
        "boxes": list(script_rules.shape_of(plan["format"] if plan else post["format"]).boxes),
        "problems": script_checks.problems(plan, script.known(post)) if plan else [],
        "notes": row.get("notes") or [],
        "earlier": row.get("earlier") or [],
        "rewrites_left": max(0, MAX_REWRITES - int(row.get("rewrites") or 0)),
        "next_is_rewrite": order == script_data.REWRITE,
        "typed": sorted(script.persons_words(post, stored)),
        "write_usd": ai_budget.ESTIMATE_USD[script.MONEY[order]],
        "cannot_write": "" if writing else _why_not(post, order),
        "good_at": row.get("good_at"),
        "good_by": row.get("good_by"),
        "cost_usd": float(row.get("cost_usd") or 0),
        "form": _form(post, plan),
    }


def _settled(row: Row) -> str:
    """The row's state when nothing is being written: a try that was cut off has failed."""
    state = str(row.get("state") or script_data.NONE)
    return script_data.FAILED if state == script_data.WRITING else state


def _failure(row: Row) -> str | None:
    if _settled(row) != script_data.FAILED:
        return None
    return str(row.get("error") or script.CUT_OFF)


def _form(post: Row, plan: Row | None) -> Row:
    """What a row of this format is called and which boxes it has, for the panel to draw."""
    shape = script_rules.shape_of(plan["format"] if plan else post["format"])
    return {
        "row_name": shape.row_name,
        "timed": shape.timed,
        "captioned": shape.captioned,
        "rows_at_most": shape.rows_at_most,
        "fields": [
            {"key": f, "label": script_rules.ROW_TEXTS[f][0], "limit": script_rules.ROW_TEXTS[f][1]}
            for f in shape.fields
        ],
        "before": [
            {"key": f, "label": name, "limit": limit}
            for f, (name, limit) in script_rules.BEFORE_TEXTS.items()
        ],
    }


def _why_not(post: Row, kind: str) -> str:
    """Why nothing can be written now, for the button; '' when it can. The press checks again, with
    the money promised to other posts."""
    try:
        script.check_can_write(service._brand_of(post["store_id"]), kind, 0.0)
    except HttpError as e:
        return str(e.message)
    return ""


def _counts(post: Row, stored: Row | None) -> bool:
    """Whether the plan is the master copy: there is one, and nobody changed the boxes since."""
    return bool(
        stored and stored["plan"] and script.plan_state(post, stored) != script_rules.CHANGED
    )


def open_part(open_scripts: list[Row], stores: list[Row], now: datetime) -> list[Row]:
    """The posts whose script waits for somebody, for Content: first the ones to try again, then
    those to read, then those being written, the next to post first; posts whose day has passed come
    last. At most OPEN_SHOWN."""
    today = workflow.team_today(now, TEAM_TIMEZONE).isoformat()
    ids = {str(s["id"]) for s in stores}
    rows = [
        {
            "post_id": r["post_id"],
            "title": r["post"]["title"],
            "format": r["post"]["format"],
            "publish_day": r["post"]["publish_day"],
            "brand": service._brand_of(r["post"]["store_id"]),
            "state": script_data.WRITING if script_data.is_writing(r, now) else _settled(r),
        }
        for r in open_scripts
        if str(r["post"]["store_id"]) in ids
    ]
    order = (script_data.FAILED, script_data.READY, script_data.WRITING)

    def place(r: Row) -> tuple[bool, int, str]:
        return r["publish_day"] < today, order.index(r["state"]), r["publish_day"]

    return sorted(rows, key=place)[:OPEN_SHOWN]


# -------------------------------------------------------------------------- what a person may type
def check_boxes_free(post_id: str, body: Row, now: datetime) -> None:
    """Refuse a save of the post that types into a box its shot plan fills: two copies of the same
    words would drift apart. Before the script table is there, nothing is refused."""
    sent = script_rules.PLAN_BOXES & body.keys()
    if not sent:
        return
    try:
        stored = script_data.script(service._id(post_id, "post"))
    except SupabaseError as e:
        if engine_data.not_set_up(e):
            return
        raise
    if stored is None:
        return
    post = service._post_for_change(post_id)
    _not_while_writing(post, stored, now)
    if _counts(post, stored) and sent & set(script_rules.shape_of(stored["plan"]["format"]).boxes):
        raise InputError(
            f"{post['title'][:60]}: these words come from the shot plan. Change them in the shot "
            "plan, or put the plan away to write by hand."
        )


# ------------------------------------------------------------------------------------- the buttons
def act(post_id: str, action: str, body: Row, by: str, now: datetime) -> Row:
    """One press on the script's part of the panel; the post's fresh answer."""
    do = ACTIONS.get(action)
    if do is None:
        raise InputError(f"Unknown script action '{action}'.")
    post = service._post_for_change(post_id)
    stored = script_data.script(post["id"])
    do(post, stored, body, by, now)
    return post_page(post["id"], now)


def _write(post: Row, stored: Row | None, body: Row, by: str, now: datetime) -> None:
    """Write the first script, try again, or rewrite as the person asks. A failed try pressed again
    without words keeps what was asked."""
    ask = service._text(body.get("ask"), "request", ASK_LIMIT)
    kind = _order(post, stored)
    if kind == script_data.REWRITE:
        _check_rewrites(post, stored or {})
        if not ask and stored and _settled(stored) == script_data.FAILED:
            ask = str(stored["ask"] or "")
    typed = script.persons_words(post, stored)
    if kind == script_data.REWRITE and _counts(post, stored) and not ask:
        raise InputError(f"{post['title'][:60]}: say what to change in the shot plan.")
    if typed and not body.get("use_my_words") and not script_data.is_writing(stored, now):
        raise InputError(
            f"{post['title'][:60]}: somebody already wrote words for it. Say that Flowmerce may "
            "build the shot plan from them; the words are kept under Earlier versions."
        )
    script.start(post, stored, {"kind": kind, "ask": ask or None}, by, now, _version(body))


def _order(post: Row, stored: Row | None) -> str:
    """Whether the next script is a post's first or a rewrite: once a plan was written, every new
    one is a rewrite, also after the plan was put away."""
    if stored and (stored["plan"] or any("plan" in e for e in stored["earlier"])):
        return script_data.REWRITE
    return script_data.FIRST


def _check_rewrites(post: Row, stored: Row) -> None:
    if int(stored["rewrites"]) >= MAX_REWRITES:
        raise InputError(
            f"{post['title'][:60]}: Flowmerce already rewrote it {MAX_REWRITES} times. Change the "
            "shots by hand, or bring back an earlier version."
        )


def _save_plan(post: Row, stored: Row | None, body: Row, by: str, now: datetime) -> None:
    """Store the plan as a person changed it and put its words in the boxes."""
    stored = _with_plan(post, stored, now)
    if not _counts(post, stored):
        raise InputError(
            f"{post['title'][:60]}: its Script and Shot list boxes were changed by hand. Choose "
            "which words count first."
        )
    try:
        plan = script_rules.checked_plan(body.get("plan"), stored["plan"])
    except script_rules.PlanError as e:
        raise InputError(str(e)) from None
    saved = _change(stored, body, {"plan": plan}, by)
    _fill(post, saved)
    _history(post, {"plan": "changed"}, by)


def _good(post: Row, stored: Row | None, body: Row, by: str, now: datetime) -> None:
    """Good to shoot: recorded on the script for every format; Idea and Script are closed when they
    are still to do (a Story's skipped Script stays skipped)."""
    stored = _with_plan(post, stored, now)
    if not _counts(post, stored):
        raise InputError(
            f"{post['title'][:60]}: its Script and Shot list boxes were changed by hand. Choose "
            "which words count first."
        )
    if not stored["good_at"]:
        _change(stored, body, {"good_at": data.now_iso(), "good_by": by}, by)
    today = workflow.team_today(now, TEAM_TIMEZONE)
    service._then_write(
        lambda: _close(post, ("idea", "script"), by, today),
        f"{post['title'][:60]}: marked good to shoot, but its Idea and Script steps could not be "
        "closed. Mark them Done on the post.",
    )
    _history(post, {"plan": "good to shoot"}, by)


def _close(post: Row, steps: tuple[str, ...], by: str, today: date) -> None:
    done = {"state": workflow.DONE, "done_on": today.isoformat()}
    rows = [
        service._step_row(post["id"], {**s, **done}, by)
        for s in post["steps"]
        if s["step"] in steps and s["state"] == workflow.TODO
    ]
    if rows:
        data.save_steps(rows)


def _use_plan(post: Row, stored: Row | None, body: Row, by: str, now: datetime) -> None:
    """Put the plan's words back in the boxes; words a person typed there are set aside first."""
    stored = _with_plan(post, stored, now)
    earlier = _words_aside(post, stored, by)
    _fill(post, _change(stored, body, {"earlier": earlier}, by))
    _history(post, {"plan": "words put back"}, by)


def _put_away(post: Row, stored: Row | None, body: Row, by: str, now: datetime) -> None:
    """Write by hand again: the plan becomes an earlier version and the boxes keep their words."""
    stored = _with_plan(post, stored, now)
    entry = {"at": data.now_iso(), "by": by, "plan": stored["plan"]}
    values = {
        "state": script_data.NONE,
        "plan": None,
        "filled": None,
        "error": None,
        "good_at": None,
        "good_by": None,
        "earlier": [entry, *stored["earlier"]][: script.MAX_EARLIER],
    }
    _change(stored, body, values, by)
    _history(post, {"plan": "put away"}, by)


def _bring_back(post: Row, stored: Row | None, body: Row, by: str, now: datetime) -> None:
    """Make an earlier version the plan again; the present one is kept in its place."""
    if stored is None:
        raise InputError(f"{post['title'][:60]} has no earlier version.")
    _not_while_writing(post, stored, now)
    wanted = next(
        (e for e in stored["earlier"] if e.get("plan") and e["at"] == body.get("at")), None
    )
    if wanted is None:
        raise InputError("That earlier version is not there any more: reload the page.")
    rest = {**stored, "earlier": [e for e in stored["earlier"] if e is not wanted]}
    values = {
        "state": script_data.READY,
        "plan": wanted["plan"],
        "earlier": script.set_aside(rest, post),
        "error": None,
        "good_at": None,
        "good_by": None,
    }
    _fill(post, _change(stored, body, values, by))
    _history(post, {"plan": "earlier version back"}, by)


Action = Callable[[Row, Row | None, Row, str, datetime], None]
ACTIONS: Final[dict[str, Action]] = {
    "write": _write,
    "save": _save_plan,
    "good": _good,
    "use-plan": _use_plan,
    "put-away": _put_away,
    "bring-back": _bring_back,
}


# --------------------------------------------------------------------------------------- helpers
def _with_plan(post: Row, stored: Row | None, now: datetime) -> Row:
    if stored is None or not stored["plan"]:
        raise InputError(f"{post['title'][:60]} has no shot plan yet.")
    _not_while_writing(post, stored, now)
    return stored


def _not_while_writing(post: Row, stored: Row, now: datetime) -> None:
    if script_data.is_writing(stored, now):
        raise InputError(
            f"{post['title'][:60]}: Flowmerce is writing its script. Wait a minute or two, then "
            "change it."
        )


def _version(body: Row) -> int:
    """The script's version on the person's screen; 0 when there was none."""
    try:
        return int(body.get("version") or 0)
    except TypeError, ValueError:
        raise InputError(
            "Reload the post and try again (its script's version is missing)."
        ) from None


def _change(stored: Row, body: Row, values: Row, by: str) -> Row:
    """Save the row from the copy the person saw. A plan in the values settles a failed try."""
    if "state" not in values:
        values = {**values, "state": script_data.READY, "error": None}
    saved = script_data.change(stored, _version(body), {**values, **script_data.by_person(by)})
    if saved is None:
        raise service._conflict("script", script_data.script(stored["post_id"]) or stored)
    return saved


def _words_aside(post: Row, stored: Row, by: str) -> list[Row]:
    words = script.persons_words(post, stored)
    entry = [{"at": data.now_iso(), "by": by, "words": words}] if words else []
    return [*entry, *stored["earlier"]][: script.MAX_EARLIER]


def _fill(post: Row, stored: Row) -> None:
    service._then_write(
        lambda: script.fill_boxes(stored, stored["plan"]),
        f"{post['title'][:60]}: the shot plan is saved, but its words are not in the post's boxes "
        'yet. Press "Use the shot plan\'s words".',
    )


def _history(post: Row, change: Row, by: str) -> None:
    """The post's history line; losing one never undoes a press that worked."""
    workspace = service._store_by_id(post["store_id"])["workspace_id"]
    try:
        data.add_history(workspace, "post", post["id"], change, by)
    except SupabaseError as e:
        log.warning("Instagram script: history of post %s not stored (%s)", post["id"], e.message)

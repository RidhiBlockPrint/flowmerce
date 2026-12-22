"""Writing a post's script and shot plan (owner, 22 Dec 2026: "Build part B";
docs/plans/instagram-content-engine.md, section 4). An approved idea starts it (engine_ideas.py), or
somebody presses "Write the script" on a post of their own; a request ("make it 15 seconds") or
words changed while the engine was off rewrite it.

One run: gather the post, its brief, products and guide; ask Claude; check the answer
(script_checks.py); send it back once with what was wrong; store the plan and only then put its
words in the post's older boxes. Nothing is filmed, posted or changed in a shop.

How it runs in the background, tries again and stores is claude_run.py.

Error strategy
  * claude_run.py's: loud before a cent is spent, a failed run says why with Try again, one second
    try after a failed check, and an answer already paid for is stored again;
  * loud too: not enough of the week's money (`check_can_write`);
  * a plan whose second try still fails a check is shown with the problem marked, never hidden;
  * words that could not be put in the older boxes: the plan is stored, and the post offers to copy
    them (script_service.py);
  * quiet and noted: product photos Claude could not open.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from typing import Any, Final

from ..seo.services import ai_budget
from ..seo.services.image_prompts import small
from ..seo.services.sync import products_for
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import (
    checks,
    claude_run,
    data,
    engine_budget,
    engine_data,
    engine_inputs,
    pack_data,
    script_checks,
    script_data,
    script_rules,
    script_write,
    service,
    written_row,
)

log = logging.getLogger(__name__)

Row = dict[str, Any]
PRODUCTS_SHOWN: Final = 12  # the post's own first, then one of each kind
MAX_EARLIER: Final = 6  # versions kept
PROMISED_DAYS: Final = 7  # money is held a week for a first script that failed
FILL_TRIES: Final = 3
MONEY: Final = {
    script_data.FIRST: engine_budget.SCRIPT,
    script_data.REWRITE: engine_budget.REWRITE,
}


# ------------------------------------------------------------------------------- may it run now?
def check_can_write(brand: str, kind: str, promised: float) -> None:
    """Raise HttpError with what to do when a script cannot be paid for or written properly."""
    claude_run.check_set_up(brand, "script")
    engine_budget.check((MONEY[kind],), promised)


def promised_usd(
    rows: Iterable[Row], now: datetime, besides: str = "", first: bool = False
) -> float:
    """What the week still owes to other scripts (`rows`: script_data.open_scripts): those being
    written, and, unless this is itself a `first` script, the first ones that failed lately and wait
    for Try again. `besides` is the post asking."""
    since = now - timedelta(days=PROMISED_DAYS)
    owed = [
        r
        for r in rows
        if r["post_id"] != besides
        and (
            written_row.is_writing(r, now)
            or (not first and _waits_for_its_first(r) and _moment(r["started_at"]) > since)
        )
    ]
    return round(sum(ai_budget.ESTIMATE_USD[MONEY[r["kind"]]] for r in owed), 2)


def _promised_to_others(post: Row, kind: str, now: datetime) -> float:
    workspace = service._store_by_id(post["store_id"])["workspace_id"]
    rows = script_data.open_scripts(workspace)
    scripts = promised_usd(rows, now, besides=post["id"], first=kind == script_data.FIRST)
    return round(scripts + pack_data.owed_usd(now), 2)


def _waits_for_its_first(row: Row) -> bool:
    return bool(row["kind"] == script_data.FIRST and row["state"] != written_row.READY)


def _moment(value: Any) -> datetime:
    return datetime.fromisoformat(str(value))


# ------------------------------------------------------------------------------------- starting
def start(post: Row, stored: Row | None, order: Row, by: str, now: datetime, version: int) -> None:
    """Check, claim the post's row and write in the background. `order` is {kind, ask}; `version` is
    the one the person saw (0 when there was no script). While somebody's try is running this does
    nothing: theirs is the one."""
    brand, kind = service._brand_of(post["store_id"]), order["kind"]
    claimed = claude_run.claim(
        script_data.TABLE,
        post,
        claude_run.Press(stored, version, by, now),
        order,
        lambda: check_can_write(brand, kind, _promised_to_others(post, kind, now)),
    )
    if claimed is not None:
        _in_background(claimed)


def _in_background(claimed: Row) -> None:
    claude_run.in_background(run, claimed, "script")


def start_for_new_post(post_id: str, by: str, now: datetime) -> str:
    """Write the script of a post just made from an approved idea; '' when it started, otherwise
    why not. Never raises: the approval stands without a script."""
    try:
        post = data.post(post_id)
        if post is None or script_data.script(post_id) is not None:
            return ""
        if persons_words(post, None):
            return 'Somebody already wrote words for it. Press "Write the script" on the post.'
        start(post, None, {"kind": script_data.FIRST, "ask": None}, by, now, 0)
    except HttpError as e:
        return str(e.message)
    except SupabaseError as e:
        log.warning("Instagram script: not started for post %s (%s)", post_id, e.message)
        if engine_data.not_set_up(e):
            return f"Run {script_data.SQL_FILE} in Supabase first."
        return e.message
    return ""


# -------------------------------------------------------------------------------------- one run
def run(claimed: Row) -> None:
    """Write one claimed script. Never raises: the post shows the outcome."""
    claude_run.run(claimed, "script", _write, script_data.save_try)


def _write(claimed: Row, spent: list[float]) -> None:
    if not _goes_on(claimed):
        return
    post = data.post(claimed["post_id"]) or service._missing("post", claimed["post_id"])
    material = _material(post, claimed)
    kind = MONEY[claimed["kind"]]

    def write(before: claude_run.Written | None) -> claude_run.Written:
        told, last = (_told(before.wrong), before.words) if before else ([], None)
        plan, seen, cost = script_write.write(material, kind, told, last)
        spent.append(cost)
        return claude_run.Written(plan, seen, _wrong(plan, post))

    def may_try_again() -> bool:
        now = _moment(data.now_iso())
        engine_budget.check((kind,), _promised_to_others(post, claimed["kind"], now))
        return _goes_on(claimed)

    best = claude_run.best_of_two(write, may_try_again, f"script of post {post['id']}")
    notes = [] if best.seen else ["Written without seeing the product photos: check the prints."]
    _keep(claimed, best.words, notes, spent)


def _goes_on(claimed: Row) -> bool:
    return claude_run.goes_on(claimed, "script", script_data.save_try)


def _told(wrong: list[Row]) -> list[str]:
    return [w["text"] if w["row"] is None else f"Row {w['row'] + 1}: {w['text']}" for w in wrong]


def _wrong(plan: Row, post: Row) -> list[Row]:
    """The new plan's problems, with its own draft caption in place of the post's."""
    return script_checks.problems(plan, known(post, caption=plan["caption"]))


def known(post: Row, caption: str | None = None) -> script_checks.Known:
    """What a post's plan is checked against, as things stand now."""
    brand = service._brand_of(post["store_id"])
    return script_checks.Known(
        fmt=post["format"],
        day=date.fromisoformat(str(post["publish_day"])),
        in_shop={str(p["handle"]) for p in products_for(brand)},
        confirmed_claims=checks.confirmed_for(brand),
        limits=service.TEXT_LIMITS,
        caption=str(post.get("caption") or "") if caption is None else caption,
        hashtags=str(post.get("hashtags") or ""),
    )


def _material(post: Row, claimed: Row) -> script_write.Material:
    brand = service._brand_of(post["store_id"])
    products = shown_products(brand, post)
    places = service.filming_places(claimed["workspace_id"])
    place = _teams_place(post, claimed["filled"])
    chosen = {str(p["id"]) for p in post.get("products") or []}
    return script_write.Material(
        brand=brand,
        guide=engine_inputs.guide(brand),
        fmt=post["format"],
        title=post["title"],
        day=date.fromisoformat(str(post["publish_day"])),
        brief=brief_of(post),
        products=products,
        chosen=[code for code, p in products.items() if p["id"] in chosen],
        confirmed_claims=checks.confirmed_for(brand),
        places={place: places.get(place, place)} if place else places,
        typed=persons_words(post, claimed),
        plan=claimed["plan"],
        ask=claimed["ask"] or "",
    )


def persons_words(post: Row, stored: Row | None) -> Row:
    """The words a person has in the boxes a plan fills: all of them while there is no plan, only a
    change of theirs while there is one."""
    boxes = script_rules.shape_of(post["format"]).boxes
    typed = script_rules.typed_words(post, boxes)
    if stored and stored["plan"] and plan_state(post, stored) != script_rules.CHANGED:
        return {}
    return typed


def plan_state(post: Row, stored: Row) -> str:
    """Whether the post's boxes still hold the stored plan's words (script_rules.box_state)."""
    wanted = script_rules.fitting(script_rules.boxes(stored["plan"]), service.TEXT_LIMITS)
    return script_rules.box_state(post, wanted, stored["filled"])


def brief_of(post: Row) -> str:
    """What the post is about: its notes without what is for the team only, and the team's own idea
    when the notes do not carry it already."""
    private = (engine_data.OUR_FIGURE, engine_data.SOURCES)
    notes = [p for p in str(post.get("notes") or "").split("\n\n") if not p.startswith(private)]
    idea = data.idea(post["idea_id"]) if post.get("idea_id") else None
    told = str((idea or {}).get("description") or "")
    return "\n\n".join([*([told] if told and told not in "\n\n".join(notes) else []), *notes])


def shown_products(brand: str, post: Row) -> dict[str, dict[str, str]]:
    """The products Claude may use, by code (P1...), each with its photo: the ones chosen for the
    post first, then others of the store, one of each kind in turn."""
    live = {str(p["handle"]): p for p in products_for(brand) if p.get("image_url")}
    chosen = [str(p["id"]) for p in post.get("products") or [] if str(p["id"]) in live]
    week = date.fromisoformat(str(post["publish_day"]))
    others = [p["id"] for p in engine_inputs.products(brand, [], week).values()]
    handles = list(dict.fromkeys([*chosen, *others]))[:PRODUCTS_SHOWN]
    return {
        f"P{n}": {
            "id": handle,
            "title": str(live[handle]["title"]),
            "photo": small(str(live[handle]["image_url"]), engine_inputs.PHOTO_WIDTH),
        }
        for n, handle in enumerate(handles, 1)
    }


# --------------------------------------------------------------------------------------- storing
def _keep(claimed: Row, plan: Row, notes: list[str], spent: list[float]) -> None:
    """Store the plan with the version before it set aside, then put its words in the post."""
    post = data.post(claimed["post_id"]) or service._missing("post", claimed["post_id"])
    rewritten = claimed["kind"] == script_data.REWRITE
    values = {
        "state": written_row.READY,
        "plan": plan,
        "notes": notes,
        "earlier": set_aside(claimed, post),
        "rewrites": claimed["rewrites"] + rewritten,
        "finished_at": data.now_iso(),
        "updated_at": data.now_iso(),
        "good_at": None,
        "good_by": None,
        "cost_usd": claude_run.cost(claimed, spent),
        "version": claimed["version"] + 1,
    }
    if not claude_run.store(claimed, values, "script", script_data.save_try):
        return
    change = {"plan": "rewritten" if rewritten else "written"}
    try:
        fill_boxes(claimed, plan)
        data.add_history(
            claimed["workspace_id"],
            "post",
            claimed["post_id"],
            change,
            engine_data.BY,
            claimed["ask"],
        )
    except SupabaseError as e:  # the plan is stored; the post offers to put its words in the boxes
        log.error("Instagram script: post %s, after its plan: %s", claimed["post_id"], e.message)


def set_aside(stored: Row, post: Row) -> list[Row]:
    """The earlier versions, newest first, with the present plan and a person's own words in the
    boxes added: nothing anybody wrote is lost when a new version comes."""
    now = {"at": data.now_iso(), "by": stored.get("updated_by")}
    entries: list[Row] = []
    if words := persons_words(post, stored):
        entries.append({**now, "words": words})
    if stored["plan"]:
        entries.append({**now, "plan": stored["plan"]})
    return [*entries, *stored["earlier"]][:MAX_EARLIER]


def fill_boxes(stored: Row, plan: Row) -> None:
    """Put the plan's words in the post's older boxes, and its draft caption, products and filming
    place where the team has none of their own; then note what was put there. A person's save at the
    same moment is read again first, never overwritten."""
    boxes = script_rules.fitting(script_rules.boxes(plan), service.TEXT_LIMITS)
    for _ in range(FILL_TRIES):
        post = data.post(stored["post_id"]) or service._missing("post", stored["post_id"])
        caption = _caption(post, plan, stored["filled"])
        extra: Row = {"caption": caption} if caption else {}
        if not post.get("products") and (shown := _shown_in(plan)):
            extra["products"] = shown
        teams = _teams_place(post, stored["filled"])
        if not teams and (place := _place_of(plan, stored["workspace_id"])):
            extra["place"] = place
        if written_row.fill_post(post, {**boxes, **extra}):
            ours = {k: v for k, v in (stored["filled"] or {}).items() if k in ("caption", "place")}
            put = {k: v for k, v in extra.items() if k in ("caption", "place")}
            script_data.save_try(stored, {"filled": {**boxes, "caption": "", **ours, **put}})
            return
    raise SupabaseError(
        "conflict", f"{post['title'][:60]}: somebody else is saving it; copy the words again."
    )


def _caption(post: Row, plan: Row, filled: Row | None) -> str:
    """The draft caption, only while the post has none or still has Flowmerce's own."""
    now = str(post.get("caption") or "")
    return str(plan["caption"]) if now in ("", (filled or {}).get("caption")) else ""


def _teams_place(post: Row, filled: Row | None) -> str:
    """The filming place a person chose; '' while there is none or it is the one Flowmerce put."""
    place = str(post.get("place") or "")
    return "" if place == (filled or {}).get("place") else place


def _place_of(plan: Row, workspace: str) -> str:
    """The plan's filming place while the team still has it on its list; else ''."""
    place = str(plan.get("filming_place") or "")
    return place if place and place in service.filming_places(workspace) else ""


def _shown_in(plan: Row) -> list[Row]:
    found = {p["id"]: p for r in plan["rows"] for p in r["products"] if p["id"]}
    return list(found.values())[: service.MAX_LINKS]

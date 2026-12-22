"""Writing a post's script and shot plan (owner, 22 Dec 2026: "Build part B";
docs/plans/instagram-content-engine.md, section 4). An approved idea starts it (engine_ideas.py), or
somebody presses "Write the script" on a post of their own; a request ("make it 15 seconds") or
words changed while the engine was off rewrite it.

One run: gather the post, its brief, products and guide; ask Claude; check the answer
(script_checks.py); send it back once with what was wrong; store the plan and only then put its
words in the post's older boxes. Nothing is filmed, posted or changed in a shop.

It runs on its own thread, so the person can leave. The row in ig_script is the lock
(script_data.py): one try a post, and two copies of Flowmerce never pay twice for one press. At most
AT_ONCE runs talk to Claude at the same time; the rest wait their turn.

Error strategy
  * loud, before a cent is spent: no Claude key, no brand guide on this computer, or not enough of
    the week's money (`check_can_write`);
  * a run that fails says why on the post, with Try again; the plan before it stays. One cut off by
    a restart becomes Try again after 35 minutes;
  * a plan whose second try still fails a check is shown with the problem marked, never hidden;
  * words that could not be put in the older boxes: the plan is stored, and the post offers to copy
    them (script_service.py);
  * an answer already paid for is stored again a few times when the database does not answer;
  * quiet and noted: product photos Claude could not open.
Memory: text only, nothing kept after a run.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Collection, Iterable
from datetime import date, datetime, timedelta
from typing import Any, Final

from ..seo.config import config as seo_config
from ..seo.integrations import claude
from ..seo.services import ai_budget
from ..seo.services.image_prompts import small
from ..seo.services.sync import products_for
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import (
    checks,
    data,
    engine_budget,
    engine_data,
    engine_inputs,
    script_checks,
    script_data,
    script_rules,
    script_write,
    service,
)

log = logging.getLogger(__name__)

Row = dict[str, Any]
AT_ONCE: Final = 2
PRODUCTS_SHOWN: Final = 12  # the post's own first, then one of each kind
MAX_EARLIER: Final = 6  # versions kept
PROMISED_DAYS: Final = 7  # money is held a week for a first script that failed
FILL_TRIES: Final = 3
STORE_WAITS: Final = (2, 10, 30)  # seconds between tries to store an answer already paid for
CUT_OFF: Final = "Writing stopped half-way (Flowmerce was restarted, or Claude took too long)."
MONEY: Final = {
    script_data.FIRST: engine_budget.SCRIPT,
    script_data.REWRITE: engine_budget.REWRITE,
}

_slots = threading.BoundedSemaphore(AT_ONCE)


# ------------------------------------------------------------------------------- may it run now?
def check_can_write(brand: str, kind: str, promised: float) -> None:
    """Raise HttpError with what to do when a script cannot be paid for or written properly."""
    if not claude.configured():
        raise HttpError(412, "Claude is not connected on this server.", "pending_setup")
    if not engine_inputs.guide(brand):
        name = seo_config.brands[brand].name
        raise HttpError(
            412,
            f"The brand guide of {name} is not on this server, so no script is written: without it "
            "it would not sound like the brand.",
            "pending_setup",
        )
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
            script_data.is_writing(r, now)
            or (not first and _waits_for_its_first(r) and _moment(r["started_at"]) > since)
        )
    ]
    return round(sum(ai_budget.ESTIMATE_USD[MONEY[r["kind"]]] for r in owed), 2)


def _promised_to_others(script: Row, now: datetime) -> float:
    return promised_usd(
        script_data.open_scripts(script["workspace_id"]),
        now,
        besides=script["post_id"],
        first=script["kind"] == script_data.FIRST,
    )


def _waits_for_its_first(row: Row) -> bool:
    return bool(row["kind"] == script_data.FIRST and row["state"] != script_data.READY)


def _moment(value: Any) -> datetime:
    return datetime.fromisoformat(str(value))


# ------------------------------------------------------------------------------------- starting
def start(post: Row, stored: Row | None, order: Row, by: str, now: datetime, version: int) -> None:
    """Check, claim the post's row and write in the background. `order` is {kind, ask}; `version` is
    the one the person saw (0 when there was no script). While somebody's try is running this does
    nothing: theirs is the one."""
    if script_data.is_writing(stored, now):
        return
    if (stored or {}).get("version", 0) != version:
        raise service._conflict("script", stored or {})
    workspace = service._store_by_id(post["store_id"])["workspace_id"]
    new = {"post_id": post["id"], "workspace_id": workspace}
    promised = _promised_to_others({**new, "kind": order["kind"]}, now)
    check_can_write(service._brand_of(post["store_id"]), order["kind"], promised)
    claimed = script_data.claim(stored, new, order, by, now)
    if claimed is None:
        fresh = script_data.script(post["id"])
        if script_data.is_writing(fresh, now):
            return
        raise service._conflict("script", fresh or {})
    _in_background(claimed)


def _in_background(claimed: Row) -> None:
    name = f"instagram-script-{claimed['post_id'][:8]}"
    threading.Thread(target=run, args=(claimed,), name=name, daemon=True).start()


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
    with _slots:
        spent: list[float] = []
        try:
            _write(claimed, spent)
        except claude.ClaudeError as e:
            _fail(claimed, str(e), spent)
        except HttpError as e:
            _fail(claimed, str(e.message), spent)
        except SupabaseError as e:
            _fail(claimed, f"The database did not answer: {e.message}", spent)
        except Exception as e:  # noqa: BLE001 - background thread boundary; shown on the post
            log.exception("Instagram script: writing post %s crashed", claimed["post_id"])
            _fail(claimed, f"Unexpected error: {type(e).__name__}", spent)


def _write(claimed: Row, spent: list[float]) -> None:
    if not _goes_on(claimed):
        return
    post = data.post(claimed["post_id"]) or service._missing("post", claimed["post_id"])
    material = _material(post, claimed)
    kind = MONEY[claimed["kind"]]
    plan, seen, cost = script_write.write(material, kind, [], None)
    spent.append(cost)
    if wrong := _wrong(plan, post):
        plan, seen = _second_try(claimed, material, kind, plan, wrong, seen, spent, post)
    notes = [] if seen else ["Written without seeing the product photos: check the prints."]
    _keep(claimed, plan, notes, spent)


def _goes_on(claimed: Row) -> bool:
    """Start the 35 minutes now; False when a newer try or a person has the row."""
    if script_data.save_try(claimed, {"started_at": data.now_iso()}):
        return True
    log.warning("Instagram script: an older try for post %s stopped.", claimed["post_id"])
    return False


def _second_try(
    claimed: Row,
    material: script_write.Material,
    kind: str,
    plan: Row,
    wrong: list[Row],
    seen: bool,
    spent: list[float],
    post: Row,
) -> tuple[Row, bool]:
    """Send the plan back once with what was wrong; the better of the two. The first one stays when
    the second cannot be paid for or does not arrive."""
    try:
        engine_budget.check((kind,), _promised_to_others(claimed, _moment(data.now_iso())))
        if not _goes_on(claimed):
            return plan, seen
        again, saw, cost = script_write.write(material, kind, _told(wrong), plan)
    except (HttpError, claude.ClaudeError, SupabaseError) as e:
        log.warning("Instagram script: no second try for post %s (%s)", claimed["post_id"], e)
        return plan, seen
    spent.append(cost)
    return (plan, seen) if len(_wrong(again, post)) > len(wrong) else (again, saw)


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
    chosen = {str(p["id"]) for p in post.get("products") or []}
    return script_write.Material(
        brand=brand,
        guide=engine_inputs.guide(brand),
        fmt=post["format"],
        title=post["title"],
        day=date.fromisoformat(str(post["publish_day"])),
        brief=_brief(post),
        products=products,
        chosen=[code for code, p in products.items() if p["id"] in chosen],
        confirmed_claims=checks.confirmed_for(brand),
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


def _brief(post: Row) -> str:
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
        "state": script_data.READY,
        "plan": plan,
        "notes": notes,
        "earlier": set_aside(claimed, post),
        "rewrites": claimed["rewrites"] + rewritten,
        "finished_at": data.now_iso(),
        "updated_at": data.now_iso(),
        "good_at": None,
        "good_by": None,
        "cost_usd": _cost(claimed, spent),
        "version": claimed["version"] + 1,
    }
    if not _stored(claimed, values):
        log.warning("Instagram script: a late answer for post %s was ignored.", claimed["post_id"])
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


def _stored(claimed: Row, values: Row) -> bool:
    """Store an answer already paid for, trying again while the database does not answer: writing
    the same try twice changes nothing."""
    for wait in STORE_WAITS:
        try:
            return script_data.save_try(claimed, values)
        except SupabaseError as e:
            post_id = claimed["post_id"]
            log.warning("Instagram script: post %s not stored yet (%s)", post_id, e.message)
            time.sleep(wait)
    return script_data.save_try(claimed, values)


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
    """Put the plan's words in the post's older boxes, and its draft caption and products where the
    team has none of their own; then note what was put there. A person's save at the same moment is
    read again first, never overwritten."""
    boxes = script_rules.fitting(script_rules.boxes(plan), service.TEXT_LIMITS)
    for _ in range(FILL_TRIES):
        post = data.post(stored["post_id"]) or service._missing("post", stored["post_id"])
        caption = _caption(post, plan, stored["filled"])
        extra: Row = {"caption": caption} if caption else {}
        if not post.get("products") and (shown := _shown_in(plan)):
            extra["products"] = shown
        if script_data.fill_post(post, {**boxes, **extra}):
            kept = (stored["filled"] or {}).get("caption", "")
            script_data.save_try(stored, {"filled": {**boxes, "caption": caption or kept}})
            return
    raise SupabaseError(
        "conflict", f"{post['title'][:60]}: somebody else is saving it; copy the words again."
    )


def _caption(post: Row, plan: Row, filled: Row | None) -> str:
    """The draft caption, only while the post has none or still has Flowmerce's own."""
    now = str(post.get("caption") or "")
    return str(plan["caption"]) if now in ("", (filled or {}).get("caption")) else ""


def _shown_in(plan: Row) -> list[Row]:
    found = {p["id"]: p for r in plan["rows"] for p in r["products"] if p["id"]}
    return list(found.values())[: service.MAX_LINKS]


def _cost(claimed: Row, spent: Collection[float]) -> float:
    return round(float(claimed["cost_usd"] or 0) + sum(spent), 4)


def _fail(claimed: Row, message: str, spent: list[float]) -> None:
    """Say on the post why nothing was written; the plan before it stays."""
    log.warning("Instagram script: post %s was not written: %s", claimed["post_id"], message)
    values = {
        "state": script_data.FAILED,
        "error": message[:1000],
        "cost_usd": _cost(claimed, spent),
        "version": claimed["version"] + 1,
    }
    try:
        script_data.save_try(claimed, values)
    except SupabaseError as e:  # the row stays "writing" and counts as cut off after 35 minutes
        log.error("Instagram script: the failure could not be stored (%s)", e.message)

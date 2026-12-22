"""Writing a post's final pack (owner, 22 Dec 2026: "Build part C";
docs/plans/instagram-content-engine.md, section 6): caption, hashtags, alt text, the music's mood
and a ready reply. The final cut's link starts it, or somebody presses "Write the final pack".

One run: gather the post, what was filmed, its products, creators and guide; ask Claude; check the
answer (pack_checks.py); send it back once with what was wrong; store it and only then put its words
in the post's own boxes, never over words of a person. Nothing is posted.

How it runs in the background, tries again and stores is claude_run.py.

Error strategy
  * claude_run.py's: loud before a cent is spent, a failed run says why with Try again, one second
    try after a failed check, and an answer already paid for is stored again;
  * loud too: the week's shared Claude limit is used up. Packs wait for nothing else: not for the
    blogs, not for the engine's own $10 (a team that has filmed gets its caption);
  * quiet and logged: the similar brands or the creators of the post cannot be read, a final cut
    whose pack could not be started (the post says why and offers the button);
  * quiet and noted on the post: product photos Claude could not open.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any, Final

from ..seo.services import ai_budget
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import (
    checks,
    claude_run,
    creator_data,
    data,
    engine_budget,
    engine_data,
    engine_inputs,
    pack_checks,
    pack_data,
    pack_write,
    script,
    script_data,
    script_rules,
    service,
    written_row,
)
from .config import creator_work_on

log = logging.getLogger(__name__)

Row = dict[str, Any]
FILMED: Final = ("hook", "script", "voiceover", "on_screen_text")
FILL_TRIES: Final = 3


# ------------------------------------------------------------------------------- may it run now?
def check_can_write(brand: str) -> None:
    """Raise HttpError with what to do when a pack cannot be paid for or written properly."""
    claude_run.check_set_up(brand, "final pack")
    ai_budget.check(engine_budget.PACK)


def is_captioned(post: Row) -> bool:
    """Whether the post's format has a caption to write; a Story has none, only its link."""
    return script_rules.shape_of(post["format"]).captioned


# ------------------------------------------------------------------------------------- starting
def start(post: Row, press: claude_run.Press, ask: str | None) -> None:
    """Check, claim the post's row and write in the background. While somebody's try is running this
    does nothing: theirs is the one."""
    brand = service._brand_of(post["store_id"])
    claimed = claude_run.claim(
        pack_data.TABLE, post, press, {"ask": ask}, lambda: check_can_write(brand)
    )
    if claimed is not None:
        _in_background(claimed)


def start_after_cut(post_id: str, by: str, now: datetime) -> None:
    """The final cut is there: write the pack, unless there is one, the post is checked already, or
    the team wrote every word itself. Never raises: the link and the steps stand without it, and
    the post says why."""
    try:
        post = data.post(post_id)
        stored = pack_data.pack(post_id)
        if post is None or not is_captioned(post) or (stored and stored["pack"]):
            return
        if pack_data.is_checked(post) or not _boxes(post) & _free(post, stored):
            return
        start(post, claude_run.Press(stored, (stored or {}).get("version", 0), by, now), None)
    except (HttpError, SupabaseError) as e:
        log.warning("Instagram final pack: not started for post %s (%s)", post_id, e.message)


def _in_background(claimed: Row) -> None:
    claude_run.in_background(run, claimed, "pack")


# -------------------------------------------------------------------------------------- one run
def run(claimed: Row) -> None:
    """Write one claimed pack. Never raises: the post shows the outcome."""
    claude_run.run(claimed, "pack", _write, pack_data.save_try)


def _write(claimed: Row, spent: list[float]) -> None:
    if not _goes_on(claimed):
        return
    post = data.post(claimed["post_id"]) or service._missing("post", claimed["post_id"])
    credit = credit_of(post["id"])
    material = _material(post, claimed, credit)
    known = pack_checks.Known(script.known(post), credit, engine_inputs.similar_brands([]))

    def write(before: claude_run.Written | None) -> claude_run.Written:
        told, last = (_told(before.wrong), before.words) if before else ([], None)
        words, seen = pack_write.write(material, told, last, spent)
        wrong = [*pack_checks.problems(words, known), *pack_checks.missing(words)]
        return claude_run.Written(words, seen, wrong)

    def may_try_again() -> bool:
        ai_budget.check(engine_budget.PACK)
        return _goes_on(claimed)

    best = claude_run.best_of_two(write, may_try_again, f"pack of post {post['id']}")
    notes = [] if best.seen else ["Written without seeing the product photos: check the prints."]
    _keep(claimed, best.words, notes, spent)


def _goes_on(claimed: Row) -> bool:
    return claude_run.goes_on(claimed, "pack", pack_data.save_try)


def _told(wrong: list[Row]) -> list[str]:
    return [f"{w['part'].replace('_', ' ')}: {w['text']}" for w in wrong]


def _material(post: Row, claimed: Row, credit: list[str]) -> pack_write.Material:
    brand = service._brand_of(post["store_id"])
    chosen = {str(p["id"]) for p in post.get("products") or []}
    shown = script.shown_products(brand, post) if chosen else {}
    free = _free(post, claimed)
    return pack_write.Material(
        brand=brand,
        guide=engine_inputs.guide(brand),
        fmt=post["format"],
        title=post["title"],
        day=date.fromisoformat(str(post["publish_day"])),
        brief=script.brief_of(post),
        filmed={box: str(post[box]) for box in FILMED if post.get(box)},
        products={code: p for code, p in shown.items() if p["id"] in chosen},
        credit=credit,
        confirmed_claims=checks.confirmed_for(brand),
        typed={box: str(post[box]) for box in sorted(_boxes(post) - free) if post.get(box)},
        pack=claimed["pack"],
        ask=claimed["ask"] or "",
    )


def credit_of(post_id: str) -> list[str]:
    """The creators whose round this post reshares, without @: the only accounts a pack names."""
    if not creator_work_on():
        return []
    try:
        handles = creator_data.handles_reshared_in(post_id)
    except SupabaseError as e:
        log.warning("Instagram final pack: post %s, creators not read (%s)", post_id, e.message)
        return []
    return [h for h in handles if pack_checks.MENTION.fullmatch(f"@{h}")]


# --------------------------------------------------------------------------------------- storing
def _keep(claimed: Row, words: Row, notes: list[str], spent: list[float]) -> None:
    """Store the pack, then put its words in the post's own boxes."""
    values = {
        "state": written_row.READY,
        "pack": words,
        "notes": notes,
        "writes": claimed["writes"] + 1,
        "finished_at": data.now_iso(),
        "updated_at": data.now_iso(),
        "cost_usd": claude_run.cost(claimed, spent),
        "version": claimed["version"] + 1,
    }
    if not claude_run.store(claimed, values, "pack", pack_data.save_try):
        return
    post_id, workspace = claimed["post_id"], claimed["workspace_id"]
    try:
        _fill(claimed, words)
        change = {"pack": "written"}
        data.add_history(workspace, "post", post_id, change, engine_data.BY, claimed["ask"])
    except SupabaseError as e:  # the pack is stored; the post offers its words beside the boxes
        log.error("Instagram final pack: post %s, after its pack: %s", post_id, e.message)


def _fill(claimed: Row, words: Row) -> None:
    """Put the pack's words in the post's boxes where no person's words are, then note them. A
    person's save at the same moment is read again first, never overwritten. Once somebody approved
    or posted it the boxes stay as they are: the words stand beside them."""
    for _ in range(FILL_TRIES):
        post = data.post(claimed["post_id"]) or service._missing("post", claimed["post_id"])
        if pack_data.is_checked(post):
            return
        free = _free(post, claimed)
        new = {
            box: words[part]
            for part, box in pack_checks.BOXES.items()
            if box in free and words.get(part) and len(words[part]) <= service.TEXT_LIMITS[box]
        }
        if not new:
            return
        if written_row.fill_post(post, new):
            pack_data.save_try(claimed, {"filled": {**(claimed["filled"] or {}), **new}})
            return
    raise SupabaseError("conflict", "somebody else is saving the post; copy the words again.")


def _boxes(post: Row) -> set[str]:
    return {b for p, b in pack_checks.BOXES.items() if p in pack_checks.parts(post["format"])}


def _free(post: Row, stored: Row | None) -> set[str]:
    """The boxes Flowmerce may fill (pack_checks.free_boxes)."""
    own = script_data.script(post["id"])
    return pack_checks.free_boxes(
        post, (stored or {}).get("filled") or {}, (own or {}).get("filled") or {}
    )

"""The final pack on a post's panel, the links it needs, and what a person does with them (owner,
22 Dec 2026: "Build part C"; docs/plans/instagram-content-engine.md, sections 1, 5 and 6). pack.py
writes the pack.

The post's own Caption, Hashtags, Alt text and Audio boxes are what counts. The pack fills them
where no person wrote anything; where somebody did, their words stay and Flowmerce's stand beside
them.

Buttons (`ACTIONS`): write (the first pack, Try again, or once more with a request), the shoot's
folder, the final cut (which closes the making steps before it and starts the pack), an Amazon
address (the store's page, or a product's tagged link), and Bio changed. Approve is the Verification
step's own Done; the Instagram link closes the rest (service.update_post).

The bio link (docs/plans/instagram-content-planner-fixes.md, 3.5): every caption says the link is in
the bio, so a post says when the one last noted for its store is another. A person changes it on
Instagram and presses Bio changed; Flowmerce cannot see or change the bio itself.

Error strategy
  * loud: every save that did not happen (naming the post and what to do), a save from an older
    copy, a fourth pack, an address that is not Amazon's;
  * quiet and logged: a pack that cannot be read, or whose table is not in the database yet, never
    breaks the post; the panel says why (`available` false).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Final

from ..seo.services import ai_budget
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import (
    amazon_links,
    claude_run,
    data,
    engine_budget,
    engine_data,
    engine_write,
    pack,
    pack_checks,
    pack_data,
    script,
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
MAX_WRITES: Final = 3  # a post: the first pack and two more
FOOTAGE, FINAL_CUT = "Raw footage", "Final cut"  # the names of the two links on the post
# Under a public comment, where a link cannot be tapped; the link itself goes in a private message.
PUBLIC_REPLY: Final = "We have just sent you the link."
BEFORE_THE_CHECK: Final = workflow.STEPS[: workflow.STEPS.index("verification")]


# ------------------------------------------------------------------------------ what a page shows
def post_page(post_id: str, now: datetime) -> Row:
    """One post with its script and its final pack, read side by side."""
    answer, (stored, why) = together(
        lambda: script_service.post_page(post_id, now),
        lambda: _read(service._id(post_id, "post")),
    )
    return _joined(answer, stored, why, now)


def with_engine(answer: Row, now: datetime) -> Row:
    """A post's answer after a save, with its script and its final pack added."""
    whole, (stored, why) = together(
        lambda: script_service.with_script(answer, now), lambda: _read(answer["post"]["id"])
    )
    return _joined(whole, stored, why, now)


def with_pack(answer: Row, now: datetime) -> Row:
    """A post's answer that has its script already, with its final pack added."""
    return _joined(answer, *_read(answer["post"]["id"]), now)


def _read(post_id: str) -> tuple[Row | None, str]:
    """The post's pack, or why it cannot be read: that never breaks the post."""
    try:
        return pack_data.pack(post_id), ""
    except SupabaseError as e:
        return None, _why_unread(post_id, e)


def _why_unread(post_id: str, e: SupabaseError) -> str:
    log.warning("Instagram final pack: not read for post %s (%s)", post_id, e.message)
    if engine_data.not_set_up(e):
        return f"Run {pack_data.SQL_FILE} in Supabase, then reload."
    return f"The final pack could not be read ({e.message}). Reload to try again."


def _joined(answer: Row, stored: Row | None, why: str, now: datetime) -> Row:
    post = answer["post"]
    if not why:
        try:
            part = _part(post, stored, now)
            bio = _bio(post, part["links"], answer[service.BIO_LINK])
            return {**answer, "pack": {**part, "bio": bio}}
        except SupabaseError as e:
            why = _why_unread(post["id"], e)
    return {**answer, "pack": {"available": False, "why": why}}


def _part(post: Row, stored: Row | None, now: datetime) -> Row:
    row = stored or {}
    state = written_row.state_now(row, now) if row else written_row.NONE
    failed = state == written_row.FAILED
    credit, links = _credit_and_links(post, now) if _is_filmed(post, stored) else ([], None)
    return {
        "available": True,
        "version": row.get("version", 0),
        "state": state,
        "error": str(row.get("error") or claude_run.CUT_OFF) if failed else None,
        "ask": row.get("ask"),
        "words": row.get("pack"),
        # Each part and the post's own box it goes in; none for a Story.
        "boxes": {p: pack_checks.BOXES[p] for p in _own_words(post)},
        # Parts where the post holds a person's own words and Flowmerce wrote others.
        "beside": _beside(post, row.get("pack") or {}),
        "problems": _problems(post, row.get("pack") or {}, credit) if links else [],
        "notes": row.get("notes") or [],
        "captioned": pack.is_captioned(post),
        "writes_left": max(0, MAX_WRITES - int(row.get("writes") or 0)),
        "write_usd": ai_budget.ESTIMATE_USD[engine_budget.PACK],
        "cannot_write": "" if state == written_row.WRITING else _why_not(post),
        "cost_usd": float(row.get("cost_usd") or 0),
        "footage": _link(post, FOOTAGE),
        "final_cut": _link(post, FINAL_CUT),
        "credit": credit,
        "links": links,
        "public_reply": PUBLIC_REPLY if links and links["main"] else "",
    }


def _bio(post: Row, links: Row | None, saved: Row) -> Row | None:
    """The bio link this post needs beside the one last noted for its store (None when nobody noted
    one). Nothing when they are the same, and for a Story: its link goes on a sticker."""
    if not links or not links["main"] or not pack.is_captioned(post):
        return None
    needs = links["main"]["url"]
    last = _bios(saved).get(service._brand_of(post["store_id"]))
    if last is None:
        return {"version": saved.get("version", 0), "needs": needs, "last": None}
    if last["url"] == needs:
        return None
    set_on = workflow.team_today(datetime.fromisoformat(last["at"]), TEAM_TIMEZONE)
    shown = {"url": last["url"], "by": last["by"], "set_on": set_on.isoformat()}
    return {"version": saved["version"], "needs": needs, "last": shown}


def _bios(saved: Row) -> dict[str, dict[str, str]]:
    """Each store's bio link as last noted: {url, by, at (UTC)}."""
    return dict(saved.get("value") or {})


def _is_filmed(post: Row, stored: Row | None) -> bool:
    """Whether the post is far enough for its links: the final cut or a pack is there, or Editing is
    closed. Before that nobody needs them, and the post opens with two reads less."""
    editing = next((s for s in post["steps"] if s["step"] == "editing"), None)
    closed = editing is not None and editing["state"] != workflow.TODO
    return closed or stored is not None or bool(_link(post, FINAL_CUT))


def _credit_and_links(post: Row, now: datetime) -> tuple[list[str], Row]:
    brand = service._brand_of(post["store_id"])
    credit, links = together(
        lambda: pack.credit_of(post["id"]),
        lambda: amazon_links.of_post(post, engine_write.store_name(brand), now),
    )
    return credit, links


def _beside(post: Row, words: Row) -> list[str]:
    own = _own_words(post)
    return [p for p in own if words.get(p) and words[p] != own[p]]


def _own_words(post: Row) -> dict[str, str]:
    """The post's own words in the pack's boxes; nothing for a Story."""
    return pack_checks.words_of(post, post["format"]) if pack.is_captioned(post) else {}


def _problems(post: Row, words: Row, credit: list[str]) -> list[Row]:
    """What the checks find in the words that will go out: the post's own, and the ready reply. The
    claims and the hashtag count of the post's boxes are left to its "checks to read", which has
    them already. Nothing once it is posted."""
    posted = any(
        s["step"] == workflow.POST_STEP and s["state"] == workflow.DONE for s in post["steps"]
    )
    if posted or not pack.is_captioned(post):
        return []
    going_out = {**_own_words(post), pack_checks.REPLY: str(words.get(pack_checks.REPLY) or "")}
    found = pack_checks.problems(going_out, pack_checks.Known(script.known(post), credit))
    return [p for p in found if not _in_the_checks_to_read(p)]


def _in_the_checks_to_read(problem: Row) -> bool:
    known = problem["key"].startswith("claim:") or problem["key"] == "hashtags"
    return known and problem["part"] in ("caption", "hashtags")


def _why_not(post: Row) -> str:
    """Why no pack can be written now, for the button; '' when it can."""
    try:
        pack.check_can_write(service._brand_of(post["store_id"]))
    except HttpError as e:
        return str(e.message)
    return ""


def _link(post: Row, name: str) -> str:
    """The address of the post's link of that name; '' when it has none."""
    links = post.get("assets") or []
    return next((str(x["url"]) for x in links if x.get("label") == name), "")


# ------------------------------------------------------------------------------------- the buttons
def act(post_id: str, action: str, body: Row, by: str, now: datetime) -> Row:
    """One press on the pack's part of the panel; the post's fresh answer."""
    do = ACTIONS.get(action)
    if do is None:
        raise InputError(f"Unknown final pack action '{action}'.")
    post = service._post_for_change(post_id)
    do(post, body, by, now)
    return post_page(post["id"], now)


def _write(post: Row, body: Row, by: str, now: datetime) -> None:
    """Write the pack, try again, or write it once more as the person asks. A failed try pressed
    again without words keeps what was asked."""
    title = post["title"][:60]
    if not pack.is_captioned(post):
        raise InputError(f"{title}: a Story has no caption; its link goes on a link sticker.")
    ask = service._text(body.get("ask"), "request", script_service.ASK_LIMIT)
    stored = pack_data.pack(post["id"])
    if stored and int(stored["writes"]) >= MAX_WRITES:
        raise InputError(
            f"{title}: Flowmerce already wrote it {MAX_WRITES} times. Change the words by hand."
        )
    if not ask and stored and written_row.settled(stored) == written_row.FAILED:
        ask = str(stored["ask"] or "")
    pack.start(post, claude_run.Press(stored, script_service._version(body), by, now), ask or None)


def _footage(post: Row, body: Row, by: str, now: datetime) -> None:
    """The folder with the raw clips: one link, no step closes."""
    _save_link(post, FOOTAGE, body, by)


def _final_cut(post: Row, body: Row, by: str, now: datetime) -> None:
    """The finished video or pictures: Idea, Script, Shoot and Editing close where they are still
    open, and the final pack is written."""
    _save_link(post, FINAL_CUT, body, by)
    today = workflow.team_today(now, TEAM_TIMEZONE)
    service._then_write(
        lambda: service._close(post, BEFORE_THE_CHECK, by, today),
        f"{post['title'][:60]}: the final cut is saved, but its steps could not be closed. Mark "
        "them Done on the post.",
    )
    pack.start_after_cut(post["id"], by, now)


def _save_link(post: Row, name: str, body: Row, by: str) -> None:
    """Keep one address under its name, in its old place among the post's links."""
    url = service._https_url(body.get("url"), f"{name.lower()} link")
    if not url:
        raise InputError(f"{post['title'][:60]}: paste the {name.lower()} link first.")
    links = [dict(x) for x in post.get("assets") or []]
    new = {"label": name, "url": url}
    at = next((i for i, x in enumerate(links) if x.get("label") == name), len(links))
    links[at : at + 1] = [new]
    if len(links) > service.MAX_LINKS:
        raise InputError(
            f"{post['title'][:60]} has {service.MAX_LINKS} links already: remove one on the full "
            "post first."
        )
    values = {"assets": links, "updated_by": by, "updated_at": data.now_iso()}
    service._claim(post, service._version(body), values)
    script_service._history(post, {"link": name}, by)


def _amazon_link(post: Row, body: Row, by: str, now: datetime) -> None:
    """Keep the store's Amazon page (no product named), or a product's tagged link; an empty address
    takes it away. It counts for every post of the store."""
    handle = str(body.get("product") or amazon_links.STORE_PAGE)
    if handle and handle not in {str(p["id"]) for p in post.get("products") or []}:
        raise InputError(f"{post['title'][:60]} does not show that product: reload the page.")
    url = service._https_url(body.get("url"), "Amazon link") or ""
    if url and not amazon_links.is_amazon(url):
        raise InputError("That is not an Amazon address: it starts with https://www.amazon.com/.")
    amazon_links.save(post["store_id"], handle, url, by)


def _bio_changed(post: Row, body: Row, by: str, now: datetime) -> None:
    """Note that this person has set the store's bio link to the address they were shown."""
    title = post["title"][:60]
    url = service._https_url(body.get("url"), "bio link")
    if not url or not amazon_links.is_amazon(url):
        raise InputError(f"{title}: no Amazon link came with it, so nothing was noted. Reload.")
    version = script_service._version(body)
    workspace = service._store_by_id(post["store_id"])["workspace_id"]
    saved = data.settings(workspace).get(service.BIO_LINK, {})
    note = {"url": url, "by": by, "at": now.astimezone(UTC).isoformat()}
    bios = {**_bios(saved), service._brand_of(post["store_id"]): note}
    if not service._then_write(
        lambda: data.save_setting_once(workspace, service.BIO_LINK, bios, version, by),
        f"{title}: the new bio link was not noted. Press Bio changed again.",
    ):
        who = data.settings(workspace).get(service.BIO_LINK, {}).get("updated_by") or "someone"
        raise SupabaseError(
            "conflict", f"{who} noted a bio link a moment ago: read it, then press again if needed."
        )
    script_service._history(post, {"bio_link": url}, by)


Action = Callable[[Row, Row, str, datetime], None]
ACTIONS: Final[dict[str, Action]] = {
    "write": _write,
    "footage": _footage,
    "final-cut": _final_cut,
    "amazon-link": _amazon_link,
    "bio-changed": _bio_changed,
}

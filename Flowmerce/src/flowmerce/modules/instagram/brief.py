"""Instagram's edit briefs: who may ask for one and when, the line they wait in, and what the post
shows (owner, 22 Dec 2026: "Build the button"; docs/plans/instagram-edit-brief.md). brief_run.py
writes one.

Flowmerce writes instructions for an editor. It makes no video, changes no clip or post, closes no
step and posts nothing.

  * nothing goes to Google until a person confirmed exactly these clips: every person an adult who
    agreed to be filmed, nothing private shown (stored: who, when, which files);
  * one brief at a time on each copy of Flowmerce, in one background thread. There is no timer: a
    finish, a press and a look from an open post each start the next in line (`move_on`);
  * a run that said nothing for STALE_MINUTES was cut off (a restart). It shows "It stopped", and
    Try again goes on from the clips already watched. Every paid call is closed after 5 minutes,
    so none can still run by then.

Error strategy: asking fails loudly, before anything is sent or paid (InputError, HttpError,
DropboxError). A failed run keeps its reason on the brief. The log never holds a link or a person.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime
from typing import Any, Final

from ..seo.config import config as seo_config
from ..seo.integrations import claude, dropbox, gemini_video
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import brief_budget as money
from . import brief_data, brief_layout, brief_plan, brief_rules, brief_run, checks, data, service
from .config import day_plan_on
from .service import InputError

log = logging.getLogger(__name__)

Row = dict[str, Any]
MIN_CLIPS, MAX_CLIPS = 3, 40
MAX_BYTES: Final = 3 * 1024**3
MAX_REWRITES: Final = 3
MAX_NOTE: Final = 500
STALE_MINUTES: Final = 15
LINE_MINUTES: Final = 24 * 60  # a brief left waiting longer frees its post (its copy was off)
NOT_STARTED: Final = "It waited a day and was not started. Press Try again."
STOPPED: Final = "It stopped half-way (Flowmerce was restarted). Press Try again to go on."
WAITING: Final = "This post already has a brief being written."


# --------------------------------------------------------------------------------- what is shown
def page(post_id: str, now: datetime) -> Row:
    """Everything the box on a post shows once it is opened: its briefs, what is missing, the
    options, and the newest finished brief in full. Looking also keeps the line moving."""
    post = _post(post_id)
    move_on(now)
    versions = brief_data.versions(post["id"])
    ready = next((v for v in versions if v["state"] == brief_data.READY), None)
    return {
        "missing": _missing(post),
        "folders": folders(post),
        "versions": [_told(v) for v in versions],
        "brief": shown(ready["id"]) if ready else None,
        "outdated": ready is not None and ready["words"] != words_of(post),
        "options": _options(),
        "limits": {"clips": [MIN_CLIPS, MAX_CLIPS], "minutes": 10, "gigabytes": 3},
        "usd": _usd(),
    }


def _usd() -> Row:
    """What a brief costs, in words for the button: the usual figure and the most."""
    whole = money.most(brief_run.MAX_SECONDS)
    return {
        "most": round(sum(whole.values()), 2),
        "rewrite_most": round(sum(money.most(0).values()), 2),
    }


def _options() -> Row:
    lengths = [
        {"seconds": s, "bpm": b, "real_seconds": round(brief_rules.grid(s, b).seconds, 1)}
        for s in _lengths()
        for b in brief_rules.TEMPOS
    ]
    start = {"seconds": _starting_length(), "bpm": brief_rules.DEFAULT_TEMPO}
    return {"lengths": lengths, "start": start, "note_max": MAX_NOTE}


def _lengths() -> tuple[int, ...]:
    """The lengths a person may ask for: with the day plan's 21 seconds only while that is on
    (owner, 30 Dec 2026: a Reel of at least 21 seconds)."""
    return brief_rules.LENGTHS if day_plan_on() else brief_rules.USUAL_LENGTHS


def _starting_length() -> int:
    return brief_rules.DAY_PLAN_LENGTH if day_plan_on() else brief_rules.DEFAULT_LENGTH


def shown(brief_id: str) -> Row:
    """One finished brief: its rows for the screen and its text to copy."""
    row = brief_data.brief(_id(brief_id))
    if row is None or row["state"] != brief_data.READY:
        raise SupabaseError("not_found", "No such finished brief; reload the page.")
    brand = service._brand_of(row["store_id"])
    plan = row["plan"]
    title, store = row["words"].get("title", ""), str(seo_config.brands[brand].name)
    return {
        **_told(row),
        "rows": brief_layout.rows(plan),
        "text": brief_layout.text(title, store, plan),
        **_for_higgsfield(title, store, plan),
        "usd": round(sum(money.spent_on(row).values()), 2),
        "rewrites_left": max(0, MAX_REWRITES - _rewrites(row)),
    }


def _told(v: Row) -> Row:
    """A version as the page lists it, without the words it was written from."""
    return {k: v.get(k) for k in ("id", "version", "state", "step", "asked_by", "asked_at",
                                  "finished_at", "change", "error")}  # fmt: skip


def _rewrites(row: Row) -> int:
    return int((row.get("options") or {}).get("rewrites") or 0)


def folders(post: Row) -> list[Row]:
    """The post's footage links that are Dropbox folders: {n, label}. The page names one by its
    place, so a link never travels in an address."""
    links = post.get("assets") or []
    return [
        {"n": n, "label": str(x.get("label") or x.get("title") or "Dropbox folder")[:80]}
        for n, x in enumerate(links)
        if dropbox.is_folder_link(str(x.get("url") or ""))
    ]


def _missing(post: Row) -> list[str]:
    """What the post still needs before a brief can be asked for."""
    out = []
    if not folders(post):
        out.append("a Dropbox folder with the raw clips, under Footage and edit links")
    if not any((post.get(f) or "").strip() for f in ("hook", "voiceover", "on_screen_text")):
        out.append("the hook, voiceover or on-screen words")
    brand = service._brand_of(post["store_id"])
    if checks.open_warnings(post, checks.confirmed_for(brand)):
        out.append("the checks to read on this post: fix them or mark them as read")
    return out


def clips(post_id: str, folder: int) -> list[Row]:
    """The videos in one of the post's folders, for a person to tick and confirm."""
    found = dropbox.videos_in(_folder(_post(post_id), folder))
    if not found:
        raise InputError("There are no videos in that folder.")
    return [{k: v[k] for k in ("id", "name", "size", "hash")} for v in found]


# ------------------------------------------------------------------------------------- asking
def ask(post_id: str, body: Row, by: str, now: datetime) -> Row:
    """Write edit brief: check everything that is free to check, then put it in line."""
    post = _post(post_id)
    _ready_to_ask(post)
    if body.get("confirmed") is not True:
        raise InputError(
            "Confirm that everyone in these clips is an adult who agreed to be filmed."
        )
    folder = _folder(post, body.get("folder"))
    chosen = _chosen(folder, body.get("clips"))
    row = {
        **_new(post, body, by, now),
        "folder": folder,
        "confirmed_by": by,
        "confirmed_at": now.isoformat(),
        "clips": [{"code": f"C{n}", **c} for n, c in enumerate(chosen, 1)],
        "options": _asked_options(body),
        "change": "",
        "based_on": None,
    }
    return _in_line(row, now)


def change(brief_id: str, body: Row, by: str, now: datetime) -> Row:
    """Ask for a change: a new version from what is already known about the clips."""
    before = _stored(brief_id)
    if before["state"] != brief_data.READY:
        raise InputError("Only a finished brief can be changed.")
    if _rewrites(before) >= MAX_REWRITES:
        raise InputError(f"This brief was rewritten {MAX_REWRITES} times. Start a new one.")
    post = _post(before["post_id"])
    _ready_to_ask(post, rewrite=True)
    asked = _words(body.get("change"))
    if not asked and not body.get("seconds") and before["words"] == words_of(post):
        raise InputError("Say what should change.")
    options = {**before["options"], "rewrites": _rewrites(before) + 1}
    if body.get("seconds"):
        options |= _asked_options({**options, **body, "note": options.get("note")})
    row = {
        **_new(post, body, by, now),
        **{k: before[k] for k in ("folder", "confirmed_by", "confirmed_at", "clips")},
        "options": options,
        "change": asked or _change_in_words(before, options),
        "based_on": before["id"],
    }
    return _in_line(row, now)


def _change_in_words(before: Row, options: Row) -> str:
    """What changed when the person typed nothing."""
    if options["seconds"] != before["options"]["seconds"]:
        return f"Make it about {options['seconds']} seconds."
    return "The post's words changed: use the new words."


def try_again(brief_id: str, now: datetime) -> Row:
    """Put a failed brief back in line; it goes on from the clips already watched."""
    row = _stored(brief_id)
    _can_write()
    if row["state"] == brief_data.FAILED:
        money.check([*_others(now, row["id"]), row], _held(row), now)  # its own calls are spent
        if not brief_data.ask_again(row, _held_again(row, now), now):
            raise SupabaseError("conflict", WAITING)
    move_on(now)
    return {"id": row["id"]}


def _new(post: Row, body: Row, by: str, now: datetime) -> Row:
    return {
        "id": service._id(body.get("id"), "brief"),
        "workspace_id": data.store(service._brand_of(post["store_id"]))["workspace_id"],
        "store_id": post["store_id"],
        "post_id": post["id"],
        "version": brief_data.new_version(brief_data.versions(post["id"])),
        "place": brief_data.here(),
        "asked_by": by,
        "asked_at": now.isoformat(),
        "touched_at": now.isoformat(),
        "state": brief_data.QUEUED,
        "step": "",
        "tries": 0,
        "words": words_of(post),
        "calls": [],
    }


def _in_line(row: Row, now: datetime) -> Row:
    row["held"] = _held(row)
    money.check(_others(now, row["id"]), row["held"], now)
    if not brief_data.add(row) and brief_data.brief(row["id"]) is None:
        raise SupabaseError("conflict", WAITING)
    move_on(now)
    return {"id": row["id"]}


def _held(row: Row) -> dict[str, float]:
    """The most this brief can cost: Google is only paid for clips it has not watched."""
    known = brief_data.logs(row["workspace_id"], [c["hash"] for c in row["clips"]])
    done = all(c["hash"] in known and known[c["hash"]]["looked"] for c in row["clips"])
    return money.most(0 if done else brief_run.MAX_SECONDS)


def _held_again(row: Row, now: datetime) -> dict[str, float]:
    """For another try: what this brief cost already this week, and the most it can still cost."""
    spent = money.spent_on(row, money.week_start(now))
    return {service: usd + spent[service] for service, usd in _held(row).items()}


def _others(now: datetime, mine: str) -> list[Row]:
    return [r for r in brief_data.since(money.week_start(now)) if r["id"] != mine]


def _ready_to_ask(post: Row, rewrite: bool = False) -> None:
    _can_write()
    if post["format"] != "reel" or post["archived"]:
        raise InputError("An edit brief is for a Reel in the calendar.")
    missing = [m for m in _missing(post) if not (rewrite and m.startswith("a Dropbox"))]
    if missing:
        raise InputError(f"First add {', and '.join(missing)}.")


def _can_write() -> None:
    without = [
        name
        for name, there in (
            ("Google Gemini", gemini_video.configured()),
            ("Claude", claude.configured()),
            ("Dropbox", dropbox.configured()),
        )
        if not there
    ]
    if without:
        raise HttpError(
            412, f"{' and '.join(without)} is not connected on this server.", "pending_setup"
        )


def _for_higgsfield(title: str, store: str, plan: Row) -> Row:
    """The brief as a prompt for Higgsfield's editor, while the day plan is on; else nothing."""
    if not day_plan_on():
        return {}
    return {"higgsfield": brief_layout.higgsfield_text(title, store, plan)}


def _asked_options(body: Row) -> Row:
    seconds, bpm = body.get("seconds"), body.get("bpm")
    if seconds not in _lengths() or bpm not in brief_rules.TEMPOS:
        lengths, tempos = brief_rules.one_of(_lengths()), brief_rules.one_of(brief_rules.TEMPOS)
        raise InputError(f"Choose {lengths} seconds, and {tempos} beats a minute.")
    return {"seconds": seconds, "bpm": bpm, "note": _words(body.get("note"))}


def _words(value: Any) -> str:
    return service._text(value, "note", MAX_NOTE).strip()


def _chosen(folder: str, wanted: Any) -> list[Row]:
    """The confirmed clips as they are in the folder now. `wanted` holds {id, hash} as the person
    saw them: a clip replaced since then needs a new look."""
    asked = [c for c in wanted if isinstance(c, dict)] if isinstance(wanted, list) else []
    ticked = {str(c.get("id")): str(c.get("hash")) for c in asked}
    there = {c["id"]: c for c in dropbox.videos_in(folder)}
    if changed := [i for i, h in ticked.items() if i not in there or there[i]["hash"] != h]:
        raise InputError(
            f"{len(changed)} of the clips changed in Dropbox since you ticked them. Press "
            "Load clips again and confirm them."
        )
    chosen = [c for i, c in there.items() if i in ticked]
    chosen = list({c["hash"]: c for c in chosen}.values())  # the same video twice counts once
    if not MIN_CLIPS <= len(chosen) <= MAX_CLIPS:
        raise InputError(f"Choose {MIN_CLIPS} to {MAX_CLIPS} different clips.")
    if sum(c["size"] for c in chosen) > MAX_BYTES:
        raise InputError("These clips are more than 3 GB together. Leave some out.")
    return chosen


def _folder(post: Row, n: Any) -> str:
    if n not in [f["n"] for f in folders(post)] or isinstance(n, bool):
        raise InputError("Choose the Dropbox folder with the raw clips.")
    return str(post["assets"][n]["url"])


def words_of(post: Row) -> dict[str, str]:
    """The post's words a brief is written from; when they change the brief is out of date."""
    fields = (*brief_plan.GUIDE_FIELDS, *brief_plan.SCREEN_FIELDS)
    return {f: str(post.get(f) or "") for f in fields}


def _post(post_id: str) -> Row:
    return service._post_for_change(post_id)


def _stored(brief_id: str) -> Row:
    row = brief_data.brief(_id(brief_id))
    if row is None:
        raise SupabaseError("not_found", "No such brief; reload the page.")
    return row


def _id(value: str) -> str:
    return service._id(value, "brief")


# ------------------------------------------------------------------------------------ the line
def move_on(now: datetime) -> None:
    """Free the line of runs that were cut off, then start the next brief of this copy, if none
    runs. The database lets one through."""
    brief_data.give_up(brief_data.RUNNING, now, STALE_MINUTES, STOPPED)
    brief_data.give_up(brief_data.QUEUED, now, LINE_MINUTES, NOT_STARTED)
    waiting = brief_data.next_in_line()
    claimed = brief_data.claim(waiting, now) if waiting else None
    if claimed:
        start(claimed)


def start(claimed: Row) -> None:
    """Write a claimed brief in the background."""
    threading.Thread(
        target=_write_then_next, args=(claimed,), name="instagram-brief", daemon=True
    ).start()


def _write_then_next(claimed: Row) -> None:
    brief_run.write_brief(claimed, service._brand_of(claimed["store_id"]))
    try:
        move_on(brief_run._now())
    except SupabaseError as e:  # an open post, or the next press, starts it
        log.warning("Edit briefs: the next in line was not started (%s)", e.state)

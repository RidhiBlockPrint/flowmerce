"""The brands' monthly content calendars as posts on Instagram > Calendar (owner, 18 Dec 2026:
"build it including into our previous plans"; plan: docs/plans/instagram-calendar.md, section 9).

Three calendars are read: Cotton Print Club's December 2026 and January 2027 "Content Studio" pages
(HTML files that hold the month as data) and Ridhi's December 2026 Notion table (saved as JSON).
Each planned day becomes one post on its brand's calendar, with its six steps:
  * Idea and Script are done on import: the calendar already holds the idea and the brief. Shoot,
    Editing, Verification and Post stay To do. Due dates come from the team's lead times, except a
    shoot date the calendar names (CPC January), which is kept as set by hand.
  * Purpose (the goal) and pillar (the topic) map onto the team's lists; CPC's weekly series name
    stays at the start of the title. Two pillars are added: Festive and seasonal, Brand story and
    trust (NEW_PILLARS).
  * Words a post has no box for (pinned comment, props, story frames, checks, edit notes) go to
    Notes under a label. Products stay empty: the calendars name product types, not products.
  * Posting time: the CPC calendars' US Eastern slot; Ridhi's gives none, so 12 PM Eastern.
  * Order-by and delivery-date wording is left out (owner rule, 9 Dec 2026), judged by the one
    shared list the post warnings use (ads/claims_guard.DATE_PROMISE), in every box and in Notes;
    the notes say so.
    Bracketed blanks such as "[sizes]" stay, and the notes ask for them before Verification.
  * Ids are made from the brand, date and title, so the same calendar imported twice adds nothing.
Only days from the given first day on are read: earlier days are past.

Moving Notes into the new boxes (owner, 18 Dec 2026; docs/plans/instagram-calendar-sheet-gaps.md):
notes_moves finds, on the posts the import made, the Props, Pinned comment and Story frames lines
still exactly as the import wrote them, and gives the boxes to fill and the Notes left. The frames
come from the calendar file, read from the import's first day (IMPORT_FIRST_DAY): their stickers can
hold ";", so the Notes text is not split back. A line the team rewrote, a box already filled and a
post the files do not match are listed, never changed. notes_undo gives the way back.

Errors: a calendar that cannot be read, or a post whose words are longer than a post's boxes
allow, stops the import with the calendar and day named (CalendarError); nothing is guessed.
Pure: no database and no clock (today, the stores, lead times and days off are passed in).
"""

from __future__ import annotations

import ast
import json
import re
import uuid
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any, Final
from zoneinfo import ZoneInfo

from ..ads.claims_guard import DATE_PROMISE
from . import workflow
from .service import FRAME_LIMITS, MAX_FRAMES, TEXT_LIMITS

BY: Final = "import: content calendars"
SLOT_ZONE: Final = ZoneInfo("America/New_York")
DEFAULT_SLOT: Final = time(12, 0)
DONE_ON_IMPORT: Final = ("idea", "script")
AFTER_SHOOT: Final = ("editing", "verification")
_IDS: Final = uuid.UUID("3f6c2b1e-8a4d-4f0e-9c57-2d1b7e6a9c40")

NEW_PILLARS: Final = (
    ("festive", "Festive and seasonal", "#c2410c"),
    ("brand_story", "Brand story and trust", "#6d5a8a"),
)
FORMATS: Final = {
    "reel": "reel",
    "carousel": "carousel",
    "stories": "story",
    "story": "story",
    "static post": "image",
}
# CPC plans each day by goal (Relate, Educate, Prove, Sell); the team's purposes say the same.
CPC_PURPOSE: Final = {
    "Educate": "educational",
    "Sell": "conversion",
    "Relate": "community",
    "Prove": "product",
    "Stories": "community",
}
# CPC's weekly series are its topics; each sits under one of the team's pillars.
CPC_SERIES_PILLAR: Final = {
    "Before It Was Yours": "craft",
    "Nobody Told Me This": "education_care",
    "The Cotton Edit": "education_care",
    "The Beauty in the Details": "product_offer",
    "The Friday Deal Drop": "product_offer",
    "Dear CPC Diary": "brand_story",
    "Your Home, Your Style": "styling",
    "The Sunday Home Edit": "styling",
    "Sunday community update": "customers",
}
CPC_SPECIAL: Final = "special"  # CPC January's observance days ("Lohri Warmth · special")
RIDHI_PILLAR: Final = {
    "Behind-the-Scenes / Production House": "craft",
    "Educational": "education_care",
    "Product-Focused": "product_offer",
    "Festive / Seasonal": "festive",
    "Brand Story / Trust Building": "brand_story",
}
RIDHI_PURPOSE: Final = {
    "Behind-the-Scenes / Production House": "informational",
    "Educational": "educational",
    "Product-Focused": "product",
    "Festive / Seasonal": "inspirational",
    "Brand Story / Trust Building": "community",
}
# CPC January posts founder and story-led days in its evening test slot (its posting-time rule).
CPC_JANUARY_EVENING_DAYS: Final = frozenset({11, 18, 26})
EVENING_SLOT: Final = time(19, 0)

FRAME_LABEL: Final = re.compile(r'^([^"/]{1,40}:)\s*"')
BLANK: Final = re.compile(r"\[[^\]\n]{1,300}\]")
HASHTAGS: Final = re.compile(r"(?:^|\s)((?:#\w+\s*)+)$")
EASTERN_TIME: Final = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)\s*E[SD]?T", re.IGNORECASE)
MONTH_DAY: Final = re.compile(r"^(Dec|Jan) (\d{1,2})")
WORD_FIELDS: Final = (
    "hook",
    "script",
    "shot_list",
    "voiceover",
    "on_screen_text",
    "caption",
    "cta",
    "hashtags",
)


class CalendarError(ValueError):
    """A calendar that cannot be imported as it is; the message names the calendar and the day."""


@dataclass(frozen=True)
class CalendarPost:
    """One planned day of a brand's calendar, in the calendar's own words."""

    brand: str
    day: date
    slot: time  # US Eastern
    title: str
    format: str
    purpose: str
    pillar: str
    words: Mapping[str, str]
    notes: tuple[tuple[str, str], ...]
    source: str
    shoot_on: date | None = None
    frames: tuple[tuple[str, str, str], ...] = ()  # Story frames as (words, sticker, picture)


@dataclass(frozen=True)
class Setup:
    """What the import needs from the database: the stores and the team's step settings."""

    workspace_id: str
    stores: Mapping[str, Mapping[str, Any]]  # brand -> store row (id, timezone)
    lead_times: Mapping[str, Mapping[str, int]]
    days_off: tuple[int, ...]
    today: date


@dataclass(frozen=True)
class NewPost:
    """A post row and its six step rows, ready to store."""

    row: dict[str, Any]
    steps: list[dict[str, Any]]


# ------------------------------------------------------------------------------- reading calendars
def read_cpc_december(html: str, first: date) -> list[CalendarPost]:
    """CPC's December 2026 Content Studio: the days from `first` on."""
    source = "CPC December 2026 content calendar"
    rows = json.loads(_script_value(html, r"const data=(\[.*?\]);\s*const series", source))
    days = [r for r in rows if date(2026, 12, int(r["day"])) >= first]
    return [_cpc_december_post(r, source) for r in days]


def read_cpc_january(html: str, first: date) -> list[CalendarPost]:
    """CPC's January 2027 Content Studio: the days from `first` on, with the shoot plan's dates."""
    source = "CPC January 2027 content calendar"
    rows = ast.literal_eval(_script_value(html, r"const data = (\[.*?\n\]);", source))
    shoots = ast.literal_eval(_script_value(html, r"const shootPlan=(\{.*?\});", source))
    days = [r for r in rows if date(2027, 1, int(r[0])) >= first]
    return [_cpc_january_post(r, str(shoots.get(str(r[0]), "")), source) for r in days]


def read_ridhi_notion(doc: Mapping[str, Any], first: date) -> list[CalendarPost]:
    """Ridhi's December 2026 Notion calendar as saved: the days from `first` on."""
    source = "Ridhi December 2026 Notion calendar"
    posts = [_ridhi_post(r, source) for r in doc.get("rows", []) if r.get("Content Title")]
    return [p for p in posts if p.day >= first]


def _script_value(html: str, pattern: str, source: str) -> str:
    found = re.search(pattern, html, re.DOTALL)
    if not found:
        raise CalendarError(f"{source}: the month's data was not found in the file.")
    return found.group(1)


def _cpc_december_post(r: Mapping[str, Any], source: str) -> CalendarPost:
    day = date(2026, 12, int(r["day"]))
    caption, hashtags = split_hashtags(str(r.get("caption", "")))
    shots = r.get("shots") or []
    notes = (
        ("Product", r.get("product", "")),
        ("Props", r.get("props", "")),
        ("Pinned comment", r.get("comment", "")),
        ("Story frames", _story_frames(r.get("stories") or [])),
        ("Objective", r.get("objective", "")),
        ("Shoot", r.get("shoot", "")),
        ("Edit", r.get("edit", "")),
        ("Check before posting", r.get("guard", "")),
    )
    return CalendarPost(
        brand="cpc",
        day=day,
        slot=eastern_slot(str(r.get("time", ""))),
        title=series_title(str(r["series"]), str(r["title"])),
        format=_format(r["format"], source, day),
        purpose=_mapped(CPC_PURPOSE, r["pillar"], "goal", source, day),
        pillar=_mapped(CPC_SERIES_PILLAR, r["series"], "series", source, day),
        words={
            "hook": r.get("hook", ""),
            "shot_list": "\n".join(f"{s['timing']}: {s['shot']}" for s in shots),
            "on_screen_text": "\n".join(f"{s['timing']}: {s['overlay']}" for s in shots),
            "voiceover": r.get("voice", ""),
            "caption": caption,
            "hashtags": hashtags,
            "cta": r.get("cta", ""),
        },
        notes=tuple((k, str(v)) for k, v in notes),
        source=source,
        frames=tuple(
            (str(f.get("text", "")), str(f.get("sticker", "")), str(f.get("asset", "")))
            for f in r.get("stories") or []
        ),
    )


def _cpc_january_post(r: list[Any], shoot_plan: str, source: str) -> CalendarPost:
    day = date(2027, 1, int(r[0]))
    goal, title, product, fmt = r[1], r[2], r[3], r[4]
    props, _, pinned = str(r[10]).partition("Pinned comment:")
    return CalendarPost(
        brand="cpc",
        day=day,
        slot=EVENING_SLOT if day.day in CPC_JANUARY_EVENING_DAYS else DEFAULT_SLOT,
        title=title,
        format=_format(fmt, source, day),
        purpose=_mapped(CPC_PURPOSE, goal, "goal", source, day),
        pillar=_january_pillar(title, source, day),
        words={
            "hook": "" if r[5] == "Today in Stories" else r[5],
            "shot_list": "\n".join(s.strip() for s in str(r[6]).split(";") if s.strip()),
            "on_screen_text": "\n".join(s.strip() for s in str(r[7]).split(" / ")),
            "caption": r[8],
            "hashtags": str(r[11]).removeprefix("Hashtags:").strip(),
            "cta": r[9],
        },
        notes=(
            ("Product", product),
            ("Props", props.removeprefix("Props:").strip()),
            ("Pinned comment", pinned.strip()),
            ("Batch shoot / owner", shoot_plan),
        ),
        source=source,
        shoot_on=shoot_day(shoot_plan, day),
    )


def _ridhi_post(r: Mapping[str, str], source: str) -> CalendarPost:
    try:
        day = datetime.strptime(r["Date"], "%B %d, %Y").date()
    except KeyError, ValueError:
        raise CalendarError(f"{source}: '{r.get('Content Title')}' has no readable date.") from None
    fmt = _format(r.get("Content Format", ""), source, day)
    text, hashtags = split_hashtags(r.get("Caption", ""))
    is_story = fmt == "story"
    return CalendarPost(
        brand="ridhi",
        day=day,
        slot=DEFAULT_SLOT,
        title=r["Content Title"],
        format=fmt,
        purpose=_mapped(RIDHI_PURPOSE, r.get("Content Pillar", ""), "pillar", source, day),
        pillar=_mapped(RIDHI_PILLAR, r.get("Content Pillar", ""), "pillar", source, day),
        words={
            "hook": unquoted(r.get("Hook Line", "")),
            "script": r.get("Creative Brief", ""),
            "on_screen_text": text if is_story else "",
            "caption": "" if is_story else text,
            "hashtags": hashtags,
            "cta": r.get("CTA", ""),
        },
        notes=(
            ("Shots", r.get("Visual References / Shots", "")),
            ("Story ideas", r.get("Story Ideas", "")),
        ),
        source=source,
    )


def _january_pillar(title: str, source: str, day: date) -> str:
    series, _, rest = title.partition(" · ")
    if rest.strip() == CPC_SPECIAL:
        return "festive"
    return _mapped(CPC_SERIES_PILLAR, series, "series", source, day)


def _format(value: str, source: str, day: date) -> str:
    return _mapped(FORMATS, value.strip().lower(), "format", source, day)


def _mapped(table: Mapping[str, str], value: str, what: str, source: str, day: date) -> str:
    if value not in table:
        raise CalendarError(f"{source}, {day:%d %b %Y}: unknown {what} '{value}'.")
    return table[value]


def _story_frames(frames: Iterable[Mapping[str, str]]) -> str:
    return "\n".join(
        f"{i}. {f.get('text', '')} ({f.get('sticker', '')}; {f.get('asset', '')})"
        for i, f in enumerate(frames, 1)
    )


# ------------------------------------------------------------------------------- small text rules
def series_title(series: str, title: str) -> str:
    """CPC's title with its weekly series in front, unless the title already names the series."""
    if series.removeprefix("The ").lower() in title.lower():
        return title
    return f"{series} · {title}"


def split_hashtags(text: str) -> tuple[str, str]:
    """The caption without the hashtags at its end, and those hashtags."""
    found = HASHTAGS.search(text.strip())
    if not found:
        return text.strip(), ""
    return text.strip()[: found.start()].strip(), " ".join(found.group(1).split())


def unquoted(text: str) -> str:
    """A hook without the quotation marks around the whole of it."""
    t = text.strip()
    return t[1:-1].strip() if len(t) > 1 and t[0] == t[-1] == '"' else t


def eastern_slot(text: str) -> time:
    """The first US Eastern time a calendar names ("12 PM EST / 9 AM PST"), else 12 PM."""
    found = EASTERN_TIME.search(text)
    if not found:
        return DEFAULT_SLOT
    hour = int(found.group(1)) % 12 + (12 if found.group(3).upper() == "PM" else 0)
    return time(hour, int(found.group(2) or 0))


def shoot_day(plan: str, post_day: date) -> date | None:
    """The shoot date a CPC January plan line starts with ("Jan 05 · ..."), if on or before the
    post date; "Dec" dates are December 2026."""
    found = MONTH_DAY.match(plan.strip())
    if not found:
        return None
    month, year = (12, 2026) if found.group(1) == "Dec" else (1, 2027)
    day = date(year, month, int(found.group(2)))
    return day if day <= post_day else None


def without_order_by(text: str) -> tuple[str, int]:
    """The text without the story frame (or, in text without frames, the sentence) that gives an
    order-by or delivery date as the post warnings judge it (owner rule, 9 Dec 2026), and how many
    were left out."""
    if not DATE_PROMISE.search(text):
        return text, 0
    frames = re.split(r"\s/\s", text)
    if len(frames) > 1:
        label = FRAME_LABEL.match(frames[0])
        kept, removed = _kept(frames, " / ")
        if label and kept and not kept.startswith(label.group(1)):
            kept = f"{label.group(1)} {kept}"  # the first frame went: keep its "Story text:"
        return kept, removed
    return _kept(re.split(r"(?<=[.!?])\s+", text), " ")


def _kept(parts: list[str], joiner: str) -> tuple[str, int]:
    kept = [p for p in parts if not DATE_PROMISE.search(p)]
    return joiner.join(kept).strip(), len(parts) - len(kept)


# ------------------------------------------------------------------------------- posts to store
def post_id(post: CalendarPost) -> str:
    """The same calendar day and title always give the same post id."""
    return str(uuid.uuid5(_IDS, f"{post.brand}|{post.day.isoformat()}|{post.title}"))


def new_posts(posts: Iterable[CalendarPost], setup: Setup, stored: Iterable[str]) -> list[NewPost]:
    """The calendar's posts the database does not hold yet, as rows."""
    have = frozenset(stored)
    return [_new_post(p, setup) for p in posts if post_id(p) not in have]


def _new_post(post: CalendarPost, setup: Setup) -> NewPost:
    store = setup.stores[post.brand]
    words, removed = _cleaned(post.words)
    notes, removed_in_notes = _cleaned_notes(post.notes)
    moment = datetime.combine(post.day, post.slot, SLOT_ZONE).astimezone(UTC)
    day = workflow.store_moment(moment, store["timezone"]).date()
    row = {
        "id": post_id(post),
        "workspace_id": setup.workspace_id,
        "store_id": store["id"],
        "title": post.title,
        "format": post.format,
        "purpose": post.purpose,
        "pillar": post.pillar,
        "publish_at": moment.isoformat(),
        "publish_day": day.isoformat(),
        **words,
        "notes": notes_text(post, words, notes, removed + removed_in_notes),
        "created_by": BY,
        "updated_by": BY,
    }
    _check_lengths(row, post)
    return NewPost(row=row, steps=step_rows(row["id"], post, day, setup))


def _cleaned(words: Mapping[str, str]) -> tuple[dict[str, str], int]:
    out, removed = {}, 0
    for field in WORD_FIELDS:
        text, n = without_order_by(str(words.get(field, "") or ""))
        out[field], removed = text, removed + n
    return out, removed


def _cleaned_notes(notes: Iterable[tuple[str, str]]) -> tuple[list[tuple[str, str]], int]:
    cleaned = [(label, without_order_by(text)) for label, text in notes]
    return [(label, kept) for label, (kept, _) in cleaned], sum(n for _, (_, n) in cleaned)


def notes_text(
    post: CalendarPost,
    words: Mapping[str, str],
    notes: Iterable[tuple[str, str]],
    removed: int,
) -> str:
    """The post's Notes: the calendar's words that have no box, then what the team must do."""
    lines = [f"{label}: {text.strip()}" for label, text in notes if text and text.strip()]
    if any(BLANK.search(v) for v in [*words.values(), *(t for _, t in notes)]):
        lines.append("To fill before Verification: the [bracketed] parts.")
    if removed:
        lines.append("Left out on import: order-by and delivery-date wording (owner rule, 9 Dec).")
    lines.append(f"From: {post.source}, {post.day:%d %b %Y}.")
    return "\n\n".join(lines)


def _check_lengths(row: Mapping[str, Any], post: CalendarPost) -> None:
    for field, limit in TEXT_LIMITS.items():
        if len(str(row.get(field) or "")) > limit:
            raise CalendarError(
                f"{post.source}, {post.day:%d %b %Y}: the {field} is longer than {limit} "
                "characters; shorten it in the calendar first."
            )


def step_rows(pid: str, post: CalendarPost, day: date, setup: Setup) -> list[dict[str, Any]]:
    """The six steps: Idea and Script done today, the rest To do on their due dates. A shoot date
    the calendar names is kept as set by hand; Editing and Verification are then never due before
    it (a batch shoot the day before the post leaves both for that day)."""
    due = due_dates(post, day, setup)
    rows = []
    for step in workflow.STEPS:
        done = step in DONE_ON_IMPORT
        hand = post.shoot_on if step == "shoot" else None
        rows.append(
            {
                "post_id": pid,
                "step": step,
                "due_on": due[step].isoformat(),
                "due_by_hand": hand is not None,
                "state": workflow.DONE if done else workflow.TODO,
                "done_on": setup.today.isoformat() if done else None,
                "owner_id": None,
                "updated_by": BY,
            }
        )
    return rows


def due_dates(post: CalendarPost, day: date, setup: Setup) -> dict[str, date]:
    """Each step's date: the team's lead times, with the calendar's shoot date when it names one."""
    lead = workflow.lead_times_for(post.format, setup.lead_times)
    due = workflow.due_dates(day, lead, setup.days_off)
    if post.shoot_on is None:
        return due
    after = {s: max(due[s], post.shoot_on) for s in AFTER_SHOOT}
    return {**due, "shoot": post.shoot_on, **after}


# ------------------------------------------------------------------------------- lists and counts
def pillar_list(current: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]] | None:
    """The team's pillar list with NEW_PILLARS added at the end, or None when it has them all."""
    items = [{"key": p["key"], "label": p["label"], "colour": p.get("colour")} for p in current]
    have = {p["key"] for p in items}
    missing = [{"key": k, "label": label, "colour": c} for k, label, c in NEW_PILLARS]
    missing = [p for p in missing if p["key"] not in have]
    return items + missing if missing else None


def summary(posts: list[CalendarPost], adds: list[NewPost], today: date) -> dict[str, Any]:
    """What the import found and would add, as counts: titles of posts that need blanks filled,
    and the posts whose open steps are already past their date (red on Today once added)."""
    late = [a for a in adds if late_steps(a, today)]
    new = {a.row["id"] for a in adds}
    to_add = [p for p in posts if post_id(p) in new]
    return {
        "posts_in_calendars_from_first_day": len(posts),
        "posts_to_add": len(adds),
        "already_stored": len(posts) - len(adds),
        "by_brand": dict(Counter(p.brand for p in to_add)),
        "by_format": dict(Counter(p.format for p in to_add)),
        "by_purpose": dict(Counter(p.purpose for p in to_add)),
        "by_pillar": dict(Counter(p.pillar for p in to_add)),
        "shoot_dates_from_calendar": sum(1 for p in to_add if p.shoot_on),
        "posts_late_on_arrival": len(late),
        "steps_late_on_arrival": sum(len(late_steps(a, today)) for a in late),
        "order_by_wording_left_out": [
            a.row["title"] for a in adds if "Left out on import" in a.row["notes"]
        ],
        "blanks_to_fill": [
            f"{a.row['publish_day']} {a.row['title']}"
            for a in adds
            if "To fill before Verification" in a.row["notes"]
        ],
    }


def late_steps(new: NewPost, today: date) -> list[str]:
    """The post's steps that are late today, by the rule the Today page uses."""
    return [s["step"] for s in new.steps if workflow.flag(s, today) == "late"]


# ------------------------------------------------- moving the sheets' boxes out of Notes (18 Dec)
IMPORT_FIRST_DAY: Final = date(2026, 12, 18)  # the import's first day: the move reads from it too
BOXES: Final = (
    ("Props", "props"),
    ("Pinned comment", "pinned_comment"),
    ("Story frames", "story_frames"),
)
REWRITTEN: Final = "changed in Notes since the import"
FILLED: Final = "its box already holds words"
NOT_IN_FILE: Final = "not found in the calendar files"
NOT_AS_IMPORTED: Final = "words were left out on import"
TOO_LONG: Final = "too long for its box"
FRAME_UNFIT: Final = "frames the box cannot hold (more than 10, too long, or without words)"


@dataclass(frozen=True)
class NotesMove:
    """One imported post's move: the boxes to fill and the Notes left (`change`, empty when nothing
    moves), the labels moved, and the labels left in Notes with the reason."""

    post_id: str
    title: str
    format: str
    version: int
    change: dict[str, Any]
    moved: tuple[str, ...]
    kept: tuple[tuple[str, str], ...]


def notes_moves(
    posts: Iterable[CalendarPost], stored: Iterable[Mapping[str, Any]]
) -> list[NotesMove]:
    """The imported posts with a Props, Pinned comment or Story frames line still in Notes. Posts
    not made by the import, and posts with none of the three lines, are not listed."""
    by_id = {post_id(p): p for p in posts}
    out = [_move(row, by_id.get(str(row["id"]))) for row in stored if row.get("created_by") == BY]
    return [m for m in out if m.moved or m.kept]


def _move(row: Mapping[str, Any], post: CalendarPost | None) -> NotesMove:
    blocks = str(row.get("notes") or "").split("\n\n")
    imported = dict(_cleaned_notes(post.notes)[0]) if post else {}
    change: dict[str, Any] = {}
    kept: list[tuple[str, str]] = []
    for label, field in BOXES:
        line = _line_in_notes(blocks, label, imported.get(label, ""))
        if line is None:
            continue
        why = _why_kept(row, post, label, field, line)
        if why:
            kept.append((label, why))
            continue
        change[field] = _box_value(post, label, line)
        blocks.remove(line)
    moved = tuple(label for label, field in BOXES if field in change)
    if moved:
        change["notes"] = "\n\n".join(blocks)
    return NotesMove(
        post_id=str(row["id"]),
        title=str(row.get("title") or ""),
        format=str(row.get("format") or ""),
        version=int(row.get("version") or 0),
        change=change,
        moved=moved,
        kept=tuple(kept),
    )


def _line_in_notes(blocks: list[str], label: str, imported: str) -> str | None:
    """The Notes block the import wrote for the label; else any block still under that label (kept,
    with a reason); None when Notes has no such block."""
    exact = f"{label}: {imported.strip()}"
    if imported.strip() and exact in blocks:
        return exact
    return next((b for b in blocks if b.startswith(f"{label}:")), None)


def _why_kept(
    row: Mapping[str, Any], post: CalendarPost | None, label: str, field: str, line: str
) -> str:
    if post is None or (label == "Story frames" and not post.frames):
        return NOT_IN_FILE
    if line != f"{label}: {dict(_cleaned_notes(post.notes)[0]).get(label, '').strip()}":
        return REWRITTEN
    if row.get(field):
        return FILLED
    if label == "Story frames" and without_order_by(_story_frames_text(post))[1]:
        return NOT_AS_IMPORTED
    if label == "Story frames" and not _frames_fit(post.frames):
        return FRAME_UNFIT
    if label != "Story frames" and len(_text_of(line, label)) > TEXT_LIMITS[field]:
        return TOO_LONG
    return ""


def _box_value(post: CalendarPost | None, label: str, line: str) -> Any:
    if label != "Story frames" or post is None:
        return _text_of(line, label)
    return [
        {"text": t.strip(), "sticker": s.strip(), "asset": a.strip()} for t, s, a in post.frames
    ]


def _frames_fit(frames: tuple[tuple[str, str, str], ...]) -> bool:
    """The rules the post save checks (service._story_frames): at most 10, each with words, each
    part within its length."""
    limits = tuple(FRAME_LIMITS.values())  # text, sticker, asset
    fits = all(len(part.strip()) <= n for f in frames for part, n in zip(f, limits, strict=True))
    return len(frames) <= MAX_FRAMES and fits and all(f[0].strip() for f in frames)


def _text_of(line: str, label: str) -> str:
    return line.removeprefix(f"{label}:").strip()


def _story_frames_text(post: CalendarPost) -> str:
    return _story_frames({"text": t, "sticker": s, "asset": a} for t, s, a in post.frames)


def notes_undo(
    backup: Iterable[Mapping[str, Any]], versions: Mapping[str, int]
) -> tuple[list[tuple[str, dict[str, Any]]], list[str]]:
    """The way back from a move: each post's Notes as before and the boxes the move filled emptied,
    only where the post is still at the version the move left; the titles of the others, to put
    back by hand."""
    undo: list[tuple[str, dict[str, Any]]] = []
    left: list[str] = []
    for b in backup:
        if versions.get(str(b["post_id"])) != b["version"]:
            left.append(str(b["title"]))
            continue
        empty = {f: [] if f == "story_frames" else "" for f in b["fields"]}
        undo.append((str(b["post_id"]), {"notes": b["notes"], **empty, "version": b["version"]}))
    return undo, left

"""Creative Strategist > To make: the rules of the board (Creative redesign step 3, part B, owner 22
Dec 2026; behind CREATIVE_TO_MAKE; docs/plans/creative-winners-and-to-make.md).

Idea -> Brief -> Making -> Review -> Live. An idea is only suggested; it becomes a card when
somebody starts it, and its brief is then kept as it was. Making starts with an owner, a due date
and approved words (owner's decision 2). A card is live when its new ad is in Meta, by the
version's code in the ad's name, or when a person links the ad (decision 3).

NO MONEY (decision 1): editors and designers read this board without the rest of Creative. Nothing
built here carries spend, sales, ROAS or cost, and a sentence of Claude's that names one is left out
(`without_money`). A price inside an ad's own words is part of the ad and stays.

Pure functions; cards.py reads and saves. A move that is not allowed raises BoardError, which says
what is missing.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from .agent_facts import FRESH

BRIEF, MAKING, REVIEW, LIVE, DROPPED = "brief", "making", "review", "live", "dropped"
STAGES = (BRIEF, MAKING, REVIEW, LIVE, DROPPED)
MOVES: dict[str, tuple[str, ...]] = {
    BRIEF: (MAKING, DROPPED),
    MAKING: (REVIEW, BRIEF, DROPPED),
    REVIEW: (MAKING, DROPPED),
    LIVE: (),  # only by its ad
    DROPPED: (BRIEF,),
}
IN_WORK = (BRIEF, MAKING, REVIEW)
STAGE_NAME = {BRIEF: "Brief", MAKING: "Making", REVIEW: "Review", LIVE: "Live", DROPPED: "Dropped"}
VERSION, CONCEPT, PACK = "version", "concept", "pack"
SOURCES = (VERSION, CONCEPT, PACK)
KINDS = ("video", "static")

MONEY = re.compile(
    r"[$₹€£]|\b(?:INR|USD|Rs)\.?\s?\d|\b(?:INR|USD|Rs|ROAS|CPA|CPM|CPC|spends?|spent|spending|"
    r"budgets?|revenue|purchases?|sales|orders?|costs?)\b",
    re.IGNORECASE,
)
CHRISTMAS_AD = re.compile(r"xmas|christmas", re.IGNORECASE)  # the team writes it in the ad's name
SENTENCE = re.compile(r"(?<=[.!?])(?<!\b[Rr]s\.)\s+(?=[A-Z0-9\"'])|\n+")

Row = Mapping[str, Any]


class BoardError(ValueError):
    """Something a card cannot do yet, with what to do about it."""


# ------------------------------------------------------------------------------------- moving
def missing(card: Row) -> list[str]:
    """What a card still needs before anybody makes it."""
    out = []
    if not card.get("owner_name"):
        out.append("an owner")
    if not card.get("due_date"):
        out.append("a due date")
    if card.get("words_status") != "approved":
        out.append("approved words")
    return out


def check_move(card: Row, to: str) -> None:
    """Refuse a move the board does not have, or one before the card is ready."""
    now = str(card["stage"])
    if to not in STAGES:
        raise BoardError(f"A card cannot go to {to!r}.")
    if to == LIVE:
        raise BoardError(f'Link the new ad to move "{card["title"]}" to Live.')
    if to not in MOVES[now]:
        raise BoardError(
            f'"{card["title"]}" is in {STAGE_NAME[now]} and cannot go to {STAGE_NAME[to]}.'
        )
    needs = missing(card) if to in (MAKING, REVIEW) and now != REVIEW else []
    if needs:
        raise BoardError(f'"{card["title"]}" needs {_and(needs)} before {STAGE_NAME[to]}.')


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def live_ad(card: Row, made: Mapping[str, str]) -> str | None:
    """The card's ad in Meta: the one a person linked, else the ad named with the version's code
    (`made`: ad ids by code). Work that was dropped is not found again."""
    linked = card.get("live_ad_id")
    if linked:
        return str(linked)
    if card["source"] != VERSION or card["stage"] == DROPPED:
        return None
    return made.get(str((card.get("brief") or {}).get("code") or "").upper())


# ------------------------------------------------------------------------------------- no money
def without_money(text: Any) -> str:
    """The sentences that name no money figure or result."""
    parts = SENTENCE.split(str(text or "").strip())
    return " ".join(p.strip() for p in parts if p.strip() and not MONEY.search(p))


# ------------------------------------------------------------------------------------- the ideas
def ideas(
    plan: Iterable[Row], concepts: Iterable[Row], cards: Iterable[Row], used: Iterable[str]
) -> list[dict[str, Any]]:
    """The Idea column without the suggested versions: the weekly plan's open new ads first, then
    the saved ideas nobody started. `used`: ideas that already have an ad or were dropped."""
    started = {str(c["source_id"]) for c in cards if c["source"] == CONCEPT} | set(used)
    weekly = [
        _idea("plan", str(i["id"]), i["title"], i["concept"], why_now(i) or i.get("why"))
        | {"problems": list(i.get("claimProblems") or [])}
        for i in plan
        if i["status"] == "open" and i.get("concept")
    ]
    saved = [
        _idea(CONCEPT, str(c["id"]), c.get("title"), c, why_now(c))
        for c in concepts
        if str(c["id"]) not in started
    ]
    return weekly + saved


def why_now(idea: Row) -> str | None:
    """Why a fresh idea is worth making now, marked as not tested yet (agent_facts.fresh_line); None
    for an idea that rests on our own ads."""
    evidence = idea.get("evidence")
    lines = evidence if isinstance(evidence, list) else []
    return next((without_money(e) for e in lines if str(e).startswith(FRESH)), None)


def _idea(source: str, source_id: str, title: Any, concept: Row, why: Any) -> dict[str, Any]:
    hook = str(concept.get("hook") or "")
    return {
        "source": source,
        "id": source_id,
        "title": without_money(title) or hook or "Untitled idea",
        "hook": hook or None,
        "why": without_money(why) or without_money(concept.get("angle")) or None,
    }


def next_versions(
    winners: Iterable[Row],
    cards: Iterable[Row],
    saved: Mapping[str, Row],
    fixing: Iterable[str] = (),
) -> list[dict[str, Any]]:
    """One suggested next version per winning creative, the most urgent winner first: the first
    file of its brief that is not in Meta, not begun on the brief pages and not on the board. No
    live offer version (type "christmas") and no new version of a Christmas ad (decision 4;
    Winners can still start one), nothing for a creative with a version in work, and nothing for
    an ad that did not win itself, unless the media buyer picked it by hand (owner, 22 Dec 2026:
    CR58). `fixing`: the creatives a fix is suggested for already."""
    cards = list(cards)
    on_board, busy = _on_board(cards), _in_work(cards) | set(fixing)
    out: list[dict[str, Any]] = []
    for w in sorted(winners, key=lambda w: w["priority"]):
        if w.get("cross") or w.get("sale_only") or w["creative"] in busy or _for_christmas(w):
            continue
        if not (w["won"] or w.get("picked")):
            continue
        row = next((r for r in w["rows"] if _free(r, on_board, saved)), None)
        if row is not None:
            out.append(suggestion(w, row))
            busy.add(w["creative"])
    return out


def _on_board(cards: Iterable[Row]) -> set[str]:
    return {str(c["source_id"]) for c in cards}


def _in_work(cards: Iterable[Row]) -> set[str]:
    """The creatives with a version somebody is working on."""
    return {
        str((c.get("brief") or {}).get("creative"))
        for c in cards
        if c["source"] == VERSION and c["stage"] in IN_WORK
    }


def _for_christmas(w: Row) -> bool:
    return bool(CHRISTMAS_AD.search(str(w["name"])))


def _free(row: Row, on_board: set[str], saved: Mapping[str, Row]) -> bool:
    begun = (saved.get(row["item_id"]) or {}).get("status") or "todo"
    return bool(
        row["type"] != "christmas"
        and not row["in_meta"]
        and begun == "todo"
        and row["item_id"] not in on_board
    )


# ------------------------------------------------------------------ fixes (CREATIVE_FIX_ADS)
def next_fixes(
    ads: Iterable[Row], blocks: Mapping[str, Row], cards: Iterable[Row], saved: Mapping[str, Row]
) -> list[dict[str, Any]]:
    """One suggested fix per ad worth fixing (`ads`, the most urgent first, of diagnosis.py), made
    from its block (`blocks`, by ad). Nothing for a creative with a version in work or for a
    Christmas ad, as for winners; Winners can still start those."""
    cards = list(cards)
    busy = _in_work(cards)
    out: list[dict[str, Any]] = []
    for ad in ads:
        w = blocks.get(ad["adId"])
        if w is None or not may_suggest_fix(w) or w["creative"] in busy:
            continue
        row = fix_row(w, ad["fix"], cards, saved)
        if row is not None:
            out.append(suggestion(w, row) | {"why": None, "fix": ad["fix"]})
            busy.add(w["creative"])
    return out


def may_suggest_fix(w: Row | None) -> bool:
    """Whether a fix of this ad may be suggested: it can be remade and is not a Christmas ad."""
    return w is not None and not _for_christmas(w)


def fix_row(
    w: Row, fix: Row, cards: Iterable[Row], saved: Mapping[str, Row]
) -> dict[str, Any] | None:
    """The first change that mends the ad and that nobody has begun."""
    on_board = _on_board(cards)
    free = {r["type"]: dict(r) for r in reversed(w["rows"]) if _free(r, on_board, saved)}
    return next((free[t] for t in fix["changes"] if t in free), None)


def fix_in_work(cards: Iterable[Row], copies: Iterable[str]) -> Row | None:
    """The fix of this ad, or of a copy of it, that somebody is working on."""
    ids = set(copies)
    return next((c for c in cards if c["stage"] in IN_WORK and _fixes(c, ids)), None)


def _fixes(card: Row, ids: set[str]) -> bool:
    brief = card.get("brief") or {}
    return bool(brief.get("fix")) and (brief.get("ad") or {}).get("id") in ids


def suggestion(w: Row, row: Row) -> dict[str, Any]:
    """One version of a winner, as the Idea column and Winners offer it."""
    return {
        "source": VERSION,
        "id": row["item_id"],
        "title": row["label"],
        "adId": w["ad_id"],
        "adName": w["name"],
        "picture": w.get("picture"),
        "why": why_version(w, str(row["type"])),
    }


HOOK_TYPES = ("hook_text", "hook_voiceover", "hook_first_shot")
HOLD_TYPES = ("scene_change", "short_cut")


def why_version(w: Row, vtype: str) -> str:
    """Why this version, in words an editor can use."""
    weak = w.get("weak") or []
    if vtype in HOOK_TYPES and "hook" in weak:
        return "Its opening keeps fewer viewers than your usual video."
    if vtype in HOLD_TYPES and "hold" in weak:
        leave = (w.get("leave") or {}).get("words")
        return f"Viewers leave earlier than usual. {leave}." if leave else "Viewers leave early."
    if not w["won"]:
        return "This ad has not won: change one thing and see if it sells better."
    return "A winning ad: change one thing and keep the rest."


# ------------------------------------------------------------------------------------- the briefs
FIRST_SECONDS = {
    "hook_text": "New on-screen text (the words below). Keep the picture and the voice.",
    "hook_voiceover": "New first spoken line and the same words on screen (below).",
    "hook_first_shot": "New opening shot (below). Keep everything after it.",
    "short_cut": "Keep the ad's opening, then cut to the best parts.",
    "motion_static": "The photo with a slow push-in, headline on screen from the first frame.",
}


def version_brief(w: Row, row: Row, photos: list[dict[str, Any]]) -> dict[str, Any]:
    """The page a version is made from, kept as it was when somebody started it."""
    kind = str(row["item_id"]).split(":", 1)[0]
    cells = row["cells"]
    change = [
        {"what": name, "text": cell["text"].removeprefix("CHANGE → ").removeprefix("CHANGE ")}
        for name, cell in cells.items()
        if cell["change"]
    ]
    return {
        "kind": kind,
        "code": row["version_id"],
        "creative": w["creative"],
        "type": row["type"],
        "change": row["label"],
        "changes": change,
        "keep": [name for name, cell in cells.items() if not cell["change"]],
        "firstSeconds": FIRST_SECONDS.get(
            str(row["type"]), "Keep the ad's first 3 seconds exactly."
        )
        if kind == "video"
        else None,
        "ad": {
            "id": w["ad_id"],
            "name": w["name"],
            "headline": w.get("headline"),
            "primaryText": w.get("primary_text"),
        },
        "product": w.get("product"),
        "photos": photos,
        "why": why_version(w, str(row["type"])),
        "needs": row["needs"],
        "sizes": row["sizes"],
        "fileName": row["file_name"],
        "landingPage": w.get("landing_page"),
        "offer": w.get("live_offer"),
        # For the media buyer (test_plan.py); cards.py never sends it with the brief.
        "whereToTest": w.get("where_to_test"),
    }


NEW_SIZES = {
    "video": "9:16 (1080×1920) + 4:5 (1080×1350)",
    "static": "4:5 (1080×1350) + 1:1 (1080×1080)",
}
CONCEPT_PARTS = (("angle", "Angle"), ("message", "Message"), ("persona", "Who it is for"))


def _concept_text(concept: Row, key: str) -> str:
    """The message is the ad's own words, price included; the rest is Claude's reasoning."""
    text = str(concept.get(key) or "").strip()
    return text if key == "message" else without_money(text)


def concept_brief(concept: Row, kind: str) -> dict[str, Any]:
    """The page of a new ad made from a saved idea or one of the AI pack."""
    hook = plain_text(concept.get("hook"))
    return {
        "kind": kind,
        "type": "new_ad",
        "change": "A new ad from this idea",
        "changes": [
            {"what": label, "text": text}
            for key, label in CONCEPT_PARTS
            if (text := _concept_text(concept, key))
        ],
        "keep": [],
        "hook": hook,
        "firstSeconds": hook if kind == "video" else None,
        "ad": None,
        "product": None,
        "photos": [],
        "why": why_now(concept),
        "needs": None,
        "sizes": NEW_SIZES[kind],
        "fileName": None,
        "landingPage": None,
        "offer": plain_text(concept.get("offer")),
    }


def plain_text(value: Any) -> str | None:
    """Text only: an idea of the AI pack comes back from the browser."""
    return value.strip() or None if isinstance(value, str) else None


def as_kind(brief: Row, kind: str) -> dict[str, Any]:
    """The same new ad as a video or as a static."""
    if brief.get("type") != "new_ad" or kind not in KINDS:
        raise BoardError("Only a new ad can be changed between video and static.")
    first = brief.get("hook") if kind == "video" else None
    return {**brief, "kind": kind, "sizes": NEW_SIZES[kind], "firstSeconds": first}


def production_notes(formats: Any, test: Any) -> dict[str, Any]:
    """The AI pack's shot and production notes; what its test is judged by names no money."""
    if isinstance(test, Mapping):
        test = {k: without_money(v) if isinstance(v, str) else v for k, v in test.items()}
    return {"formats": formats if isinstance(formats, Mapping) else {}, "test": test or None}


def pack_kind(formats: Any) -> str:
    """Video when Claude wrote a Reel for the idea, else static."""
    reel = formats.get("reel") if isinstance(formats, Mapping) else None
    return "video" if isinstance(reel, Mapping) and reel.get("shots") else "static"

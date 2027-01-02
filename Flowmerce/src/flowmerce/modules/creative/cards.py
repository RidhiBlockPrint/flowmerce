"""Creative Strategist > To make: the cards people started, read and saved (owner, 22 Dec 2026;
behind CREATIVE_TO_MAKE; rules in board.py, docs/plans/creative-winners-and-to-make.md).

Kept in flowmerce.creative_card and creative_card_history (new-database-sql/creative_cards.sql). A
card keeps its brief as it was when started and its own words, so a change of the winner or of the
brief pages never changes work in hand. Nothing is written to Meta and Claude is not asked here.

Errors:
- loudly to the person: a save that cannot be stored (before the SQL file has run it names the
  file), a move before the card is ready, a card somebody else changed meanwhile, words that claim
  something not confirmed (while ADS_CLAIMS_GUARD is on), an ad that is not the store's;
- quietly, logged: the cards before the SQL file has run (the ideas still show, and the page says
  why nothing can be started), the ads worth fixing (CREATIVE_FIX_ADS), the pictures and the new
  ads in Meta when Ads cannot be read, the history line of a stored change, or the history when it
  cannot be read, and the test plan and result (test_plan.py, CREATIVE_TEST_PLAN).

Safe to repeat: an idea is one card for good (one row per store, source and id), so starting it
twice opens the same card. Every change names the state it was made from (`seen`), so two people
cannot overwrite each other.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..ads import claims_guard
from ..ads.config import claims_guard_on
from ..ads.metrics import ad_code
from ..shipping.supabase import SupabaseError
from . import (
    agent,
    board,
    diagnosis,
    footage,
    makers,
    products,
    review_themes,
    service,
    tagging,
    test_plan,
    tracking,
    version_briefs,
    version_words,
    versions,
    video_details,
)
from .board import BoardError
from .config import creative_config, fix_ads_on, store_for, test_plan_on
from .versions import NotReadyError

log = logging.getLogger(__name__)

CARD, HISTORY = "card", "card_history"
WORDS_MAX, NOTE_MAX, TITLE_MAX, BRIEF_MAX = 4000, 2000, 300, 60_000
MOST_CARDS = 500  # read for the board, the last changed first
LIVE_DAYS = 60  # a live card stays on the board this long
HISTORY_SHOWN = 30
CARD_ID = re.compile(r"^[0-9a-f-]{36}$")
AD_ID = re.compile(r"^\d{1,30}$")
LOCAL_OWNER = "local"  # the one person of a computer where nobody signs in
MOST_FIXES = 10  # suggested at a time; the rest are on Winners, under To fix
MISSING = (
    "Work cannot be started or saved until new-database-sql/creative_cards.sql is run in Supabase."
)
UNREADABLE = (
    "The board could not be read from the database just now, so nothing can be started or saved: "
    "reload the page in a few minutes."
)
CHANGED = "This card was changed by somebody else meanwhile: reload the page and try again."

Card = dict[str, Any]


@dataclass(frozen=True)
class Asker:
    """Who opens or changes a card, as far as it decides what they see and may approve (owner's
    decisions 2 and 8, 29 Dec 2026). `id` is None on a computer where nobody signs in."""

    id: str | None = None
    creative_access: bool = False


# ------------------------------------------------------------------------------------- the board
def page(brand: str) -> dict[str, Any]:
    """The board without the suggested versions (`suggestions`, a request of its own because it
    reads every ad): cards by stage and the ideas."""
    if creative_config().demo:
        return {
            "brand": brand,
            "demo": True,
            "ready": False,
            "note": None,
            "cards": [],
            "ideas": [],
            "otherWork": 0,
        }
    (cards, note), concepts = service._side_by_side(
        lambda: _cards_quietly(brand),
        lambda: service.concepts(brand)["concepts"],
    )
    seen = _in_meta(brand, cards)
    plan = agent.state(brand)["items"]
    kept = tracking._saved(brand)
    ideas = board.ideas(plan, concepts, cards, {*kept["links"], *kept["dropped"]})
    return {
        "brand": brand,
        "demo": False,
        "ready": note is None,
        "note": note,
        "cards": [_short(c, seen) for c in cards if _shown(c, seen)],
        "ideas": ideas,
        # Work of the weekly plan that is not a new ad (stop an ad, check a page): on This week.
        "otherWork": sum(1 for i in plan if i["status"] == "open" and not i.get("concept")),
    }


def _shown(card: Card, seen: dict[str, Any]) -> bool:
    if _stage(card, seen) != board.LIVE:
        return card["stage"] != board.DROPPED or _changed_within(card, LIVE_DAYS)
    return _changed_within(card, LIVE_DAYS)


def _changed_within(card: Card, days: int) -> bool:
    at = datetime.fromisoformat(str(card["updated_at"]).replace("Z", "+00:00"))
    return datetime.now(UTC) - at <= timedelta(days=days)


def _cards_quietly(brand: str) -> tuple[list[Card], str | None]:
    """The store's cards, and why there are none when they could not be read."""
    try:
        return _cards(brand), None
    except SupabaseError as e:
        log.warning("Creative %s: board not read (%s)", brand, e.state)
        return [], MISSING if e.state == "schema_missing" else UNREADABLE


def _cards(brand: str) -> list[Card]:
    params = [
        ("select", "*"),
        ("store", f"eq.{store_for(brand)}"),
        ("order", "updated_at.desc"),
    ]
    return list(products.client().select(CARD, params, limit=MOST_CARDS).rows)


def _in_meta(brand: str, cards: list[Card]) -> dict[str, Any]:
    """What Meta has for these cards, from a small read of only the ads needed: the original ads'
    pictures (their addresses expire, so they are not kept in the brief), and the ads made since the
    oldest version still in work, by their code. Empty, and logged, when Ads cannot be read."""
    shown = {str(a) for c in cards for a in (_original(c), c.get("live_ad_id")) if a}
    open_since = min(
        (
            str(c["created_at"])[:10]
            for c in cards
            if c["source"] == board.VERSION and c["stage"] in board.IN_WORK
        ),
        default=None,
    )
    nothing: Callable[[], dict[str, Any]] = dict
    try:
        named, new = service._side_by_side(
            (lambda: tagging.store_ads(brand, ad_ids=sorted(shown))) if shown else nothing,
            (lambda: tagging.store_ads(brand, since=date.fromisoformat(open_since)))
            if open_since
            else nothing,
        )
    except SupabaseError as e:
        log.warning("Creative %s: ads of the board not read (%s)", brand, e.state)
        return {"ads": {}, "made": {}, "codes": {}, "read": False}
    codes: dict[str, list[str]] = defaultdict(list)  # a version is often launched as copies
    for i, a in new.items():
        codes[ad_code(str(a.get("name") or "")).upper()].append(i)
    made = {code: ids[-1] for code, ids in codes.items()}
    return {"ads": {**new, **named}, "made": made, "codes": codes, "read": True}


def _original(card: Card) -> str | None:
    return ((card.get("brief") or {}).get("ad") or {}).get("id")


def _stage(card: Card, seen: dict[str, Any]) -> str:
    """A card whose ad is in Meta is live, whatever was saved last."""
    return board.LIVE if board.live_ad(card, seen["made"]) else str(card["stage"])


def _short(card: Card, seen: dict[str, Any]) -> dict[str, Any]:
    """A card as the board shows it."""
    brief = card.get("brief") or {}
    live = board.live_ad(card, seen["made"])
    picture = (seen["ads"].get(live or "") or seen["ads"].get(_original(card) or "") or {}).get(
        "thumbnail_url"
    )
    photos = brief.get("photos") or []
    return {
        "id": card["id"],
        "title": card["title"],
        "stage": _stage(card, seen),
        "source": card["source"],
        "sourceId": card["source_id"],
        "kind": brief.get("kind"),
        "code": brief.get("code"),
        "adName": (brief.get("ad") or {}).get("name"),
        "picture": picture or (photos[0]["url"] if photos else None),
        "owner": card.get("owner_name"),
        "ownerId": card.get("owner_id"),
        "due": card.get("due_date"),
        "wordsStatus": card["words_status"],
        "missing": board.missing(card),
        "liveAdId": live,
        "updatedAt": card["updated_at"],
        # Where its test stood at the last daily look; no figures are read for the board.
        **({"test": test_plan.stored(card) if live else None} if test_plan_on() else {}),
    }


def owners(people: list[makers.Person], user: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Who can be given work: the active people of Settings -> Team; on a computer where nobody
    signs in, the one person using it."""
    active = [{"id": p["id"], "name": p["name"]} for p in people if p["active"]]
    if active or (user.get("access") or {}).get("auth_id"):
        return active
    return [{"id": LOCAL_OWNER, "name": str(user.get("name") or "This computer")}]


def suggestions(brand: str) -> dict[str, Any]:
    """One next version per winner, for the Idea column. The winners are kept 5 minutes; what is
    already on the board is read each time."""
    if creative_config().demo:
        return {"brand": brand, "ideas": []}
    winners, (cards, _note), (to_fix, blocks) = service._side_by_side(
        lambda: versions.winners_to_version(brand),
        lambda: _cards_quietly(brand),
        lambda: _to_fix_quietly(brand),
    )
    mends = {ad["adId"]: ad["fix"]["changes"] for ad in to_fix}
    ids = {r["item_id"] for w in winners for r in w["rows"]}
    ids |= {r["item_id"] for ad, w in blocks.items() for r in w["rows"] if r["type"] in mends[ad]}
    (saved, _state), seen = service._side_by_side(
        lambda: versions._saved_quietly(brand, sorted(ids)), lambda: _in_meta(brand, cards)
    )
    now = _as_of_now(cards, seen)
    fixes = board.next_fixes(to_fix, blocks, now, saved)
    shown = fixes[:MOST_FIXES]
    fixing = {blocks[i["adId"]]["creative"] for i in shown}
    return {
        "brand": brand,
        "ideas": shown + board.next_versions(winners, now, saved, fixing),
        "moreFixes": len(fixes) - len(shown),
    }


def _as_of_now(cards: list[Card], seen: dict[str, Any]) -> list[Card]:
    """A live card is stored as Making or Review: only its ad says the work is finished."""
    return [{**c, "stage": _stage(c, seen)} for c in cards]


def _to_fix_quietly(brand: str) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """The ads worth fixing in the module's usual days, and what can be made from each. None while
    CREATIVE_FIX_ADS is off, or, logged, when they cannot be read: the other ideas still show."""
    if not fix_ads_on():
        return [], {}
    try:
        ads = service.ads_to_fix_quietly(brand)
        return ads, versions.blocks_to_fix(brand, [a["adId"] for a in ads])
    except SupabaseError as e:
        log.warning("Creative %s: ads worth fixing not read (%s)", brand, e.state)
        return [], {}


def choices(brand: str, ad_id: str) -> dict[str, Any]:
    """The versions that can be made of one ad (Winners > Make a new version), and which are
    started."""
    products.require_live("Making a new version")
    blocks = versions.blocks_of(brand, ad_id)
    started = {str(c["source_id"]): str(c["id"]) for c in _cards_quietly(brand)[0]}
    return {
        "adId": ad_id,
        "choices": [
            {**board.suggestion(w, r), "cardId": started.get(r["item_id"])}
            for w in blocks
            for r in w["rows"]
            if not r["in_meta"]
        ],
    }


# ------------------------------------------------------------------------------------- one card
def one(
    brand: str, card_id: str, asker: Asker = Asker()  # noqa: B008 - frozen, so one shared default is safe
) -> dict[str, Any]:
    """The one-page brief: the card, its brief, what its words may claim and what was done."""
    card = _card(brand, card_id)
    lines, claims = service._side_by_side(lambda: _history(brand, card_id), lambda: _claims(brand))
    return _full(brand, card, lines, claims, asker)


Claims = tuple[frozenset[str], str, date]  # confirmed, the live offer, the store's date


def _claims(brand: str) -> Claims:
    return (
        versions._confirmed_claims(brand),
        versions._live_offer_quietly(brand) or "",
        versions._today(brand),
    )


def _full(
    brand: str,
    card: Card,
    lines: list[dict[str, Any]],
    claims: Claims,
    asker: Asker,
) -> dict[str, Any]:
    confirmed, offer, today = claims
    seen, video, material, customer = service._side_by_side(
        lambda: _in_meta(brand, [card]),
        # The original shot by shot, while CREATIVE_VIDEO_DETAILS is on; no money in it.
        lambda: video_details.of_original(brand, _original(card)),
        # Its footage and product, while CREATIVE_FOOTAGE is on: a price, never spend.
        lambda: footage.shown(brand, card),
        # What its buyers say, while CREATIVE_REVIEWS is on.
        lambda: review_themes.of_brief(brand, footage.product_of(card)),
    )
    brief = card["brief"]
    live = seen["ads"].get(board.live_ad(card, seen["made"]) or "") or {}
    block = {"confirmed_claims": sorted(confirmed), "claims_live_offer": offer}
    notes = _every_word(brief.get("production"))
    return {
        **_short(card, seen),
        # Where to test it is the media buyer's (test_plan.py).
        "brief": {k: v for k, v in brief.items() if k != "whereToTest"},
        # Beside the brief stands the ad to work from, also once the new one is live.
        "adPicture": (seen["ads"].get(_original(card) or "") or {}).get("thumbnail_url"),
        "video": video,
        "material": material,
        "customer": customer,
        "words": card.get("words"),
        "wordsBy": card.get("words_by"),
        "approvedBy": card.get("approved_by"),
        "note": card.get("note"),
        "problems": version_words.stopping(card.get("words") or "", block, today),
        "productionProblems": version_words.stopping(notes, block, today) if notes else [],
        "claims": claims_guard.allowed_lines(confirmed),
        "liveAdName": live.get("name"),
        "linkedByHand": bool(card.get("live_ad_id")),
        "moves": [] if _stage(card, seen) == board.LIVE else list(board.MOVES[card["stage"]]),
        "history": lines,
        **(_test_part(brand, card, seen, asker) if test_plan_on() else {}),
    }


def _test_part(
    brand: str, card: Card, seen: dict[str, Any], asker: Asker
) -> dict[str, Any]:
    """The test plan and result, and why this person cannot approve the words (None: they can)."""
    return {
        "test": test_plan.shown(brand, card, seen, asker.creative_access),
        "approveNote": _approve_refusal(card, asker),
    }


def _approve_refusal(card: Card, asker: Asker) -> str | None:
    """Words are approved by somebody with Creative Strategist access, and never by the person who
    makes the ad (owner's decision 2)."""
    if not asker.creative_access:
        return "Somebody with Creative Strategist access approves the words."
    if asker.id is not None and asker.id == card.get("owner_id"):
        return "This is your own card: somebody else with Creative Strategist access approves it."
    return None


def _every_word(value: Any) -> str:
    """Every text inside the production notes, for the claims check."""
    if isinstance(value, Mapping):
        return "\n".join(_every_word(v) for v in value.values())
    if isinstance(value, list):
        return "\n".join(_every_word(v) for v in value)
    return str(value) if isinstance(value, str) else ""


def _card(brand: str, card_id: str) -> Card:
    if not CARD_ID.match(card_id):
        raise products.NotFoundError("That card is not on the board: reload the page.")
    params = [("select", "*"), ("store", f"eq.{store_for(brand)}"), ("id", f"eq.{card_id}")]
    rows = _saving(lambda: products.client().select(CARD, params, limit=1).rows)
    if not rows:
        raise products.NotFoundError("That card is not on the board: reload the page.")
    return dict(rows[0])


def _history(brand: str, card_id: str) -> list[dict[str, Any]]:
    params = [
        ("select", "what,by_user,at"),
        ("store", f"eq.{store_for(brand)}"),
        ("card_id", f"eq.{card_id}"),
        ("order", "at.desc"),
    ]
    try:
        return list(products.client().select(HISTORY, params, limit=HISTORY_SHOWN).rows)
    except SupabaseError as e:
        log.warning("Creative %s: history of card %s not read (%s)", brand, card_id, e.state)
        return []


# ------------------------------------------------------------------------------------- starting
def start(brand: str, body: Mapping[str, Any], by: str) -> dict[str, Any]:
    """Start an idea: {"source", "id"} (a version also names its `adId`), an AI pack idea
    {"source": "pack", "concept": {...}}, or the fix of an ad {"source": "version", "adId", "fix"}
    (`fix`: the dates it was judged in, {"from", "to"}, or {}). Its card is made in Brief;
    starting it again gives the same card."""
    products.require_live("Starting work")
    source, source_id = str(body.get("source") or ""), str(body.get("id") or "")
    ad_id = str(body.get("adId") or "")
    if source == board.VERSION and isinstance(body.get("fix"), Mapping):
        card = _start_fix(brand, ad_id, body["fix"], by)
    elif source == board.VERSION:
        card = _start_version(brand, source_id, ad_id, by)
    elif source == board.CONCEPT:
        card = start_concept(brand, service.concept_row(brand, source_id), by)
    elif source == board.PACK:
        card = _start_pack(brand, body.get("concept"), by)
    elif source == "plan":
        card = _start_plan(brand, source_id, by)
    else:
        raise BoardError("Unknown kind of idea: reload the page.")
    return {"id": card["id"], "title": card["title"], "stage": card["stage"]}


def _start_fix(brand: str, ad_id: str, dates: Mapping[str, Any], by: str) -> Card:
    """The card that mends one ad. What it is lacking, the winner to learn from and the change are
    worked out here again, never taken from the browser."""
    if not fix_ads_on():
        raise BoardError("Fix this ad is switched off (CREATIVE_FIX_ADS).")
    since, until = _days(dates)
    try:
        ads = service.ads_to_fix(brand, since, until)
    except SupabaseError as e:
        log.warning("Creative %s: fix of ad %s not started (%s)", brand, ad_id, e.state)
        raise BoardError(
            f"The figures of ad {ad_id} could not be read, so the fix was not started: try again "
            "in a few minutes."
        ) from e
    ad = next((a for a in ads if a["adId"] == ad_id), None)
    if ad is None:
        raise BoardError("This ad is no longer one to fix in these dates: reload the page.")
    block = versions.blocks_to_fix(brand, [ad_id]).get(ad_id)
    if block is None:
        raise BoardError(
            f'"{ad["name"]}" cannot be remade here: it is a catalogue ad, or not in the ad list.'
        )
    cards = _saving(lambda: _cards(brand))
    now = _as_of_now(cards, _in_meta(brand, cards))
    if open_fix := board.fix_in_work(now, ad["adIds"]):
        return dict(open_fix)
    saved, _state = versions._saved_quietly(brand, [r["item_id"] for r in block["rows"]])
    row = board.fix_row(block, ad["fix"], now, saved)
    if row is None:
        raise BoardError(
            f'Every change that mends "{ad["name"]}" is already started or in Meta: see To make.'
        )
    return _start_version(brand, row["item_id"], ad_id, by, _with_opening(brand, ad["fix"]))


def _days(dates: Mapping[str, Any]) -> tuple[date | None, date | None]:
    """The dates of the page the fix was pressed on; none for the module's usual days."""
    if not dates:
        return None, None
    try:
        return date.fromisoformat(str(dates["from"])), date.fromisoformat(str(dates["to"]))
    except (KeyError, ValueError):
        raise BoardError("Unknown dates: reload the page.") from None


def _with_opening(brand: str, fix: dict[str, Any]) -> dict[str, Any]:
    """The fix with how its winner opens, when the opening is to be mended and that is known."""
    winner = fix["learnFrom"]
    if not winner or fix["point"] != diagnosis.OPENING:
        return fix
    notes = video_details.of_original(brand, winner["adId"])
    if not notes or not notes.get("opening"):
        return fix
    opening = {"text": notes["opening"], "checked": notes["checked"]}
    return {**fix, "learnFrom": {**winner, "opening": opening}}


def _start_version(
    brand: str, item_id: str, ad_id: str, by: str, fix: dict[str, Any] | None = None
) -> Card:
    if not versions.ITEM_ID.match(item_id):
        raise BoardError("Unknown version: reload the page.")
    block, row = versions.one_version(brand, item_id, ad_id)
    if row["in_meta"]:
        raise BoardError(f"{row['version_id']} is already in Meta: choose another version.")
    if fix and row["type"] == "scene_change":
        row = row | {"words": _scene_words(block, fix["point"])}
    by_handle = products.by_handle(brand)
    handles = _handles(by_handle, block, row)
    photos = _photos(by_handle, handles)
    words = {k: row.get(k) for k in ("words", "words_status", "approved_by", "approved_at")}
    words["words_by"] = row.get("words_from")
    if row["words_by"] == "rule":  # Flowmerce's own fixed words need nobody's approval
        words |= {"approved_by": "Flowmerce", "approved_at": _now()}
    return _new_card(
        brand,
        board.VERSION,
        item_id,
        f"{row['version_id']}: {row['label']}",
        # The product to show too, so its price and sizes can stand on the brief (footage.py).
        board.version_brief(block, row, photos)
        | {"productHandle": handles[0]}
        | ({"fix": fix, "why": None} if fix else {}),
        words,
        by,
    )


def _scene_words(block: Mapping[str, Any], point: str) -> str | None:
    """The fixed words of a scene change, about the quarter the ad is lacking: a card never names
    two different ones."""
    seconds = (block.get("video") or {}).get("length_s")
    where = {"words": diagnosis.quarter(point, seconds)}
    return version_briefs._rule_words("scene_change", None, where, {})


def _handles(
    by_handle: Mapping[str, dict[str, Any]], block: Mapping[str, Any], row: Mapping[str, Any]
) -> list[str | None]:
    """The products of a version, the one to show first: the winner's own; of a print swap the
    other print (None when it is not in the store's list) and then the winner's."""
    own = block.get("product_handle")
    if row["type"] != "print_swap":
        return [own]
    title = str(row.get("words") or "").removeprefix("Print to use: ")
    return [next((h for h, p in by_handle.items() if p.get("title") == title), None), own]


def _photos(
    by_handle: Mapping[str, dict[str, Any]], handles: list[str | None]
) -> list[dict[str, Any]]:
    """The store's own photo of each product."""
    wanted = [by_handle.get(h or "") for h in handles]
    return [
        {"title": p.get("title"), "url": p["image_url"], "page": p.get("url")}
        for p in wanted
        if p and p.get("image_url")
    ]


def start_concept(brand: str, concept: Mapping[str, Any], by: str) -> Card:
    """The card of a saved idea (also called when a weekly idea is approved, agent.py)."""
    return _new_card(
        brand,
        board.CONCEPT,
        str(concept["id"]),
        _title(concept),
        board.concept_brief(concept, "video"),
        _hook_words(concept),
        by,
    )


def _title(concept: Mapping[str, Any]) -> str:
    return (
        board.without_money(concept.get("title"))
        or board.plain_text(concept.get("hook"))
        or "New ad"
    )


def _start_plan(brand: str, item_id: str, by: str) -> Card:
    """Approve a piece of the weekly plan here: saved as an idea, then its card."""
    _saving(lambda: _cards(brand))  # nothing is approved while a card cannot be kept
    item = next((i for i in agent.state(brand)["items"] if i["id"] == item_id), None)
    if item is not None and not item.get("concept"):  # refused before it is approved
        raise BoardError("This piece of work is not a new ad: do it from This week.")
    plan = agent.decide(brand, item_id, "approve", "", by)
    concept_id = next((i.get("conceptId") for i in plan["items"] if i["id"] == item_id), None)
    if not concept_id:
        raise BoardError("This idea was not saved: reload the page.")
    return start_concept(brand, service.concept_row(brand, concept_id), by)


def _start_pack(brand: str, concept: Any, by: str) -> Card:
    """An idea of the AI pack with its shot and production notes, which a saved idea cannot keep."""
    if not isinstance(concept, Mapping) or not str(concept.get("title") or "").strip():
        raise BoardError("Send the idea of the pack.")
    formats = concept.get("formats")
    brief = board.concept_brief(concept, board.pack_kind(formats))
    brief["production"] = board.production_notes(formats, concept.get("test"))
    text = json.dumps(brief, sort_keys=True)
    if len(text) > BRIEF_MAX:
        raise BoardError("The production notes of this idea are too long to keep on a card.")
    words = f"{concept.get('title')}\n{concept.get('hook')}\n{text}"
    return _new_card(
        brand,
        board.PACK,
        hashlib.sha256(words.encode()).hexdigest()[:32],
        _title(concept),
        brief,
        _hook_words(concept),
        by,
    )


def _hook_words(concept: Mapping[str, Any]) -> dict[str, Any]:
    """Claude's hook as the first draft of the words on screen; a person approves them."""
    hook = (board.plain_text(concept.get("hook")) or "")[:WORDS_MAX]
    return {
        "words": hook or None,
        "words_status": "draft" if hook else "none",
        "words_by": "claude",
    }


def _new_card(
    brand: str,
    source: str,
    source_id: str,
    title: str,
    brief: dict[str, Any],
    words: dict[str, Any],
    by: str,
) -> Card:
    row = {
        "store": store_for(brand),
        "source": source,
        "source_id": source_id,
        "title": title[:TITLE_MAX],
        "stage": board.BRIEF,
        "brief": brief,
        **words,
        "created_by": by,
        "updated_by": by,
    }
    try:
        card = _saving(lambda: products.client().insert_returning(CARD, row))
    except SupabaseError as e:
        if e.state != "conflict":
            raise
        return _started_before(brand, source, source_id, by)
    _note(brand, card, "Started", by)
    return dict(card)


def _started_before(brand: str, source: str, source_id: str, by: str) -> Card:
    """The card this idea already has; one that was dropped comes back to Brief."""
    params = [
        ("select", "*"),
        ("store", f"eq.{store_for(brand)}"),
        ("source", f"eq.{source}"),
        ("source_id", f"eq.{source_id}"),
    ]
    card = dict(products.client().select(CARD, params, limit=1).rows[0])
    if card["stage"] != board.DROPPED:
        return card
    return _store(brand, card, {"stage": board.BRIEF}, "Brought back", by)


# ------------------------------------------------------------------------------------- changing
def change(
    brand: str,
    card_id: str,
    body: Mapping[str, Any],
    people: list[dict[str, Any]],
    by: str,
    asker: Asker = Asker(),  # noqa: B008 - frozen, so one shared default is safe
) -> dict[str, Any]:
    """One change of a card, made from the state the person saw (`seen`): `owner`, `due`, `words`,
    `note`, `kind`, `approve`, `move`, `liveAd`, `footage` or `product`. Returns the card's page
    again."""
    products.require_live("Changing a card")
    card = _card(brand, card_id)
    if str(body.get("seen") or "") != str(card["updated_at"]):
        raise BoardError(CHANGED)
    asked = [k for k in _CHANGES if k in body]
    if len(asked) != 1:
        raise BoardError("Send one change at a time.")
    if asked[0] == "approve" and test_plan_on() and (why := _approve_refusal(card, asker)):
        raise BoardError(why)
    values, what = _CHANGES[asked[0]](brand, card, body[asked[0]], people, by)
    claims = _claims(brand)  # before the save: nothing after it may make it look failed
    saved = _store(brand, card, values, what, by)
    return _full(brand, saved, _history(brand, card_id), claims, asker)


Change = tuple[dict[str, Any], str]


def _owner(brand: str, card: Card, value: Any, people: list[dict[str, Any]], by: str) -> Change:
    if not value:
        _still_ready(card, {"owner_name": None})
        return {"owner_id": None, "owner_name": None}, "Owner taken off"
    person = next((p for p in people if p["id"] == str(value)), None)
    if person is None:
        raise BoardError("That person is not in Settings → Team, or is switched off there.")
    return {"owner_id": person["id"], "owner_name": person["name"]}, f"Owner: {person['name']}"


def _due(brand: str, card: Card, value: Any, people: list[dict[str, Any]], by: str) -> Change:
    if not value:
        _still_ready(card, {"due_date": None})
        return {"due_date": None}, "Due date taken off"
    try:
        day = date.fromisoformat(str(value))
    except ValueError:
        raise BoardError("The due date must be a date (YYYY-MM-DD).") from None
    return {"due_date": day.isoformat()}, f"Due {day.isoformat()}"


def _still_ready(card: Card, without: dict[str, Any]) -> None:
    """Work that is being made keeps its owner and its date."""
    if card["stage"] in (board.MAKING, board.REVIEW) and board.missing({**card, **without}):
        raise BoardError("Work being made needs an owner and a due date: choose another instead.")


def _words(brand: str, card: Card, value: Any, people: list[dict[str, Any]], by: str) -> Change:
    text = str(value or "").strip()
    if len(text) > WORDS_MAX:
        raise BoardError(f"The words are longer than {WORDS_MAX} characters.")
    return {
        "words": text or None,
        "words_status": "draft" if text else "none",
        "words_by": by,
        "approved_by": None,
        "approved_at": None,
    }, "Words changed, to be approved"


def _note_text(brand: str, card: Card, value: Any, people: list[dict[str, Any]], by: str) -> Change:
    text = str(value or "").strip()
    if len(text) > NOTE_MAX:
        raise BoardError(f"The note is longer than {NOTE_MAX} characters.")
    return {"note": text or None}, "Note changed"


def _kind(brand: str, card: Card, value: Any, people: list[dict[str, Any]], by: str) -> Change:
    if card["stage"] != board.BRIEF:
        raise BoardError("Choose video or static before the work starts.")
    return {"brief": board.as_kind(card["brief"], str(value))}, f"To be made as a {value}"


def _approve(brand: str, card: Card, value: Any, people: list[dict[str, Any]], by: str) -> Change:
    if value is not True or not card.get("words"):
        raise BoardError(f'"{card["title"]}" has no words to approve yet.')
    if claims_guard_on():
        confirmed, offer, today = _claims(brand)
        block = {"confirmed_claims": sorted(confirmed), "claims_live_offer": offer}
        found = version_words.stopping(str(card["words"]), block, today)
        if found:
            raise BoardError(
                "These words cannot be approved yet: " + " ".join(found) + " Change them first, or "
                "confirm the claim on Ads > Rules if it is true."
            )
    return {"words_status": "approved", "approved_by": by, "approved_at": _now()}, "Words approved"


def _move(brand: str, card: Card, value: Any, people: list[dict[str, Any]], by: str) -> Change:
    to = str(value or "")
    seen = _in_meta(brand, [card])
    if _stage(card, seen) == board.LIVE:
        raise BoardError(f'"{card["title"]}" is live: its ad is in Meta.')
    board.check_move(card, to)
    return {"stage": to}, f"Moved to {board.STAGE_NAME[to]}"


def _live(brand: str, card: Card, value: Any, people: list[dict[str, Any]], by: str) -> Change:
    """Link the ad made from this card, or take a wrong link off. The result of another ad goes
    with its link."""
    # Only when there is one: before creative_card_result.sql has run these columns do not exist.
    no_result = {"result": None, "result_on": None} if card.get("result") else {}
    if not value:
        return {"live_ad_id": None, **no_result}, "Ad link taken off"
    ad_id = str(value).strip()
    if not AD_ID.match(ad_id):
        raise BoardError("Paste the Ad ID from Ads Manager (numbers only).")
    if card["stage"] not in (board.MAKING, board.REVIEW):
        raise BoardError(f'Move "{card["title"]}" to Making before linking its ad.')
    if ad_id == _original(card):
        raise BoardError("That is the original ad: link the new one made from this brief.")
    if ad_id not in tagging.store_ads(brand, ad_ids=[ad_id]):
        raise BoardError(
            f"Ad {ad_id} is not in this brand's ad account yet. A new ad shows here after the next "
            "Meta read."
        )
    return {"live_ad_id": ad_id, **no_result}, f"Live: ad {ad_id} linked"


def _footage(brand: str, card: Card, value: Any, people: list[dict[str, Any]], by: str) -> Change:
    _not_finished(brand, card)
    return footage.changed(card, value, by)


def _product(brand: str, card: Card, value: Any, people: list[dict[str, Any]], by: str) -> Change:
    _not_finished(brand, card)
    return footage.product_chosen(brand, card, value)


def _not_finished(brand: str, card: Card) -> None:
    if _stage(card, _in_meta(brand, [card])) in (board.LIVE, board.DROPPED):
        raise BoardError(f'"{card["title"]}" is finished, so its material stays as it is.')


_CHANGES: dict[str, Callable[[str, Card, Any, list[dict[str, Any]], str], Change]] = {
    "owner": _owner,
    "due": _due,
    "words": _words,
    "note": _note_text,
    "kind": _kind,
    "approve": _approve,
    "move": _move,
    "liveAd": _live,
    "footage": _footage,
    "product": _product,
}


def _store(brand: str, card: Card, values: dict[str, Any], what: str, by: str) -> Card:
    """Save only if the card is still as it was read, in one step with the save."""
    filters = [
        ("store", f"eq.{store_for(brand)}"),
        ("id", f"eq.{card['id']}"),
        ("updated_at", f"eq.{card['updated_at']}"),
    ]
    row = {**values, "updated_by": by, "updated_at": _now()}
    hit = _saving(lambda: products.client().update_returning(CARD, filters, row))
    if not hit:
        raise BoardError(CHANGED)
    _note(brand, hit[0], what, by)
    return dict(hit[0])


def _note(brand: str, card: Mapping[str, Any], what: str, by: str) -> None:
    """One history line per stored change; a failure is logged and the change stands."""
    row = {"store": store_for(brand), "card_id": card["id"], "what": what[:500], "by_user": by}
    try:
        products.client().insert(HISTORY, row)
    except SupabaseError as e:
        log.warning("Creative %s: history of card %s not saved (%s)", brand, card["id"], e.state)


def _saving[T](call: Callable[[], T]) -> T:
    """A database call that says which file to run when the tables are missing."""
    try:
        return call()
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        raise NotReadyError(MISSING) from e


def _now() -> str:
    return datetime.now(UTC).isoformat()

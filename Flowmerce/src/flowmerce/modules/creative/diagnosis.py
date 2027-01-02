"""Creative Strategist > Winners: whether to keep, fix or stop remaking an ad that had a fair test,
what it is lacking, which winner to learn from and the one change to make (owner, 29 and 31 Dec
2026; docs/plans/creative-next-ads.md, section 5; behind CREATIVE_FIX_ADS).

The lines are the ones the module already has. Viewers: watch.py's strong, normal and weak, which
Winners shows. Clicks and buying: the lowest quarter for the format of My creatives (creators.py),
with its 8 judged ads and 30 link clicks; few sales count as weak only when chance does not explain
them (owner, 31 Dec 2026: an ad with 60 clicks may sell nothing by luck). An ad that sells on Amazon
or Etsy is never told to stop and never judged on buying, and its loss says nothing about its kind:
Meta does not see those sales.

Pure functions over what service.py has read. No Claude call, no money in what is said. A figure
nobody has is no weak point; nothing here fails.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from typing import Any

from . import creators, watch

KEEP = "keep"
BRING_BACK = "bring_back"
NOT_THE_AD = "not_the_ad"
STOP = "stop"
FIX_OPENING = "fix_opening"
FIX_LATER = "fix_later"  # the second quarter, the middle or the ending
FIX_CLICK = "fix_click"
ELSEWHERE = "sells_elsewhere"
NO_REASON = "no_clear_reason"
WORTH_FIXING = (BRING_BACK, FIX_OPENING, FIX_LATER, FIX_CLICK)

KIND_LOSSES = 3  # lost ads of a kind with no winner: "this kind loses here" (owner, 31 Dec 2026)
FACTS = 8  # ads worth fixing the weekly plan is told about
KIND = ("category", "hook_type")  # with the format, what makes two ads the same kind
NOT_SAID = (None, "", "other", "untagged")

OPENING, CLICK = "p1", "click"
PARTS = tuple(key for key, *_ in watch.PARTS)
# The versions the briefs know (version_briefs.py) that mend each point, the first to try first.
OPENING_CHANGES = ("hook_first_shot", "hook_text", "hook_voiceover")
LATER_CHANGES = ("scene_change", "short_cut")
VIDEO_CLICK_CHANGES = ("hook_text", "hook_voiceover")
STATIC_CHANGES = ("headline", "lifestyle", "carousel")
ROOM = "lifestyle_room"
COMPARED = ("visual_style", "hook_type", "offer")  # the tags an ad and its winner are told apart by

Row = Mapping[str, Any]
Rates = dict[str, dict[str, Any]]


# ------------------------------------------------------------------ clicks and buying
def usual_rates(rows: Iterable[Row], sold_elsewhere: Collection[str]) -> Rates:
    """The usual click and buying rates of each format, as My creatives works them out. The ads in
    `sold_elsewhere` do not count for buying: their unseen sales would pull the usual down."""
    ads = creators.ad_figures(rows)
    seen_buying = [a for a in ads if a["adId"] not in sold_elsewhere]
    clicks, buying = creators.team_usual(ads), creators.team_usual(seen_buying)
    return {
        fmt: {CLICK: clicks[fmt]["ctr"], "buy": buying[fmt]["conversionRate"]}
        for fmt in ("video", "image")
    }


def measured(rows: Iterable[Row], creatives: Mapping[str, str], usual: Rates) -> dict[str, Row]:
    """Each creative's click and buying rate beside the usual, its copies added up."""
    sums: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    formats: dict[str, str] = {}
    for r in rows:
        ad_id = str(r.get("ad_id") or "")
        creative = creatives.get(ad_id, ad_id)
        formats[creative] = "video" if r.get("ad_format") == "video" else "image"
        for key in creators.COUNTS:
            sums[creative][key] += float(r.get(key) or 0)
    return {c: _measured(s, usual[formats[c]]) for c, s in sums.items()}


def _measured(sums: Mapping[str, float], usual: Row) -> dict[str, Any]:
    rates = creators.figures(sums, video=False)
    return {
        "clicks": round(sums["link_clicks"]),
        CLICK: _beside(rates["ctr"], usual[CLICK]),
        "buy": _bought(rates["conversionRate"], sums["link_clicks"], usual["buy"]),
    }


def _bought(
    rate: float | None, clicks: float, usual: Mapping[str, float] | None
) -> dict[str, Any]:
    """The buying rate beside the usual, by the viewers' rule: strong or weak only when it is also
    further from the usual than chance explains in so many clicks. No rate under MIN_CLICKS."""
    if clicks < creators.MIN_CLICKS:
        rate = None
    level = None
    if rate is not None and usual is not None:
        level = watch._level(
            rate / 100,
            clicks,
            {"low": usual["low"] / 100, "usual": usual["mid"] / 100, "high": usual["high"] / 100},
        )
    return {"share": rate, "usual": usual["mid"] if usual else None, "level": level}


def _beside(rate: float | None, usual: Mapping[str, float] | None) -> dict[str, Any]:
    """A rate, the usual one and its level; no level when either is not known."""
    level = None
    if rate is not None and usual is not None:
        # Where most ads sell nothing the lowest quarter is 0 and so is the usual: 0 is not low.
        if creators.is_low(rate, usual) and rate < usual["mid"]:
            level = "weak"
        else:
            level = "strong" if creators.is_high(rate, usual) else "normal"
    return {"share": rate, "usual": usual["mid"] if usual else None, "level": level}


# ------------------------------------------------------------------ the verdicts
def fixes(
    cards: Iterable[Row], usual: Mapping[str, float | None], faded: Collection[str] = ()
) -> dict[str, dict[str, Any]]:
    """What to do about each judged card of Winners, by the card's ad. `usual`: the store's usual
    share of viewers per part, in percent. `faded`: the ads known to have sold well before these
    dates; they count as proof that their kind can sell."""
    cards = list(cards)
    lost = _lost_kinds(cards, faded)
    winners = [c for c in cards if c["verdict"] == "winner"]
    return {c["adId"]: _fix(c, usual, faded, lost, winners) for c in cards}


def _fix(
    card: Row,
    usual: Mapping[str, float | None],
    faded: Collection[str],
    lost: Mapping[tuple[str, ...], int],
    winners: list[Row],
) -> dict[str, Any]:
    weak = weak_points(card)
    losses = lost.get(kind_of(card) or (), 0)
    verdict = _verdict(card, weak, card["adId"] in faded, losses)
    out: dict[str, Any] = {"verdict": verdict}
    if verdict == STOP:
        out["kindLosses"] = losses if losses >= KIND_LOSSES else None
    if verdict in WORTH_FIXING:
        point = _point(card, weak, verdict)
        winner, match = learn_from(card, point, winners)
        out |= {
            "point": point,
            "lacking": _figure(card, point, usual) if point in weak else None,
            "learnFrom": _lesson(winner, match, point) if winner else None,
            "differs": _differs(card, winner) if winner and match != "other" else [],
        }
        # A worn-out ad stays the same ad: it is not moved to another room first.
        moved = out["differs"] if verdict != BRING_BACK else []
        out["changes"] = _changes(card, point, moved)
    return out


def _verdict(card: Row, weak: list[str], has_faded: bool, kind_losses: int) -> str:
    """The rows of the plan's table (5.1), tried from the top; "too early" is never a card."""
    if card["verdict"] == "winner":
        return KEEP
    if has_faded:
        return BRING_BACK
    lost, elsewhere = card["verdict"] == "loser", bool(card["marketplace"])
    if not elsewhere and _clicked_not_bought(card):
        return NOT_THE_AD
    sold_nothing = not card["purchases"] and len(weak) > 1
    if lost and not elsewhere and (kind_losses >= KIND_LOSSES or sold_nothing):
        return STOP
    if weak:
        return {OPENING: FIX_OPENING, CLICK: FIX_CLICK}.get(weak[0], FIX_LATER)
    if elsewhere:
        return ELSEWHERE
    return NO_REASON if lost else KEEP


def _clicked_not_bought(card: Row) -> bool:
    m = card["measured"]
    return m[CLICK]["level"] in ("normal", "strong") and m["buy"]["level"] == "weak"


def weak_points(card: Row) -> list[str]:
    """Where the ad loses people, in the order they meet it: the opening, the later parts, the
    click."""
    parts = (card["video"] or {}).get("parts") or {}
    weak = [k for k in PARTS if k in parts and parts[k]["level"] == "weak"]
    return weak + [CLICK] * (card["measured"][CLICK]["level"] == "weak")


def kind_of(card: Row) -> tuple[str, ...] | None:
    """The kind of an ad: video or not, what it sells and its hook. None when a tag is missing."""
    tags = [card["tags"].get(k) for k in KIND]
    if any(t in NOT_SAID for t in tags):
        return None
    return ("video" if _is_video(card) else "static", *map(str, tags))


def _lost_kinds(cards: Iterable[Row], faded: Collection[str]) -> dict[tuple[str, ...], int]:
    """How many ads of each kind lost, for the kinds nothing has won with."""
    losses: dict[tuple[str, ...], int] = defaultdict(int)
    sold = set()
    for card in cards:
        kind = kind_of(card)
        if kind is None:
            continue
        if card["verdict"] == "winner" or card["adId"] in faded:
            sold.add(kind)
        elif card["verdict"] == "loser" and not card["marketplace"]:
            losses[kind] += 1
    return {k: n for k, n in losses.items() if k not in sold}


# ------------------------------------------------------------------ what to change
def _is_video(card: Row) -> bool:
    return bool(card["format"] == "video")


def _point(card: Row, weak: list[str], verdict: str) -> str:
    """The one point to mend. A worn-out ad gets a new opening (a static: a new headline)."""
    if verdict == BRING_BACK:
        return OPENING if _is_video(card) else CLICK
    return weak[0]


def _at(card: Row, point: str) -> Row:
    """The card's figure at one point: {share, level}; empty when it is not known."""
    if point == CLICK:
        found: Row = card["measured"][CLICK]
    else:
        found = ((card["video"] or {}).get("parts") or {}).get(point) or {}
    return found


def _figure(card: Row, point: str, usual: Mapping[str, float | None]) -> dict[str, Any]:
    at = _at(card, point)
    return {"share": at["share"], "usual": at["usual"] if point == CLICK else usual[point]}


def learn_from(card: Row, point: str, winners: Iterable[Row]) -> tuple[Row | None, str]:
    """The winner of the same format to learn from, and what the two share: the same `product`,
    else `product_type`, else `category`; "other" is only the nearest there is. Of those, one
    strong at this point first, then the one with more purchases; never one weak there itself."""
    able = [
        w
        for w in winners
        if _is_video(w) == _is_video(card)
        and w["adId"] != card["adId"]
        and _at(w, point).get("level") != "weak"
    ]
    able.sort(key=lambda w: (_at(w, point).get("level") != "strong", -w["purchases"]))
    for match in ("product", "product_type", "category"):
        mine = card["tags"].get(match)
        same = [w for w in able if mine not in NOT_SAID and w["tags"].get(match) == mine]
        if same:
            return same[0], match
    return (able[0] if able else None), "other"


def _lesson(winner: Row, match: str, point: str) -> dict[str, Any]:
    share = _at(winner, point).get("share")
    return {
        "adId": winner["adId"],
        "name": winner["name"],
        "match": match,
        "share": share,
        "postUrl": winner.get("postUrl"),
    }


def _differs(card: Row, winner: Row) -> list[dict[str, str]]:
    """The tags that set the ad apart from its winner; one nobody knows is left out."""
    pairs = ((k, card["tags"].get(k), winner["tags"].get(k)) for k in COMPARED)
    return [
        {"what": k, "this": str(a), "winner": str(b)}
        for k, a, b in pairs
        if a not in NOT_SAID and b not in NOT_SAID and a != b
    ]


def quarter(point: str, seconds: float | None) -> str:
    """A later part of a video in words, with its seconds when the length is known."""
    first, last = (int(x) for x in watch.NAME[point].rstrip("%").split("-"))
    at = f"{round(seconds * first / 100)}–{round(seconds * last / 100)} sec: " if seconds else ""
    return f"{at}{watch.JOB[point]} ({watch.NAME[point]} of the video)"


# ------------------------------------------------------------------ the ads worth fixing
def most_urgent(cards: Iterable[Row]) -> list[Row]:
    """The cards worth fixing: those still running first, then by what was spent on them."""
    worth = [c for c in cards if c["fix"]["verdict"] in WORTH_FIXING]
    return sorted(worth, key=lambda c: (not c["running"], -c["spend"]))


CHANGE_WORDS = {  # of every change that can come first
    "hook_first_shot": "a new opening shot",
    "scene_change": "an earlier scene change",
    "hook_text": "a new first line on screen",
    "headline": "a new headline",
    "lifestyle": "the product in a lived-in room",
}


def told(cards: Iterable[Row]) -> list[dict[str, Any]]:
    """The most urgent fixes for the weekly plan: {adId, adIds, text}. Not the faded ads, which it
    is told about already."""
    lacking = [c for c in most_urgent(cards) if c["fix"]["verdict"] != BRING_BACK]
    return [
        {"adId": c["adId"], "adIds": c["adIds"], "text": _in_words(c["fix"])}
        for c in lacking[:FACTS]
    ]


def _in_words(fix: Row) -> str:
    point, lacking, winner = fix["point"], fix["lacking"], fix["learnFrom"]
    does = "of the people shown it click" if point == CLICK else "of viewers stay through it"
    name = "the click" if point == CLICK else watch.JOB[point]
    text = f"Lacking: {name}. {lacking['share']}% {does}, {lacking['usual']}% is usual here"
    if winner:
        share = f" ({winner['share']}% there)" if winner["share"] is not None else ""
        text += f'. Learn from the winning ad "{winner["name"][:120]}"{share}'
    return f"{text}. Change one thing first: {CHANGE_WORDS[fix['changes'][0]]}"


def _changes(card: Row, point: str, differs: Iterable[Row]) -> list[str]:
    """The version types that mend this point, the first to try first. A static whose winner shows
    a room is tried in a room before a new headline."""
    if point == OPENING:
        return list(OPENING_CHANGES)
    if point != CLICK:
        return list(LATER_CHANGES)
    if _is_video(card):
        return list(VIDEO_CLICK_CHANGES)
    room = any(d["what"] == "visual_style" and d["winner"] == ROOM for d in differs)
    return sorted(STATIC_CHANGES, key=lambda t: t != "lifestyle") if room else list(STATIC_CHANGES)

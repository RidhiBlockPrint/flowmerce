"""Video and static briefs (owner, 9 Dec 2026, the video editor's and static designer's sheets).

One block per winning ad, then one row per new file to make: what to KEEP exactly like the winner,
the ONE thing to CHANGE, the exact words, the file name and the sizes. Pure functions: the ad rows
come from the Ads module's Creatives answer and Creative's own per-ad words, tags and products; the
service merges in the team's saved status and words.

Which versions, in which order (the sheets' rule): a video whose hook is below the account's usual
hook rate gets its hook versions first; a video whose viewers leave before the end more than usual
gets the scene change and the short cut first; the print swaps and the gift voiceover come after.
A static gets a new headline and a carousel first, then the print swaps, a lifestyle photo and the
story size. Claude only drafts the exact words of the rows marked `words_by = "claude"`; every other
cell is filled here, for free. Nothing is ever written to Meta.
"""

from __future__ import annotations

import statistics
from typing import Any

from . import brief_winners

VIDEO, STATIC = "video", "static"
KINDS = (VIDEO, STATIC)

MIN_PURCHASES = brief_winners.MIN_PURCHASES
MOST_WINNERS = brief_winners.MOST_WINNERS
P1_PURCHASES_7D = 5  # P1: still winning this week with at least this many purchases
MIN_IMPRESSIONS = 1000  # a video counts towards the account's usual hook and end rates from here
MOST_SWAPS = 2  # print swaps per winner
ADS_MANAGER = "https://adsmanager.facebook.com/adsmanager/manage/ads?act={account}&selected_ad_ids={ad}"
NO_OFFER = "the live offer (fill it in on Ads > Rules first)"

VIDEO_COLUMNS = ("footage", "voiceover", "text", "music", "end_card")
STATIC_COLUMNS = ("photo", "headline", "layout", "offer")
COLUMN_LABEL = {
    "footage": "Footage",
    "voiceover": "Voiceover",
    "text": "On-screen text",
    "music": "Music",
    "end_card": "End card / price",
    "photo": "Photo",
    "headline": "Headline",
    "layout": "Layout",
    "offer": "Offer line",
}

VIDEO_SIZES = "Same length · 9:16 (1080×1920) + 4:5 (1080×1350)"
STATIC_SIZES = "4:5 (1080×1350) + 1:1 (1080×1080)"

# One entry per version type. `change`: the cells that change, with what to do; every other cell
# is KEEP. `group`: hook / hold (ordered by the winner's weak point) or later (video order 3).
VIDEO_VERSIONS: tuple[dict[str, Any], ...] = (
    {
        "letter": "C",
        "type": "hook_text",
        "label": "Hook – on-screen text only (0–3 sec)",
        "group": "hook",
        "words_by": "claude",
        "change": {"text": "CHANGE 0–3 sec only → the new text below (the rest of the text stays)"},
        "needs": "Existing footage – edit job",
        "sizes": VIDEO_SIZES,
        "ext": "mp4",
    },
    {
        "letter": "D",
        "type": "hook_voiceover",
        "label": "Hook – voiceover + text (0–3 sec)",
        "group": "hook",
        "words_by": "claude",
        "change": {
            "voiceover": "CHANGE the first line only → record the new line below (same voice)",
            "text": "CHANGE 0–3 sec → the same words as the new first line",
        },
        "needs": "Existing footage + 1 new voiceover line",
        "sizes": VIDEO_SIZES,
        "ext": "mp4",
    },
    {
        "letter": "E",
        "type": "hook_first_shot",
        "label": "Hook – first shot (0–3 sec)",
        "group": "hook",
        "words_by": "claude",
        "change": {"footage": "CHANGE 0–3 sec only → the new opening shot below"},
        "needs": "Existing footage if you have this shot, else a shoot day",
        "sizes": VIDEO_SIZES,
        "ext": "mp4",
    },
    {
        "letter": "G",
        "type": "scene_change",
        "label": "Scene change (where viewers leave)",
        "group": "hold",
        "words_by": "rule",
        "change": {"footage": "CHANGE → only the part where viewers leave (see below)"},
        "needs": "Close-up shots of the fabric or border (existing B-roll or a shoot day)",
        "sizes": VIDEO_SIZES,
        "ext": "mp4",
    },
    {
        "letter": "H",
        "type": "short_cut",
        "label": "Short cut 8–10 sec",
        "group": "hold",
        "words_by": "claude",
        "change": {
            "footage": "CHANGE → keep only the hook (0–3 s), the best product reveal, one print "
            "close-up and the end card. About 8 sec.",
            "voiceover": "CHANGE → only the line below; if it does not fit, music + captions",
            "text": "CHANGE → only the hook text and the price",
        },
        "needs": "Existing footage – edit job",
        "sizes": "8–10 sec · 9:16 (1080×1920) + 4:5 (1080×1350)",
        "ext": "mp4",
    },
    {
        "letter": "A",
        "type": "print_swap",
        "label": "Colour / print swap",
        "group": "later",
        "words_by": "rule",
        "change": {
            "footage": "CHANGE → the same shots in the same order, filmed with the print below"
        },
        "needs": "New footage in this print (a shoot day if not filmed yet)",
        "sizes": VIDEO_SIZES,
        "ext": "mp4",
    },
    {
        "letter": "F",
        "type": "gift_voiceover",
        "label": "New voiceover – gift angle",
        "group": "later",
        "words_by": "claude",
        "change": {
            "voiceover": "CHANGE → record the full new script below",
            "text": "CHANGE → captions of the key words of the new script",
            "music": "KEEP, but lower under the voice",
        },
        "needs": "Existing footage + a new voiceover recording",
        "sizes": "Same length or up to 20 sec · 9:16 (1080×1920) + 4:5 (1080×1350)",
        "ext": "mp4",
    },
)

# Part B (owner, 10 Dec 2026): each person also makes their own format from the other kind's
# winners, and every picture or video made for the sale gets a live offer version (CHRISTMAS below).
CROSS_VERSIONS: dict[str, dict[str, Any]] = {
    VIDEO: {  # the editor, from a static winner
        "letter": "M",
        "type": "motion_static",
        "label": "Motion static, 6 sec, from the winner's photo",
        "group": "later",
        "words_by": "rule",
        "change": {
            "footage": "CHANGE → the winner's photo only, a slow push-in or pan, about 6 sec",
            "voiceover": "CHANGE → none (music and text only)",
            "text": "CHANGE → the static's headline, word for word",
            "end_card": "CHANGE → the live offer",
        },
        "needs": "The static winner's photo – edit job",
        "sizes": "6 sec · 9:16 (1080×1920) + 4:5 (1080×1350)",
        "ext": "mp4",
    },
    STATIC: {  # the designer, from a video winner
        "letter": "V",
        "type": "video_frame",
        "label": "Static from a video frame",
        "order": 3,
        "words_by": "rule",
        "change": {
            "photo": "CHANGE → the clearest frame of the product reveal in the winning video",
            "headline": "CHANGE → the video's first on-screen line",
        },
        "needs": "The video file – edit job",
        "sizes": STATIC_SIZES,
        "ext": "jpg",
    },
}
# The row was named "Christmas version" until 29 Dec 2026 (owner): that name was out of date once
# Christmas had passed, and the row never asked for Christmas words, only for the old sale lines to
# become the live offer. Its type stays "christmas": the board's rule (no such row on To make), the
# cards' list of versions (versions.py) and Claude's instruction are keyed by it, and the file's
# code keeps its X.
SALE_OVER_LABEL = "Live offer version (the sale it was made for is over)"
CHRISTMAS: dict[str, dict[str, Any]] = {
    VIDEO: {
        "letter": "X",
        "type": "christmas",
        "label": SALE_OVER_LABEL,
        "group": "hook",
        "words_by": "claude",
        "change": {
            "text": "CHANGE → every sale line becomes the live offer (words below)",
            "end_card": "CHANGE → the live offer",
        },
        "needs": "Existing footage – edit job",
        "sizes": VIDEO_SIZES,
        "ext": "mp4",
    },
    STATIC: {
        "letter": "X",
        "type": "christmas",
        "label": SALE_OVER_LABEL,
        "order": 1,
        "words_by": "claude",
        "change": {"headline": "CHANGE → the new headline below, without the old sale"},
        "needs": "Edit job",
        "sizes": STATIC_SIZES,
        "ext": "jpg",
    },
}

STATIC_VERSIONS: tuple[dict[str, Any], ...] = (
    {
        "letter": "C",
        "type": "headline",
        "label": "New headline",
        "order": 1,
        "words_by": "claude",
        "change": {"headline": "CHANGE → the new headline below (same photo, layout and fonts)"},
        "needs": "Edit job",
        "sizes": STATIC_SIZES,
        "ext": "jpg",
    },
    {
        "letter": "F",
        "type": "carousel",
        "label": "Carousel (5 cards)",
        "order": 2,
        "words_by": "claude",
        "change": {
            "layout": "CHANGE → 5 cards: card 1 = the winner's design, cards 2–4 = other prints "
            "or details, card 5 = the offer. Card texts below."
        },
        "needs": "Existing photos of other prints and details",
        "sizes": "1:1 (1080×1080) × 5 cards",
        "ext": "jpg",
    },
    {
        "letter": "A",
        "type": "print_swap",
        "label": "Colour / print swap",
        "order": 3,
        "words_by": "rule",
        "change": {"photo": "CHANGE → the same layout with the product photo of the print below"},
        "needs": "A product photo in this print",
        "sizes": STATIC_SIZES,
        "ext": "jpg",
    },
    {
        "letter": "D",
        "type": "lifestyle",
        "label": "Lifestyle photo",
        "order": 3,
        "words_by": "rule",
        "change": {"photo": "CHANGE → the flat product photo becomes a styled photo (see below)"},
        "needs": "A styled photo of the same product (shoot day if none)",
        "sizes": STATIC_SIZES,
        "ext": "jpg",
    },
    {
        "letter": "E",
        "type": "story",
        "label": "Story size 9:16",
        "order": 3,
        "words_by": "rule",
        "change": {"layout": "CHANGE → the same design rebuilt for Stories and Reels"},
        "needs": "Edit job",
        "sizes": "9:16 (1080×1920)",
        "ext": "jpg",
    },
)


# ------------------------------------------------------------------ the brief of one kind
def build(
    kind: str, ads: list[dict[str, Any]], extras: dict[str, dict[str, Any]], context: dict[str, Any]
) -> dict[str, Any]:
    """The brief sheet of one kind (video or static).

    `ads`: the Ads module's ad rows of the last 30 days (lifetime, last 30 days, last 7 days, video
    figures, the 30 days before).
    `extras`: by ad id, Creative's own facts: headline, primary_text, product (title, handle) and
    the collection's other products (`swaps`: titles).
    `context`: win_roas, stamp (dd-Mon-yy), where to test by product line (`launch`), and when
    known: every ad with its lifetime totals (`every_ad`, so a creative is judged with its paused
    copies), the ads picked by hand (`picked`), the live offer, the ad account's id and the landing
    pages (`links`)."""
    usual = usual_rates(ads)
    recent = {a["id"]: a for a in ads}
    every = context.get("every_ad") or ads
    picked = set(context.get("picked") or ())
    sheet = {
        "ads": ads,
        "extras": extras,
        "usual": usual,
        "live_offer": context.get("live_offer"),
        "context": context,
        "hooks": brief_winners.hooks_by_product(ads, extras),
    }
    blocks = [
        winner_block(kind, a, sheet)
        for a in _winners(kind, every, recent, context["win_roas"], picked)
    ]
    _add_christmas_rows(kind, blocks, sheet)
    other = STATIC if kind == VIDEO else VIDEO
    blocks += [
        cross_block(kind, a, sheet)
        for a in _winners(other, every, recent, context["win_roas"], picked)
    ]
    for block in blocks:
        if kind == STATIC:
            _with_live_offer(block, context.get("live_offer"))
    return {
        "kind": kind,
        "usual": usual,
        "columns": [{"key": k, "label": COLUMN_LABEL[k]} for k in columns_of(kind)],
        "winners": blocks,
    }


def _add_christmas_rows(kind: str, blocks: list[dict[str, Any]], sheet: dict[str, Any]) -> None:
    """A live offer version (type "christmas") for every ad of this kind made for the sale: on its
    winner's block, or on a block of its own (in place: the blocks are this answer's)."""
    by_creative = {b["creative"]: b for b in blocks}
    mine = [a for a in sheet["ads"] if brief_winners.kind_of(a) == kind]
    for ad_id in brief_winners.sale_made(mine, sheet["extras"]):
        a = next(x for x in mine if x["id"] == ad_id)
        block = by_creative.get(brief_winners.creative_key(a))
        if block is None:
            block = winner_block(kind, a, sheet, versions=())
            block["sale_only"] = True
            blocks.append(block)
        if not any(r["type"] == "christmas" for r in block["rows"]):
            block["rows"].insert(0, _row(kind, block["code"], CHRISTMAS[kind], None, 1))


def cross_block(kind: str, a: dict[str, Any], sheet: dict[str, Any]) -> dict[str, Any]:
    """A winner of the other kind with the one row this person makes from it."""
    block = winner_block(kind, a, sheet, versions=())
    v = CROSS_VERSIONS[kind]
    block["cross"] = True
    block["rows"] = [_row(kind, block["code"], v, _cross_words(v["type"], sheet, a), 3)]
    return block


def _cross_words(vtype: str, sheet: dict[str, Any], a: dict[str, Any]) -> str:
    extra = sheet["extras"].get(a["id"], {})
    if vtype == "motion_static":
        return f"On-screen text: {extra.get('headline') or 'the headline of the static'}."
    return (
        "Take the frame where the product fills the picture; the headline is the video's first "
        "on-screen line. Same print, no other fabric."
    )


def _with_live_offer(block: dict[str, Any], live_offer: str | None) -> None:
    """Every static changes its offer line to the live offer (decision 9, as the static sheet does);
    with no live offer saved yet, the cell says where to fill it in and Claude writes nothing."""
    block["live_offer"] = live_offer
    text = f"CHANGE → the live offer: {live_offer}" if live_offer else f"CHANGE → {NO_OFFER}"
    for row in block["rows"]:
        row["cells"]["offer"] = {"change": True, "text": text}


def columns_of(kind: str) -> tuple[str, ...]:
    return VIDEO_COLUMNS if kind == VIDEO else STATIC_COLUMNS


def pick_winners(kind: str, ads: list[dict[str, Any]], win_roas: float) -> list[dict[str, Any]]:
    """The winners of one kind among these rows alone (no other copies, no hand picks)."""
    return _winners(kind, ads, {a["id"]: a for a in ads}, win_roas, set())


def _winners(
    kind: str,
    every: list[dict[str, Any]],
    recent: dict[str, dict[str, Any]],
    win_roas: float,
    picked: set[str],
) -> list[dict[str, Any]]:
    """brief_winners.pick, P1 first, then by the creative's purchases."""
    found = brief_winners.pick(kind, every, recent, win_roas, picked)
    return sorted(found, key=lambda a: (priority(a, win_roas), -a["creative_total"]["purchases"]))


def priority(a: dict[str, Any], win_roas: float) -> int:
    """1 = start today (still winning this week), 2 = this week (winning over 30 days),
    3 = later."""
    if a.get("purchases_7d", 0) >= P1_PURCHASES_7D and (a.get("roas_7d") or 0) >= win_roas:
        return 1
    if (a.get("roas") or 0) >= win_roas:
        return 2
    return 3


# ------------------------------------------------------------------ video figures
def usual_rates(ads: list[dict[str, Any]]) -> dict[str, float | None]:
    """The account's usual (median) hook, hold and end rates over videos with enough impressions.
    Hook and hold are the sheet's (owner, 10 Dec 2026): watched 25% and ThruPlays, each ÷
    impressions."""
    videos = [a for a in ads if a.get("video") and (a.get("impressions") or 0) >= MIN_IMPRESSIONS]

    def median_of(values: list[float | None]) -> float | None:
        found = [float(v) for v in values if v is not None]
        # 2 decimals, as each ad's rate: rounding the usual one more would make an ad exactly at
        # the usual rate look below it.
        return round(statistics.median(found), 2) if found else None

    return {
        "hook_rate": median_of([sheet_hook(a) for a in videos]),
        "hold_rate": median_of([(a["video"] or {}).get("hold_rate") for a in videos]),
        "end_rate": median_of([end_rate(a) for a in videos]),
        "kept_rate": median_of([kept_after_hook(a) for a in videos]),
    }


def kept_after_hook(a: dict[str, Any]) -> float | None:
    """% of the people who watched 25% that watched to 95%: the hold, apart from the hook."""
    v = a.get("video") or {}
    out = 1.0
    for k in ("to_50", "to_75", "to_95"):
        if v.get(k) is None:
            return None
        out *= float(v[k]) / 100
    return round(out * 100, 2)


def sheet_hook(a: dict[str, Any]) -> float | None:
    """The sheet's hook rate of an ad row (watched 25% ÷ impressions); rows of before 10 Dec give
    it as hook_25."""
    v = a.get("video") or {}
    return v.get("sheet_hook_rate", v.get("hook_25"))


def end_rate(a: dict[str, Any]) -> float | None:
    """% of the people shown the video who watched to 95% of it."""
    v = a.get("video") or {}
    steps = [v.get(k) for k in ("hook_25", "to_50", "to_75", "to_95")]
    out = 1.0
    for s in steps:
        if s is None:
            return None
        out *= float(s) / 100
    return round(out * 100, 2)


def weak_points(a: dict[str, Any], usual: dict[str, float | None]) -> set[str]:
    """`hook` when the hook rate is below the usual one; `hold` when the hold rate is (or, while
    ThruPlays are not read yet, when fewer of those past the hook watch to the end)."""
    out: set[str] = set()
    hook = sheet_hook(a)
    if usual["hook_rate"] is not None and hook is not None and hook < usual["hook_rate"]:
        out.add("hook")
    hold = (a.get("video") or {}).get("hold_rate")
    if hold is not None and usual.get("hold_rate") is not None:
        if hold < float(usual["hold_rate"] or 0):
            out.add("hold")
        return out
    kept, usual_kept = kept_after_hook(a), usual.get("kept_rate")
    if usual_kept is not None and kept is not None and kept < usual_kept:
        out.add("hold")
    return out


LEAVE_STEPS = (("to_50", 25, 50), ("to_75", 50, 75), ("to_95", 75, 95))


def where_viewers_leave(a: dict[str, Any]) -> dict[str, Any] | None:
    """The step of the video most viewers leave at, in seconds when the length is known."""
    v = a.get("video") or {}
    found = [(100 - float(v[k]), lo, hi) for k, lo, hi in LEAVE_STEPS if v.get(k) is not None]
    if not found:
        return None
    leave, lo, hi = max(found)
    length = v.get("length_s")
    seconds = f"{round(length * lo / 100)}–{round(length * hi / 100)} sec" if length else None
    return {
        "from_pct": lo,
        "to_pct": hi,
        "leave_pct": round(leave),
        "seconds": seconds,
        "words": f"{seconds + ': ' if seconds else ''}{round(leave)}% leave between {lo}% and "
        f"{hi}% of the video",
    }


# ------------------------------------------------------------------ one winner
def winner_block(
    kind: str,
    a: dict[str, Any],
    sheet: dict[str, Any],
    versions: tuple[dict[str, Any], ...] | None = None,
) -> dict[str, Any]:
    """The winner's facts and its version rows (`versions`: the version types to make, all of this
    kind's by default)."""
    context, extra = sheet["context"], sheet["extras"].get(a["id"], {})
    code = str(a["code"]) if brief_winners.CODE.match(str(a.get("code") or "")) else str(a["id"])
    launch = context["launch"].get(a.get("product_line") or "") or {}
    made = made_versions(code, sheet["ads"])
    with_video = kind == VIDEO and a.get("video")
    leave = where_viewers_leave(a) if with_video else None
    weak = weak_points(a, sheet["usual"]) if with_video else set()
    total = a.get("creative_total") or {}
    return {
        "code": code,
        "creative": a.get("creative") or brief_winners.creative_key(a),
        "ad_id": a["id"],
        "name": a["name"],
        "status": a.get("status"),
        "picked": bool(a.get("picked")),
        "priority": priority(a, context["win_roas"]),
        "product": extra.get("product_title"),
        "campaign": a.get("campaign"),
        "ad_set": a.get("ad_set"),
        "ad_set_id": a.get("ad_set_id"),
        "landing_page": (context.get("links") or {}).get(a["id"]),
        "ads_manager": ADS_MANAGER.format(account=context["account_id"], ad=a["id"])
        if context.get("account_id")
        else None,
        "headline": extra.get("headline"),
        "primary_text": extra.get("primary_text"),
        "results": {
            "lifetime": _fig(a["lifetime"]["purchases"], a["lifetime"]["roas"]),
            "creative": _fig(total.get("purchases"), total.get("roas")) if total else None,
            "last_30": _fig(a.get("purchases"), a.get("roas")),
            "last_7": _fig(a.get("purchases_7d"), a.get("roas_7d")),
            "spend_30": a.get("spend"),
            "spend_30_change_pct": _change(a.get("spend"), a.get("prev_spend")),
            "roas_30_change_pct": _change(a.get("roas"), a.get("prev_roas")),
        },
        "hooks_tested": sheet["hooks"].get(brief_winners.product_of(extra) or "", 0),
        "funnel_ads": brief_winners.group_ids(a, sheet["ads"], sheet["extras"]),
        "video": _video_facts(a, sheet["usual"]) if a.get("video") else None,
        "weak": sorted(weak),
        "leave": leave,
        "made": sorted(made),
        "where_to_test": {
            "campaign": launch.get("test_campaign"),
            "ad_set": f"{code} | {kind} tests | {context['stamp']}",
            "graduates_to": launch.get("scale_campaign"),
        },
        "rows": version_rows(kind, code, extra, weak, leave, made, versions),
    }


def _change(value: float | None, base: float | None) -> float | None:
    """value against base in percent, 1 decimal; None without a base."""
    return None if value is None or not base else round((value / base - 1) * 100, 1)


def _fig(purchases: float | None, roas: float | None) -> dict[str, Any]:
    return {"purchases": round(purchases or 0), "roas": roas}


def _video_facts(a: dict[str, Any], usual: dict[str, float | None]) -> dict[str, Any]:
    """The sheet's hook and hold rate (named on the page), how many watch to the end, and the
    account's usual ones."""
    v = a.get("video") or {}
    return {
        "hook_rate": sheet_hook(a),
        "hold_rate": v.get("hold_rate"),
        "end_rate": end_rate(a),
        "avg_watch_s": v.get("avg_watch_s"),
        "length_s": v.get("length_s"),
        "usual_hook_rate": usual["hook_rate"],
        "usual_hold_rate": usual.get("hold_rate"),
        "usual_end_rate": usual["end_rate"],
    }


def made_versions(code: str, ads: list[dict[str, Any]]) -> set[str]:
    """The version ids already in Meta: ads whose code is this code plus a letter (CR396-C)."""
    prefix = f"{code}-".upper()
    return {
        str(a["code"]).upper() for a in ads if str(a.get("code") or "").upper().startswith(prefix)
    }


def version_rows(
    kind: str,
    code: str,
    extra: dict[str, Any],
    weak: set[str],
    leave: dict[str, Any] | None,
    made: set[str],
    versions: tuple[dict[str, Any], ...] | None = None,
) -> list[dict[str, Any]]:
    """One row per file to make, in the order the editor or designer works."""
    swaps = list(extra.get("swaps") or [])[:MOST_SWAPS]
    every = VIDEO_VERSIONS if kind == VIDEO else STATIC_VERSIONS
    chosen = every if versions is None else versions
    rows: list[dict[str, Any]] = []
    for v in chosen:
        letters = _letters(v["letter"], len(swaps)) if v["type"] == "print_swap" else [v["letter"]]
        for i, letter in enumerate(letters):
            words = _rule_words(v["type"], swaps[i] if swaps else None, leave, extra)
            row = _row(kind, code, v | {"letter": letter}, words, _order(kind, v, weak))
            row["in_meta"] = row["version_id"].upper() in made
            rows.append(row)
    rows.sort(key=lambda r: (r["order"], r["version_id"]))
    return rows


def _row(kind: str, code: str, v: dict[str, Any], words: str | None, order: int) -> dict[str, Any]:
    """One file to make."""
    vid = f"{code}-{v['letter']}"
    return {
        "item_id": f"{kind}:{vid}",
        "version_id": vid,
        "order": order,
        "type": v["type"],
        "label": v["label"],
        "cells": _cells(kind, v),
        "words_by": v["words_by"],
        "words": words,
        "needs": v["needs"],
        "sizes": v["sizes"],
        "file_name": _file_name(kind, vid, v),
        "in_meta": False,
    }


def _file_name(kind: str, vid: str, v: dict[str, Any]) -> str:
    tall = kind == VIDEO or v["type"] == "story"
    return f"{vid}_{'9x16' if tall else '4x5'}.{v['ext']}"


def _letters(first: str, swaps: int) -> list[str]:
    """Print swaps take A and B (none without another print in the collection)."""
    return ["A", "B"][:swaps] if first == "A" else [first]


def _order(kind: str, v: dict[str, Any], weak: set[str]) -> int:
    if kind == STATIC:
        return int(v["order"])
    if v["group"] == "later":
        return 3
    return 1 if v["group"] in weak else 2


def _cells(kind: str, v: dict[str, Any]) -> dict[str, dict[str, Any]]:
    change: dict[str, str] = v["change"]
    return {
        k: {
            "change": k in change and not change[k].startswith("KEEP"),
            "text": change.get(k, "KEEP"),
        }
        for k in columns_of(kind)
    }


def _rule_words(
    vtype: str, swap: str | None, leave: dict[str, Any] | None, extra: dict[str, Any]
) -> str | None:
    """The exact words Flowmerce fills itself; None for the rows Claude drafts."""
    if vtype == "print_swap":
        return f"Print to use: {swap}" if swap else None
    if vtype == "scene_change":
        where = leave["words"] if leave else "most viewers leave in the middle of the video"
        return (
            f"Where viewers leave: {where}. Replace that part with one quick close-up of the print "
            "or border and bring the price or 'machine washable' shot forward. Keep the first "
            "3 seconds, the voice and the end card."
        )
    if vtype == "lifestyle":
        place = "a made bed" if extra.get("is_bedding") else "a laid table"
        return f"The same product styled on {place} in a real home, natural light. Same text."
    if vtype == "story":
        return (
            "Same design and words; keep the text inside the middle of the picture (Stories "
            "cover the top and bottom)."
        )
    return None

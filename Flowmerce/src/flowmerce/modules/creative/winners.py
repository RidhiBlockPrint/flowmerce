"""Creative Strategist > Winners: one card per creative with what it sold, why, and where a video
lost its viewers (Creative redesign step 3, owner 22 Dec 2026; behind CREATIVE_WINNERS).

Copies of an ad are one card (creative_groups.py): their figures are added up and judged together by
the store's one winner / loser rule, so an ad run five times is not five small results. Creatives
with too little spend to judge are only counted.

A loser of the chosen dates may have sold well for months before them: `faded` finds those, so that
nobody drops an idea that worked (owner, 22 Dec 2026; behind CREATIVE_FADED).

Pure functions over what service.py has read. No Claude call. Nothing here fails: a tag nobody knows
stays empty, and a video too few people watched has no viewer figures.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from . import patterns, watch
from .agent_facts import marketplace
from .brief_winners import MIN_PURCHASES

JUDGED = ("winner", "average", "loser")
# Why it sold: the tags a card names, in this order.
WHY = (
    "hook_type",
    "visual_style",
    "offer",
    "audience",
    "product_type",
    "category",
    "print",
    "color",
)

Row = Mapping[str, Any]


def build(
    ads: Iterable[dict[str, Any]],
    rows: list[dict[str, Any]],
    creatives: Mapping[str, str],
    rule: dict[str, float],
) -> dict[str, Any]:
    """The page's cards, best sellers first, from the ads of `patterns.ad_performance`, the same
    period's ad-day rows and the creative of every ad."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ad in ads:
        groups[creatives[ad["adId"]]].append(ad)
    seen = watch.by_creative(rows, creatives)
    running = watch.running_ads(rows)
    posts = {str(r.get("ad_id") or ""): r.get("post_id") for r in rows}
    copies: dict[str, list[str]] = defaultdict(list)  # also those that did not run in these dates
    for ad_id, creative in creatives.items():
        copies[creative].append(ad_id)
    cards = [
        _card(group, rule, seen["videos"].get(creative), running, posts)
        | {"adIds": copies[creative]}  # for the video's notes (video_details.py); not sent
        for creative, group in groups.items()
    ]
    judged = [c for c in cards if c["verdict"] in JUDGED]
    judged.sort(key=_order)
    return {
        "cards": judged,
        "tooEarly": len(cards) - len(judged),
        "usual": seen["usual"],
    }


def losing(cards: Iterable[Row]) -> list[Row]:
    """The cards that lost in the chosen dates."""
    return [c for c in cards if c["verdict"] == "loser"]


def faded(
    cards: Iterable[Row], history: Iterable[Row], first_day: str, rule: Mapping[str, float]
) -> dict[str, dict[str, Any]]:
    """The losing cards that sold well before `first_day` (YYYY-MM-DD), by the card's ad: enough
    purchases to win, at break-even or better, all copies together. `history` holds the ad-day rows
    of those copies; its days from `first_day` on are not counted."""
    before: dict[str, dict[str, float]] = defaultdict(
        lambda: {"spend": 0.0, "purchases": 0.0, "value": 0.0}
    )
    for row in history:
        day = str(row.get("day") or "")[:10]
        if day and day < first_day:
            sums = before[str(row["ad_id"])]
            sums["spend"] += float(row.get("spend") or 0)
            sums["purchases"] += float(row.get("purchases") or 0)
            sums["value"] += float(row.get("purchase_value") or 0)
    out: dict[str, dict[str, Any]] = {}
    for card in losing(cards):
        copies = [before[i] for i in card["adIds"] if i in before]
        spend, purchases, value = (
            sum(s[k] for s in copies) for k in ("spend", "purchases", "value")
        )
        if spend and purchases >= MIN_PURCHASES and value / spend >= rule["breakeven_roas"]:
            out[card["adId"]] = {"purchases": round(purchases), "roas": round(value / spend, 2)}
    return out


def _order(card: Row) -> tuple[int, float, float]:
    """Winners by what they sold; the others by what was spent on them."""
    first = card["purchases"] if card["verdict"] == "winner" else card["spend"]
    return JUDGED.index(card["verdict"]), -first, -card["spend"]


def _card(
    ads: list[dict[str, Any]],
    rule: dict[str, float],
    video: Row | None,
    running: set[str],
    posts: Mapping[str, Any],
) -> dict[str, Any]:
    """One creative. Its picture, words and tags are those of the copy most was spent on."""
    lead = max(ads, key=lambda a: a["sums"]["spend"])
    sums = {k: sum(float(a["sums"][k]) for a in ads) for k in patterns.SUM_FIELDS}
    rates = patterns.rates(sums)
    tags = lead["tags"]
    known = {k: tags.get(k) for k in WHY}
    lead_first = [lead, *ads]
    pictures = (a["thumbnailUrl"] for a in lead_first)
    links = (watch.post_url(posts.get(a["adId"])) for a in lead_first)
    return {
        "adId": lead["adId"],
        "name": lead["name"],
        "copies": len(ads),
        "format": tags.get("format"),
        "thumbnailUrl": next(filter(None, pictures), None),
        "postUrl": next(filter(None, links), None),
        "productTitle": lead["productTitle"],
        "marketplace": marketplace(lead),
        "running": any(a["adId"] in running for a in ads),
        "verdict": patterns.verdict(sums, rule),
        "spend": round(sums["spend"], 2),
        "purchases": round(sums["purchases"]),
        "roas": rates["roas"],
        "cpa": rates["cpa"],
        "why": {k: v for k, v in known.items() if v and v != "other"},
        "tags": {
            **known,
            "hook_text": tags.get("hook_text"),
            # As on Ad tags: `product` may be a guess from the ad's link; the edit box must
            # not save that over "this ad shows a range" (an empty product_handle).
            "product_handle": tags.get("product_handle"),
            "product": tags.get("product"),
        },
        "checked": bool(tags.get("confirmed")) or tags.get("source") == "manual",
        "tagged": bool(tags.get("source")),
        "video": dict(video) if video else None,
    }

"""CRO Homepage ideas, "They do it, we don't" (owner, 12 Dec 2026; docs/plans/cro-homepage-ideas.md
section 14): ten things a homepage can do to sell, found in the sections the weekly homepage read
already stores, for our homepage and each watched brand.

The ten come from the competitor research of 12 Dec 2026 (13 homepages of the playbook's direct
competitors and Pottery Barn): an order-by date for delivery, a gift card, a gift guide, a styled
"shop the look", a heading on the first screen, the craft named near the top, a store rating, a
loyalty programme, a free gift over an amount and press mentions.

* `signals(sections)` (pure) gives, per signal, the words that showed it and the section they were
  in, or None. Every tick carries its own words, so a person can see why it was given.
* `gaps(views)` (pure) counts, per signal, which read brands show it and whether we do: the
  signals they show and we don't come first.

Limits: the read keeps the headings, buttons and the first 240 characters of each section's text,
so words further down a long section are not seen. "Near the top" means in the top bar or the first
TOP_SECTIONS sections: the HTML does not say how far down the screen a section sits.

Error strategy: nothing here fails or logs; a section without words simply shows nothing. The
answer is worked out when the page opens, from rows already read for the page (no extra query).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Final

from .homepage_offers import _is_products

TOP_SECTIONS: Final = 3  # "near the top": the top bar and this many sections after it
SNIPPET_BEFORE, SNIPPET_AFTER = 40, 70  # characters of context kept around the words found


@dataclass(frozen=True)
class Signal:
    """One thing a homepage can do. `where` is "any", "top" (top bar and first TOP_SECTIONS
    sections) or "first" (the first section after the top bar); `skip_products` leaves out
    product grids, whose stars and badges belong to one product."""

    key: str
    label: str
    hint: str
    pattern: re.Pattern[str] | None
    where: str = "any"
    skip_products: bool = False
    # one plain line on what we could do about it, shown on the card
    todo: str = ""


# Each word between "free" and "with": free shipping, delivery, returns, gift wrapping or a
# monogram is a service, not a gift (reviewer, 12 Dec 2026: "free express shipping with").
_GIFT_WORD = (
    r"(?!(?:shipping|delivery|returns?|exchanges?|gift\s+wrap\w*|wrapping|monogram\w*)\b)"
    r"[a-z][\w-]*\s+"
)
SIGNALS: Final[tuple[Signal, ...]] = (
    Signal(
        "order_by",
        "Christmas order-by date",
        "Shoppers buy sooner when they see the last day to order for delivery in time.",
        re.compile(
            r"\b(?:order|ship|place\s+(?:your\s+)?orders?)\s+by\s+(?:\d{1,2}/\d{1,2}\b"
            r"|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(?:st|nd|rd|th)?\b"
            r"|(?:mon|tues|wednes|thurs|fri|satur|sun)day\b)"
            r"|\border\s+by\s*:\s*\d{1,2}/\d{1,2}\b|\blast\s+day\s+to\s+(?:order|ship)\b"
            r"|\bshipping\s+cut[- ]?offs?\b|\bcut[- ]?off\s*(?::|date\b|for\b)"
            r"|\bshipping\s+deadlines?\b"
            r"|\b(?:arrive|delivered|delivery)\s+(?:by|before|in\s+time\s+for)\s+(?:christmas|xmas|the\s+holidays)\b"
            r"|\bin\s+time\s+for\s+(?:christmas|xmas|the\s+holidays)\b",
            re.I,
        ),
        # owner, 9 Dec 2026: no order-by date or Christmas delivery promise until a real date is
        # set from the shipping times (homepage_claude.DEADLINE_WORDS)
        todo="Not for us yet: we set no order-by date, so we promise no Christmas delivery.",
    ),
    Signal(
        "gift_card",
        "Gift card",
        "Late shoppers, and buyers who can't choose, can still give a gift.",
        re.compile(r"\b(?:e-?)?gift\s?cards?\b|\bgift\s+certificates?\b", re.I),
        todo="Show the gift card on the homepage and in the top bar.",
    ),
    Signal(
        "gift_guide",
        "Gift guide",
        "Helps buyers find a gift quickly, by person, price or occasion.",
        re.compile(
            r"\bgift\s+(?:guides?|shop|edit|ideas?)\b|\bgifts?\s+(?:for|under)\b|\bgifting\b"
            r"|\bholiday\s+gifts?\b|\bshop\s+(?:all\s+)?gifts\b",
            re.I,
        ),
        todo="Add a “Gifts” section with picks by price, for example under $50 and under $100.",
    ),
    Signal(
        "shop_look",
        "Shop the look",
        "Shoppers see a styled table or room and can buy every piece in it.",
        re.compile(r"\bshop\s+(?:the|this)\s+(?:look|table|room|set)\b|\bget\s+the\s+look\b", re.I),
        todo="Link each styled photo to the products in it.",
    ),
    Signal(
        "hero_heading",
        "Words on the first screen",
        "Visitors know at once what the brand sells, before they scroll.",
        None,
        where="first",
        todo="Put one short line on the main photo that says what we sell.",
    ),
    Signal(
        "craft_top",
        "Handmade story at the top",
        "How the products are made is what sets us apart; saying it early builds interest.",
        re.compile(
            r"\bhand[- ]?(?:block(?:ed)?|printed|made|crafted|painted|woven|stitched|drawn"
            r"|loomed)\b"
            r"|\bblock[- ]?print(?:ed|s|ing)?\b|\bartisans?\b|\bcraft(?:ed|smanship|speople)\b"
            r"|\bmade\s+(?:by\s+hand|in\s+india)\b",
            re.I,
        ),
        where="top",
        todo='Say "hand block printed" or "handmade" in the top bar or near the top.',
    ),
    Signal(
        "rating",
        "Store rating",
        "A star rating and review count makes new visitors trust the store.",
        re.compile(
            # "4.9/5" needs its decimal, so a date such as 1/5 is no rating.
            r"(?<![\d.])(?:[1-5]\.\d\s?/\s?5|[1-5](?:\.\d)?\s+out\s+of\s+5)\b"
            r"|\b\d[\d,.]*\s?k?\+?\s+(?:(?:5|five)[- ]star\s+|positive\s+|verified\s+)?reviews\b"
            # stars only with their number: five stars on a testimonial are one person's
            r"|\brated\s+[1-5]\.\d\b|(?<![\d.])[1-5]\.\d\s?(?:stars?\b|\u2605)",
            re.I,
        ),
        skip_products=True,
        todo="Show our review score and number of reviews near the top of the page.",
    ),
    Signal(
        "loyalty",
        "Rewards programme",
        "Points or perks bring buyers back for a second order.",
        # Ordinary words ("reward yourself", "the perks of linen", "talking points") are not a
        # programme: each needs a word that makes it one (reviewer, 12 Dec 2026).
        re.compile(
            r"\bloyalty\b|\brewards?\s+(?:program\w*|club|members?|points?)\b"
            r"|\bperks\s+(?:rewards?|program\w*|club|members?)\b|\brewards?\s+perks\b"
            r"|\b(?:earn|double|bonus|triple|\d+x)\s+(?:\d+%?\s+(?:in\s+)?)?(?:points|rewards)\b"
            r"|\bjoin\s+(?:our\s+)?(?:rewards|loyalty)\b",
            re.I,
        ),
        todo="Think about a rewards programme. This is a bigger job: it needs a Shopify app.",
    ),
    Signal(
        "free_gift",
        "Free gift with an order",
        "A small free gift can make orders bigger without a bigger discount.",
        re.compile(
            rf"\bfree\s+(?:{_GIFT_WORD}){{1,4}}with\s+(?:any|every|your|a|orders?|purchases?)\b"
            r"|\bgifts?\s+with\s+(?:any\s+)?purchase\b|\bfree\s+gifts?\b(?!\s+wrap)",
            re.I,
        ),
        todo="Try a free gift (for example a napkin set) over an order amount.",
    ),
    Signal(
        "press",
        "Press mentions",
        "Magazine and newspaper names make the brand look trusted.",
        re.compile(
            r"\bas\s+seen\s+(?:in|on)\b|\bfeatured\s+(?:in|on)\b(?!\s+(?:our|this|the\s+shop)\b)"
            r"|\brecogni[sz]ed\s+by\b"
            r"|\bin\s+the\s+press\b",
            re.I,
        ),
        todo="If we have been in a magazine, show its name or logo on the homepage.",
    ),
)


def _snippet(part: str, m: re.Match[str]) -> str:
    """The words found with a little of what stands around them, on one line (pure)."""
    start, end = max(0, m.start() - SNIPPET_BEFORE), min(len(part), m.end() + SNIPPET_AFTER)
    text = " ".join(part[start:end].split())
    return ("\u2026" if start else "") + text + ("\u2026" if end < len(part) else "")


def _parts(section: dict[str, Any]) -> list[str]:
    """A section's words: its text first, then its headings and buttons (pure)."""
    parts = [str(section.get("text") or "")]
    parts += [str(h) for h in section.get("headings") or []]
    parts += [str(b) for b in section.get("buttons") or []]
    return [p for p in parts if p.strip()]


def _found(i: int, section: dict[str, Any], words: str) -> dict[str, Any]:
    return {
        "words": words,
        "at": i + 1,  # the section's place on the page, as the page numbers them
        "top_bar": section.get("role") == "top_bar",
    }


def _in_scope(signal: Signal, section: dict[str, Any], order: int) -> bool:
    """Whether a section (the `order`-th one after the top bar, from 0; the top bar is -1, so
    always "near the top") is looked at (pure)."""
    if signal.skip_products and _is_products(section):
        return False
    return signal.where != "top" or order < TOP_SECTIONS


def signals(sections: list[dict[str, Any]]) -> dict[str, dict[str, Any] | None]:
    """Each signal's words and place on one homepage, or None when it is not shown (pure)."""
    out: dict[str, dict[str, Any] | None] = {s.key: None for s in SIGNALS}
    order: list[int] = []  # for each section, its place after the top bar (top bar: -1)
    n = 0
    for s in sections:
        if s.get("role") == "top_bar":
            order.append(-1)
        else:
            order.append(n)
            n += 1
    first = next((i for i, s in enumerate(sections) if s.get("role") != "top_bar"), None)
    if first is not None:
        heads = [str(h) for h in sections[first].get("headings") or [] if str(h).strip()]
        if heads:
            out["hero_heading"] = _found(first, sections[first], " ".join(heads[0].split()))
    for signal in SIGNALS:
        if signal.pattern is None:
            continue
        for i, s in enumerate(sections):
            if not _in_scope(signal, s, order[i]):
                continue
            hit = next(((p, m) for p in _parts(s) if (m := signal.pattern.search(p))), None)
            if hit:
                out[signal.key] = _found(i, s, _snippet(*hit))
                break
    return out


def gaps(views: list[dict[str, Any]]) -> dict[str, Any]:
    """Per signal, the read brands that show it and whether we do, from the site views of the
    Homepage ideas answer (pure). Order: what they show and we don't (most brands first), then what
    both show, then ours alone, then what nobody shows. Only sites read successfully count."""
    ours = next((v for v in views if v.get("is_ours")), None)
    ours_read = bool(ours and ours.get("status") == "read")
    theirs = [v for v in views if not v.get("is_ours") and v.get("status") == "read"]
    rows: list[tuple[tuple[int, int, int], dict[str, Any]]] = []
    for n, signal in enumerate(SIGNALS):
        brands = [
            {"site": v["site"], **found}
            for v in theirs
            if (found := (v.get("signals") or {}).get(signal.key))
        ]
        mine = (ours.get("signals") or {}).get(signal.key) if ours and ours_read else None
        if brands and mine is None:
            group = 0
        elif brands:
            group = 1
        elif mine is not None:
            group = 2
        else:
            group = 3
        row = {
            "key": signal.key,
            "label": signal.label,
            "hint": signal.hint,
            "todo": signal.todo,
            "ours": mine,
            "brands": brands,
            "gap": group == 0 and ours_read,
        }
        rows.append(((group, -len(brands), n), row))
    ordered = [row for _, row in sorted(rows, key=lambda x: x[0])]
    return {
        "rows": ordered,
        "read": len(theirs),
        "ours_read": ours_read,
        "gaps": sum(1 for r in ordered if r["gap"]),
        "weeks": sorted({str(v.get("week_start")) for v in theirs if v.get("week_start")}),
    }

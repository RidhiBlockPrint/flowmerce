"""The offer and claims guard: what an ad's words may claim (owner, 17 Dec 2026; Meta Ads phase 3,
docs/plans/ads-claims-guard.md).

One list of claims for every place Flowmerce writes or reads ad words: Creative's version briefs,
the Creative agent's ideas, Ads > Today and Ads > Checks (live ads), and CRO's homepage ideas.
Each claim is found by its words. A claim the owner has confirmed for a brand (ticked on
Ads > Rules, `flowmerce.ads_offer_facts.claims`) may be said; any other is a problem a person must
fix. A delivery-date promise can never be confirmed here: it waits for a real date from the
shipping times (owner, 9 Dec 2026).

Pure: no reads, no network. Which claims are confirmed is passed in, so a test needs no database.
Errors: none raised; unknown keys in a confirmed list are ignored.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class Claim:
    """A claim an ad might make, how its words are found, and whether it may be confirmed."""

    key: str
    label: str
    words: re.Pattern[str]
    confirmable: bool = True
    why_locked: str = ""


# Always allowed: product facts the owner confirmed (memory: confirmed ad claims, 9 Dec 2026).
ALWAYS_ALLOWED: Final = (
    "100% cotton",
    "hand block printed in Jaipur",
    "machine washable",
    "quilts only: pre-washed, reversible, vacuum-packed",
    "every print is made to order and sent",
)

# A date, weekday, month, holiday or a blank to fill in ("Dec __", "[date]"): "arrive by phone",
# "in order by price" or "delivered by DHL" are not promises (CRO reviewer, 16 Dec 2026).
_WHEN: Final = (
    r"(?:(?:the\s+)?\d{1,2}(?:st|nd|rd|th)?\b|\[|_"
    r"|(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?"
    r"|(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|christmas\b|xmas\b|the\s+holidays?\b"
    r"|thanksgiving\b|hanukkah\b|new\s+year"
    # Reviewer, 17 Dec 2026: relative days are dates too ("ships by tomorrow").
    r"|today\b|tonight\b|tomorrow\b|(?:next|this)\s+week(?:end)?\b|the\s+weekend\b)"
)
# How long delivery takes is a promise too (every print is made to order): "arrives in 5 days",
# "delivered in 7-10 business days", "delivered next week" (reviewer, 17 Dec 2026). A dispatch time
# ("ships within 3 days") is not a delivery promise (CRO reviewer, 16 Dec 2026).
_DURATION: Final = (
    r"|\b(?:arrive[sd]?|deliver(?:s|ed|y)?|get\s+it)\s+(?:in|within)\s+"
    r"(?:\d+|a|one|two|three|four|five|six|seven|ten)(?:\s*(?:-|–|to)\s*\d+)?\s*"
    r"(?:business\s+|working\s+)?(?:days?|hours?|weeks?)\b"
    r"|\b(?:arrive[sd]?|deliver(?:s|ed|y)?|ship(?:s|ped)?|get\s+it)\s+"
    r"(?:today|tonight|tomorrow|(?:next|this)\s+week)\b"
)
# Moved here from cro/homepage_claude.py (17 Dec 2026) so CRO and Ads judge dates alike.
DATE_PROMISE: Final = re.compile(
    r"\b(?:order|ship|shop)-by\b|\bship\s+by\s+date\b"
    r"|\b(?:order|shop|buy|ship(?:s|ped)?|arrive[sd]?|deliver(?:s|ed|y)?|get\s+it)\s+(?:by|before)\s+"
    + _WHEN
    + r"|\b(?:arrive[sd]?|deliver(?:s|ed|y)?|ship(?:s|ped)?|get\s+it|ready)\s+in\s+time\b"
    r"|\bin\s+time\s+for\s+(?:christmas|xmas|the\s+holidays?|thanksgiving|hanukkah)\b"
    r"|\blast\s+(?:day|date|chance)\s+to\s+(?:order|ship|buy)\b"
    r"|\blast\s+(?:shipping|order(?:ing)?|delivery)\s+(?:day|date)\b"
    r"|\bdeadlines?\b|\bcut[\s-]?off\s+date\b"
    r"|\b(?:christmas|xmas|holiday|shipping|order|delivery)\s+cut[\s-]?offs?\b"
    r"|\bchristmas\s+delivery\b|\bbefore\s+christmas\b" + _DURATION,
    re.I,
)

# The claims in the owner's notes that are not confirmed yet (17 Dec 2026), in the order Rules
# lists them. A new claim to watch is one new entry here.
CLAIMS: Final = (
    Claim(
        "hand_quilted",
        "Hand-quilted or hand-stitched",
        re.compile(r"hand[\s-]*(quilt|stitch)", re.I),
    ),
    Claim(
        "customer_count",
        'A customer count ("10,000 happy customers")',
        re.compile(
            r"\b\d[\d,.]*\s*k?\+?\s*(happy\s+)?(customers|buyers|shoppers|homes)\b|"
            r"\b(thousands|hundreds|millions)\s+of\s+(happy\s+)?(customers|buyers|shoppers|homes)\b",
            re.I,
        ),
    ),
    Claim(
        "free_shipping",
        'Free shipping ("free US shipping")',
        re.compile(
            r"free\s+((us|usa|uk|worldwide|express|fast)\s+)?(shipping|delivery)|"
            r"ships?\s+(for\s+)?free",
            re.I,
        ),
    ),
    Claim(
        "no_customs",
        "No customs fees or duties",
        re.compile(r"\bcustoms\b|duty[\s-]*free|\bno\s+(import\s+)?(duties|duty)\b", re.I),
    ),
    Claim(
        "discount_46_45",
        "46% or 45% off a product",
        re.compile(r"\b4[56]\s?(?:%|percent\b)", re.I),
    ),
    # "4.9/5" or "4.9 stars" is a rating; "Card 4/5" (a carousel card) is not.
    Claim(
        "reviews",
        "Reviews, star ratings or customer quotes",
        re.compile(
            r"[★⭐]|\breview(s|ed)?\b|\brated\b|\btestimonials?\b|\b\d\.\d\s*(/\s*5\b|stars?\b)|"
            r"\b\d\s+stars?\b|out\s+of\s+5\s+stars|customers?\s+(say|said|love|rave)",
            re.I,
        ),
    ),
    Claim(
        "date_promise",
        'An order-by date or a delivery promise ("arrives before Christmas")',
        DATE_PROMISE,
        confirmable=False,
        why_locked="No delivery date is set from the shipping times yet (owner, 9 Dec 2026).",
    ),
)
BY_KEY: Final = {c.key: c for c in CLAIMS}


def unconfirmed(words: str, confirmed: Collection[str] = (), live_offer: str = "") -> list[Claim]:
    """The claims `words` makes that are not confirmed for the brand, in CLAIMS order. A claim that
    cannot be confirmed counts even when its key is in `confirmed`. A discount the live offer
    itself gives ("45% off" while the live offer says 45%) is the offer, not a claim."""
    return [
        c
        for c in CLAIMS
        if c.words.search(words or "")
        and not (c.confirmable and c.key in confirmed)
        and not _is_live_offer(c, words, live_offer)
    ]


def _is_live_offer(c: Claim, words: str, live_offer: str) -> bool:
    if c.key != "discount_46_45" or not live_offer:
        return False
    offered = {_pct(m) for m in c.words.findall(live_offer)}
    said = {_pct(m.group()) for m in c.words.finditer(words)}
    return bool(said) and said <= offered


def _pct(text: str) -> str:
    return re.sub(r"\D", "", text)


def problems(words: str, confirmed: Collection[str] = (), live_offer: str = "") -> list[str]:
    """One line per unconfirmed claim, in the words a person reads on a brief or a card."""
    return [
        f"Says {c.label[:1].lower()}{c.label[1:]}: {_not_ok(c)}"
        for c in unconfirmed(words, confirmed, live_offer)
    ]


def _not_ok(c: Claim) -> str:
    return "not allowed until a delivery date is set." if not c.confirmable else "not confirmed."


def confirmed_keys(marks: object) -> frozenset[str]:
    """The confirmable claim keys ticked in a stored {key: true} mark; anything else is ignored."""
    if not isinstance(marks, dict):
        return frozenset()
    return frozenset(
        k for k, v in marks.items() if v is True and k in BY_KEY and BY_KEY[k].confirmable
    )


def allowed_lines(confirmed: Collection[str] = ()) -> list[str]:
    """What a writer may claim: the always-allowed facts plus the brand's confirmed claims."""
    ok = confirmed_keys(dict.fromkeys(confirmed, True))
    return [*ALWAYS_ALLOWED, *(c.label for c in CLAIMS if c.key in ok)]


def forbidden_lines(confirmed: Collection[str] = ()) -> list[str]:
    """What a writer must never claim for the brand: every claim not confirmed."""
    return [c.label for c in CLAIMS if not (c.confirmable and c.key in confirmed)]

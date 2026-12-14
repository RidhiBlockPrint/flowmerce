"""Claude drafts the exact words of one winner's brief rows (owner, 9 Dec 2026, Phase 2).

Only the rows whose words a person must write (`words_by == "claude"`: new hooks, the first-shot
idea, the gift voiceover, the short-cut line, headlines, carousel card texts) are sent, with the
winner's current words and figures. Nothing is sent for rows already approved.

The claims guard runs twice: the prompt lists what may and may not be said, and every drafted line
is checked here afterwards (`problems`). A line that fails a check is still shown, as a draft with
its problem named, so a person fixes it before approving; nothing is approved by Claude.

Cost: one call per winner, recorded under WORDS_KIND; the service holds each brand to
WEEKLY_CAP_USD a week on top of the shared Claude budget (`seo/services/ai_budget.py`).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date
from typing import Any

from ..ads.metrics import stale_offer_reasons

WORDS_KIND = "creative_version_words"
WEEKLY_CAP_USD = 3.0  # per brand (owner, 9 Dec 2026)
# Work-lists decision 7 (10 Dec 2026): the first week writes the whole list once, so it gets $6;
# from Monday 14 Dec it is $3 again, and new rows cost cents.
FIRST_WEEK_CAP_USD = 6.0
FIRST_WEEK_ENDS = date(2026, 12, 13)


def weekly_cap(today: date) -> float:
    """The brand's weekly allowance for brief words and ad texts on `today`."""
    return FIRST_WEEK_CAP_USD if today <= FIRST_WEEK_ENDS else WEEKLY_CAP_USD
EFFORT = "low"
MAX_TOKENS = 6000
MAX_WORDS_CHARS = 1500

BRAND_NAME = {"ridhi": "Ridhi", "cpc": "Cotton Print Club"}

# Confirmed by the owner (memory: confirmed ad claims, 9 Dec 2026).
ALLOWED_CLAIMS = (
    "100% cotton",
    "hand block printed in Jaipur",
    "machine washable",
    "quilts only: pre-washed, reversible, vacuum-packed",
    "every print is made to order and sent",
)
# Not confirmed: never written, and caught again after the call.
UNCONFIRMED = {
    "hand-quilted / hand-stitched": re.compile(r"hand[\s-]*(quilt|stitch)", re.I),
    # Reviewer, 9 Dec 2026: "Delivered before Christmas", "in time for the holidays", "Ships by
    # Dec 20" slipped through the first version; a delivery promise is any arrive/deliver/ship/get
    # it + by/before/in time, or "in time for" a holiday.
    "an order-by date or Christmas delivery promise": re.compile(
        r"order\s+by|shop\s+before|"
        r"(arrive[sd]?|deliver(s|ed|y)?|ship(s|ped)?|get\s+it)\s+(by|before|in\s+time)|"
        r"in\s+time\s+for\s+(christmas|xmas|the\s+holidays?|thanksgiving|hanukkah)|"
        r"for\s+christmas\s+delivery|before\s+christmas",
        re.I,
    ),
    "free shipping or no customs fees": re.compile(
        r"free\s+((us|usa|uk|worldwide|express|fast)\s+)?(shipping|delivery)|ships?\s+(for\s+)?free|"
        r"customs|duty[\s-]*free",
        re.I,
    ),
    "a customer count": re.compile(
        r"\b\d[\d,.]*\s*k?\+?\s*(happy\s+)?(customers|buyers|shoppers|homes)\b|"
        r"\b(thousands|hundreds|millions)\s+of\s+(happy\s+)?(customers|buyers|shoppers|homes)\b",
        re.I,
    ),
    # "4.9/5" or "4.9 stars" is a rating; "Card 4/5" (a carousel card) is not.
    "a review or quote": re.compile(
        r"[★⭐]|\breview(s|ed)?\b|\brated\b|\btestimonials?\b|\b\d\.\d\s*(/\s*5\b|stars?\b)|"
        r"\b\d\s+stars?\b|out\s+of\s+5\s+stars|customers?\s+(say|said|love|rave)",
        re.I,
    ),
}

WORDS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["rows"],
    "properties": {
        "rows": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["version_id", "words"],
                "properties": {"version_id": {"type": "string"}, "words": {"type": "string"}},
            },
        }
    },
}

WHAT_TO_WRITE = {
    "hook_text": "the new on-screen text for the first 3 seconds: one short line, at most 8 words, "
    "a different angle from the winner's current opening.",
    "hook_voiceover": "the new FIRST spoken line (the rest of the voiceover stays): one sentence, "
    "at most 12 words, said naturally; the same words show on screen.",
    "hook_first_shot": "the new opening shot (0-3 sec) for the editor: one or two sentences "
    "describing what the camera shows, using the same product.",
    "gift_voiceover": "a full new voiceover script with a gift angle, 35-55 words, spoken by one "
    "woman in a warm, natural voice, ending with the price exactly as the winner "
    "states it (no price if the winner states none).",
    "short_cut": "the one spoken line for the 8-10 sec cut: the winner's first sentence shortened "
    "plus the price line, at most 20 words.",
    "headline": "a new headline for the same photo: at most 8 words, a different angle from the "
    "current headline.",
    "christmas": "the words of this same ad with the sale it was made for taken out: every Black "
    "Friday, Thanksgiving or Cyber Monday line and sale code becomes the live offer exactly as "
    "given below (no offer if none is given); keep the message and product facts; the same "
    "length or shorter.",
    "carousel": "the text of 5 carousel cards, one line each, written as 'Card 1: …' to "
    "'Card 5: …': card 1 = the winner's message, 2-4 = the print, the craft, the "
    "care, card 5 = the offer exactly as the winner states it (or 'Shop the "
    "collection').",
    # The media buyer's plan, step 1 (owner, 10 Dec 2026): a live ad's text that names a sale that
    # is over.
    "primary_text": "the new primary text for this same live ad: keep its message, product facts "
    "and prices exactly; take out every word about a sale that is over (Black Friday, Cyber "
    "Monday, Thanksgiving), every sale code and any discount above the highest live one; where "
    "the old offer stood, write the live offer "
    "exactly as given, or no offer if none is given; no longer than the current text.",
    # Step 4, the copy test (owner, 10 Dec 2026): the same winning video or image with three new
    # primary texts, A led by the offer, B by the benefits, C by a story, as the sheet's examples.
    "copy_offer": "Text A of a copy test, a new primary text for this same winning ad, led by the "
    "offer: the live offer exactly as given (or the price exactly as the winner states it when no "
    "offer is given), then one or two product facts; 20-45 words.",
    "copy_benefits": "Text B of a copy test, led by the benefits: three or four short product "
    "facts, then the price exactly as the winner states it; 20-45 words.",
    # Owner, 10 Dec 2026: a scene in the brand's voice, never an invented "I"/"my sister" moment
    # that a shopper would read as a real customer's.
    "copy_story": "Text C of a copy test, led by a short scene in the brand's voice: a moment at "
    "the table (hosting, a guest asking where it is from, a gift), told about the table or to the "
    "shopper as 'you', never as 'I', 'my' or 'me' and never as a customer's own story or review; "
    "then the product and the price exactly as the winner states it; 20-45 words.",
}

# A first-person ad text reads as a customer's own story, which no customer told (10 Dec 2026).
FIRST_PERSON = re.compile(r"\bI(?:['’](?:m|ve|d|ll))?\b|(?i:\b(?:my|me|mine|myself)\b)")
FIRST_PERSON_PROBLEM = (
    "Told as a customer's own story (I, my, me): no customer told it. Tell it as a scene "
    "or to 'you'."
)


def first_person_problems(words: str) -> list[str]:
    """The problem line when an ad text speaks as "I"; empty otherwise."""
    return [FIRST_PERSON_PROBLEM] if FIRST_PERSON.search(words) else []


SYSTEM = (
    "You write the exact words for new versions of a winning Meta ad for a home-textile brand "
    "whose customers are US women aged 30-65. Each version changes ONE thing; you only write the "
    "words of that one thing. Plain, warm, specific American English; no hashtags, no emojis, no "
    "exclamation marks, no ALL CAPS words.\n"
    "Only these product claims may be used: " + "; ".join(ALLOWED_CLAIMS) + ".\n"
    "Never write: hand-quilted or hand-stitched; any order-by date, deadline or promise that an "
    "order arrives by Christmas or by any date; free shipping; customs or duty; a number of "
    "customers; reviews, star ratings or quotes; Black Friday, Cyber Monday, Thanksgiving or any "
    "sale code. Prices and discounts only exactly as the winner's current words or the live offer "
    "given below state them; never invent or change one."
)


def prompt(brand: str, block: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    """The request for one winner: its facts and current words, then the rows to write."""
    r = block["results"]
    lines = [
        f"Brand: {BRAND_NAME.get(brand, brand)}.",
        f"Winning ad: {block['name']} (code {block['code']}).",
        f"Product: {block.get('product') or 'see the ad name'}.",
        f"Results: lifetime {r['lifetime']['purchases']} purchases at ROAS "
        f"{_x(r['lifetime']['roas'])}; last 7 days {r['last_7']['purchases']} at "
        f"{_x(r['last_7']['roas'])}.",
        f"Current headline: {block.get('headline') or '(none)'}",
        f"Current primary text: {block.get('primary_text') or '(none)'}",
    ]
    if block.get("video"):
        v = block["video"]
        lines.append(
            f"Video: hook rate {v.get('hook_rate')}% (usual {v.get('usual_hook_rate')}%), "
            f"watched to the end {v.get('end_rate')}% (usual {v.get('usual_end_rate')}%)."
        )
    if block.get("leave"):
        lines.append(f"Where viewers leave: {block['leave']['words']}.")
    if block.get("live_offer"):
        lines.append(f"Live offer (write it exactly like this): {block['live_offer']}")
    if block.get("max_offer_pct"):
        lines.append(f"Highest live discount: {block['max_offer_pct']:g}%. Never offer more.")
    if block.get("rewrite"):  # a text written again because its check found problems
        old = block["rewrite"]
        lines.append(f"An earlier text was turned down: {old['text']}")
        lines.append("Why: " + " ".join(old["problems"]) + " Write a new one without these.")
    lines.append("")
    lines.append("Write the words for each of these versions (version_id: what to write):")
    lines += [f"- {row['version_id']}: {WHAT_TO_WRITE[row['type']]}" for row in rows]
    lines.append("Return one entry per version_id above, nothing else.")
    return "\n".join(lines)


def _x(roas: float | None) -> str:
    return f"{roas:.2f}" if roas is not None else "-"


def draft(
    brand: str,
    block: dict[str, Any],
    rows: list[dict[str, Any]],
    today: date,
    call: Callable[..., tuple[dict[str, Any], str]],
) -> dict[str, dict[str, Any]]:
    """{version_id: {"words", "problems"}} for the rows asked; a row Claude left out is missing.
    `call` is `claude._structured` (passed in so tests use a fake)."""
    out, _model = call(
        SYSTEM, prompt(brand, block, rows), WORDS_SCHEMA, EFFORT, max_tokens=MAX_TOKENS
    )
    asked = {row["version_id"] for row in rows}
    drafted: dict[str, dict[str, Any]] = {}
    for item in out.get("rows") or []:
        vid = str(item.get("version_id") or "")
        words = str(item.get("words") or "").strip()[:MAX_WORDS_CHARS]
        if vid in asked and words:
            drafted[vid] = {"words": words, "problems": problems(words, block, today)}
    return drafted


def problems(words: str, block: dict[str, Any], today: date) -> list[str]:
    """What a person must fix before approving: an unconfirmed claim, an old sale word, or a price
    or discount the winner's own words do not state. A discount above the block's max_offer_pct
    (the brand's highest live discount, 10 Dec 2026) is a problem even when the old words had it;
    without one, only a discount above 100% is."""
    found = [f"Says {name}: not confirmed." for name, rx in UNCONFIRMED.items() if rx.search(words)]
    ceiling = block.get("max_offer_pct") or 100
    found += [r if r.endswith(".") else f"{r}." for r in stale_offer_reasons(words, today, ceiling)]
    known = (
        f"{block.get('headline') or ''} {block.get('primary_text') or ''} {block.get('name')} "
        f"{block.get('live_offer') or ''}"
    )
    # A comma counts only between thousands ("$1,299"), so "$97, free" reads as $97 (10 Dec 2026).
    for figure in re.findall(r"\$\s?\d+(?:,\d{3})*(?:\.\d{2})?|\d{1,3}\s?%", words):
        if figure.startswith("100") and "%" in figure:
            continue  # 100% cotton
        if figure.replace(" ", "") not in known.replace(" ", ""):
            found.append(f"{figure.strip()} is not in the winner's own words: check it.")
    return found

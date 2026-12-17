"""Brand-rule warnings for one Instagram post (plan section 2.4). Warnings only: they never block.

Every word a post uses is checked (hook, script, voiceover, on-screen text, caption): spoken words
make claims too. The claims and the order-by / delivery-promise wording come from the one shared
list, ads/claims_guard.py; the claims a brand may make are those ticked on Ads > Rules, read the way
Creative reads them. While the Ads claims guard is off, or that list cannot be read (Ads logs it),
nothing counts as confirmed: the check then warns more, never "all clear".

Customer quotes and reviews (owner's decision 10): a gentle warning a "Read" tick clears.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from typing import Any, Final

from ..ads import claims_guard

WORD_FIELDS: Final = ("hook", "script", "voiceover", "on_screen_text", "caption")
MAX_HASHTAGS: Final = 5  # Instagram's cap (the playbook, see docs/plans/instagram-calendar.md)
HASHTAG: Final = re.compile(r"#\w+")
QUOTE_TEXT: Final = "Customer quote or review: make sure it is real and you have their permission."


def warnings(post: Mapping[str, Any], confirmed: Collection[str]) -> list[dict[str, str]]:
    """Every brand-rule warning for the post, each {key, text}; a key is stable, so a "Read" tick
    can be stored against it."""
    words = "\n".join(str(post.get(f) or "") for f in WORD_FIELDS)
    out = [_claim_warning(c) for c in claims_guard.unconfirmed(words, confirmed)]
    tags = len(HASHTAG.findall(f"{post.get('hashtags') or ''} {post.get('caption') or ''}"))
    if tags > MAX_HASHTAGS:
        out.append(
            {"key": "hashtags", "text": f"{tags} hashtags: Instagram allows {MAX_HASHTAGS}."}
        )
    if post.get("ai_media") and not post.get("ai_label_on"):
        out.append({"key": "ai_label", "text": "AI-made media: switch Instagram's AI label on."})
    if post.get("ai_media") and not post.get("products"):
        out.append(
            {
                "key": "ai_product",
                "text": "AI-made media must show real catalogue products: pick the product(s).",
            }
        )
    return out


def open_warnings(post: Mapping[str, Any], confirmed: Collection[str]) -> list[dict[str, str]]:
    """The warnings nobody has ticked "Read" yet."""
    read = set(post.get("read_warnings") or [])
    return [w for w in warnings(post, confirmed) if w["key"] not in read]


def confirmed_for(brand: str) -> frozenset[str]:
    """The claims confirmed for the brand on Ads > Rules; empty while the guard is off or the list
    cannot be read (Ads logs why)."""
    from ..ads import service as ads_service

    return ads_service.confirmed_claims(brand)


def _claim_warning(c: claims_guard.Claim) -> dict[str, str]:
    if c.key == "reviews":
        return {"key": "claim:reviews", "text": QUOTE_TEXT}
    why = "never allowed until a delivery date is set" if not c.confirmable else "not confirmed"
    return {"key": f"claim:{c.key}", "text": f"{c.label}: {why}."}

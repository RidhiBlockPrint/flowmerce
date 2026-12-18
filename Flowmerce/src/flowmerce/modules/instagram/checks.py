"""Brand-rule warnings for one Instagram post (plan section 2.4). Warnings only: they never block.

Every word a post uses is checked (hook, script, voiceover, on-screen text, caption): spoken words
make claims too. The claims and the order-by / delivery-promise wording come from the one shared
list, ads/claims_guard.py; the claims a brand may make are those ticked on Ads > Rules, read the way
Creative reads them. While the Ads claims guard is off, or that list cannot be read (Ads logs it),
nothing counts as confirmed: the check then warns more, never "all clear".

Customer quotes and reviews (owner's decision 10): a gentle warning a "Read" tick clears.

Part 2 (docs/plans/instagram-creators.md, 2.4): the same claim check runs on the team's message
templates (text_warnings), and the agreement and the brief are checked for the parts a barter
agreement needs (brief_gaps).
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from typing import Any, Final

from ..ads import claims_guard

WORD_FIELDS: Final = ("hook", "script", "voiceover", "on_screen_text", "caption", "pinned_comment")
# Each Story frame's public words (owner, 18 Dec 2026; sheet-gaps plan); its picture note is not.
FRAME_WORDS: Final = ("text", "sticker")
MAX_HASHTAGS: Final = 5  # Instagram's cap (the playbook, see docs/plans/instagram-calendar.md)
HASHTAG: Final = re.compile(r"#\w+")
QUOTE_TEXT: Final = "Customer quote or review: make sure it is real and you have their permission."


def warnings(post: Mapping[str, Any], confirmed: Collection[str]) -> list[dict[str, str]]:
    """Every brand-rule warning for the post, each {key, text}; a key is stable, so a "Read" tick
    can be stored against it."""
    words = "\n".join([*(str(post.get(f) or "") for f in WORD_FIELDS), *_frame_words(post)])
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


def _frame_words(post: Mapping[str, Any]) -> list[str]:
    frames = post.get("story_frames")
    if not isinstance(frames, list):
        return []
    return [str(f.get(k) or "") for f in frames if isinstance(f, Mapping) for k in FRAME_WORDS]


def text_warnings(text: str, confirmed: Collection[str]) -> list[dict[str, str]]:
    """The claim and order-by warnings for any free text (part 2's message templates, plan 2.4):
    the same shared list as a post's words."""
    return [_claim_warning(c) for c in claims_guard.unconfirmed(text, confirmed)]


# What the agreement and the brief must say (plan 2.4), each with the words that show it is there.
# A part missing is a warning only. "Positive" is never asked for: the creator's opinion is honest.
BRIEF_PARTS: Final = (
    ("gift", "Say what is sent.", re.compile(r"\{product\}|\bgift", re.I)),
    (
        "optional",
        "Say posting is optional (hoped for, never owed).",
        re.compile(r"optional|no obligation|only if you", re.I),
    ),
    (
        "disclosure",
        "Ask for disclosure in the post itself.",
        re.compile(r"#gifted|#ad\b|disclos", re.I),
    ),
    ("label", "Ask for Instagram's Paid partnership label.", re.compile(r"paid partnership", re.I)),
    ("honest", "Ask for an honest opinion.", re.compile(r"\bhonest", re.I)),
    ("reshare", "Ask to reshare with credit.", re.compile(r"reshare|repost", re.I)),
    (
        "ad_code",
        "Ads only through a partnership-ad code, for a stated period, at no fee.",
        re.compile(r"(?=.*partnership[- ]ad code)(?=.*no fee)", re.I | re.S),
    ),
)
POSITIVE: Final = re.compile(r"\bpositive\b", re.I)
BRIEF_TEMPLATES: Final = ("agreement", "brief")


def brief_gaps(text: str) -> list[dict[str, str]]:
    """The parts the agreement or the brief still lacks, each {key, text}, and a warning when it
    asks for a "positive" post."""
    out = [
        {"key": f"brief:{k}", "text": t} for k, t, found in BRIEF_PARTS if not found.search(text)
    ]
    if POSITIVE.search(text):
        out.append(
            {"key": "brief:positive", "text": "Ask for an honest opinion, never a positive one."}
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

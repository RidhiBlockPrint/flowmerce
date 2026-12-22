"""What a final pack is made of and the plain checks on its words (owner, 22 Dec 2026;
docs/plans/instagram-content-engine.md, section 6). No Claude, no database, no clock: everything a
check needs is passed in.

They run on what Claude wrote (a failed check goes back to it once) and on the post's own words each
time the post is opened. A problem is marked beside its box and never blocks: the team decides.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any, Final

from . import script_checks
from .checks import HASHTAG, MAX_HASHTAGS

Row = dict[str, Any]
# Each part of the pack and the post's own box it goes in; the reply has no box of its own.
BOXES: Final = {"caption": "caption", "hashtags": "hashtags", "alt_text": "alt_text",
                "music": "audio"}  # fmt: skip
REPLY: Final = "reply"
# Characters. Instagram's own limit for a caption, hashtags included, is 2,200.
LIMITS: Final = {"caption": 2200, "hashtags": 200, "alt_text": 1000, "music": 300, REPLY: 300}
NO_MUSIC: Final = ("image",)  # a single photo has no audio box
MENTION: Final = re.compile(r"(?<![\w.@])@([A-Za-z0-9_](?:[A-Za-z0-9_.]*[A-Za-z0-9_])?)")
WEB_ADDRESS: Final = re.compile(r"https?://|\bwww\.|\b[\w-]+\.(?:com|co|shop|store)\b", re.I)
WHERE_THE_LINK_IS: Final = re.compile(r"\bbio\b", re.I)
A_HASHTAG: Final = re.compile(r"#\w*[^\W\d_]\w*")


@dataclass(frozen=True)
class Known:
    """What a pack is checked against. `script` carries the post's day, claims, caption and
    hashtags, as the script's own checks read them."""

    script: script_checks.Known
    credit: Collection[str]  # the creators tied to the post, without @: the only names allowed
    other_brands: Collection[str] = ()  # read only while writing


def parts(fmt: str) -> list[str]:
    """The parts a format's pack has, in the order they are shown."""
    return [p for p in LIMITS if not (p == "music" and fmt in NO_MUSIC)]


def written_pack(answer: Mapping[str, Any], fmt: str) -> dict[str, str]:
    """Claude's answer as a pack: trimmed, and each hashtag once with one #."""
    pack = {p: str(answer.get(p) or "").strip() for p in parts(fmt) if p != "hashtags"}
    tags = {re.sub(r"[\s#]+", "", str(t)).lower(): None for t in answer.get("hashtags") or []}
    return {**pack, "hashtags": " ".join(f"#{t}" for t in tags if t)}


def problems(pack: Mapping[str, str], known: Known) -> list[Row]:
    """Everything wrong with the words: {key, part, text}; `part` None is the pack as a whole."""
    found = [
        *_wrong_words(pack, known),
        *_wrong_hashtags(pack, known),
        *_wrong_names(pack, known),
        *_wrong_links(pack),
        *_wrong_size(pack),
    ]
    return [{"key": key, "part": part, "text": text} for key, part, text in found]


_Found = tuple[str, str | None, str]


def _wrong_words(pack: Mapping[str, str], known: Known) -> list[_Found]:
    """What must not be said, box by box. The hashtags are read with a season's name set apart."""
    said = {p: words for p, words in pack.items() if p != "hashtags"}
    said["hashtags"] = script_checks.spelled_out(pack.get("hashtags", ""))
    return [
        (key, part, text)
        for part, words in said.items()
        for key, text in script_checks.words_problems(words, words, known.script)
    ]


def _wrong_hashtags(pack: Mapping[str, str], known: Known) -> list[_Found]:
    words = pack.get("hashtags", "")
    out: list[_Found] = []
    n = len(HASHTAG.findall(f"{words} {pack.get('caption', '')}"))
    if n > MAX_HASHTAGS:
        out.append(("hashtags", "hashtags", f"{n} hashtags: Instagram allows {MAX_HASHTAGS}."))
    wrong = [w for w in words.split() if not A_HASHTAG.fullmatch(w)]
    if wrong:
        text = f'"{wrong[0][:40]}" is not a hashtag: # and one word, without spaces or signs.'
        out.append(("hashtag_shape", "hashtags", text))
    return out


def _wrong_names(pack: Mapping[str, str], known: Known) -> list[_Found]:
    """Only a creator tied to the post is named, and that creator is credited."""
    allowed = {h.lower() for h in known.credit}
    named = [(p, h) for p, words in pack.items() for h in MENTION.findall(words)]
    out: list[_Found] = [
        ("mention", p, f"@{h} is not a creator of this post in Flowmerce: check the name.")
        for p, h in named
        if h.lower() not in allowed
    ]
    credited = {h.lower() for p, h in named if p == "caption"}
    out += [
        ("credit", "caption", f"It does not credit @{h}, whose post this is.")
        for h in known.credit
        if pack.get("caption") and h.lower() not in credited
    ]
    out += [
        ("other_brand", p, f"It names another brand ({name}).")
        for name in known.other_brands
        for p, words in pack.items()
        if re.search(rf"\b{re.escape(name)}\b", words, re.I)
        or re.sub(r"\W+", "", name).lower() in re.findall(r"#(\w+)", words.lower())
    ]
    return out


def _wrong_links(pack: Mapping[str, str]) -> list[_Found]:
    caption = pack.get("caption", "")
    out: list[_Found] = []
    if WEB_ADDRESS.search(caption):
        text = "A link in a caption cannot be tapped: say the link is in the bio."
        out.append(("link", "caption", text))
    elif caption and not WHERE_THE_LINK_IS.search(caption):
        out.append(("bio", "caption", "It does not say that the link is in the bio."))
    return out


def _wrong_size(pack: Mapping[str, str]) -> list[_Found]:
    return [
        ("limit", p, f"Too long: {len(words)} characters, at most {LIMITS[p]}.")
        for p, words in pack.items()
        if len(words) > LIMITS[p]
    ]


def missing(pack: Mapping[str, str]) -> list[Row]:
    """The parts Claude left empty: only asked of what it wrote, never of the team's own words."""
    return [
        {"key": "empty", "part": p, "text": f"The {p.replace('_', ' ')} is empty."}
        for p, words in pack.items()
        if not words
    ]


# ------------------------------------------------------------------------------- the post's boxes
def words_of(post: Mapping[str, Any], fmt: str) -> dict[str, str]:
    """The post's own words in the pack's boxes."""
    return {p: str(post.get(BOXES[p]) or "") for p in parts(fmt) if p in BOXES}


def free_boxes(
    post: Mapping[str, Any], filled: Mapping[str, Any], draft: Mapping[str, Any]
) -> set[str]:
    """The pack's boxes Flowmerce may fill: those never filled, and those that still hold words it
    put there itself (`filled`: the last pack's; `draft`: the script's caption). A box somebody
    emptied after a pack filled it stays empty."""
    never_filled = {b for b in BOXES.values() if not post.get(b) and not filled.get(b)}
    still_ours = {
        b for b in BOXES.values() if post.get(b) and post[b] in (filled.get(b), draft.get(b))
    }
    return never_filled | still_ours

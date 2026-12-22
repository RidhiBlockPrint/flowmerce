"""One post's final pack: what Claude is given and the form it answers in (owner, 22 Dec 2026;
docs/plans/instagram-content-engine.md, section 6). pack_checks.py marks what is wrong with the
answer; nothing here is trusted.

Claude writes no link: the Amazon links are built from Amazon's own product numbers
(amazon_links.py). The names it may mention are given to it; it never guesses one.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

from ..seo.integrations import claude
from . import engine_budget, engine_write, pack_checks
from .checks import MAX_HASHTAGS

Row = dict[str, Any]
MAX_TOKENS: Final = 6_000


@dataclass(frozen=True)
class Material:
    """What one post's pack is written from."""

    brand: str
    guide: str
    fmt: str
    title: str
    day: date
    brief: str  # the idea and the team's notes
    filmed: Mapping[str, str]  # what is said and shown, by box
    products: Mapping[str, Mapping[str, str]]  # the products in the post, by code: P1...
    credit: Collection[str]  # the creators tied to the post
    confirmed_claims: Collection[str]
    typed: Mapping[str, str]  # words the team wrote in the pack's boxes: they stay
    pack: Row | None = None  # the pack written before
    ask: str = ""  # what the team asks


def write(
    m: Material, wrong: list[str], before: Row | None, spent: list[float]
) -> tuple[Row, bool]:
    """Ask for the pack (once more when `wrong` names what failed in `before`); the pack and
    whether Claude saw the photos. Every call's cost is noted in `spent`, a failed one's too."""

    def ask(content: list[Row]) -> Row:
        try:
            answer, _model = claude._structured(
                _system(m), content, _schema(m), "medium", max_tokens=MAX_TOKENS
            )
        finally:
            spent.append(engine_budget.record(m.brand, engine_budget.PACK))
        return answer

    text = _prompt(m, wrong, before)
    if m.products:
        answer, seen = engine_write.showing_products(m.products, text, ask)
    else:
        answer, seen = ask([{"type": "text", "text": text}]), True
    return pack_checks.written_pack(answer, m.fmt), seen


def _schema(m: Material) -> Row:
    fields: Row = {p: {"type": "string"} for p in pack_checks.parts(m.fmt)}
    fields["hashtags"] = {"type": "array", "items": {"type": "string"}}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(fields),
        "properties": fields,
    }


def _system(m: Material) -> str:
    rules = engine_write.house_rules(m.guide, m.confirmed_claims)
    return f"""You write the words that go out with one finished Instagram post of \
{engine_write.store_name(m.brand)}, {engine_write.THE_STORE}

{rules}
- Sales and search figures are for the team only: never say one, or that something sold well.
- Never claim a flaw, a size or a detail of the cloth you cannot see in its photo or title.
- Write no web address."""


def _prompt(m: Material, wrong: list[str], before: Row | None) -> str:
    names = ", ".join(f"@{h}" for h in m.credit)
    parts = [
        "Write the final pack of the post below. It is filmed and edited; a person checks your "
        "words against it and copies them into Instagram.",
        _part("post", f"{m.title}\nFormat: {m.fmt}. It is posted on {m.day:%d %B %Y}."),
        _part("idea_and_notes", m.brief),
        _part("what_is_said_and_shown", _lines(m.filmed)),
        _part("products", "\n".join(f"{code}: {p['title']}" for code, p in m.products.items())),
        _part("creator_to_credit", names),
        _part("words_the_team_already_wrote", _lines(m.typed)),
        _part("current_pack", json.dumps(m.pack, ensure_ascii=False) if m.pack else ""),
        _part("the_team_asks", m.ask),
        _RULES,
        (f"- Credit {names} in the caption by that exact name. " if names else "- ")
        + "Name no other account.",
        _part("your_last_answer", json.dumps(before, ensure_ascii=False) if before else ""),
        _part("what_was_wrong_with_it", "\n".join(wrong)),
    ]
    if m.typed:
        parts.append("The team's own words stay: fit the other parts to them.")
    if m.pack and m.ask:
        parts.append("Change the current pack as the team asks and keep everything else as it is.")
    if before:
        parts.append("Answer again with every one of those problems put right.")
    return "\n\n".join(p for p in parts if p)


def _part(name: str, words: str) -> str:
    return f"<{name}>\n{words}\n</{name}>" if words else ""


def _lines(words: Mapping[str, str]) -> str:
    return "\n\n".join(f"{box.replace('_', ' ')}: {text}" for box, text in words.items())


_LIMITS: Final = ", ".join(f"{p.replace('_', ' ')} {n}" for p, n in pack_checks.LIMITS.items())
_RULES: Final = f"""The pack:
- caption: for the person the idea is for. The first line stands alone and makes them stop; then \
two to five short lines in the store's voice, with the plain words a shopper in the United States \
types when looking for this (tablecloth, block print, the room, the occasion). It ends by saying \
the link is in our bio. No hashtags in it.
- hashtags: 3 to {MAX_HASHTAGS}, each one word without a space, specific to what is shown and to \
who looks for it. No name of a season or holiday the post day is not in, no brand's name but ours.
- alt_text: what is seen, for somebody who cannot see it: the scene, the cloth's print and colours \
as in the photo, what the hands do. One to three plain sentences, no selling. Only what is given \
above.
- music: the mood, pace and instruments to look for in Instagram's royalty-free Sound Collection, \
in one line; or that our own voice or the room's sound carries it. Never a song or an artist.
- reply: one friendly sentence a person sends in a private message when somebody asks where to \
buy it; the link is added after it.
- Leave out a part's name in its words. Never more characters than this: {_LIMITS}."""

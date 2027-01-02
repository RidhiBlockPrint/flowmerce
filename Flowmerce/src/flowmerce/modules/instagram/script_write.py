"""One post's script and shot plan: what the writer is given and the form it answers in (owner,
22 Dec 2026; docs/plans/instagram-content-engine.md, sections 4 and 11). script_checks.py marks
what is wrong with the answer; nothing here is trusted.

The writer is Google Gemini while INSTAGRAM_GEMINI_SCRIPT is on (gemini_writer.py; owner, 24 Dec
2026), else Claude, with the same words and the same form. It names our products by code and sees
each one's photo. The team's own words, notes and requests are given as the team's; everything else
about the voice and the limits is engine_write.house_rules, the same as for the ideas.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Final

from ..seo.integrations import claude
from . import engine_budget, engine_write, gemini_writer, script_rules
from .config import day_plan_on, gemini_script_on

Row = dict[str, Any]
_TEXT: Final = {"type": "string"}
_WHOLE: Final = {"type": "integer"}
MAX_TOKENS: Final = 12_000
KIND_OF_POST: Final = {
    "reel": "Reel (a vertical video)",
    "carousel": "carousel (pictures people swipe)",
    "image": "single photo",
    "story": "Story",
}


@dataclass(frozen=True)
class Material:
    """What one post's script is written from."""

    brand: str
    guide: str
    fmt: str
    title: str
    day: date
    brief: str  # the idea and the team's notes
    products: Mapping[str, Mapping[str, str]]  # by code: P1...
    chosen: Collection[str]  # the codes of the products the team chose for the post
    confirmed_claims: Collection[str]
    places: Mapping[str, str]  # where it may be filmed, key to name; one when the team chose it
    typed: Mapping[str, Any] = field(default_factory=dict)  # words the team wrote, by box
    plan: Row | None = None  # the plan to change
    ask: str = ""  # what the team asks to change


@dataclass(frozen=True)
class Again:
    """An answer sent back: the plan as it was and what was wrong with it."""

    before: Row
    wrong: list[str]


def write(m: Material, kind: str, again: Again | None, spent: list[float]) -> tuple[Row, bool]:
    """Ask for the plan, once more when there is one to put right; the plan, and whether the writer
    saw the photos. What it cost is added to `spent`."""
    words = _prompt(m, again.wrong if again else [], again.before if again else None)
    if gemini_script_on():
        answer, seen = gemini_writer.ask(_system(m), words, _schema(m), m.products, spent)
    else:
        answer, seen = _ask_claude(m, kind, words, spent)
    return script_rules.written_plan(answer, m.fmt, m.products), seen


def _ask_claude(m: Material, kind: str, words: str, spent: list[float]) -> tuple[Row, bool]:
    def ask(content: list[Row]) -> Row:
        try:
            answer, _model = claude._structured(
                _system(m), content, _schema(m), "medium", max_tokens=MAX_TOKENS
            )
        finally:
            spent.append(engine_budget.record(m.brand, kind))
        return answer

    return engine_write.showing_products(m.products, words, ask)


# ---------------------------------------------------------------------------------- the form
def _schema(m: Material) -> Row:
    shape = script_rules.shape_of(m.fmt)
    row = {
        **({"from": _WHOLE, "to": _WHOLE} if shape.timed else {}),
        **dict.fromkeys(shape.fields, _TEXT),
        "product_codes": {"type": "array", "items": {"type": "string", "enum": [*m.products]}},
    }
    return _object(
        {
            "big_idea": _TEXT,
            "theme": _TEXT,
            **({"length": _WHOLE} if shape.timed else {}),
            **({"openings": _list(_TEXT), "opening": _WHOLE} if shape.timed else {}),
            "rows": _list(_object(row)),
            "before": _object(dict.fromkeys(script_rules.BEFORE_TEXTS, _TEXT)),
            "filming_place": {"type": "string", "enum": [*m.places]},
            **({"caption": _TEXT} if shape.captioned else {}),
        }
    )


def _object(fields: Row) -> Row:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(fields),
        "properties": fields,
    }


def _list(items: Row) -> Row:
    return {"type": "array", "items": items}


# --------------------------------------------------------------------------------- the words
def _system(m: Material) -> str:
    rules = engine_write.house_rules(m.guide, m.confirmed_claims)
    return f"""You write the script and shot plan of one Instagram post for \
{engine_write.store_name(m.brand)}, {engine_write.THE_STORE}

{rules}
- Sales and search figures are for the team only: never say one, or that something sold well.
- Never claim a flaw, a size or a detail of the cloth you cannot see in its photo or title.
- No hashtags: they are chosen later."""


def _prompt(m: Material, wrong: list[str], before: Row | None) -> str:
    parts = [
        f"Write the complete {KIND_OF_POST.get(m.fmt, 'video')} below, so that two people with a "
        "phone and a tripod can film it exactly as written, in one normal home, in one session.",
        _part("post", f"{m.title}\nIt is posted on {m.day:%d %B %Y}."),
        _part("idea_and_notes", m.brief),
        _part("words_the_team_already_wrote", _typed(m)),
        _part("products", _product_lines(m)),
        _part("filming_places", "\n".join(f"{key}: {name}" for key, name in m.places.items())),
        _part("current_plan", json.dumps(m.plan, ensure_ascii=False) if m.plan else ""),
        _part("the_team_asks", m.ask),
        _rules(_kind(m)),
        _EVERY_PLAN,
        _IN_BOXES if gemini_script_on() else "",
        _part("your_last_answer", json.dumps(before, ensure_ascii=False) if before else ""),
        _part("what_was_wrong_with_it", "\n".join(wrong)),
    ]
    if m.typed:
        parts.append("Build the plan from the team's own words: keep their lines and their order.")
    elif m.plan and m.ask:
        parts.append("Change the current plan as the team asks and keep everything else as it is.")
    if m.typed and m.ask:
        parts.append("Then change it as the team asks.")
    if before:
        parts.append("Answer again with every one of those problems put right.")
    return "\n\n".join(p for p in parts if p)


def _kind(m: Material) -> str:
    return m.fmt if m.fmt in _RULES else "reel"


def _rules(kind: str) -> str:
    """The format's rules with its size: the day plan's while that is on, else the usual one."""
    sizes = _DAY_PLAN_SIZES if day_plan_on() else _USUAL_SIZES
    return _RULES[kind].replace(_SIZE, sizes.get(kind, ""))


def _part(name: str, words: str) -> str:
    return f"<{name}>\n{words}\n</{name}>" if words else ""


def _typed(m: Material) -> str:
    return "\n\n".join(
        f"{box.replace('_', ' ')}: "
        f"{words if isinstance(words, str) else json.dumps(words, ensure_ascii=False)}"
        for box, words in m.typed.items()
    )


def _product_lines(m: Material) -> str:
    return "\n".join(
        f"{code}: {p['title']}{' (chosen by the team)' if code in m.chosen else ''}"
        for code, p in m.products.items()
    )


_CAPTION: Final = """
- caption: a draft. Its first line stands alone; it ends by saying the link is in our bio."""
_SIZE: Final = "<size>"
_USUAL_SIZES: Final = {
    "reel": "15 to 25 seconds unless the team asks otherwise, 6 to 9 shots",
    "carousel": "5 to 8 rows",
}
# Owner, 30 Dec 2026: a Reel of 21 seconds in 3-second shots, a carousel of 5 pictures.
_DAY_PLAN_SIZES: Final = {
    "reel": "21 seconds unless the team asks otherwise, 7 shots of 3 seconds each",
    "carousel": "5 rows",
}
_RULES: Final = {
    "reel": f"""The Reel:
- {_SIZE}, whole seconds. from and to: the \
first shot starts at 0, each starts exactly where the last ended, the last ends at length.
- The first shot lasts at most 3 seconds and shows the hook in words and picture.
- openings: three different opening lines. opening: which one you chose (1, 2 or 3); shot 1 uses \
exactly that line.
- voice: at most 2.5 words a second, so it can be said inside the shot. words (on screen): at \
most 7 words a shot. Use "" where there is none."""
    + _CAPTION,
    "carousel": f"""The carousel:
- {_SIZE}, one a slide, in order. words: what is written on the slide, short enough to read \
at a glance; the first slide makes people swipe.
- camera, action and light say how each slide's picture is taken."""
    + _CAPTION,
    "image": """The photo:
- The first row is the photo to take. Then 2 or 3 rows, each another way to take it (another \
angle, arrangement or light), so the team can choose.
- action: how everything is arranged."""
    + _CAPTION,
    "story": """The Story:
- 3 to 6 rows, one a frame, at most 10. words: what is written on the frame; every frame needs \
some. sticker: the poll, question box or link sticker with its words, or "".
- movement, voice and sound are "" for a still frame.""",
}
_LIMITS: Final = ", ".join(
    f"{name} {limit}"
    for texts in (script_rules.PLAN_TEXTS, script_rules.ROW_TEXTS, script_rules.BEFORE_TEXTS)
    for name, (_, limit) in texts.items()
)
_EVERY_PLAN: Final = f"""Every plan:
- big_idea: the one thing the viewer keeps, in one sentence. theme: mood, light, colours and \
setting, in one or two sentences.
- camera is exact: height, tilt and distance in feet. action, movement and light tell the person \
what to do.
- product_codes: which of the listed products are in the picture. Use the ones the team chose; add \
another only when the table or bed needs it. Look at the photos: describe the prints and colours \
you see.
- before: what to have ready. sizes: which products, and "the size that fits your table" (or bed) \
unless the title gives a size. props: only things a home has. place, time_of_day, people: who \
films and whose hands.
- filming_place: the one of the filming_places where all of it is filmed. Write the whole plan for \
that place; before.place says where in it.
- Say each thing once and briefly: at most 40 words in camera, 50 in action, 25 elsewhere.
- Never more characters than this: {_LIMITS}, an opening line {script_rules.OPENING_LIMIT}. \
At most {script_rules.PRODUCTS_AT_MOST} product_codes in a row.
- Plain words that somebody whose first language is not English can film from."""
# Gemini's plan is read as plain text in the boxes: the angles are spelled out, and all must fit.
_IN_BOXES: Final = """The team reads this plan as plain text, and nothing else, so for every shot:
- camera also says where the phone stands and whether it is held upright or flat.
- action says step by step what the hands do. movement: "Still" when the phone does not move.
- placement: where the product lies in the picture.
- Shorter than said above, so that every shot fits: at most 30 words in camera, 40 in action, 15 \
elsewhere."""

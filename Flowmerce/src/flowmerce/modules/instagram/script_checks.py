"""The plain checks on a shot plan (owner, 22 Dec 2026; docs/plans/instagram-content-engine.md,
section 4). No Claude, no database, no clock: everything a check needs is passed in.

They run three times: on what Claude wrote (a failed check goes back to it once), each time the post
is opened (a product may have left the shop, the post may have moved to another season), and after a
person's change. A problem is marked beside its shot and never blocks: the team decides.

The claims list knows seven kinds of claim by their wording and engine_checks.NOT_OUR_WORDS a few
more; neither catches every invented one, so Verification still reads for that.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

from ..ads import claims_guard
from . import engine_checks, script_rules
from .checks import HASHTAG, MAX_HASHTAGS

Row = dict[str, Any]
FIRST_SHOT_SECONDS: Final = 3
LONGEST_REEL: Final = 90
# A hashtag runs its words together ("#falltable"); a season's name in one is set apart to be read.
SEASON_IN_TAG: Final = re.compile(
    r"(christmas|xmas|thanksgiving|friendsgiving|halloween|new ?years?|valentines?|galentines?"
    r"|easter|mothers ?day|fathers ?day|labor ?day|memorial ?day|autumn|fall|winter|spring|summer)",
    re.I,
)
TAG_DAYS: Final = re.compile(r"\b(mothers|fathers|labor|memorial|new)(day|years?)\b", re.I)


@dataclass(frozen=True)
class Known:
    """What a plan is checked against."""

    fmt: str  # the post's format today
    day: date  # its post date
    in_shop: Collection[str]  # the handles in that store's catalogue; empty when it is not read
    confirmed_claims: Collection[str]
    limits: Mapping[str, int]  # the older boxes' limits
    caption: str  # the caption that will be posted
    hashtags: str = ""


def problems(plan: Row, known: Known) -> list[Row]:
    """Everything wrong with the plan: {key, row (0 is the first shot, None the whole plan),
    text}."""
    shape = script_rules.shape_of(plan["format"])
    found = [
        *_wrong_format(plan, known),
        *_wrong_rows(plan, shape),
        *(_wrong_seconds(plan) if shape.timed else []),
        *_missing_openings(plan, shape),
        *_unknown_products(plan, known),
        *_wrong_words(plan, known),
        *_wrong_hashtags(known),
        *_over_limit(plan),
        *_too_long(plan, known),
    ]
    return [{"key": key, "row": row, "text": text} for key, row, text in found]


_Found = tuple[str, int | None, str]


def _wrong_format(plan: Row, known: Known) -> list[_Found]:
    if plan["format"] == known.fmt:
        return []
    return [("format", None, "The post's format changed after this plan was written.")]


def _wrong_rows(plan: Row, shape: script_rules.Shape) -> list[_Found]:
    rows, name = plan["rows"], shape.row_name
    out: list[_Found] = []
    if not 1 <= len(rows) <= shape.rows_at_most:
        out.append(("rows", None, f"It has {len(rows)} {name.lower()}s; 1 to {shape.rows_at_most}"
                    " fit."))  # fmt: skip
    needed = "words" if name == "Frame" else "action"
    label = script_rules.ROW_TEXTS[needed][0].lower()
    out += [("empty", n, f"It has no {label}.") for n, r in enumerate(rows) if not r[needed]]
    return out


def _wrong_seconds(plan: Row) -> list[_Found]:
    """The seconds must run from 0 to the end without a gap or an overlap, the first shot being
    short."""
    out: list[_Found] = []
    at = 0
    for n, r in enumerate(plan["rows"]):
        if r["from"] != at:
            what = "leaves a gap" if r["from"] > at else "overlaps the shot before"
            out.append(("seconds", n, f"It starts at {r['from']} s and {what} ({at} s)."))
        if r["to"] <= r["from"]:
            out.append(("seconds", n, "It has no length."))
        at = max(at, r["to"])
    if plan["rows"] and plan["rows"][0]["to"] > FIRST_SHOT_SECONDS:
        out.append(("first_shot", 0, f"The first shot is longer than {FIRST_SHOT_SECONDS} s."))
    if plan["length"] != at:
        out.append(("length", None, f"The shots end at {at} s, the Reel at {plan['length']} s."))
    if at > LONGEST_REEL:
        out.append(("length", None, f"It runs {at} s; keep a Reel under {LONGEST_REEL} s."))
    return out


def _missing_openings(plan: Row, shape: script_rules.Shape) -> list[_Found]:
    if not shape.timed or len({o for o in plan["openings"] if o}) == script_rules.OPENINGS:
        return []
    text = f"It needs {script_rules.OPENINGS} different opening lines to choose from."
    return [("openings", None, text)]


def _unknown_products(plan: Row, known: Known) -> list[_Found]:
    return [
        ("product", n, f'"{p["title"]}" is not in this store\'s catalogue.')
        for n, r in enumerate(plan["rows"])
        for p in r["products"]
        if not p["id"] or (known.in_shop and p["id"] not in known.in_shop)
    ]


def _wrong_words(plan: Row, known: Known) -> list[_Found]:
    """What must not be said: each shot by itself, then the opening lines and the caption."""
    shots = [
        (n, _said(r), f"{r['action']} {r.get('voice', '')} {r.get('words', '')}")
        for n, r in enumerate(plan["rows"])
    ]
    rest = " ".join([*plan["openings"], known.caption])
    whole = f"{rest} {plan['big_idea']} {plan['theme']} {spelled_out(" ".join(_tags(known)))}"
    places: list[tuple[int | None, str, str]] = [*shots, (None, rest, whole)]
    return [
        (key, n, text)
        for n, public, everything in places
        for key, text in words_problems(public, everything, known)
    ]


def _said(row: Row) -> str:
    """What the public hears and reads in a shot."""
    return " ".join(str(row.get(f) or "") for f in ("words", "voice", "sticker"))


def words_problems(public: str, everything: str, known: Known) -> list[tuple[str, str]]:
    """What must not be said: claims, words, sales talk and protected names the public would read,
    and a season `everything` (which may hold more) is not posted in."""
    out = [
        (f"claim:{c.key}", f"{c.label}: {_why_not(c)}.")
        for c in claims_guard.unconfirmed(public, known.confirmed_claims)
    ]
    if m := engine_checks.NOT_OUR_WORDS.search(public):
        out.append(("words", f'"{m.group()}" is a word the brand does not use.'))
    if m := engine_checks.SALES_TALK.search(public):
        out.append(("sales_talk", f'"{m.group()}": our sales are not for the public.'))
    if m := engine_checks.PROTECTED.search(everything):
        out.append(("protected", f'"{m.group()}" is a protected name.'))
    if word := engine_checks.off_season(everything, known.day):
        out.append(("season", f'"{word}" does not fit a post on {known.day.isoformat()}.'))
    return out


def _why_not(c: claims_guard.Claim) -> str:
    return "not confirmed" if c.confirmable else "never allowed until a delivery date is set"


def _tags(known: Known) -> list[str]:
    return HASHTAG.findall(f"{known.hashtags} {known.caption}")


def spelled_out(tags: str) -> str:
    """Hashtags with a season's name set apart, so "#falltable" reads "fall table"."""
    apart = SEASON_IN_TAG.sub(r" \1 ", tags.replace("#", ""))
    return re.sub(r"\s+", " ", TAG_DAYS.sub(r"\1 \2", apart))


def _wrong_hashtags(known: Known) -> list[_Found]:
    n = len(_tags(known))
    if n <= MAX_HASHTAGS:
        return []
    return [("hashtags", None, f"{n} hashtags: Instagram allows {MAX_HASHTAGS}.")]


def _over_limit(plan: Row) -> list[_Found]:
    return [
        ("limit", t.row if t.in_row else None,
         f"{t.what} is too long: {len(t.words)} characters, at most {t.limit}.")
        for t in script_rules.over_limit(plan)
    ]  # fmt: skip


def _too_long(plan: Row, known: Known) -> list[_Found]:
    over = script_rules.too_long(script_rules.boxes(plan), known.limits)
    return [
        (f"long:{box}", None, f"It is too long for the {box.replace('_', ' ')} box: shorten it.")
        for box in over
    ]

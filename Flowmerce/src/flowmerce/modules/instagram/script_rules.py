"""The shot plan of an Instagram post, as plain rules (owner, 22 Dec 2026: "Build part B";
docs/plans/instagram-content-engine.md, section 4). No Claude, no database, no clock.

The plan is the one master copy of a post's script. It holds the Big Idea, the theme, what to have
ready before the shoot, the draft caption and one row per shot (a Reel's shots with their seconds, a
carousel's slides, a photo's layout and its alternatives, a Story's frames). From it come:
  * `boxes`: the words for the post's older boxes (Script, Shot list, Voiceover ...), which are
    filled from the plan and read-only while it counts, so the phone, the editor, Print brief, the
    edit brief and the claims check never see different words;
  * `box_state`: whether those boxes still hold the plan's words, or somebody changed them while
    the content engine was switched off.

Error strategy: `checked_plan` refuses (PlanError, naming the shot) a person's plan that cannot be
stored; what is merely wrong in it is script_checks.py's to mark, never to refuse.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Final, NamedTuple

from . import workflow

Row = dict[str, Any]


class PlanError(ValueError):
    """A plan that cannot be stored; the message names the shot and what to do."""


# A row's words: key, what the team reads, most characters.
ROW_TEXTS: Final = {
    "camera": ("Camera angle and distance", 600),
    "movement": ("Camera movement", 300),
    "action": ("What happens", 800),
    "placement": ("How the product is placed", 400),
    "light": ("Light", 400),
    "words": ("On-screen words", 500),
    "sticker": ("Sticker", 300),
    "voice": ("Spoken words", 500),
    "sound": ("Sound", 300),
}
PLAN_TEXTS: Final = {
    "big_idea": ("Big Idea", 600),
    "theme": ("Theme", 800),
    "caption": ("Draft caption", 2200),  # Instagram's own limit
}
BEFORE_TEXTS: Final = {
    "sizes": ("Products and sizes", 300),
    "props": ("Props", 300),
    "place": ("Place", 200),
    "time_of_day": ("Time of day", 100),
    "people": ("Who is needed", 200),
}
# A shot in the Shot list box: what is set, by its short name.
ANGLES: Final = {
    "camera": "Camera",
    "movement": "Movement",
    "placement": "Product",
    "light": "Light",
}
OPENINGS: Final = 3
OPENING_LIMIT: Final = 200
PRODUCTS_AT_MOST: Final = 5  # in one row
LONGEST_SHOT: Final = 60  # seconds


@dataclass(frozen=True)
class Shape:
    """What a format's plan is made of, and the older boxes it fills."""

    row_name: str
    fields: tuple[str, ...]
    rows_at_most: int
    boxes: tuple[str, ...]
    timed: bool = False  # its rows have seconds
    captioned: bool = True


_FILMED: Final = ("camera", "movement", "action", "placement", "light", "words", "voice", "sound")
SHAPES: Final = {
    "reel": Shape(
        "Shot",
        _FILMED,
        20,
        ("hook", "script", "shot_list", "voiceover", "on_screen_text", "props"),
        timed=True,
    ),
    "carousel": Shape(
        "Slide",
        ("camera", "action", "placement", "light", "words"),
        10,
        ("hook", "script", "shot_list", "on_screen_text", "props"),
    ),
    "image": Shape("Layout", ("camera", "action", "placement", "light"), 4, ("shot_list", "props")),
    "story": Shape(
        "Frame",
        (*_FILMED, "sticker"),
        10,
        ("shot_list", "voiceover", "props", "story_frames"),
        captioned=False,
    ),
}
# Every older box some plan fills.
PLAN_BOXES: Final = frozenset(box for shape in SHAPES.values() for box in shape.boxes)
# Said in a box that cannot hold its words; the plan keeps them all.
TOO_LONG: Final = "Too long for this box: read it in the shot plan."


def shape_of(fmt: str) -> Shape:
    """A format's plan; one the team added itself is planned like a Reel."""
    return SHAPES.get(fmt, SHAPES[workflow.FALLBACK_FORMAT])


# --------------------------------------------------------------------------------- making a plan
def written_plan(answer: Row, fmt: str, products: Mapping[str, Mapping[str, str]]) -> Row:
    """Claude's answer as a plan: its product codes become the store's own products. A code that is
    not on the list stays as a product without an id, which the checks then mark."""
    rows = [
        {
            **{f: str(r.get(f) or "").strip() for f in shape_of(fmt).fields},
            **_seconds_of(r),
            "products": [_product(c, products) for c in _once_each(r["product_codes"])],
        }
        for r in answer["rows"]
    ]
    openings = [str(o).strip() for o in answer.get("openings") or []]
    return {
        "format": fmt,
        **{f: str(answer.get(f) or "").strip() for f in PLAN_TEXTS},
        "before": {f: str(answer["before"].get(f) or "").strip() for f in BEFORE_TEXTS},
        "filming_place": str(answer.get("filming_place") or ""),  # a key of the team's list
        "length": int(answer.get("length") or 0),
        "openings": openings,
        "opening": max(0, int(answer.get("opening") or 1) - 1),
        "rows": rows,
    }


def _seconds_of(row: Row) -> Row:
    return {"from": int(row.get("from") or 0), "to": int(row.get("to") or 0)}


def _once_each(codes: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(codes))[:PRODUCTS_AT_MOST]


def _product(code: str, products: Mapping[str, Mapping[str, str]]) -> dict[str, str]:
    known = products.get(code)
    return {"id": known["id"], "title": known["title"]} if known else {"id": "", "title": code}


def checked_plan(sent: Any, stored: Row) -> Row:
    """A plan a person changed, as it is stored: known fields only, each within its limit. Its shots
    follow one another by their lengths, so a changed length never leaves a gap. What was already
    wrong in the `stored` plan is no reason to refuse: the checks mark it, and one shot can be put
    right at a time."""
    if not isinstance(sent, dict) or not isinstance(sent.get("rows"), list):
        raise PlanError("That shot plan is not complete; reload the page and try again.")
    shape = shape_of(stored["format"])
    at_most = max(shape.rows_at_most, len(stored["rows"]))
    if not 1 <= len(sent["rows"]) <= at_most:
        raise PlanError(
            f"A shot plan has 1 to {shape.rows_at_most} rows ({shape.row_name.lower()}s)."
        )
    given = [_with_some_length(r) if r in stored["rows"] else r for r in sent["rows"]]
    rows = [_checked_row(r, f"{shape.row_name} {n}", shape) for n, r in enumerate(given, 1)]
    if shape.timed:
        rows = _one_after_another(rows)
    raw_before, raw_openings = sent.get("before"), sent.get("openings")
    before = raw_before if isinstance(raw_before, dict) else {}
    openings = raw_openings if isinstance(raw_openings, list) else []
    openings = [_words(o) for o in openings[:OPENINGS]]
    chosen = sent.get("opening")
    plan = {
        "format": stored["format"],
        **{f: _words(sent.get(f)) for f in PLAN_TEXTS},
        "before": {f: _words(before.get(f)) for f in BEFORE_TEXTS},
        "filming_place": stored.get("filming_place", ""),  # changed on the post, not here
        "length": rows[-1]["to"] if shape.timed else 0,
        "openings": openings,
        "opening": chosen if isinstance(chosen, int) and 0 <= chosen < len(openings) else 0,
        "rows": rows,
    }
    _refuse_new_long_words(plan, stored)
    return plan


def _refuse_new_long_words(plan: Row, stored: Row) -> None:
    already = {(text.what, text.words) for text in over_limit(stored)}
    for text in over_limit(plan):
        if (text.what, text.words) not in already:
            name = f"{shape_of(plan['format']).row_name} {text.row + 1}: " if text.in_row else ""
            raise PlanError(f"{name}{text.what} is too long: at most {text.limit:,} characters.")


class LongText(NamedTuple):
    """Words of a plan over their limit; `row` is -1 for the whole plan's."""

    row: int
    what: str
    words: str
    limit: int

    @property
    def in_row(self) -> bool:
        return self.row >= 0


def over_limit(plan: Row) -> list[LongText]:
    """Every text of the plan that is longer than its box on the panel."""
    fields = shape_of(plan["format"]).fields
    texts = [LongText(n, ROW_TEXTS[f][0], r[f], ROW_TEXTS[f][1])
             for n, r in enumerate(plan["rows"]) for f in fields]  # fmt: skip
    texts += [LongText(-1, name, plan[f], limit) for f, (name, limit) in PLAN_TEXTS.items()]
    texts += [
        LongText(-1, name, plan["before"].get(f, ""), limit)
        for f, (name, limit) in BEFORE_TEXTS.items()
    ]
    texts += [
        LongText(-1, f"Opening line {n}", words, OPENING_LIMIT)
        for n, words in enumerate(plan["openings"], 1)
    ]
    return [t for t in texts if len(t.words) > t.limit]


def _checked_row(row: Any, name: str, shape: Shape) -> Row:
    if not isinstance(row, dict):
        raise PlanError(f"{name} is not complete; reload the page and try again.")
    texts = {f: _words(row.get(f)) for f in shape.fields}
    return {**texts, "from": 0, "to": _length(row, name, shape), "products": _products(row, name)}


def _with_some_length(row: Row) -> Row:
    """A shot Claude gave no length, or a very long one, as the nearest length a shot may have."""
    seconds = min(max(row["to"] - row["from"], 1), LONGEST_SHOT)
    return {**row, "to": row["from"] + seconds}


def _length(row: Row, name: str, shape: Shape) -> int:
    """How many seconds a shot lasts; 0 for a plan without seconds."""
    if not shape.timed:
        return 0
    try:
        seconds = int(row.get("to")) - int(row.get("from"))  # type: ignore[arg-type]
    except TypeError, ValueError:
        raise PlanError(f"{name}: say how many whole seconds it lasts.") from None
    if not 1 <= seconds <= LONGEST_SHOT:
        raise PlanError(f"{name} must last 1 to {LONGEST_SHOT} seconds.")
    return seconds


def _one_after_another(rows: list[Row]) -> list[Row]:
    out, at = [], 0
    for row in rows:
        out.append({**row, "from": at, "to": at + row["to"]})
        at += row["to"]
    return out


def _products(row: Row, name: str) -> list[dict[str, str]]:
    sent = row.get("products") or []
    if not isinstance(sent, list) or len(sent) > PRODUCTS_AT_MOST:
        raise PlanError(f"{name}: at most {PRODUCTS_AT_MOST} products.")
    return [
        {"id": _words(p.get("id"))[:500], "title": _words(p.get("title"))[:500]}
        for p in sent
        if isinstance(p, dict)
    ]


def _words(value: Any) -> str:
    return "" if value is None else str(value).strip()


# ----------------------------------------------------------------------------- the older boxes
def boxes(plan: Row) -> Row:
    """The words the plan gives each older box of its format, whatever their length."""
    shape = shape_of(plan["format"])
    before = plan["before"]
    named = [(_name(shape, n, r), r) for n, r in enumerate(plan["rows"], 1)]
    made: dict[str, Any] = {
        "hook": opening_of(plan),
        "script": _joined(
            _labelled("Big Idea", plan["big_idea"]),
            _labelled("Theme", plan["theme"]),
            *(_told(name, r, "action", "sound") for name, r in named),
        ),
        "shot_list": "\n\n".join(_angles(name, r) for name, r in named),
        "voiceover": _joined(*(_labelled(name, r.get("voice", "")) for name, r in named)),
        "on_screen_text": _joined(*(_labelled(name, r.get("words", "")) for name, r in named)),
        "props": _joined(*(_labelled(BEFORE_TEXTS[f][0], before.get(f, "")) for f in BEFORE_TEXTS)),
        "story_frames": [
            {"text": r.get("words", ""), "sticker": r.get("sticker", ""), "asset": name}
            for name, r in named[: shape.rows_at_most]  # the post holds no more; the checks say so
        ],
    }
    return {box: made[box] for box in shape.boxes}


def opening_of(plan: Row) -> str:
    """The first words a viewer gets: a Reel's chosen opening line, else the first row's words."""
    if plan["openings"]:
        return str(plan["openings"][min(plan["opening"], len(plan["openings"]) - 1)])
    return str(plan["rows"][0].get("words") or "")


def _name(shape: Shape, n: int, row: Row) -> str:
    return f"{shape.row_name} {n}" + (f" ({row['from']}-{row['to']} s)" if shape.timed else "")


def _angles(name: str, row: Row) -> str:
    """How one shot is filmed, a line for each thing to set (owner, 24 Dec 2026)."""
    return _joined(name, *(_labelled(label, row.get(f, "")) for f, label in ANGLES.items()))


def _told(name: str, row: Row, *fields: str) -> str:
    return _labelled(name, " · ".join(row[f] for f in fields if row.get(f)))


def _labelled(label: str, words: str) -> str:
    return f"{label}: {words}" if words else ""


def _joined(*lines: str) -> str:
    return "\n".join(line for line in lines if line)


def too_long(filled: Row, limits: Mapping[str, int]) -> list[str]:
    """The boxes the plan's words do not fit."""
    return [b for b, words in filled.items() if isinstance(words, str) and len(words) > limits[b]]


def fitting(filled: Row, limits: Mapping[str, int]) -> Row:
    """The boxes as they are stored: a box its words do not fit says so instead of being cut."""
    long = too_long(filled, limits)
    return {b: TOO_LONG if b in long else words for b, words in filled.items()}


SAME, BEHIND, CHANGED = "same", "behind", "changed"


def box_state(post: Mapping[str, Any], wanted: Row, filled: Mapping[str, Any] | None) -> str:
    """Where the post's boxes stand against the plan's words (`wanted`, already fitting): the same;
    behind (they still hold what Flowmerce put there before, or nothing); or changed by a person."""
    now = {b: held(post, b) for b in wanted}
    if now == wanted:
        return SAME
    before = {b: (filled or {}).get(b) for b in wanted}
    untouched = all(not words or words == before[b] for b, words in now.items())
    return BEHIND if untouched else CHANGED


def held(post: Mapping[str, Any], box: str) -> Any:
    """What a box of the post holds, an empty one always the same way."""
    if box == "story_frames":
        return [
            {k: str(f.get(k) or "") for k in ("text", "sticker", "asset")}
            for f in post.get(box) or []
        ]
    return post.get(box) or ""


def typed_words(post: Mapping[str, Any], boxes_: Iterable[str]) -> Row:
    """The words in these boxes, empty ones left out."""
    return {b: words for b in boxes_ if (words := held(post, b))}

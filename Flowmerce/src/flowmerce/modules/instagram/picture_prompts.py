"""Picture prompts for a carousel: one a slide, for the picture tool the team uses (owner, 29 Dec
2026; docs/plans/instagram-day-plan.md). Pure: day_plan.py reads the post and the product photos.

In-house first: a picture the team can take is taken. A prompt is for a picture that cannot be
shot, and it is put together here, not written by an AI: the slide's own words from the Script and
Shot list boxes, then the two rules every AI picture of ours carries (owner's hard rule of 2 Dec
2026, seo/services/blog_scenes.py): only the store's own products copied exactly from their real
photos, and the look of a real photograph. No product, no prompt.

Nothing here hides that a picture is AI-made: the answer tells the team to tick "AI-made media" and
to switch Instagram's AI label on, and the post's own warning (checks.py) does the rest.

One rule holds for every prompt: it never says the title of one of the post's products whose
photo is not attached to it, because the picture tool would then invent that product. A product is
known by its full title, so a product spoken of in other words is not caught here; the strict rule
inside each prompt (only the attached products, no other fabric) covers that.

Errors: nothing fails. What cannot be built is said on the screen: a post without slides, products
or product photos gets no prompts and the reason; a slide that names a product without a photo, or
more products than a picture may show, gets no prompt and the reason; a shot list written for the
whole carousel that names a product a slide does not show is left out of that slide's prompt, with
a note; a product left out for want of a photo is named.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, Final

from ..seo.services.blog_scenes import REALISM, strict_products_rule
from . import script_rules

Row = dict[str, Any]
FORMAT: Final = "carousel"
# The owner's rule for every AI picture: 1 to 3 catalogue products.
PRODUCTS_A_PICTURE: Final = 3
SHAPE: Final = (
    "Format: a vertical image, aspect ratio 4:5, 1080 x 1350 pixels. If the tool offers only "
    "preset shapes, choose 4:5. Keep the product whole and away from the edges."
)
NO_WORDS: Final = (
    "Do not draw any words, letters, numbers, logos, watermarks, borders, frames or collage "
    "panels: the slide's words are added afterwards. Show no person's face."
)
SHOOT_FIRST: Final = (
    "Shoot it if you can: a real photo always comes first. Use a prompt only for a picture the "
    "team cannot take, in Higgsfield or Google Gemini, with the product photos attached."
)
AI_LABEL: Final = (
    'A slide made this way is AI-made: tick "AI-made media" on the post, and switch Instagram\'s '
    "AI label on when posting."
)
NOT_A_CAROUSEL: Final = "Picture prompts are for carousels."
NO_SLIDES: Final = (
    'The Script box has no slides yet. Write one line a slide, starting "Slide 1:", then open '
    "this again."
)
NO_PRODUCT: Final = (
    "Choose the post's products first: a picture is made only from the real photo of a product "
    "we sell."
)
BOX_NAMES: Final = {"script": "Script", "shot_list": "Shot list"}
# A slide's heading at the start of a line: "Slide 2:", "Slide 2 (cover):", "slide 2 -",
# "**Slide 2:**", "## Slide 2", "Slide 2/5:", "Slide 2 of 5:", "Slide 2 – ...".
_SLIDE: Final = re.compile(
    r"^[ \t]*[*_#>\-]*[ \t]*Slide[ \t]+(\d+)\b"
    r"(?:[ \t]*(?:/|of)[ \t]*\d+)?"
    r"(?:[ \t]*\([^)\n]*\))?"
    r"[ \t]*[*_]*[ \t]*[:.\-\u2013\u2014]?[ \t]*[*_]*[ \t]*",
    re.IGNORECASE | re.MULTILINE,
)


def build(post: Mapping[str, Any], brand_name: str, photos: Mapping[str, str]) -> Row:
    """The post's picture prompts, or why it has none. `photos`: the store's product photos by the
    product's id on the post."""
    scenes = by_slide(str(post.get("script") or ""))
    products = [
        {"id": str(p["id"]), "title": str(p["title"]), "photo": photos.get(str(p["id"]), "")}
        for p in post.get("products") or []
    ]
    why = _why_not(post, scenes, products)
    if why:
        return {"available": False, "why": why, "slides": []}
    own_angles, every_slide = _angles(str(post.get("shot_list") or ""))
    slides = [
        _slide(
            Slide(n, max(scenes), scene, own_angles.get(n, ""), every_slide), brand_name, products
        )
        for n, scene in sorted(scenes.items())
    ]
    return {
        "available": True,
        "why": "",
        "shoot_first": SHOOT_FIRST,
        "ai_label": AI_LABEL,
        "no_photo": [p["title"] for p in products if not p["photo"]],
        "slides": slides,
    }


def by_slide(words: str) -> dict[int, str]:
    """A box's words by slide number: what follows each "Slide N" until the next one. At most as
    many slides as a carousel's plan holds; a number written twice keeps its first words."""
    marks = list(_SLIDE.finditer(words))
    most = script_rules.shape_of(FORMAT).rows_at_most
    out: dict[int, str] = {}
    for at, mark in enumerate(marks):
        n = int(mark.group(1))
        end = marks[at + 1].start() if at + 1 < len(marks) else len(words)
        said = words[mark.end() : end].strip()
        if said and n not in out and 1 <= n <= most:
            out[n] = said
    return out


def _angles(shot_list: str) -> tuple[dict[int, str], str]:
    """How each slide is taken, by slide; and a shot list that names no slide, which holds for
    every slide."""
    named = by_slide(shot_list)
    return named, "" if named else shot_list.strip()


def _why_not(post: Mapping[str, Any], scenes: Mapping[int, str], products: list[Row]) -> str:
    if post.get("format") != FORMAT:
        return NOT_A_CAROUSEL
    unread = [name for box, name in BOX_NAMES.items() if post.get(box) == script_rules.TOO_LONG]
    if unread:
        return (
            f"The {' and '.join(unread)} box could not hold the shot plan's words, so the slides "
            "cannot be read here. Shorten the shot plan, then open this again."
        )
    if not scenes:
        return NO_SLIDES
    if not products:
        return NO_PRODUCT
    if not any(p["photo"] for p in products):
        return f"{_no_photo_of(products)}, so no picture can be made of it."
    return ""


@dataclass(frozen=True)
class Slide:
    """One slide as the boxes tell it."""

    n: int
    of: int  # the carousel's last slide number
    scene: str
    own_angle: str  # the shot list's lines for this slide
    every_slide: str  # a shot list that names no slide


def _slide(slide: Slide, brand_name: str, products: list[Row]) -> Row:
    """A slide's prompt, or why it has none. Only the slide's own words say which products it
    shows. A shot list written for the whole carousel is used only where every product it names is
    shown, so no prompt asks for a product whose photo is not attached."""
    named = _named_in(f"{slide.scene} {slide.own_angle}", products)
    why = _no_prompt_for(named)
    if why:
        return {**_told(slide), "products": [], "prompt": "", "why": why, "note": ""}
    shown = named or [p for p in products if p["photo"]][:PRODUCTS_A_PICTURE]
    not_shown = [p for p in _named_in(slide.every_slide, products) if p not in shown]
    usable = replace(slide, every_slide="") if not_shown else slide
    return {
        **_told(slide),
        "products": [{"title": p["title"], "photo": p["photo"]} for p in shown],
        "prompt": _prompt(usable, brand_name, shown),
        "why": "",
        "note": _shot_list_left_out(not_shown),
    }


def _told(slide: Slide) -> Row:
    return {"n": slide.n, "scene": slide.scene}


def _shot_list_left_out(not_shown: list[Row]) -> str:
    """What the team is told when the whole carousel's shot list cannot go in a slide's prompt."""
    if not not_shown:
        return ""
    names = ", ".join(p["title"] for p in not_shown)
    return (
        f"The Shot list box names {names}, which this picture does not show, so the Shot list is "
        'left out of this prompt. Write it a slide ("Slide 1: ...") to use it here.'
    )


def _no_prompt_for(named: list[Row]) -> str:
    """Why a slide that names these products gets no prompt: every product a picture shows must
    be copied from its real photo, and a picture holds at most three."""
    without = [p for p in named if not p["photo"]]
    if without:
        return f"{_no_photo_of(without)}, so this slide has no prompt. Shoot it instead."
    if len(named) > PRODUCTS_A_PICTURE:
        return (
            f"This slide names {len(named)} products and a picture shows at most "
            f"{PRODUCTS_A_PICTURE}. Name fewer on the slide, or shoot it."
        )
    return ""


def _no_photo_of(products: list[Row]) -> str:
    names = ", ".join(p["title"] or p["id"] for p in products)
    return f"No photo of {names} is in the shop's product list"


def _named_in(words: str, products: list[Row]) -> list[Row]:
    """The products whose title the words say, in the post's order; capitals, line breaks and
    extra spaces make no difference. The longest title is looked for first and its words are used
    up, so "Olive Stripe Cloth" does not also name "Stripe Cloth"."""
    left = _plain(words)
    named: set[str] = set()
    for p in sorted(products, key=lambda p: len(p["title"]), reverse=True):
        title = _plain(p["title"])
        if title and title in left:
            named.add(p["id"])
            left = left.replace(title, _USED)
    return [p for p in products if p["id"] in named]


# Stands where a title was found; a line break, which no title holds once it is made plain.
_USED: Final = "\n"


def _plain(words: str) -> str:
    return " ".join(words.casefold().split())


def _prompt(slide: Slide, brand_name: str, shown: list[Row]) -> str:
    angles = slide.own_angle or slide.every_slide
    parts = [
        f"A photograph for slide {slide.n} of {slide.of} of an Instagram carousel by {brand_name}.",
        f"What it shows: {slide.scene}",
        f"How it is taken: {angles}" if angles else "",
        strict_products_rule(brand_name, shown),
        SHAPE,
        REALISM,
        NO_WORDS,
    ]
    return "\n\n".join(p for p in parts if p)

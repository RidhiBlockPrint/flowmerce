"""Fresh pictures instead of repeated ones (owner request 2026-12-22: keep 7-8 pictures a blog, but when one repeats,
"flowmerce should understand the repetition" and give it "a little different touch"). Switch: SEO_FRESH_PICTURES.

Two kinds of repeat, both looked for only in a blog that is still being written:
  1. A store photo that another blog of the same brand already uses, or that this blog shows twice (plan_fresh). It stays
     in the text while a new picture of the same product is made from it, then the two are swapped
     (blog_scenes.insert_ready), so a section is never empty.
     At most MAX_FRESH new pictures a blog, each paid for once, and none while it could not be used (not_wanted).
  2. A lifestyle scene showing a product that this blog or another one already shows (give_touch). The scene is made
     anyway; it only gets its own camera view, so it costs nothing extra.
The touch (TOUCHES) changes the view, light and setting only. The product itself is copied exactly from its real photo by
blog_scenes.strict_products_rule, and a new picture is used only after Claude's print check passed it.

Errors: nothing here is shown as a failed save. A fresh picture that cannot be made, fails the print check or is not ready
in time falls back quietly to a store photo of the same kind that no blog uses (use_spare_photo), else the original photo
stays; the reason is kept on the scene (article_scenes.error, shown in the editor) and logged."""
from __future__ import annotations

import html
import json
import logging
import re
from collections import Counter
from dataclasses import dataclass

from ..config import config
from ..db import Row, all_rows, get, now, run
from ..util import HttpError, s, similarity
from .scorecard import picture_key

log = logging.getLogger(__name__)

MAX_FRESH = 3      # new pictures of repeated store photos in one blog (owner, 2026-12-22)
NOT_IN_TIME = "The new picture was not ready before the blog was finished, so it was not made."
_IMG = re.compile(r"<img\b[^>]*>", re.I)
_SRC = re.compile(r'\bsrc="([^"]+)"', re.I)
_FIGURE = re.compile(r"<figure\b[^>]*>.*?</figure>", re.I | re.S)
_H2 = re.compile(r"<h2\b[^>]*>(.*?)</h2>", re.I | re.S)
_TAGS = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class Touch:
    """One way to show a product differently. `setting` is only for a picture of the product on its own: a planned scene
    keeps the place and moment the article describes. No textile is named here, or the picture would need that product too."""

    key: str
    camera: str
    setting: str
    alt: str


TOUCHES = (
    Touch("close-up", "a close view from about half a metre, the product filling most of the frame, softly out of focus behind",
          "resting naturally on a wooden surface in soft daylight", "seen close up"),
    Touch("window-side", "a three-quarter view from the side with a window just out of frame",
          "beside a window in low morning light with long, soft shadows", "in morning light by a window"),
    Touch("from-above", "looking straight down from above",
          "neatly arranged on a pale wooden surface with one or two simple everyday objects near it", "seen from above"),
    Touch("in-the-room", "an eye-level view from a few steps back, with the room softly visible behind",
          "in use where it belongs in a lived-in home", "in use at home"),
    Touch("low-angle", "a low view across the product, showing its print and weave",
          "in its usual place, lit from one side by daylight", "with its print and weave in view"),
    Touch("lamp-light", "a three-quarter view from slightly above, from the opposite side to the main light",
          "in a quiet corner of the home lit by one warm lamp in the evening", "in warm lamp light"),
    Touch("on-the-shelf", "a straight-on view at shelf height with space around the product",
          "ready to use on a wooden shelf or sideboard, beside a woven basket", "ready to use on a shelf"),
    Touch("through-the-doorway", "a view from further away, framed by a doorway or a piece of furniture at one side",
          "in its place in a calm, daylit room", "in a daylit room"),
)
_BY_KEY = {t.key: t for t in TOUCHES}
# Real samples of 22 Dec 2026: 2 of 3 invented what the product photo does not show, a striped border on folded napkins and
# a large blank patch on an opened one; a later one copied the photo's napkin ring as a tangle of wire. Sent with every
# fresh picture, whose only guide is that one photo. "Does not show" matters: some products really have plain cloth.
AS_PHOTOGRAPHED = ("Show only what the product photo lets you see. Keep a cloth folded, gathered or laid the way it is in that photo: "
                   "do not open it out, turn it over or show its reverse or any part the photo does not show. The pattern covers the "
                   "cloth exactly as far as it does in the photo: add no blank or plain area, border, stripe, band or coloured edge that "
                   "the photo does not show. Keep the colours as deep as in the photo, whatever the light. Take only the "
                   "product from the photo, not the props around it (rings, plates, cutlery, flowers), and lay nothing on the cloth.")


def enabled() -> bool:
    return bool(config.seo_fresh_pictures)


# ---------------------------------------------------------------- finding repeats

def _picture_keys(body: str) -> list[str]:
    return [picture_key(html.unescape(src)) for src in _SRC.findall(" ".join(_IMG.findall(body or "")))]


def photos_elsewhere(brand_id: str, article_id: int) -> Counter[str]:
    """How many of the brand's other blogs show each picture, featured image included."""
    seen: Counter[str] = Counter()
    for r in all_rows("SELECT image_url, body_html FROM articles WHERE brand_id = ? AND id != ?", brand_id, article_id):
        keys = set(_picture_keys(r["body_html"]))
        if r["image_url"]:
            keys.add(picture_key(r["image_url"]))
        seen.update(keys)
    return seen


def repeated_photos(a: Row) -> list[Row]:
    """The store photos in the article's text to replace, in story order, each with the `heading` it sits under: every copy
    of one that another blog of the brand already shows, and every copy after the first of one that only this blog shows."""
    seen = set(photos_elsewhere(a["brand_id"], a["id"]))
    products = {picture_key(p["image_url"]): p for p in _products(a["brand_id"])}
    repeats = []
    for img in _IMG.finditer(a["body_html"] or ""):
        for key in _picture_keys(img.group(0)):
            if key in products and key in seen:
                repeats.append({**products[key], "heading": _heading_above(a["body_html"], img)})
            seen.add(key)
    return repeats


def _products(brand_id: str) -> list[Row]:
    return all_rows("SELECT title, url, image_url, product_type FROM products WHERE brand_id = ? AND image_url != ''", brand_id)


def _titles(scene: Row) -> set[str]:
    """The products a scene shows: what was really sent to the image service, else what the writer planned."""
    return set(json.loads(scene["shown_json"] or "[]") or json.loads(scene["products_json"] or "[]"))


def _already_shown(a: Row, sc: Row, refs: list[dict]) -> bool:
    """True when this blog or another one of the brand already shows one of the scene's products."""
    photos = {picture_key(r["url"]) for r in refs}
    here = {*_picture_keys(a["body_html"]), picture_key(a["image_url"] or "")}
    if photos & here or photos & set(photos_elsewhere(a["brand_id"], a["id"])):
        return True
    titles = {r["title"] for r in refs}
    made = all_rows("SELECT shown_json, products_json FROM article_scenes WHERE brand_id = ? AND id != ? AND status = 'ready'", a["brand_id"], sc["id"])
    return any(titles & _titles(m) for m in made)


# ---------------------------------------------------------------- the different touch

def choose_touch(brand_id: str, article_id: int, titles: set[str]) -> Touch:
    """The touch this blog has not used yet and that these products have had least often in the brand's blogs."""
    rows = all_rows("SELECT article_id, touch, shown_json, products_json FROM article_scenes WHERE brand_id = ? AND touch != ''", brand_id)
    in_blog = {r["touch"] for r in rows if r["article_id"] == article_id}
    had = Counter(r["touch"] for r in rows if titles & _titles(r))
    return min(TOUCHES, key=lambda t: (t.key in in_blog, had[t.key]))


def give_touch(a: Row, sc: Row, refs: list[dict]) -> Row:
    """The scene as it is to be made: with its own touch when it repeats a product. What it shows is remembered, so the
    next blog with the same product gets a different one. A scene made again keeps its touch."""
    if not (sc["replaces_url"] or enabled()):
        return sc
    titles = {r["title"] for r in refs}
    touch = sc["touch"]
    if not touch and (sc["replaces_url"] or _already_shown(a, sc, refs)):
        touch = choose_touch(a["brand_id"], a["id"], titles).key
    alt = s(f"{refs[0]['title']}, {_BY_KEY[touch].alt}", 250) if sc["replaces_url"] and touch in _BY_KEY else sc["alt_text"]
    shown = json.dumps(sorted(titles))
    run("UPDATE article_scenes SET touch = ?, shown_json = ?, alt_text = ?, updated_at = ? WHERE id = ?", touch, shown, alt, now(), sc["id"])
    return {**sc, "touch": touch, "shown_json": shown, "alt_text": alt}


def look_line(sc: Row) -> str:
    """The prompt's words for a scene's touch, or "" when it has none."""
    touch = _BY_KEY.get(sc.get("touch") or "")
    if not touch:
        return ""
    fresh = bool(sc.get("replaces_url"))
    setting = f" Setting: {touch.setting}." if fresh else ""
    return (f"Our blogs already show this product, so this picture must look clearly different from its product photo and from "
            f"earlier pictures. Camera: {touch.camera}.{setting} Change only the view, light, styling and arrangement, never the "
            "product; where this does not fit the article's season, time of day or the scene, follow the article."
            + (f"\n{AS_PHOTOGRAPHED}" if fresh else ""))


# ---------------------------------------------------------------- fresh pictures for repeated store photos

def _heading_above(body: str, img: re.Match[str]) -> str:
    """The section heading a picture sits under ("" in the opening), as article_scenes.after_heading keeps it."""
    heads = [m for m in _H2.finditer(body) if m.start() < img.start()]
    return s(html.unescape(_TAGS.sub("", heads[-1].group(1))).strip(), 200) if heads else ""


def _copies(body: str, photo_url: str) -> list[re.Match[str]]:
    want = picture_key(photo_url)
    return [m for m in _IMG.finditer(body) if want in _picture_keys(m.group(0))]


def _copy_under(body: str, photo_url: str, heading: str) -> re.Match[str] | None:
    return next((m for m in _copies(body, photo_url) if _heading_above(body, m) == heading), None)


def being_written(a: Row) -> bool:
    """Only a new blog gets fresh pictures. A live one whose text is being revised is a draft again, but keeps its own."""
    from .ai_images import AUTO_ATTACH
    return a["status"] in AUTO_ATTACH and not a["shopify_published"]


def _editable(article_id: int) -> Row | None:
    a = get("SELECT * FROM articles WHERE id = ?", article_id)
    return a if a and being_written(a) else None


def plan_fresh(article_id: int) -> int:
    """Queue a new picture for each repeated store photo of a blog being written, at most MAX_FRESH; the rest, or all of them
    while AI pictures are off, become unused store photos. Safe to call again. Returns how many were queued."""
    from . import ai_images, image_prompts
    a = _editable(article_id) if enabled() else None
    if not a:
        return 0
    scenes = all_rows("SELECT position, replaces_url, image_url FROM article_scenes WHERE article_id = ?", article_id)
    ordered = [r for r in scenes if r["replaces_url"]]
    in_text = set(_picture_keys(a["body_html"]))
    open_orders = [picture_key(r["replaces_url"]) for r in ordered if picture_key(r["image_url"]) not in in_text]
    repeats = _not_ordered(repeated_photos(a), open_orders)
    can_make = ai_images.active() and not ai_images.check_unavailable()
    room = max(0, MAX_FRESH - len(ordered)) if can_make else 0
    position = max((r["position"] for r in scenes), default=-1) + 1
    for i, p in enumerate(repeats[:room]):
        _queue_fresh(a, p, position + i)
    for p in repeats[room:]:
        use_spare_photo(article_id, p["image_url"], p["heading"])
    if repeats[:room]:
        image_prompts.kick()
    return len(repeats[:room])


def _not_ordered(repeats: list[Row], open_orders: list[str]) -> list[Row]:
    """The repeats no fresh picture was ordered for yet; a photo shown twice needs two."""
    left = Counter(open_orders)
    out = []
    for p in repeats:
        key = picture_key(p["image_url"])
        if left[key]:
            left[key] -= 1
        else:
            out.append(p)
    return out


def _queue_fresh(a: Row, product: Row, position: int) -> None:
    title, t = product["title"], now()
    run("""INSERT INTO article_scenes (article_id, brand_id, position, after_heading, description, alt_text, products_json, replaces_url,
                                       status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?, 'queued', ?, ?)""",
        a["id"], a["brand_id"], position, product["heading"],
        s(f"A new picture of “{title}”, on its own as the subject.", 800), s(title, 250), json.dumps([title]), product["image_url"], t, t)


def own_photo(sc: Row) -> list[dict]:
    """The one reference of a fresh picture: the very photo it replaces (two products can share a title)."""
    return [{"title": title, "url": sc["replaces_url"]} for title in json.loads(sc["products_json"])]


def not_wanted(a: Row, sc: Row) -> str:
    """Why a queued fresh picture must not be paid for, or "": asked just before it is made, because it may have waited."""
    from . import ai_images
    if not enabled():
        return "Fresh pictures were switched off before this one was made."
    if not being_written(a):
        return "The blog is no longer being written, so its pictures stay as they are."
    if not _still_repeated(a, sc["replaces_url"]):
        return "The photo is no longer repeated in the text, so a new picture is not needed."
    return ai_images.check_unavailable()


def _still_repeated(a: Row, photo_url: str) -> bool:
    return picture_key(photo_url) in {picture_key(p["image_url"]) for p in repeated_photos(a)}


def swap_photo(body: str, sc: Row) -> str | None:
    """The text with a repeated photo replaced by its fresh picture, the caption and product link kept: the copy under the
    scene's own heading, else (the first time only) any copy. None when there is no such photo."""
    old = _copies(body, sc["replaces_url"])
    img = _copy_under(body, sc["replaces_url"], sc["after_heading"]) or (old[0] if old and not sc["inserted"] else None)
    if not img:
        return None
    new = f'<img src="{html.escape(sc["image_url"])}" alt="{html.escape(sc["alt_text"])}" loading="lazy">'
    return body[:img.start()] + new + body[img.end():]


def print_problem(a: Row, refs: list[dict], url: str) -> str:
    """Why a fresh picture may not be used, or "" when Claude's print check passed it."""
    from . import ai_images
    chk = ai_images._check(a, refs, url)
    if "skipped" in chk:
        return f"The new picture was not used. {chk['skipped']}"
    if chk["faithful"] and chk["looks_real"]:
        return ""
    return f"The new picture did not pass the print check ({chk['problems'] or 'the print differs'}), so it was not used."


# ---------------------------------------------------------------- when a fresh picture cannot be made

def _same_kind(p: Row, old: Row) -> bool:
    from .blog_scenes import kinds_of
    kinds = kinds_of([old])
    if kinds:
        return kinds_of([p]) == kinds
    return bool(old["product_type"]) and p["product_type"] == old["product_type"]


def use_spare_photo(article_id: int, old_url: str, heading: str = "") -> bool:
    """Replace a repeated store photo (the copy under `heading`, else the first) with one of the same kind of product that no
    blog of the brand shows. False when there is none, the photo is not repeated any more, or the article is no longer being
    written: the original photo then stays."""
    from . import articles
    a = _editable(article_id) if enabled() else None
    if not a or not _still_repeated(a, old_url):
        return False
    products = _products(a["brand_id"])
    old = next(p for p in products if picture_key(p["image_url"]) == picture_key(old_url))
    img = _copy_under(a["body_html"], old_url, heading) or _copies(a["body_html"], old_url)[0]
    taken = {*photos_elsewhere(a["brand_id"], article_id), *_picture_keys(a["body_html"]), picture_key(a["image_url"] or "")}
    spare = [p for p in products if picture_key(p["image_url"]) not in taken and _same_kind(p, old)]
    if not spare:
        log.info("Article %s keeps a repeated photo of %s: no unused photo of that kind", article_id, old["title"])
        return False
    best = max(spare, key=lambda p: similarity(p["title"], f"{old['title']} {a['title']}"))
    place = next((f for f in _FIGURE.finditer(a["body_html"]) if f.start() <= img.start() < f.end()), img)
    body = a["body_html"][:place.start()] + _photo_figure(best) + a["body_html"][place.end():]
    try:
        articles.save_article(None, article_id, {"body_html": body}, note="A repeated photo was replaced by an unused one")
    except HttpError as e:
        log.info("Repeated photo not replaced in article %s: %s", article_id, e.message)
        return False
    return True


def _photo_figure(p: Row) -> str:
    title = html.escape(p["title"])
    caption = f'<a href="{html.escape(p["url"])}">{title}</a>' if p["url"] else title
    return f'<figure><img src="{html.escape(p["image_url"])}" alt="{title}" loading="lazy"><figcaption>{caption}</figcaption></figure>'


def settle(article_id: int) -> None:
    """The blog is about to be approved: fresh pictures that are not ready give way to unused store photos, and those not
    started are dropped so nothing is paid for a picture the blog can no longer take."""
    for sc in all_rows("SELECT * FROM article_scenes WHERE article_id = ? AND replaces_url != '' AND status IN ('queued', 'working')", article_id):
        run("UPDATE article_scenes SET status = 'failed', error = ?, next_at = NULL, updated_at = ? WHERE id = ? AND status = 'queued'",
            NOT_IN_TIME, now(), sc["id"])
        use_spare_photo(article_id, sc["replaces_url"], sc["after_heading"])

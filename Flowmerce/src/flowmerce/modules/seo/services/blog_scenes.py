"""Lifestyle pictures inside a blog: picture-led articles (owner request 2026-11-30: "more images with less content", so a
blog also works as marketing content in emails).

Each Claude draft plans 7-8 pictures telling the title's journey in order, one per section; for the moments the store's
product photos cannot show (a laid table, a styled bed, hands at work) it names up to MAX_SCENES scenes.
For each scene, once automatic images are switched on and an image API key is set (services/ai_images.active):
  1. The prompt is built here: the scene, the article's theme and section, the brand's visual style (services/image_prompts),
     and the fixed rules (a real photograph, no words or logos). A store product the scene names goes with the prompt as a
     reference photo and must be shown exactly as it is (references_for). STRICT RULE (owner, 2026-12-02): every picture shows
     only our own catalogue products and prints; a picture no product can be matched to is not made (NO_PRODUCT).
  2. The image API makes it (integrations/image_gen) and it goes to the store's Shopify Files, like the featured image.
  3. It is put into the article as a <figure> at the end of the section under its heading (after_heading), but only while
     the article is still being written (idea, draft, changes requested): an approved or live article keeps its text, and the
     picture waits in the editor ("Add to the article").
Scenes share the featured image's spending limits (services/ai_images: dailyLimit, monthlyUsd) and its worker
(services/image_prompts._drain). Automatic blogs and Write a blog wait for them (autopilot, at most ai_images.WAIT_MINUTES)
before the article is approved."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from ..audit import audit
from ..db import Row, all_rows, get, now, run
from ..integrations import image_gen, shopify
from ..util import HttpError, s, slugify
from . import dropbox_archive, learning, picture_variety
from .brands import brand

log = logging.getLogger(__name__)

SIZE = {"ratio": "4:3", "width": 1600, "height": 1200}   # inside the article body: landscape reads well on a phone and in an email
MAX_ERRORS = 3
RETRY_MINUTES = 10
MAX_SCENES = 5     # with the product photos, 7-8 pictures telling the title's journey (owner request 2026-11-30)
_H2 = re.compile(r"<h2\b[^>]*>(.*?)</h2>", re.I | re.S)
_TAGS = re.compile(r"<[^>]+>")


def _in(minutes: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _set(scene_id: int, **cols: Any) -> None:
    cols["updated_at"] = now()
    run(f"UPDATE article_scenes SET {', '.join(f'{k} = ?' for k in cols)} WHERE id = ?", *cols.values(), scene_id)


def plan(article_id: int, brand_id: str, scenes: list[dict]) -> int:
    """Queue the scenes Claude named for an article (replacing any not made yet). Returns how many were queued."""
    run("DELETE FROM article_scenes WHERE article_id = ? AND status IN ('queued', 'failed')", article_id)
    have = get("SELECT COUNT(*) n FROM article_scenes WHERE article_id = ?", article_id)["n"]  # type: ignore[index]
    t = now()
    n = 0
    for i, sc in enumerate(scenes[: max(0, MAX_SCENES - have)]):
        run("""INSERT INTO article_scenes (article_id, brand_id, position, after_heading, description, alt_text, products_json, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?, 'queued', ?, ?)""", article_id, brand_id, have + i, s(sc.get("after_heading", ""), 200),
            s(sc["description"], 800), s(sc.get("alt", ""), 250), json.dumps([s(x, 200) for x in (sc.get("products") or [])][:3]), t, t)
        n += 1
    if n:
        from . import image_prompts
        image_prompts.kick()
    return n


def scenes_of(article_id: int) -> list[Row]:
    return all_rows("SELECT * FROM article_scenes WHERE article_id = ? ORDER BY position, id", article_id)


def still_working(article_id: int, since: str) -> bool:
    """For a blog being written by Flowmerce: True while one of its scenes can still be made and the wait has not run out."""
    from . import ai_images
    if not ai_images.active() or not get("SELECT 1 FROM article_scenes WHERE article_id = ? AND status IN ('queued', 'working')", article_id):
        return False
    started = datetime.fromisoformat(since.replace("Z", "+00:00"))
    return datetime.now(timezone.utc) - started < timedelta(minutes=ai_images.WAIT_MINUTES)


def _stems(text: str) -> set[str]:
    """Words of `text` cut to 5 letters, so "striped" meets "stripe" and "runners" meets "runner"."""
    from ..util import _STOP, norm_keyword
    return {w[:5] for w in norm_keyword(text).split(" ") if len(w) > 2 and w not in _STOP}


# The textiles a product title or a picture's words name. Owner, 2026-12-05: Gemini kept painting a plain green tablecloth
# the store does not sell, because a plan asked for "a plain green cloth" and no tablecloth photo went with it. Every
# textile a picture's words name now gets a real product photo of that kind, or the picture is told to leave it out.
KINDS: dict[str, tuple[str, str]] = {   # kind: (pattern in a product title, pattern in a picture's words)
    "tablecloth": (r"table ?cloth",
                   r"\btable ?cloths?\b|\b(?:plain|green|red|white|cream|cotton|linen|solid|printed)\s+cloths?\b(?!\s+napkin)"
                   r"|\btable\b[^.]{0,40}\bdressed in\b"),
    "runner": (r"runner", r"\brunners?\b"),
    "napkin": (r"napkin", r"\bnapkins?\b"),
    "placemat": (r"place ?mat", r"\bplace ?mats?\b"),
    "stocking": (r"stocking", r"\bstockings?\b"),
    "cushion": (r"cushion|pillow", r"\bcushions?\b|\bpillows?\b"),
    "quilt": (r"quilt", r"\bquilts?\b"),
}
LEAVE_OUT = {"tablecloth": "no tablecloth (the bare wooden table top shows)", "runner": "no table runner", "napkin": "no napkins",
             "placemat": "no placemats", "stocking": "no stockings", "cushion": "no cushions or pillows", "quilt": "no quilt"}
MAX_REFS = 4
# Plans made before 2 Dec asked for plain, unprinted fabric (the rule then). That wording is taken out before a picture is made.
_PLAIN = re.compile(r"\b(?:plain|solid(?:[- ]colou?red)?|unpatterned)\s+(?=(?:[\w-]+\s+){0,2}(?:cotton|linens?|cloths?|fabrics?"
                    r"|table ?cloths?|runners?|napkins?)\b)", re.I)
_NO_PRINTS = re.compile(r"[;,]?\s*\(?\bno (?:printed )?(?:patterns?|prints?)(?: or (?:patterns?|prints?))?\)?", re.I)


def clean_description(text: str) -> str:
    """A picture's words without the old "plain cloth, no printed patterns" wording: the products rule decides the fabric."""
    t = _PLAIN.sub("", _NO_PRINTS.sub("", text or ""))
    t = re.sub(r"([.,;])[.,;]+", r"\1", re.sub(r"\s+([.,;])", r"\1", t))
    return re.sub(r"\s{2,}", " ", t).strip()


def kinds_named(text: str) -> set[str]:
    return {k for k, (_title, said) in KINDS.items() if re.search(said, text or "", re.I)}


def kinds_of(refs: list[dict]) -> set[str]:
    return {k for r in refs for k, (title, _said) in KINDS.items() if re.search(title, r["title"], re.I)}


def cover_kinds(a: Row, text: str, refs: list[dict], limit: int = MAX_REFS) -> list[dict]:
    """`refs` plus, for every textile `text` names that no reference shows, the catalogue product of that kind closest to the
    article and to the products already chosen (so an Agate Green napkin brings the Agate Green tablecloth)."""
    from ..util import similarity
    missing = kinds_named(text) - kinds_of(refs)
    if not missing:
        return refs
    rows = all_rows("SELECT title, url, image_url FROM products WHERE brand_id = ? AND image_url != ''", a["brand_id"])
    body = a["body_html"] or ""
    context = f"{a['title']} {text} " + " ".join(r["title"] for r in refs)
    want = _stems(context)
    out = list(refs)
    for k in [k for k in KINDS if k in missing]:          # the tablecloth first: it covers most of a table picture
        cands = [p for p in rows if re.search(KINDS[k][0], p["title"], re.I) and all(p["image_url"] != r["url"] for r in out)]
        if cands and len(out) >= limit:
            # full: a second product of a kind already shown (a third napkin) makes room for the missing kind
            spare = next((i for i in range(len(out) - 1, -1, -1) if kinds_of([out[i]]) and kinds_of([out[i]]) <= kinds_of(out[:i])), None)
            if spare is None:
                continue
            out.pop(spare)
        if cands:
            best = max(cands, key=lambda p: (len(_stems(p["title"]) & want) + (1 if p["url"] and p["url"] in body else 0),
                                             similarity(p["title"], context)))
            out.append({"title": best["title"], "url": best["image_url"]})
    return out


def references_for(a: Row, sc: Row, limit: int = 3) -> list[dict]:
    """The products the picture names (_named_references), plus a real product for every textile its words name that those
    do not show (cover_kinds)."""
    words = clean_description(f"{sc['description']} {sc.get('alt_text') or ''}")
    return cover_kinds(a, words, _named_references(a, sc, limit))


def _named_references(a: Row, sc: Row, limit: int = 3) -> list[dict]:
    """The catalogue products a picture shows, as reference photos [{title, url}], at most `limit`. STRICT RULE (owner,
    2026-12-02): a picture shows only our own products and prints, so this list is never meant to be empty:
      1. the exact titles Claude listed for the scene (products_json);
      2. products the scene's words name (at least 2 and 60% of a title's words; products the article links to win ties);
      3. failing both, the products the article itself links to, closest to the scene first.
    An empty answer means no product could be found; the picture is then not made (no invented prints)."""
    from ..util import similarity
    rows = all_rows("SELECT title, url, image_url FROM products WHERE brand_id = ? AND image_url != ''", a["brand_id"])
    body = a["body_html"] or ""
    out: list[dict] = []

    def add(p: Row) -> None:
        if len(out) < limit and all(p["image_url"] != r["url"] for r in out):
            out.append({"title": p["title"], "url": p["image_url"]})
    try:
        named = [str(x).strip().lower() for x in json.loads(sc.get("products_json") or "[]")]
    except (ValueError, TypeError):
        named = []
    by_title = {p["title"].strip().lower(): p for p in rows}
    for n in named:
        if n in by_title:
            add(by_title[n])
    if out:
        return out
    said = _stems(f"{sc['description']} {sc.get('alt_text') or ''}")
    scored = []
    for p in rows:
        words = _stems(p["title"])
        hit = len(words & said)
        if words and hit >= 2 and hit / len(words) >= 0.6:
            scored.append((hit / len(words), bool(p["url"]) and p["url"] in body, hit, p))
    scored.sort(key=lambda t: (-t[0], -t[1], -t[2]))
    for *_rank, p in scored:
        add(p)
    if out:
        return out
    scene = f"{sc.get('after_heading') or ''} {sc['description']}"
    linked = [p for p in rows if p["url"] and p["url"] in body]
    for p in sorted(linked, key=lambda p: -similarity(p["title"], scene))[:2]:
        add(p)
    return out


# Owner, 2026-12-02: the samples looked "too AI generated". Sent with every AI picture (scenes, banners, the studio).
REALISM = ("REALISM: it must be indistinguishable from a real photograph taken by a professional interiors photographer in a real, "
           "lived-in home with a full-frame camera and a 35-50 mm lens, not a render. Use one natural light source (a window or "
           "lamps) with soft, uneven fall-off, real shadows under and between objects and slightly warmer and cooler areas; a "
           "slightly off-centre, hand-held viewpoint, not perfectly symmetrical; shallow but natural depth of field. Show real "
           "fabric behaviour: cotton with visible weave, small creases and fold lines from storage, a corner that is not perfectly "
           "straight, gentle draping and weight, and stockings that hang a little unevenly with soft folds and filled shapes. Add "
           "the small imperfections of real life: objects not perfectly aligned, a candle burnt a little, a slight scuff on wood, a "
           "few stray needles, varied spacing. Natural, slightly muted colour, fine sensor grain, no HDR. Avoid anything "
           "too clean, glossy, plastic, waxy, over-sharpened, evenly lit, perfectly repeated or perfectly symmetrical, and no "
           "illustration, cartoon or 3D-render look.")

NO_PRODUCT = ("No product from our catalogue could be matched to this picture, so it was not made (strict rule: pictures show only "
              "our own products). Choose a product photo for it in Pictures, or name a catalogue product in its description.")


def strict_products_rule(brand_name: str, refs: list[dict]) -> str:
    """The rule every AI picture is sent with (owner, 2026-12-02): only our own products and prints, copied exactly."""
    names = "; ".join(f"“{r['title']}”" for r in refs)
    return (f"STRICT RULE: the attached reference photos show real products sold by {brand_name}: {names}. These are the ONLY "
            "textiles allowed in the picture: every tablecloth, runner, napkin, placemat, cushion, stocking, throw or other fabric "
            "you show must be one of these products, reproduced EXACTLY as in its photo: the same block-print motifs, pattern "
            "repeat, scale of the print, colours, borders, stripes, stitching, edges and proportions, recognisable as the identical "
            "item; do not redraw, simplify, recolour, restyle or improve it. Do NOT add any other fabric at all, plain or patterned: "
            "if there is no napkin among the products, show no napkins. Do NOT add tassels, fringe, pom-poms, lace, piping, "
            "ruffles or any trim that the product's photo does not show. Never invent a design. Take only the products from the "
            "photos; the room, styling, light, camera angle and composition come from the scene description.")


def prompt_for(a: Row, sc: Row, refs: list[dict] | None = None) -> str:
    """What the image API is asked for: the scene, the brand's look, and the rules Flowmerce owns. `refs`: the products whose
    photos go with the prompt (references_for)."""
    from . import image_prompts
    try:
        style = image_prompts._style_text(a["brand_id"])
    except HttpError:
        style = ""
    b = brand(a["brand_id"])
    product = strict_products_rule(b.name, refs or [])
    description = clean_description(sc["description"])
    absent = [LEAVE_OUT[k] for k in sorted(kinds_named(description) - kinds_of(refs or []))]
    return "\n".join(p for p in [
        f"A realistic editorial lifestyle photograph for a blog article by {b.name}, an online store of hand block-printed cotton home "
        f"textiles. The article: “{a['title']}”." + (f" What it is about: {a['meta_description'].strip()}" if a["meta_description"] else ""),
        f"This picture sits in the section “{sc['after_heading']}”." if sc["after_heading"] else "",
        f"The scene: {description}",
        picture_variety.look_line(sc),
        ("None of our product photos shows these, so leave them out of the picture: " + "; ".join(absent) + ".") if absent else "",
        "Follow the article's theme and setting strictly: the same occasion, season, time of day, type of room, country and mood that "
        "the article and the scene describe. Add nothing from another occasion, holiday, season or culture, and no props the scene "
        "does not call for; the picture must read as part of this article and no other.",
        f"The brand's photographic style: {style}" if style else "",
        learning.prompt_block(a["brand_id"], ("pictures",)),
        product,
        f"Format: a landscape image, aspect ratio {SIZE['ratio']}, {SIZE['width']} × {SIZE['height']} pixels.",
        REALISM,
        "Do not include any words, letters, numbers, logos, watermarks, borders, frames or collage panels.",
    ] if p)


def process_next() -> str:
    """Make the next queued scene. Returns "done", "retry", "failed", "wait" (a spending limit is reached) or "empty"."""
    from . import ai_images
    if not ai_images.active():
        return "empty"
    rows = all_rows("""SELECT * FROM article_scenes WHERE status = 'queued' AND (next_at IS NULL OR next_at <= ?)
                       AND brand_id NOT IN (SELECT brand_id FROM automation_state WHERE paused = 1) ORDER BY created_at, position LIMIT 1""", now())
    if not rows:
        return "empty"
    sc = rows[0]
    if not ai_images.room():
        return "wait"
    if run("UPDATE article_scenes SET status = 'working', attempts = attempts + 1, updated_at = ? WHERE id = ? AND status = 'queued'",
           now(), sc["id"]).changes != 1:
        return "retry"
    a = get("SELECT * FROM articles WHERE id = ?", sc["article_id"])
    if not a:
        return "done"
    unwanted = picture_variety.not_wanted(a, sc) if sc["replaces_url"] else ""
    if unwanted:       # nothing is paid for a picture the blog could not use
        return _error(sc, unwanted, False)
    refs = picture_variety.own_photo(sc) if sc["replaces_url"] else references_for(a, sc)
    if not refs:       # strict rule: never a picture without our own products
        return _error(sc, NO_PRODUCT, False)
    sc = picture_variety.give_touch(a, sc, refs)
    try:
        photos = [ai_images._download(r["url"]) for r in refs]
    except Exception as e:  # noqa: BLE001 - never make the picture without its products
        return _error(sc, f"A product photo could not be downloaded ({type(e).__name__}).", True)
    try:
        data, mime = image_gen.generate(prompt_for(a, sc, refs), photos, SIZE["ratio"], SIZE["width"], SIZE["height"])
    except image_gen.ImageGenError as e:
        ai_images._record(a["brand_id"], a["id"], "scene", False, str(e))
        return _error(sc, str(e), e.retryable)
    ai_images._record(a["brand_id"], a["id"], "scene", True)
    ext = "png" if "png" in mime else "webp" if "webp" in mime else "jpg"
    name = f"{slugify(a['handle'] or a['title'])[:60]}-scene-{sc['position'] + 1}.{ext}"
    try:
        url = shopify.upload_image(brand(a["brand_id"]), data, name, mime, sc["alt_text"])
    except shopify.MissingScope:
        return _error(sc, ai_images.SCOPE_HELP, False)
    except RuntimeError as e:
        # A fresh picture is paid for once only: another try would go past what a blog may cost (owner, 2026-12-22).
        return _error(sc, f"Shopify did not store the picture: {e}", not sc["replaces_url"])
    else:
        dropbox_archive.archive(a["brand_id"], name, data)     # the team's copy in Dropbox; never stops the blog
    finally:
        del data
    problem = picture_variety.print_problem(a, refs, url) if sc["replaces_url"] else ""
    if problem:
        return _error(sc, problem, False)
    _set(sc["id"], status="ready", image_url=url, error=None, next_at=None)
    insert_ready(a["id"])
    return "done"


def _error(sc: Row, message: str, retryable: bool) -> str:
    if retryable and sc["attempts"] < MAX_ERRORS:
        _set(sc["id"], status="queued", error=s(message, 500), next_at=_in(RETRY_MINUTES))
        return "retry"
    _set(sc["id"], status="failed", error=s(message, 500), next_at=None)
    if sc["replaces_url"]:
        log.info("Fresh picture for article %s not used: %s", sc["article_id"], message)
        picture_variety.use_spare_photo(sc["article_id"], sc["replaces_url"], sc["after_heading"])
    else:
        fill_gaps(sc["article_id"])
    return "failed"


def fill_gaps(article_id: int) -> int:
    """A lifestyle picture that could not be made leaves its section without a picture: product photos from the store fill
    the article up to the target again (only while it is being written). Returns how many were added."""
    from . import auto_blog
    return auto_blog.add_inline_images(article_id, int(auto_blog.settings()["inlineImages"]))


# ---------------------------------------------------------------- putting scenes into the article

def figure(url: str, alt: str) -> str:
    alt = s(alt or "A styled scene with hand block-printed cotton", 250).replace('"', "'")
    return f'<figure><img src="{url}" alt="{alt}" loading="lazy"><figcaption>{alt}</figcaption></figure>'


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", _TAGS.sub("", text)).strip().lower()


def place(body: str, after_heading: str, fig: str) -> str:
    """Put a figure at the end of the section under `after_heading` (just before the next <h2>, or at the end). A heading that
    is not found: before the last <h2> (usually the FAQ), else at the end."""
    heads = list(_H2.finditer(body))
    want = _norm(after_heading)
    idx = next((i for i, m in enumerate(heads) if want and _norm(m.group(1)) == want), None)
    if idx is None:
        idx = next((i for i, m in enumerate(heads) if want and (want in _norm(m.group(1)) or _norm(m.group(1)) in want)), None)
    if idx is not None:
        cut = heads[idx + 1].start() if idx + 1 < len(heads) else len(body)
    elif len(heads) >= 2:
        cut = heads[-1].start()
    else:
        cut = len(body)
    return body[:cut] + fig + body[cut:]


def _put_in(body: str, sc: Row, force: bool) -> str:
    """The text with a made picture in it: in place of the photo it replaces, else under its heading. A replacement whose
    photo left the text before it was ready is not needed any more, unless a person asks for it (`force`); one that was in
    the text and was dropped by a revision goes back under its heading like any other."""
    if sc["replaces_url"]:
        swapped = picture_variety.swap_photo(body, sc)
        if swapped is not None or not (force or sc["inserted"]):
            return swapped or body
    return place(body, sc["after_heading"], figure(sc["image_url"], sc["alt_text"]))


def insert_ready(article_id: int, user: Row | None = None, force: bool = False) -> int:
    """Put every made scene that is not in the article yet into it, in one new version. Only while the article is being
    written, unless `force` (a person pressed "Add to the article", which sends an approved article back for review).
    Returns how many were put in."""
    from . import articles
    from .ai_images import AUTO_ATTACH
    a = get("SELECT * FROM articles WHERE id = ?", article_id)
    if not a or (not force and a["status"] not in AUTO_ATTACH) or a["status"] == "scheduled":
        return 0
    body = a["body_html"] or ""
    todo = [sc for sc in scenes_of(article_id) if sc["status"] == "ready" and sc["image_url"] and sc["image_url"] not in body]
    for sc in todo:
        body = _put_in(body, sc, force)
    todo = [sc for sc in todo if sc["image_url"] in body]
    if not todo:
        return 0
    try:
        articles.save_article(user, article_id, {"body_html": body}, note=f"{len(todo)} lifestyle picture{'s' if len(todo) > 1 else ''} made by AI ({image_gen.model()})")
    except HttpError as e:
        log.info("Lifestyle pictures not put into article %s: %s", article_id, e.message)
        return 0
    for sc in todo:
        _set(sc["id"], inserted=1)
    if user:
        audit(user, "article.scenes_added", "article", article_id, a["brand_id"], f"{len(todo)} lifestyle picture(s)")
    return len(todo)


def discard(user: Row, article_id: int, scene_id: int) -> None:
    """A person does not want this lifestyle picture: it leaves the article's list, so nothing puts it into the text later
    (a Claude revision, "Add made pictures"). Only one that is not in the text and not being made right now; the picture
    file itself stays in Shopify Files and Dropbox."""
    sc = get("SELECT * FROM article_scenes WHERE id = ? AND article_id = ?", scene_id, article_id)
    if not sc:
        raise HttpError(404, "Picture not found.")
    if sc["status"] == "working":
        raise HttpError(409, "This picture is being made right now. Discard it when it is done.", "busy")
    a = get("SELECT brand_id, body_html FROM articles WHERE id = ?", article_id)
    if sc["image_url"] and sc["image_url"] in ((a or {}).get("body_html") or ""):
        raise HttpError(409, "This picture is in the text. Use Remove to take it out of the text first.", "in_article")
    run("DELETE FROM article_scenes WHERE id = ?", scene_id)
    audit(user, "article.scene_discarded", "article", article_id, sc["brand_id"], f'{sc["status"]}: {s(sc["description"], 140)}',
          {"sceneId": scene_id, "imageUrl": sc["image_url"]})


def retry(user: Row, article_id: int) -> list[Row]:
    """Make the failed scenes again."""
    run("UPDATE article_scenes SET status = 'queued', attempts = 0, error = NULL, next_at = NULL, updated_at = ? WHERE article_id = ? AND status = 'failed'",
        now(), article_id)
    from . import image_prompts
    image_prompts.person_asked()     # runs even when the scheduler is off on this computer
    a = get("SELECT brand_id FROM articles WHERE id = ?", article_id)
    if a:
        audit(user, "article.scenes_retry", "article", article_id, a["brand_id"], "")
    return scenes_of(article_id)


def public(article_id: int) -> dict[str, Any]:
    """What the editor shows: each scene, whether it is in the article, and whether automatic images can make it now."""
    from . import ai_images
    a = get("SELECT body_html FROM articles WHERE id = ?", article_id)
    body = (a or {}).get("body_html") or ""
    return {"active": ai_images.active(), "configured": image_gen.configured(), "scenes": [
        {"id": sc["id"], "afterHeading": sc["after_heading"], "description": sc["description"], "alt": sc["alt_text"], "status": sc["status"],
         "imageUrl": sc["image_url"], "inArticle": bool(sc["image_url"]) and sc["image_url"] in body, "error": sc["error"]}
        for sc in scenes_of(article_id)]}

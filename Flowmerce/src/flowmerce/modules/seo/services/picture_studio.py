"""The picture studio (owner request 2026-12-02): choose or make the picture for one place in an article, one picture at a
time to keep the image cost down.

A place ("slot") is the featured image ("featured") or the picture under a heading in the text ("text:<heading>").
  remake  a new picture from the same plan: the featured image prompt (services/image_prompts) or the section's lifestyle
          scene (services/blog_scenes), with the person's optional note added.
  change  the picture on screen is sent back to the image API as the first reference with the person's words ("warmer
          light, fewer candles"); everything else is to stay as it is.
Either way the real product photos the plan names go along, so products stay exactly as they are (blog_scenes.references_for).
Each picture is made in the background (about half a minute), stored in Shopify Files and the team's Dropbox, and kept in
table picture_studio as the article's history ("Made before"). Nothing goes into the article until a person chooses
"Use this picture" in the editor and saves. Spending limits are the automatic pictures' own (ai_images.room)."""
from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Any

from ..audit import audit
from ..db import Row, all_rows, get, now, run
from ..integrations import image_gen, shopify
from ..util import HttpError, s, slugify
from . import ai_images, blog_scenes, dropbox_archive
from .brands import brand

log = logging.getLogger(__name__)

MAX_INSTRUCTION = 600
STALE_MINUTES = 10       # a picture still "working" after this (the app was restarted) is shown as failed
_H2 = re.compile(r"<h2\b[^>]*>(.*?)</h2>", re.I | re.S)
_TAGS = re.compile(r"<[^>]+>")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", _TAGS.sub("", text or "")).strip().lower()


def _section_text(body: str, heading: str, limit: int = 700) -> str:
    """The words of the section under `heading`, so a picture made for it follows what the section says."""
    heads = list(_H2.finditer(body or ""))
    want = _norm(heading)
    for i, m in enumerate(heads):
        if _norm(m.group(1)) == want:
            end = heads[i + 1].start() if i + 1 < len(heads) else len(body)
            return re.sub(r"\s+", " ", _TAGS.sub(" ", body[m.end():end])).strip()[:limit]
    return ""


def _scene_for(a: Row, heading: str) -> dict:
    """The planned lifestyle scene under `heading`, or one made up from the section's own words."""
    want = _norm(heading)
    for sc in blog_scenes.scenes_of(a["id"]):
        if want and _norm(sc["after_heading"]) == want:
            return dict(sc)
    words = _section_text(a["body_html"] or "", heading)
    desc = f"A picture for the article's section “{heading}”" + (f", which says: {words}" if words else ".")
    return {"id": 0, "after_heading": heading, "description": desc, "alt_text": heading}


def chosen_products(brand_id: str, titles: list) -> list[dict]:
    """The person's own choice of products for a picture: exact titles from this brand's catalogue, at most 3."""
    out: list[dict] = []
    for t in titles[:3]:
        p = get("SELECT title, image_url FROM products WHERE brand_id = ? AND lower(title) = lower(?) AND image_url != ''", brand_id, s(t, 200).strip())
        if not p:
            raise HttpError(400, f"“{s(t, 200)}” is not a product of this store.", "unknown_product")
        out.append({"title": p["title"], "url": p["image_url"]})
    return out


def _plan(a: Row, slot: str, chosen: list[dict] | None = None) -> tuple[str, list[dict], dict, str]:
    """(prompt, product references [{title, url}], size {ratio, width, height}, alt text) for a slot. `chosen`: products
    the person picked, used instead of the ones Flowmerce would match."""
    from .image_prompts import FORMAT
    if chosen:
        size = dict(blog_scenes.SIZE)
        if slot == "featured":
            f = FORMAT[a["brand_id"]]
            size = {"ratio": f["ratio"], "width": f["width"], "height": f["height"]}
            sc = {"id": 0, "after_heading": "", "description": f"The featured banner of the article “{a['title']}”.", "alt_text": a["title"]}
        else:
            sc = _scene_for(a, slot.split(":", 1)[1])
        sc["description"] = f"{sc['description']} Show these products together: " + "; ".join(r["title"] for r in chosen) + "."
        prompt = blog_scenes.prompt_for(a, sc, chosen).replace(
            f"aspect ratio {blog_scenes.SIZE['ratio']}, {blog_scenes.SIZE['width']} × {blog_scenes.SIZE['height']}",
            f"aspect ratio {size['ratio']}, {size['width']} × {size['height']}")
        return prompt, chosen, size, " and ".join(r["title"] for r in chosen)
    if slot == "featured":
        f = FORMAT[a["brand_id"]]
        size = {"ratio": f["ratio"], "width": f["width"], "height": f["height"]}
        p = get("SELECT prompt, references_json, alt_text, status FROM image_prompts WHERE article_id = ?", a["id"])
        refs = json.loads(p["references_json"] or "[]")[:3] if p else []
        if p and p["status"] == "ready" and p["prompt"] and refs:
            scene, _sep, rest = p["prompt"].partition("\n\n")     # compose(): Claude's scene, a blank line, then the fixed rules
            scene = blog_scenes.clean_description(scene)
            return f"{scene}\n\n{rest}" if rest else scene, blog_scenes.cover_kinds(a, scene, refs), size, p["alt_text"] or a["title"]
        sc = {"id": 0, "after_heading": "", "description": f"The featured banner of the article “{a['title']}”: one calm, inviting scene "
              "that shows what the article promises.", "alt_text": a["title"]}
    else:
        size = dict(blog_scenes.SIZE)
        sc = _scene_for(a, slot.split(":", 1)[1])
    refs = blog_scenes.references_for(a, sc)
    prompt = blog_scenes.prompt_for(a, sc, refs)
    if slot == "featured":
        prompt = prompt.replace(f"aspect ratio {blog_scenes.SIZE['ratio']}, {blog_scenes.SIZE['width']} × {blog_scenes.SIZE['height']}",
                                f"aspect ratio {size['ratio']}, {size['width']} × {size['height']}")
    return prompt, refs, size, sc.get("alt_text") or a["title"]


# Words that ask for something to be taken out of a picture: then no product photo is added for it.
_REMOVE = re.compile(r"\b(?:remove|take (?:off|away|out)|without|get rid of|delete|no more)\b", re.I)


def change_refs(a: Row, instruction: str, refs: list[dict]) -> list[dict]:
    """For "change": a textile the person asks for ("a matching tablecloth of our brand") gets its real product photo, unless
    they ask for something to be removed."""
    return refs if _REMOVE.search(instruction or "") else blog_scenes.cover_kinds(a, instruction, refs)


def _change_prompt(base_prompt: str, instruction: str, refs: list[dict], size: dict) -> str:
    """The original description is not sent again (owner, 2026-12-05): an old one asked for "a plain green cloth", so asking to
    change or remove that cloth kept bringing it back. `base_prompt` stays in the signature for callers."""
    names = " and ".join(f"“{r['title']}”" for r in refs)
    return "\n".join(p for p in [
        "Edit the FIRST attached picture. Change only this, as the person asked:",
        instruction.strip(),
        "Keep everything else as it is: the composition, room, setting, light and camera angle. Do not add text, letters, logos "
        "or watermarks.",
        (f"The other attached photo{'s show' if len(refs) > 1 else ' shows'} the real product{'s' if len(refs) > 1 else ''} {names}: "
         "wherever they appear, they must look exactly like those photos (same print, pattern, colours, borders and proportions). "
         "If the person asks for a different or new tablecloth, runner, napkin or other textile, use the matching product from these "
         "photos, never a plain or invented fabric.")
        if refs else "",
        f"It must stay a realistic photograph, aspect ratio {size['ratio']}.",
        blog_scenes.REALISM,
    ] if p)


def _public(r: Row) -> dict[str, Any]:
    status = r["status"]
    error = r["error"]
    if status == "working":
        started = datetime.fromisoformat(r["updated_at"].replace("Z", "+00:00"))
        if datetime.now(timezone.utc) - started > timedelta(minutes=STALE_MINUTES):
            status, error = "failed", "It was interrupted (the app restarted). Make it again."
    return {"id": r["id"], "slot": r["slot"], "mode": r["mode"], "instruction": r["instruction"], "status": status,
            "imageUrl": r["image_url"], "alt": r["alt_text"], "error": error, "createdAt": r["created_at"],
            "references": json.loads(r["references_json"] or "[]")}


def suggested(article_id: int, slot: str) -> list[dict]:
    """The products Flowmerce would put in a slot's picture, shown first in the studio's product chooser. Free: no API call."""
    a = get("SELECT * FROM articles WHERE id = ?", article_id)
    if not a or not (slot == "featured" or (slot.startswith("text:") and slot[5:].strip())):
        return []
    return _plan(a, slot)[1]


def state(article_id: int) -> dict[str, Any]:
    """Everything the studio shows for an article: whether pictures can be made now, their cost, and every picture made
    for it before (studio pictures, lifestyle scenes, the automatic featured picture), newest first."""
    rows = all_rows("SELECT * FROM picture_studio WHERE article_id = ? ORDER BY created_at DESC, id DESC", article_id)
    earlier: list[dict] = []
    seen = {r["image_url"] for r in rows if r["image_url"]}
    for sc in blog_scenes.scenes_of(article_id):
        if sc["image_url"] and sc["image_url"] not in seen:
            seen.add(sc["image_url"])
            earlier.append({"imageUrl": sc["image_url"], "alt": sc["alt_text"], "label": f"Lifestyle picture: {sc['after_heading'] or 'scene'}",
                            "slot": f"text:{sc['after_heading']}"})
    p = get("SELECT image_url, alt_text FROM image_prompts WHERE article_id = ?", article_id)
    if p and p["image_url"] and p["image_url"] not in seen:
        earlier.append({"imageUrl": p["image_url"], "alt": p["alt_text"], "label": "Automatic featured picture", "slot": "featured"})
    return {"configured": image_gen.configured(), "room": ai_images.room(), "costUsd": image_gen.cost_estimate(),
            "providerName": image_gen.status()["providerName"], "model": image_gen.model(),
            "made": [_public(r) for r in rows], "earlier": earlier}


def make(user: dict, article_id: int, body: dict) -> dict[str, Any]:
    """Start one picture for a slot. Returns the new history row (status "working"); the editor polls state()."""
    a = get("SELECT * FROM articles WHERE id = ?", article_id)
    if not a:
        raise HttpError(404, "Article not found.")
    slot = s(body.get("slot"), 300).strip()
    if slot != "featured" and not (slot.startswith("text:") and slot[5:].strip()):
        raise HttpError(400, "Say which picture: the featured image or the heading it sits under.")
    mode = s(body.get("mode"), 10)
    if mode not in ("remake", "change"):
        raise HttpError(400, "mode must be remake or change.")
    instruction = s(body.get("instruction"), MAX_INSTRUCTION).strip()
    base_url = s(body.get("baseUrl"), 2000).strip()
    if mode == "change" and (not instruction or not base_url.startswith("https://")):
        raise HttpError(400, "To change a picture, describe the change and have a picture on screen.")
    if not image_gen.configured():
        raise HttpError(412, image_gen.status()["setup"], "pending_setup")
    if not ai_images.room():
        raise HttpError(429, "Today's or this month's picture limit is reached. Raise it on SEO & Blog under AI pictures.", "limit")
    if get("SELECT 1 FROM picture_studio WHERE article_id = ? AND slot = ? AND status = 'working' AND updated_at > ?", article_id, slot,
           (datetime.now(timezone.utc) - timedelta(minutes=STALE_MINUTES)).isoformat(timespec="milliseconds").replace("+00:00", "Z")):
        raise HttpError(409, "A picture for this place is being made right now. Wait for it to finish.", "busy")
    picked = body.get("products") if isinstance(body.get("products"), list) else []
    prompt, refs, size, alt = _plan(a, slot, chosen_products(a["brand_id"], picked) if picked else None)
    if mode == "change":
        refs = change_refs(a, instruction, refs)
    if not refs:       # strict rule (owner, 2026-12-02): never a picture without our own products
        raise HttpError(409, blog_scenes.NO_PRODUCT, "no_product")
    t = now()
    rid = run("""INSERT INTO picture_studio (article_id, brand_id, slot, mode, instruction, base_url, references_json, status, alt_text,
                 created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?, 'working', ?,?,?,?)""",
              article_id, a["brand_id"], slot, mode, instruction, base_url if mode == "change" else "", json.dumps(refs), s(alt, 250),
              user.get("id"), t, t).last_id
    audit(user, "picture_studio.make", "article", article_id, a["brand_id"], f"{mode} {slot}" + (f": {instruction[:120]}" if instruction else ""))
    final = _change_prompt(prompt, instruction, refs, size) if mode == "change" else (
        prompt + (f"\nThe person's note for this version: {instruction}" if instruction else ""))
    final += "\n" + blog_scenes.strict_products_rule(brand(a["brand_id"]).name, refs)
    threading.Thread(target=_run, args=(rid, final, size), name=f"picture-studio-{rid}", daemon=True).start()
    r = get("SELECT * FROM picture_studio WHERE id = ?", rid)
    return _public(r)  # type: ignore[arg-type]


def _fail(rid: int, message: str) -> None:
    run("UPDATE picture_studio SET status = 'failed', error = ?, updated_at = ? WHERE id = ?", s(message, 500), now(), rid)


def _run(rid: int, prompt: str, size: dict) -> None:
    r = get("SELECT * FROM picture_studio WHERE id = ?", rid)
    a = get("SELECT * FROM articles WHERE id = ?", r["article_id"]) if r else None
    if not r or not a:
        return
    try:
        photos = []
        if r["mode"] == "change":
            photos.append(ai_images._download(r["base_url"]))
        photos += [ai_images._download(x["url"]) for x in json.loads(r["references_json"] or "[]")]
    except Exception as e:  # noqa: BLE001 - shown on the picture
        _fail(rid, f"A photo to send with the request could not be downloaded ({type(e).__name__}).")
        return
    try:
        data, mime = image_gen.generate(prompt, photos, size["ratio"], size["width"], size["height"])
    except image_gen.ImageGenError as e:
        ai_images._record(a["brand_id"], a["id"], "studio", False, str(e))
        _fail(rid, str(e))
        return
    except Exception as e:  # noqa: BLE001
        log.exception("Picture studio %s failed", rid)
        _fail(rid, f"The picture could not be made ({type(e).__name__}).")
        return
    ai_images._record(a["brand_id"], a["id"], "studio", True)
    ext = "png" if "png" in mime else "webp" if "webp" in mime else "jpg"
    place = "featured" if r["slot"] == "featured" else slugify(r["slot"][5:])[:40]
    name = f"{slugify(a['handle'] or a['title'])[:50]}-{place}-{rid}.{ext}"
    try:
        url = shopify.upload_image(brand(a["brand_id"]), data, name, mime, r["alt_text"])
    except shopify.MissingScope:
        _fail(rid, ai_images.SCOPE_HELP)
        return
    except Exception as e:  # noqa: BLE001
        _fail(rid, f"Shopify did not store the picture: {e}")
        return
    dropbox_archive.archive(a["brand_id"], name, data)
    run("UPDATE picture_studio SET status = 'ready', image_url = ?, error = NULL, updated_at = ? WHERE id = ?", url, now(), rid)

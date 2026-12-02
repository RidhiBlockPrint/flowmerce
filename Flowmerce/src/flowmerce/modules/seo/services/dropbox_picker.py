"""The article editor's Dropbox picker (owner request 2026-12-01): browse and search the Dropbox, preview pictures, and use one
in a blog, as the featured image or in place of any picture in the text.

Picking a picture copies it into the brand's Shopify Files (services/images.py, like "From your computer") and returns that
URL: a private Dropbox link would stop working for readers. Pictures Shopify cannot take (HEIC from phones, TIFF, BMP) or
that are larger than its 15 MB limit are copied as Dropbox's own JPEG at up to 2048 x 1536 pixels instead.
Videos are listed so people can see them, but cannot go into a blog yet (theme support for video is not checked).

Only DROPBOX_PICKER_ROOT and what is inside it can be read ("" = the whole Dropbox the app can see)."""
from __future__ import annotations

from typing import Any

from ..config import config
from ..integrations import dropbox
from ..util import HttpError
from . import images

SHOPIFY_EXT = {"jpg", "jpeg", "png", "webp", "gif"}


def _http(e: dropbox.DropboxError) -> HttpError:
    if e.kind == "not_configured":
        return HttpError(412, str(e), "pending_setup")
    if e.kind == "path":
        return HttpError(404, str(e), "not_found")
    return HttpError(502, str(e), f"dropbox_{e.kind}")


def root() -> str:
    r = (config.dropbox_picker_root or "").strip().strip("/")
    return dropbox.clean_folder(r) if r else ""


def inside(path: str) -> str:
    """The path as Dropbox wants it, refused unless it is the picker's folder or inside it."""
    p = (path or "").strip()
    if not p or p == "/":
        return root()
    p = "/" + p.strip("/")
    if "\\" in p or any(part in ("..", ".") for part in p.split("/")):
        raise HttpError(400, "That is not a Dropbox path.", "bad_path")
    r = root()
    if r and not (p.lower() == r.lower() or p.lower().startswith(r.lower() + "/")):
        raise HttpError(403, f"The picker can only show {r} and what is inside it.", "outside_root")
    return p


def _call(fn: Any, *args: Any) -> Any:
    if not dropbox.configured():
        raise HttpError(412, dropbox.status()["setup"] or "Dropbox is not connected.", "pending_setup")
    try:
        return fn(*args)
    except dropbox.DropboxError as e:
        raise _http(e) from None


def browse(path: str) -> dict[str, Any]:
    p = inside(path)
    entries, cut = _call(dropbox.list_folder, p)
    entries = [e for e in entries if e["type"] != "other"]
    entries.sort(key=lambda e: (e["type"] != "folder", e["name"].lower()))
    r = root()
    parent = None if p.lower() == r.lower() else (p.rsplit("/", 1)[0] or r)
    return {"path": p, "root": r, "parent": parent, "entries": entries, "cut": cut}


def find(query: str, path: str = "") -> dict[str, Any]:
    q = (query or "").strip()
    if len(q) < 2:
        raise HttpError(400, "Type at least 2 letters to search.", "short_query")
    p = inside(path)
    return {"query": q, "path": p, "entries": _call(dropbox.search, q, p)}


def thumb(path: str, size: str = "w256h256") -> bytes:
    if size not in ("w256h256", "w480h320", "w2048h1536"):
        size = "w256h256"
    return _call(dropbox.thumbnail, inside(path), size)


def use(user: dict, brand_id: str, path: str, alt: str = "") -> dict[str, Any]:
    """Copy one Dropbox picture into the brand's Shopify Files and return {url, alt, filename, converted}."""
    p = inside(path)
    meta = _call(dropbox.metadata, p)
    if meta["type"] == "video":
        raise HttpError(415, "Videos cannot go into a blog yet: the blog themes have not been checked for video. Use a picture.", "video")
    if meta["type"] != "image":
        raise HttpError(415, "That file is not a picture.", "unsupported_type")
    name = meta["name"]
    ext = name.rsplit(".", 1)[-1].lower()
    converted = ext not in SHOPIFY_EXT or (meta.get("size") or 0) > images.MAX_BYTES
    if converted:
        data = _call(dropbox.thumbnail, p, "w2048h1536")
        name = name.rsplit(".", 1)[0] + ".jpg"
    else:
        data = _call(dropbox.download, p)
    out = images.upload(user, brand_id, data, name, alt or name.rsplit(".", 1)[0].replace("-", " ").replace("_", " "))
    return {**out, "converted": converted, "source": p}

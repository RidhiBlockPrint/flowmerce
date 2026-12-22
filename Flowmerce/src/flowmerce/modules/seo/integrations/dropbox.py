"""Dropbox, for the pictures Flowmerce makes (owner request 2026-12-01: a Dropbox folder for the blogs' AI-generated images).

Flowmerce talks to Dropbox with its own Dropbox app (DROPBOX_APP_KEY / DROPBOX_APP_SECRET) and a refresh token that
scripts/dropbox_connect.py gets once. The refresh token does not expire by itself; short-lived access tokens are made from it
and kept in memory only. Dropbox permissions needed: files.content.write (save pictures), files.content.read and
files.metadata.read (later: pick pictures for a blog).

What is here: status and a connection check, creating folders (tolerating ones that exist), and saving a file. Every call
raises DropboxError with a plain message; the callers that must never stop (services/dropbox_archive.py) catch it."""
from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import unquote, urlsplit

import httpx

from ..config import config

log = logging.getLogger(__name__)

TOKEN_URL = "https://api.dropboxapi.com/oauth2/token"
RPC = "https://api.dropboxapi.com/2"
CONTENT = "https://content.dropboxapi.com/2"
MAX_UPLOAD = 150 * 1024 * 1024        # one upload request; the pictures are a few MB
SCOPE_HELP = ("Dropbox needs the permission files.content.write. In dropbox.com/developers/apps open the Flowmerce app, "
              "Permissions tab: tick files.content.write, files.content.read, files.metadata.read and account_info.read, click Submit, then run "
              "scripts/dropbox_connect.py again to get a new refresh token.")

_token: dict[str, Any] = {"value": "", "expires": 0.0}
_made: set[str] = set()               # folders already made or found in this process
_lock = threading.Lock()


class DropboxError(RuntimeError):
    """kind: not_configured, auth, scope, path, space, rate_limit, server, connection, timeout."""

    def __init__(self, message: str, kind: str, retryable: bool = False):
        super().__init__(message)
        self.kind = kind
        self.retryable = retryable


def configured() -> bool:
    return bool(config.dropbox_app_key and config.dropbox_app_secret and config.dropbox_refresh_token)


def status() -> dict[str, Any]:
    ok = configured()
    return {"configured": ok, "folder": clean_folder(config.dropbox_blog_folder) if ok else "",
            "setup": None if ok else "Add DROPBOX_APP_KEY, DROPBOX_APP_SECRET and DROPBOX_REFRESH_TOKEN to the server's .env file "
                                     "(the refresh token comes from scripts/dropbox_connect.py), then restart Flowmerce."}


def clean_folder(path: str) -> str:
    """A Dropbox folder path that starts with / and has no trailing /, backslash or '..' part."""
    p = "/" + (path or "").strip().strip("/")
    if p == "/" or "\\" in p or any(part in ("..", ".") for part in p.split("/")):
        raise DropboxError("The Dropbox folder (DROPBOX_BLOG_FOLDER) must be a folder name such as /Flowmerce Blog Images.", "path")
    return p


def reset() -> None:
    """Forget the access token and the folders known to exist (tests, and after a new refresh token)."""
    with _lock:
        _token.update(value="", expires=0.0)
        _made.clear()


def _fail(e: Exception) -> DropboxError:
    if isinstance(e, httpx.TimeoutException):
        return DropboxError("Dropbox did not answer in time.", "timeout", retryable=True)
    return DropboxError(f"Could not reach Dropbox ({type(e).__name__}).", "connection", retryable=True)


def _access_token(force: bool = False) -> str:
    if not configured():
        raise DropboxError("Dropbox is not connected. " + (status()["setup"] or ""), "not_configured")
    with _lock:
        if not force and _token["value"] and time.monotonic() < _token["expires"]:
            return str(_token["value"])
        try:
            r = httpx.post(TOKEN_URL, data={"grant_type": "refresh_token", "refresh_token": config.dropbox_refresh_token},
                           auth=(config.dropbox_app_key, config.dropbox_app_secret), timeout=float(config.dropbox_timeout))
        except httpx.HTTPError as e:
            raise _fail(e) from e
        if r.status_code in (400, 401):
            raise DropboxError("Dropbox refused the app key, secret or refresh token. Check DROPBOX_APP_KEY, DROPBOX_APP_SECRET and "
                               "DROPBOX_REFRESH_TOKEN, or run scripts/dropbox_connect.py again.", "auth")
        if r.status_code >= 400:
            raise DropboxError(f"Dropbox could not give an access token ({r.status_code}).", "server", retryable=r.status_code >= 500)
        d = r.json()
        _token.update(value=d["access_token"], expires=time.monotonic() + max(60.0, float(d.get("expires_in", 14400)) - 300.0))
        return str(_token["value"])


def _summary(r: httpx.Response) -> str:
    try:
        return str(r.json().get("error_summary") or "")
    except ValueError:
        return ""


def _send(url: str, headers: dict[str, str] | None = None, *, body: Any = None, content: bytes | None = None) -> httpx.Response:
    """One Dropbox request with the access token; a 401 gets one new token. Raises DropboxError for every failure except
    409 (a Dropbox 'path' answer), which the caller reads."""
    for attempt in (1, 2):
        h = {"Authorization": f"Bearer {_access_token(force=attempt == 2)}", **(headers or {})}
        try:
            r = httpx.post(url, headers=h, json=body, content=content, timeout=float(config.dropbox_timeout))
        except httpx.HTTPError as e:
            raise _fail(e) from e
        if r.status_code == 401 and attempt == 1 and "missing_scope" not in _summary(r):
            continue
        break
    s = _summary(r)
    if r.status_code == 403 or "missing_scope" in s or "required scope" in r.text:      # Dropbox answers a missing scope as 401 or a plain-text 400
        raise DropboxError(SCOPE_HELP, "scope")
    if r.status_code == 401:
        raise DropboxError("Dropbox rejected the access token. Run scripts/dropbox_connect.py again.", "auth")
    if r.status_code == 429:
        raise DropboxError("Dropbox's rate limit was reached.", "rate_limit", retryable=True)
    if r.status_code >= 500:
        raise DropboxError(f"Dropbox had an error ({r.status_code}).", "server", retryable=True)
    if r.status_code >= 400 and r.status_code != 409:
        raise DropboxError(f"Dropbox refused the request ({r.status_code}): {s or r.text[:200]}", "path")
    return r


def account() -> dict[str, Any]:
    """Who the connection is signed in as (the connection check): {name, email}."""
    d = _send(f"{RPC}/users/get_current_account").json()
    return {"name": (d.get("name") or {}).get("display_name", ""), "email": d.get("email", "")}


def ensure_folder(path: str) -> None:
    """Make the folder and any missing parents. A folder that exists is fine."""
    parts = clean_folder(path).strip("/").split("/")
    for i in range(1, len(parts) + 1):
        cur = "/" + "/".join(parts[:i])
        if cur.lower() in _made:
            continue
        r = _send(f"{RPC}/files/create_folder_v2", body={"path": cur, "autorename": False})
        if r.status_code == 409 and not _summary(r).startswith("path/conflict/folder"):
            raise DropboxError(f"Dropbox could not make the folder {cur}: {_summary(r) or 'refused'}.", "path")
        _made.add(cur.lower())


# ---------------------------------------------------------------- reading (the article editor's Dropbox picker)

IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "gif", "heic", "heif", "tif", "tiff", "bmp"}
VIDEO_EXT = {"mp4", "mov", "m4v", "webm", "avi", "mkv"}
MAX_LIST = 2000      # entries read from one folder before the rest is left out (the picker says so)


def kind_of(name: str) -> str:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return "image" if ext in IMAGE_EXT else "video" if ext in VIDEO_EXT else "other"


def _entry(m: dict[str, Any]) -> dict[str, Any]:
    if m.get(".tag") == "folder":
        return {"type": "folder", "name": m.get("name", ""), "path": m.get("path_display", "")}
    return {"type": kind_of(m.get("name", "")), "name": m.get("name", ""), "path": m.get("path_display", ""),
            "size": m.get("size"), "modified": m.get("server_modified")}


def list_folder(path: str) -> tuple[list[dict[str, Any]], bool]:
    """The folder's direct contents (folders and files) and whether the list was cut at MAX_LIST. `path` "" is the top."""
    r = _send(f"{RPC}/files/list_folder", body={"path": path, "recursive": False, "limit": 500})
    if r.status_code == 409:
        raise DropboxError(f"Dropbox has no folder {path or '/'}.", "path")
    d = r.json()
    out = [_entry(m) for m in d.get("entries", [])]
    while d.get("has_more") and len(out) < MAX_LIST:
        d = _send(f"{RPC}/files/list_folder/continue", body={"cursor": d["cursor"]}).json()
        out += [_entry(m) for m in d.get("entries", [])]
    return out[:MAX_LIST], bool(d.get("has_more")) or len(out) > MAX_LIST


def search(query: str, path: str = "", limit: int = 100) -> list[dict[str, Any]]:
    """Pictures and videos whose names match `query`, inside `path` ("" = everywhere the app can see)."""
    opts: dict[str, Any] = {"max_results": max(1, min(limit, 1000)), "file_status": "active",
                            "file_categories": [{".tag": "image"}, {".tag": "video"}]}
    if path:
        opts["path"] = path
    r = _send(f"{RPC}/files/search_v2", body={"query": query[:200], "options": opts})
    if r.status_code == 409:
        raise DropboxError(f"Dropbox could not search: {_summary(r) or 'refused'}.", "path")
    return [_entry(x["metadata"]["metadata"]) for x in r.json().get("matches", []) if x.get("metadata", {}).get("metadata")]


def metadata(path: str) -> dict[str, Any]:
    r = _send(f"{RPC}/files/get_metadata", body={"path": path})
    if r.status_code == 409:
        raise DropboxError(f"Dropbox has no file {path}.", "path")
    return _entry(r.json())


def thumbnail(path: str, size: str = "w256h256") -> bytes:
    """A JPEG thumbnail made by Dropbox (works for HEIC and other phone formats too). Sizes: w256h256, w480h320, w2048h1536."""
    arg = json.dumps({"resource": {".tag": "path", "path": path}, "format": "jpeg", "size": size, "mode": "bestfit"})
    r = _send(f"{CONTENT}/files/get_thumbnail_v2", {"Dropbox-API-Arg": arg})
    if r.status_code == 409:
        raise DropboxError("Dropbox could not make a preview of this file.", "path")
    return r.content


def download(path: str) -> bytes:
    """The file itself."""
    r = _send(f"{CONTENT}/files/download", {"Dropbox-API-Arg": json.dumps({"path": path})})
    if r.status_code == 409:
        raise DropboxError(f"Dropbox has no file {path}.", "path")
    return r.content


# ---------------------------------------------------------------- a folder of raw clips (Instagram's edit briefs, 22 Dec 2026)

def is_folder_link(url: str) -> bool:
    """Whether a pasted link is a Dropbox folder: its address in the Dropbox website, or a shared folder link."""
    parts = urlsplit(url or "")
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and (host == "dropbox.com" or host.endswith(".dropbox.com")) and \
        parts.path.startswith(("/home/", "/scl/fo/", "/sh/"))


def videos_in(url: str) -> list[dict[str, Any]]:
    """The videos directly in a linked folder, by name: {id, name, size, hash}. `hash` is Dropbox's own fingerprint of the
    file, so a replaced clip is told from the one a person confirmed. Our own Dropbox account must be able to open it."""
    if not is_folder_link(url):
        raise DropboxError("That link is not a Dropbox folder.", "path")
    path = unquote(urlsplit(url).path)
    where: dict[str, Any] = {"path": path.removeprefix("/home").rstrip("/")} if path.startswith("/home/") else \
        {"path": "", "shared_link": {"url": url}}
    r = _send(f"{RPC}/files/list_folder", body={**where, "recursive": False, "limit": 500})
    if r.status_code == 409:
        raise DropboxError("Dropbox could not open that folder: check that the link still works and that the folder is in the company's Dropbox.", "path")
    d = r.json()
    found = list(d.get("entries", []))
    while d.get("has_more") and len(found) < MAX_LIST:
        d = _send(f"{RPC}/files/list_folder/continue", body={"cursor": d["cursor"]}).json()
        found += d.get("entries", [])
    return sorted(({"id": m["id"], "name": m["name"], "size": int(m.get("size") or 0), "hash": m["content_hash"]}
                   for m in found if m.get(".tag") == "file" and kind_of(m.get("name", "")) == "video" and m.get("content_hash")),
                  key=lambda v: v["name"].lower())


def video_details(file_id: str) -> dict[str, Any]:
    """A video as it is now: {hash, seconds}. `seconds` is None when Dropbox does not know it (a new or unusual file)."""
    r = _send(f"{RPC}/files/get_metadata", body={"path": file_id, "include_media_info": True})
    if r.status_code == 409:
        raise DropboxError("Dropbox cannot open one of the clips from the company's account. Put the clips in a company folder and link that.", "path")
    d = r.json()
    ms = ((d.get("media_info") or {}).get("metadata") or {}).get("duration")
    return {"hash": d.get("content_hash", ""), "seconds": float(ms) / 1000 if ms else None}


@contextmanager
def pieces(file_id: str, piece: int, fingerprint: str) -> Iterator[Iterator[bytes]]:
    """A file in pieces of `piece` bytes, never whole in memory (a raw clip can be hundreds of MB). Dropbox names the
    fingerprint of what it is about to send: nothing is passed on when it is not the file a person confirmed."""
    head = {"Authorization": f"Bearer {_access_token()}", "Dropbox-API-Arg": json.dumps({"path": file_id})}
    try:
        with httpx.stream("POST", f"{CONTENT}/files/download", headers=head, timeout=float(config.dropbox_timeout)) as r:
            if r.status_code != 200:
                r.read()
                raise DropboxError(f"Dropbox could not send a clip ({r.status_code}: {_summary(r) or 'refused'}).",
                                   "server" if r.status_code >= 500 else "path", retryable=r.status_code >= 500)
            if json.loads(r.headers.get("dropbox-api-result") or "{}").get("content_hash") != fingerprint:
                raise DropboxError("A clip was replaced after the clips were confirmed. Write a new brief and confirm the clips again.", "path")
            yield r.iter_bytes(piece)
    except httpx.HTTPError as e:
        raise _fail(e) from e


def upload(path: str, data: bytes) -> str:
    """Save a file at `path` (a name that is taken becomes 'name (1)'; nothing is overwritten). Returns the path Dropbox used."""
    if not data:
        raise DropboxError("The file is empty.", "path")
    if len(data) > MAX_UPLOAD:
        raise DropboxError("The file is too large to save to Dropbox in one request.", "path")
    arg = json.dumps({"path": path, "mode": "add", "autorename": True, "mute": True})      # ASCII-safe: non-ASCII is escaped
    r = _send(f"{CONTENT}/files/upload", {"Dropbox-API-Arg": arg, "Content-Type": "application/octet-stream"}, content=data)
    if r.status_code == 409:
        s = _summary(r)
        full = "insufficient_space" in s
        raise DropboxError("Dropbox is out of space." if full else f"Dropbox did not save the file: {s or 'refused'}.", "space" if full else "path")
    return str(r.json().get("path_display") or path)

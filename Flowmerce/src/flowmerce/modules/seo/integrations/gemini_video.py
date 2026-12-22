"""Google Gemini watching video, for Instagram's edit briefs (owner, 22 Dec 2026; plan:
docs/plans/instagram-edit-brief.md). By API key (GEMINI_API_KEY); pictures are image_gen.py's.

  * `copy_in` passes a clip on to Google in pieces of 8 MB, so a clip is never whole in memory;
  * `ask` sends one question about copied clips and returns the answer with what it cost;
  * `remove` deletes Google's copy. Google deletes a forgotten one itself after 48 hours.

Error strategy: every failure raises GeminiVideoError in plain words. A question is never sent
twice here: it may have been paid for, so the caller counts it and a person decides. Nothing about
a clip, the key or an answer goes to the log.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Final

import httpx

from ..config import config
from .clock import cut_off_after
from .image_gen import _key_problem

log = logging.getLogger(__name__)

BASE: Final = "https://generativelanguage.googleapis.com"
PIECE: Final = 8 * 1024 * 1024  # Google takes pieces of exactly this size, the last one smaller
MIME: Final = {"mov": "video/quicktime", "webm": "video/webm", "avi": "video/x-msvideo", "mkv": "video/x-matroska"}  # fmt: skip
SEND_SECONDS: Final = 60.0
READY_SECONDS: Final = 240.0  # Google prepares a clip after it arrives
ASK_SECONDS: Final = 300.0
# US dollars per million tokens (read, written). Google's list prices of 22 Dec 2026, taking
# 3.8 Flash's price from 1 Jan 2027, so an estimate is never too low.
PRICES: Final[Mapping[str, tuple[float, float]]] = {
    "gemini-3.8-flash": (1.50, 7.50),
    "gemini-helium": (1.50, 7.50),
}


class GeminiVideoError(RuntimeError):
    """What went wrong, in words for the page. `paid` means the question may have been charged."""

    def __init__(self, message: str, paid: bool = False):
        super().__init__(message)
        self.paid = paid


@dataclass(frozen=True)
class Copied:
    """A clip at Google: what to call it, and its length."""

    name: str
    uri: str
    mime: str
    seconds: float


@dataclass(frozen=True)
class Look:
    """One clip, or a stretch of it, in a question."""

    title: str
    clip: Copied
    fps: int
    start: float | None = None
    end: float | None = None


def configured() -> bool:
    return bool(config.gemini_api_key)


def cost(model: str, tokens_in: float, tokens_out: float) -> float:
    """What a question costs, in US dollars."""
    read, written = PRICES[model]
    return round((tokens_in * read + tokens_out * written) / 1_000_000, 6)


def _head() -> dict[str, str]:
    if not config.gemini_api_key:
        raise GeminiVideoError("Google Gemini is not connected on this server (GEMINI_API_KEY).")
    return {"x-goog-api-key": config.gemini_api_key}


def _request(method: str, url: str, seconds: float, **parts: Any) -> httpx.Response:
    try:
        r = httpx.request(method, url, timeout=seconds, **parts)
    except httpx.HTTPError as e:
        raise GeminiVideoError(f"Google could not be reached ({type(e).__name__}).") from e
    if r.status_code >= 400:
        raise GeminiVideoError(_refusal(r))
    return r


def _refusal(r: httpx.Response) -> str:
    if r.status_code in (400, 401, 403) and (problem := _key_problem(r)):
        return str(problem)
    if r.status_code == 429:
        return "Google Gemini's limit was reached. Try again in a few minutes."
    return f"Google Gemini refused the request ({r.status_code})."


# -------------------------------------------------------------------------------- copying a clip
def copy_in(name: str, size: int, pieces: Iterable[bytes]) -> str:
    """Send a clip to Google piece by piece; Google's name for the copy."""
    ext = name.rsplit(".", 1)[-1].lower()
    head = {
        **_head(),
        "X-Goog-Upload-Protocol": "resumable",
        "X-Goog-Upload-Command": "start",
        "X-Goog-Upload-Header-Content-Length": str(size),
        "X-Goog-Upload-Header-Content-Type": MIME.get(ext, "video/mp4"),
    }
    opened = _request("POST", f"{BASE}/upload/v1beta/files", SEND_SECONDS, headers=head,
                      json={"file": {"display_name": "edit-brief"}})  # fmt: skip
    to = opened.headers.get("x-goog-upload-url", "")
    if not to:
        raise GeminiVideoError("Google did not say where to send the clip.")
    at, answer = 0, None
    for piece in _even(pieces):
        last = at + len(piece) >= size
        answer = _request("POST", to, SEND_SECONDS, content=piece, headers={
            "X-Goog-Upload-Offset": str(at),
            "X-Goog-Upload-Command": "upload, finalize" if last else "upload"})  # fmt: skip
        at += len(piece)
    if answer is None or at != size:
        raise GeminiVideoError("The clip changed or broke off while it was copied.")
    return str(answer.json()["file"]["name"])


def _even(pieces: Iterable[bytes]) -> Iterable[bytes]:
    """The same bytes in pieces of exactly PIECE, the last one smaller."""
    waiting = bytearray()
    for piece in pieces:
        waiting += piece
        while len(waiting) >= PIECE:
            yield bytes(waiting[:PIECE])
            del waiting[:PIECE]
    if waiting:
        yield bytes(waiting)


def ready(name: str) -> Copied:
    """Wait until Google has prepared a copy; its address and length."""
    until = time.monotonic() + READY_SECONDS
    while True:
        f = _request("GET", f"{BASE}/v1beta/{name}", SEND_SECONDS, headers=_head()).json()
        if f.get("state") == "ACTIVE":
            return Copied(name, f["uri"], f.get("mimeType") or "video/mp4", _seconds(f))
        if f.get("state") == "FAILED":
            raise GeminiVideoError("Google could not read this clip.")
        if time.monotonic() > until:
            raise GeminiVideoError("Google took too long to prepare a clip.")
        time.sleep(3)


def _seconds(f: Mapping[str, Any]) -> float:
    """The clip's length as Google gives it ("3.500s"); 0 when it does not."""
    try:
        return float(str((f.get("videoMetadata") or {}).get("videoDuration", "0")).rstrip("s"))
    except ValueError:
        return 0.0


def remove(name: str) -> bool:
    """Delete Google's copy. A failure is quiet: Google deletes it after 48 hours."""
    try:
        _request("DELETE", f"{BASE}/v1beta/{name}", SEND_SECONDS, headers=_head())
        return True
    except GeminiVideoError as e:
        log.warning("Edit brief: a clip's copy at Google was not deleted (%s)", e)
        return False


# --------------------------------------------------------------------------------------- asking
def ask(model: str, looks: Iterable[Look], question: str, most_out: int) -> tuple[Any, float]:
    """One question about some clips; the answer as data, and what it cost. Sent once. The time
    limit is on the clock for the whole call, which is closed when it is reached."""
    parts: list[dict[str, Any]] = []
    for look in looks:
        parts += [{"text": look.title}, _part(look)]
    body = {
        "contents": [{"parts": [*parts, {"text": question}]}],
        "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": most_out},
    }
    answer = _asked(model, body)
    use = answer.get("usageMetadata") or {}
    written = int(use.get("candidatesTokenCount") or 0) + int(use.get("thoughtsTokenCount") or 0)
    spent = cost(model, int(use.get("promptTokenCount") or 0), written)
    return _data(answer), spent


def _asked(model: str, body: dict[str, Any]) -> dict[str, Any]:
    url = f"{BASE}/v1beta/models/{model}:generateContent"
    until = time.monotonic() + ASK_SECONDS
    wait = httpx.Timeout(ASK_SECONDS, connect=10.0)
    try:
        with httpx.stream("POST", url, headers=_head(), json=body, timeout=wait) as r:
            got = _read(r, until - time.monotonic())
            if r.status_code >= 400:
                raise GeminiVideoError(_refusal(httpx.Response(r.status_code, content=got)))
    except httpx.HTTPError as e:
        kind = type(e).__name__
        raise GeminiVideoError(f"Google Gemini did not answer ({kind}).", paid=True) from e
    try:
        return dict(json.loads(got))
    except ValueError as e:
        raise GeminiVideoError("Google Gemini's answer could not be read.", paid=True) from e


def _read(r: httpx.Response, seconds: float) -> bytes:
    """The whole answer; the connection is shut when the time is up, even if bytes still trickle."""
    with cut_off_after(r, seconds) as late:
        try:
            got = r.read()
        except httpx.HTTPError:
            if not late.is_set():
                raise
    if late.is_set():
        raise GeminiVideoError("Google Gemini took longer than 5 minutes.", paid=True)
    return got


def _part(look: Look) -> dict[str, Any]:
    meta: dict[str, Any] = {"fps": look.fps}
    if look.start is not None and look.end is not None:
        meta |= {"startOffset": f"{look.start:.2f}s", "endOffset": f"{look.end:.2f}s"}
    return {
        "file_data": {"mime_type": look.clip.mime, "file_uri": look.clip.uri},
        "videoMetadata": meta,
        "mediaProcessing": "STATIC",
    }


def _data(answer: Mapping[str, Any]) -> Any:
    """The JSON in an answer, None when it was cut off or is not JSON. Helium may add stray marks
    around it (seen in the test of 22 Dec 2026)."""
    first = (answer.get("candidates") or [{}])[0]
    if first.get("finishReason") not in (None, "STOP"):
        return None
    parts = (first.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    start = min((i for i in (text.find("{"), text.find("[")) if i >= 0), default=-1)
    if start < 0:
        return None
    try:
        return json.JSONDecoder().raw_decode(text[start:])[0]
    except ValueError:
        return None

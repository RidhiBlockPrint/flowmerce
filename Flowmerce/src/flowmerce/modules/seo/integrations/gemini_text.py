"""Google Gemini writing words in a fixed form, from text and photos (owner, 24 Dec 2026;
Instagram's scripts). By API key (GEMINI_API_KEY); gemini_video.py watches clips, image_gen.py makes
pictures.

Uses Google's Interactions API with `store` off, so Google keeps neither the question nor the answer
for later retrieval (its default is 55 days).

Error strategy: every failure raises GeminiTextError in plain words, with what it may have cost. A
question is never sent twice here: it may have been paid for, so the caller counts it and decides.
Nothing of a question, the key or an answer goes to the log.
"""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

import httpx

from ..config import config
from . import gemini_video

URL: Final = f"{gemini_video.BASE}/v1beta/interactions"
REVISION: Final = "2026-05-20"  # the shape of the answer read below
ASK_SECONDS: Final = gemini_video.ASK_SECONDS
Row = dict[str, Any]


class GeminiTextError(RuntimeError):
    """What went wrong, in words for the page. `usd` is what it cost: 0 when Google refused it, None
    when it may have been charged and nobody can tell how much."""

    def __init__(self, message: str, usd: float | None = 0.0):
        super().__init__(message)
        self.usd = usd


@dataclass(frozen=True)
class Question:
    """What Gemini is asked: the standing rules, the parts (`text`, `photo`), the form to fill in
    and the most tokens it may write, its thinking included."""

    model: str
    system: str
    parts: list[Row]
    form: Row
    most_out: int


def configured() -> bool:
    return bool(config.gemini_api_key)


def text(words: str) -> Row:
    return {"type": "text", "text": words}


def photo(data: bytes, mime: str) -> Row:
    return {"type": "image", "mime_type": mime, "data": base64.b64encode(data).decode()}


def ask(q: Question) -> tuple[Row, float]:
    """The filled-in form and what it cost, in US dollars. Sent once."""
    if not configured():
        raise GeminiTextError("Google Gemini is not connected on this server (GEMINI_API_KEY).")
    answer = _sent(
        {
            "model": q.model,
            "store": False,
            "system_instruction": q.system,
            "input": q.parts,
            "response_format": {"type": "text", "mime_type": "application/json", "schema": q.form},
            "generation_config": {"thinking_level": "medium", "max_output_tokens": q.most_out},
        }
    )
    usd = _cost(q.model, answer.get("usage"))
    return _form_of(answer, usd), usd or 0.0


def _sent(body: Row) -> Row:
    head = {"x-goog-api-key": config.gemini_api_key, "Api-Revision": REVISION}
    until = time.monotonic() + ASK_SECONDS
    wait = httpx.Timeout(ASK_SECONDS, connect=10.0)
    try:
        with httpx.stream("POST", URL, headers=head, json=body, timeout=wait) as r:
            got = gemini_video._read(r, until - time.monotonic())
            status = r.status_code
    except httpx.ConnectError as e:
        raise GeminiTextError("Google Gemini could not be reached. Try again.") from e
    except httpx.HTTPError as e:
        raise GeminiTextError(f"Google Gemini did not answer ({type(e).__name__}).", None) from e
    except gemini_video.GeminiVideoError as e:  # it took longer than ASK_SECONDS
        raise GeminiTextError(str(e), None) from e
    if status >= 400:
        raise GeminiTextError(gemini_video._refusal(httpx.Response(status, content=got)))
    try:
        return dict(json.loads(got))
    except ValueError as e:
        raise GeminiTextError("Google Gemini's answer could not be read.", None) from e


def _cost(model: str, usage: Any) -> float | None:
    """What the answer says it used, priced; None when it does not say."""
    if not isinstance(usage, Mapping) or not usage.get("total_input_tokens"):
        return None
    written = int(usage.get("total_output_tokens") or 0) + int(
        usage.get("total_thought_tokens") or 0
    )
    return gemini_video.cost(model, int(usage["total_input_tokens"]), written)


def _form_of(answer: Row, usd: float | None) -> Row:
    status = answer.get("status")
    if status == "incomplete":
        raise GeminiTextError("Google Gemini stopped before the script was finished.", usd)
    if status != "completed":
        raise GeminiTextError("Google Gemini did not write an answer.", usd)
    words = "".join(
        str(part.get("text") or "")
        for step in answer.get("steps") or []
        if step.get("type") == "model_output"
        for part in step.get("content") or []
        if part.get("type") == "text"
    )
    try:
        form = json.loads(words)
    except ValueError as e:
        raise GeminiTextError("Google Gemini's answer could not be read.", usd) from e
    if not isinstance(form, dict):
        raise GeminiTextError("Google Gemini's answer could not be read.", usd)
    return form

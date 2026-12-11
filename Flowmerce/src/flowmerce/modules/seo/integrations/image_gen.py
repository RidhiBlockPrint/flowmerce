"""AI image generation for blog pictures: Google Gemini (Nano Banana), by API key. OpenAI was removed on 2026-12-02 (owner:
Gemini is the only image service).
Owner request 2026-11-23: a fully automatic chain, Claude's prompt -> image API -> the blog's featured image.

generate() sends one prompt plus up to two reference photos (the real products, as bytes) and returns the picture as
JPEG bytes. Nothing is kept here; services/image_prompts.py uploads the result to the store's Shopify Files at once,
so at most one picture (a few MB) is in memory at a time (the hosted app has 512 MB).

Request formats were taken from the providers' documentation on 2026-11-23 and have NOT yet been run against the live
APIs (no key was available). The response is therefore read defensively: the first base64 image found anywhere in the
answer is used, and an answer without one is reported as a failure with whatever text the provider gave.

- Gemini: POST https://generativelanguage.googleapis.com/v1beta/interactions, header x-goog-api-key. Default model
  gemini-3-pro-image (Nano Banana Pro, about $0.134 an image at 1K-2K). Aspect ratio and size are request settings.
"""
from __future__ import annotations

import base64
import logging
from typing import Any

from ..config import config

log = logging.getLogger(__name__)

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
DEFAULT_MODEL = {"gemini": "gemini-3-pro-image"}
# Estimated US dollars per picture, for the spending limit (list prices where the provider states one).
COST_USD = {"gemini-3-pro-image": 0.134, "gemini-nano-banana-2.1": 0.101, "gemini-3.1-flash-image": 0.101}
DEFAULT_COST_USD = 0.15
NAME = {"gemini": "Google Gemini"}


class ImageGenError(RuntimeError):
    """kind: auth, rate_limit, invalid_request, blocked, no_image, server, connection, timeout."""

    def __init__(self, message: str, kind: str, retryable: bool = False):
        super().__init__(message)
        self.kind = kind
        self.retryable = retryable


def provider() -> str | None:
    """"gemini" when GEMINI_API_KEY is set, else None."""
    return "gemini" if config.gemini_api_key else None


def model() -> str:
    p = provider()
    return config.image_model or (DEFAULT_MODEL[p] if p else "")


def configured() -> bool:
    return provider() is not None


def cost_estimate() -> float:
    return COST_USD.get(model(), DEFAULT_COST_USD)


def status() -> dict[str, Any]:
    p = provider()
    return {"configured": bool(p), "provider": p, "providerName": NAME.get(p or "", ""), "model": model() if p else "",
            "costPerImageUsd": cost_estimate() if p else None,
            "setup": None if p else "Add GEMINI_API_KEY (from Google AI Studio) to the server's .env file, then restart Flowmerce."}


def _first_image(node: Any) -> tuple[str, str] | None:
    """(base64 data, mime type) of the first image anywhere in a provider answer, whatever its exact shape."""
    if isinstance(node, dict):
        for key in ("b64_json", "image_base64"):
            if isinstance(node.get(key), str) and len(node[key]) > 100:
                return node[key], "image/" + str(node.get("output_format") or "png").replace("jpg", "jpeg")
        inline = node.get("inlineData") or node.get("inline_data")
        if isinstance(inline, dict) and isinstance(inline.get("data"), str):
            return inline["data"], str(inline.get("mimeType") or inline.get("mime_type") or "image/png")
        if isinstance(node.get("data"), str) and len(node["data"]) > 100 and (node.get("type") == "image" or "mime_type" in node or "mimeType" in node):
            return node["data"], str(node.get("mime_type") or node.get("mimeType") or "image/png")
        for v in node.values():
            found = _first_image(v)
            if found:
                return found
    elif isinstance(node, list):
        for v in node:
            found = _first_image(v)
            if found:
                return found
    return None


def _texts(node: Any, out: list[str]) -> list[str]:
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("text", "message", "reason", "finish_reason", "finishReason", "blockReason", "refusal") and isinstance(v, str):
                out.append(v)
            else:
                _texts(v, out)
    elif isinstance(node, list):
        for v in node:
            _texts(v, out)
    return out


def _google_reason(node: Any) -> tuple[str, str]:
    """(reason, message) from a Google error answer, whatever its shape (a list or an object; ErrorInfo in details)."""
    reason = message = ""
    if isinstance(node, list):
        for x in node:
            r, m = _google_reason(x)
            reason, message = reason or r, message or m
    elif isinstance(node, dict):
        if isinstance(node.get("reason"), str):
            reason = node["reason"]
        if isinstance(node.get("message"), str):
            message = node["message"]
        for v in node.values():
            if isinstance(v, (list, dict)):
                r, m = _google_reason(v)
                reason, message = reason or r, message or m
    return reason, message


_KEY_BLOCKED_BY = {"API_KEY_IP_ADDRESS_BLOCKED": "IP addresses", "API_KEY_HTTP_REFERRER_BLOCKED": "websites",
                   "API_KEY_ANDROID_APP_BLOCKED": "Android apps", "API_KEY_IOS_APP_BLOCKED": "iPhone apps"}


def _key_problem(r: Any) -> str | None:
    """What is wrong with GEMINI_API_KEY, in words a person can act on, or None when the refusal is not about the key.
    Google answers 400 API_KEY_INVALID for a key that does not exist, and 403 for a real key it will not accept here
    (restricted to other IP addresses, websites or APIs, or the Gemini API switched off in the key's project)."""
    try:
        reason, message = _google_reason(r.json())
    except ValueError:
        reason, message = "", ""
    key = config.gemini_api_key or ""
    which = f"the key ending “…{key[-4:]}”" if len(key) >= 8 else "the key"
    where = "Fix GEMINI_API_KEY in the server's settings (on Render: Environment), then let it restart."
    if reason == "API_KEY_INVALID" or "api key not valid" in message.lower():
        return (f"Google Gemini says {which} is not a valid key: it may be mistyped, cut short, deleted, or pasted with quotes "
                f"or spaces. Copy it again from Google AI Studio. {where}")
    if r.status_code not in (401, 403):
        return None
    if reason in _KEY_BLOCKED_BY:
        return (f"Google Gemini blocked {which}: it is restricted to certain {_KEY_BLOCKED_BY[reason]}, and this server is not one "
                "of them. In Google Cloud Console (APIs & Services → Credentials), open the key and set Application restrictions "
                "to None, or allow this server. Then try again.")
    if reason == "API_KEY_SERVICE_BLOCKED":
        return (f"Google Gemini blocked {which}: the key is limited to other Google APIs. In Google Cloud Console (APIs & Services → "
                "Credentials), open the key and add the Generative Language API under API restrictions, or remove them. Then try again.")
    if reason == "SERVICE_DISABLED":
        return (f"The Gemini API is switched off in the Google project of {which}. Turn on the Generative Language API in that "
                "project (Google Cloud Console → APIs & Services → Library), or use a key made in Google AI Studio. Then try again.")
    if reason in ("CONSUMER_SUSPENDED", "BILLING_DISABLED"):
        return (f"Google has suspended the project of {which}, or its billing is off. Check the project in Google Cloud Console, "
                "or use a key from another project.")
    detail = f" Google said: {message}" + (f" ({reason})" if reason else "") if message or reason else ""
    return (f"Google Gemini refused {which}.{detail} Check that GEMINI_API_KEY is the key from Google AI Studio, with nothing "
            f"added or missing. {where}")


def _post(url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    import httpx
    try:
        r = httpx.post(url, headers=headers, json=body, timeout=float(config.image_timeout))
    except httpx.TimeoutException as e:
        raise ImageGenError("The image service did not answer in time.", "timeout", retryable=True) from e
    except httpx.HTTPError as e:
        raise ImageGenError(f"Could not reach the image service ({type(e).__name__}).", "connection", retryable=True) from e
    if r.status_code in (400, 401, 403):
        key_problem = _key_problem(r)
        if key_problem:
            raise ImageGenError(key_problem, "auth")
    if r.status_code == 429:
        raise ImageGenError("The image service's rate limit or quota was reached.", "rate_limit", retryable=True)
    if r.status_code >= 500:
        raise ImageGenError(f"The image service had an error ({r.status_code}).", "server", retryable=True)
    try:
        data = r.json()
    except ValueError as e:
        raise ImageGenError(f"The image service answered {r.status_code} with something that is not JSON.", "server", retryable=r.status_code >= 500) from e
    if r.status_code >= 400:
        detail = " ".join(_texts(data, []))[:300] or f"HTTP {r.status_code}"
        kind = "blocked" if any(w in detail.lower() for w in ("safety", "policy", "blocked", "moderation")) else "invalid_request"
        raise ImageGenError(f"The image service refused the request: {detail}", kind)
    return data


def _gemini(prompt: str, refs: list[tuple[bytes, str]], ratio: str) -> dict[str, Any]:
    parts: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    parts += [{"type": "image", "mime_type": mime, "data": base64.b64encode(data).decode()} for data, mime in refs]
    body = {"model": model(), "input": parts,
            "response_format": {"type": "image", "mime_type": "image/jpeg", "aspect_ratio": ratio, "image_size": "2K"}}
    return _post(GEMINI_URL, {"x-goog-api-key": config.gemini_api_key, "Content-Type": "application/json"}, body)


def generate(prompt: str, refs: list[tuple[bytes, str]], ratio: str, width: int, height: int) -> tuple[bytes, str]:
    """One picture for `prompt`, with `refs` as reference photos [(bytes, mime)]. Returns (image bytes, mime type)."""
    p = provider()
    if not p:
        raise ImageGenError("No image API key is set on the server.", "auth")
    data = _gemini(prompt, refs, ratio)
    found = _first_image(data)
    if not found:
        said = " ".join(_texts(data, []))[:300]
        raise ImageGenError("The image service returned no picture" + (f": {said}" if said else " (it may have been blocked)."), "no_image")
    try:
        raw = base64.b64decode(found[0], validate=False)
    except ValueError as e:
        raise ImageGenError("The image service returned a picture that could not be read.", "no_image") from e
    mime = sniff(raw)
    if not mime:
        raise ImageGenError("The image service returned something that is not a JPG, PNG or WebP picture.", "no_image")
    log.info("Image generated: provider=%s model=%s bytes=%d", p, model(), len(raw))
    return raw, mime


def sniff(data: bytes) -> str | None:
    """The picture's real type from its first bytes (what a provider says about it is not trusted)."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return None

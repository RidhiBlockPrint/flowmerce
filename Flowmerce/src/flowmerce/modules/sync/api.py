"""The sync module's one web address: POST /api/hooks/shopify, where Shopify sends its instant
messages (webhooks.py). Reachable without signing in (each message proves itself with Shopify's
signature); answers 404 while the receiver is switched off."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from ..seo.util import read_limited
from . import webhooks

router = APIRouter()

SHOPIFY_HOOK_PATH = "/api/hooks/shopify"


@router.post(SHOPIFY_HOOK_PATH, include_in_schema=False)
async def shopify_webhook(request: Request) -> JSONResponse:
    """One message from Shopify; the exact body is needed for the signature. A body over
    MAX_BODY_BYTES is refused with 413 before it is read whole (anyone can call this address)."""
    if not webhooks.is_on():
        return JSONResponse({"error": "not found"}, status_code=404)
    body = await read_limited(request, webhooks.MAX_BODY_BYTES)
    try:
        answer = await run_in_threadpool(webhooks.receive, body, dict(request.headers))
    except Exception:  # noqa: BLE001 - not kept: Shopify sends it again later
        webhooks.log.exception("Shopify webhook could not be kept")
        return JSONResponse({"error": "could not keep the message"}, status_code=500)
    return JSONResponse(answer.body, status_code=answer.status)

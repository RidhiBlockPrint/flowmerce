"""Combined reads: several answers a page always asks for together, in one request.

The hosted server has a small share of one processor, so a page's separate requests wait in line
behind each other (measured 2 Dec 2026: calls that take 0.14 s alone took about 2 s when a page
sent five at once). Each route here calls the existing handlers, so every part is exactly what its
own address answers; the frontend files each part under that address too (lib/api.js, useApi
`parts`), so other pages still open from memory.
"""

from __future__ import annotations

import asyncio
import json
import traceback
from typing import Any

from fastapi import APIRouter, Request, Response

from . import api as seo_api
from . import section_access
from .util import HttpError

bundles = APIRouter(prefix="/api")


@bundles.get("/home/page")
def home_page(request: Request, brand: str = "all"):
    """Home's SEO & Blog summary, the article counts and the shipping summary. Shipping is
    optional: if that module cannot answer, `shipping` is null and the rest of Home still shows."""
    access = (getattr(request.state, "user", None) or {}).get("access")
    out = {
        "home": seo_api.home_data(request),
        # Article counts are SEO & Blog figures: none for a person who cannot open that section (section_access.py).
        "counts": seo_api.article_counts(request) if section_access.can_open(access, "seo") else [],
        "shipping": None,
    }
    if not section_access.can_open(access, "shipping"):
        return out  # signed in through Supabase with Shipping hidden (section_access.py)
    try:
        from ..shipping.api import summary

        out["shipping"] = summary(request, brand or "all")
    except Exception:  # noqa: BLE001 - a broken optional module must never break Home
        print(f"Home: shipping summary not available:\n{traceback.format_exc()}")
    return out


# ------------------------------------------------------------------------------- GET /api/batch
# Any page's reads in one request: /api/batch?<key>=<address>&..., each address an existing GET
# route below /api with its own query ("/cro/overview?brand=ridhi&from=2026-12-01"). Each part is
# passed through this app again inside the server, so it gets exactly the checks, validation,
# handler and answer its own address gives; its JSON is copied into the reply unchanged under its
# key. A part that fails comes back as {"__error": {"status", "error", "code"}}, so the page shows
# that one card's problem. Used through lib/api.js useBatch. BATCH_AT_ONCE parts run at a time:
# most of their time is spent waiting on Shopify, GA4 or Supabase.
BATCH_MAX_PARTS = 24
BATCH_AT_ONCE = 4


def _part_error(status: int, message: str, code: str) -> bytes:
    return json.dumps({"__error": {"status": status, "error": message, "code": code}}).encode()


async def _run_part(request: Request, address: str, gate: asyncio.Semaphore) -> bytes:
    """One address's answer (JSON bytes), exactly as a GET to that address answers it."""
    path, _, query = address.partition("?")
    if not path.startswith("/") or path.startswith("/batch"):
        return _part_error(400, "Not a readable address.", "bad_request")
    full = "/api" + path
    scope = {
        k: request.scope[k]
        for k in ("type", "asgi", "http_version", "scheme", "server", "client", "root_path")
        if k in request.scope
    }
    scope.update(
        method="GET",
        path=full,
        raw_path=full.encode(),
        query_string=query.encode(),
        headers=[(k, v) for k, v in request.scope["headers"] if k != b"content-length"],
        state={},
    )
    status, kind, chunks = 500, b"", []

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        nonlocal status, kind
        if message["type"] == "http.response.start":
            status = message["status"]
            kind = dict(message.get("headers", [])).get(b"content-type", b"")
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    async with gate:
        try:
            await request.app(scope, receive, send)
        except Exception:  # noqa: BLE001 - one part's failure must not fail the others
            print(f"batch GET {address}\n{traceback.format_exc()}")
            return _part_error(500, "Something went wrong on the server.", "server_error")
    body = b"".join(chunks)
    if not kind.startswith(b"application/json"):
        return _part_error(400, "This address cannot be read in a batch.", "bad_request")
    if status >= 400:
        try:
            err = json.loads(body)
        except ValueError:
            err = {}
        return _part_error(
            status,
            str(err.get("error") or f"Request failed ({status})"),
            str(err.get("code") or "error"),
        )
    return body or b"null"


@bundles.get("/batch")
async def batch(request: Request) -> Response:
    """Several GET addresses in one request (see the notes above)."""
    parts = list(request.query_params.multi_items())
    if not parts or len(parts) > BATCH_MAX_PARTS or len({k for k, _ in parts}) != len(parts):
        raise HttpError(400, f"Give 1 to {BATCH_MAX_PARTS} parts, each named once.", "bad_request")
    gate = asyncio.Semaphore(BATCH_AT_ONCE)
    bodies = await asyncio.gather(*(_run_part(request, address, gate) for _, address in parts))
    named = (
        json.dumps(k).encode() + b":" + body for (k, _), body in zip(parts, bodies, strict=True)
    )
    return Response(b"{" + b",".join(named) + b"}", media_type="application/json")

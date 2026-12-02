"""Combined reads: several answers a page always asks for together, in one request.

The hosted server has a small share of one processor, so a page's separate requests wait in line behind each other
(measured 2 Dec 2026: calls that take 0.14 s alone took about 2 s when a page sent five at once). Each route here
calls the existing handlers, so every part is exactly what its own address answers; the frontend files each part
under that address too (lib/api.js, useApi `parts`), so other pages still open from memory.
"""
from __future__ import annotations

import traceback

from fastapi import APIRouter, Request

from . import api as seo_api

bundles = APIRouter(prefix="/api")


@bundles.get("/shell")
def shell(request: Request):
    """What every page's frame needs: the task list and the Publishing queue (for the sidebar badge)."""
    return {"tasks": seo_api.tasks(request), "publishing": seo_api.publishing_queue(request)}


@bundles.get("/home/page")
def home_page(request: Request, brand: str = "all"):
    """Home's SEO & Blog summary, the article counts and the shipping summary. Shipping is optional: if that module
    cannot answer, `shipping` is null and the rest of Home still shows."""
    out = {"home": seo_api.home_data(request), "counts": seo_api.article_counts(request), "shipping": None}
    try:
        from ..shipping.api import summary
        out["shipping"] = summary(request, brand or "all")
    except Exception:  # noqa: BLE001 - a broken optional module must never break Home
        print(f"Home: shipping summary not available:\n{traceback.format_exc()}")
    return out

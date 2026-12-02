"""Creative on the small hosted server (2 Dec 2026): the ad rows are read once per brand and period
and shared, and the product list leaves out the fields the page never shows. No network."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.creative import api as creative_api
from flowmerce.modules.creative import service


def test_the_ad_rows_are_read_once_then_shared_until_an_ads_sync(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reads: list[tuple[str, date, date]] = []

    def read(brand: str, since: date, until: date) -> tuple[list[dict[str, Any]], str, str]:
        reads.append((brand, since, until))
        return [{"ad_id": "a1"}], "live", "USD"

    monkeypatch.setattr(service, "_read_rows", read)
    nov = (date(2026, 11, 1), date(2026, 11, 30))
    first = service._rows("ridhi", *nov)
    assert service._rows("ridhi", *nov) is first  # insights and what wins share one read
    service._rows("ridhi", date(2026, 11, 2), date(2026, 11, 30))
    service._rows("cpc", *nov)
    assert len(reads) == 3  # another period or brand is its own read
    ads_data._changed()  # what every Ads sync and write does
    service._rows("ridhi", *nov)
    assert len(reads) == 4


def test_the_product_list_leaves_out_what_the_page_never_shows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    row = {
        "handle": "kantha-quilt",
        "title": "Kantha quilt",
        "image_url": "https://img/q.jpg",
        "category": "quilt",
        "source": "claude",
        "note": "a long note from Claude" * 20,
        "url": "https://shop/products/kantha-quilt",
        "workspace_id": "w",
        "store_id": "s",
        "synced_at": "2026-12-01",
        "tagged_at": "2026-12-01",
        "model": "claude",
    }
    monkeypatch.setattr(creative_api.products, "listing", lambda _b: [row])
    monkeypatch.setattr(creative_api.review, "check", lambda p: {"ok": "note" in p})

    app = FastAPI()

    @app.middleware("http")
    async def admin(request: Request, call_next):  # type: ignore[no-untyped-def]
        request.state.user = {"id": 1, "email": "a@b", "name": "Admin", "role": "admin"}
        return await call_next(request)

    app.include_router(creative_api.creative)
    got = TestClient(app).get("/api/creative/products?brand=ridhi").json()["products"][0]
    assert set(got) == {"handle", "title", "image_url", "category", "source", "rule"}
    assert got["rule"] == {"ok": True}  # the rule check still sees the whole product

"""Creative's tag tables on the new database (new-database-sql/creative_tags.sql): the same calls
as on the old database reach flowmerce.creative_* keyed by store_id. No network: Supabase is an
httpx.MockTransport that records every request.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.ads.config import set_ads_client
from flowmerce.modules.creative import config, products, review, service, tagging
from flowmerce.modules.creative.config import set_creative_client
from flowmerce.modules.creative.newdb import NewDbCreative
from flowmerce.modules.shipping.config import ShippingConfig
from flowmerce.modules.shipping.supabase import SupabaseClient

CFG = ShippingConfig("https://example.supabase.co", "service-key", "flowmerce", 5, 0)
STORE_ID = "5e58aef9-939c-4148-a1b5-2b5947cafe3c"
WORKSPACE_ID = "d4073f80-2226-42a5-986b-189ff6bcebb5"
CONCEPT_ID = "c0000000-0000-4000-8000-000000000009"


class FakeDb:
    """PostgREST in schema `flowmerce`: GET answers `tables[table]`, writes echo their rows."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "store": [{"id": STORE_ID, "workspace_id": WORKSPACE_ID, "code": "RBP"}],
        }
        self.calls: list[tuple[str, str, list[tuple[str, str]], Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Accept-Profile" if request.method == "GET" else "Content-Profile"] \
            == "flowmerce"
        name = request.url.path.rsplit("/", 1)[-1]
        params = list(request.url.params.multi_items())
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, name, params, body))
        if request.method == "GET":
            rows = self.tables.get(name, [])
            return httpx.Response(200, json=rows, headers={"content-range": f"*/{len(rows)}"})
        rows = body if isinstance(body, list) else [{"id": 7, **(body or {})}]
        return httpx.Response(201, json=rows)

    def sent(self, method: str, name: str) -> list[tuple[list[tuple[str, str]], Any]]:
        return [(p, b) for m, n, p, b in self.calls if m == method and n == name]


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeDb]:
    monkeypatch.setenv("CREATIVE_DEMO", "false")
    monkeypatch.setenv("DEMO_MODE", "false")
    db = FakeDb()
    transport = httpx.MockTransport(db)
    set_ads_client(SupabaseClient(CFG, transport=transport))
    set_creative_client(NewDbCreative(CFG, transport=transport))
    ads_data.forget()
    yield db
    set_ads_client(None)
    set_creative_client(None)
    ads_data.forget()


def test_the_creative_client_on_the_new_database_is_the_translating_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_creative_client(None)
    monkeypatch.setenv("SHIPPING_SCHEMA", "flowmerce")
    assert isinstance(config.creative_client(), NewDbCreative)
    set_creative_client(None)
    monkeypatch.setenv("SHIPPING_SCHEMA", "ops")
    assert type(config.creative_client()) is SupabaseClient
    set_creative_client(None)


def test_rules_read_and_save_creative_rule_by_store_id(fake: FakeDb) -> None:
    fake.tables["creative_rule"] = [{
        "store_id": STORE_ID, "workspace_id": WORKSPACE_ID, "min_spend": 1000,
        "min_impressions": 1000, "target_roas": 2.0, "breakeven_roas": 1.0,
    }]
    out = service.rules("ridhi")
    assert out["rule"]["min_impressions"] == 1000 and out["rule"]["breakeven_roas"] == 1.0
    (params, _), *_ = fake.sent("GET", "creative_rule")
    assert ("store_id", f"eq.{STORE_ID}") in params
    assert not any(k == "store" for k, _ in params)

    service.save_rule("ridhi", {"min_impressions": 500}, "Asha")
    [(params, body)] = fake.sent("POST", "creative_rule")
    assert ("on_conflict", "store_id") in params
    assert body[0]["store_id"] == STORE_ID and body[0]["workspace_id"] == WORKSPACE_ID
    assert "store" not in body[0] and body[0]["min_impressions"] == 500
    assert body[0]["min_spend"] == 1000  # kept as saved, though Ads > Rules now judges


def test_products_come_back_with_their_store_code(fake: FakeDb) -> None:
    fake.tables["creative_product"] = [{
        "store_id": STORE_ID, "workspace_id": WORKSPACE_ID, "handle": "oak-quilt",
        "title": "Oak Brown Quilt", "product_type": "Quilt", "category": "quilts",
        "source": "ai", "confirmed": False, "active": True,
    }]
    [row] = products.listing("ridhi")
    assert row["store"] == "RBP" and row["handle"] == "oak-quilt"


def test_auto_confirm_updates_creative_product(fake: FakeDb) -> None:
    fake.tables["creative_product"] = [{
        "store_id": STORE_ID, "workspace_id": WORKSPACE_ID, "handle": "oak-quilt",
        "title": "Oak Brown Quilt", "product_type": "Quilt", "category": "quilts",
        "source": "ai", "confirmed": False, "active": True,
    }]
    assert review.auto_confirm("ridhi")["confirmed"] == 1
    [(params, body)] = fake.sent("PATCH", "creative_product")
    assert ("store_id", f"eq.{STORE_ID}") in params and ("handle", "in.(oak-quilt)") in params
    assert body == {"confirmed": True}


def test_ads_to_tag_come_from_ads_ad_by_platform_id(fake: FakeDb) -> None:
    fake.tables["ads_ad"] = [
        {"external_id": "120210", "name": "Quilt reel", "src_created_at": "2026-11-01T00:00:00Z",
         "ads_creative": {"format": "video", "thumbnail_url": "https://x/t.jpg",
                          "headline": "Hand printed", "primary_text": "Slow made.",
                          "link_url": "https://shop/products/oak-quilt"}},
        {"external_id": None, "name": "no id"},
    ]
    ads = tagging.store_ads("ridhi")
    assert list(ads) == ["120210"]
    ad = ads["120210"]
    assert ad["format"] == "video" and ad["thumbnail_url"] == "https://x/t.jpg"
    assert ad["headline"] == "Hand printed" and ad["primary_text"] == "Slow made."
    assert ad["link_url"] == "https://shop/products/oak-quilt"
    (params, _), *_ = fake.sent("GET", "ads_ad")
    assert ("store_id", f"eq.{STORE_ID}") in params


def test_designer_briefs_take_a_uuid_concept(fake: FakeDb) -> None:
    fake.tables["creative_concept"] = [{"id": CONCEPT_ID, "store_id": STORE_ID, "title": "Idea"}]
    fake.tables["creative_brief"] = [{"id": 1, "concept_id": CONCEPT_ID, "status": "draft"}]
    out = service.briefs_for("ridhi", CONCEPT_ID.upper())
    assert out["briefs"][0]["concept_id"] == CONCEPT_ID
    (params, _), *_ = fake.sent("GET", "creative_concept")
    assert ("id", f"eq.{CONCEPT_ID}") in params and ("store_id", f"eq.{STORE_ID}") in params


def test_concept_ids_are_numbers_or_uuids_only() -> None:
    assert service.concept_key("12") == 12
    assert service.concept_key(CONCEPT_ID) == CONCEPT_ID
    for bad in ("", "12;drop", "abc", "eq.5"):
        with pytest.raises(service.InputError):
            service.concept_key(bad)

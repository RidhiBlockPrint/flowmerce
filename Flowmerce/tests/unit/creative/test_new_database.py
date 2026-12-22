"""Creative Strategist on the new database (SHIPPING_SCHEMA=flowmerce): ad figures from the Ads
module's new tables, concepts in flowmerce.creative_concept. No network: Supabase is an
httpx.MockTransport that records every request.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date
from typing import Any

import httpx
import pytest

from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.ads.config import set_ads_client
from flowmerce.modules.creative import config, service
from flowmerce.modules.creative.config import set_creative_client
from flowmerce.modules.shipping.config import ShippingConfig
from flowmerce.modules.shipping.supabase import SupabaseClient

CFG = ShippingConfig("https://example.supabase.co", "service-key", "flowmerce", 5, 0)
STORE_ID = "5e58aef9-939c-4148-a1b5-2b5947cafe3c"
WORKSPACE_ID = "d4073f80-2226-42a5-986b-189ff6bcebb5"
AD_UUID = "a0000000-0000-4000-8000-000000000001"
CONCEPT_ID = "c0000000-0000-4000-8000-000000000009"


class FakeDb:
    """PostgREST in schema `flowmerce`: GET answers `tables[table]`; POST returns the row with an
    id. Every request is recorded."""

    def __init__(self, tables: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.tables = {
            "store": [{"id": STORE_ID, "workspace_id": WORKSPACE_ID, "code": "RBP"}],
            **(tables or {}),
        }
        self.calls: list[tuple[str, str, list[tuple[str, str]], Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Accept-Profile"] == "flowmerce"
        name = request.url.path.rsplit("/", 1)[-1]
        params = list(request.url.params.multi_items())
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, name, params, body))
        if request.method == "GET":
            rows = self.tables.get(name, [])
            return httpx.Response(200, json=rows, headers={"content-range": f"*/{len(rows)}"})
        return httpx.Response(201, json=[{"id": CONCEPT_ID, **body}])

    def sent(self, method: str, name: str) -> list[tuple[list[tuple[str, str]], Any]]:
        return [(p, b) for m, n, p, b in self.calls if m == method and n == name]


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeDb]:
    monkeypatch.setenv("CREATIVE_DEMO", "false")  # live: read the (fake) database
    monkeypatch.setenv("DEMO_MODE", "false")
    db = FakeDb()
    client = SupabaseClient(CFG, transport=httpx.MockTransport(db))
    set_ads_client(client)
    set_creative_client(client)
    ads_data.forget()
    yield db
    set_ads_client(None)
    set_creative_client(None)
    ads_data.forget()


def test_creative_uses_the_flowmerce_schema_only_on_the_new_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SHIPPING_SCHEMA", "flowmerce")
    assert config.creative_schema() == "flowmerce"
    monkeypatch.setenv("SHIPPING_SCHEMA", "ops")
    assert config.creative_schema() == "creative"


def test_live_rows_come_from_the_new_ads_tables(fake: FakeDb) -> None:
    fake.tables.update(
        {
            "ads_account": [
                {"id": "g", "platform": "google", "currency": "USD"},
                {"id": "m", "platform": "meta", "currency": "INR"},
            ],
            "ads_ad": [
                {
                    "id": AD_UUID,
                    "external_id": "120001",
                    "name": "CR1 | craft",
                    "post_id": "10_20",
                    "ads_creative": {
                        "format": "video",
                        "thumbnail_url": "https://x.fbcdn.net/t.jpg",
                        "headline": "Made by hand",
                        "primary_text": None,
                        "link_url": "https://shop/products/oak-quilt",
                    },
                },
            ],
            "ads_daily": [
                {
                    "entity_id": AD_UUID,
                    "day": "2026-11-20",
                    "platform": "meta",
                    "spend": 880,
                    "impressions": 10_000,
                    "clicks": 150,
                    "purchases": 3,
                    "purchase_value": 9_000,
                    "video_3s_views": 2_500,
                    "video_plays": 9_000,
                    "video_p25": 2_000,
                    "video_p50": 900,
                    "video_p75": 400,
                    "video_p95": 250,
                    "video_thruplays": 300,
                },
            ],
        }
    )
    rows, source, currency = service._rows("ridhi", date(2026, 11, 1), date(2026, 11, 26))
    assert (source, currency) == ("live", "INR")  # the Meta account's currency: its rows are Meta's
    assert rows == [
        {
            "ad_id": "120001",
            "day": "2026-11-20",
            "platform": "meta",
            "ad_name": "CR1 | craft",
            "ad_format": "video",
            "headline": "Made by hand",
            "primary_text": None,
            "link_url": "https://shop/products/oak-quilt",
            "thumbnail_url": "https://x.fbcdn.net/t.jpg",
            "post_id": "10_20",
            "spend": 880,
            "impressions": 10_000,
            "clicks": 150,
            "purchases": 3,
            "purchase_value": 9_000,
            "video_3s_views": 2_500,
            "video_plays": 9_000,
            "video_p25": 2_000,
            "video_p50": 900,
            "video_p75": 400,
            "video_p95": 250,
            "video_thruplays": 300,
            # For My creatives (14 Dec 2026); not in this row, so None.
            "link_clicks": None,
            "add_to_cart": None,
            "video_watch_seconds": None,
            "video_seconds": None,
            "created_at": None,
        }
    ]
    q = fake.sent("GET", "ads_daily")[0][0]
    assert ("level", "eq.ad") in q and ("store_id", f"eq.{STORE_ID}") in q
    assert ("day", "gte.2026-11-01") in q and ("day", "lte.2026-11-26") in q
    # read page by page: the first page asks for 1,000 rows (not one huge answer Supabase would cut)
    assert {n for _, n, _, _ in fake.calls} == {"store", "ads_account", "ads_ad", "ads_daily"}


def test_no_ad_account_yet_means_no_rows(fake: FakeDb) -> None:
    assert service._rows("ridhi", date(2026, 11, 1), date(2026, 11, 26)) == ([], "live", "USD")


def test_the_boards_cards_and_history_have_their_own_tables(fake: FakeDb) -> None:
    from flowmerce.modules.creative import cards
    from flowmerce.modules.creative.newdb import NewDbCreative

    set_creative_client(NewDbCreative(CFG, transport=httpx.MockTransport(fake)))
    card = {"id": CONCEPT_ID, "title": "Stripes", "stage": "brief", "words_status": "none"}
    fake.tables["creative_card"] = [
        {**card, "source": "concept", "source_id": "1", "brief": {}, "updated_at": "2026-12-22"}
    ]
    cards._history("ridhi", CONCEPT_ID)
    assert cards._cards("ridhi")[0]["title"] == "Stripes"
    for table in ("creative_card", "creative_card_history"):
        assert ("store_id", f"eq.{STORE_ID}") in fake.sent("GET", table)[0][0]


def test_concepts_are_kept_in_creative_concept(fake: FakeDb) -> None:
    out = service.save_concept(
        "ridhi", {"title": "From the block to your table", "evidence": "video ROAS 6.2"}, "asha"
    )
    (_, body) = fake.sent("POST", "creative_concept")[0]
    assert body["workspace_id"] == WORKSPACE_ID and body["store_id"] == STORE_ID
    assert "store" not in body and body["evidence"] == ["video ROAS 6.2"]
    assert body["created_by"] == "asha"  # text in this table
    assert out["concept"]["id"] == CONCEPT_ID and out["concept"]["store"] == "RBP"

    fake.tables["creative_concept"] = [
        {
            "id": CONCEPT_ID,
            "store_id": STORE_ID,
            "title": "From the block to your table",
            "hook": "One block.",
            "funnel_stage": "tof",
            "evidence": ["video ROAS 6.2"],
        }
    ]
    listed = service.concepts("ridhi")
    assert listed["concepts"][0]["store"] == "RBP"
    assert ("store_id", f"eq.{STORE_ID}") in fake.sent("GET", "creative_concept")[0][0]
    brief = service.brief_for(CONCEPT_ID, "ridhi")  # uuid ids compare as text
    assert brief["conceptId"] == CONCEPT_ID and "From the block to your table" in brief["markdown"]
    with pytest.raises(service.InputError):
        service.brief_for("c0000000-0000-4000-8000-00000000ffff", "ridhi")

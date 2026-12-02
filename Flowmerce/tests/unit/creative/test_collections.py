"""Ads tied to collections and products: collection links, the candidate products Claude may pick,
category fallbacks, and the collection grouping. No network: Supabase and Claude are fakes."""

from __future__ import annotations

from typing import Any

import pytest
from tests.unit.creative.test_tags_patterns import RULE, FakeCreative, StubClaude, live, row  # noqa: F401

from flowmerce.modules.creative import patterns, products, tagging, taxonomy

PRODUCTS = {
    "indigo-quilt": {
        "handle": "indigo-quilt",
        "title": "Indigo Floral Quilt",
        "category": "quilts",
        "print": "floral",
        "color": "indigo_blue",
    },
    "rose-quilt": {"handle": "rose-quilt", "title": "Rose Buti Quilt", "category": "quilts"},
    "ruffle-cloth": {
        "handle": "ruffle-cloth",
        "title": "Mustard Ruffle Tablecloth",
        "category": "table_linen",
    },
}
COLLECTIONS = {
    "quilts": {
        "handle": "quilts",
        "title": "Quilts",
        "product_handles": ["indigo-quilt", "rose-quilt"],
    },
}


def test_collection_links_are_read() -> None:
    assert (
        patterns.collection_handle("https://ridhiblockprint.com/collections/Quilts?x=1") == "quilts"
    )
    assert patterns.collection_handle("https://ridhiblockprint.com/pages/gifting") is None
    assert patterns.collection_handle(None) is None


def test_a_collection_takes_the_category_most_of_its_products_share() -> None:
    assert patterns.collection_category(COLLECTIONS["quilts"], PRODUCTS) == "quilts"
    assert patterns.collection_category(None, PRODUCTS) is None


def test_candidates_come_from_the_collection_else_from_matching_titles() -> None:
    by_collection = {"link_url": "https://r.com/collections/quilts", "name": "CR1 | Quilt Video"}
    assert tagging.candidate_products(by_collection, PRODUCTS, COLLECTIONS) == [
        "indigo-quilt",
        "rose-quilt",
    ]
    by_name = {"link_url": None, "name": "CR72 | New Ruffle Tablecloth Static"}
    assert tagging.candidate_products(by_name, PRODUCTS, COLLECTIONS)[0] == "ruffle-cloth"
    assert tagging.candidate_products({"name": "", "link_url": None}, PRODUCTS, COLLECTIONS) == []


def test_ads_are_grouped_by_collection_and_take_its_category() -> None:
    rows = [
        row("q", "2026-11-20", 200, 5000, 600, link="https://r.com/collections/quilts"),
        row("n", "2026-11-20", 150, 3000, 100),
    ]
    tags = {"n": {"category": "table_linen", "product_handle": "ruffle-cloth", "source": "manual"}}
    ads = {
        a["adId"]: a
        for a in patterns.ad_performance(
            rows, tags, PRODUCTS, patterns.DEFAULT_SEASONS, RULE, COLLECTIONS
        )
    }
    assert ads["q"]["tags"]["collection"] == "quilts" and ads["q"]["tags"]["category"] == "quilts"
    assert ads["q"]["collectionTitle"] == "Quilts"
    assert (
        ads["n"]["tags"]["product"] == "ruffle-cloth"
        and ads["n"]["productTitle"] == "Mustard Ruffle Tablecloth"
    )
    groups = {g["value"]: g for g in patterns.group_by(list(ads.values()), "collection", RULE)}
    assert groups["quilts"]["ads"] == 1 and groups[patterns.UNTAGGED]["ads"] == 1


def test_claude_picks_a_product_only_from_the_candidates(
    live: FakeCreative,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    live.tables["product"] = [{"store": "RBP", **p} for p in PRODUCTS.values()]
    live.tables["collection"] = [{"store": "RBP", **c} for c in COLLECTIONS.values()]
    monkeypatch.setattr(
        tagging,
        "store_ads",
        lambda brand: {
            "a1": {
                "id": "a1",
                "name": "CR1 | Quilt Video",
                "created_time": "2026-11-02",
                "link_url": "https://r.com/collections/quilts",
                "format": "video",
            },
        },
    )
    stub = StubClaude()
    monkeypatch.setattr(tagging, "_ask", stub)
    tagging.tag_ads("ridhi", 5)
    assert stub.schemas[0]["properties"]["product_handle"]["enum"] == [
        "indigo-quilt",
        "rose-quilt",
        "none",
    ]
    tag = tagging.tags_by_ad("ridhi")["a1"]
    assert tag["product_handle"] == "indigo-quilt" and tag["category"] == "quilts"


def test_a_product_set_by_hand_must_exist(live: FakeCreative) -> None:  # noqa: F811
    live.tables["product"] = [{"store": "RBP", **p} for p in PRODUCTS.values()]
    saved = tagging.update_ad(
        "ridhi", "a2", {"product_handle": "ruffle-cloth", "category": "table_linen"}
    )
    assert saved["product_handle"] == "ruffle-cloth" and saved["source"] == "manual"
    with pytest.raises(taxonomy.InvalidTagError):
        tagging.update_ad("ridhi", "a2", {"product_handle": "no-such-thing"})
    assert tagging.update_ad("ridhi", "a2", {"product_handle": ""})["product_handle"] is None


def test_collections_are_saved_with_their_products(live: FakeCreative) -> None:  # noqa: F811
    assert products.sync_collections("RBP", list(COLLECTIONS.values())) == 1
    assert products.collections("ridhi")["quilts"]["product_handles"] == [
        "indigo-quilt",
        "rose-quilt",
    ]


def test_reading_collections_follows_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    from flowmerce.modules.seo.integrations import shopify

    pages = [
        {
            "collections": {
                "nodes": [
                    {
                        "handle": "Quilts",
                        "title": "Quilts",
                        "products": {"nodes": [{"handle": "indigo-quilt"}]},
                    }
                ],
                "pageInfo": {"hasNextPage": True, "endCursor": "c1"},
            }
        },
        {
            "collections": {
                "nodes": [{"handle": "sale", "title": "Sale", "products": {"nodes": []}}],
                "pageInfo": {"hasNextPage": False, "endCursor": None},
            }
        },
    ]
    seen: list[Any] = []

    def fake_gql(b: Any, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        seen.append(variables["after"])
        return pages[len(seen) - 1]

    monkeypatch.setattr(shopify, "_gql", fake_gql)
    out = products.read_collections(object())
    assert [c["handle"] for c in out] == ["quilts", "sale"] and seen == [None, "c1"]
    assert out[0]["product_handles"] == ["indigo-quilt"]

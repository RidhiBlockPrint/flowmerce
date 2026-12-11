"""The SEO -> ERP copy (services/erp_copy.py): translation of values, fixed ids, and only changed rows sent."""
from __future__ import annotations

from typing import Any

from flowmerce.modules.seo.services import erp_copy

STORES = {"RBP": {"workspace_id": "w", "store_id": "s-rbp"}, "CPC": {"workspace_id": "w", "store_id": "s-cpc"}}

ARTICLE = {"id": 7, "brand_id": "ridhi", "topic_id": 3, "title": "T", "handle": "h", "primary_keyword": "k",
           "meta_title": None, "meta_description": None, "summary_html": None, "body_html": "<p>x</p>",
           "tags": "a, b", "author": None, "image_url": None, "image_alt": None, "status": "publish_requested",
           "version": 2, "content_hash": "c", "approved_hash": "c", "approved_at": None, "shopify_article_id": 99,
           "live_hash": None, "live_url": None, "publish_at": "2026-12-08T04:30:00Z", "published_at": None,
           "origin": "claude", "last_error": None, "created_at": "x", "updated_at": "y"}
TOPIC = {"id": 3, "brand_id": "ridhi", "title": "T", "primary_keyword": "k", "keyword_norm": "k",
         "secondary_keywords": "x, y", "intent": "weird", "search_volume": 1, "keyword_difficulty": 2,
         "volume_source": None, "rationale": "", "notes": "", "validation_note": "", "status": "in_production",
         "source": "claude", "created_at": "x", "updated_at": "y"}


def fake_rows(tables: dict[str, list[dict[str, Any]]]) -> erp_copy.Rows:
    def rows(sql: str) -> list[dict[str, Any]]:
        name = sql.split("FROM ")[1].split()[0]
        return [dict(r) for r in tables.get(name, [])]
    return rows


def table(plan: erp_copy.Plan, name: str) -> list[dict[str, Any]]:
    return next(t.rows for t in plan.tables if t.name == name)


def test_values_are_translated_and_linked() -> None:
    plan = erp_copy.build(fake_rows({"articles": [ARTICLE], "topics": [TOPIC]}), STORES)
    topic = table(plan, "seo_topic")[0]
    art = table(plan, "seo_article")[0]
    assert topic["status"] == "drafting" and topic["source"] == "ai" and topic["intent"] is None
    assert topic["secondary_keywords"] == ["x", "y"]
    assert art["status"] == "scheduled" and art["origin"] == "app" and art["tags"] == ["a", "b"]
    assert art["topic_id"] == topic["id"] and art["store_id"] == "s-rbp"
    assert art["shopify_article_external_id"] == "99"


def test_ids_are_fixed_so_a_second_copy_updates_the_same_rows() -> None:
    a = erp_copy.build(fake_rows({"articles": [ARTICLE]}), STORES)
    b = erp_copy.build(fake_rows({"articles": [ARTICLE]}), STORES)
    assert table(a, "seo_article")[0]["id"] == table(b, "seo_article")[0]["id"]


def test_unknown_brand_is_left_out() -> None:
    plan = erp_copy.build(fake_rows({"articles": [{**ARTICLE, "brand_id": "other"}]}), STORES)
    assert table(plan, "seo_article") == []


def test_same_day_calendar_entries_share_one_slot() -> None:
    base = {"brand_id": "ridhi", "run_on": "2026-12-08", "event_key": "e", "event_name": "Xmas", "article_id": None}
    plan = erp_copy.build(fake_rows({"content_schedule": [
        {**base, "id": 1, "action": "research", "status": "done"},
        {**base, "id": 2, "action": "draft", "status": "planned"}]}), STORES)
    slots = table(plan, "seo_schedule_slot")
    assert len(slots) == 1 and "research" in slots[0]["note"] and "draft" in slots[0]["note"]


def test_only_changed_rows_are_sent_again() -> None:
    sent: dict[str, dict[str, str]] = {}
    first = erp_copy.changed(erp_copy.build(fake_rows({"articles": [ARTICLE]}), STORES), sent)
    assert [t.name for t in first] == ["seo_article"]
    erp_copy.remember(first, sent)
    assert erp_copy.changed(erp_copy.build(fake_rows({"articles": [ARTICLE]}), STORES), sent) == []
    edited = erp_copy.build(fake_rows({"articles": [{**ARTICLE, "title": "New"}]}), STORES)
    again = erp_copy.changed(edited, sent)
    assert len(again) == 1 and again[0].rows[0]["title"] == "New"


def test_tick_does_nothing_when_switched_off(monkeypatch: Any) -> None:
    from flowmerce.modules.seo.config import config
    monkeypatch.setattr(config, "seo_erp_copy", False, raising=False)
    assert erp_copy.tick() == 0

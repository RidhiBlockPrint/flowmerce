"""Creative Strategist's tags, rules, seasons and designer briefs on the new database
(SHIPPING_SCHEMA=flowmerce): Flowmerce's own creative_* tables (new-database-sql/main_catch_up.sql),
the shared product / collection tables read-only. No network: Supabase is an in-memory fake that
looks like the new database's `flowmerce` schema.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.ads.config import set_ads_client
from flowmerce.modules.creative import products, review, service, tagging
from flowmerce.modules.creative.config import set_creative_client
from flowmerce.modules.shipping.config import ShippingConfig
from flowmerce.modules.shipping.supabase import Page

from .test_tags_patterns import StubClaude

CFG = ShippingConfig("https://example.supabase.co", "service-key", "flowmerce", 5, 0)
RBP = "5e58aef9-939c-4148-a1b5-2b5947cafe3c"
CPC = "6e58aef9-939c-4148-a1b5-2b5947cafe3d"
WS = "d4073f80-2226-42a5-986b-189ff6bcebb5"
AD1 = "a0000000-0000-4000-8000-000000000001"
AD2 = "a0000000-0000-4000-8000-000000000002"
CONCEPT = "c0000000-0000-4000-8000-000000000009"
SHARED = ("product", "collection", "product_collection", "ads_ad", "store")


class NewDb:
    """select / upsert / update / insert over in-memory tables with eq, in and neq filters.
    `cfg.schema` is `flowmerce`, so the code takes its new-database paths."""

    cfg = CFG
    KEYS = {
        "creative_product_tag": ("store_id", "handle"),
        "creative_ad_tag": ("ad_id",),
        "creative_rule": ("store_id",),
        "creative_season": ("store_id", "season"),
    }

    def __init__(self) -> None:
        self.writes: list[tuple[str, str]] = []
        self.tables: dict[str, list[dict[str, Any]]] = {
            "store": [
                {"id": RBP, "workspace_id": WS, "code": "RBP"},
                {"id": CPC, "workspace_id": WS, "code": "CPC"},
            ],
            "product": [
                {"id": "p1", "store_id": RBP, "handle": "indigo-quilt", "title": "Indigo Quilt",
                 "product_type": "Quilt", "featured_image_url": "https://img/q.jpg",
                 "online_store_url": "https://shop/products/indigo-quilt", "status": "active",
                 "removed_at": None},
                {"id": "p2", "store_id": RBP, "handle": "rose-sheet", "title": "Rose Sheet",
                 "product_type": "", "featured_image_url": None, "online_store_url": None,
                 "status": "active", "removed_at": None},
                {"id": "p3", "store_id": RBP, "handle": "old-runner", "title": "Old Runner",
                 "product_type": "Table Runner", "featured_image_url": None,
                 "online_store_url": None, "status": "archived", "removed_at": None},
            ],
            "collection": [{"id": "c1", "store_id": RBP, "handle": "quilts", "title": "Quilts"}],
            "product_collection": [
                {"store_id": RBP, "collection_id": "c1", "product_id": "p1"},
                {"store_id": RBP, "collection_id": "c1", "product_id": "p3"},
            ],
            "ads_ad": [
                {"id": AD1, "store_id": RBP, "platform": "meta", "external_id": "120001",
                 "name": "Craft video", "src_created_at": "2026-11-02T00:00:00+00:00",
                 "ads_creative": {"format": "video", "thumbnail_url": None,
                                  "primary_text": "Printed by hand in Jaipur.",
                                  "headline": "Indigo quilt",
                                  "link_url": "https://x.com/products/indigo-quilt"}},
                {"id": AD2, "store_id": RBP, "platform": "meta", "external_id": "120002",
                 "name": "Sale image", "src_created_at": "2026-11-01T00:00:00+00:00",
                 "ads_creative": {"format": "image", "thumbnail_url": None,
                                  "primary_text": "40% off", "headline": "Sale",
                                  "link_url": None}},
            ],
            "creative_product_tag": [],
            "creative_ad_tag": [],
            "creative_rule": [{"store_id": RBP, "workspace_id": WS, "min_spend": 1000,
                               "min_impressions": 1000, "target_roas": 2.0,
                               "breakeven_roas": 1.0}],
            "creative_season": [],
            "creative_concept": [{"id": CONCEPT, "store_id": RBP, "workspace_id": WS,
                                  "title": "From the block to your table", "hook": "One block.",
                                  "funnel_stage": "tof", "evidence": []}],
            "creative_brief": [],
        }

    @staticmethod
    def _match(row: dict[str, Any], filters: list[tuple[str, str]]) -> bool:
        for col, cond in filters:
            if col in ("select", "order"):
                continue
            op, _, value = cond.partition(".")
            have = row.get(col)
            if op == "eq" and str(have).lower() != value.lower():
                return False
            if op == "in" and str(have) not in value.strip("()").split(","):
                return False
        return True

    def select(self, table: str, params: Any = None, *, offset: int = 0, limit: int = 1000,
               **_: Any) -> Page:
        rows = [dict(r) for r in self.tables.get(table, []) if self._match(r, list(params or []))]
        return Page(rows=rows[offset : offset + limit], total=None)

    def upsert(self, table: str, rows: list[dict[str, Any]], on_conflict: str) -> None:
        assert table not in SHARED, f"Flowmerce must never write the shared table {table}"
        keys = tuple(on_conflict.split(","))
        assert keys == self.KEYS[table]
        self.writes.append(("upsert", table))
        for row in rows:
            found = next((r for r in self.tables[table]
                          if all(r.get(k) == row.get(k) for k in keys)), None)
            if found is None:
                self.tables[table].append(dict(row))
            else:
                found.update(row)

    def update(self, table: str, filters: list[tuple[str, str]], values: dict[str, Any]) -> None:
        self.update_returning(table, filters, values)

    def update_returning(self, table: str, filters: list[tuple[str, str]],
                         values: dict[str, Any]) -> list[dict[str, Any]]:
        assert table not in SHARED, f"Flowmerce must never write the shared table {table}"
        self.writes.append(("update", table))
        out = []
        for r in self.tables[table]:
            if self._match(r, filters):
                r.update(values)
                out.append(dict(r))
        return out

    def close(self) -> None:
        """The real client's close (set_ads_client calls it when swapping clients)."""

    def insert_returning(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        assert table not in SHARED
        self.writes.append(("insert", table))
        saved = {"id": f"b000000{len(self.tables[table])}", **row}
        self.tables[table].append(saved)
        return dict(saved)


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> Iterator[NewDb]:
    monkeypatch.setenv("CREATIVE_DEMO", "false")
    monkeypatch.delenv("DEMO_MODE", raising=False)
    fake = NewDb()
    set_creative_client(fake)
    set_ads_client(fake)  # type: ignore[arg-type]
    ads_data.forget()
    yield fake
    set_creative_client(None)
    set_ads_client(None)
    ads_data.forget()


# ------------------------------------------------------------------------------ products
def test_products_are_the_shared_ones_with_flowmerce_tags_laid_over(db: NewDb) -> None:
    db.tables["creative_product_tag"].append(
        {"store_id": RBP, "workspace_id": WS, "handle": "rose-sheet", "color": "pink",
         "source": "manual", "confirmed": True}
    )
    rows = {r["handle"]: r for r in products.listing("ridhi")}
    assert set(rows) == {"indigo-quilt", "rose-sheet"}  # the archived product is left out
    assert rows["indigo-quilt"]["image_url"] == "https://img/q.jpg"
    assert rows["indigo-quilt"]["store"] == "RBP" and rows["indigo-quilt"]["source"] is None
    assert rows["rose-sheet"]["color"] == "pink" and rows["rose-sheet"]["confirmed"] is True
    every = products.by_handle("ridhi")
    assert every["old-runner"]["active"] is False  # old ads still find old products


def test_reading_products_copies_nothing_on_the_new_database(db: NewDb) -> None:
    out = products.sync("ridhi")
    assert out["products"] == 2 and out["collections"] == 1
    assert db.writes == []


def test_collections_come_from_the_shared_tables(db: NewDb) -> None:
    cols = products.collections("ridhi")
    assert cols["quilts"]["product_handles"] == ["indigo-quilt", "old-runner"]


def test_a_hand_edit_makes_flowmerce_own_tag_row(db: NewDb) -> None:
    out = products.update("ridhi", "rose-sheet", {"color": "pink"})
    assert out["color"] == "pink" and out["source"] == "manual" and out["confirmed"] is True
    (row,) = db.tables["creative_product_tag"]
    assert row["store_id"] == RBP and row["workspace_id"] == WS and row["handle"] == "rose-sheet"
    with pytest.raises(products.NotFoundError):
        products.update("ridhi", "no-such-thing", {"color": "red"})


def test_claude_tags_products_and_the_rules_confirm_them(
    db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tagging, "_ask", StubClaude())
    assert tagging.tag_products("ridhi", 10)["tagged"] == 2
    tags = {t["handle"]: t for t in db.tables["creative_product_tag"]}
    # "Quilt" agrees with Claude's quilts: confirmed at once; the sheet waits for a person
    assert tags["indigo-quilt"]["confirmed"] is True and tags["indigo-quilt"]["source"] == "ai"
    assert tags["rose-sheet"]["confirmed"] is False
    review.confirm_products("ridhi", ["rose-sheet"])
    assert tags["rose-sheet"]["confirmed"] is True


def test_apply_rules_corrects_claude_on_flowmerce_rows(db: NewDb) -> None:
    db.tables["creative_product_tag"].append(
        {"store_id": RBP, "workspace_id": WS, "handle": "indigo-quilt", "category": "bedding",
         "source": "ai", "confirmed": False}
    )
    assert review.apply_rules("ridhi")["changed"] == 1
    (row,) = db.tables["creative_product_tag"]
    assert row["category"] == "quilts" and row["source"] == "manual" and row["confirmed"] is True


# ------------------------------------------------------------------------------ ads
def test_ad_tags_are_keyed_by_the_ads_ad_uuid_but_read_by_meta_id(
    db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tagging, "_ask", StubClaude())
    ads = tagging.store_ads("ridhi")
    assert ads["120001"]["headline"] == "Indigo quilt" and ads["120001"]["format"] == "video"
    tagging.update_ad("ridhi", "120002", {"hook_type": "offer_discount"})
    out = tagging.tag_ads("ridhi", 10, retag=True)
    assert out["tagged"] == 1
    saved = {t["ad_id"]: t for t in db.tables["creative_ad_tag"]}
    assert set(saved) == {AD1, AD2} and saved[AD1]["store_id"] == RBP
    assert "store" not in saved[AD1]
    tags = tagging.tags_by_ad("ridhi")
    assert tags["120001"]["source"] == "ai" and tags["120001"]["product_handle"] == "indigo-quilt"
    assert tags["120002"]["source"] == "manual" and tags["120002"]["store"] == "RBP"
    review.confirm_ads("ridhi", ["120001"])
    assert saved[AD1]["confirmed"] is True
    with pytest.raises(products.NotFoundError):
        tagging.update_ad("ridhi", "999", {"hook_type": "question"})


# ------------------------------------------------------------------------------ rules, seasons
def test_rules_and_seasons_use_flowmerce_tables(db: NewDb) -> None:
    assert service.rules("ridhi")["rule"]["min_spend"] == 1000
    out = service.save_rule("ridhi", {"target_roas": 3}, "tester")
    assert out["rule"]["target_roas"] == 3.0
    (rule,) = db.tables["creative_rule"]
    assert rule["store_id"] == RBP and "store" not in rule and rule["updated_by"] == "tester"
    out = service.save_seasons("ridhi", [{"season": "summer", "start": "05-15", "end": "08-31"}])
    assert {"season": "summer", "start": "05-15", "end": "08-31"} in out["seasons"]
    (season,) = db.tables["creative_season"]
    assert season["store_id"] == RBP and season["workspace_id"] == WS


# ------------------------------------------------------------------------------ designer briefs
def test_designer_briefs_hang_off_the_uuid_concept(db: NewDb) -> None:
    concept = service.concept_row("ridhi", CONCEPT)
    assert concept["store"] == "RBP"
    saved = service.save_brief("RBP", CONCEPT, "# Brief", {"sizes": ["1:1"]}, "asha")
    assert saved["concept_id"] == CONCEPT and saved["store_id"] == RBP
    assert service.briefs_for("ridhi", CONCEPT)["briefs"][0]["body_md"] == "# Brief"
    approved = service.approve_brief("ridhi", saved["id"], "ravi")
    assert approved["status"] == "approved" and approved["approved_by"] == "ravi"
    with pytest.raises(products.NotFoundError):
        service.approve_brief("cpc", saved["id"], "ravi")  # another store's brief
    with pytest.raises(products.NotFoundError):
        service.concept_row("cpc", CONCEPT)

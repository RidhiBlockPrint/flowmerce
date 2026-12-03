"""What is left to tag (GET /api/creative/to-tag): the counts behind the menu's number, the Tasks
list and the daily reminder. No network: the Supabase client is a small stand-in."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from flowmerce.modules.creative import products, service

NOW = datetime.now(UTC)


class Products:
    """creative.product: `untagged` by store, and when each store was last read from Shopify."""

    def __init__(self) -> None:
        self.untagged = {"RBP": 3, "CPC": 0}
        self.synced: dict[str, Any] = {"RBP": NOW - timedelta(days=1), "CPC": None}
        self.asked: list[list[tuple[str, str]]] = []

    def select(
        self, table: str, params: list[tuple[str, str]], count: bool = False, limit: int = 0
    ) -> Any:
        assert table == "product" and limit == 1  # counted in the database, never downloaded
        self.asked.append(params)
        store = dict(params)["store"].removeprefix("eq.")
        if count:
            return SimpleNamespace(rows=[], total=self.untagged[store])
        at = self.synced[store]
        return SimpleNamespace(rows=[{"synced_at": at.isoformat()}] if at else [], total=None)


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> Products:
    fake = Products()
    ads = {
        "ridhi": [],
        "cpc": [
            {"createdAt": "2026-12-02T10:00:00+00:00", "tags": {"source": None}},
            {"createdAt": "2026-12-01T10:00:00+00:00", "tags": {"source": None}},
            {"createdAt": "2026-11-30T10:00:00+00:00", "tags": {"source": "ai"}},
        ],
    }
    monkeypatch.setattr(service, "creative_config", lambda: SimpleNamespace(demo=False))
    monkeypatch.setattr(service, "new_ads", lambda brand: {"ads": ads[brand]})
    monkeypatch.setattr(products, "client", lambda: fake)
    monkeypatch.setattr(service, "_to_tag", None)
    return fake


def test_each_brand_says_what_is_left(db: Products) -> None:
    ridhi, cpc = service.to_tag()
    assert (ridhi["brand"], ridhi["ads"], ridhi["products"]) == ("ridhi", 0, 3)
    assert ridhi["adsSince"] is None and ridhi["syncDue"] is False
    assert (cpc["brand"], cpc["ads"], cpc["products"]) == ("cpc", 2, 0)
    assert cpc["adsSince"] == "2026-12-01T10:00:00+00:00"  # the oldest one still waiting
    assert cpc["syncDue"] is True and cpc["syncedAt"] is None  # never read from Shopify
    counted = [p for p in db.asked if ("source", "is.null") in p]
    assert len(counted) == 2 and all(("active", "eq.true") in p for p in counted)


def test_products_are_due_a_week_after_the_last_sync(db: Products) -> None:
    db.synced["RBP"] = NOW - timedelta(days=8)
    assert service.to_tag()[0]["syncDue"] is True


def test_the_answer_is_kept_until_someone_tags(db: Products) -> None:
    assert service.to_tag()[0]["products"] == 3
    reads = len(db.asked)
    db.untagged["RBP"] = 0
    assert service.to_tag()[0]["products"] == 3 and len(db.asked) == reads
    assert service.to_tag(fresh=True)[0]["products"] == 0
    assert service.to_tag()[0]["products"] == 0  # and the fresh answer is the one kept


def test_sample_data_never_reminds(db: Products, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "creative_config", lambda: SimpleNamespace(demo=True))
    assert service.to_tag() == [] and db.asked == []

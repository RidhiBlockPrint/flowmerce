"""The new-ads list (GET /api/creative/new-ads): ads made in the last days, also before they have
delivered, on the new and the old database. No network: Supabase is the fake of
test_new_database_tags.py or a small stand-in."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.creative import service, tagging

from .test_new_database_tags import STORE_ID, FakeDb, fake  # noqa: F401 - fake is a fixture

NOW = datetime.now(UTC)


def _ad(ad_id: str, name: str, days_ago: int) -> dict[str, Any]:
    return {
        "external_id": ad_id,
        "name": name,
        "src_created_at": (NOW - timedelta(days=days_ago)).isoformat(),
        "ads_creative": {"format": "video", "thumbnail_url": f"https://x/{ad_id}.jpg"},
    }


def test_new_ads_are_listed_newest_first_with_their_tags(fake: FakeDb) -> None:  # noqa: F811
    fake.tables["ads_ad"] = [_ad("11", "Yesterday's reel", 1), _ad("12", "Today's reel", 0)]
    fake.tables["creative_ad_tag"] = [
        {"ad_id": "11", "store_id": STORE_ID, "hook_type": "offer", "source": "ai"}
    ]
    out = service.new_ads("ridhi")
    assert [a["name"] for a in out["ads"]] == ["Today's reel", "Yesterday's reel"]
    assert out["untagged"] == 1 and out["days"] == 7
    today, yesterday = out["ads"]
    assert today["sums"]["impressions"] == 0  # listed although it has not delivered
    assert today["verdict"] == "insufficient_data" and today["createdAt"] == NOW.isoformat()
    assert today["thumbnailUrl"] == "https://x/12.jpg" and today["tags"]["format"] == "video"
    assert yesterday["tags"]["source"] == "ai" and yesterday["tags"]["hook_type"] == "offer"


def test_only_the_last_days_and_only_their_tags_are_read(fake: FakeDb) -> None:  # noqa: F811
    fake.tables["ads_ad"] = [_ad("11", "Reel", 1)]
    service.new_ads("ridhi")
    service.new_ads("ridhi")
    since = (NOW.date() - timedelta(days=7)).isoformat()
    reads = fake.sent("GET", "ads_ad")
    assert len(reads) == 1  # kept until the next Ads sync: the menu asks on every page
    assert ("src_created_at", f"gte.{since}") in reads[0][0]
    tag_reads = fake.sent("GET", "creative_ad_tag")
    assert len(tag_reads) == 2  # tags are read fresh, so the number drops as ads are tagged
    assert all(("ad_id", "in.(11)") in params for params, _ in tag_reads)
    ads_data._changed()
    service.new_ads("ridhi")
    assert len(fake.sent("GET", "ads_ad")) == 2


def test_it_says_when_meta_was_last_read(
    fake: FakeDb,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out = service.new_ads("ridhi")
    assert out["readAt"] is None and out["readOk"] is True  # never read yet
    monkeypatch.setattr(
        ads_data, "account", lambda key: {"last_run_at": f"at {key}", "last_status": "failed"}
    )
    out = service.new_ads("ridhi")
    assert out["readAt"] == "at meta:ridhi" and out["readOk"] is False


def test_no_new_ads_reads_no_tags(fake: FakeDb) -> None:  # noqa: F811
    out = service.new_ads("ridhi")
    assert out["ads"] == [] and out["untagged"] == 0
    assert fake.sent("GET", "creative_ad_tag") == []


def test_the_old_database_is_filtered_by_created_time() -> None:
    seen: list[list[tuple[str, str]]] = []

    class Old:
        def select(self, _t: str, params: list[tuple[str, str]], **_k: Any) -> Any:
            seen.append(params)
            return type("P", (), {"rows": [{"id": "9", "name": "Old db ad"}]})()

    since = NOW.date()
    assert list(service.ad_details(Old(), "meta:ridhi", since)) == ["9"]
    assert ("created_time", f"gte.{since.isoformat()}") in seen[0]
    service.ad_details(Old(), "meta:ridhi")
    assert all(k != "created_time" for k, _ in seen[1])


def test_an_unknown_brand_is_refused() -> None:
    with pytest.raises(ValueError):
        service.new_ads("nobody")
    assert tagging.MAX_BATCH == 50  # the page's "Tag N new" button asks for at most this many

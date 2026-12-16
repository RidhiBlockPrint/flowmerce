"""The Ads sync's picture step for Ads > Checks (team feedback, 12 Dec 2026, point 7): which ads'
pictures are read, what one read saves, Meta's image and video sizes, and that a problem never
fails the sync. No network, no database: Meta and the database are fakes."""

from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from flowmerce.modules.ads import data, sync
from flowmerce.modules.ads.meta import MetaClient, MetaError, media_of, video_size
from flowmerce.modules.shipping.supabase import SupabaseError

TODAY = date(2026, 12, 12)


def ad(ad_id: str, status: str = "ACTIVE", days_ago: int = 3, spent: float = 0) -> dict[str, Any]:
    made = (TODAY - timedelta(days=days_ago)).isoformat()
    return {
        "id": ad_id,
        "status": status,
        "created_time": f"{made}T10:00:00+0000",
        "lt_spend": spent,
    }


class FakeMeta:
    """Meta's answers: each ad's creative, and image and video sizes; every request is noted."""

    def __init__(self, creatives: dict[str, dict[str, Any]]) -> None:
        self.creatives = creatives
        self.asked: list[tuple[str, Any]] = []

    def ads(self, ids: list[str]) -> list[dict[str, Any]]:
        self.asked.append(("ads", list(ids)))
        return [{"id": i, "creative": self.creatives.get(i)} for i in ids]

    def image_sizes(self, hashes: list[str]) -> dict[str, tuple[int, int]]:
        self.asked.append(("images", list(hashes)))
        return {h: (1080, 1080) for h in hashes}

    def video_sizes(self, ids: set[str]) -> dict[str, tuple[int, int]]:
        self.asked.append(("videos", sorted(ids)))
        return {v: (1080, 1920) for v in ids}


IMAGE_AD = {"object_story_spec": {"link_data": {"image_hash": "h1", "link": "https://x"}}}
VIDEO_AD = {
    "video_id": "v1",
    "object_story_spec": {"video_data": {"video_id": "v1", "image_hash": "cover"}},
}


# ------------------------------------------------------------------ which ads are read
def test_live_and_planned_ads_not_read_yet_are_read_newest_first() -> None:
    ads = [
        ad("old_live", days_ago=90),
        ad("planned", "PAUSED", days_ago=2),
        ad("known", days_ago=1),
        ad("stopped", "PAUSED", spent=40),
        ad("abandoned", "PAUSED", days_ago=30),
        ad("archived", "ARCHIVED"),
    ]
    known = {"known": [{"kind": "none", "media_key": ""}]}
    assert sync.ads_to_size(ads, known, TODAY) == ["planned", "old_live"]


# ------------------------------------------------------------------ what one read saves
def test_each_picture_is_saved_with_its_size() -> None:
    meta = FakeMeta({"a1": IMAGE_AD, "a2": VIDEO_AD})
    rows = sync.media_rows(meta.ads(["a1", "a2"]), {}, meta)  # type: ignore[arg-type]
    assert rows == [
        {"ad_id": "a1", "media_key": "h1", "kind": "image", "width": 1080, "height": 1080},
        {"ad_id": "a2", "media_key": "v1", "kind": "video", "width": 1080, "height": 1920},
    ]


def test_sizes_already_saved_for_another_ad_are_not_asked_again() -> None:
    meta = FakeMeta({"a2": IMAGE_AD})
    known = {"a1": [{"kind": "image", "media_key": "h1", "width": 800, "height": 1000}]}
    rows = sync.media_rows(meta.ads(["a2"]), known, meta)  # type: ignore[arg-type]
    assert rows[0]["width"] == 800
    assert ("images", ["h1"]) not in meta.asked


def test_an_ad_shown_from_a_post_is_saved_once_as_none() -> None:
    meta = FakeMeta({"a1": {"effective_object_story_id": "123_456"}})
    rows = sync.media_rows(meta.ads(["a1"]), {}, meta)  # type: ignore[arg-type]
    assert rows == [{"ad_id": "a1", "media_key": "", "kind": "none", "width": None, "height": None}]


def test_every_row_of_a_mixed_read_has_the_same_fields() -> None:
    # The database refuses a whole batch whose rows differ; on 16 Dec 2026 one ad shown from a post
    # stopped every picture of the account from being saved.
    meta = FakeMeta({"a1": IMAGE_AD, "a2": {"effective_object_story_id": "123_456"}})
    rows = sync.media_rows(meta.ads(["a1", "a2"]), {}, meta)  # type: ignore[arg-type]
    assert {r["kind"] for r in rows} == {"image", "none"}
    assert len({frozenset(r) for r in rows}) == 1


def test_a_picture_meta_gives_no_size_for_is_saved_without_one() -> None:
    meta = FakeMeta({"a1": IMAGE_AD})
    meta.image_sizes = lambda hashes: {}  # type: ignore[method-assign]
    rows = sync.media_rows(meta.ads(["a1"]), {}, meta)  # type: ignore[arg-type]
    assert (rows[0]["width"], rows[0]["height"]) == (None, None)


# ------------------------------------------------------------------ the step in the sync
@pytest.fixture
def saved(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    monkeypatch.setattr(data, "keeps_ad_media", lambda c=None: True)
    monkeypatch.setattr(data, "ad_media", lambda key, c=None: {})
    monkeypatch.setattr(
        data,
        "structure",
        lambda key, c=None, fresh=False: {"ads": [ad(f"a{i}") for i in range(150)]},
    )
    monkeypatch.setattr(
        data, "save_ad_media", lambda key, rows, c=None: out.extend(rows) or len(rows)
    )
    return out


def test_one_run_reads_at_most_100_ads(saved: list[dict[str, Any]]) -> None:
    meta = FakeMeta({})
    assert sync.ad_media("meta:ridhi", meta, TODAY, None) == sync.MEDIA_ADS_PER_RUN  # type: ignore[arg-type]
    assert len(meta.asked[0][1]) == 100


def test_meta_refusing_is_logged_and_never_fails_the_sync(
    saved: list[dict[str, Any]], caplog: pytest.LogCaptureFixture
) -> None:
    meta = FakeMeta({})

    def refused(ids: list[str]) -> list[dict[str, Any]]:
        raise MetaError("Meta refused access", 403)

    meta.ads = refused  # type: ignore[method-assign]
    assert sync.ad_media("meta:ridhi", meta, TODAY, None) == 0  # type: ignore[arg-type]
    assert "were not read" in caplog.text


def test_before_ads_media_sql_the_step_waits_quietly(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    def missing(key: str, c: Any = None) -> Any:
        raise SupabaseError("schema_missing", "no table")

    monkeypatch.setattr(data, "keeps_ad_media", lambda c=None: True)
    monkeypatch.setattr(data, "ad_media", missing)
    meta = FakeMeta({})
    assert sync.ad_media("meta:ridhi", meta, TODAY, None) == 0  # type: ignore[arg-type]
    assert meta.asked == [], "nothing is asked of Meta without a place to save it"
    assert "ads_media.sql" in caplog.text


def test_on_the_old_database_nothing_is_asked_of_meta(
    saved: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(data, "keeps_ad_media", lambda c=None: False)
    meta = FakeMeta({})
    assert sync.ad_media("meta:ridhi", meta, TODAY, None) == 0  # type: ignore[arg-type]
    assert meta.asked == []


# ------------------------------------------------------------------ reading Meta's answers
def test_every_picture_of_a_creative_is_found_once() -> None:
    creative = {
        "video_id": "v1",
        "object_story_spec": {
            "video_data": {"video_id": "v1", "image_hash": "cover"},
            "link_data": {"image_hash": "h1"},
        },
        "asset_feed_spec": {
            "images": [{"hash": "h2"}, {"hash": "h1"}],
            "videos": [{"video_id": "v2"}],
        },
    }
    assert media_of(creative) == [
        ("image", "h1"),
        ("image", "h2"),
        ("video", "v1"),
        ("video", "v2"),
    ]


def test_a_carousel_and_a_post_have_no_pictures_of_their_own() -> None:
    carousel = {"object_story_spec": {"link_data": {"child_attachments": [{"image_hash": "h9"}]}}}
    assert media_of(carousel) == [] and media_of(None) == []


def test_a_videos_size_is_its_largest_version() -> None:
    formats = [{"width": 130, "height": 231}, {"width": 720, "height": 1280}, {"filter": "x"}]
    assert video_size(formats) == (720, 1280)
    assert video_size([]) is None


def client(pages: list[dict[str, Any]]) -> MetaClient:
    """A MetaClient whose library holds these videos, newest first; requests are noted."""
    m = object.__new__(MetaClient)
    m.account = SimpleNamespace(account_id="act_1")  # type: ignore[assignment]
    m.seen = 0  # type: ignore[attr-defined]

    def rows(path: str, params: dict[str, Any]) -> Any:
        for v in pages:
            m.seen += 1  # type: ignore[attr-defined]
            yield v

    m.rows = rows  # type: ignore[method-assign]
    return m


def test_the_video_library_is_read_until_every_video_is_found() -> None:
    library = [{"id": f"v{i}", "format": [{"width": 1080, "height": 1920}]} for i in range(400)]
    m = client(library)
    assert m.video_sizes({"v0", "v2"}) == {"v0": (1080, 1920), "v2": (1080, 1920)}
    assert m.seen == 3  # type: ignore[attr-defined]


def test_the_video_library_is_read_five_pages_at_most() -> None:
    library = [{"id": f"v{i}", "format": [{"width": 1, "height": 1}]} for i in range(900)]
    m = client(library)
    assert m.video_sizes({"gone"}) == {}
    assert m.seen == 500  # type: ignore[attr-defined]


def test_image_sizes_are_asked_50_hashes_at_a_time() -> None:
    m = object.__new__(MetaClient)
    m.account = SimpleNamespace(account_id="act_1")  # type: ignore[assignment]
    asked: list[int] = []

    def get(path: str, params: dict[str, Any]) -> dict[str, Any]:
        hashes = json.loads(params["hashes"])
        asked.append(len(hashes))
        return {"data": [{"hash": h, "width": 1080, "height": 1350} for h in hashes]}

    m.get = get  # type: ignore[method-assign]
    got = m.image_sizes([f"h{i}" for i in range(120)])
    assert asked == [50, 50, 20] and got["h119"] == (1080, 1350)

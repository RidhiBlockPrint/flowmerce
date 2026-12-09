"""The light creative read (ADS_LIGHT_CREATIVES, owner 9 Dec 2026): on an hourly round only new and
changed ads have their creative read from Meta and the rest keep the saved one; the full round
still reads every creative."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from flowmerce.modules.ads import data, sync
from flowmerce.modules.ads.light_ads import ads_to_read, light_row

NOW = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)


def listed(ad_id: str, creative: str | None, status: str = "PAUSED") -> dict[str, Any]:
    return {
        "id": ad_id,
        "name": f"CR | {ad_id}",
        "campaign_id": "c1",
        "adset_id": "s1",
        "effective_status": status,
        "created_time": "2026-11-01T00:00:00+0000",
        "creative": {"id": creative} if creative else {},
    }


def saved(creative: str | None, post: str = "p1") -> dict[str, Any]:
    return {"creative_id": creative, "post_id": post}


# --- which ads are read --------------------------------------------------------------------------


def test_a_paused_unchanged_ad_is_not_read_again() -> None:
    assert ads_to_read([listed("a1", "cr1")], {"a1": saved("cr1")}) == []


def test_a_new_ad_is_read() -> None:
    assert ads_to_read([listed("a2", "cr2")], {}) == ["a2"]


def test_an_ad_on_a_new_creative_is_read() -> None:
    assert ads_to_read([listed("a1", "cr9")], {"a1": saved("cr1")}) == ["a1"]


def test_an_ad_saved_without_a_creative_id_is_read() -> None:
    # The old database keeps no creative id: every ad is read, as before the switch.
    assert ads_to_read([listed("a1", "cr1")], {"a1": saved(None)}) == ["a1"]


def test_an_ad_without_a_creative_matches_its_placeholder() -> None:
    assert ads_to_read([listed("a1", None)], {"a1": saved("ad:a1")}) == []


def test_an_empty_list_reads_nothing() -> None:
    assert ads_to_read([], {"a1": saved("cr1")}) == []


# --- what is saved for an ad that is not read ----------------------------------------------------


def test_a_light_row_keeps_the_saved_post_and_leaves_the_creative_out() -> None:
    row = light_row("meta:ridhi", listed("a1", "cr1", "ACTIVE"), saved("cr1", "post-7"), NOW)
    assert row["status"] == "ACTIVE" and row["ad_set_id"] == "s1" and row["creative_id"] == "cr1"
    assert row["post_id"] == "post-7"  # the database overwrites the post link with what is sent
    for kept in ("format", "thumbnail_url", "video_id", "primary_text", "headline", "link_url"):
        assert kept not in row  # left out, so the database keeps the saved value


# --- the sync step ------------------------------------------------------------------------------


class FakeMeta:
    def __init__(self, ads: list[dict[str, Any]]) -> None:
        self.listed = ads
        self.full_reads: list[list[str] | None] = []

    def ad_list(self) -> list[dict[str, Any]]:
        return self.listed

    def ads(self, ids: list[str] | None = None) -> list[dict[str, Any]]:
        self.full_reads.append(ids)
        wanted = [a for a in self.listed if ids is None or a["id"] in ids]
        return [{**a, "creative": {**a["creative"], "thumbnail_url": "pic"}} for a in wanted]


@pytest.fixture
def saves(monkeypatch: pytest.MonkeyPatch) -> list[list[dict[str, Any]]]:
    out: list[list[dict[str, Any]]] = []
    stored = {"ads": [{"id": "a1", **saved("cr1")}, {"id": "a2", **saved("cr2", "p2")}]}
    monkeypatch.setattr(data, "structure", lambda key, c=None, fresh=False: stored)
    monkeypatch.setattr(data, "save_ads", lambda rows, c=None: out.append(rows))
    return out


def test_with_the_switch_on_only_new_and_changed_ads_are_read(
    monkeypatch: pytest.MonkeyPatch, saves: list[list[dict[str, Any]]]
) -> None:
    monkeypatch.setenv("ADS_LIGHT_CREATIVES", "on")
    meta = FakeMeta([listed("a1", "cr1"), listed("a2", "cr9"), listed("a3", "cr3")])
    sync.save_ads("meta:ridhi", meta, None, False, NOW)  # type: ignore[arg-type]
    assert meta.full_reads == [["a2", "a3"]]
    read, light = saves
    assert [r["id"] for r in read] == ["a2", "a3"] and read[0]["thumbnail_url"] == "pic"
    assert [r["id"] for r in light] == ["a1"] and "thumbnail_url" not in light[0]


def test_with_the_switch_on_nothing_changed_reads_no_creative(
    monkeypatch: pytest.MonkeyPatch, saves: list[list[dict[str, Any]]]
) -> None:
    monkeypatch.setenv("ADS_LIGHT_CREATIVES", "on")
    meta = FakeMeta([listed("a1", "cr1"), listed("a2", "cr2")])
    sync.save_ads("meta:ridhi", meta, None, False, NOW)  # type: ignore[arg-type]
    assert meta.full_reads == []
    assert [[r["id"] for r in rows] for rows in saves] == [[], ["a1", "a2"]]


def test_an_ad_meta_leaves_out_of_the_creative_read_keeps_its_saved_creative(
    monkeypatch: pytest.MonkeyPatch, saves: list[list[dict[str, Any]]]
) -> None:
    monkeypatch.setenv("ADS_LIGHT_CREATIVES", "on")
    meta = FakeMeta([listed("a1", "cr1"), listed("a2", "cr9"), listed("a3", "cr3")])
    meta.ads = lambda ids=None: []  # type: ignore[method-assign]  # deleted between the two reads
    sync.save_ads("meta:ridhi", meta, None, False, NOW)  # type: ignore[arg-type]
    # a2 is saved: a cheap row keeps its saved creative; a3 is new: picked up next round.
    assert [[r["id"] for r in rows] for rows in saves] == [[], ["a1", "a2"]]


def test_with_no_saved_creative_ids_every_creative_is_read_as_before(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The old database keeps no creative ids: one full read, no extra ad list, no reads by id.
    monkeypatch.setenv("ADS_LIGHT_CREATIVES", "on")
    stored = {"ads": [{"id": "a1", "creative_id": None, "post_id": "p1"}]}
    monkeypatch.setattr(data, "structure", lambda key, c=None, fresh=False: stored)
    monkeypatch.setattr(data, "save_ads", lambda rows, c=None: None)
    meta = FakeMeta([listed("a1", "cr1")])
    meta.ad_list = lambda: pytest.fail("the ad list is not needed")  # type: ignore[method-assign]
    sync.save_ads("meta:ridhi", meta, None, False, NOW)  # type: ignore[arg-type]
    assert meta.full_reads == [None]


def test_the_full_round_reads_every_creative_so_picture_links_stay_fresh(
    monkeypatch: pytest.MonkeyPatch, saves: list[list[dict[str, Any]]]
) -> None:
    # Meta's picture links expire 1.3-4.5 days after reading (9 Dec 2026), paused ads included.
    monkeypatch.setenv("ADS_LIGHT_CREATIVES", "on")
    meta = FakeMeta([listed("a1", "cr1"), listed("a2", "cr2")])
    meta.ad_list = lambda: pytest.fail("the ad list is not needed")  # type: ignore[method-assign]
    sync.save_ads("meta:ridhi", meta, None, True, NOW)  # type: ignore[arg-type]
    assert meta.full_reads == [None]
    assert [[r["id"] for r in rows] for rows in saves] == [["a1", "a2"]]


def test_with_the_switch_off_every_creative_is_read_as_before(
    monkeypatch: pytest.MonkeyPatch, saves: list[list[dict[str, Any]]]
) -> None:
    monkeypatch.delenv("ADS_LIGHT_CREATIVES", raising=False)
    meta = FakeMeta([listed("a1", "cr1"), listed("a2", "cr2")])
    sync.save_ads("meta:ridhi", meta, None, False, NOW)  # type: ignore[arg-type]
    assert meta.full_reads == [None]
    assert [[r["id"] for r in rows] for rows in saves] == [["a1", "a2"]]

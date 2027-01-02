"""What became of each saved idea: linking ads, the stage, the result and what the weekly agent
reads. No network: database reads are stand-ins; links are kept in a temporary SQLite file."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest
from tests.fixtures.seo import local_client

from flowmerce.modules.ads import config as ads_config
from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.creative import (
    agent,
    agent_facts,
    patterns,
    products,
    service,
    tagging,
    tracking,
)
from flowmerce.modules.seo.db import run

RULE = {"min_spend": 100.0, "min_impressions": 100.0, "target_roas": 2.0, "breakeven_roas": 1.0}
IDEAS = [
    {"id": 2, "title": "Round tablecloth for guests", "hook": "Set the table", "created_at": "2026-12-01T05:00:00Z"},  # noqa: E501
    {"id": 1, "title": "Quilt gift", "hook": "Wrap them", "created_at": "2026-11-20T05:00:00Z"},
]
ADS: dict[str, dict[str, Any]] = {
    "11": {"id": "11", "name": "CR420 | Round Tablecloth", "created_time": "2026-12-03T00:00:00Z"},
    "12": {"id": "12", "name": "CR421 | Quilt reel", "created_time": "2026-12-03T01:00:00Z"},
    "13": {"id": "13", "name": "CR300 | Round Tablecloth", "created_time": "2026-10-01T00:00:00Z"},
}


def day(ad_id: str, spend: float, value: float, purchases: int = 5) -> dict[str, Any]:
    return {
        "ad_id": ad_id,
        "day": "2026-12-04",
        "spend": spend,
        "impressions": 5000,
        "clicks": 50,
        "purchases": purchases,
        "purchase_value": value,
    }


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> Iterator[SimpleNamespace]:
    """A live store with two ideas (idea 1 has a brief) and three ads; `days` are the ad figures."""
    seen = SimpleNamespace(days=[])
    monkeypatch.setattr(tracking, "creative_config", lambda: SimpleNamespace(demo=False))
    monkeypatch.setattr(products, "require_live", lambda what: None)
    monkeypatch.setattr(
        service, "concepts", lambda b: {"brand": b, "source": "live", "concepts": IDEAS, "note": ""}
    )

    def row(brand: str, cid: Any) -> dict[str, Any]:
        found = [c for c in IDEAS if str(c["id"]) == str(cid)]
        if not found:
            raise products.NotFoundError("No saved concept.")
        return found[0]

    monkeypatch.setattr(service, "concept_row", row)
    monkeypatch.setattr(service, "judging_rule", lambda brand: dict(RULE))
    monkeypatch.setattr(tracking, "_briefed", lambda ids: {"1"})
    monkeypatch.setattr(
        tagging,
        "store_ads",
        lambda brand, since=None, ad_ids=None: {
            i: a for i, a in ADS.items() if ad_ids is None or i in ad_ids
        },
    )
    monkeypatch.setattr(
        tracking,
        "_figures",
        lambda brand, ids: [
            *({**ADS[i], "ad_id": i, "ad_name": ADS[i]["name"]} for i in ids),
            *(d for d in seen.days if d["ad_id"] in ids),
        ],
    )
    monkeypatch.setattr(ads_data, "account", lambda key: {"currency": "INR"})
    ads_data.forget()
    run("DELETE FROM app_settings WHERE key LIKE 'creative_tracking:%'")
    yield seen
    run("DELETE FROM app_settings WHERE key LIKE 'creative_tracking:%'")
    ads_data.forget()


def idea(cid: int, seen: dict[str, Any] | None = None) -> dict[str, Any]:
    rows = (seen or tracking.overview("ridhi"))["concepts"]
    return next(c for c in rows if c["id"] == cid)


def test_an_idea_goes_from_brief_to_ad_to_result(live: SimpleNamespace) -> None:
    assert (idea(2)["stage"], idea(1)["stage"]) == ("to_brief", "to_make")
    out = tracking.link("ridhi", "1", ["12"], "me")
    assert out["currency"] == "INR" and idea(1, out)["stage"] == "live"  # nothing delivered yet
    assert idea(1, out)["result"]["verdict"] == "insufficient_data"
    live.days = [day("12", 60, 200)]
    assert idea(1)["stage"] == "live"
    live.days.append(day("12", 60, 200))
    made = idea(1)
    assert made["stage"] == "result" and made["result"]["verdict"] == "winner"
    assert made["result"]["spend"] == 120 and made["result"]["purchases"] == 10
    assert made["ads"][0]["name"] == "CR421 | Quilt reel"


def test_an_ideas_ads_are_judged_together(live: SimpleNamespace) -> None:
    live.days = [day("11", 90, 100), day("13", 90, 20)]
    out = tracking.link("ridhi", "2", ["11", "13"], "me")
    assert idea(2, out)["result"]["verdict"] == "loser"  # neither has enough spend alone
    out = tracking.unlink("ridhi", "2", "13")
    assert [a["adId"] for a in idea(2, out)["ads"]] == ["11"]
    assert idea(2, out)["stage"] == "live"
    assert idea(2, tracking.unlink("ridhi", "2", "11"))["stage"] == "to_brief"


def test_an_ad_belongs_to_one_idea_and_must_be_the_stores(live: SimpleNamespace) -> None:
    tracking.link("ridhi", "1", ["12"], "me")
    tracking.link("ridhi", "1", ["12"], "me")
    assert len(idea(1)["ads"]) == 1
    with pytest.raises(service.InputError, match="another idea"):
        tracking.link("ridhi", "2", ["12"], "me")
    with pytest.raises(products.NotFoundError):
        tracking.link("ridhi", "2", ["99"], "me")
    with pytest.raises(products.NotFoundError):
        tracking.link("ridhi", "77", ["11"], "me")
    for bad in (None, [], "11", ["1,2"], ["x"], [str(n) for n in range(21)]):
        with pytest.raises(service.InputError):
            tracking.link("ridhi", "2", bad, "me")


def test_an_idea_can_be_dropped_and_brought_back(live: SimpleNamespace) -> None:
    assert idea(1, tracking.drop("ridhi", "1", True, "me"))["stage"] == "dropped"
    assert idea(1, tracking.drop("ridhi", "1", False, "me"))["stage"] == "to_make"


def test_a_weak_result_on_a_marketplace_is_unclear() -> None:
    def seen(verdict_value: float) -> str:
        sums = {"spend": 200.0, "impressions": 5000.0, "value": verdict_value, "purchases": 10.0}
        ads = {"1": {"linkUrl": "https://amzn.to/x", "sums": sums, "rates": {}, "tags": {}}}
        return str(tracking.judge([{"id": "1"}], ads, RULE)["result"]["verdict"])

    assert (seen(50), seen(900)) == ("unclear", "winner")


def test_a_deleted_ad_keeps_the_name_it_was_linked_with() -> None:
    out = tracking.judge([{"id": "5", "name": "Old ad"}], {}, RULE)
    assert out["ads"][0]["name"] == "Old ad" and out["result"]["verdict"] == "insufficient_data"


def test_the_ads_made_after_the_idea_and_most_like_it_come_first(live: SimpleNamespace) -> None:
    out = tracking.choices("ridhi", "2")
    assert [a["adId"] for a in out["ads"]] == ["11", "12", "13"]  # 13 is alike but older
    assert [a["after"] for a in out["ads"]] == [True, True, False]
    assert [a["adId"] for a in tracking.choices("ridhi", "2", "cr300 round")["ads"]] == ["13"]
    tracking.link("ridhi", "1", ["12"], "me")
    assert "12" not in [a["adId"] for a in tracking.choices("ridhi", "2")["ads"]]


def test_the_weekly_agent_reads_how_its_ideas_did(live: SimpleNamespace) -> None:
    live.days = [day("12", 200, 900, purchases=10)]
    tracking.link("ridhi", "1", ["12"], "me")
    tracking.drop("ridhi", "2", True, "me")
    titles, results = agent._ideas("ridhi", [])
    assert titles == [
        "Round tablecloth for guests (dropped by the team)",
        "Quilt gift (has a result)",
    ]
    assert len(results) == 1 and "won: spend 200 INR, ROAS 4.5, 10 purchases" in results[0]
    patterns = {"ads": [{"adId": "1", "verdict": "average", "name": "A", "sums": {}, "rates": {}}]}
    built = agent_facts.build(patterns, {}, [], [], [], date(2026, 12, 4), results)
    assert results[0] in [f["text"] for f in built]


def test_a_plan_is_written_without_results_when_they_cannot_be_read(
    live: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(brand: str) -> dict[str, Any]:
        raise RuntimeError("down")

    monkeypatch.setattr(tracking, "overview", broken)
    notes: list[str] = []
    titles, results = agent._ideas("ridhi", notes)
    assert titles[1] == "Quilt gift" and not results and len(notes) == 1


@pytest.mark.parametrize("new_db", [True, False])
def test_the_figures_come_from_either_database(
    monkeypatch: pytest.MonkeyPatch, new_db: bool
) -> None:
    asked: list[tuple[str, dict[str, str]]] = []

    def read(_c: Any, table: str, params: list[tuple[str, str]], order: str = "") -> list[Any]:
        asked.append((table, dict(params)))
        row = {"day": "2026-12-04", "spend": 5, "impressions": 9}
        if new_db:
            return [{**row, "entity_id": "uuid-11", "purchase_value": 20, "video_p25": 3}]
        return [{**row, "ad_id": "11", "value": 20, "p25": 3}]

    monkeypatch.setattr(ads_config, "ads_client", lambda: object())
    monkeypatch.setattr(tracking, "is_new_db", lambda c: new_db)
    monkeypatch.setattr(ads_data, "store_of", lambda b, c: {"id": "store"})
    monkeypatch.setattr(ads_data, "read_all", read)
    monkeypatch.setattr(service, "select_all", read)
    video = {**ADS["11"], "key": "uuid-11", "format": "video"}
    monkeypatch.setattr(tagging, "store_ads", lambda b, ad_ids=None: {"11": video})
    rows = tracking._ad_rows("ridhi", ["11"])
    assert [r["ad_id"] for r in rows] == ["11", "11"] and rows[1]["purchase_value"] == 20
    [ad] = patterns.ad_performance(rows, {}, {}, [], RULE)
    assert ad["rates"]["hookRate"] == 33.3, "3 of 9 watched a quarter of the video"
    table, params = asked[0]
    if new_db:
        assert table == "ads_daily" and params["entity_id"] == "in.(uuid-11)"
        assert params["level"] == "eq.ad" and params["store_id"] == "eq.store"
    else:
        assert table == "daily" and params["ad_id"] == "in.(11)"


def test_the_routes(live: SimpleNamespace) -> None:
    from flowmerce.modules.seo.app import create_app

    client = local_client(create_app())
    head = {"X-Requested-With": "blog-ops"}
    url = "/api/creative/concepts/1/tracking?brand=ridhi"
    listed = client.get("/api/creative/concepts/1/ads?brand=ridhi&q=cr421").json()
    assert [a["adId"] for a in listed["ads"]] == ["12"]
    linked = client.patch(url, json={"link": ["12"]}, headers=head).json()
    assert idea(1, linked)["stage"] == "live"
    assert idea(1, client.get("/api/creative/concepts?brand=ridhi").json())["stage"] == "live"
    back = client.patch(url, json={"unlink": "12"}, headers=head).json()
    assert idea(1, back)["stage"] == "to_make"
    assert client.patch(url, json={"dropped": True}, headers=head).status_code == 200
    assert client.patch(url, json={}, headers=head).status_code == 400
    assert client.patch(url, json={"link": 5}, headers=head).status_code == 400

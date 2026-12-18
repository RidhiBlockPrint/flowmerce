"""The Diagnosis page's answer (service.diagnosis) and its routes, on the in-memory fake of the Ads
data (test_sync_service.FakeData). The rules themselves are tested in test_diagnosis.py."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from tests.fixtures.seo import local_client
from tests.unit.ads.test_sync_service import CSRF, TODAY, FakeData, iso

from flowmerce.modules.ads import data, service


def leaky(fake: FakeData) -> Any:
    """The fake's ad windows, with ad a1 losing most of its adds to cart in the chosen days."""

    def windows(*args: Any, **kw: Any) -> list[dict[str, Any]]:
        rows = fake.ad_windows(*args, **kw)
        for r in rows:
            if r["ad_id"] == "a1" and r["w"] == "cur":
                r["atc"] = int(r["lpv"] * 0.03)  # 3% of page views against ~14% before
                r["ic"], r["purchases"], r["value"] = 0, 4, 400
        return rows

    return windows


def test_default_window_ends_three_days_ago_with_a_28_day_baseline(fake: FakeData) -> None:
    d = service.diagnosis("ridhi")
    end = TODAY - timedelta(days=3)
    assert d["to"] == iso(end) and d["from"] == iso(end - timedelta(days=6)) and d["days"] == 7
    assert d["baseline"] == {
        "from": iso(end - timedelta(days=6 + 28)),
        "to": iso(end - timedelta(days=7)),
        "days": 28,
    }
    assert [t["key"] for t in d["health"]][0] == "cpm" and len(d["health"]) == 8
    assert any("3 days before today" in n for n in d["notes"])
    # The fake account's days are the same every day: nothing is wrong with the account itself.
    assert not [f for f in d["findings"] if f["entity"]["level"] == "account"]
    assert d["why"]["split"] is False  # ROAS did not move


def test_14_and_28_settled_days(fake: FakeData) -> None:
    d = service.diagnosis("ridhi", days=28)
    assert d["days"] == 28 and d["to"] == iso(TODAY - timedelta(days=3))
    with pytest.raises(service.InputError):
        service.diagnosis("ridhi", days=5)


def test_a_chosen_end_day_is_kept(fake: FakeData) -> None:
    to = iso(TODAY - timedelta(days=1))
    d = service.diagnosis("ridhi", iso(TODAY - timedelta(days=1)), to)
    assert d["to"] == to and d["days"] == 1
    assert any("still filling" in n for n in d["notes"])


def test_a_landing_page_leak_is_found_ranked_and_explained(
    fake: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(data, "ad_windows", leaky(fake))
    d = service.diagnosis("ridhi")
    e1 = next(f for f in d["findings"] if f["code"] == "E1" and f["entity"]["id"] == "a1")
    assert e1["id"] == "dx:E1:a1" and e1["status"] == "open" and e1["severity"] == "act"
    assert e1["owner"] == "Website" and e1["actions"] and e1["money_at_stake"] > 100
    assert e1["where"]["campaign"] == "CBO | Sales | Quilt | #4"
    assert e1["where"]["format"] == "video" and e1["where"]["product_line"] == "quilt"
    # the same leak shows on its campaign too
    assert any(f["code"] == "E1" and f["entity"]["level"] == "campaign" for f in d["findings"])
    assert d["counts"]["act"] >= 2 and d["top_money"] >= e1["money_at_stake"]
    # ads are judged on outbound clicks: no click-to-page-view finding below the account
    assert not [f for f in d["findings"] if f["code"] in ("D1", "A3")]


def test_findings_are_marked_and_reopened(fake: FakeData, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(data, "ad_windows", leaky(fake))
    out = service.mark_diagnosis("ridhi", "dx:E1:a1", "done", "owner@example.com")
    assert out["status"] == "done" and fake.marks == {"dx:E1:a1": "done"}
    assert fake.history[0]["grp"] == "diagnosis"
    assert fake.history[0]["title"].startswith("Landing page does not persuade: ")
    d = service.diagnosis("ridhi")
    assert next(f for f in d["findings"] if f["id"] == "dx:E1:a1")["status"] == "done"
    service.mark_diagnosis("ridhi", "dx:E1:a1", "open", "owner@example.com")
    assert fake.marks == {}
    with pytest.raises(LookupError):
        service.mark_diagnosis("ridhi", "dx:E1:nope", "done", "x")
    with pytest.raises(service.InputError):
        service.mark_diagnosis("ridhi", "dx:E1:a1", "maybe", "x")


def test_routes(app: Any, fake: FakeData, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(data, "ad_windows", leaky(fake))
    c = local_client(app)
    r = c.get("/api/ads/diagnosis?brand=ridhi")
    assert r.status_code == 200 and r.json()["findings"]
    assert c.get("/api/ads/diagnosis?brand=ridhi&days=14").json()["days"] == 14
    assert c.get("/api/ads/diagnosis?brand=ridhi&days=3").status_code == 400
    r = c.patch("/api/ads/diagnosis/dx:E1:a1?brand=ridhi", json={"status": "skipped"}, headers=CSRF)
    assert r.status_code == 200 and fake.marks == {"dx:E1:a1": "skipped"}
    r = c.patch("/api/ads/diagnosis/dx:E1:zz?brand=ridhi", json={"status": "done"}, headers=CSRF)
    assert r.status_code == 404
    assert c.get("/api/ads/diagnosis?brand=nope").status_code == 400


# --- findings resting on purchases Meta is still filling are early (owner, 18 Dec 2026) --------
def checkouts_lost(fake: FakeData) -> Any:
    """Ad a1 starts 300 checkouts in every window but finishes almost none in the chosen days."""

    def windows(*args: Any, **kw: Any) -> list[dict[str, Any]]:
        rows = fake.ad_windows(*args, **kw)
        for r in rows:
            if r["ad_id"] == "a1":
                r["atc"], r["ic"] = max(r["atc"], 400), 300
            if r["ad_id"] == "a1" and r["w"] == "cur":
                r["purchases"], r["value"] = 1, 100
        return rows

    return windows


def test_a_checkout_finding_on_days_meta_is_still_filling_is_early(
    fake: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(data, "ad_windows", checkouts_lost(fake))
    found = [f for f in service.diagnosis("ridhi")["findings"] if f["step"] == "checkout"]
    assert found and all(f["early"] is True for f in found)


def test_a_page_finding_is_never_early(fake: FakeData, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(data, "ad_windows", leaky(fake))
    e1 = next(f for f in service.diagnosis("ridhi")["findings"] if f["code"] == "E1")
    assert e1["early"] is False

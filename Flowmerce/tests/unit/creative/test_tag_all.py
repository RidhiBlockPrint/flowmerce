"""Tag all: the background job tags every item in batches, stops cleanly at today's Claude limit,
and does not loop on items Claude cannot tag. No network: fake Supabase and stub Claude."""

from __future__ import annotations

from typing import Any

import pytest
from tests.unit.creative.test_tags_patterns import FakeCreative, StubClaude, live  # noqa: F401

from flowmerce.modules.creative import tagging
from flowmerce.modules.seo.integrations import claude
from flowmerce.modules.seo.services import ai_budget
from flowmerce.modules.seo.util import HttpError


def _products(live: FakeCreative, n: int) -> None:  # noqa: F811
    live.tables["product"] = [
        {
            "store": "RBP",
            "handle": f"p{i:03d}",
            "title": f"Product {i}",
            "active": True,
            "confirmed": False,
        }
        for i in range(n)
    ]


def _run(brand: str, kind: str) -> dict[str, Any]:
    """Run the job in this thread (the real one starts a thread) and return its final state."""
    tagging._jobs[tagging._job_key(brand, kind)] = {
        "status": "running",
        "tagged": 0,
        "failed": 0,
        "left": None,
        "lastError": None,
        "message": None,
    }
    tagging._run_all(brand, kind, "tester")
    return tagging.jobs(brand)[kind]


def test_tag_all_tags_every_product_in_batches(
    live: FakeCreative,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _products(live, 45)
    stub = StubClaude()
    monkeypatch.setattr(tagging, "_ask", stub)
    job = _run("ridhi", "products")
    assert job["status"] == "done" and job["tagged"] == 45 and job["left"] == 0
    assert len(stub.calls) == 45
    assert all(p.get("source") == "ai" for p in live.tables["product"])


def test_tag_all_stops_cleanly_at_the_daily_limit(
    live: FakeCreative,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _products(live, 45)
    stub = StubClaude()

    def limited(
        prompt: str, image_url: str | None, schema: dict[str, Any], brand: str, *_: str
    ) -> Any:
        if len(stub.calls) >= 25:
            raise HttpError(429, "Today's Claude limit is used up.", "daily_limit")
        return stub(prompt, image_url, schema, brand)

    monkeypatch.setattr(tagging, "_ask", limited)
    job = _run("ridhi", "products")
    assert job["status"] == "stopped" and "limit" in job["message"]
    tagged = sum(1 for p in live.tables["product"] if p.get("source") == "ai")
    assert 20 <= tagged <= 25  # the first batch was saved; the rest wait for tomorrow


def test_tag_all_does_not_loop_on_items_claude_cannot_tag(
    live: FakeCreative,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _products(live, 5)
    stub = StubClaude()

    def picky(
        prompt: str, image_url: str | None, schema: dict[str, Any], brand: str, *_: str
    ) -> Any:
        if "Product 2" in prompt:
            raise claude.ClaudeError("Claude declined this request (refusal).", "refusal")
        return stub(prompt, image_url, schema, brand)

    monkeypatch.setattr(tagging, "_ask", picky)
    job = _run("ridhi", "products")
    assert job["status"] == "done" and job["tagged"] == 4 and job["failed"] == 1
    assert "refusal" in (job["lastError"] or "")


def test_start_all_refuses_unknown_kinds_and_checks_the_limit_first(
    live: FakeCreative,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(claude, "configured", lambda: True)
    with pytest.raises(ValueError):
        tagging.start_all("ridhi", "concepts", "tester")

    def no_budget(kind: str) -> None:
        raise HttpError(429, "Today's Claude limit is used up.", "daily_limit")

    monkeypatch.setattr(ai_budget, "check", no_budget)
    with pytest.raises(HttpError):
        tagging.start_all("ridhi", "products", "tester")
    assert tagging.jobs("ridhi")["products"].get("status") != "running"


def test_tag_all_never_resends_an_item_whose_save_did_not_stick(
    live: FakeCreative,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _products(live, 30)
    for p in live.tables["product"]:
        p["confirmed"] = None  # the update filter (confirmed = false) then matches nothing
    stub = StubClaude()
    monkeypatch.setattr(tagging, "_ask", stub)
    job = _run("ridhi", "products")
    assert job["status"] == "done" and len(stub.calls) == 30  # each product asked once, no loop

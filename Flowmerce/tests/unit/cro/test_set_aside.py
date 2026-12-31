"""Action plan: Fixed, Ignore with a reason and note, and the History (modules/cro/set_aside.py;
owner, 31 Dec 2026). No network: Supabase's statuses are a dictionary."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import ai_advice, data, service, set_aside
from flowmerce.modules.cro import api as cro_api
from flowmerce.modules.seo.db import run
from flowmerce.modules.shipping.supabase import SupabaseError

NY = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 31, 15, tzinfo=UTC)
TODAY = date(2026, 12, 31)
KEY = "landing_fix:/collections/quilts"


@pytest.fixture
def saved(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, dict[str, Any]]]:
    """The team's statuses, kept in a dictionary in place of Supabase."""
    statuses: dict[str, dict[str, Any]] = {}

    def put(store: str, key: str, status: str, by: str) -> None:
        data.forget_reads(store)  # as the real save does
        statuses[key] = {"status": status, "updated_at": NOW.isoformat()}

    run("DELETE FROM app_settings WHERE key LIKE 'cro_%'")
    data.forget_reads()
    monkeypatch.setattr(service, "_ctx", lambda b: ({"ridhi": "RBP", "cpc": "CPC"}[b], NY, NOW))
    monkeypatch.setattr(data, "set_rec_status", put)
    monkeypatch.setattr(data, "rec_statuses", lambda store: dict(statuses))
    monkeypatch.setattr(set_aside, "now", lambda: "2026-12-31T15:00:00.000Z")
    yield statuses
    run("DELETE FROM app_settings WHERE key LIKE 'cro_%'")
    data.forget_reads()


def ignore(key: str = KEY, brand: str = "ridhi", **extra: Any) -> dict[str, Any]:
    body = {"key": key, "status": "ignored", "title": "Fix quilts", "reason": "not_our_brand"}
    return service.set_rec_status(brand, {**body, **extra}, "asha@example.test")


def shown(brand: str = "ridhi") -> list[str]:
    return [r["key"] for r in service.action_history(brand)["rows"]]


def test_an_ignored_card_goes_to_history_with_its_reason_and_note(saved: dict[str, Any]) -> None:
    out = ignore(note="  We never sell quilts on social  ")
    assert saved[KEY]["status"] == "ignored"
    row = service.action_history("ridhi")["rows"][0]
    assert row == out["history"]
    assert row == {
        "key": KEY,
        "title": "Fix quilts",
        "status": "ignored",
        "reason": "Not right for our brand",
        "note": "We never sell quilts on social",
        "by": "asha@example.test",
        "on": "2026-12-31",
        "back_on": None,
    }
    assert shown("cpc") == []  # each store has its own


def test_open_again_takes_it_out_and_saving_twice_keeps_one_line(saved: dict[str, Any]) -> None:
    ignore()
    ignore()
    assert shown() == [KEY]
    out = service.set_rec_status("ridhi", {"key": KEY, "status": "open"}, "me")
    assert out["history"] is None and shown() == [] and set_aside.rows("RBP") == []


@pytest.mark.parametrize(
    "body",
    [
        {"reason": "because"},
        {"reason": "other"},
        {"reason": "other", "note": "   "},
        {"note": "x" * 501},
        {"key": "no_orders"},
        {"key": "payments_failed"},
    ],
)
def test_what_cannot_be_saved_changes_nothing(saved: dict[str, Any], body: dict[str, Any]) -> None:
    with pytest.raises(service.InputError):
        ignore(**body)
    assert saved == {} and set_aside.rows("RBP") == []


def test_the_longest_note_and_other_with_a_note_are_saved(saved: dict[str, Any]) -> None:
    assert ignore(reason="other", note="x" * 500)["history"]["note"] == "x" * 500


def test_a_status_that_is_not_saved_leaves_no_history(
    saved: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(*_: Any) -> None:
        raise SupabaseError("unreachable", "no answer")

    monkeypatch.setattr(data, "set_rec_status", down)
    with pytest.raises(SupabaseError):
        ignore()
    assert set_aside.rows("RBP") == []


def test_not_now_comes_back_after_thirty_days(saved: dict[str, Any]) -> None:
    assert ignore(reason="not_now")["history"]["back_on"] == "2027-01-30"
    kept = set_aside.rows("RBP")
    for day, status in ((date(2027, 1, 29), "ignored"), (date(2027, 1, 30), "open")):
        assert set_aside.with_returned(saved, kept, day)[KEY]["status"] == status
        assert len(set_aside.history(kept, saved, NY, day)) == (status == "ignored")
        assert len(set_aside.for_claude(kept, day)) == (status == "ignored")
    assert saved[KEY]["status"] == "ignored"  # the shared statuses are not changed
    ignore()  # any other reason: it stays hidden
    late = date(2030, 1, 1)
    assert set_aside.with_returned(saved, set_aside.rows("RBP"), late)[KEY]["status"] == "ignored"


def test_history_leaves_out_a_card_given_another_status(saved: dict[str, Any]) -> None:
    ignore()
    saved[KEY]["status"] = "in_progress"
    data.forget_reads()
    assert shown() == []


def test_history_shows_every_line_when_the_statuses_cannot_be_read(
    saved: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(store: str) -> Any:
        raise SupabaseError("unreachable", "no answer")

    ignore()
    monkeypatch.setattr(data, "rec_statuses", down)
    assert shown() == [KEY]


def test_a_finished_team_task_is_in_history_and_doing_takes_it_out(saved: dict[str, Any]) -> None:
    assert service._card_status("RBP", KEY, "done", "me", "Fix quilts", TODAY) == []
    assert shown() == [KEY]
    assert service._card_status("RBP", KEY, "doing", "me", "Fix quilts", TODAY) == []
    assert shown() == []


def test_a_task_moved_to_doing_keeps_an_ignored_card_and_its_note(saved: dict[str, Any]) -> None:
    ignore(note="keep me")
    for status in ("todo", "doing"):
        assert service._card_status("RBP", KEY, status, "me", "Fix quilts", TODAY) == []
    assert service.action_history("ridhi")["rows"][0]["note"] == "keep me"
    assert saved[KEY]["status"] == "ignored"
    service._card_status("RBP", KEY, "done", "me", "Fix quilts", TODAY)
    assert service.action_history("ridhi")["rows"][0]["status"] == "done"


def test_a_history_line_that_fails_is_a_warning_not_a_lost_task(
    saved: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def locked(*_: Any, **__: Any) -> None:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(set_aside, "save", locked)
    (warning,) = service._card_status("RBP", KEY, "done", "me", "Fix quilts", TODAY)
    assert "Fix quilts" in warning and "History" in warning


def test_an_ignored_code_does_not_hide_another_code_later(saved: dict[str, Any]) -> None:
    ignore("old_codes", title="Stop the old codes A20 and B10")
    kept = set_aside.rows("RBP")

    def status(title: str) -> str:
        cards = [{"key": "old_codes", "title": title}, {"key": "x", "title": "y"}]
        return str(set_aside.with_new_problems(saved, kept, cards)["old_codes"]["status"])

    assert status("Stop the old codes A20 and B10") == "ignored"
    assert status("Stop the old codes B10 and A20") == "ignored"
    assert status("Stop the old code C30") == "open"
    assert saved["old_codes"]["status"] == "ignored"


# ------------------------------------------------------------------------------- Claude's actions
def plan(monkeypatch: pytest.MonkeyPatch, made: str) -> None:
    monkeypatch.setattr(ai_advice, "_store_today", lambda brand: TODAY.isoformat())
    ai_advice._save(
        "ridhi",
        {
            "status": "ready",
            "generated_at": made,
            "advice": {"summary": "s", "actions": [{"title": "Fix the cart"}, {"title": "B"}]},
        },
    )


def titles() -> list[str]:
    return [a["title"] for a in ai_advice.state("ridhi")["advice"]["actions"]]


def test_a_claude_action_is_kept_without_a_status_row(
    saved: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    plan(monkeypatch, "2026-12-30T10:00:00.000Z")
    key = ai_advice.state("ridhi")["advice"]["actions"][0]["key"]
    assert key.startswith("claude:") and key == set_aside.claude_key(" fix  THE cart")
    ignore(key, title="Fix the cart")
    assert titles() == ["B"] and saved == {} and shown() == [key]
    plan(monkeypatch, "2027-01-05T10:00:00.000Z")
    assert titles() == ["B"]  # still hidden in a newer plan
    service.set_rec_status("ridhi", {"key": key, "status": "open"}, "me")
    assert titles() == ["Fix the cart", "B"]


def test_a_fixed_claude_action_shows_again_only_when_a_newer_plan_finds_it(
    saved: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    plan(monkeypatch, "2026-12-30T10:00:00.000Z")
    body = {"key": set_aside.claude_key("Fix the cart"), "status": "done", "title": "Fix the cart"}
    service.set_rec_status("ridhi", body, "me")
    assert titles() == ["B"]
    fixed = ai_advice._set_aside("ridhi")["fixed_by_team"]
    assert fixed == [{"recommendation": "Fix the cart", "fixed_on": "2026-12-31"}]
    plan(monkeypatch, "2027-01-05T10:00:00.000Z")
    assert titles() == ["Fix the cart", "B"]


def test_claude_reads_what_was_ignored_and_why_but_not_who(
    saved: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ai_advice, "_store_today", lambda brand: TODAY.isoformat())
    ignore(note="No quilts on social")
    service.set_rec_status("ridhi", {"key": "x", "status": "done", "title": "Done one"}, "me")
    kept = ai_advice._set_aside("ridhi")
    assert kept["fixed_by_team"] == []  # not Claude's own: it already has a status
    assert kept["ignored_by_team"] == [
        {
            "recommendation": "Fix quilts",
            "reason": "Not right for our brand",
            "note": "No quilts on social",
        }
    ]
    prompt = ai_advice._prompt({}, "", kept)
    assert "No quilts on social" in prompt.split("<ignored_by_team>")[1].split("</ignored")[0]
    assert "asha" not in prompt
    assert "<ignored_by_team>" not in ai_advice._prompt({}, "", {"ignored_by_team": []})
    assert "Never suggest one of them again" in ai_advice.SYSTEM


def test_claude_s_run_sends_the_ignored_ones(
    saved: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []

    def ask(system: str, prompt: str, *_: Any, **__: Any) -> Any:
        sent.append(prompt)
        raise ai_advice.claude.ClaudeError("stop here")

    ignore(note="No quilts on social")
    monkeypatch.setattr(ai_advice, "_store_today", lambda brand: TODAY.isoformat())
    monkeypatch.setattr(ai_advice, "gather_facts", lambda brand: {})
    monkeypatch.setattr(ai_advice.claude, "_structured", ask)
    monkeypatch.setattr(ai_advice.ai_budget, "record", lambda *_: 0)
    ai_advice._work("ridhi", "me")
    assert "No quilts on social" in sent[0]


def test_the_history_route_needs_view_access(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []
    monkeypatch.setattr(cro_api, "require_perm", lambda request, perm: asked.append(perm))
    monkeypatch.setattr(cro_api.service, "action_history", lambda brand: {"brand": brand})
    assert cro_api.action_history(None, "cpc") == {"brand": "cpc"}  # type: ignore[arg-type]
    assert asked == ["view"]

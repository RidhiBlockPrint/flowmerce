"""Google Gemini writing a post's script as plain text in its boxes (owner, 24 Dec 2026;
instagram/gemini_writer.py, script.py, seo/integrations/gemini_text.py), against an in-memory
database and a made-up Google: nothing is sent and nothing is spent."""

# ruff: noqa: F401, F811 - test_script's fixtures are used by name
from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi import Request

from flowmerce.modules.instagram import (
    api,
    data,
    gemini_writer,
    pack_data,
    script,
    script_data,
    script_rules,
    script_service,
    script_write,
    service,
)
from flowmerce.modules.instagram.config import content_engine_on, gemini_script_on, scripts_on
from flowmerce.modules.instagram.service import InputError
from flowmerce.modules.seo.integrations import claude, gemini_text
from flowmerce.modules.seo.util import HttpError

from .test_script import (
    ALICE,
    GAP,
    NOW,
    POST,
    ScriptDb,
    add_post,
    answer,
    change_post,
    db,
    money,
    press,
    shown,
    writer,
)

JPG = b"\xff\xd8\xff" + b"0" * 20
SPENT = 0.03


class Google:
    """What Gemini answers, one after another; the last one again when they run out."""

    def __init__(self) -> None:
        self.answers: list[Any] = [answer()]
        self.asked: list[gemini_text.Question] = []

    def __call__(self, q: gemini_text.Question) -> tuple[Any, float]:
        self.asked.append(q)
        given = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(given, Exception):
            raise given
        return given, SPENT


@pytest.fixture(autouse=True)
def google(monkeypatch: pytest.MonkeyPatch, writer: Any) -> Google:
    """Only Gemini's scripts are on; the weekly ideas are off, and Claude must never be asked."""
    for name in ("GEMINI_SCRIPT", "CALENDAR", "CONTENT_PAGE", "STAGE_PANEL"):
        monkeypatch.setenv(f"INSTAGRAM_{name}", "on")
    monkeypatch.setattr(claude, "configured", lambda: False)
    monkeypatch.setattr(claude, "_structured", lambda *a, **k: pytest.fail("Claude was asked"))
    fake = Google()
    monkeypatch.setattr(gemini_text, "configured", lambda: True)
    monkeypatch.setattr(gemini_text, "ask", fake)
    monkeypatch.setattr(gemini_writer, "_photo", lambda url: gemini_text.photo(JPG, "image/jpeg"))
    return fake


# ------------------------------------------------------------------------------ words in the boxes
def test_the_script_and_camera_angles_stand_in_the_boxes_shot_by_shot(db: ScriptDb) -> None:
    add_post()
    press("write")
    post = db.post
    assert post["hook"] == "One cloth"
    assert "Shot 2 (3-9 s): Hands lay the cloth" in post["script"]
    first, second = post["shot_list"].split("\n\n")
    assert first.splitlines() == [
        "Shot 1 (0-3 s)", "Camera: Eye height", "Movement: Still", "Product: Whole table",
        "Light: Window",
    ]  # fmt: skip
    assert second.startswith("Shot 2 (3-9 s)\n")
    assert post["voiceover"] == "Shot 2 (3-9 s): It softens"


def test_the_team_edits_the_words_like_any_other(db: ScriptDb) -> None:
    add_post()
    part = press("write")
    assert part["as_text"] and part["plan"] is None and not part["counts"]
    script_service.check_boxes_free(POST, {"script": "Ours"}, NOW)
    change_post(script="Ours")
    assert db.post["script"] == "Ours" and shown()["state"] == "none"


def test_what_gemini_wrote_is_kept_and_can_be_brought_back(db: ScriptDb) -> None:
    add_post()
    written = press("write")
    change_post(script="Ours")
    press("bring-back", at=written["earlier"][0]["at"])
    assert "Hands lay the cloth" in db.post["script"]
    after = shown()
    assert after["plan"] is None
    assert any(e.get("words", {}).get("script") == "Ours" for e in after["earlier"])


def test_a_change_is_written_from_the_words_now_in_the_boxes(db: ScriptDb, google: Google) -> None:
    add_post()
    press("write")
    change_post(script="Shot 1: our own words")
    with pytest.raises(InputError, match="already wrote words"):
        press("write", ask="Make it shorter")
    google.answers = [answer(6)]
    press("write", ask="Make it shorter", use_my_words=True)
    told = google.asked[-1].parts[-1]["text"]
    assert "our own words" in told and "Make it shorter" in told
    assert "Shot 2 (3-6 s)" in db.post["shot_list"]


def test_words_too_long_for_a_box_keep_the_plan_to_read(db: ScriptDb, google: Google) -> None:
    long = answer()
    long["rows"] = [
        {**long["rows"][0], "from": n, "to": n + 1, "camera": "c" * 590} for n in range(9)
    ]
    google.answers = [long]
    add_post()
    part = press("write")
    assert db.post["shot_list"] == script_rules.TOO_LONG
    assert part["plan"] is not None and part["counts"]


def test_what_is_still_wrong_is_said_above_the_boxes(db: ScriptDb, google: Google) -> None:
    google.answers = [GAP]
    add_post()
    part = press("write")
    assert len(google.asked) == 2
    assert any("Check before filming: Row 2" in note for note in part["notes"])


def test_the_teams_own_words_stay_through_rewrites_and_bring_backs(db: ScriptDb) -> None:
    add_post(script="Written by the team")
    press("write", use_my_words=True)
    for ask in ("Shorter", "Longer"):
        press("write", ask=ask, use_my_words=True)
    for _ in range(8):
        oldest = [e for e in shown()["earlier"] if e.get("plan")][-1]
        press("bring-back", at=oldest["at"])
    earlier = shown()["earlier"]
    assert [e["words"]["script"] for e in earlier if "words" in e] == ["Written by the team"]
    assert len(earlier) == 4


def test_a_warning_goes_with_the_version_it_is_about(db: ScriptDb, google: Google) -> None:
    add_post()
    clean = press("write")["earlier"][0]["at"]
    google.answers = [GAP]
    assert press("write", ask="Shorter", use_my_words=True)["notes"]
    faulty = shown()["earlier"][0]["at"]
    assert press("bring-back", at=clean)["notes"] == []
    assert faulty != clean and press("bring-back", at=faulty)["notes"]


def test_a_warning_goes_once_a_person_changed_the_words(db: ScriptDb, google: Google) -> None:
    google.answers = [GAP]
    add_post()
    assert press("write")["notes"]
    change_post(title="Another title")
    assert shown()["notes"], "the script itself is as Gemini wrote it"
    change_post(shot_list="Put right by hand")
    assert shown()["notes"] == []


def test_a_warning_goes_once_a_person_put_the_kept_plan_right(db: ScriptDb, google: Google) -> None:
    long = answer()
    long["rows"] = [
        {**long["rows"][0], "from": n, "to": n + 1, "camera": "c" * 590} for n in range(9)
    ]
    google.answers = [long]
    add_post()
    plan = press("write")["plan"]
    assert any("too long" in n for n in shown()["notes"])
    short = {**plan, "rows": [{**r, "camera": "Eye height"} for r in plan["rows"]]}
    part = press("save", plan=short)
    assert part["plan"] is None and not any("too long" in n for n in part["notes"])
    assert "Camera: Eye height" in db.post["shot_list"]


def test_a_change_without_words_is_refused_before_google_is_asked(
    db: ScriptDb, google: Google
) -> None:
    add_post()
    press("write")
    with pytest.raises(InputError, match="say what to change in the script"):
        press("write", use_my_words=True)
    assert len(google.asked) == 1 and shown()["rewrites_left"] == 2


def test_a_press_on_the_plan_a_moment_before_it_became_text_is_refused(db: ScriptDb) -> None:
    add_post()
    press("write")
    assert db.script["version"] == 3  # claimed, the plan stored, the plan set aside
    with pytest.raises(InputError, match="no shot plan"):
        script_service.act(POST, "good", {"version": 2}, ALICE, NOW)


def test_only_gemini_is_told_to_write_for_the_boxes(
    db: ScriptDb, google: Google, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_post()
    press("write")
    assert script_write._IN_BOXES in google.asked[0].parts[-1]["text"]
    post = data.post(POST)
    assert post is not None
    material = script._material(post, db.script)
    monkeypatch.setenv("INSTAGRAM_GEMINI_SCRIPT", "off")
    words = script_write._prompt(material, [], None)
    assert script_write._EVERY_PLAN in words and script_write._IN_BOXES not in words


# --------------------------------------------------------------------------------------- the money
def test_every_try_is_counted_on_the_post(db: ScriptDb, google: Google) -> None:
    google.answers = [GAP, answer()]
    add_post()
    assert press("write")["cost_usd"] == pytest.approx(2 * SPENT)


@pytest.mark.parametrize(
    ("usd", "counted"), [(None, gemini_writer.MOST_USD), (0.0, 0.0), (0.05, 0.05)]
)
def test_a_failed_try_counts_what_it_may_have_cost(
    db: ScriptDb,
    google: Google,
    usd: float | None,
    counted: float,
) -> None:
    google.answers = [gemini_text.GeminiTextError("Google did not answer.", usd)]
    add_post()
    part = press("write")
    assert (part["state"], part["error"]) == ("failed", "Google did not answer.")
    assert part["cost_usd"] == pytest.approx(counted) and not db.post.get("script")


def test_the_weeks_limit_counts_other_scripts_and_those_being_written() -> None:
    most, limit = gemini_writer.MOST_USD, gemini_writer.WEEKLY_USD
    done = {"post_id": "a", "state": "none", "cost_usd": limit - gemini_writer.TRY_USD - most}
    mine = {"post_id": "me", "state": "writing", "cost_usd": 0}
    other = {"post_id": "b", "state": "writing", "cost_usd": 0}
    gemini_writer.check_week([done, mine, other], "me")  # exactly the limit
    with pytest.raises(HttpError) as refused:
        gemini_writer.check_week([done, mine, other], "me", spent=0.01)
    assert refused.value.status == 429 and "Monday" in refused.value.message


def test_a_used_week_refuses_before_google_is_asked(db: ScriptDb, google: Google) -> None:
    add_post()
    press("write")
    db.script["cost_usd"] = gemini_writer.WEEKLY_USD
    with pytest.raises(HttpError) as refused:
        press("write", ask="Shorter", use_my_words=True)
    assert refused.value.status == 429 and len(google.asked) == 1


def test_only_scripts_since_monday_in_india_are_counted(
    db: ScriptDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[Any] = []
    monkeypatch.setattr(script_data, "since", lambda w, moment: asked.append(moment) or [])
    add_post()
    press("write")
    monday = asked[0].astimezone(ZoneInfo("Asia/Kolkata"))
    assert (monday.weekday(), monday.hour, monday.minute) == (0, 0, 0)
    assert timedelta(0) <= NOW - asked[0] < timedelta(days=7)


def test_the_database_is_asked_for_that_time_only(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[Any] = []

    def select(table: str, params: Any, limit: int) -> Any:
        sent.append((table, dict(params)))
        return SimpleNamespace(rows=[])

    monkeypatch.setattr(data, "_client", lambda: SimpleNamespace(select=select))
    script_data.since("w", NOW)
    ((table, params),) = sent
    assert table == "ig_script" and params["started_at"] == f"gte.{NOW.isoformat()}"


def test_a_try_cut_off_by_a_restart_counts_as_charged(
    db: ScriptDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = script._in_background
    monkeypatch.setattr(script, "_in_background", lambda claimed: None)
    add_post()
    press("write")
    monkeypatch.setattr(script, "_in_background", run)
    part = press("write", now=NOW + timedelta(minutes=36))
    assert part["cost_usd"] == pytest.approx(gemini_writer.TRY_USD + SPENT)


def test_a_cut_off_try_is_counted_too_when_an_earlier_version_is_brought_back(
    db: ScriptDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_post()
    first = press("write")["earlier"][0]["at"]
    monkeypatch.setattr(script, "_in_background", lambda claimed: None)
    press("write", ask="Shorter", use_my_words=True)
    late = press("bring-back", now=NOW + timedelta(minutes=36), at=first)
    assert late["cost_usd"] == pytest.approx(SPENT + gemini_writer.TRY_USD)


def test_a_failed_try_is_not_charged_twice(db: ScriptDb, google: Google) -> None:
    google.answers = [gemini_text.GeminiTextError("busy", 0.05), answer()]
    add_post()
    press("write")
    assert press("write")["cost_usd"] == pytest.approx(0.05 + SPENT)


def test_scripts_take_nothing_from_claudes_week() -> None:
    row = {"post_id": "x", "kind": "first", "state": "writing", "started_at": NOW.isoformat()}
    assert script.promised_usd([row], NOW) == 0.0


# ------------------------------------------------------------------------------ set-up and switches
@pytest.mark.parametrize("missing", ["key", "guide"])
def test_without_a_key_or_a_guide_the_button_says_why(
    db: ScriptDb,
    google: Google,
    monkeypatch: pytest.MonkeyPatch,
    missing: str,
) -> None:
    if missing == "key":
        monkeypatch.setattr(gemini_text, "configured", lambda: False)
    else:
        monkeypatch.setattr("flowmerce.modules.instagram.engine_inputs.guide", lambda brand: "")
    add_post()
    assert ("Gemini" if missing == "key" else "brand guide") in shown()["cannot_write"]
    with pytest.raises(HttpError):
        press("write")
    assert google.asked == []


def test_the_switch_never_starts_the_weekly_ideas(monkeypatch: pytest.MonkeyPatch) -> None:
    assert gemini_script_on() and scripts_on() and not content_engine_on()
    monkeypatch.setenv("INSTAGRAM_STAGE_PANEL", "off")
    assert not gemini_script_on() and not scripts_on()


def test_a_post_carries_its_script_but_no_final_pack(
    db: ScriptDb,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(api, "require_perm", lambda request, perm: {"email": ALICE})
    monkeypatch.setattr(
        pack_data, "pack", lambda post_id: pytest.fail("the pack was read"), raising=False
    )
    add_post()
    request = Request({"type": "http", "headers": []})
    page = api.post(request, POST)
    assert page["script"]["as_text"] and "pack" not in page
    monkeypatch.setenv("INSTAGRAM_GEMINI_SCRIPT", "off")
    assert "script" not in api.post(request, POST)
    with pytest.raises(HttpError) as off:
        api._script_call(lambda: service.post_page(POST, NOW))
    assert off.value.status == 404 and "INSTAGRAM_GEMINI_SCRIPT" in off.value.message


# ---------------------------------------------------------------------------------- what is sent
def test_gemini_sees_each_products_photo_and_a_missing_one_is_said(
    db: ScriptDb,
    google: Google,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    add_post()
    assert press("write")["notes"] == []
    kinds = [p["type"] for p in google.asked[0].parts]
    assert "image" in kinds and kinds[-1] == "text"
    monkeypatch.setattr(gemini_writer, "_photo", lambda url: None)
    assert "without seeing" in press("write", ask="Again", use_my_words=True)["notes"][0]

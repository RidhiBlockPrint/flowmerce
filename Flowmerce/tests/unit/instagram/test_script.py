"""A post's script and shot plan, written by Flowmerce and changed by people
(modules/instagram/script.py, script_service.py, script_data.py, script_write.py), against an
in-memory database and a made-up Claude: approving starts it, failed checks go back once, a person's
words are never lost, two rewrites at most, the week's money, and the cut-off after 35 minutes."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from flowmerce.modules.creative import agent_budget
from flowmerce.modules.instagram import (
    api,
    checks,
    claude_run,
    data,
    engine,
    engine_budget,
    engine_ideas,
    engine_inputs,
    script,
    script_data,
    script_rules,
    script_service,
    service,
    written_row,
)
from flowmerce.modules.instagram.config import set_instagram_client
from flowmerce.modules.instagram.service import InputError
from flowmerce.modules.seo.integrations import claude
from flowmerce.modules.seo.services import ai_budget
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

from .test_engine import EngineDb
from .test_service import ALICE, BEN, CFG, CPC, NOW, RIDHI, WORKSPACE

POST = "aaaaaaaa-0000-4000-8000-000000000001"
SHOP = [
    {"handle": "vine", "title": "Vine Cloth", "image_url": "https://cdn.example/vine.jpg"},
    {"handle": "rose", "title": "Rose Napkins", "image_url": "https://cdn.example/rose.jpg"},
]
NEW_ROW = {"plan": None, "filled": None, "earlier": [], "notes": [], "rewrites": 0, "cost_usd": 0,
           "good_at": None, "good_by": None, "error": None, "version": 1}  # fmt: skip


class ScriptDb(EngineDb):
    """EngineDb with the script table: one row a post, read with its post when asked."""

    PLAIN = (*EngineDb.PLAIN, "good_at")

    def _answer(self, request: httpx.Request) -> httpx.Response:
        new = request.method == "POST" and request.url.path.endswith("/ig_script")
        if not new or "ig_script" in self.missing:
            return super()._answer(request)
        self.calls.append(("POST", "ig_script"))
        row = {**NEW_ROW, **json.loads(request.content)}
        rows = self.tables.setdefault("ig_script", [])
        if any(r["post_id"] == row["post_id"] for r in rows):
            return httpx.Response(409, json={"code": "23505", "message": "duplicate"})
        rows.append(row)
        return httpx.Response(201, json=[row])

    def _shaped(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        if table == "ig_script" and "post:ig_post(" in self.select:
            post = self.post_row(row["post_id"])
            return {**row, "post": {**post, "steps": self._steps_of(post["id"])}}
        return super()._shaped(table, row)

    @property
    def script(self) -> dict[str, Any]:
        (row,) = self.tables["ig_script"]
        return row

    @property
    def post(self) -> dict[str, Any]:
        return self.post_row(POST)

    def steps(self) -> dict[str, str]:
        return {s["step"]: s["state"] for s in self._steps_of(POST)}

    def history(self) -> list[dict[str, Any]]:
        return [h["change"] for h in self.tables.get("ig_history", []) if "plan" in h["change"]]


class Writer:
    """What Claude answers, one after another; the last one again when they run out."""

    def __init__(self) -> None:
        self.answers: list[Any] = [answer()]
        self.asked: list[tuple[str, str]] = []
        self.forms: list[Any] = []  # the shape each answer had to have
        self.during: Any = None

    def __call__(self, system: Any, content: Any, *rest: Any, **named: Any) -> tuple[Any, str]:
        self.asked.append((str(system), str(content)))
        self.forms.append([*rest, *named.values()])
        if self.during:
            self.during()
        given = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(given, Exception):
            raise given
        return given, "m"


def answer(length: int = 9, **changes: Any) -> dict[str, Any]:
    """A Reel as Claude writes it, with nothing wrong."""
    row = {
        "camera": "Eye height", "movement": "Still", "action": "Hands lay the cloth",
        "placement": "Whole table", "light": "Window", "words": "", "voice": "", "sound": "",
        "product_codes": ["P1"],
    }  # fmt: skip
    return {
        "big_idea": "One cloth changes a room", "theme": "Quiet morning", "length": length,
        "openings": ["One cloth", "Look closer", "Start here"], "opening": 1,
        "rows": [{**row, "from": 0, "to": 3, "words": "One cloth"},
                 {**row, "from": 3, "to": length, "voice": "It softens"}],
        "before": {"sizes": "Your table's size", "props": "Plates", "place": "Dining room",
                   "time_of_day": "Morning", "people": "One pair of hands"},
        "caption": "One cloth. Link in our bio.", **changes,
    }  # fmt: skip


GAP = answer()
GAP["rows"] = [GAP["rows"][0], {**GAP["rows"][1], "from": 5}]


@pytest.fixture
def db() -> Iterator[ScriptDb]:
    fake = ScriptDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


@pytest.fixture(autouse=True)
def _switched_on(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CONTENT_ENGINE", "CALENDAR", "CONTENT_PAGE", "STAGE_PANEL"):
        monkeypatch.setenv(f"INSTAGRAM_{name}", "on")


@pytest.fixture(autouse=True)
def writer(monkeypatch: pytest.MonkeyPatch) -> Writer:
    """Claude, the shop and the brand guide stood in for; writing runs at once, not on a thread."""
    fake = Writer()
    monkeypatch.setattr(claude, "configured", lambda: True)
    monkeypatch.setattr(claude, "_structured", fake)
    monkeypatch.setattr(engine_inputs, "guide", lambda brand: f"The guide of {brand}")
    monkeypatch.setattr(script, "products_for", lambda brand: SHOP)
    cloth = {"id": "vine", "title": "Vine Cloth", "photo": "x"}
    monkeypatch.setattr(engine_inputs, "products", lambda b, best, week: {"P1": cloth})
    monkeypatch.setattr(checks, "confirmed_for", lambda brand: frozenset())
    monkeypatch.setattr(script, "_in_background", script.run)
    return fake


@pytest.fixture(autouse=True)
def money(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The real budget rule over made-up spending; every call costs 25 cents."""
    m = SimpleNamespace(engine=0.0, blogs=0, left=100.0, kinds=[])
    monkeypatch.setattr(agent_budget, "spent", lambda kinds, brand=None: m.engine)
    monkeypatch.setattr(agent_budget, "blogs_due", lambda: m.blogs)
    monkeypatch.setattr(ai_budget, "status", lambda: {
        "remainingTodayUsd": m.left, "todayUsd": 23.0 - m.left, "dailyLimitUsd": 23.0})  # fmt: skip
    monkeypatch.setattr(engine_budget, "record", lambda brand, kind: m.kinds.append(kind) or 0.25)
    return m


def add_post(post_id: str = POST, **fields: Any) -> None:
    service.create_post(
        {
            "id": post_id, "brand": "ridhi", "title": "Lay the cloth", "format": "reel",
            "purpose": "inspirational", "publish_day": "2026-12-30", "publish_time": "10:00",
            **fields,
        },
        ALICE, NOW,
    )  # fmt: skip


def press(action: str, now: datetime = NOW, by: str = ALICE, **body: Any) -> dict[str, Any]:
    """A press by somebody who sees the script as it is now."""
    stored = script_data.script(POST)
    body = {"version": stored["version"] if stored else 0, **body}
    out: dict[str, Any] = script_service.act(POST, action, body, by, now)["script"]
    return out


def shown(now: datetime = NOW) -> dict[str, Any]:
    page = script_service.with_script(service.post_page(POST, now), now)
    out: dict[str, Any] = page["script"]
    return out


def change_post(**fields: Any) -> None:
    service.update_post(POST, {**fields, "version": data.post(POST)["version"]}, BEN, NOW)  # type: ignore[index]


def idea_row(idea_id: str) -> dict[str, Any]:
    return {
        "id": idea_id, "workspace_id": WORKSPACE, "store_id": RIDHI["id"], "title": "Lay it",
        "description": "Hands lay the cloth", "format": "reel", "purpose": "inspirational",
        "products": [{"id": "vine", "title": "Vine Cloth"}], "version": 1, "archived": False,
        "engine_state": "proposed", "proposed_day": "2026-12-30", "post_id": None,
        "own_figure": "Vine Cloth: 41 sold", "why_now": "Hosts plan suppers", "sources":
        [{"kind": "trend", "title": "A page", "url": "https://trends.example/x"}],
    }  # fmt: skip


# ------------------------------------------------------------------------------- approving an idea
IDEA = "bbbbbbbb-0000-4000-8000-000000000001"


def approve(db: ScriptDb) -> dict[str, Any]:
    if not db.tables.get("ig_idea"):
        db.tables["ig_idea"] = [idea_row(IDEA)]
    body = {"version": 1, "publish_day": "2026-12-30"}
    return engine_ideas.approve_and_write(IDEA, body, ALICE, NOW)


def test_approving_an_idea_writes_its_script_and_fills_the_post(db: ScriptDb) -> None:
    out = approve(db)
    post = db.post_row(out["post_id"])
    assert out["no_script"] == "" and db.script["state"] == "ready"
    assert post["hook"] == "One cloth" and "Shot 2 (3-9 s): It softens" in post["voiceover"]
    assert post["caption"] == "One cloth. Link in our bio."
    assert db.history() == [{"plan": "written"}] and db.script["cost_usd"] == 0.25


def test_approving_twice_pays_once(db: ScriptDb, writer: Writer) -> None:
    approve(db)
    approve(db)
    assert len(writer.asked) == 1 and len(db.tables["ig_post"]) == 1


@pytest.mark.parametrize("why", ["money", "table"])
def test_an_approval_stands_without_its_script(
    db: ScriptDb, money: SimpleNamespace, writer: Writer, why: str
) -> None:
    if why == "money":
        money.engine = engine_budget.ENGINE_WEEKLY_USD
    else:
        db.missing = ("ig_script",)
    out = approve(db)
    assert ("limit" if why == "money" else "instagram_script.sql") in out["no_script"]
    assert len(db.tables["ig_post"]) == 1 and writer.asked == []


def places_to_choose(writer: Writer) -> list[str]:
    """The filming places the last writing could answer with."""
    (form,) = [f for f in writer.forms[-1] if isinstance(f, dict) and "properties" in f]
    places: list[str] = form["properties"]["filming_place"]["enum"]
    return places


def test_the_script_is_written_for_one_of_the_teams_filming_places(
    db: ScriptDb, writer: Writer
) -> None:
    writer.answers = [answer(filming_place="kitchen")]
    add_post()
    press("write")
    assert "dining_table" in places_to_choose(writer) and "kitchen: Kitchen" in writer.asked[0][1]
    assert db.post["place"] == "kitchen" and db.script["plan"]["filming_place"] == "kitchen"


def test_a_place_the_team_chose_is_the_only_one_the_script_may_use(
    db: ScriptDb, writer: Writer
) -> None:
    add_post(place="workshop")
    press("write")
    assert places_to_choose(writer) == ["workshop"] and db.post["place"] == "workshop"


def test_a_rewrite_may_change_the_place_flowmerce_chose(db: ScriptDb, writer: Writer) -> None:
    writer.answers = [answer(filming_place="kitchen"), answer(filming_place="outdoors")]
    add_post()
    press("write")
    press("write", ask="Film it outdoors")
    assert "outdoors" in places_to_choose(writer) and db.post["place"] == "outdoors"
    writer.answers = [answer(filming_place="bedroom")]
    press("write", ask="Now in the bedroom")
    assert db.post["place"] == "bedroom"


def test_a_place_kept_from_an_earlier_script_is_still_flowmerces(
    db: ScriptDb, writer: Writer
) -> None:
    writer.answers = [answer(filming_place="kitchen"), answer(filming_place="attic")]
    add_post()
    press("write")
    press("write", ask="Somewhere else")  # no such place on the list: the kitchen stays
    assert db.post["place"] == "kitchen"
    writer.answers = [answer(filming_place="outdoors")]
    press("write", ask="Film it outdoors")
    assert db.post["place"] == "outdoors"


@pytest.mark.parametrize("chosen", ["before", "after"])
def test_a_rewrite_never_changes_the_place_a_person_chose(
    db: ScriptDb, writer: Writer, chosen: str
) -> None:
    writer.answers = [answer(filming_place="workshop" if chosen == "before" else "kitchen")]
    add_post(**({"place": "workshop"} if chosen == "before" else {}))
    press("write")
    if chosen == "after":
        change_post(place="workshop")
    writer.answers = [answer(filming_place="outdoors")]
    press("write", ask="Film it outdoors")
    assert places_to_choose(writer) == ["workshop"] and db.post["place"] == "workshop"


def test_a_place_no_longer_on_the_list_is_not_put_on_the_post(db: ScriptDb, writer: Writer) -> None:
    writer.answers = [answer(filming_place="attic")]
    add_post()
    press("write")
    assert db.post.get("place") is None


def test_the_teams_private_figures_and_sources_never_reach_the_writer(
    db: ScriptDb, writer: Writer
) -> None:
    approve(db)
    ((system, prompt),) = writer.asked
    assert "Hosts plan suppers" in prompt and "The guide of ridhi" in system
    assert "41 sold" not in prompt and "trends.example" not in prompt


# ----------------------------------------------------------------------------------- the checks
def test_a_plan_that_fails_a_check_goes_back_once_with_what_was_wrong(
    db: ScriptDb, writer: Writer, money: SimpleNamespace
) -> None:
    writer.answers = [GAP, answer()]
    add_post()
    part = press("write")
    assert part["problems"] == [] and len(writer.asked) == 2 and part["cost_usd"] == 0.5
    assert "leaves a gap" in writer.asked[1][1] and "leaves a gap" not in writer.asked[0][1]


def test_a_plan_still_wrong_is_shown_with_the_problem_marked(db: ScriptDb, writer: Writer) -> None:
    writer.answers = [GAP]
    add_post()
    part = press("write")
    assert len(writer.asked) == 2 and part["state"] == "ready"
    assert [(p["key"], p["row"]) for p in part["problems"]] == [("seconds", 1)]


@pytest.mark.parametrize(
    "second", [answer(openings=["Free shipping"]), claude.ClaudeError("busy", "server")]
)
def test_a_worse_or_missing_second_try_leaves_the_first(
    db: ScriptDb, writer: Writer, second: Any
) -> None:
    second = {**second, "rows": GAP["rows"]} if isinstance(second, dict) else second
    writer.answers = [GAP, second]
    add_post()
    part = press("write")
    assert part["state"] == "ready" and part["plan"]["openings"][0] == "One cloth"


def test_the_second_try_waits_for_money(
    db: ScriptDb, writer: Writer, money: SimpleNamespace
) -> None:
    writer.answers = [GAP]
    writer.during = lambda: setattr(money, "engine", engine_budget.ENGINE_WEEKLY_USD)
    add_post()
    assert press("write")["state"] == "ready" and len(writer.asked) == 1


# ------------------------------------------------------------------------------ when it goes wrong
def test_a_script_that_failed_says_why_and_can_be_tried_again(db: ScriptDb, writer: Writer) -> None:
    writer.answers = [claude.ClaudeError("Claude is busy.", "server"), answer()]
    add_post()
    failed = press("write")
    assert (failed["state"], failed["error"]) == ("failed", "Claude is busy.")
    again = press("write")
    assert again["state"] == "ready" and again["error"] is None and again["rewrites_left"] == 2


def test_a_failed_rewrite_keeps_the_plan_and_remembers_what_was_asked(
    db: ScriptDb, writer: Writer
) -> None:
    add_post()
    press("write")
    writer.answers = [claude.ClaudeError("busy", "server"), answer(12)]
    failed = press("write", ask="Make it 12 seconds")
    assert failed["state"] == "failed" and failed["plan"]["length"] == 9 and failed["counts"]
    assert press("write")["plan"]["length"] == 12
    assert "Make it 12 seconds" in writer.asked[-1][1]


def test_a_script_cut_off_becomes_try_again_after_35_minutes(
    db: ScriptDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(script, "_in_background", lambda claimed: None)
    add_post()
    press("write")
    almost = NOW + timedelta(minutes=34, seconds=59)
    assert shown(almost)["state"] == "writing"
    late = shown(NOW + timedelta(minutes=35))
    assert (late["state"], late["error"]) == ("failed", claude_run.CUT_OFF)


def test_a_late_answer_from_an_older_try_changes_nothing(db: ScriptDb, writer: Writer) -> None:
    add_post()

    def newer_try() -> None:
        db.script["try_id"] = str(uuid.uuid4())

    writer.during = newer_try
    press("write")
    assert db.script["state"] == "writing" and db.script["plan"] is None
    assert not db.post.get("script")


def test_a_persons_change_after_the_cut_off_outlives_a_very_late_answer(
    db: ScriptDb, writer: Writer
) -> None:
    add_post()
    mine = {**press("write")["plan"], "big_idea": "My own idea"}

    def bens_change() -> None:
        cut_off = datetime.fromisoformat(db.script["started_at"]) + timedelta(minutes=36)
        press("save", plan=mine, now=cut_off, by=BEN)

    writer.during = bens_change
    press("write", ask="Shorter")
    assert db.script["plan"]["big_idea"] == "My own idea" and db.script["state"] == "ready"


def test_a_save_made_while_the_words_go_in_is_read_again_first(
    db: ScriptDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    fill, saved = written_row.fill_post, []

    def somebody_first(post: dict[str, Any], values: dict[str, Any]) -> bool:
        if not saved:
            saved.append(change_post(caption="Mine, a second earlier"))
        return fill(post, values)

    monkeypatch.setattr(written_row, "fill_post", somebody_first)
    add_post()
    press("write")
    assert db.post["caption"] == "Mine, a second earlier" and db.post["hook"] == "One cloth"


def test_a_second_press_while_it_writes_pays_nothing(
    db: ScriptDb, writer: Writer, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[Any] = []
    monkeypatch.setattr(script, "_in_background", started.append)
    add_post()
    press("write")
    press("write", by=BEN)
    assert len(started) == 1


def test_a_post_whose_words_could_not_be_filled_in_offers_them(
    db: ScriptDb, writer: Writer
) -> None:
    add_post()
    writer.during = lambda: setattr(db, "failing", ("ig_post",))
    part = press("write")
    assert part["state"] == "ready" and part["boxes_are"] == script_rules.BEHIND
    db.failing = ()
    assert press("use-plan")["boxes_are"] == script_rules.SAME and db.post["hook"] == "One cloth"


def test_photos_claude_refuses_are_left_out_and_said(db: ScriptDb, writer: Writer) -> None:
    writer.answers = [claude.ClaudeError("bad image", "invalid_request"), answer()]
    add_post()
    part = press("write")
    assert "without seeing the product photos" in part["notes"][0]
    assert "vine.jpg" in writer.asked[0][1] and "vine.jpg" not in writer.asked[1][1]


def test_without_the_brand_guide_nothing_is_written_or_spent(
    db: ScriptDb, writer: Writer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine_inputs, "guide", lambda brand: "")
    add_post()
    assert "brand guide" in shown()["cannot_write"]
    with pytest.raises(HttpError, match="brand guide"):
        press("write")
    assert writer.asked == [] and not db.tables.get("ig_script")


# ------------------------------------------------------------------------- words a person wrote
def test_words_somebody_wrote_need_a_yes_are_used_and_kept(db: ScriptDb, writer: Writer) -> None:
    add_post(script="Start on the bare wood")
    assert shown()["typed"] == ["script"]
    with pytest.raises(InputError, match="already wrote words"):
        press("write")
    assert writer.asked == [] and db.post["script"] == "Start on the bare wood"
    part = press("write", use_my_words=True)
    assert "Start on the bare wood" in writer.asked[0][1]
    assert part["earlier"][0]["words"] == {"script": "Start on the bare wood"}


def test_words_typed_while_it_was_writing_are_kept_too(db: ScriptDb, writer: Writer) -> None:
    add_post()
    writer.during = lambda: db.post.update(hook="My own hook")
    assert press("write")["earlier"][0]["words"] == {"hook": "My own hook"}


def test_the_teams_own_caption_and_products_are_never_replaced(db: ScriptDb) -> None:
    mine = [{"id": "rose", "title": "Rose Napkins"}, {"id": "vine", "title": "Vine Cloth"}]
    add_post(caption="My caption", products=mine)
    press("write")
    assert db.post["caption"] == "My caption" and db.post["products"] == mine


def test_flowmerces_own_draft_caption_follows_a_rewrite(db: ScriptDb, writer: Writer) -> None:
    add_post()
    press("write")
    writer.answers = [answer(caption="Softer. Link in our bio.")]
    press("write", ask="Softer caption")
    assert db.post["caption"] == "Softer. Link in our bio."
    change_post(caption="Now mine")
    writer.answers = [answer(caption="Third. Link in our bio.")]
    press("write", ask="Again")
    assert db.post["caption"] == "Now mine"


# --------------------------------------------------------------------------------- change by asking
def test_asking_for_a_change_keeps_the_version_before(db: ScriptDb, writer: Writer) -> None:
    add_post()
    press("write")
    writer.answers = [answer(12)]
    part = press("write", ask="Make it 12 seconds")
    prompt = writer.asked[-1][1]
    assert "Make it 12 seconds" in prompt and "<current_plan>" in prompt
    assert part["plan"]["length"] == 12 and part["earlier"][0]["plan"]["length"] == 9
    assert db.script["filled"]["hook"] == db.post["hook"]
    assert part["cost_usd"] == 0.5  # both scripts of this post


def test_a_rewrite_asked_for_on_an_older_copy_is_refused_and_costs_nothing(
    db: ScriptDb, writer: Writer
) -> None:
    add_post()
    part = press("write")
    press("save", plan=part["plan"], by=BEN)
    with pytest.raises(SupabaseError, match=BEN):
        press("write", ask="Shorter", version=part["version"])
    assert len(writer.asked) == 1


def test_a_post_is_rewritten_twice_at_most(
    db: ScriptDb, writer: Writer, money: SimpleNamespace
) -> None:
    add_post()
    press("write")
    press("write", ask="Shorter")
    assert press("write", ask="Slower")["rewrites_left"] == 0
    with pytest.raises(InputError, match="already rewrote it 2 times"):
        press("write", ask="Once more")
    press("put-away")
    with pytest.raises(InputError, match="already rewrote it 2 times"):
        press("write", use_my_words=True)
    assert money.kinds == ["instagram_script", "instagram_rewrite", "instagram_rewrite"]


def test_a_rewrite_needs_to_know_what_to_change(db: ScriptDb, writer: Writer) -> None:
    add_post()
    press("write")
    with pytest.raises(InputError, match="say what to change"):
        press("write")
    assert len(writer.asked) == 1


# ------------------------------------------------------------------------------- change it by hand
def test_a_changed_shot_reaches_the_older_boxes(db: ScriptDb) -> None:
    add_post()
    plan = press("write")["plan"]
    plan["rows"][1]["voice"] = "It softens every wash"
    part = press("save", plan=plan, by=BEN)
    assert "It softens every wash" in db.post["voiceover"] and part["counts"]
    assert part["problems"] == [] and db.history()[-1] == {"plan": "changed"}


def test_an_older_copy_of_the_plan_is_refused(db: ScriptDb) -> None:
    add_post()
    part = press("write")
    press("save", plan=part["plan"], by=BEN)
    with pytest.raises(SupabaseError, match=BEN) as e:
        press("save", plan=part["plan"], version=part["version"])
    assert e.value.state == "conflict"


def test_nothing_is_changed_while_flowmerce_writes(
    db: ScriptDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_post()
    plan = press("write")["plan"]
    monkeypatch.setattr(script, "_in_background", lambda claimed: None)
    press("write", ask="Shorter")
    for action in ("save", "good", "use-plan", "put-away", "bring-back"):
        with pytest.raises(InputError, match="is writing its script"):
            press(action, plan=plan)
    with pytest.raises(InputError, match="is writing its script"):
        script_service.check_boxes_free(POST, {"script": "Mine"}, NOW)


def test_a_box_the_plan_fills_is_changed_only_in_the_plan(db: ScriptDb) -> None:
    add_post()
    script_service.check_boxes_free(POST, {"script": "Mine"}, NOW)
    press("write")
    with pytest.raises(InputError, match="come from the shot plan"):
        script_service.check_boxes_free(POST, {"script": "Mine"}, NOW)
    script_service.check_boxes_free(POST, {"caption": "Mine", "story_frames": []}, NOW)
    press("put-away")
    script_service.check_boxes_free(POST, {"script": "Mine"}, NOW)


def test_putting_the_plan_away_leaves_its_words_to_edit(db: ScriptDb) -> None:
    add_post()
    press("write")
    part = press("put-away")
    assert part["state"] == "none" and part["plan"] is None and not part["counts"]
    assert db.post["hook"] == "One cloth" and part["earlier"][0]["plan"]["length"] == 9


def test_an_earlier_version_comes_back_and_the_present_one_is_kept(
    db: ScriptDb, writer: Writer
) -> None:
    add_post()
    press("write")
    writer.answers = [answer(12)]
    part = press("write", ask="Longer")
    part = press("bring-back", at=part["earlier"][0]["at"])
    assert part["plan"]["length"] == 9
    assert [e["plan"]["length"] for e in part["earlier"]] == [12]
    assert "Shot 2 (3-9 s)" in db.post["voiceover"]
    with pytest.raises(InputError, match="not there any more"):
        press("bring-back", at="2020-01-01T00:00:00+00:00")


# ---------------------------------------------------------- boxes changed while the engine was off
def test_words_changed_while_it_was_off_count_until_somebody_chooses(
    db: ScriptDb, writer: Writer
) -> None:
    add_post()
    plan = press("write")["plan"]
    change_post(voiceover="My own voiceover")
    part = shown()
    assert part["boxes_are"] == script_rules.CHANGED and not part["counts"]
    for action in ("save", "good"):
        with pytest.raises(InputError, match="which words count"):
            press(action, plan=plan)
    script_service.check_boxes_free(POST, {"voiceover": "Again"}, NOW)
    rebuilt = press("write", use_my_words=True)
    assert "My own voiceover" in writer.asked[-1][1] and rebuilt["counts"]
    assert rebuilt["rewrites_left"] == 1


def test_the_plans_words_can_be_put_back_and_the_others_kept(db: ScriptDb) -> None:
    add_post()
    press("write")
    change_post(voiceover="My own voiceover")
    part = press("use-plan")
    assert part["counts"] and "It softens" in db.post["voiceover"]
    assert part["earlier"][0]["words"]["voiceover"] == "My own voiceover"


# ------------------------------------------------------------------------------------ good to shoot
def test_good_to_shoot_closes_idea_and_script_once(db: ScriptDb) -> None:
    add_post()
    press("write")
    part = press("good", by=BEN)
    assert part["good_by"] == BEN and part["good_at"]
    assert (db.steps()["idea"], db.steps()["script"], db.steps()["shoot"]) == (
        "done", "done", "todo",
    )  # fmt: skip
    assert press("good")["good_by"] == BEN


def test_a_storys_skipped_script_stays_skipped(db: ScriptDb, writer: Writer) -> None:
    frame = {**answer()["rows"][0], "words": "Which one?", "sticker": "Poll"}
    writer.answers = [answer(rows=[frame])]
    add_post(format="story")
    part = press("write")
    assert part["problems"] == [] and part["form"]["row_name"] == "Frame"
    assert press("good")["good_at"] and db.steps()["script"] == "skipped"


def test_a_rewrite_asks_for_good_to_shoot_again(db: ScriptDb) -> None:
    add_post()
    press("write")
    press("good")
    assert press("write", ask="Shorter")["good_at"] is None


# ------------------------------------------------------------------------------------- the money
def open_row(post_id: str, **changes: Any) -> dict[str, Any]:
    return {"post_id": post_id, "state": "failed", "kind": "first",
            "started_at": NOW.isoformat(), **changes}  # fmt: skip


def test_the_week_keeps_money_for_first_scripts_still_owed() -> None:
    each = ai_budget.ESTIMATE_USD["instagram_script"]
    week_ago = (NOW - timedelta(days=7)).isoformat()
    rows = [
        open_row("a"), open_row("b", state="writing", kind="rewrite"), open_row("c", state="ready"),
        open_row("d", kind="rewrite"), open_row("e", started_at=week_ago), open_row("me"),
    ]  # fmt: skip
    assert script.promised_usd(rows, NOW, besides="me") == pytest.approx(2 * each)
    assert script.promised_usd(rows, NOW, besides="me", first=True) == pytest.approx(each)


def test_read_again_and_rewrites_leave_the_money_of_owed_scripts(
    db: ScriptDb, writer: Writer, money: SimpleNamespace
) -> None:
    other = "aaaaaaaa-0000-4000-8000-000000000002"
    add_post()
    press("write")
    add_post(other)
    owed = {**NEW_ROW, "workspace_id": WORKSPACE, "ask": None, "try_id": "x"}
    db.tables["ig_script"].append({**owed, **open_row(other)})
    rewrite = ai_budget.ESTIMATE_USD["instagram_rewrite"]
    money.engine = engine_budget.ENGINE_WEEKLY_USD - rewrite - 0.1
    with pytest.raises(HttpError, match="is kept for scripts and final packs"):
        press("write", ask="Shorter")
    money.engine = engine_budget.ENGINE_WEEKLY_USD - engine_budget.usd(
        engine_budget.read_kinds(2)
    )
    with pytest.raises(HttpError, match="is kept for scripts"):
        engine.start(ALICE, NOW)
    assert len(writer.asked) == 1


# --------------------------------------------------------------------------------- what pages show
def test_before_the_sql_is_run_a_post_works_and_names_the_file(db: ScriptDb) -> None:
    db.missing = ("ig_script",)
    add_post()
    part = shown()
    assert not part["available"] and "instagram_script.sql" in part["why"]
    script_service.check_boxes_free(POST, {"script": "Mine"}, NOW)
    assert engine_ideas.content_page("all", NOW)["ideas"]["engine"]["scripts"] == []


def test_content_lists_the_scripts_that_wait_for_somebody(db: ScriptDb, writer: Writer) -> None:
    second, third = (f"aaaaaaaa-0000-4000-8000-00000000000{n}" for n in (2, 3))
    add_post()
    press("write")
    add_post(second, title="Failed one")
    add_post(third, title="Put away for good", archived=True)
    db.post_row(third)["archived"] = True
    db.tables["ig_script"] += [
        {**NEW_ROW, "workspace_id": WORKSPACE, **open_row(p)} for p in (second, third)
    ]
    seen = engine_ideas.content_page("all", NOW)["ideas"]["engine"]["scripts"]
    assert [(s["title"], s["state"]) for s in seen] == [
        ("Failed one", "failed"), ("Lay the cloth", "ready"),
    ]  # fmt: skip
    assert engine_ideas.content_page("cpc", NOW)["ideas"]["engine"]["scripts"] == []
    press("good")
    seen = engine_ideas.content_page("ridhi", NOW)["ideas"]["engine"]["scripts"]
    assert [s["title"] for s in seen] == ["Failed one"]


def test_a_product_that_left_the_shop_is_marked_when_the_post_opens(
    db: ScriptDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_post()
    press("write")
    monkeypatch.setattr(script, "products_for", lambda brand: SHOP[1:])
    assert {p["key"] for p in shown()["problems"]} == {"product"}


def test_switched_off_a_post_has_no_script_and_its_buttons_are_gone(
    db: ScriptDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_post()
    assert "script" in api._post_call(lambda: service.post_page(POST, NOW))
    monkeypatch.setenv("INSTAGRAM_CONTENT_ENGINE", "off")
    assert "script" not in api._post_call(lambda: service.post_page(POST, NOW))
    with pytest.raises(HttpError) as e:
        api._script_call(lambda: script_service.act(POST, "write", {}, ALICE, NOW))
    assert e.value.status == 404


def script_waits(kind: str, state: str = "ready", fmt: str = "reel", **steps: str) -> bool:
    post = {"format": fmt, "archived": False,
            "steps": [{"step": k, "state": v} for k, v in steps.items()]}  # fmt: skip
    return script_data.waits({"kind": kind, "state": state, "post": post})


def test_a_script_leaves_the_list_once_the_team_went_on_without_it() -> None:
    assert script_waits("first", script="todo") and script_waits("first")
    assert not script_waits("first", script="done")
    assert not script_waits("first", "failed", script="skipped")
    assert script_waits("first", fmt="story", script="skipped")
    assert script_waits("rewrite", script="done"), "a rewrite is read again"
    for step in ("shoot", "editing", "verification", "post"):
        assert not script_waits("rewrite", script="done", **{step: "done"})
    assert script_waits("first", "writing", script="done"), "its money is still being spent"


def test_a_failed_script_written_by_hand_instead_frees_its_place_and_its_money(
    db: ScriptDb,
) -> None:
    add_post()
    db.tables["ig_script"] = [{**NEW_ROW, "workspace_id": WORKSPACE, **open_row(POST)}]
    assert len(script_data.open_scripts(WORKSPACE)) == 1
    service.save_step(POST, "script", {"state": "done", "version": db.post["version"]}, BEN, NOW)
    assert script_data.open_scripts(WORKSPACE) == []


def test_the_next_post_comes_first_and_one_whose_day_has_passed_last(db: ScriptDb) -> None:
    def waiting(post_id: str, day: str) -> dict[str, Any]:
        post = {"title": post_id, "format": "reel", "publish_day": day, "store_id": RIDHI["id"]}
        return {**open_row(post_id, state="ready"), "post": post}

    rows = [waiting("later", "2026-12-30"), waiting("past", "2026-12-16")]
    rows.append(waiting("today", "2026-12-17"))
    seen = script_service.open_part(rows, [RIDHI], NOW)
    assert [s["title"] for s in seen] == ["today", "later", "past"]


# --------------------------------------------------------------------- an answer already paid for
def test_a_paid_answer_is_stored_again_when_the_database_did_not_answer(
    db: ScriptDb, writer: Writer, monkeypatch: pytest.MonkeyPatch
) -> None:
    save, down = script_data.save_try, [True, True]

    def shaky(claimed: dict[str, Any], values: dict[str, Any]) -> bool:
        if "plan" in values and down:
            down.pop()
            raise SupabaseError("unavailable", "no answer")
        return save(claimed, values)

    monkeypatch.setattr(script_data, "save_try", shaky)
    monkeypatch.setattr(claude_run, "STORE_WAITS", (0, 0, 0))
    add_post()
    assert press("write")["state"] == "ready"
    assert len(writer.asked) == 1 and db.script["version"] == 2


@pytest.mark.parametrize("why", ["promised to a colleague", "database"])
def test_no_second_try_keeps_the_first_answer(
    db: ScriptDb, writer: Writer, money: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, why: str
) -> None:
    add_post()
    press("write")
    each = ai_budget.ESTIMATE_USD["instagram_rewrite"]
    others, read = "aaaaaaaa-0000-4000-8000-000000000002", script_data.open_scripts

    def meanwhile() -> None:
        if why == "database":
            monkeypatch.setattr(script_data, "open_scripts", broken)
            return
        money.engine = engine_budget.ENGINE_WEEKLY_USD - each - 0.01
        monkeypatch.setattr(script_data, "open_scripts", lambda w: [*read(w), theirs])

    def broken(_: str) -> list[dict[str, Any]]:
        raise SupabaseError("unavailable", "no answer")

    theirs = open_row(others, started_at=data.now_iso())
    writer.answers, writer.during = [GAP], meanwhile
    part = press("write", ask="Shorter")
    assert len(writer.asked) == 2 and part["state"] == "ready" and part["problems"]


def test_an_idea_approved_again_never_writes_over_words_typed_since(
    db: ScriptDb, writer: Writer, money: SimpleNamespace
) -> None:
    money.engine = engine_budget.ENGINE_WEEKLY_USD
    post_id = approve(db)["post_id"]
    db.post_row(post_id)["script"] = "Written by hand meanwhile"
    money.engine = 0.0
    assert "already wrote words" in approve(db)["no_script"]
    assert writer.asked == [] and db.post_row(post_id)["script"] == "Written by hand meanwhile"


def test_the_products_chosen_for_a_post_are_shown_first(db: ScriptDb) -> None:
    add_post(products=[{"id": "rose", "title": "Rose Napkins"}, {"id": "gone", "title": "Old"}])
    codes = script.shown_products("ridhi", data.post(POST) or {})
    assert [p["id"] for p in codes.values()] == ["rose", "vine"]


def test_each_store_is_written_from_its_own_guide(db: ScriptDb, writer: Writer) -> None:
    add_post(brand="cpc")
    press("write")
    assert "The guide of cpc" in writer.asked[0][0] and db.post["store_id"] == CPC["id"]

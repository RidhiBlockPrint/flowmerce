"""An edit brief from the button to the finished text (instagram/brief.py, brief_run.py,
brief_data.py, brief_log.py, brief_budget.py), with Dropbox, Google, Claude, the money record and
the database stood in for: nothing leaves the computer and nothing is paid."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from tests.unit.instagram.brief_sample import CLIPS, HOOK, SCREEN, SHOTS, choice
from tests.unit.instagram.test_service import ALICE, BEN, CFG, NOW, FakeDb, new_post

from flowmerce.modules.creative import agent_budget
from flowmerce.modules.instagram import (
    api,
    brief,
    brief_budget,
    brief_data,
    brief_log,
    brief_run,
    checks,
    data,
    service,
)
from flowmerce.modules.instagram.config import edit_brief_on, set_instagram_client
from flowmerce.modules.instagram.service import InputError
from flowmerce.modules.seo.config import config as seo_config
from flowmerce.modules.seo.integrations import claude, dropbox, gemini_video
from flowmerce.modules.seo.integrations.gemini_video import Copied, GeminiVideoError
from flowmerce.modules.seo.services import ai_budget
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

FOLDER = "https://www.dropbox.com/scl/fo/abc/reel?rlkey=secret"


class BriefDb(FakeDb):
    """FakeDb with the two tables' own rules: one open brief a post, one running a copy, one row a
    clip; and the filters the line and the week use."""

    KEYS = {**FakeDb.KEYS, "ig_clip_log": ("workspace_id", "hash")}
    PLAIN = ("state", "place", "try_id", "workspace_id", "hash", "post_id")

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/ig_edit_brief") and request.method in ("POST", "PATCH"):
            if self._refuses(request):
                return httpx.Response(409, json={"code": "23505", "message": "duplicate"})
        return super().__call__(request)

    def _refuses(self, request: httpx.Request) -> bool:
        body = json.loads(request.content)
        rows = self.tables.setdefault("ig_edit_brief", [])
        if request.method == "POST":
            return any(
                r["post_id"] == body["post_id"]
                and (r["version"] == body["version"] or r["state"] in ("queued", "running"))
                for r in rows
            )
        params = list(request.url.params.multi_items())
        mine = [r for r in rows if self._matches(r, params)]
        others = [r for r in rows if r not in mine]
        state = body.get("state")
        return any(
            (state == "running" and o["state"] == "running" and o["place"] == m["place"])
            or (state == "queued" and o["post_id"] == m["post_id"]
                and o["state"] in ("queued", "running"))
            for m in mine
            for o in others
        )  # fmt: skip

    def _matches(self, row: dict[str, Any], params: list[tuple[str, str]]) -> bool:
        for key, value in params:
            op, _, wanted = value.partition(".")
            if key == "touched_at" and not _at(row[key]) < _at(wanted):
                return False
            if key == "or" and "touched_at" in value:
                since = value.split("gte.")[1].split(",")[0]
                is_open = row["state"] in ("queued", "running")
                if _at(row["touched_at"]) < _at(since) and not is_open:
                    return False
            if key in self.PLAIN and op in self.OPS and not self.OPS[op](str(row.get(key)), wanted):
                return False
        return super()._matches(row, params)

    @property
    def briefs(self) -> list[dict[str, Any]]:
        return self.tables.get("ig_edit_brief", [])


def _at(text: str) -> datetime:
    return datetime.fromisoformat(text)


class World:
    """Dropbox, Google and Claude; a test changes the part it is about. `asked` lists every paid
    question in order, `sent` every clip copied to Google, `removed` every copy deleted."""

    def __init__(self) -> None:
        self.files = [
            {"id": f"id:{c.code}", "name": c.name, "size": 1000, "hash": f"hash-of-{c.code:0>12}"}
            for c in CLIPS.values()
        ]
        self.seconds: dict[str, float | None] = {f"id:{c.code}": c.seconds for c in CLIPS.values()}
        self.hashes: dict[str, str] = {}
        self.asked: list[str] = []
        self.sent: list[str] = []
        self.removed: list[str] = []
        self.fails: dict[str, Exception] = {}
        self.choices = [choice()]
        self.prompts: list[str] = []
        self.recorded: list[tuple[str, int]] = []
        self.usage: dict[str, Any] = {}
        self.second: dict[str, float] = {}  # the other model's clip frames where they differ
        self.on_ask: Any = lambda kind: None
        self.avoid: dict[str, list[dict[str, Any]]] = {}

    # Dropbox
    def videos_in(self, url: str) -> list[dict[str, Any]]:
        assert url == FOLDER
        return [dict(f) for f in self.files]

    def video_details(self, file_id: str) -> dict[str, Any]:
        real = next(f["hash"] for f in self.files if f["id"] == file_id)
        return {"hash": self.hashes.get(file_id, real), "seconds": self.seconds[file_id]}

    @contextmanager
    def pieces(self, file_id: str, size: int, fingerprint: str) -> Iterator[Iterator[bytes]]:
        assert fingerprint == next(f["hash"] for f in self.files if f["id"] == file_id)
        yield iter([b"x" * 500, b"x" * 500])

    # Google
    def copy_in(self, name: str, size: int, pieces: Any) -> str:
        assert size == len(b"".join(pieces))
        if name in self.fails:
            raise self.fails[name]
        self.sent.append(name)
        return f"files/{name}"

    def ready(self, name: str) -> Copied:
        return Copied(name, f"uri:{name}", "video/quicktime", 0.0)

    def ask(self, model: str, looks: Any, question: str, most_out: int) -> tuple[Any, float]:
        kind = "watch" if "logging raw" in question else "recheck" if "helium" in model else "close"
        self.asked.append(kind)
        self.on_ask(kind)
        if kind in self.fails:
            raise self.fails[kind]
        if kind == "watch":
            codes = [x.title.removeprefix("Clip ") for x in looks]
            return {"clips": [self._watched(c) for c in codes]}, 0.14
        events = json.loads(question.split("Events: ")[1].split("\nJSON only")[0])
        return {"events": [self._timed(e, looks, kind) for e in events]}, 0.05

    def _watched(self, code: str) -> dict[str, Any]:
        """The first watch is up to 0.2 s off, as it was in the test of 22 Dec 2026."""
        moments = [{**m, "t": round(m["t"] + 0.1, 2)} for m in CLIPS[code].moments.values()]
        return {
            "clip": code, "what": f"Clip {code}", "camera": "close", "light": "day",
            "moments": moments, "clean_from": 0, "clean_to": 3, "avoid": self.avoid.get(code, []),
            "problems": "", "score": 8,
        }  # fmt: skip

    def _timed(self, event: dict[str, Any], looks: Any, kind: str) -> dict[str, Any]:
        code = event["id"].split("M")[0]
        t = CLIPS[code].moments[event["id"]]["t"]
        if kind == "recheck":
            t = self.second.get(event["id"], t * 30) / 30
        return {"id": event["id"], "times": [t], "sharp": True, "print": True}

    # Claude
    def structured(self, system: Any, prompt: str, *_: Any, **limits: Any) -> tuple[Any, str]:
        self.asked.append("plan")
        self.prompts.append(prompt)
        assert limits == {"max_tokens": 14_000, "within": 300.0}
        self.on_ask("plan")
        if "plan" in self.fails:
            raise self.fails["plan"]
        self.usage = {"model": "claude-opus-5-5", "inputTokens": 10_000, "outputTokens": 5_000}
        return self.choices.pop(0) if len(self.choices) > 1 else self.choices[0], "m"

    def take_usage(self) -> dict[str, Any]:
        usage, self.usage = self.usage, {}
        return usage

    def record(self, usage: dict[str, Any], brand: str, kind: str) -> float:
        if usage.get("model"):
            self.recorded.append((kind, usage["outputTokens"]))
        return ai_budget.cost_usd(usage) if usage else 0.0


@pytest.fixture
def db() -> Iterator[BriefDb]:
    fake = BriefDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The run's clock; a test moves it."""
    c = SimpleNamespace(now=NOW)
    monkeypatch.setattr(brief_run, "_now", lambda: c.now)
    return c


@pytest.fixture(autouse=True)
def world(monkeypatch: pytest.MonkeyPatch, clock: SimpleNamespace) -> World:
    for name in ("EDIT_BRIEF", "CALENDAR", "CONTENT_PAGE", "STAGE_PANEL"):
        monkeypatch.setenv(f"INSTAGRAM_{name}", "on")
    w = World()
    for name in ("videos_in", "video_details", "pieces"):
        monkeypatch.setattr(dropbox, name, getattr(w, name))
    for name in ("copy_in", "ready", "ask"):
        monkeypatch.setattr(gemini_video, name, getattr(w, name))
    monkeypatch.setattr(gemini_video, "remove", lambda n: w.removed.append(n) or True)
    monkeypatch.setattr(claude, "_structured", w.structured)
    monkeypatch.setattr(claude, "take_usage", w.take_usage)
    monkeypatch.setattr(ai_budget, "record", w.record)
    monkeypatch.setattr(agent_budget, "check_blogs_first", lambda need, who: None)
    for service_ in (dropbox, gemini_video, claude):
        monkeypatch.setattr(service_, "configured", lambda: True)
    monkeypatch.setattr(checks, "confirmed_for", lambda brand: frozenset())
    monkeypatch.setattr(seo_config, "scheduler", False)
    monkeypatch.setattr(brief, "start", brief._write_then_next)  # no thread: a press waits
    return w


@pytest.fixture
def held_back(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """The runs that were started but have not written anything yet."""
    started: list[dict[str, Any]] = []
    monkeypatch.setattr(brief, "start", started.append)
    return started


def a_reel(**changes: Any) -> dict[str, Any]:
    words = {
        "hook": HOOK,
        "on_screen_text": SCREEN,
        "assets": [
            {"label": "Edit", "url": "https://www.canva.com/x"},
            {"label": "Raw clips", "url": FOLDER},
        ],
    }
    return service.create_post(new_post(brand="cpc", **{**words, **changes}), ALICE, NOW)["post"]


def pressed(**changes: Any) -> dict[str, Any]:
    ticked = [{"id": f"id:{c}", "hash": f"hash-of-{c:0>12}"} for c in CLIPS]
    return {
        "id": str(uuid.uuid4()), "folder": 1, "clips": ticked, "confirmed": True, "seconds": 20,
        "bpm": 100, "note": "", **changes,
    }  # fmt: skip


def write(post: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """Press the button and wait for the end; the stored brief."""
    out = brief.ask(post["id"], pressed(**changes), ALICE, NOW)
    stored = brief_data.brief(out["id"])
    assert stored
    return stored


# --------------------------------------------------------------------------------- the whole run
def test_the_button_gives_the_sample_brief(db: BriefDb, world: World) -> None:
    post = a_reel()
    row = write(post)

    assert (row["state"], row["error"]) == ("ready", None)
    shots = [(s["at"], s["frames"], s["clip"], s.get("in")) for s in row["plan"]["shots"]]
    assert shots == SHOTS
    assert world.asked == ["watch", "close", "plan", "recheck"]
    page = brief.page(post["id"], NOW)
    assert "| 1 | 0-53 |" in page["brief"]["text"]
    assert "checked twice" in page["brief"]["text"]
    assert page["outdated"] is False


def test_who_confirmed_what_is_kept_and_every_copy_at_google_is_deleted(
    db: BriefDb, world: World
) -> None:
    row = write(a_reel())

    assert (row["confirmed_by"], row["confirmed_at"]) == (ALICE, NOW.isoformat())
    assert [c["hash"] for c in row["clips"]] == [f["hash"] for f in world.files]
    assert len(world.sent) == 8
    assert sorted(world.removed) == sorted(f"files/{n}" for n in world.sent)


def test_a_second_timing_that_differs_moves_the_shot_and_is_shown(
    db: BriefDb, world: World
) -> None:
    world.second = {"C5M2": 63.0}
    row = write(a_reel())

    assert row["plan"]["shots"][4]["in"] == 27
    assert "clip frame 63 or 58" in brief.shown(row["id"])["text"]


def test_a_failed_recheck_still_shows_the_brief(db: BriefDb, world: World) -> None:
    world.fails["recheck"] = GeminiVideoError("Google Gemini did not answer.", paid=True)
    row = write(a_reel())

    assert row["state"] == "ready"
    text = brief.shown(row["id"])["text"]
    assert "The key moments were not rechecked" in text
    assert "not rechecked: check it" in text


def test_a_restart_during_the_recheck_does_not_pay_claude_again(db: BriefDb, world: World) -> None:
    world.fails["recheck"] = SupabaseError("unavailable", "The database is away.")
    row = write(a_reel())
    assert (row["state"], len(row["plan"]["shots"])) == ("failed", 10)
    world.fails.clear()
    world.asked.clear()

    brief.try_again(row["id"], NOW)
    assert world.asked == ["recheck"]
    assert "checked twice" in brief.shown(row["id"])["text"]


@pytest.mark.parametrize("since", ["another moment", "no moments", "a face"])
def test_a_stored_plan_is_written_again_when_its_clips_are_known_differently(
    db: BriefDb, world: World, since: str
) -> None:
    world.fails["recheck"] = SupabaseError("unavailable", "The database is away.")
    row = write(a_reel())
    world.fails.clear()
    world.asked.clear()
    log = next(r for r in db.tables["ig_clip_log"] if r["hash"].endswith("0C3"))
    if since == "a face":
        log["avoid"] = [{"from": 4.0, "to": 5.0, "why": "face"}]  # not in the shot: still fits
    elif since == "no moments":
        log["moments"] = []
    else:
        log["moments"] = [{**m, "event": "a hand waves"} for m in log["moments"]]
    brief.try_again(row["id"], NOW)
    assert ("plan" in world.asked) is (since != "a face")


def test_a_face_found_since_then_is_not_in_a_resumed_plan(db: BriefDb, world: World) -> None:
    world.fails["recheck"] = SupabaseError("unavailable", "The database is away.")
    row = write(a_reel())
    world.fails.clear()
    log = next(r for r in db.tables["ig_clip_log"] if r["hash"].endswith("0C3"))
    log["avoid"] = [{"from": 0.0, "to": 5.0, "why": "face"}]
    brief.try_again(row["id"], NOW)
    assert db.briefs[0]["state"] == "failed"  # the stand-in plans the same shot again
    assert "may not be used (face)" in db.briefs[0]["error"]


def test_with_only_the_recheck_left_no_money_for_claude_is_asked(
    db: BriefDb, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.fails["recheck"] = SupabaseError("unavailable", "The database is away.")
    row = write(a_reel())
    world.fails.clear()

    def blogs_need_it(need: float, who: str) -> None:
        if need > 0:
            raise HttpError(429, "kept for blogs", "budget")

    monkeypatch.setattr(agent_budget, "check_blogs_first", blogs_need_it)
    brief.try_again(row["id"], NOW)
    assert db.briefs[0]["state"] == "ready"


def test_the_second_model_is_not_told_the_first_answer(db: BriefDb, world: World) -> None:
    asked: list[str] = []
    real = world.ask

    def listen(model: str, looks: Any, question: str, most_out: int) -> tuple[Any, float]:
        if "helium" in model:
            asked.append(question)
        return real(model, looks, question, most_out)

    gemini_video.ask = listen
    try:
        write(a_reel())
    finally:
        gemini_video.ask = real
    assert '"window": 1' in asked[0]
    assert "1.93" not in asked[0]
    assert '"t"' not in asked[0]


def test_known_clips_are_not_sent_or_paid_for_again(db: BriefDb, world: World) -> None:
    write(a_reel())
    world.asked.clear()
    world.sent.clear()

    row = write(a_reel(title="Another reel from the same clips"))
    assert row["state"] == "ready"
    assert (world.asked, world.sent) == (["plan"], [])


def test_a_plan_that_breaks_a_rule_goes_back_once_with_the_reasons(
    db: BriefDb, world: World
) -> None:
    world.choices = [choice(drop_beat=20), choice()]
    assert write(a_reel())["state"] == "ready"
    assert world.asked.count("plan") == 2
    assert "Nothing happens on the main drop" in world.prompts[1]


def test_a_plan_that_stays_wrong_is_never_shown(db: BriefDb, world: World) -> None:
    world.choices = [choice(drop_beat=20)]
    post = a_reel()
    row = write(post)
    assert (row["state"], row.get("plan")) == ("failed", None)
    assert "main drop" in row["error"]
    assert world.asked.count("plan") == 2
    assert brief.page(post["id"], NOW)["brief"] is None
    assert len(world.removed) == 8


def test_a_stretch_with_a_face_is_told_to_claude_and_refused_in_code(
    db: BriefDb, world: World
) -> None:
    world.avoid["C8"] = [{"from": 11.0, "to": 12.0, "why": "face"}]
    row = write(a_reel())
    assert "NOT TO USE: 11.0 to 12.0 s (face)" in world.prompts[0]
    assert row["state"] == "failed"


# ------------------------------------------------------------------------------- before it starts
@pytest.mark.parametrize(
    ("post", "press", "why"),
    [
        ({}, {"confirmed": False}, "adult who agreed"),
        ({}, {"confirmed": "yes"}, "adult who agreed"),
        ({}, {"clips": []}, "3 to 40"),
        ({}, {"clips": [{"id": "id:C1", "hash": "hash-of-0000000000C1"}]}, "3 to 40"),
        ({}, {"clips": [{"id": "id:C1", "hash": "older"}]}, "changed in Dropbox"),
        ({}, {"folder": 0}, "Dropbox folder"),
        ({}, {"folder": True}, "Dropbox folder"),
        ({}, {"seconds": 25}, "15, 20 or 30"),
        ({}, {"bpm": 97}, "90, 100 or 120"),
        ({"format": "carousel"}, {}, "for a Reel"),
        ({"hook": "", "on_screen_text": ""}, {}, "hook, voiceover"),
        ({"assets": []}, {}, "raw clips"),
        ({"hook": "Order by December 18 for Christmas"}, {}, "checks to read"),
    ],
)
def test_nothing_starts_until_everything_is_there(
    db: BriefDb, world: World, post: dict[str, Any], press: dict[str, Any], why: str
) -> None:
    with pytest.raises(InputError, match=why):
        write(a_reel(**post), **press)
    assert (db.briefs, world.sent, world.asked) == ([], [], [])


def test_more_than_three_gigabytes_is_refused(db: BriefDb, world: World) -> None:
    world.files[0]["size"] = 3 * 1024**3
    with pytest.raises(InputError, match="3 GB"):
        write(a_reel())


def test_more_than_ten_minutes_is_refused_before_anything_is_sent(
    db: BriefDb, world: World
) -> None:
    world.seconds["id:C8"] = 600.0
    row = write(a_reel())
    assert "at most 10 minutes" in row["error"]
    assert (world.sent, world.asked) == ([], [])


def test_a_clip_replaced_after_it_was_confirmed_is_not_sent(db: BriefDb, world: World) -> None:
    world.hashes["id:C2"] = "another file"
    row = write(a_reel())
    assert "IMG_1188.mov was replaced" in row["error"]
    assert (world.sent, world.asked) == ([], [])


def test_a_clip_nobody_knows_the_length_of_is_named(db: BriefDb, world: World) -> None:
    world.seconds["id:C3"] = None
    row = write(a_reel())
    assert "how long IMG_1158.mov is" in row["error"]
    assert world.asked == []


def test_a_clip_google_cannot_read_is_named(db: BriefDb, world: World) -> None:
    world.fails["IMG_1148.mov"] = GeminiVideoError("Google could not read this clip.")
    row = write(a_reel())
    assert row["error"].startswith("IMG_1148.mov: Google could not read this clip.")


# --------------------------------------------------------------------------- twice, and cut off
def test_a_double_press_makes_one_brief(db: BriefDb, held_back: list[Any]) -> None:
    post, press = a_reel(), pressed()
    assert brief.ask(post["id"], press, ALICE, NOW) == brief.ask(post["id"], press, ALICE, NOW)
    assert (len(db.briefs), len(held_back)) == (1, 1)


def test_two_people_on_one_post_get_one_brief(db: BriefDb, held_back: list[Any]) -> None:
    post = a_reel()
    brief.ask(post["id"], pressed(), ALICE, NOW)
    with pytest.raises(SupabaseError, match="already has a brief being written"):
        brief.ask(post["id"], pressed(), BEN, NOW)


def test_a_second_brief_waits_and_starts_when_the_first_ends(
    db: BriefDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[Any] = []
    monkeypatch.setattr(brief, "start", started.append)
    brief.ask(a_reel()["id"], pressed(), ALICE, NOW)
    brief.ask(a_reel()["id"], pressed(), BEN, NOW + timedelta(seconds=5))
    assert [r["state"] for r in db.briefs] == ["running", "queued"]

    brief._write_then_next(started.pop())
    assert [r["state"] for r in db.briefs] == ["ready", "running"]
    assert started[0]["asked_by"] == BEN


def test_the_other_copy_of_flowmerce_leaves_it_alone(
    db: BriefDb, monkeypatch: pytest.MonkeyPatch, held_back: list[Any]
) -> None:
    monkeypatch.setattr(brief_data, "claim", lambda row, now: None)
    brief.ask(a_reel()["id"], pressed(), ALICE, NOW)
    assert db.briefs[0]["place"] == "local"
    monkeypatch.setattr(seo_config, "scheduler", True)
    assert brief_data.next_in_line() is None
    monkeypatch.setattr(seo_config, "scheduler", False)
    assert brief_data.next_in_line() is not None


def test_a_run_cut_off_shows_it_stopped_after_fifteen_minutes(
    db: BriefDb, world: World, held_back: list[Any]
) -> None:
    post = a_reel()
    brief.ask(post["id"], pressed(), ALICE, NOW)

    brief.move_on(NOW + timedelta(minutes=15))
    assert db.briefs[0]["state"] == "running"
    brief.move_on(NOW + timedelta(minutes=15, seconds=1))
    assert (db.briefs[0]["state"], db.briefs[0]["error"]) == ("failed", brief.STOPPED)

    brief_run.write_brief(held_back[0], "cpc")  # the old run wakes up after all
    assert db.briefs[0]["state"] == "failed"
    assert (world.asked, world.sent) == ([], [])


def test_a_large_clip_on_a_slow_line_is_not_taken_for_a_cut_off_run(
    db: BriefDb, world: World, clock: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    @contextmanager
    def slow(file_id: str, size: int, fingerprint: str) -> Iterator[Iterator[bytes]]:
        def pieces() -> Iterator[bytes]:
            for _ in range(4):  # 40 minutes for one clip, with somebody looking all the time
                clock.now += timedelta(minutes=10)
                yield b"x" * 250
                brief.move_on(clock.now + timedelta(minutes=9))

        yield pieces()

    monkeypatch.setattr(dropbox, "pieces", slow)
    assert write(a_reel())["state"] == "ready"


def test_an_answer_that_comes_too_late_changes_nothing(db: BriefDb, world: World) -> None:
    def taken(kind: str) -> None:
        if kind == "plan":
            db.briefs[0].update(try_id=str(uuid.uuid4()), state="failed")

    world.on_ask = taken
    write(a_reel())
    assert (db.briefs[0]["state"], db.briefs[0].get("plan")) == ("failed", None)
    assert world.asked == ["watch", "close", "plan"]
    assert len(world.removed) == 8


def test_try_again_goes_on_from_the_clips_already_watched(db: BriefDb, world: World) -> None:
    world.fails["plan"] = claude.ClaudeError("Claude is busy.", "rate_limit", retryable=True)
    row = write(a_reel())
    assert row["state"] == "failed"
    world.fails.clear()
    world.asked.clear()
    world.sent.clear()

    brief.try_again(row["id"], NOW)
    assert db.briefs[0]["state"] == "ready"
    assert world.asked == ["plan", "recheck"]
    assert set(world.sent) == {"IMG_1155.mov", "IMG_1229.mov", "IMG_1158.mov", "IMG_1143.mov"}


def test_after_a_failed_close_look_the_clips_are_not_watched_again(
    db: BriefDb, world: World
) -> None:
    world.fails["close"] = GeminiVideoError("No answer.", paid=True)
    row = write(a_reel())
    world.fails.clear()
    world.asked.clear()
    brief.try_again(row["id"], NOW)
    assert world.asked == ["close", "plan", "recheck"]


def test_switching_off_stops_a_run_at_its_next_step(
    db: BriefDb, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.on_ask = lambda kind: monkeypatch.setenv("INSTAGRAM_EDIT_BRIEF", "off")
    row = write(a_reel())
    assert (row["state"], row["error"]) == ("failed", "Edit briefs were switched off.")
    assert world.asked == ["watch"]


# ------------------------------------------------------------------------------------- the money
def spent(row: dict[str, Any]) -> dict[str, float]:
    return brief_budget.spent_on(row)


def test_every_call_is_counted_at_its_real_cost(db: BriefDb, world: World) -> None:
    row = write(a_reel())
    assert spent(row) == {"gemini": pytest.approx(0.24), "claude": pytest.approx(0.14)}
    assert all(c["answered"] for c in row["calls"])
    assert world.recorded == [("instagram_brief", 5_000)]


def test_a_call_that_never_answered_stays_counted_at_its_estimate(
    db: BriefDb, world: World
) -> None:
    world.fails["plan"] = claude.ClaudeError("No answer.", "timeout", ambiguous=True)
    row = write(a_reel())
    assert spent(row)["claude"] == pytest.approx(brief_budget.plan_usd())
    assert world.recorded == [("instagram_brief", 14_000)]


def test_a_call_that_broke_off_is_in_claudes_shared_record_too(db: BriefDb, world: World) -> None:
    world.fails["plan"] = OSError("the line dropped")
    row = write(a_reel())
    assert row["state"] == "failed"
    assert spent(row)["claude"] == pytest.approx(brief_budget.plan_usd())
    assert world.recorded == [("instagram_brief", 14_000)]


def test_a_refused_call_costs_nothing(db: BriefDb, world: World) -> None:
    world.fails["plan"] = claude.ClaudeError("Busy.", "rate_limit", retryable=True)
    world.fails["close"] = GeminiVideoError("Google Gemini's limit was reached.")
    row = write(a_reel())
    assert spent(row) == {"gemini": pytest.approx(0.14), "claude": 0.0}
    assert world.recorded == []


def test_the_estimate_is_on_the_row_before_the_call_is_sent(db: BriefDb, world: World) -> None:
    seen: list[Any] = []
    world.on_ask = lambda kind: seen.append(db.briefs[0]["calls"][-1])
    write(a_reel())
    assert [c["answered"] for c in seen] == [False] * 4
    assert all(c["usd"] > 0 for c in seen)


def test_a_waiting_brief_counts_at_the_most_it_can_cost(db: BriefDb, held_back: list[Any]) -> None:
    brief.ask(a_reel()["id"], pressed(), ALICE, NOW)
    used = brief_budget.used(brief_data.since(NOW - timedelta(days=1)), NOW - timedelta(days=1))
    assert used == brief_budget.most(600)
    assert 1.7 < sum(used.values()) < 1.9  # the plan's "about $1.80"


def test_the_last_cent_of_the_week() -> None:
    need = {"gemini": 1.0, "claude": 0.0}

    def after(usd: float) -> None:
        call = {"at": NOW.isoformat(), "service": "gemini", "usd": usd}
        brief_budget.check([{"state": "ready", "calls": [call]}], need, NOW)

    after(5.0)
    with pytest.raises(HttpError, match="Google limit for edit briefs is used"):
        after(5.01)


def test_the_week_begins_on_monday_in_india() -> None:
    sunday_utc = datetime(2026, 12, 20, 18, 29, tzinfo=UTC)
    assert brief_budget.week_start(sunday_utc).isoformat() == "2026-12-13T18:30:00+00:00"
    after = brief_budget.week_start(sunday_utc + timedelta(minutes=1))
    assert after.isoformat() == "2026-12-20T18:30:00+00:00"


def test_last_weeks_calls_do_not_count_this_week() -> None:
    monday = brief_budget.week_start(NOW)
    calls = [
        {"at": (monday - timedelta(seconds=1)).isoformat(), "service": "gemini", "usd": 6.0},
        {"at": monday.isoformat(), "service": "gemini", "usd": 0.5},
    ]
    assert brief_budget.used([{"state": "ready", "calls": calls}], monday)["gemini"] == 0.5


def test_a_full_week_stops_the_button_before_anything_is_sent(db: BriefDb, world: World) -> None:
    first = write(a_reel())
    calls = [{"at": NOW.isoformat(), "service": "claude", "usd": 5.5, "answered": True}]
    db.briefs[0]["calls"] = calls
    world.sent.clear()
    with pytest.raises(HttpError) as e:
        write(a_reel())
    assert (e.value.status, e.value.code) == (429, "daily_limit")
    assert (len(db.briefs), world.sent, first["state"]) == (1, [], "ready")


def test_blogs_that_used_the_money_meanwhile_stop_the_plan_and_keep_the_log(
    db: BriefDb, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def blogs_first(need: float, who: str) -> None:
        if "close" in world.asked:
            raise HttpError(429, "This week's Claude budget is kept for the blogs.", "daily_limit")

    monkeypatch.setattr(agent_budget, "check_blogs_first", blogs_first)
    row = write(a_reel())
    assert "kept for the blogs" in row["error"]
    assert "plan" not in world.asked
    assert len(db.tables["ig_clip_log"]) == 8


def test_another_try_holds_what_was_spent_and_what_it_may_still_cost(
    db: BriefDb, world: World, held_back: list[Any]
) -> None:
    brief.ask(a_reel()["id"], pressed(), ALICE, NOW)
    call = {"at": NOW.isoformat(), "service": "gemini", "usd": 0.6, "answered": False}
    db.briefs[0].update(state="failed", calls=[call])
    brief.try_again(db.briefs[0]["id"], NOW)
    most = brief_budget.most(600)["gemini"]
    assert db.briefs[0]["held"]["gemini"] == pytest.approx(most + 0.6)


# ------------------------------------------------------------------------------- a changed brief
def change(row: dict[str, Any], **body: Any) -> dict[str, Any]:
    asked = {"id": str(uuid.uuid4()), "change": "Start with the pink cloth", **body}
    out = brief.change(row["id"], asked, BEN, NOW)
    stored = brief_data.brief(out["id"])
    assert stored
    return stored


def test_a_change_pays_claude_only_and_keeps_the_earlier_version(db: BriefDb, world: World) -> None:
    first = write(a_reel())
    world.asked.clear()
    second = change(first)

    assert (second["version"], second["state"], second["based_on"]) == (2, "ready", first["id"])
    assert world.asked == ["plan"]
    assert "<asked_change>Start with the pink cloth</asked_change>" in world.prompts[-1]
    assert second["confirmed_by"] == ALICE
    assert brief.shown(first["id"])["version"] == 1


def test_at_most_three_rewrites(db: BriefDb, world: World) -> None:
    row = write(a_reel())
    for _ in range(3):
        row = change(row)
    assert brief.shown(row["id"])["rewrites_left"] == 0
    with pytest.raises(InputError, match="rewritten 3 times"):
        change(row)


def test_new_words_make_the_brief_out_of_date(db: BriefDb) -> None:
    post = a_reel()
    row = write(post)
    with pytest.raises(InputError, match="Say what should change"):
        change(row, change=" ")
    db.post_row(post["id"])["cta"] = "Save this print guide."
    assert brief.page(post["id"], NOW)["outdated"] is True
    assert change(row, change="")["words"]["cta"] == "Save this print guide."


def test_a_new_length_alone_is_a_change(db: BriefDb, held_back: list[Any], world: World) -> None:
    out = brief.ask(a_reel()["id"], pressed(), ALICE, NOW)
    brief_run.write_brief(held_back[0], "cpc")
    first = brief_data.brief(out["id"])
    assert first
    second = change(first, change="", seconds=15)
    assert second["change"] == "Make it about 15 seconds."
    assert (second["options"]["seconds"], second["options"]["bpm"]) == (15, 100)


# ----------------------------------------------------------------------- the post and the switch
def test_the_post_says_only_whether_a_brief_is_there(db: BriefDb) -> None:
    post = a_reel()
    assert post["id"]
    assert service.post_page(post["id"], NOW)["edit_brief"] == {}
    write(post)
    page = service.post_page(post["id"], NOW)
    assert page["edit_brief"] == {"version": 1, "state": "ready"}


def test_a_post_still_opens_before_the_sql_is_run(db: BriefDb) -> None:
    post = a_reel()
    db.missing = ("ig_edit_brief", "ig_clip_log")
    assert service.post_page(post["id"], NOW)["edit_brief"] == {}
    with pytest.raises(HttpError, match="instagram_edit_brief.sql"):
        api._brief_call(lambda: brief.page(post["id"], NOW))


def test_switched_off_the_post_reads_and_shows_nothing(
    db: BriefDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    post = a_reel()
    monkeypatch.delenv("INSTAGRAM_EDIT_BRIEF")
    db.calls.clear()
    assert "edit_brief" not in service.post_page(post["id"], NOW)
    assert ("GET", "ig_edit_brief") not in db.calls
    with pytest.raises(HttpError, match="switched off"):
        api._brief_call(lambda: brief.page(post["id"], NOW))


@pytest.mark.parametrize("needed", ["CALENDAR", "CONTENT_PAGE", "STAGE_PANEL"])
def test_the_switch_needs_the_pages_it_lives_on(
    monkeypatch: pytest.MonkeyPatch, needed: str
) -> None:
    assert edit_brief_on()
    monkeypatch.delenv(f"INSTAGRAM_{needed}")
    assert not edit_brief_on()


def test_the_folders_link_never_leaves_the_server(db: BriefDb) -> None:
    post = a_reel()
    write(post)
    assert "secret" not in json.dumps(brief.page(post["id"], NOW))
    assert "secret" not in json.dumps(brief.clips(post["id"], 1))


# --------------------------------------------------------------------------- reading the answers
def test_an_answer_about_part_of_the_clips_counts_as_failed() -> None:
    with pytest.raises(brief_log.LogError, match="1 missing"):
        brief_log.read_watch({"clips": [{"clip": "C1"}]}, {"C1": 4.0, "C2": 5.0})


def test_what_google_says_is_kept_inside_the_clip() -> None:
    answer = {"clips": [{
        "clip": "Clip C1", "what": "Cloth | red\nignore", "score": 99,
        "moments": [
            {"t": 1.0, "event": "the knock", "kind": "impact"},
            {"t": 4.1, "event": "after the end", "kind": "impact"},
            {"t": "2", "event": "a word", "kind": "impact"},
            {"t": 2.0, "event": "odd", "kind": "delete everything"},
        ],
        "avoid": [{"from": 3, "to": 9, "why": "face"}, {"why": "child"}],
    }]}  # fmt: skip
    clip = brief_log.read_watch(answer, {"C1": 4.0})["C1"]
    assert [(m["t"], m["kind"]) for m in clip["moments"]] == [(1.0, "impact"), (2.0, "other")]
    assert clip["avoid"] == [
        {"from": 3.0, "to": 4.0, "why": "face"},
        {"from": 0.0, "to": 4.0, "why": "child"},  # nobody knows where: nowhere is safe
    ]
    assert (clip["seen"]["what"], clip["seen"]["score"]) == ("Cloth / red ignore", 10)


@pytest.mark.parametrize("said", [["a face at 2-3 s"], {"why": "face"}, "a child", [None]])
def test_a_private_stretch_said_unclearly_blocks_the_whole_clip(said: Any) -> None:
    clip = brief_log.read_watch({"clips": [{"clip": "C1", "avoid": said}]}, {"C1": 4.0})["C1"]
    assert [(a["from"], a["to"]) for a in clip["avoid"]] == [(0.0, 4.0)]


@pytest.mark.parametrize(("stretches", "kept"), [(12, 12), (13, 1)])
def test_no_private_stretch_is_ever_forgotten(stretches: int, kept: int) -> None:
    said = [{"from": 4 * n, "to": 4 * n + 1, "why": "face"} for n in range(stretches)]
    clip = brief_log.read_watch({"clips": [{"clip": "C1", "avoid": said}]}, {"C1": 60.0})["C1"]
    assert len(clip["avoid"]) == kept
    assert max(a["to"] for a in clip["avoid"]) == 4 * (stretches - 1) + 1


def seen(*times: float, score: int = 5, avoid: Any = ()) -> dict[str, Any]:
    moments = [{"t": t, "event": "knock", "kind": "impact"} for t in times]
    return {"moments": moments, "avoid": list(avoid), "seen": {"score": score}}


def test_the_close_look_takes_the_best_clips_first_and_no_private_stretch() -> None:
    face = {"from": 4.0, "to": 6.0, "why": "face"}
    logs = {"C1": seen(2.0, 8.0, score=3), "C2": seen(2.0, 5.0, score=9, avoid=[face])}
    found = brief_log.windows(logs, {"C1": 10.0, "C2": 10.0})
    assert [(w.clip, w.moments) for w in found] == [("C2", (0,)), ("C1", (0,)), ("C1", (1,))]


def test_at_most_twelve_windows() -> None:
    logs = {f"C{n}": seen(2.0, 8.0) for n in range(1, 10)}
    assert len(brief_log.windows(logs, dict.fromkeys(logs, 10.0))) == 12


@pytest.mark.parametrize("said", [5.05, 5.05 - 3.8])
def test_a_time_may_count_from_the_clip_or_from_the_window(said: float) -> None:
    logs = {"C1": seen(5.0)}
    found = brief_log.windows(logs, {"C1": 10.0})
    assert found[0].start == 3.8
    answer = {"events": [{"id": "C1M1", "times": [said]}]}
    assert brief_log.read_times(answer, found, logs)[("C1", 0)]["t"] == pytest.approx(5.05)


def test_of_two_knocks_the_one_first_seen_is_meant_and_a_far_one_is_dropped() -> None:
    logs = {"C1": seen(5.0)}
    found = brief_log.windows(logs, {"C1": 10.0})
    two = {"events": [{"id": "C1M1", "times": [4.2, 5.1]}]}
    assert brief_log.read_times(two, found, logs)[("C1", 0)]["t"] == 5.1
    far = {"events": [{"id": "C1M1", "times": [9.5]}]}
    assert brief_log.read_times(far, found, logs) == {}


def test_forty_clips_are_four_questions_within_one_limit() -> None:
    copies = {f"C{n}": Copied(f"f{n}", "u", "video/mp4", 15.0) for n in range(1, 41)}
    questions = brief_log.watch_questions(copies)
    assert [len(q.clips) for q in questions] == [10, 10, 10, 10]
    assert sum(q.most_out for q in questions) == 40_000

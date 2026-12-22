"""The Monday ideas end to end (instagram/engine.py and its engine_* files) against the in-memory
database: when a read runs and what stops it, what is stored, what a failed read leaves, two copies
at once, and approve, change and pass. Claude, the web and the money are stood in for; nothing
leaves the computer."""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from tests.unit.instagram.test_service import ALICE, BEN, CFG, CPC, NOW, RIDHI, WORKSPACE, FakeDb

from flowmerce.modules.creative import agent_budget
from flowmerce.modules.cro.homepage_read import FileRead
from flowmerce.modules.instagram import (
    api,
    checks,
    data,
    engine,
    engine_budget,
    engine_data,
    engine_ideas,
    engine_inputs,
    engine_study,
    service,
)
from flowmerce.modules.instagram.config import content_engine_on, set_instagram_client
from flowmerce.modules.instagram.service import InputError
from flowmerce.modules.seo.integrations import claude
from flowmerce.modules.seo.integrations.claude_search import SearchAnswer
from flowmerce.modules.seo.services import ai_budget
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

MONDAY_8 = datetime(2026, 12, 21, 2, 30, tzinfo=UTC)  # Monday 21 Dec 2026, 8:00 in India
TREND_PAGE, BRAND_PAGE = "https://trends.example/suppers", "https://brands.example/video"
PAGES = {
    TREND_PAGE: "Hosts told us they plan smaller suppers at home this winter season.",
    BRAND_PAGE: "Most brands open their video on the finished table and then lay it.",
}
UNLIKE = (
    "Napkins folded wrong", "Quilt corner turned back", "Pillow swap before guests",
    "Runner over bare wood", "Towels drying outside", "Apron pockets emptied",
    "Placemats stacked by colour", "Ironing tricks nobody taught", "Breakfast tray upstairs",
)  # fmt: skip


OTHERS = (
    "Lemon stain rescue", "Hammock under the maple", "Ladder shelf styling", "Birthday candles",
    "Moving house boxes", "Rainy porch reading", "Market flowers sorted", "Cat steals the chair",
    "Grandma jam jars",
)  # fmt: skip


class EngineDb(FakeDb):
    """FakeDb that also understands the engine's filters: is.null, not.in and the or/and trees; a
    read of the engine's tables answers only the columns it asked for, as PostgREST does."""

    KEYS = {**FakeDb.KEYS, "ig_idea": ("id",)}
    DEFAULTS = {
        **FakeDb.DEFAULTS,
        "ig_idea": {"version": 1, "archived": False, "engine_state": None, "post_id": None},
    }
    PLAIN = ("engine_state", "store_id", "try_id", "week")
    reading = False

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.reading = request.method == "GET"
        if request.method == "POST" and request.url.path.endswith("/ig_research"):
            weeks = {r["week"] for r in self.tables.get("ig_research", [])}
            if f'"{next(iter(weeks), "none")}"'.encode() in request.content:
                self.calls.append(("POST", "ig_research"))
                return httpx.Response(409, json={"code": "23505", "message": "duplicate"})
        return super()._answer(request)

    def _shaped(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        if self.reading and table in ("ig_idea", "ig_research"):
            return {c: row.get(c) for c in self.select.split(",")}
        shaped = super()._shaped(table, row)
        if self._reads_owed_packs:
            shaped["pack"] = self.row_of("ig_pack", row["id"])
        return shaped

    @property
    def _reads_owed_packs(self) -> bool:
        return self.reading and "pack:ig_pack(" in self.select

    def row_of(self, table: str, post_id: str) -> dict[str, Any] | None:
        """The one row a post has in a table; None when it has none."""
        return next((r for r in self.tables.get(table, []) if r["post_id"] == post_id), None)

    def _matches(self, row: dict[str, Any], params: list[tuple[str, str]]) -> bool:
        trees = [f"{k}{v}" if k == "or" else v[1:-1] for k, v in params if k in ("or", "and")]
        plain = [f"{k}.{v}" for k, v in params if k in self.PLAIN or v.startswith("not.in")]
        if self._reads_owed_packs:
            days = [v.split(".", 1) for k, v in params if k == "publish_day"]
            in_time = all(self.OPS[op](row["publish_day"], day) for op, day in days)
            if not in_time or not self.row_of("ig_script", row["id"]):
                return False
        return super()._matches(row, params) and all(self._holds(row, t) for t in trees + plain)

    def _holds(self, row: dict[str, Any], tree: str) -> bool:
        kind, inside = re.match(r"(or|and)?\(?(.*)", tree, re.S).groups()  # type: ignore[union-attr]
        if kind and tree[len(kind)] == "(":
            parts = re.findall(r"(?:or|and)\([^()]*\)|[^,()]+(?:\([^()]*\))?", inside[:-1])
            return (any if kind == "or" else all)(self._holds(row, p) for p in parts)
        column, op, wanted = tree.split(".", 2)
        have = None if row.get(column) is None else str(row[column])
        if op == "not":
            return have not in wanted.removeprefix("in.").strip("()").split(",")
        if op == "in":
            return have in wanted.strip("()").split(",")
        if op == "neq":
            return have is not None and have != wanted
        return have is None if op == "is" else have == wanted

    def ideas(self, store: dict[str, Any], state: str) -> list[dict[str, Any]]:
        rows = self.tables.get("ig_idea", [])
        return [r for r in rows if r["store_id"] == store["id"] and r["engine_state"] == state]

    @property
    def week(self) -> dict[str, Any]:
        (row,) = self.tables["ig_research"]
        return row


class FakeClaude:
    """What Claude answers in a read; a test changes the parts it is about."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.prompts: list[Any] = []
        self.fails: dict[str, Exception] = {}
        self.ideas = {"ridhi": [written(t) for t in UNLIKE], "cpc": [written(t) for t in OTHERS]}
        self.quote = "they plan smaller suppers at home this winter"

    def search(self, prompt: str, searches: int) -> SearchAnswer:
        kind = "trends" if "table setting" in prompt else "brands"
        self._ask(kind, prompt)
        page = TREND_PAGE if kind == "trends" else BRAND_PAGE
        return SearchAnswer(f"1. Found. {page}", {page: "A page"}, [page])

    def structured(self, system: Any, prompt: Any, *_: Any, **__: Any) -> tuple[Any, str]:
        if "<brand_notes>" in str(prompt):
            self._ask("findings", prompt)
            return {"findings": self._found(str(prompt))}, "m"
        self._ask("ideas", [system, prompt])
        store = "ridhi" if "Ridhi" in str(system).split("a small online store")[0] else "cpc"
        return {"ideas": self.ideas[store]}, "m"

    def _found(self, prompt: str) -> list[dict[str, str]]:
        codes = {url: code for code, url in re.findall(r'id="(\w+)" address="([^"]+)"', prompt)}
        trend = {"kind": "trend", "name": "Smaller suppers", "what": "Hosts plan smaller suppers"}
        pattern = {"kind": "pattern", "name": "Table first", "what": "They open on the table"}
        return [
            {**trend, "page": codes.get(TREND_PAGE, "none"), "quote": self.quote},
            {**pattern, "page": codes.get(BRAND_PAGE, "none"),
             "quote": "brands open their video on the finished table"},
        ]  # fmt: skip

    def _ask(self, kind: str, prompt: Any) -> None:
        self.asked.append(kind)
        self.prompts.append(prompt)
        if kind in self.fails:
            raise self.fails[kind]


def written(title: str, **changes: Any) -> dict[str, Any]:
    return {
        "title": title, "format": "reel", "purpose": "inspirational", "who_for": "A US host",
        "why_now": "Hosts plan smaller suppers.", "trend_ids": ["T1"], "pattern_id": "B1",
        "figure_id": "F1", "what_happens": f"{title} on camera", "difference": "Nothing is staged.",
        "product_codes": ["P1"], **changes,
    }  # fmt: skip


@pytest.fixture
def db() -> Iterator[EngineDb]:
    fake = EngineDb()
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
def ai(monkeypatch: pytest.MonkeyPatch) -> FakeClaude:
    """Claude, the web, the shop and the money, all stood in for. Each call costs 25 cents."""
    fake = FakeClaude()
    monkeypatch.setattr(claude, "configured", lambda: True)
    monkeypatch.setattr(claude, "_structured", fake.structured)
    monkeypatch.setattr(engine_study, "search_us", fake.search)
    monkeypatch.setattr(
        engine_study, "read_file", lambda url: FileRead("read", url, "", f"<p>{PAGES[url]}</p>")
    )
    monkeypatch.setattr(engine_budget, "check", lambda kinds, promised=0.0: None)
    monkeypatch.setattr(engine_budget, "record", lambda brand, kind: 0.25)
    monkeypatch.setattr(engine_budget, "state", dict)
    monkeypatch.setattr(engine_inputs, "guide", lambda brand: f"The guide of {brand}")
    monkeypatch.setattr(engine_inputs, "similar_brands", lambda notes: ["Garnet Hill"])
    monkeypatch.setattr(
        engine_inputs, "figures", lambda b, now, notes: ({"F1": "Vine Cloth: 41 sold"}, [])
    )
    cloth = {"id": "vine", "title": "Vine Cloth", "photo": "https://cdn.example/vine.jpg"}
    monkeypatch.setattr(engine_inputs, "products", lambda b, best, week: {"P1": cloth})
    monkeypatch.setattr(checks, "confirmed_for", lambda brand: frozenset())
    return fake


def read(now: datetime = NOW, by: str = ALICE) -> None:
    """One whole read, without waiting for a thread."""
    monday = engine.monday_of(now)
    claimed = engine_data.claim_week(
        engine_data.week(WORKSPACE, monday), WORKSPACE, monday, by, now
    )
    assert claimed
    engine.read_week(claimed, now)


def shown(brand: str = "all", now: datetime = NOW) -> dict[str, Any]:
    part: dict[str, Any] = engine_ideas.content_page(brand, now)["ideas"]["engine"]
    return part


# ----------------------------------------------------------------------------- when a read is due
def test_the_week_is_named_by_its_monday_in_india() -> None:
    late_sunday_utc = datetime(2026, 12, 20, 19, 0, tzinfo=UTC)  # already Monday in India
    assert engine.monday_of(late_sunday_utc).isoformat() == "2026-12-21"
    assert engine.monday_of(late_sunday_utc - timedelta(hours=1)).isoformat() == "2026-12-14"


def test_the_first_read_is_due_from_monday_eight_and_later_in_a_missed_week() -> None:
    assert not engine.is_due(None, MONDAY_8 - timedelta(minutes=1))
    assert engine.is_due(None, MONDAY_8)
    assert engine.is_due(None, MONDAY_8 + timedelta(days=6))


def week_row(state: str, tries: int = 1, ago: timedelta = timedelta(0)) -> dict[str, Any]:
    return {"state": state, "tries": tries, "started_at": (MONDAY_8 - ago).isoformat()}


def test_a_failed_week_is_tried_again_after_six_hours_three_times_at_most() -> None:
    six = timedelta(hours=6)
    assert not engine.is_due(week_row("failed", ago=six - timedelta(minutes=1)), MONDAY_8)
    assert engine.is_due(week_row("failed", 2, six), MONDAY_8)
    assert not engine.is_due(week_row("failed", 3, six), MONDAY_8)
    assert not engine.is_due(week_row("ready", ago=six), MONDAY_8)


def test_a_read_that_was_cut_off_counts_as_failed_not_as_running() -> None:
    assert engine.is_running(week_row("running", ago=timedelta(minutes=34)), MONDAY_8)
    cut_off = week_row("running", ago=timedelta(hours=7))
    assert not engine.is_running(cut_off, MONDAY_8) and engine.is_due(cut_off, MONDAY_8)


# ------------------------------------------------------------------------------------ the read
def test_a_read_stores_eight_checked_ideas_a_store_with_their_proof(db: EngineDb) -> None:
    read()
    for store in (RIDHI, CPC):
        ideas = db.ideas(store, "proposed")
        assert len(ideas) == 8
        assert len({i["proposed_day"] for i in ideas}) == 8  # one a day
    one = db.ideas(RIDHI, "proposed")[0]
    assert one["own_figure"] == "Vine Cloth: 41 sold" and one["pattern"] == "They open on the table"
    assert [(s["kind"], s["url"]) for s in one["sources"]] == [
        ("trend", TREND_PAGE), ("pattern", BRAND_PAGE),
    ]  # fmt: skip
    assert one["products"] == [{"id": "vine", "title": "Vine Cloth"}]
    assert db.week["state"] == "ready" and db.week["cost_usd"] == 1.25  # five calls


def test_the_second_store_is_told_the_first_ones_ideas(db: EngineDb, ai: FakeClaude) -> None:
    read()
    assert ai.asked == ["trends", "brands", "findings", "ideas", "ideas"]
    assert "Napkins folded wrong" in str(ai.prompts[-1])
    assert "Napkins folded wrong" not in str(ai.prompts[-2])


def test_the_second_store_never_gets_the_first_ones_idea_again(
    db: EngineDb, ai: FakeClaude
) -> None:
    ai.ideas["cpc"] = [ai.ideas["ridhi"][0], *ai.ideas["cpc"][:2]]
    read()
    assert [i["title"] for i in db.ideas(CPC, "proposed")] == list(OTHERS[:2])


def test_a_retry_starts_from_the_study_already_paid_for(db: EngineDb, ai: FakeClaude) -> None:
    ai.fails = {"brands": claude.ClaudeError("busy", "server"),
                "ideas": claude.ClaudeError("Claude is busy.", "server")}  # fmt: skip
    read()
    assert db.week["state"] == "failed"
    ai.asked, ai.fails = [], {}
    for idea in ai.ideas["ridhi"] + ai.ideas["cpc"]:
        idea["pattern_id"] = ""
    read()
    assert ai.asked == ["ideas", "ideas"] and db.week["state"] == "ready"
    assert db.ideas(CPC, "proposed")[0]["sources"][0]["url"] == TREND_PAGE
    assert [n for n in db.week["notes"] if "similar brands" in n] == [
        "The study of similar brands did not work this week."
    ]


def test_reading_again_after_a_finished_week_studies_the_web_afresh(
    db: EngineDb, ai: FakeClaude
) -> None:
    read()
    ai.asked, ai.fails = [], {"trends": claude.ClaudeError("busy", "server")}
    read()
    assert ai.asked == ["trends"]
    ai.asked, ai.fails = [], {}
    read()  # the try after that failure must not fall back on the older study either
    assert ai.asked[0] == "trends"


def test_a_read_whose_week_was_taken_over_stops_before_its_next_paid_call(
    db: EngineDb, ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = ai.structured

    def taken_over_meanwhile(system: Any, prompt: Any, *a: Any, **k: Any) -> tuple[Any, str]:
        answer = asked(system, prompt)
        if ai.asked[-1] == "ideas":
            db.week["try_id"] = str(uuid.uuid4())
        return answer

    monkeypatch.setattr(claude, "_structured", taken_over_meanwhile)
    read()
    assert ai.asked.count("ideas") == 1 and db.tables.get("ig_idea", []) == []
    assert db.week["state"] == "running"


def test_a_finding_its_page_does_not_say_never_reaches_an_idea(
    db: EngineDb, ai: FakeClaude
) -> None:
    ai.quote = "everyone in America now buys block print"
    ai.ideas = {"ridhi": [written(t, figure_id="") for t in UNLIKE], "cpc": []}
    read()
    assert db.week["state"] == "failed" and "passed the checks" in db.week["error"]
    assert db.tables.get("ig_idea", []) == []


def test_a_page_that_refuses_to_be_read_proves_nothing(
    db: EngineDb, ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine_study, "read_file", lambda u: FileRead("refused", u, "No robots"))
    ai.ideas["ridhi"][0]["trend_ids"] = ["T1"]
    for idea in ai.ideas["ridhi"][1:] + ai.ideas["cpc"]:
        idea["trend_ids"] = []
    read()
    assert UNLIKE[0] not in [i["title"] for i in db.ideas(RIDHI, "proposed")]  # a made-up code
    assert all(i["sources"] == [] for i in db.ideas(RIDHI, "proposed"))  # our own figure only
    assert {"what": TREND_PAGE, "why": "No robots"} in db.week["dropped"]
    assert any("own figures" in n for n in db.week["notes"])


def test_only_links_the_search_returned_are_opened() -> None:
    made_up = "https://made.up/page"
    plain = "http://plain.example/page"
    answer = SearchAnswer(
        f"See {made_up} and {TREND_PAGE}", {TREND_PAGE: "", plain: ""}, [plain, made_up]
    )
    assert engine_study._links(answer) == [TREND_PAGE]


def test_the_study_of_brands_may_fail_and_the_rest_goes_on(db: EngineDb, ai: FakeClaude) -> None:
    ai.fails["brands"] = claude.ClaudeError("busy", "server")
    read()
    ideas = db.ideas(RIDHI, "proposed")
    assert len(ideas) == 8 and {i["pattern"] for i in ideas} == {""}
    assert any("similar brands" in n for n in db.week["notes"])


def test_photos_claude_cannot_open_are_left_out_not_fatal(
    db: EngineDb, ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_photos(system: Any, prompt: Any, *a: Any, **k: Any) -> tuple[Any, str]:
        if isinstance(prompt, list) and any(part["type"] == "image" for part in prompt):
            raise claude.ClaudeError("bad picture", "invalid_request")
        return ai.structured(system, prompt)

    monkeypatch.setattr(claude, "_structured", no_photos)
    read()
    assert len(db.ideas(CPC, "proposed")) == 8
    assert any("product photos" in n for n in db.week["notes"])


def test_a_failed_read_keeps_the_earlier_ideas_and_adds_up_the_cost(
    db: EngineDb, ai: FakeClaude
) -> None:
    read()
    before = [i["id"] for i in db.ideas(RIDHI, "proposed")]
    ai.fails["ideas"] = claude.ClaudeError("Claude is busy.", "server")
    read()
    assert [i["id"] for i in db.ideas(RIDHI, "proposed")] == before
    assert db.week["state"] == "failed" and db.week["error"] == "Claude is busy."
    assert db.week["cost_usd"] == 1.25 + 1.0 and db.week["tries"] == 2


def test_running_out_of_money_ends_the_weeks_own_tries(db: EngineDb, ai: FakeClaude) -> None:
    ai.fails["findings"] = HttpError(429, "The week is used.", "daily_limit")
    read()
    assert db.week["tries"] == engine.MAX_TRIES and db.week["error"] == "The week is used."
    assert not engine.is_due(db.week, NOW + timedelta(days=1))


def test_new_ideas_replace_untouched_ones_and_keep_what_the_team_touched(
    db: EngineDb, ai: FakeClaude
) -> None:
    read()
    touched, untouched = db.ideas(RIDHI, "proposed")[:2]
    touched["version"] = 2
    its_day = touched["proposed_day"]
    ai.ideas["ridhi"] = [written("Candle wax rescue"), written("Picnic on the floor")]
    read()  # read again the same day: the same days are free
    now_open = db.ideas(RIDHI, "proposed")
    assert touched in now_open and untouched["engine_state"] == "retired" and untouched["archived"]
    assert [i["proposed_day"] for i in now_open].count(its_day) == 1  # its day stays its own


def test_a_late_answer_from_an_older_try_changes_nothing(db: EngineDb) -> None:
    monday = engine.monday_of(NOW)
    old = engine_data.claim_week(None, WORKSPACE, monday, ALICE, NOW)
    assert old
    stored = engine_data.week(WORKSPACE, monday)
    newer = engine_data.claim_week(stored, WORKSPACE, monday, BEN, NOW)
    engine.read_week(old, NOW)
    assert db.tables.get("ig_idea", []) == [] and db.week["state"] == "running"
    assert newer and db.week["try_id"] == newer["try_id"]


def test_two_copies_starting_together_read_once(db: EngineDb) -> None:
    monday = engine.monday_of(NOW)
    assert engine_data.claim_week(None, WORKSPACE, monday, ALICE, NOW)
    assert engine_data.claim_week(None, WORKSPACE, monday, BEN, NOW) is None  # both saw no row
    seen = dict(db.week)
    assert engine_data.claim_week(seen, WORKSPACE, monday, ALICE, NOW)
    assert engine_data.claim_week(seen, WORKSPACE, monday, BEN, NOW) is None  # both saw this row


# ------------------------------------------------------------------------ what stops it beforehand
def test_without_a_brand_guide_nothing_is_claimed_or_spent(
    db: EngineDb, ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine_inputs, "guide", lambda b: "" if b == "cpc" else "Guide")
    with pytest.raises(HttpError) as refused:
        engine.start(ALICE, NOW)
    assert "Cotton Print Club" in refused.value.message and "Ridhi" not in refused.value.message
    assert not engine.run_due(NOW)
    assert ai.asked == [] and "ig_research" not in [t for m, t in db.calls if m == "POST"]
    assert "Cotton Print Club" in shown()["cannot_read"]


def test_the_job_reads_when_due_and_not_twice(db: EngineDb, ai: FakeClaude) -> None:
    assert engine.run_due(NOW) and not engine.run_due(NOW)
    assert ai.asked.count("trends") == 1


def test_the_job_does_nothing_while_switched_off(
    db: EngineDb, ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("INSTAGRAM_CONTENT_ENGINE")
    assert not engine.run_due(NOW) and db.calls == [] and ai.asked == []


def test_the_engine_needs_the_content_page_and_the_calmer_panel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert content_engine_on()
    for needed in ("INSTAGRAM_CONTENT_PAGE", "INSTAGRAM_STAGE_PANEL", "INSTAGRAM_CALENDAR"):
        monkeypatch.setenv(needed, "off")
        assert not content_engine_on(), needed
        monkeypatch.setenv(needed, "on")


# ------------------------------------------------------------------------------------- the money
@pytest.fixture
def money(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The real budget rule over made-up spending."""
    m = SimpleNamespace(engine=0.0, left=20.0, blogs=0)
    monkeypatch.undo()
    monkeypatch.setattr(agent_budget, "spent", lambda kinds, brand=None: m.engine)
    monkeypatch.setattr(agent_budget, "blogs_due", lambda: m.blogs)
    monkeypatch.setattr(ai_budget, "status", lambda: {"remainingTodayUsd": m.left})
    return m


def test_a_whole_read_must_fit_the_engines_ten_dollars(money: SimpleNamespace) -> None:
    money.engine = engine_budget.ENGINE_WEEKLY_USD - engine_budget.read_usd()
    engine_budget.check(engine_budget.READ)  # exactly fits
    money.engine += 0.01
    with pytest.raises(HttpError) as refused:
        engine_budget.check(engine_budget.READ)
    assert refused.value.code == "daily_limit" and "$10.00" in refused.value.message


def test_the_blogs_money_is_kept(money: SimpleNamespace) -> None:
    money.left = engine_budget.read_usd() + agent_budget.RESERVE_USD + 0.01
    engine_budget.check(engine_budget.READ)
    money.blogs = 1
    with pytest.raises(HttpError) as refused:
        engine_budget.check(engine_budget.READ)
    assert "blogs" in refused.value.message and "Instagram tries again" in refused.value.message


# ------------------------------------------------------------------------- the page and the person
def first(db: EngineDb) -> dict[str, Any]:
    return db.ideas(RIDHI, "proposed")[0]


def approve(idea: dict[str, Any], **changes: Any) -> dict[str, Any]:
    body = {"version": idea["version"], "publish_day": idea["proposed_day"], **changes}
    return engine_ideas.approve(idea["id"], body, ALICE, NOW)


def test_content_shows_each_brand_its_own_ideas_and_the_bank_only_the_teams(db: EngineDb) -> None:
    service.create_idea({"id": str(uuid.uuid4()), "title": "Ours", "brand": "both"}, ALICE, NOW)
    read()
    page = engine_ideas.content_page("cpc", NOW)
    assert {i["brand"] for i in page["ideas"]["engine"]["ideas"]} == {"cpc"}
    assert len(shown()["ideas"]) == 16
    assert [i["title"] for i in page["ideas"]["ideas"]] == ["Ours"]
    assert page["ideas"]["engine"]["ready"] and page["ideas"]["engine"]["error"] is None


def test_switched_off_the_bank_and_its_archive_hold_only_the_teams_ideas(
    db: EngineDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    read()
    approve(first(db))
    engine_ideas.pass_on(first(db)["id"], {"version": 1}, BEN)
    service.create_idea({"id": str(uuid.uuid4()), "title": "Ours", "brand": "both"}, ALICE, NOW)
    db.tables["ig_idea"].append({**db.tables["ig_idea"][-1], "id": "x", "source": None})
    monkeypatch.delenv("INSTAGRAM_CONTENT_ENGINE")
    assert [i["title"] for i in service.ideas_page("all", False, 0, NOW)["ideas"]] == ["Ours"] * 2
    assert service.ideas_page("all", True, 0, NOW)["ideas"] == []


def test_until_the_sql_is_run_the_rest_of_content_works(db: EngineDb) -> None:
    db.missing = ("ig_research",)
    page = engine_ideas.content_page("all", NOW)
    assert page["ideas"]["engine"]["available"] is False
    assert "instagram_content_engine.sql" in page["ideas"]["engine"]["why"]
    assert set(page) == {"ideas", "scripting", "shoot", "verification"}


def test_the_bank_shows_all_ideas_while_the_new_columns_are_missing(
    db: EngineDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    service.create_idea({"id": str(uuid.uuid4()), "title": "Ours", "brand": "both"}, ALICE, NOW)
    plain = data.ideas

    def no_such_column(*a: Any, also: Any = (), **k: Any) -> Any:
        if "engine_state" in str(also):
            raise SupabaseError("bad_request", "column does not exist")
        return plain(*a, also=also, **k)

    monkeypatch.setattr(data, "ideas", no_such_column)
    assert [i["title"] for i in service.ideas_page("all", False, 0, NOW)["ideas"]] == ["Ours"]


def test_approve_makes_one_post_with_its_idea_done_and_its_reasons(db: EngineDb) -> None:
    read()
    idea = first(db)
    out = approve(idea)
    (post,) = db.tables["ig_post"]
    assert out == {
        "post_id": post["id"], "brand": "ridhi", "title": idea["title"],
        "publish_day": idea["proposed_day"],
    }  # fmt: skip
    steps = db.steps(post["id"])
    assert steps["idea"]["state"] == "done" and steps["idea"]["done_on"] == "2026-12-17"
    assert steps["script"]["state"] == "todo"
    for said in ("Hosts plan smaller suppers.", "41 sold", TREND_PAGE, "Nothing is staged."):
        assert said in post["notes"]
    assert idea["post_id"] == post["id"] and idea["engine_state"] == "approved"
    assert idea["id"] not in [i["id"] for i in shown()["ideas"]]


def test_pressing_approve_twice_or_by_two_people_makes_one_post(db: EngineDb) -> None:
    read()
    idea = dict(first(db))
    once, again = approve(idea), approve(idea)
    assert once["post_id"] == again["post_id"] and len(db.tables["ig_post"]) == 1


def test_an_approval_that_could_not_store_its_post_is_finished_by_pressing_again(
    db: EngineDb,
) -> None:
    read()
    idea = first(db)
    db.failing = ("ig_post",)
    with pytest.raises(SupabaseError, match="Press Approve again"):
        approve(idea)
    db.failing = ()
    waiting = next(i for i in shown()["ideas"] if i["id"] == idea["id"])
    assert waiting["engine_state"] == "approved"
    approve(waiting)
    assert len(db.tables["ig_post"]) == 1 and idea["post_id"]


def test_a_lost_history_line_never_leaves_an_approval_half_done(db: EngineDb) -> None:
    read()
    idea = first(db)
    service._stores("all")
    history = data.add_history

    def lost(*a: Any, **k: Any) -> None:
        if a[1] == "idea":
            raise SupabaseError("connection_failed", "no answer")
        history(*a, **k)

    with pytest.MonkeyPatch.context() as m:
        m.setattr(data, "add_history", lost)
        with pytest.raises(SupabaseError, match="approved and in the calendar"):
            approve(idea)
    assert idea["post_id"] == db.tables["ig_post"][0]["id"]


def test_a_post_that_was_stored_but_not_linked_is_not_made_again(
    db: EngineDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    read()
    idea = first(db)
    link = engine_data.link_post

    def lost(*_: Any) -> None:
        raise SupabaseError("connection_failed", "no answer")

    monkeypatch.setattr(engine_data, "link_post", lost)
    with pytest.raises(SupabaseError, match="no second post is made"):
        approve(idea)
    monkeypatch.setattr(engine_data, "link_post", link)
    approve(idea)
    assert len(db.tables["ig_post"]) == 1 and idea["post_id"] == db.tables["ig_post"][0]["id"]


def test_a_past_date_or_an_older_copy_is_refused_and_makes_no_post(db: EngineDb) -> None:
    read()
    idea = first(db)
    with pytest.raises(InputError, match="has passed"):
        approve(idea, publish_day="2026-12-16")
    with pytest.raises(SupabaseError, match="was changed by"):
        approve(idea, version=7)
    assert db.tables.get("ig_post", []) == [] and idea["engine_state"] == "proposed"


def test_the_teams_change_and_suggestion_are_saved_and_reach_the_post(db: EngineDb) -> None:
    read()
    idea = first(db)
    body = {"version": 1, "title": "Shorter", "suggestion": "Film by the window",
            "proposed_day": "2027-02-03"}  # fmt: skip
    engine_ideas.change_idea(idea["id"], body, BEN, NOW)
    assert idea["title"] == "Shorter" and idea["proposed_day"] == "2027-02-03"
    approve(idea)
    assert "Film by the window" in db.tables["ig_post"][0]["notes"]
    with pytest.raises(InputError, match="has passed"):
        body = {"version": 1, "proposed_day": "2026-12-01"}
        engine_ideas.change_idea(db.ideas(CPC, "proposed")[0]["id"], body, BEN, NOW)


def test_a_date_somebody_chose_stays_even_at_short_notice(db: EngineDb) -> None:
    read()
    idea = first(db)
    soon = {"version": 1, "proposed_day": "2026-12-19"}  # two days away: its steps start late
    engine_ideas.change_idea(idea["id"], soon, BEN, NOW)
    card = next(i for i in shown()["ideas"] if i["id"] == idea["id"])
    assert card["proposed_day"] == "2026-12-19"
    assert approve(card)["publish_day"] == "2026-12-19"
    engine_ideas.change_idea(first(db)["id"], soon, BEN, NOW)
    gone_by = shown(now=NOW + timedelta(days=3))["ideas"]
    assert "2026-12-19" not in [i["proposed_day"] for i in gone_by]


def test_a_suggestion_keeps_the_later_day_its_card_showed(db: EngineDb) -> None:
    read()
    idea, later = first(db), NOW + timedelta(days=9)
    stored = idea["proposed_day"]
    card = next(i for i in shown(now=later)["ideas"] if i["id"] == idea["id"])
    assert card["proposed_day"] > stored  # its own day had become too short notice
    body = {"version": 1, "suggestion": "By the window", "proposed_day": card["proposed_day"]}
    engine_ideas.change_idea(idea["id"], body, BEN, later)
    again = next(i for i in shown(now=later)["ideas"] if i["id"] == idea["id"])
    assert again["proposed_day"] == card["proposed_day"]


def test_a_change_saved_while_new_ideas_came_brings_the_idea_back(
    db: EngineDb, ai: FakeClaude
) -> None:
    read()
    idea = first(db)
    ai.ideas["ridhi"] = [written("Candle wax rescue")]
    read()
    assert idea["engine_state"] == "retired"
    body = {"version": 1, "suggestion": "Film by the window"}  # typed before the new ideas came
    engine_ideas.change_idea(idea["id"], body, BEN, NOW)
    assert idea["id"] in [i["id"] for i in shown()["ideas"]]


def test_a_passed_idea_is_archived_told_to_the_next_read_and_can_come_back(
    db: EngineDb, ai: FakeClaude
) -> None:
    read()
    idea = first(db)
    engine_ideas.pass_on(idea["id"], {"version": 1, "reason": "Too much like Easter"}, BEN)
    assert idea["id"] not in [i["id"] for i in shown()["ideas"]]
    archived = service.ideas_page("ridhi", True, 0, NOW)["ideas"]
    assert [i["id"] for i in archived] == [idea["id"]]  # retired and approved ones stay out
    idea["updated_at"] = NOW.isoformat()
    assert engine_inputs.used("ridhi", NOW.date())[1] == [f"{idea['title']} (Too much like Easter)"]
    engine_ideas.change_idea(idea["id"], {"version": 2, "archived": False}, BEN, NOW)
    assert idea["engine_state"] is None and not idea["archived"]
    assert idea["source"] == "team"  # so it stays in the bank with the engine off too


def test_the_teams_own_idea_cannot_be_approved_or_passed(db: EngineDb) -> None:
    own = {"id": str(uuid.uuid4()), "title": "Ours", "brand": "ridhi"}
    service.create_idea(own, ALICE, NOW)
    row = next(i for i in db.tables["ig_idea"] if i["id"] == own["id"])
    with pytest.raises(InputError, match="Put in calendar"):
        approve({**row, "proposed_day": "2027-01-14"})


def test_an_idea_that_waited_too_long_is_shown_with_a_later_free_day(db: EngineDb) -> None:
    read()
    later = NOW + timedelta(days=60)
    ideas = shown("ridhi", later)["ideas"]
    days = [i["proposed_day"] for i in ideas]
    assert min(days) > "2027-02-15" and len(set(days)) == len(days)
    assert first(db)["proposed_day"] < "2027-02-15"  # shown only, not stored


# ----------------------------------------------------------------------------------- the addresses
def test_the_routes_are_off_with_the_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INSTAGRAM_CONTENT_ENGINE")
    with pytest.raises(HttpError) as refused:
        api._engine_call(lambda: 1)
    assert refused.value.status == 404 and "INSTAGRAM_CONTENT_ENGINE" in refused.value.message


def test_a_missing_column_names_the_engines_own_file(db: EngineDb) -> None:
    db.missing = ("ig_idea",)
    with pytest.raises(HttpError) as refused:
        api._engine_call(lambda: engine_ideas.pass_on(str(uuid.uuid4()), {"version": 1}, ALICE))
    assert "instagram_content_engine.sql" in refused.value.message

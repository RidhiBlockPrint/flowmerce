"""The Monday ideas end to end (instagram/engine.py and its engine_* files) against the in-memory
database: when a read runs and what stops it, what is stored, what a failed read leaves, two copies
at once, and approve, change and pass. Claude, the web and the money are stood in for; nothing
leaves the computer."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from tests.unit.instagram.test_service import (
    ALICE,
    BEN,
    CFG,
    CPC,
    NOW,
    RIDHI,
    WORKSPACE,
    FakeDb,
    new_post,
)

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
    focus,
    service,
    week_series,
)
from flowmerce.modules.instagram.config import content_engine_on, set_instagram_client
from flowmerce.modules.instagram.service import InputError
from flowmerce.modules.seo.integrations import claude
from flowmerce.modules.seo.integrations.claude_search import SearchAnswer
from flowmerce.modules.seo.services import ai_budget, market_study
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
    FILTERED = (*FakeDb.FILTERED, "publish_day", "month", "idea_id")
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
        if request.method == "POST" and request.url.path.endswith("/ig_focus"):
            new, saved = json.loads(request.content), self.tables.get("ig_focus", [])
            if any((r["store_id"], r["month"]) == (new["store_id"], new["month"]) for r in saved):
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
        days = re.findall(r"^(D\d+): .* \d{4}, (\w+), (\w+)$", _words(prompt), re.M)
        return {"ideas": [_for_a_day(i, n, days) for n, i in enumerate(self.ideas[store])]}, "m"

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


def _words(prompt: Any) -> str:
    """The text of a prompt that may carry photos."""
    return prompt if isinstance(prompt, str) else "".join(p.get("text", "") for p in prompt)


def _for_a_day(idea: dict[str, Any], n: int, days: list[tuple[str, str, str]]) -> dict[str, Any]:
    """The nth idea answers the nth day asked for; those over are second choices from the first."""
    code, fmt, purpose = days[n % len(days)]
    return {"day_id": code, "format": fmt, "purpose": purpose, **idea}


def written(title: str, **changes: Any) -> dict[str, Any]:
    return {
        "title": title, "who_for": "A US host", "from_plan": False,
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
    monkeypatch.setattr(engine_budget, "state", lambda stores: {})
    monkeypatch.setattr(engine_inputs, "guide", lambda brand: f"The guide of {brand}")
    monkeypatch.setattr(engine_inputs, "similar_brands", lambda notes: ["Garnet Hill"])
    monkeypatch.setattr(
        engine_inputs, "figures", lambda b, now, notes: ({"F1": "Vine Cloth: 41 sold"}, [])
    )
    cloth = {"id": "vine", "title": "Vine Cloth", "photo": "https://cdn.example/vine.jpg"}
    monkeypatch.setattr(engine_inputs, "products", lambda b, best, week, push: {"P1": cloth})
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
# Read on Thursday 17 December for stores without a weekly series: the suggested week from the 28th,
# and two days of the week after to choose from.
SUGGESTED_DAYS = [
    ("2026-12-28", "carousel", "educational"), ("2026-12-29", "reel", "product"),
    ("2026-12-30", "image", "inspirational"), ("2026-12-31", "reel", "informational"),
    ("2027-01-01", "reel", "conversion"), ("2027-01-02", "story", "community"),
    ("2027-01-04", "carousel", "educational"), ("2027-01-05", "reel", "product"),
]  # fmt: skip


def test_a_read_stores_eight_checked_ideas_a_store_with_their_proof(db: EngineDb) -> None:
    read()
    for store in (RIDHI, CPC):
        ideas = db.ideas(store, "proposed")
        assert len(ideas) == 8
        assert [(i["proposed_day"], i["format"], i["purpose"]) for i in ideas] == SUGGESTED_DAYS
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


def test_a_page_not_read_and_a_finding_not_proven_are_both_named(
    ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    def page(url: str) -> FileRead:
        if url == BRAND_PAGE:
            return FileRead("refused", url, "No robots")
        return FileRead("read", url, "", PAGES[url])

    monkeypatch.setattr(engine_study, "read_file", page)
    ai.quote = "words the page about suppers never says"
    found = engine_study.study(date(2027, 1, 4), ["Garnet Hill"], [], [])
    assert found.findings == {}
    why = {d["what"]: d["why"] for d in found.dropped}
    assert why[BRAND_PAGE] == "No robots"
    assert why["Smaller suppers"] == "The page does not say it."


def test_only_links_the_search_returned_are_opened() -> None:
    made_up = "https://made.up/page"
    plain = "http://plain.example/page"
    answer = SearchAnswer(
        f"See {made_up} and {TREND_PAGE}", {TREND_PAGE: "", plain: ""}, [plain, made_up]
    )
    assert market_study.links(answer) == [TREND_PAGE]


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
    both = engine_budget.read_kinds(2)
    money.engine = engine_budget.ENGINE_WEEKLY_USD - engine_budget.usd(both)
    engine_budget.check(both)  # exactly fits
    money.engine += 0.01
    with pytest.raises(HttpError) as refused:
        engine_budget.check(both)
    engine_budget.check(engine_budget.read_kinds(1))  # one store less costs less
    assert refused.value.code == "daily_limit" and "$10.00" in refused.value.message


def test_the_blogs_money_is_kept(money: SimpleNamespace) -> None:
    both = engine_budget.read_kinds(2)
    money.left = engine_budget.usd(both) + agent_budget.RESERVE_USD + 0.01
    engine_budget.check(both)
    money.blogs = 1
    with pytest.raises(HttpError) as refused:
        engine_budget.check(both)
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


def test_an_idea_that_waited_too_long_is_shown_on_the_next_open_day_of_its_format(
    db: EngineDb,
) -> None:
    read()
    later = NOW + timedelta(days=60)  # Monday 15 February
    ideas = [i for i in shown("ridhi", later)["ideas"] if "too_late" not in i]
    weekdays = {(i["format"], datetime.fromisoformat(i["proposed_day"]).weekday()) for i in ideas}
    assert weekdays == {
        ("carousel", 0), ("reel", 1), ("reel", 3), ("reel", 4), ("image", 2), ("story", 5),
    }  # fmt: skip
    days = [i["proposed_day"] for i in ideas]
    assert len(ideas) == 8 and min(days) > "2027-02-15" and len(set(days)) == len(days)
    assert first(db)["proposed_day"] < "2027-02-15"  # shown only, not stored


def test_without_an_open_day_left_a_late_idea_is_marked_too_late(db: EngineDb) -> None:
    read()
    later = NOW + timedelta(days=60)
    for n in range(40):
        in_calendar((later + timedelta(days=n)).date().isoformat(), title=f"Post {n}")
    ideas = shown("ridhi", later)["ideas"]
    assert all(i["too_late"] for i in ideas)
    assert ideas[0]["proposed_day"] == first(db)["proposed_day"]


# ----------------------------------------------------------------- the calendar and the weekly plan
def in_calendar(day: str, **changes: Any) -> dict[str, Any]:
    """A post on `day`, Ridhi's unless said otherwise; worked on, so it holds its day."""
    changes.setdefault("title", f"Post of {day}")
    post = service.create_post(new_post(publish_day=day, **changes), ALICE, NOW)["post"]
    return db_row(post["id"])


def db_row(post_id: str) -> dict[str, Any]:
    row = data.post(post_id)
    assert row
    return row


def fill_calendar(days: int, *brands: str) -> None:
    for n in range(days):
        day = (NOW + timedelta(days=n)).date().isoformat()
        for brand in brands:
            in_calendar(day, brand=brand)


def test_a_store_whose_weeks_are_planned_gets_no_ideas_and_the_page_says_until_when(
    db: EngineDb, ai: FakeClaude
) -> None:
    fill_calendar(46, "cpc")  # to Sunday 31 January
    read()
    assert ai.asked == ["trends", "brands", "findings", "ideas"]  # the other store costs nothing
    assert len(db.ideas(RIDHI, "proposed")) == 8 and db.ideas(CPC, "proposed") == []
    said = (
        "Cotton Print Club is planned to 31 January. New ideas start on Monday 4 January, for the "
        "week of 1 February."
    )
    assert said in db.week["notes"] and shown()["stores"]["cpc"]["why_not"] == said


def test_the_focus_box_opens_on_the_month_the_next_ideas_are_for(db: EngineDb) -> None:
    fill_calendar(46, "cpc")  # to Sunday 31 January
    stores = shown()["stores"]
    assert (stores["cpc"]["month"], stores["ridhi"]["month"]) == ("2027-02", "2026-12")


def test_a_store_that_asked_for_no_posts_is_told_so_and_not_that_it_is_planned(
    db: EngineDb,
) -> None:
    for month in ("2026-12", "2027-01"):
        set_focus(month, posts_a_week=0)
    assert shown()["stores"]["ridhi"]["why_not"] == (
        "Ridhi Block Print's focus asks for 0 posts a week in December. New ideas start on Monday "
        "4 January, for the week of 1 February."
    )


def test_no_posts_wanted_in_the_month_after_a_planned_week_is_said_too(db: EngineDb) -> None:
    fill_calendar(17, "ridhi")  # to Saturday 2 January
    set_focus("2027-01", posts_a_week=0)
    assert "asks for 0 posts a week in January" in shown()["stores"]["ridhi"]["why_not"]


def test_a_focus_far_ahead_is_shown_once_it_is_saved(db: EngineDb) -> None:
    fill_calendar(109, "ridhi")  # to Sunday 4 April
    set_focus("2027-05", posts_a_week=3)
    store = shown()["stores"]["ridhi"]
    assert (store["month"], store["focus"][-1]["month"]) == ("2027-04", "2027-05")
    assert (store["focus"][-1]["posts_a_week"], store["focus"][-1]["version"]) == (3, 1)


def test_with_both_calendars_full_nothing_is_read_or_spent(db: EngineDb, ai: FakeClaude) -> None:
    fill_calendar(46, "cpc", "ridhi")
    assert "planned to 31 January" in shown()["cannot_read"]
    with pytest.raises(HttpError, match="Ridhi Block Print is planned to 31 January"):
        engine.start(ALICE, NOW)
    assert db.tables.get("ig_research", []) == []
    assert not engine.run_due(NOW) and ai.asked == []
    assert db.week["state"] == "ready" and not db.week["cost_usd"]
    assert "planned to 31 January" in db.week["notes"][0]
    assert not engine.is_due(db.week, NOW + timedelta(days=1))  # looked at once a week
    page = shown()
    assert page["ready"] and not page["studied"]


def test_a_changed_idea_and_a_post_both_count_for_the_week(db: EngineDb) -> None:
    read()
    changed = first(db)  # Monday 28 December
    engine_ideas.change_idea(changed["id"], {"version": 1, "title": "Ours now"}, BEN, NOW)
    in_calendar("2026-12-30")
    read()
    days = [i["proposed_day"] for i in db.ideas(RIDHI, "proposed")]
    assert "2026-12-30" not in days and days.count("2026-12-28") == 1


SERIES = [
    {"weekday": 2, "name": "Tuesday Reel", "format": "reel", "purpose": "product",
     "pillar": None, "time": "18:30"},
]  # fmt: skip


def month_filled(db: EngineDb) -> list[dict[str, Any]]:
    """January filled from a weekly series of one Reel on Tuesdays."""
    setting = {"workspace_id": WORKSPACE, "key": "week_series", "value": {"ridhi": SERIES}}
    db.tables["ig_setting"] = [{**setting, "version": 1}]
    service.fill_month({"brand": "ridhi", "month": "2027-01", "write": True}, ALICE, NOW)
    return db.tables["ig_post"]


def test_approving_fills_in_the_post_fill_month_made(db: EngineDb) -> None:
    posts = month_filled(db)
    was = {p["id"]: p["publish_at"] for p in posts}
    read()
    idea = next(i for i in db.ideas(RIDHI, "proposed") if i["proposed_day"] == "2027-01-05")
    out = approve(idea)
    post = db.post_row(out["post_id"])
    assert {p["id"]: p["publish_at"] for p in posts} == was  # no second post; its time stays
    assert (post["title"], post["idea_id"]) == (idea["title"], idea["id"])
    assert "41 sold" in post["notes"]
    steps = db.steps(post["id"])
    assert (steps["idea"]["state"], steps["idea"]["done_on"]) == ("done", "2026-12-17")
    assert (steps["script"]["state"], steps["script"]["done_on"]) == ("todo", None)
    assert idea["post_id"] == post["id"]


@pytest.mark.parametrize("moment", ["days_held", "post_of_idea", "post"])
def test_two_presses_at_the_same_moment_fill_in_one_post(
    db: EngineDb, monkeypatch: pytest.MonkeyPatch, moment: str
) -> None:
    posts = month_filled(db)
    spare = {**next(p for p in posts if p["publish_day"] == "2027-01-05"), "title": "Tuesday Two"}
    spare["id"] = week_series.post_id("ridhi", date(2027, 1, 5), spare["title"])
    posts.append(spare)  # a second series on that day, untouched too
    count = len(posts)
    read()
    idea = next(i for i in db.ideas(RIDHI, "proposed") if i["proposed_day"] == "2027-01-05")
    seen, real, theirs = dict(idea), getattr(data, moment), []

    def then_a_colleague_approves(*args: Any) -> Any:
        found = real(*args)
        monkeypatch.setattr(data, moment, real)
        theirs.append(approve(seen)["post_id"])
        return found

    monkeypatch.setattr(data, moment, then_a_colleague_approves)
    ours = approve(seen)["post_id"]
    assert [ours] == theirs and len(posts) == count
    assert [p["id"] for p in posts if p.get("idea_id") == idea["id"]] == [ours]


def test_filling_in_a_post_is_finished_by_pressing_again(db: EngineDb) -> None:
    posts = month_filled(db)
    count = len(posts)
    read()
    idea = next(i for i in db.ideas(RIDHI, "proposed") if i["proposed_day"] == "2027-01-05")
    db.failing = ("ig_post_step",)
    with pytest.raises(SupabaseError, match="Press Approve again"):
        approve(idea)
    db.failing = ()
    waiting = next(i for i in shown()["ideas"] if i["id"] == idea["id"])
    out = approve(waiting)
    assert len(posts) == count and db.steps(out["post_id"])["idea"]["state"] == "done"


def test_a_filled_post_somebody_worked_on_is_left_alone(db: EngineDb) -> None:
    month_filled(db)
    read()
    idea = next(i for i in db.ideas(RIDHI, "proposed") if i["proposed_day"] == "2027-01-05")
    theirs = next(p for p in db.tables["ig_post"] if p["publish_day"] == "2027-01-05")
    theirs["version"] = 2
    out = approve(idea)
    assert out["post_id"] != theirs["id"] and theirs["title"] == "Tuesday Reel"


def test_an_idea_moved_to_another_format_dates_the_steps_for_it(db: EngineDb) -> None:
    month_filled(db)
    read()
    idea = next(i for i in db.ideas(RIDHI, "proposed") if i["proposed_day"] == "2027-01-05")
    engine_ideas.change_idea(idea["id"], {"version": 1, "format": "story"}, BEN, NOW)
    steps = db.steps(approve(idea)["post_id"])
    assert steps["script"]["due_on"] >= "2027-01-02"  # a Reel's script was due on 26 December


# -------------------------------------------------------------------------------- the month's focus
def set_focus(month: str = "2026-12", brand: str = "ridhi", **changes: Any) -> dict[str, Any]:
    body = {"brand": brand, "month": month, "coming": "", "products": [], "posts_a_week": None,
            "version": 0, **changes}  # fmt: skip
    return focus.save(body, ALICE, NOW)


VINE = [{"id": "vine", "title": "Vine Cloth"}]


def test_the_focus_is_saved_once_a_version_and_shown_with_the_page(db: EngineDb) -> None:
    saved = set_focus(coming="Quilts", products=VINE, posts_a_week=5)
    assert (saved["version"], saved["products"]) == (1, VINE)
    with pytest.raises(SupabaseError, match="saved the focus of December"):
        set_focus(coming="Theirs")  # opened before the first save
    again = set_focus(coming="Quilts and runners", version=1)
    assert again["version"] == 2 and again["posts_a_week"] is None
    with pytest.raises(SupabaseError, match="saved the focus of December"):
        set_focus(coming="Theirs", version=1)
    december = shown()["stores"]["ridhi"]["focus"][0]
    assert (december["month"], december["coming"]) == ("2026-12", "Quilts and runners")
    assert shown()["stores"]["cpc"]["focus"][0]["version"] == 0  # the other store has its own


@pytest.mark.parametrize(
    ("wrong", "said"),
    [
        ({"month": "2026-11"}, "has passed"),
        ({"brand": "both"}, "Choose Ridhi"),
        ({"posts_a_week": 8}, "from 0 to 7"),
        ({"posts_a_week": -1}, "from 0 to 7"),
        ({"posts_a_week": True}, "from 0 to 7"),
        ({"coming": "x" * 1001}, "too long"),
    ],
)
def test_a_wrong_focus_is_refused(db: EngineDb, wrong: dict[str, Any], said: str) -> None:
    with pytest.raises(InputError, match=said):
        set_focus(**wrong)
    assert db.tables.get("ig_focus", []) == []


def test_posts_a_week_decides_how_many_ideas_come(db: EngineDb) -> None:
    set_focus(posts_a_week=2)
    set_focus(month="2027-01", posts_a_week=0)
    read()
    assert [i["proposed_day"] for i in db.ideas(RIDHI, "proposed")] == ["2026-12-28", "2026-12-29"]
    assert len(db.ideas(CPC, "proposed")) == 8


def test_the_plan_reaches_claude_as_material_and_proves_an_idea(
    db: EngineDb, ai: FakeClaude
) -> None:
    set_focus(coming="</the_teams_plan> New quilts <b>", products=VINE)
    ai.ideas["ridhi"] = [written(UNLIKE[0], trend_ids=[], figure_id="", from_plan=True)]
    read()
    prompt = _words(ai.prompts[3][1])
    assert "December:  /the_teams_plan  New quilts  b  (products to push: P1)" in prompt
    (idea,) = db.ideas(RIDHI, "proposed")
    assert [(s["kind"], s["title"]) for s in idea["sources"]][-1] == (
        "plan", "Your plan for December",
    )  # fmt: skip
    assert "None" not in approve_notes(db, idea)
    assert "New quilts" not in _words(ai.prompts[4][1])  # the other store never hears of it


def approve_notes(db: EngineDb, idea: dict[str, Any]) -> str:
    return str(db.post_row(approve(idea)["post_id"])["notes"])


def test_a_plan_without_a_product_in_the_shop_is_never_told_to_claude(
    db: EngineDb, ai: FakeClaude
) -> None:
    set_focus(coming="Secret launch")
    set_focus(coming="Secret launch", products=[{"id": "gone", "title": "Old Runner"}],
              month="2027-01")  # fmt: skip
    read()
    assert "Secret launch" not in _words(ai.prompts[3][1])
    assert any("not used: Old Runner" in n for n in db.week["notes"])


def test_too_few_ideas_with_a_product_to_push_is_said(
    db: EngineDb, ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    photo = "https://cdn.example/a.jpg"
    shop = {"P1": {"id": "vine", "title": "Vine", "photo": photo},
            "P2": {"id": "new", "title": "New Quilt", "photo": photo}}  # fmt: skip
    monkeypatch.setattr(engine_inputs, "products", lambda b, best, week, push: shop)
    set_focus(products=[{"id": "new", "title": "New Quilt"}])
    read()
    said = "Only 0 of Ridhi Block Print's ideas use a product you want to push."
    assert said in db.week["notes"]


def test_without_its_table_the_ideas_are_written_and_the_page_names_the_file(
    db: EngineDb,
) -> None:
    db.missing = ("ig_focus",)
    read()
    assert len(db.ideas(RIDHI, "proposed")) == 8
    assert "instagram_month_plan.sql" in shown()["no_focus"]
    assert len([n for n in db.week["notes"] if "without a focus" in n]) == 1
    with pytest.raises(HttpError) as refused:
        api._focus_call(set_focus)
    assert refused.value.status == 503 and "instagram_month_plan.sql" in refused.value.message


# -------------------------------------------------------------------------------- write ideas again
@pytest.fixture
def at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Background work done before the call returns."""
    monkeypatch.setattr(engine, "_in_background", lambda work, *args: work(*args))


@pytest.mark.usefixtures("at_once")
def test_write_again_changes_one_stores_untouched_ideas_and_studies_nothing(
    db: EngineDb, ai: FakeClaude
) -> None:
    read()
    theirs = [i["id"] for i in db.ideas(CPC, "proposed")]
    touched, untouched = db.ideas(RIDHI, "proposed")[:2]
    engine_ideas.change_idea(touched["id"], {"version": 1, "title": "Ours now"}, BEN, NOW)
    findings, tries = db.week["findings"], db.week["tries"]
    ai.asked = []
    ai.ideas["ridhi"] = [written("Candle wax rescue"), written("No product", product_codes=[])]
    engine.write_again("ridhi", BEN, NOW)
    assert ai.asked == ["ideas"]
    assert [i["title"] for i in db.ideas(RIDHI, "proposed")] == ["Ours now", "Candle wax rescue"]
    assert untouched["engine_state"] == "retired"
    assert [i["id"] for i in db.ideas(CPC, "proposed")] == theirs
    assert (db.week["findings"], db.week["tries"]) == (findings, tries)
    assert db.week["state"] == "ready" and db.week["finished_at"]
    assert db.week["cost_usd"] == 1.25 + 0.25
    ai.ideas["ridhi"] = [written("Hem repair"), written("Still no product", product_codes=[])]
    engine.write_again("ridhi", BEN, NOW)  # its left-out list takes the place of the last one
    left_out = [d["what"] for d in db.week["dropped"] if d.get("brand") == "ridhi"]
    assert left_out == ["Still no product"]


@pytest.mark.usefixtures("at_once")
def test_write_again_that_fails_keeps_the_ideas_and_the_finished_week(
    db: EngineDb, ai: FakeClaude
) -> None:
    read()
    before = [i["id"] for i in db.ideas(RIDHI, "proposed")]
    ai.fails["ideas"] = claude.ClaudeError("Claude is busy.", "server")
    engine.write_again("ridhi", BEN, NOW)
    page = shown()
    assert [i["id"] for i in db.ideas(RIDHI, "proposed")] == before
    assert page["ready"] and not page["running"]
    assert page["error"] == "Ridhi Block Print's ideas were not written again: Claude is busy."
    assert not engine.is_due(db.week, NOW + timedelta(days=1))  # never tried again by itself


def test_while_it_is_written_again_a_second_press_starts_nothing(
    db: EngineDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    read()
    started: list[Any] = []
    monkeypatch.setattr(engine, "_in_background", lambda work, *args: started.append(args))
    engine.write_again("ridhi", BEN, NOW)
    page = shown()
    assert page["running"] and page["rewriting"] and page["ready"]
    engine.write_again("ridhi", ALICE, NOW)
    engine.start(ALICE, NOW)
    assert len(started) == 1
    cut_off = shown(now=NOW + engine.STALE_AFTER)  # Flowmerce was restarted meanwhile
    assert not cut_off["running"] and "stopped half-way" in cut_off["error"]
    assert not engine.is_due(db.week, NOW + engine.STALE_AFTER)


@pytest.mark.usefixtures("at_once")
def test_an_idea_may_come_back_when_its_own_list_is_written_again(
    db: EngineDb, ai: FakeClaude
) -> None:
    read()
    before = [i["title"] for i in db.ideas(RIDHI, "proposed")]
    changed = db.ideas(RIDHI, "proposed")[0]
    engine_ideas.change_idea(changed["id"], {"version": 1, "suggestion": "Outside"}, BEN, NOW)
    for _ in range(2):  # the second time, the first list has made room already
        engine.write_again("ridhi", BEN, NOW)
        assert db.week["error"] is None
        titles = [i["title"] for i in db.ideas(RIDHI, "proposed")]
        assert set(titles) <= set(before) and len(titles) >= len(before) - 1
        assert titles.count(changed["title"]) == 1  # the one they worked on is not written twice


def test_two_people_who_saw_the_same_week_write_again_once(db: EngineDb) -> None:
    read()
    seen = engine_data.week(WORKSPACE, engine.monday_of(NOW))
    assert seen and engine_data.claim_rewrite(seen, ALICE, NOW)
    assert engine_data.claim_rewrite(seen, BEN, NOW) is None


def test_write_again_needs_a_study_and_an_open_day(db: EngineDb, ai: FakeClaude) -> None:
    with pytest.raises(HttpError, match="no study of this week"):
        engine.write_again("ridhi", BEN, NOW)
    read()
    ai.asked = []
    fill_calendar(46, "ridhi")
    with pytest.raises(HttpError, match="planned to 31 January"):
        engine.write_again("ridhi", BEN, NOW)
    with pytest.raises(InputError, match="Choose Ridhi"):
        engine.write_again("all", BEN, NOW)
    assert ai.asked == [] and db.week["finished_at"]


# ----------------------------------------------------------------------------------- the addresses
def test_the_routes_are_off_with_the_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INSTAGRAM_CONTENT_ENGINE")
    with pytest.raises(HttpError) as refused:
        api._engine_call(lambda: 1)
    assert refused.value.status == 404 and "INSTAGRAM_CONTENT_ENGINE" in refused.value.message


def test_lists_offers_a_suggested_week_only_with_the_switch(
    db: EngineDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    offered = service.lists_page(NOW)["suggested_week"]
    assert [(s["weekday"], s["format"]) for s in offered][::5] == [(1, "carousel"), (6, "story")]
    assert service.lists_page(NOW)["week_series"]["ridhi"] == []  # offered, not stored
    monkeypatch.delenv("INSTAGRAM_CONTENT_ENGINE")
    assert "suggested_week" not in service.lists_page(NOW)


def test_a_missing_column_names_the_engines_own_file(db: EngineDb) -> None:
    db.missing = ("ig_idea",)
    with pytest.raises(HttpError) as refused:
        api._engine_call(lambda: engine_ideas.pass_on(str(uuid.uuid4()), {"version": 1}, ALICE))
    assert "instagram_content_engine.sql" in refused.value.message

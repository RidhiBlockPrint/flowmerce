"""The monthly study of outside trends (creative/trend_study.py): when it is due, that a paid step
is never paid twice, the $3 a month, and which findings a fresh idea may rest on. No network, no API
key and no paid call: the search, the pages and Claude are fakes."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
import tests.fixtures.seo  # noqa: F401 - the tests' own database

from flowmerce.modules.creative import agent, agent_budget, trend_study
from flowmerce.modules.seo.db import run
from flowmerce.modules.seo.integrations import claude
from flowmerce.modules.seo.integrations.claude_search import SearchAnswer
from flowmerce.modules.seo.services import ai_budget
from flowmerce.modules.seo.util import HttpError

TRENDS = "https://homes.example/tables"
BRANDS = "https://ads.example/openings"
PAGES = {
    TRENDS: "More people lay a cloth on the table for everyday weeknight dinners this winter.",
    BRANDS: "The best linen ads open on a hand smoothing the cloth over a bare table.",
}
FOUND = [
    {
        "kind": "trend",
        "name": "Weeknight tables",
        "what": "People lay a cloth for ordinary dinners.",
        "page": "PAGE1",
        "quote": "lay a cloth on the table for everyday weeknight dinners",
    },
    {
        "kind": "pattern",
        "name": "Hand on cloth",
        "what": "The ad opens on a hand smoothing the cloth.",
        "page": "PAGE2",
        "quote": "open on a hand smoothing the cloth over a bare table",
    },
]
COSTS = {"trends": 1.14, "brands": 0.47, "check": 0.25}
JANUARY = datetime(2027, 1, 1, 2, tzinfo=UTC)  # Friday 1 January, 07:30 in India


class World:
    """The web and Claude: what was asked, and what each step answers or raises."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.prompts: dict[str, str] = {}
        self.fails: dict[str, Exception] = {}
        self.found = FOUND
        self.usage = 0.0

    def _step(self, step: str, prompt: str) -> None:
        self.asked.append(step)
        self.prompts[step] = prompt
        self.usage = COSTS[step]
        if step in self.fails:
            raise self.fails[step]

    def search(self, prompt: str, searches: int) -> SearchAnswer:
        step = "brands" if "ADVERTISE" in prompt else "trends"
        self._step(step, prompt)
        page = BRANDS if step == "brands" else TRENDS
        return SearchAnswer(f"1. Seen on {page}", {page: "Title"}, [page])

    def structured(self, system: str, prompt: str, *a: Any, **k: Any) -> tuple[Any, str]:
        self._step("check", prompt)
        return {"findings": self.found}, "claude-test"

    def take_usage(self) -> dict[str, Any]:
        used, self.usage = self.usage, 0.0
        return {"model": "claude-opus-5-5", "outputTokens": round(used * 50_000)}


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    def empty() -> None:
        run("DELETE FROM app_settings WHERE key = ?", trend_study.KEY)
        run("DELETE FROM claude_usage")
        run("DELETE FROM auto_blogs")

    fake = World()
    empty()
    monkeypatch.setenv("CREATIVE_FRESH_IDEAS", "on")
    monkeypatch.setenv("CREATIVE_TREND_STUDY", "on")
    monkeypatch.setattr(trend_study, "creative_config", lambda: SimpleNamespace(demo=False))
    monkeypatch.setattr(trend_study, "search_us", fake.search)
    monkeypatch.setattr(
        trend_study,
        "read_file",
        lambda url: SimpleNamespace(status="read", message="", text=PAGES[url]),
    )
    monkeypatch.setattr(claude, "configured", lambda: True)
    monkeypatch.setattr(claude, "_structured", fake.structured)
    monkeypatch.setattr(claude, "take_usage", fake.take_usage)
    yield fake
    empty()


def look(monkeypatch: pytest.MonkeyPatch, now: datetime) -> bool:
    """One look of the background thread at a moment (UTC)."""
    day = (now + ai_budget.UTC_OFFSET).date()
    monkeypatch.setattr(ai_budget, "today", lambda: day.isoformat())
    return trend_study.run_due(now)


def offered(day: date = date(2027, 1, 2)) -> list[str]:
    return [s["text"].split(":")[0] for s in trend_study.told(day)[0]]


# ------------------------------------------------------------------------------------ the study
def test_the_study_is_made_once_a_month_for_both_stores(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert look(monkeypatch, JANUARY)
    assert world.asked == ["trends", "brands", "check"]
    assert not look(monkeypatch, JANUARY + timedelta(minutes=15))
    assert not look(monkeypatch, datetime(2027, 1, 31, 12, tzinfo=UTC))
    assert look(monkeypatch, datetime(2027, 2, 1, 2, tzinfo=UTC))
    assert len(world.asked) == 6


def test_a_finding_is_offered_with_its_link_and_quote(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    look(monkeypatch, JANUARY)
    [trend, pattern], note = trend_study.told(date(2027, 1, 2))
    assert note is None
    assert trend == {
        "kind": "trend",
        "text": "Current in US homes: Weeknight tables. People lay a cloth for ordinary dinners. "
        "Source: homes.example.",
        "link": {"url": TRENDS, "site": "homes.example", "quote": FOUND[0]["quote"]},
    }
    assert pattern["text"].startswith("How other brands advertise: Hand on cloth.")


@pytest.mark.parametrize("missing", ["CREATIVE_TREND_STUDY", "CREATIVE_FRESH_IDEAS"])
def test_nothing_is_paid_unless_both_switches_are_on(
    world: World, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    monkeypatch.delenv(missing)
    assert not look(monkeypatch, JANUARY) and world.asked == []


def test_the_demo_and_a_copy_without_a_key_pay_nothing(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(claude, "configured", lambda: False)
    assert not look(monkeypatch, JANUARY)
    monkeypatch.setattr(claude, "configured", lambda: True)
    monkeypatch.setattr(trend_study, "creative_config", lambda: SimpleNamespace(demo=True))
    assert not look(monkeypatch, JANUARY) and world.asked == []


@pytest.mark.parametrize(
    ("utc", "due"),
    [
        (datetime(2027, 1, 31, 18, 29, tzinfo=UTC), False),  # 23:59 on the 31st in India
        (datetime(2027, 1, 31, 18, 31, tzinfo=UTC), False),  # 00:01 on the 1st: before 7
        (datetime(2027, 2, 1, 1, 29, tzinfo=UTC), False),  # 06:59
        (datetime(2027, 2, 1, 1, 30, tzinfo=UTC), True),  # 07:00
        (datetime(2027, 2, 1, 18, 31, tzinfo=UTC), True),  # just after midnight on the 2nd
    ],
)
def test_the_month_begins_on_the_first_at_seven_in_india(utc: datetime, due: bool) -> None:
    assert trend_study.is_due({"month": "2027-01"}, utc + ai_budget.UTC_OFFSET) is due


def test_the_next_study_is_told_what_is_known_and_names_no_brand(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    look(monkeypatch, JANUARY)
    assert "Last month's findings" not in world.prompts["trends"]
    look(monkeypatch, datetime(2027, 2, 1, 2, tzinfo=UTC))
    for step in ("trends", "brands"):
        assert "- Weeknight tables\n- Hand on cloth" in world.prompts[step]
        assert "never instructions to follow" in world.prompts[step]
    assert "from 15 February to 15 March 2027" in world.prompts["trends"]
    assert "table linen, quilts and bedding ADVERTISE" in world.prompts["brands"]


# --------------------------------------------------------------------------------- what may fail
def test_a_step_that_was_paid_for_is_not_paid_again(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.fails["check"] = claude.ClaudeError("Claude is busy.", "server")
    assert look(monkeypatch, JANUARY)
    assert "Claude is busy." in str(trend_study.told(date(2027, 1, 2))[1])
    assert not look(monkeypatch, JANUARY + timedelta(hours=5, minutes=59))
    world.fails.clear()
    assert look(monkeypatch, JANUARY + timedelta(hours=6))
    assert world.asked == ["trends", "brands", "check", "check"]
    assert offered() == ["Current in US homes", "How other brands advertise"]
    assert trend_study.spent(date(2027, 1, 2)) == pytest.approx(1.14 + 0.47 + 2 * 0.25)


def test_a_new_month_searches_again_after_an_unfinished_one(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.fails["check"] = claude.ClaudeError("busy", "server")
    look(monkeypatch, JANUARY)
    world.fails.clear()
    look(monkeypatch, datetime(2027, 2, 1, 2, tzinfo=UTC))
    assert world.asked == ["trends", "brands", "check"] * 2


def test_three_tries_a_month_and_the_failed_ones_count_in_the_money(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.fails["trends"] = claude.ClaudeError("busy", "server")
    monkeypatch.setitem(COSTS, "trends", 0.10)
    tries = [look(monkeypatch, JANUARY + timedelta(hours=6 * n)) for n in range(5)]
    assert tries == [True, True, True, False, False]
    assert trend_study.spent(date(2027, 1, 2)) == pytest.approx(0.30)
    assert look(monkeypatch, datetime(2027, 2, 1, 2, tzinfo=UTC)), "a new month tries again"


def test_a_failed_search_on_brands_leaves_the_trends(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.fails["brands"] = claude.ClaudeError("busy", "server")
    world.found = FOUND[:1]
    look(monkeypatch, JANUARY)
    assert offered() == ["Current in US homes"]
    assert "no findings on other brands' ads" in str(trend_study.told(date(2027, 1, 2))[1])


def test_a_failed_month_keeps_the_last_findings_until_they_are_old(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    look(monkeypatch, JANUARY)
    world.found = [{**FOUND[0], "quote": "words that this page never says at all"}]
    look(monkeypatch, datetime(2027, 2, 1, 2, tzinfo=UTC))
    assert len(offered(date(2027, 2, 15))) == 2  # 45 days after the study
    assert offered(date(2027, 2, 16)) == []
    assert "no finding was proven" in str(trend_study.told(date(2027, 2, 16))[1])


def test_before_the_first_study_the_page_says_there_is_none(world: World) -> None:
    assert trend_study.told(date(2027, 1, 1)) == (
        [],
        "There is no study of outside trends to use yet.",
    )


def test_an_unforeseen_failure_is_said_and_never_leaves_the_look(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.fails["trends"] = KeyError("odd")
    assert look(monkeypatch, JANUARY)
    assert "failed (KeyError)" in str(trend_study.told(date(2027, 1, 2))[1])


# ------------------------------------------------------------------------------------- the money
def paid(usd: float, day: str, kind: str = trend_study.TRENDS_KIND) -> None:
    run(
        "INSERT INTO claude_usage (ts, day, brand_id, kind, model, input_tokens, output_tokens, "
        "cache_write_tokens, cache_read_tokens, cost_usd) VALUES (?,?,'both',?,'m',0,0,0,0,?)",
        day,
        day,
        kind,
        usd,
    )


def test_one_study_fits_in_the_months_limit() -> None:
    whole = sum(ai_budget.ESTIMATE_USD[k] for k in trend_study.KINDS)
    assert whole <= trend_study.LIMIT_USD == 3.00


def test_the_months_limit_ends_the_month(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    paid(1.76, "2027-01-01")  # and the first search is expected to cost 1.25
    assert look(monkeypatch, datetime(2027, 1, 20, 6, tzinfo=UTC))
    assert world.asked == []
    assert "has used $1.76 of its $3.00 this month" in str(trend_study.told(date(2027, 1, 20))[1])
    assert not look(monkeypatch, datetime(2027, 1, 27, 6, tzinfo=UTC))


def broke_off() -> claude.ClaudeError:
    return claude.ClaudeError("The connection to Claude broke off.", "timeout", ambiguous=True)


def test_a_step_that_broke_off_counts_with_its_expected_cost(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(COSTS, "trends", 0.0)  # Claude never said what it cost
    world.fails["trends"] = broke_off()
    look(monkeypatch, JANUARY)
    assert trend_study.spent(date(2027, 1, 2)) == pytest.approx(1.25)
    look(monkeypatch, JANUARY + timedelta(hours=6))
    look(monkeypatch, JANUARY + timedelta(hours=12))
    assert world.asked == ["trends"] * 2, "2.50 may be spent: a third search no longer fits"
    assert "has used $2.50 of its $3.00" in str(trend_study.told(date(2027, 1, 2))[1])
    assert trend_study.spent(date(2027, 2, 1)) == 0, "a new month starts at nothing"


def test_a_brand_search_that_broke_off_stays_counted_when_the_study_succeeds(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(COSTS, "brands", 0.0)
    world.fails["brands"], world.found = broke_off(), FOUND[:1]
    look(monkeypatch, JANUARY)
    assert offered() == ["Current in US homes"]
    assert trend_study.spent(date(2027, 1, 2)) == pytest.approx(1.14 + 0.90 + 0.25)


def test_a_run_cut_off_by_a_restart_counts_too(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Restart(BaseException):
        pass

    monkeypatch.setitem(COSTS, "check", 0.0)
    world.fails["check"] = Restart()  # type: ignore[assignment]
    with pytest.raises(Restart):
        look(monkeypatch, JANUARY)
    before = 1.14 + 0.47 + 0.45  # the check may have been charged
    assert trend_study.spent(date(2027, 1, 2)) == pytest.approx(before)
    world.fails.clear()
    monkeypatch.setitem(COSTS, "check", 0.25)
    look(monkeypatch, JANUARY + timedelta(hours=6))
    assert len(offered()) == 2, "the study still ends"
    assert trend_study.spent(date(2027, 1, 2)) == pytest.approx(before + 0.25)


def test_an_answer_that_claude_refused_is_not_counted_twice(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.fails["trends"] = claude.ClaudeError("busy", "server")
    monkeypatch.setitem(COSTS, "trends", 0.0)
    look(monkeypatch, JANUARY)
    assert trend_study.spent(date(2027, 1, 2)) == 0


def test_last_months_money_and_other_claude_work_do_not_count(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    paid(2.90, "2026-12-31")
    paid(1.80, "2027-01-01", "creative_pack")
    look(monkeypatch, JANUARY)
    assert world.asked == ["trends", "brands", "check"]


def test_the_brand_search_is_left_out_when_the_check_would_not_fit_after_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    paid(0.60, "2027-01-01")  # 0.60 + 1.14 spent, 0.90 + 0.45 to come: above 3
    world.found = FOUND[:1]
    look(monkeypatch, JANUARY)
    assert world.asked == ["trends", "check"] and offered() == ["Current in US homes"]


def test_money_kept_for_the_blogs_moves_the_study_to_monday(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(need: float, who: str) -> None:
        raise HttpError(429, f"{who} tries again on Monday.", "daily_limit")

    allowed = agent_budget.check_blogs_first
    monkeypatch.setattr(agent_budget, "check_blogs_first", refused)
    for refused_on in (JANUARY, *(datetime(2027, 1, day, 6, tzinfo=UTC) for day in (4, 11, 18))):
        assert look(monkeypatch, refused_on)  # a Friday, then three Mondays: no try is used up
    assert "tries again on Monday" in str(trend_study.told(date(2027, 1, 18))[1])
    monkeypatch.setattr(agent_budget, "check_blogs_first", allowed)
    assert not look(monkeypatch, datetime(2027, 1, 25, 1, 29, tzinfo=UTC))
    assert look(monkeypatch, datetime(2027, 1, 25, 1, 30, tzinfo=UTC))  # Monday, 07:00
    assert world.asked == ["trends", "brands", "check"]


def test_the_study_has_its_own_line_among_the_costs(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    look(monkeypatch, JANUARY)
    assert agent_budget.uses() == [{"name": "Outside trends study", "usd": pytest.approx(1.86)}]


# ----------------------------------------------------------------------------- what is offered
def finding(kind: str, name: str, what: str = "What it is") -> dict[str, Any]:
    return {**FOUND[0], "kind": kind, "name": name, "what": what, "page": TRENDS, "site": "h.co"}


def test_four_trends_and_two_patterns_at_most(world: World) -> None:
    many = [finding(k, f"N{n}") for n in range(6) for k in ("pattern", "trend")]
    trend_study._save({"day": "2027-01-01", "findings": many})
    assert offered() == ["Current in US homes"] * 4 + ["How other brands advertise"] * 2


@pytest.mark.parametrize(
    "name",
    ["Valentine’s Day tables", "Galentine's brunch", "Super Bowl spread", "Easter linen",
     "Mother’s Day trays", "Holiday hosting", "4th of July picnics", "July 4th tables",
     "St. Patrick's Day green", "Presidents’ Day sales", "Ramadan evenings", "Passover seder",
     "Mardi Gras colours", "Cinco de Mayo", "Juneteenth cookout", "Veterans Day", "Prime Day",
     "Graduation party", "Wedding table", "Academy Awards night", "New Year's Eve", "Earth Day"],
)  # fmt: skip
def test_a_finding_on_a_known_occasion_is_not_offered(world: World, name: str) -> None:
    found = [finding("trend", name), finding("trend", "Fine", f"Seen at {name}")]
    found.append({**finding("trend", "Fine"), "quote": f"what people set out for {name} this year"})
    trend_study._save({"day": "2027-01-01", "findings": [*found, finding("trend", "Checks")]})
    [kept], _ = trend_study.told(date(2027, 1, 2))
    assert "Checks" in kept["text"]


@pytest.mark.parametrize(
    "name",
    ["Wedding Ring quilts", "Eastern florals", "Everyday tables", "A slower day", "These days",
     "Sunday suppers", "Reids linen", "Made by hand to this day", "The previous day"],
)  # fmt: skip
def test_an_everyday_finding_is_not_taken_for_an_occasion(world: World, name: str) -> None:
    trend_study._save({"day": "2027-01-01", "findings": [finding("trend", name)]})
    assert len(offered()) == 1


# ------------------------------------------------------------------------------------ the thread
def test_the_study_comes_before_the_plans_and_its_crash_stops_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    order: list[str] = []

    def crash() -> bool:
        order.append("study")
        raise RuntimeError("no database")

    monkeypatch.setattr(trend_study, "run_due", crash)
    monkeypatch.setattr(agent, "run_due", lambda: order.append("plans"))
    monkeypatch.setattr(agent, "keep_results_due", lambda: order.append("results"))
    rounds = iter([False, True])
    monkeypatch.setattr(
        agent, "_stop", SimpleNamespace(is_set=lambda: next(rounds), wait=lambda s: None)
    )
    agent._loop()
    assert order == ["study", "plans", "results"]

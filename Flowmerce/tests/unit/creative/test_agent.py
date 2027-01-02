"""The weekly Creative agent: its spending limits (blogs first), the facts, the cleaning of Claude's
plan, decisions, and when Monday's run is due. No network and no API key."""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from tests.fixtures.seo import local_client

from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.creative import (
    agent,
    agent_budget,
    agent_facts,
    fresh_facts,
    generate,
    products,
    prompts,
    service,
    tagging,
    test_plan,
)
from flowmerce.modules.seo.db import now, run
from flowmerce.modules.seo.integrations import claude
from flowmerce.modules.seo.services import ai_budget, auto_blog
from flowmerce.modules.seo.util import HttpError

RULE = {"min_spend": 100.0, "min_impressions": 100.0, "target_roas": 2.0, "breakeven_roas": 1.0}


def ad(ad_id: str, verdict: str, spend: float, value: float) -> dict[str, Any]:
    return {
        "adId": ad_id,
        "name": f"Ad {ad_id}",
        "verdict": verdict,
        "productTitle": None,
        "collectionTitle": None,
        "tags": {"hook_type": "gift_idea", "source": "ai"},
        "sums": {"spend": spend, "value": value, "purchases": 4},
        "rates": {"roas": round(value / spend, 2), "ctr": 1.2},
    }


PATTERNS: dict[str, Any] = {
    "from": "2026-11-05",
    "to": "2026-12-02",
    "currency": "INR",
    "rule": RULE,
    "verdicts": {"winner": 1, "average": 0, "loser": 2},
    "ads": [
        ad("1", "winner", 1000, 4000),
        ad("2", "loser", 900, 300),
        ad("3", "loser", 800, 200),
        ad("4", "insufficient_data", 5, 0),
    ],
    "dimensions": {},
}
LAST = {"1": "2026-12-02", "2": "2026-12-01", "3": "2026-11-10"}  # ad 3 is already off
CALENDAR = [
    {"season": "winter", "start": "01-01", "end": "02-29"},
    {"season": "holiday", "start": "11-15", "end": "12-31"},
]


def facts() -> list[dict[str, Any]]:
    return agent_facts.build(PATTERNS, LAST, [], CALENDAR, [], date(2026, 12, 3))


def fact_of(ad_id: str) -> str:
    return next(str(f["id"]) for f in facts() if f["adId"] == ad_id)


def work(**values: Any) -> dict[str, Any]:
    base = {
        "kind": "other",
        "title": "Check the landing page",
        "why": "Because",
        "action": "Look",
        "facts": ["F1"],
        "ad_fact": "",
        "concept": {"hook": ""},
    }
    return {**base, **values}


@pytest.fixture
def clean(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    def empty() -> None:
        run("DELETE FROM app_settings WHERE key LIKE 'creative_agent%' OR key = 'auto_blog'")
        run("DELETE FROM claude_usage")
        run("DELETE FROM auto_blogs")

    empty()
    monkeypatch.delenv("CREATIVE_TEST_PLAN", raising=False)
    monkeypatch.setattr(agent, "creative_config", lambda: SimpleNamespace(demo=False))
    monkeypatch.setattr(products, "require_live", lambda what: None)
    monkeypatch.setattr(claude, "configured", lambda: True)
    yield
    empty()


def spend(usd: float, kind: str, brand: str = "ridhi") -> None:
    run(
        "INSERT INTO claude_usage (ts, day, brand_id, kind, model, input_tokens, output_tokens, "
        "cache_write_tokens, cache_read_tokens, cost_usd) VALUES (?,?,?,?,'m',0,0,0,0,?)",
        now(),
        ai_budget.today(),
        brand,
        kind,
        usd,
    )


def blog(days: int, status: str = "planned", brand: str = "ridhi") -> None:
    day = date.fromisoformat(ai_budget.today()) + timedelta(days=days)
    run(
        "INSERT INTO auto_blogs (brand_id, publish_on, status, created_at, updated_at) "
        "VALUES (?,?,?,?,?)",
        brand,
        day.isoformat(),
        status,
        now(),
        now(),
    )


# ---------------------------------------------------------------------------- spending limits
def test_the_agent_stops_at_its_own_weekly_limit(clean: None) -> None:
    spend(1.25, agent_budget.PLAN_KIND)
    with pytest.raises(HttpError) as e:
        agent_budget.check(agent_budget.PLAN_KIND, "ridhi")
    assert e.value.status == 429 and "own limit" in e.value.message
    agent_budget.check(agent_budget.BRIEF_KIND, "ridhi")  # a smaller call still fits


def test_other_work_does_not_count_against_the_agent(clean: None) -> None:
    spend(5.0, "content_generation")
    assert agent_budget.spent() == 0
    agent_budget.check(agent_budget.PLAN_KIND, "ridhi")


def test_the_blogs_money_is_kept(clean: None, monkeypatch: pytest.MonkeyPatch) -> None:
    limit = ai_budget.status()["weekLimitUsd"]
    blog(1, "writing")
    need = auto_blog.BLOG_ESTIMATE_USD + agent_budget.RESERVE_USD
    spend(limit - need - 0.2, "content_generation")  # 0.20 above the blog's share: no plan fits
    with pytest.raises(HttpError) as e:
        agent_budget.check(agent_budget.PLAN_KIND, "ridhi")
    assert "kept for the blogs" in e.value.message
    ai_budget.check("content_generation")  # the blog itself still goes ahead
    agent_budget.check("creative_designer_brief", "ridhi")  # a person's own button is not held


def test_planned_blogs_count_only_while_automatic_blogs_are_on(clean: None) -> None:
    blog(1)
    blog(40, brand="cpc")  # its writing starts in another week
    assert agent_budget.blogs_due() == 0
    generate._write("auto_blog", {"enabled": True})
    assert agent_budget.blogs_due() == 1


def test_tagging_has_its_own_share_per_brand(clean: None) -> None:
    spend(agent_budget.TAG_WEEKLY_USD, agent_budget.TAG_KIND, "ridhi")
    with pytest.raises(HttpError):
        agent_budget.check(agent_budget.TAG_KIND, "ridhi")
    agent_budget.check(agent_budget.TAG_KIND, "cpc")


# -------------------------------------------------------------------------------------- facts
def test_facts_carry_flowmerces_figures_and_the_seasons() -> None:
    texts = " | ".join(f["text"] for f in facts())
    assert 'Winning ad "Ad 1" (running): spend 1,000 INR, ROAS 4.0' in texts
    assert "Ad 3" not in texts  # a losing ad that is already off needs nothing
    assert "Ad 4" not in texts  # not enough data to say anything
    assert "Season now: holiday, until 31 Dec 2026 (28 days left)" in texts
    assert "Coming season: winter starts 01 Jan 2027, in 29 days" in texts


def test_no_judged_ad_means_no_facts() -> None:
    quiet = {**PATTERNS, "ads": [PATTERNS["ads"][3]]}
    assert agent_facts.build(quiet, LAST, [], CALENDAR, [], date(2026, 12, 3)) == []


def test_a_tiring_ad_from_the_ads_diagnosis_is_a_fact() -> None:
    finding = {
        "entity": {"id": "1", "level": "ad"},
        "step": "ad",
        "status": "open",
        "severity": "act",
        "title": "The ad is tiring",
        "evidence": ["CTR 1.3% against 2.1%"],
    }
    built = agent_facts.build(
        PATTERNS, LAST, [finding, {**finding, "status": "done"}], CALENDAR, [], date(2026, 12, 3)
    )
    hits = [f for f in built if "tiring" in f["text"]]
    assert len(hits) == 1 and "CTR 1.3% against 2.1%" in hits[0]["text"]
    assert not hits[0]["canStop"]  # it still wins: renew it, never stop it


@pytest.mark.parametrize(
    ("values", "shop"),
    [
        ({"linkUrl": "https://www.amazon.com/dp/B0"}, "Amazon"),
        ({"linkUrl": "https://amzn.to/x"}, "Amazon"),
        ({"linkUrl": "https://a.co/d/1"}, "Amazon"),
        ({"linkUrl": "https://www.etsy.com/shop/x"}, "Etsy"),
        ({"linkUrl": "https://ridhiblockprint.com/amazon", "headline": "On Amazon"}, None),
        ({"linkUrl": None, "primaryText": "Find us on Amazon today"}, "Amazon"),
        ({"linkUrl": None, "primaryText": "Amazonite blue quilts"}, None),
    ],
)
def test_where_an_ad_sells(values: dict[str, Any], shop: str | None) -> None:
    assert agent_facts.marketplace({"tags": {}, **values}) == shop


def test_a_marketplace_ad_is_never_stopped_on_metas_figures() -> None:
    sold = {**PATTERNS["ads"][1], "linkUrl": "https://www.amazon.com/dp/B0"}
    patterns = {**PATTERNS, "ads": [PATTERNS["ads"][0], sold]}
    built = agent_facts.build(patterns, LAST, [], CALENDAR, [], date(2026, 12, 3))
    fact = next(f for f in built if f["adId"] == "2")
    assert "sells on Amazon" in fact["text"] and not fact["canStop"]
    asked = {"items": [work(kind="stop_ad", ad_fact=fact["id"]), work(ad_fact=fact["id"])]}
    assert [i["kind"] for i in agent_facts.clean_plan(asked, built)["items"]] == ["other"]


def test_two_ads_are_no_ground_to_judge_a_print() -> None:
    def group(value: str, ads: int) -> dict[str, Any]:
        sums = {"spend": 900, "purchases": 5}
        return {
            "value": value,
            "ads": ads,
            "verdict": "average",
            "sums": sums,
            "rates": {"roas": 1},
        }

    prints = [group("floral", 9), group("buti", 3), group("geometric", 2)]
    patterns = {**PATTERNS, "dimensions": {"print": prints}}
    built = agent_facts.build(patterns, LAST, [], CALENDAR, [], date(2026, 12, 3))
    texts = " | ".join(f["text"] for f in built)
    assert '"floral" (9 ads)' in texts and '"buti" (3 ads)' in texts and "geometric" not in texts


# ----------------------------------------------------------------------------- Claude's plan
def test_the_plan_keeps_only_work_that_rests_on_the_facts() -> None:
    f = facts()
    plan = agent_facts.clean_plan(
        {
            "summary": "s",
            "items": [
                work(title="No such fact", facts=["F99"]),
                work(title="Stop a winner", kind="stop_ad", ad_fact=fact_of("1")),
                work(title="Stop nothing", kind="stop_ad"),
                work(title="Stop the loser", kind="stop_ad", ad_fact=fact_of("2")),
                work(title="Ad without a hook", kind="new_ad"),
                work(
                    title="New version",
                    kind="new_version",
                    ad_fact=fact_of("1"),
                    concept={"hook": "Made by hand", "funnel_stage": "nonsense"},
                ),
            ],
        },
        f,
    )
    assert [i["title"] for i in plan["items"]] == ["Stop the loser", "New version"]
    assert plan["items"][0]["evidence"] == [f[0]["text"]]  # printed by Flowmerce, not by Claude
    assert plan["items"][0]["adId"] == "2"
    assert plan["items"][1]["concept"]["funnel_stage"] == "tof"


def test_at_most_five_pieces_of_work() -> None:
    plan = agent_facts.clean_plan({"items": [work(title=f"T{n}") for n in range(9)]}, facts())
    assert len(plan["items"]) == 5


# ------------------------------------------------------------------------------------ the run
class Asked:
    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.systems: list[str] = []

    def __call__(self, system: Any, prompt: str, schema: Any, effort: str, **kw: Any) -> Any:
        self.prompts.append(prompt)
        self.systems.append(system)
        items = [
            work(title="Stop the loser", kind="stop_ad", ad_fact=fact_of("2")),
            work(title="Gift ad", kind="new_ad", concept={"hook": "A gift made by hand"}),
        ]
        return {"summary": "Two things.", "items": items}, "claude-test"


@pytest.fixture
def world(clean: None, monkeypatch: pytest.MonkeyPatch) -> Asked:
    asked = Asked()
    nothing = {"tagged": 0, "taggedIds": [], "failed": [], "untaggedLeft": 0}
    monkeypatch.setattr(products, "sync", lambda brand: {})
    monkeypatch.setattr(products, "listing", lambda brand: [])
    monkeypatch.setattr(tagging, "tag_ads", lambda *a, **k: nothing)
    monkeypatch.setattr(tagging, "tag_products", lambda *a, **k: nothing)
    monkeypatch.setattr(service, "creative_patterns", lambda brand: PATTERNS)
    rows = [{"ad_id": i, "day": d, "impressions": 9} for i, d in LAST.items()]
    monkeypatch.setattr(service, "_rows", lambda *a: (rows, "live", "INR"))
    monkeypatch.setattr(service, "rules", lambda brand: {"seasons": CALENDAR})
    monkeypatch.setattr(service, "concepts", lambda brand: {"concepts": [{"title": "Old idea"}]})
    monkeypatch.setattr(agent, "_findings", lambda brand: [])
    monkeypatch.setattr(
        ads_data, "account", lambda key: {"last_run_at": datetime.now(UTC).isoformat()}
    )
    monkeypatch.setattr(claude, "_structured", asked)
    monkeypatch.setattr(
        claude, "take_usage", lambda: {"model": "claude-opus-5-5", "outputTokens": 1000}
    )
    return asked


def test_a_run_keeps_the_plan_and_records_its_cost_as_the_agents(world: Asked) -> None:
    agent._work("ridhi", "me")
    st = agent.state("ridhi")
    assert [i["title"] for i in st["items"]] == ["Stop the loser", "Gift ad"]
    assert st["error"] is None and not st["running"]
    assert agent_budget.spent((agent_budget.PLAN_KIND,)) == pytest.approx(0.02)
    assert "Old idea" in world.prompts[0] and "Winning ad" in world.prompts[0]


def test_old_meta_figures_cost_nothing(world: Asked, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ads_data, "account", lambda key: {"last_run_at": "2026-11-01T00:00:00Z"})
    agent._work("ridhi", "me")
    assert world.prompts == [] and "2026-11-01" in agent.state("ridhi")["error"]


def test_a_failed_run_keeps_last_weeks_plan(world: Asked, monkeypatch: pytest.MonkeyPatch) -> None:
    agent._work("ridhi", "me")

    def busy(*a: Any, **k: Any) -> Any:
        raise claude.ClaudeError("Claude is busy.", "server")

    monkeypatch.setattr(claude, "_structured", busy)
    agent._work("ridhi", "me")
    st = agent.state("ridhi")
    assert st["error"] == "Claude is busy." and len(st["items"]) == 2


# --------------------------------------------------------------------------------- decisions
@pytest.fixture
def planned(world: Asked, monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    saved: list[dict[str, Any]] = []

    def save(brand: str, concept: dict[str, Any], by: str) -> dict[str, Any]:
        saved.append(concept)
        return {"concept": {"id": 7}}

    monkeypatch.setattr(service, "save_concept", save)
    agent._work("ridhi", "me")
    return saved


def ids() -> list[str]:
    return [i["id"] for i in agent.state("ridhi")["items"]]


def test_approving_an_ad_saves_the_idea_once(planned: list[dict[str, Any]]) -> None:
    for _ in range(2):  # a double click
        agent.decide("ridhi", ids()[1], "approve", "", "me")
    assert len(planned) == 1 and planned[0]["hook"] == "A gift made by hand"
    assert agent.state("ridhi")["items"][1]["conceptId"] == "7"


@pytest.mark.parametrize(("switch", "cards_made"), [("on", 1), ("", 0)])
def test_an_approved_ad_goes_on_the_board_once_while_it_is_on(
    planned: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch, switch: str, cards_made: int
) -> None:
    from flowmerce.modules.creative import cards

    monkeypatch.setenv("CREATIVE_TO_MAKE", switch)
    made: list[Any] = []
    monkeypatch.setattr(cards, "start_concept", lambda brand, c, by: made.append((c["id"], by)))
    for _ in range(2):
        agent.decide("ridhi", ids()[1], "approve", "", "me")
    assert made == [(7, "me")] * cards_made


def test_with_the_board_on_an_approved_new_ad_is_not_left_to_finish(
    planned: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    from flowmerce.modules.creative import cards

    monkeypatch.setattr(cards, "start_concept", lambda *_a: None)
    monkeypatch.setenv("CREATIVE_TO_MAKE", "")  # whatever this computer's own .env says
    agent.decide("ridhi", ids()[1], "approve", "", "me")
    assert agent.waiting("ridhi")["todo"] == 1, "a brief to write on This week"
    monkeypatch.setenv("CREATIVE_TO_MAKE", "on")
    assert agent.waiting("ridhi")["todo"] == 0, "its card is the brief"


def test_an_approval_stands_when_its_card_cannot_be_saved(
    planned: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    from flowmerce.modules.creative import cards, versions

    def broken(*_a: Any) -> None:
        raise versions.NotReadyError("run the SQL")

    monkeypatch.setenv("CREATIVE_TO_MAKE", "on")
    monkeypatch.setattr(cards, "start_concept", broken)
    agent.decide("ridhi", ids()[1], "approve", "", "me")
    assert agent.state("ridhi")["items"][1]["status"] == "approved"


def test_with_the_claims_guard_an_idea_that_claims_too_much_cannot_be_approved(
    planned: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADS_CLAIMS_GUARD", "on")
    monkeypatch.setattr(agent, "_confirmed_claims", lambda brand: frozenset())
    item = agent.state("ridhi")["items"][1]
    agent._update("ridhi", item["id"], concept={**item["concept"], "hook": "Hand-quilted gift"})
    shown = agent.state("ridhi")["items"][1]
    assert shown["claimProblems"] == ["Says hand-quilted or hand-stitched: not confirmed."]
    with pytest.raises(ValueError, match="cannot be approved: Says hand-quilted"):
        agent.decide("ridhi", item["id"], "approve", "", "me")
    assert planned == [] and agent.state("ridhi")["items"][1]["status"] == "open"
    agent.decide("ridhi", item["id"], "skip", "wrong", "me")  # skipping is always allowed
    monkeypatch.setattr(agent, "_confirmed_claims", lambda brand: frozenset({"hand_quilted"}))
    agent.decide("ridhi", item["id"], "reopen", "", "me")
    agent.decide("ridhi", item["id"], "approve", "", "me")
    assert len(planned) == 1


def test_without_the_claims_guard_ideas_show_no_claim_problems(
    planned: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ADS_CLAIMS_GUARD", raising=False)  # whatever the local .env says
    assert all("claimProblems" not in i for i in agent.state("ridhi")["items"])


def test_the_brief_is_the_agents_cost_and_written_once(
    planned: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    kinds: list[str] = []

    def brief(brand: str, concept: str, by: str, kind: str) -> dict[str, Any]:
        kinds.append(kind)
        return {"brief": {"id": 3}}

    monkeypatch.setattr(generate, "designer_brief", brief)
    item = ids()[1]
    with pytest.raises(ValueError, match="approved"):
        agent.write_brief("ridhi", item, "me")
    agent.decide("ridhi", item, "approve", "", "me")
    agent.write_brief("ridhi", item, "me")
    agent.write_brief("ridhi", item, "me")
    assert kinds == [agent_budget.BRIEF_KIND]


def test_next_weeks_plan_keeps_unfinished_work_and_remembers_the_rest(
    world: Asked, planned: list[dict[str, Any]]
) -> None:
    stop, gift = ids()
    agent.decide("ridhi", stop, "approve", "", "me")  # to do in Meta, not done yet
    agent.decide("ridhi", gift, "skip", "not_useful", "me")
    agent._work("ridhi", "me")
    assert "skipped (not useful): Gift ad" in world.prompts[-1]
    items = agent.state("ridhi")["items"]
    assert len(items) == 3 and items[-1]["id"] == stop
    assert agent.waiting("ridhi")["open"] == 2 and agent.waiting("ridhi")["todo"] == 1
    agent.decide("ridhi", stop, "done", "", "me")
    assert agent.waiting("ridhi")["todo"] == 0


def test_two_plans_in_one_millisecond_never_share_an_id(
    world: Asked, planned: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    # CI, 16 Dec 2026: the next plan came in the same millisecond, so new work took the id of the
    # approved work carried over, and "done" found the new, open piece instead.
    first = ids()
    stamp = first[0].rsplit("-", 1)[0]
    monkeypatch.setattr(agent, "now", lambda: stamp)
    agent.decide("ridhi", first[0], "approve", "", "me")
    agent._work("ridhi", "me")
    now_ids = ids()
    assert len(now_ids) == len(set(now_ids)) == 3
    assert now_ids[-1] == first[0]  # the approved work keeps its id, below the new work
    agent.decide("ridhi", first[0], "done", "", "me")
    assert agent.waiting("ridhi")["todo"] == 0


def test_a_skip_can_be_taken_back_and_wrong_steps_are_refused(
    planned: list[dict[str, Any]],
) -> None:
    item = ids()[0]
    agent.decide("ridhi", item, "skip", "", "me")
    agent.decide("ridhi", item, "reopen", "", "me")
    with pytest.raises(ValueError, match="already open"):
        agent.decide("ridhi", item, "done", "", "me")
    with pytest.raises(products.NotFoundError):
        agent.decide("ridhi", "gone", "approve", "", "me")


# ------------------------------------------------------------------------------- every Monday
MONDAY = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)


def test_due_from_monday_morning_and_made_up_later_in_the_week() -> None:
    last_week = {"week": "2026-11-30"}
    assert not agent.is_due(last_week, MONDAY.replace(hour=7))
    assert agent.is_due(last_week, MONDAY)
    assert agent.is_due(last_week, MONDAY + timedelta(days=3))
    assert not agent.is_due({"week": "2026-12-07"}, MONDAY)


def test_retries_are_few_and_none_when_the_budget_said_no() -> None:
    tries = {"week": "2026-12-07", "n": 1, "last": MONDAY.isoformat()}
    assert not agent.is_due({"tries": tries}, MONDAY + timedelta(hours=5))
    assert agent.is_due({"tries": tries}, MONDAY + timedelta(hours=6))
    assert not agent.is_due({"tries": {**tries, "n": 3}}, MONDAY + timedelta(days=2))
    assert not agent.is_due({"tries": {**tries, "gave_up": True}}, MONDAY + timedelta(days=2))
    assert agent.is_due({"tries": {**tries, "gave_up": True}}, MONDAY + timedelta(days=7))


def test_nothing_runs_until_it_is_switched_on(
    world: Asked, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent, "is_due", lambda saved, local: not saved.get("items"))
    assert agent.run_due() == [] and world.prompts == []
    agent.set_enabled(True, "me")
    assert agent.run_due() == ["ridhi", "cpc"]
    assert agent.run_due() == []


# ------------------------------------------------------------------------------------- routes
def test_routes(planned: list[dict[str, Any]]) -> None:
    from flowmerce.modules.seo.app import create_app

    client = local_client(create_app())
    client.headers["X-Requested-With"] = "blog-ops"
    st = client.get("/api/creative/agent?brand=ridhi").json()
    assert st["enabled"] is False and st["budget"]["limitUsd"] == 1.5
    body = {"id": st["items"][0]["id"], "action": "skip", "reason": "not_now"}
    out = client.post("/api/creative/agent/decide?brand=ridhi", json=body)
    assert out.json()["items"][0]["status"] == "skipped"
    assert client.patch("/api/creative/agent", json={"enabled": "yes"}).status_code == 400
    assert client.patch("/api/creative/agent", json={"enabled": True}).json()["enabled"] is True


# ----------------------------------------------------- ads that sold well before (CREATIVE_FADED)
def faded_facts(sold: dict[str, Any], ads: list[dict[str, Any]] | None = None) -> list[Any]:
    patterns = {**PATTERNS, "faded": sold, "ads": ads or PATTERNS["ads"]}
    built = agent_facts.build(patterns, LAST, [], CALENDAR, [], date(2026, 12, 3))
    return [f for f in built if f["text"].startswith(("Losing", "Faded"))]


def test_a_faded_ad_is_to_be_refreshed_even_when_it_is_off() -> None:
    [losing, faded] = faded_facts({"3": {"purchases": 204, "roas": 1.94, "lead": "3"}})
    assert (losing["adId"], faded["adId"]) == ("2", "3")
    assert "204 purchases at ROAS 1.94" in faded["text"] and "fresh version" in faded["text"]
    assert not faded["canStop"], "it is already off"


def test_a_running_faded_ad_is_no_longer_called_losing_and_may_be_stopped() -> None:
    [faded] = faded_facts({"2": {"purchases": 30, "roas": 2.0, "lead": "2"}})
    assert faded["text"].startswith("Faded") and faded["canStop"]


def test_copies_of_a_faded_ad_are_one_fact() -> None:
    known = {"purchases": 30, "roas": 2.0, "lead": "2"}
    [faded] = faded_facts({"2": known, "3": known})
    assert faded["adId"] == "2", "the copy most was spent on"


def test_a_prompt_says_which_losing_ad_sold_well_before() -> None:
    patterns = {**PATTERNS, "adCount": 4, "topLosers": PATTERNS["ads"][1:3], "topWinners": []}
    plain = prompts.patterns_for_prompt(patterns)
    assert plain and "note" not in plain and "soldBefore" not in plain["topLosers"][0]
    sold = {"2": {"purchases": 30, "roas": 2.0, "lead": "2"}}
    told = prompts.patterns_for_prompt({**patterns, "faded": sold})
    assert told and told["note"] == prompts.FADED_NOTE
    assert told["topLosers"][0]["soldBefore"] == {"purchases": 30, "roas": 2.0}
    assert "soldBefore" not in told["topLosers"][1]
    asked = prompts.ad_variations_prompt(patterns["ads"][1], {**patterns, "faded": sold}, "x")
    assert prompts.FADED_NOTE in asked.split("<patterns>")[0]


def test_a_copy_that_wins_is_never_said_to_have_worn_out() -> None:
    patterns = {**PATTERNS, "adCount": 4, "topLosers": [], "topWinners": PATTERNS["ads"][:1]}
    patterns["faded"] = {"1": {"purchases": 30, "roas": 2.0, "lead": "2"}}
    asked = prompts.ad_variations_prompt(patterns["ads"][0], patterns, "x")
    assert prompts.FADED_NOTE not in asked and "soldBefore" not in asked


# ------------------------------------------------------------- ads worth fixing (CREATIVE_FIX_ADS)
def test_an_ad_worth_fixing_is_a_fact_a_new_version_may_rest_on() -> None:
    fix = {"adId": "2", "adIds": ["2", "2b"], "text": "Lacking: the click."}
    videos = [("Rebuild the middle", "2b"), ("Same build again", "1")]
    patterns = {**PATTERNS, "fixes": [fix, {**fix, "adId": "gone"}]}
    built = agent_facts.build(patterns, LAST, [], CALENDAR, [], date(2026, 12, 3), videos=videos)
    [fact] = [f for f in built if f["text"].startswith("Ad worth fixing")]
    assert fact["adId"] == "2" and fact["text"].endswith("Lacking: the click.")
    assert not fact["canStop"], "to fix is not to stop"
    said = [f["text"] for f in built]
    assert "Rebuild the middle" not in said, "one ad is never told to rebuild two parts"
    assert "Same build again" in said
    asked = {"kind": "new_version", "title": "Fix it", "facts": [fact["id"]], "ad_fact": fact["id"]}
    plan = agent_facts.clean_plan({"items": [asked | {"concept": {"hook": "Guests?"}}]}, built)
    assert [i["adId"] for i in plan["items"]] == ["2"]


# --------------------------------------------------------------- fresh ideas (CREATIVE_FRESH_IDEAS)
EASTER = {"id": "S1", "kind": "occasion", "text": "Easter is on 28 Mar 2027."}
SPRING = {"id": "S2", "kind": "season", "text": "Coming season: spring."}


def with_fresh() -> list[dict[str, Any]]:
    day = date(2026, 12, 3)
    return agent_facts.build(PATTERNS, LAST, [], CALENDAR, [], day, fresh=[EASTER, SPRING])


def new_ad(title: str, *named: str) -> dict[str, Any]:
    return work(title=title, kind="new_ad", facts=list(named), concept={"hook": "Guests?"})


def test_the_sources_take_the_place_of_the_seasons() -> None:
    assert any("season" in f["text"].lower() for f in facts())
    built = with_fresh()
    assert [f["id"] for f in built if "season" in f["text"].lower()] == ["S2"]
    assert [f["id"] for f in built if f.get("fresh")] == ["S1", "S2"]


def test_a_new_ad_on_a_source_is_marked_fresh_with_the_source_first() -> None:
    items = [new_ad("Easter", "F1", "S1"), new_ad("Ours", "F1")]
    fresh, ours = agent_facts.clean_plan({"items": items}, with_fresh())["items"]
    assert fresh["fresh"] == EASTER["text"]
    assert fresh["evidence"][0] == "Fresh: not tested yet. Easter is on 28 Mar 2027."
    assert fresh["evidence"][1:] == ours["evidence"] and "fresh" not in ours


def test_a_new_ad_on_a_finding_keeps_its_link() -> None:
    link = {"url": "https://homes.example/a", "site": "homes.example", "quote": "lay a cloth"}
    trend = {"id": "S3", "kind": "trend", "text": "Current in US homes: Tables.", "link": link}
    day = date(2026, 12, 3)
    given = agent_facts.build(PATTERNS, LAST, [], CALENDAR, [], day, fresh=[EASTER, trend])
    items = [new_ad("Table", "S3", "F1"), new_ad("Easter", "S1")]
    on_trend, on_easter = agent_facts.clean_plan({"items": items}, given)["items"]
    assert on_trend["freshLink"] == link and "freshLink" not in on_easter


def test_only_a_new_ad_may_rest_on_a_source() -> None:
    winner = fact_of("1")
    version = {"kind": "new_version", "ad_fact": winner, "concept": {"hook": "Guests?"}}
    items = [
        work(title="An old ad for Easter", facts=["S1", winner], **version),
        work(title="On its ad", facts=[winner], **version),
        work(title="A job", kind="other", facts=["S1", "F1"]),
    ]
    [kept] = agent_facts.clean_plan({"items": items}, with_fresh())["items"]
    assert kept["title"] == "On its ad" and "fresh" not in kept


@pytest.mark.parametrize(
    "said", ["s1", " S1 ", "S1: Easter is on 28 Mar", "Easter (S1)", "[S1]", "S1 - Easter"]
)
def test_a_source_is_known_however_it_is_written(said: str) -> None:
    [item] = agent_facts.clean_plan({"items": [new_ad("A", said, "F1")]}, with_fresh())["items"]
    assert item["fresh"] == EASTER["text"]
    unknown = new_ad("Made up", said.replace("1", "9"), "F1")
    assert agent_facts.clean_plan({"items": [unknown]}, with_fresh())["items"] == []


def test_a_source_named_as_the_ad_still_marks_the_idea() -> None:
    named = new_ad("A", "F1") | {"ad_fact": "S1"}
    assert agent_facts.clean_plan({"items": [named]}, with_fresh())["items"][0]["fresh"]


def test_an_ads_name_is_not_a_source() -> None:
    for name in ("S2 | V3 | Quilt", "CR432: craft hook", "BOF1", "F1", "", None):
        assert agent_facts.source_number(name) is None


def test_an_idea_on_an_unknown_source_and_a_third_fresh_one_are_dropped() -> None:
    items = [
        new_ad("Made up", "F1", "S9"), new_ad("A", "S1"), new_ad("B", "S2"), new_ad("C", "S1"),
        new_ad("Ours", "F1"),
    ]
    plan = agent_facts.clean_plan({"items": items}, with_fresh())
    assert [i["title"] for i in plan["items"]] == ["A", "B", "Ours"]


@pytest.mark.parametrize("on", [True, False])
def test_the_plan_is_given_the_sources_only_while_the_switch_is_on(
    world: Asked, monkeypatch: pytest.MonkeyPatch, on: bool
) -> None:
    given = fresh_facts.Given([EASTER], [{"title": "Fig Cloth"}], 300, ["The sales are missing."])
    monkeypatch.setattr(fresh_facts, "gather", lambda *a: given)
    if on:
        monkeypatch.setenv("CREATIVE_FRESH_IDEAS", "on")
    agent._work("ridhi", "me")
    assert ("S1: Easter is on 28 Mar 2027." in world.prompts[0]) is on
    assert ("Fig Cloth" in world.prompts[0]) is on
    assert ("The sales are missing." in agent.state("ridhi")["notes"]) is on
    assert world.systems[0] == prompts.agent_system(on)
    assert (prompts.AGENT_FRESH in world.systems[0]) is on


# --------------------------------------------------------------------------------- finished tests
def test_the_plan_is_given_what_finished_tests_taught(
    world: Asked, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = "Changed on CR396: Hook. Opening 18% to 31%, passed its test."
    monkeypatch.setattr(test_plan, "lessons", lambda brand: [said] if brand == "ridhi" else [])
    agent._work("ridhi", "me")
    assert re.search(r"F\d+: A finished test of ours: " + re.escape(said), world.prompts[0])


def test_results_are_kept_once_a_day_and_one_brands_failure_stops_no_other(
    clean: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []

    def keep(brand: str) -> int:
        asked.append(brand)
        if brand == "ridhi":
            raise RuntimeError("no figures")
        return 2

    monkeypatch.setattr(test_plan, "is_due", lambda brand: brand not in asked)
    monkeypatch.setattr(test_plan, "keep_results", keep)
    monkeypatch.setenv("CREATIVE_TO_MAKE", "on")
    monkeypatch.setenv("CREATIVE_TEST_PLAN", "")
    assert agent.keep_results_due() == [] and asked == [], "off until it is switched on"
    monkeypatch.setenv("CREATIVE_TEST_PLAN", "on")
    assert agent.keep_results_due() == ["cpc"]
    assert agent.keep_results_due() == [] and asked == ["ridhi", "cpc"]

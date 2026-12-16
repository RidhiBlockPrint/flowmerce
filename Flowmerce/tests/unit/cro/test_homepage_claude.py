"""CRO Homepage ideas, phase B (cro/homepage_claude.py, owner 14 Dec 2026): our named figures, the
evidence check, what Claude is sent, when the weekly call runs and when the button refuses, the
page's view and marks on Claude's ideas. No network and no Claude: Supabase is a MockTransport and
Claude's answer, usage and the budget are faked.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from tests.unit.cro import test_homepage_ideas as hit
from tests.unit.cro.test_behaviour import CFG, STORE, FakeDb
from tests.unit.cro.test_homepage_ideas import (
    DONE_AT,
    OURS,
    Sites,
    Store,
    idea_db,
    marked,
    week_run,
)

from flowmerce.modules.cro import data
from flowmerce.modules.cro import homepage_claude as hc
from flowmerce.modules.cro import homepage_ideas as hi
from flowmerce.modules.cro import homepage_read as hr
from flowmerce.modules.seo.db import run
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient

# the fixtures of the Homepage ideas tests: data.py's change log and Experiments in memory, and
# the weekly figures faked
store = hit.store
figures = hit.figures

NY = ZoneInfo("America/New_York")
TUESDAY = datetime(2026, 12, 15, 14, 0, tzinfo=NY)  # week of Monday 14 Dec
WEEK = "2026-12-14"

FIGURES = {
    "ga4": {
        "visits": {
            "mobile": {"home_rate": 0.056, "store_rate": 0.029, "home_visits": 4000},
            "desktop": {"home_rate": 0.0794, "store_rate": None, "home_visits": 0},
        },
        "next": {
            "mobile": {"pages": [{"path": "/collections/rectangle-tablecloths", "share": 0.2121}]}
        },
    },
    "clarity": {
        "days": 30,
        "devices": {
            "mobile": {
                "scroll": 18.04,
                "problems": {"quick_backs": {"rate": 0.18}, "script_errors": {"rate": None}},
            },
            "tablet": {"scroll": 50.0},
        },
    },
}
NAMED = {
    "phone.home_order_rate_pct": 5.6,
    "phone.store_order_rate_pct": 2.9,
    "phone.home_visits": 4000.0,
    "phone.next_share_pct:/collections/rectangle-tablecloths": 21.2,
    "phone.scroll_pct": 18.0,
    "phone.quick_backs_pct": 18.0,
    "computer.home_order_rate_pct": 7.9,
}

TOP_BAR = {
    "role": "top_bar",
    "kind": "announcement-bar",
    "headings": [],
    "buttons": [],
    "prices": [],
    "text": "Order by Dec. 15 for \u201cChristmas\u201d delivery \u2014 free shipping over $150",
}
HERO_A = {
    "role": "section",
    "kind": "hero",
    "headings": ["The Gift Guide"],
    "buttons": ["Shop gifts under $50"],
    "prices": ["$48"],
    "text": "",
}
HERO_B = {
    "role": "section",
    "kind": "hero",
    "headings": ["Hand block printed in Jaipur"],
    "buttons": ["Shop tablecloths"],
    "prices": [],
    "text": "",
}
WORDS = {"a.example": hc.site_words([TOP_BAR, HERO_A]), "b.example": hc.site_words([HERO_B])}


def idea(**more: Any) -> dict[str, Any]:
    return {
        "title": "Gift guide in the top bar",
        "where": "Top bar",
        "change": "Add: Shop gifts under $50.",
        "signal": "gift_guide",
        "evidence": [{"site": "a.example", "words": "Order by Dec. 15 for Christmas"}],
        "figures": [{"name": "phone.home_order_rate_pct", "value": 5.6}],
        "why": "Homepage visitors buy most; a gift line gives them a place to start.",
        "measure": {"kind": "home_order_rate", "page": ""},
        "confidence": "medium",
        "confidence_why": "Two brands do it.",
        **more,
    }


def checked(*ideas: dict[str, Any], marked_keys: frozenset[str] = frozenset()) -> Any:
    return hc.check({"ideas": list(ideas)}, WORDS, OURS, NAMED, set(marked_keys), WEEK)


# ----------------------------------------------------------------------------- our figures
def test_our_figures_are_named_percentages_with_one_decimal() -> None:
    assert hc.our_figures(FIGURES) == NAMED


def test_no_figures_give_no_names() -> None:
    assert hc.our_figures(None) == {}
    assert hc.our_figures({"ga4": None, "clarity": None}) == {}


# ----------------------------------------------------------------------------- the evidence check
def test_an_idea_with_a_brands_words_and_our_figure_is_kept_and_keyed() -> None:
    kept, dropped = checked(idea())
    assert dropped == {}
    [got] = kept
    assert got["key"] == "gift_guide" and got["signal"] == "gift_guide"
    assert got["evidence"] == [{"site": "a.example", "words": "Order by Dec. 15 for Christmas"}]
    assert got["figures"] == [{"name": "phone.home_order_rate_pct", "value": 5.6}]
    assert got["measure"] == {"kind": "home_order_rate", "page": ""}
    assert got["confidence"] == "medium" and got["title"] == "Gift guide in the top bar"


def test_quotes_match_whatever_the_capitals_quote_marks_dashes_and_dots() -> None:
    quote = '\u2026ORDER BY DEC. 15 FOR "Christmas" delivery - free shipping\u2026'
    kept, _ = checked(idea(evidence=[{"site": "https://www.A.example/", "words": quote}]))
    assert kept[0]["evidence"][0]["site"] == "a.example"


def test_quotes_are_whole_words_and_invisible_marks_are_ignored() -> None:
    _, dropped = checked(idea(evidence=[{"site": "a.example", "words": "rder by Dec. 15"}]))
    assert dropped == {"quote_not_found": 1}
    words = {"a.example": hc.site_words([{"text": "Order\u200b by Dec\u00ad. 15 for Christmas"}])}
    kept, _ = hc.check({"ideas": [idea()]}, words, OURS, NAMED, set(), WEEK)
    assert len(kept) == 1


def test_a_figure_off_by_rounding_is_kept_with_the_stored_value() -> None:
    kept, _ = checked(idea(figures=[{"name": "phone.home_order_rate_pct", "value": 5.5}]))
    assert kept[0]["figures"][0]["value"] == 5.6


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"evidence": []}, "no_brand"),
        ({"evidence": [{"site": OURS, "words": "Order by Dec. 15"}]}, "own_site"),
        ({"evidence": [{"site": "c.example", "words": "Order by Dec. 15"}]}, "brand_not_read"),
        ({"evidence": [{"site": "a.example", "words": "Order"}]}, "short_quote"),
        ({"evidence": [{"site": "a.example", "words": "Gift Gu"}]}, "short_quote"),
        ({"evidence": [{"site": "a.example", "words": "Christmas"}]}, "short_quote"),
        ({"evidence": [{"site": "a.example", "words": "Order by Dec 20"}]}, "quote_not_found"),
        # words that are real, but on another brand's page
        ({"evidence": [{"site": "a.example", "words": "Hand block printed"}]}, "quote_not_found"),
        (
            {
                "evidence": [
                    {"site": "a.example", "words": "The Gift Guide"},
                    {"site": "b.example", "words": "Made by hand in Jaipur"},
                ]
            },
            "quote_not_found",
        ),
        ({"figures": []}, "no_figure"),
        ({"figures": [{"name": "phone.add_to_cart_pct", "value": 9.0}]}, "unknown_figure"),
        ({"figures": [{"name": "phone.home_order_rate_pct", "value": 5.8}]}, "figure_mismatch"),
        (
            {
                "figures": [
                    {"name": "phone.home_order_rate_pct", "value": 5.6},
                    {"name": "phone.scroll_pct", "value": 30},
                ]
            },
            "figure_mismatch",
        ),
        ({"figures": [{"name": "phone.scroll_pct", "value": "lots"}]}, "figure_mismatch"),
        ({"measure": {"kind": "revenue", "page": ""}}, "bad_measure"),
        ({"measure": {"kind": "next_page_share", "page": "/collections/quilts"}}, "bad_measure"),
        ({"signal": "free_shipping"}, "bad_signal"),
        ({"confidence": "certain"}, "bad_confidence"),
    ],
)
def test_an_idea_without_true_evidence_is_dropped(change: dict[str, Any], reason: str) -> None:
    kept, dropped = checked(idea(**change))
    assert kept == [] and dropped == {reason: 1}


@pytest.mark.parametrize(
    "change",
    [
        {"signal": "order_by"},
        {"title": "Put a Christmas order-by date in the top bar"},
        {"change": "Lead with: Order by Dec __ for Christmas delivery to the US."},
        {"change": "Add a last day to order line."},
        {"why": "Our Christmas cutoff comes earlier than for US brands."},
        {"where": "Top bar, after the shipping cut-off date"},
        {"change": "Say gifts arrive in time for the holidays."},
        {"confidence_why": "Shoppers want it delivered before Christmas."},
        {"change": "Tell visitors it ships by Friday."},
        {"change": "Top bar: order before Dec 15."},
        {"change": "Show the holiday deadline in the top bar."},
        {"change": "Add an order deadline banner."},
        {"change": "Name the last shipping day."},
        {"change": "Add a ship-by date."},
        {"change": "Last chance to order for Christmas."},
        {"change": "Gifts ready in time for Hanukkah."},
        {"change": "Order by [date] for gifts."},
        {"change": "Say it ships before the 20th."},
        {"change": "Order by the 15th."},
        {"change": "Order by December 15."},
    ],
)
def test_an_idea_promising_a_delivery_date_is_dropped(change: dict[str, Any]) -> None:
    kept, dropped = checked(idea(**change))
    assert kept == [] and dropped == {"order_by_promise": 1}


@pytest.mark.parametrize(
    "words",
    [
        "Phone orders by device are steady.",
        "The hero photo is cut off on phones.",
        "Tablecloths order rate is 5.6%.",
        "Holiday tablecloths for your Christmas table.",
        "Most visitors arrive by phone.",
        "Visitors who arrive by marketing email.",
        "Shoppers arrive by Decorist links.",
        "Shoppers who arrive by search order more.",
        "List collections in order by sales.",
        "Sort bestsellers in order by price.",
        "Delivered by DHL Express in 5-7 days.",
        "Shipped by hand from Jaipur.",
        "Free shipping on orders over $150.",
        "Ships within 3 days.",
        "Show the gift card on the homepage and in the top bar.",
    ],
)
def test_plain_words_near_the_rule_are_kept(words: str) -> None:
    kept, dropped = checked(idea(change=words))
    assert len(kept) == 1 and dropped == {}


def test_a_brands_own_order_by_quote_is_still_evidence() -> None:
    # the default idea quotes "Order by Dec. 15 for Christmas" from a watched brand
    kept, _ = checked(idea())
    assert kept[0]["evidence"][0]["words"] == "Order by Dec. 15 for Christmas"


def test_claude_is_told_the_order_by_rule() -> None:
    assert "Never suggest an order-by date" in hc.SYSTEM
    assert "Never use the order_by signal" in hc.SYSTEM


def test_measures_need_the_figure_they_measure() -> None:
    share = {"kind": "next_page_share", "page": "/collections/rectangle-tablecloths"}
    kept, _ = checked(idea(measure=share))
    assert kept[0]["measure"] == share
    no_scroll = {k: v for k, v in NAMED.items() if not k.endswith("scroll_pct")}
    kept, dropped = hc.check(
        {"ideas": [idea(measure={"kind": "scroll", "page": "/x"})]},
        WORDS,
        OURS,
        no_scroll,
        set(),
        WEEK,
    )
    assert dropped == {"bad_measure": 1}
    kept, _ = checked(idea(measure={"kind": "scroll", "page": "/x"}))
    assert kept[0]["measure"] == {"kind": "scroll", "page": ""}  # a page only for next-page shares


def test_an_idea_the_team_marked_is_not_suggested_again() -> None:
    kept, dropped = checked(idea(), marked_keys=frozenset({"gift_guide"}))
    assert kept == [] and dropped == {"marked": 1}


def test_other_ideas_get_their_own_keys_and_a_signal_only_counts_once() -> None:
    other = idea(signal="other", title="Gifts under $50 first")
    kept, dropped = checked(idea(), idea(), other, other)
    assert [k["key"] for k in kept] == ["gift_guide", f"idea-{WEEK}-2", f"idea-{WEEK}-3"]
    assert dropped == {"repeated": 1}


def test_at_most_five_ideas_are_kept() -> None:
    kept, dropped = checked(*[idea(signal="other") for _ in range(7)])
    assert len(kept) == hc.MAX_IDEAS and dropped == {"too_many": 2}


def test_an_answer_that_is_not_a_list_of_ideas_keeps_nothing() -> None:
    assert hc.check({"ideas": "none"}, WORDS, OURS, NAMED, set(), WEEK) == ([], {})
    assert hc.check(None, WORDS, OURS, NAMED, set(), WEEK) == ([], {})
    assert hc.check({"ideas": ["x"]}, WORDS, OURS, NAMED, set(), WEEK) == ([], {"not_an_idea": 1})


def test_long_texts_are_cut() -> None:
    kept, _ = checked(idea(change="x " * 500, title="t" * 300))
    assert len(kept[0]["change"]) == 600 and len(kept[0]["title"]) == 120


# ----------------------------------------------------------------------------- what Claude gets
def reads() -> dict[str, dict[str, Any]]:
    return {
        OURS: {"week_start": WEEK, "sections": [HERO_B]},
        "a.example": {"week_start": WEEK, "sections": [TOP_BAR, HERO_A]},
        "b.example": {"week_start": "2026-12-07", "sections": [HERO_B]},
    }


def test_claude_gets_the_pages_the_signals_our_figures_and_the_marks_only() -> None:
    marks = {
        "gift_card": {"state": "done", "label": "Gift card", "live": "2026-12-10", "by": "x@y.z"},
        "press": {"state": "not_for_us", "label": "Press", "by": "x@y.z"},
    }
    f = hc.facts("Ridhi", OURS, reads(), NAMED, marks)
    assert set(f) == {
        "store",
        "our_homepage",
        "brands",
        "signals",
        "our_figures",
        "marked_done",
        "marked_not_for_us",
    }
    assert f["our_homepage"]["site"] == OURS and [b["site"] for b in f["brands"]] == [
        "a.example",
        "b.example",
    ]
    assert f["brands"][0]["sections"][0]["part"] == "top bar"
    assert f["brands"][1]["read_week"] == "2026-12-07"
    order_by = next(s for s in f["signals"] if s["key"] == "order_by")
    assert order_by["we_show_it"] is None and order_by["brands"][0]["site"] == "a.example"
    assert f["our_figures"] == NAMED
    assert f["marked_done"] == [
        {"key": "gift_card", "label": "Gift card", "live": "2026-12-10", "note": None}
    ]
    assert f["marked_not_for_us"] == [{"key": "press", "label": "Press"}]
    assert "x@y.z" not in json.dumps(f)  # who marked is not sent
    assert hc.prompt(f).endswith(json.dumps(f, ensure_ascii=False, separators=(",", ":")))


def test_the_answer_shape_offers_the_ten_signals_and_other() -> None:
    props = hc.schema()["properties"]["ideas"]["items"]["properties"]
    assert props["signal"]["enum"][-1] == "other" and len(props["signal"]["enum"]) == 11
    assert props["measure"]["properties"]["kind"]["enum"] == list(hc.MEASURES)


# ----------------------------------------------------------------------------- the page's view
def test_the_page_shows_the_newest_ideas_and_a_newer_failure() -> None:
    made = {"made_at": "2026-12-08T10:00:00+00:00", "by": "weekly", "items": [{"key": "a"}]}
    rows = [
        {"week_start": WEEK, "ideas": {"error": "Over budget.", "error_at": "2026-12-15T10:00"}},
        {"week_start": "2026-12-07", "ideas": {**made, "dropped": {"short_quote": 2}}},
    ]
    got = hc.view(rows)
    assert got["week"] == "2026-12-07" and got["items"] == [{"key": "a"}]
    assert got["dropped"] == 2 and got["error"] == "Over budget."
    older = {**made, "error": "Claude failed.", "error_at": "2026-12-07T10:00"}
    assert hc.view([{"week_start": "2026-12-07", "ideas": older}])["error"] is None
    empty = hc.view([{"week_start": WEEK, "ideas": []}])
    assert empty["items"] == [] and empty["week"] is None and empty["error"] is None


# ----------------------------------------------------------------------------- the weekly call
class FakeClaude:
    """Claude's answer, its usage record and the budget, faked; records what was asked."""

    def __init__(self, answer: Any = None, fail: Exception | None = None) -> None:
        self.answer = answer if answer is not None else {"ideas": [idea()]}
        self.fail = fail
        self.asked: list[str] = []
        self.recorded: list[tuple[str, str]] = []
        self.refuse_budget = False
        self.pending: dict[str, Any] = {}  # usage not yet taken; calls add up, like the real one
        self.usages: list[dict[str, Any]] = []

    def structured(self, system: str, prompt: str, schema: Any, effort: str, **kw: Any) -> Any:
        self.asked.append(prompt)
        self.pending = {"model": "claude-opus-5-5", "calls": self.pending.get("calls", 0) + 1}
        if self.fail:
            raise self.fail
        return self.answer, "claude-opus-5-5"

    def check(self, kind: str) -> None:
        if self.refuse_budget:
            raise HttpError(429, "This week's Claude limit is used up.", "daily_limit")

    def record(self, usage: Any, brand: str, kind: str) -> float:
        if not usage:
            return 0.0
        self.recorded.append((brand, kind))
        self.usages.append(usage)
        return 0.1234

    def usage(self) -> dict[str, Any]:
        got, self.pending = self.pending, {}
        return got


@pytest.fixture
def ai(monkeypatch: pytest.MonkeyPatch) -> FakeClaude:
    fake = FakeClaude()
    monkeypatch.setattr(hc.claude, "configured", lambda: True)
    monkeypatch.setattr(hc.claude, "_structured", fake.structured)
    monkeypatch.setattr(hc.claude, "take_usage", fake.usage)
    monkeypatch.setattr(hc.ai_budget, "check", fake.check)
    monkeypatch.setattr(hc.ai_budget, "record", fake.record)
    return fake


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CRO_HOMEPAGE_IDEAS", "true")
    monkeypatch.setenv("CRO_HOMEPAGE_READ", "true")
    monkeypatch.setattr(hc.data, "store_row", lambda store, c=None: STORE)
    monkeypatch.setattr(hc.clarity, "web_address", lambda b: "www." + OURS)
    hr.set_sites("ridhi", ["a.example", "b.example"], frozenset(), "x")
    hc._running.clear()
    data._stores.clear()
    yield
    hc._running.clear()
    data._stores.clear()
    run("DELETE FROM app_settings WHERE key LIKE 'cro_homepage_sites:%'")


def read_row(site: str, week: str, *sections: dict[str, Any]) -> dict[str, Any]:
    return {"site": site, "week_start": week, "status": "read", "sections": list(sections)}


def ideas_db(*rows: dict[str, Any], sites: tuple[str, ...] = ("a.example", "b.example")) -> FakeDb:
    db = FakeDb()
    db.tables[hi.IDEA_TABLE] = list(rows) or [{"week_start": WEEK, "figures": FIGURES, "marks": {}}]
    db.tables[hi.READ_TABLE] = [read_row(OURS, WEEK, HERO_B)] + [
        read_row(s, WEEK, *({"a.example": [TOP_BAR, HERO_A]}.get(s, [HERO_B]))) for s in sites
    ]
    return db


def client(db: FakeDb) -> SupabaseClient:
    return SupabaseClient(CFG, httpx.MockTransport(db))


def saved(db: FakeDb) -> list[dict[str, Any]]:
    return [w[3] for w in db.writes if w[0] == "PATCH" and w[1] == hi.IDEA_TABLE]


def test_the_week_makes_checked_ideas_and_saves_them_with_the_cost(ai: FakeClaude) -> None:
    db = ideas_db()
    assert hc.weekly("RBP", client(db), TUESDAY) == "made"
    [body] = saved(db)
    got = body["ideas"]
    assert [x["key"] for x in got["items"]] == ["gift_guide"]
    assert got["by"] == "weekly" and got["model"] == "claude-opus-5-5"
    assert got["brands"] == ["a.example", "b.example"] and got["dropped"] == {}
    assert body["cost_usd"] == 0.1234 and ai.recorded == [("ridhi", "cro_homepage")]
    [patch] = [w for w in db.writes if w[0] == "PATCH"]
    assert patch[2]["week_start"] == f"eq.{WEEK}" and patch[2]["store_id"] == f"eq.{STORE['id']}"
    sent = json.loads(ai.asked[0].split("\n\n", 1)[1])
    assert sent["our_figures"]["phone.home_order_rate_pct"] == 5.6
    assert [b["site"] for b in sent["brands"]] == ["a.example", "b.example"]


def test_dropped_ideas_are_counted_not_saved(ai: FakeClaude) -> None:
    ai.answer = {
        "ideas": [
            idea(),
            idea(signal="other", evidence=[{"site": "a.example", "words": "Made up words"}]),
        ]
    }
    db = ideas_db()
    hc.weekly("RBP", client(db), TUESDAY)
    got = saved(db)[0]["ideas"]
    assert len(got["items"]) == 1 and got["dropped"] == {"quote_not_found": 1}


def test_a_week_is_asked_once_even_after_a_failure(ai: FakeClaude) -> None:
    failed = {"error": "Claude failed.", "error_at": "2026-12-15T10:00:00+00:00"}
    db = ideas_db({"week_start": WEEK, "figures": FIGURES, "marks": {}, "ideas": failed})
    assert hc.weekly("RBP", client(db), TUESDAY) == "done"
    assert ai.asked == [] and saved(db) == []


def test_the_switch_off_or_no_claude_asks_nothing(
    ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = ideas_db()
    monkeypatch.setenv("CRO_HOMEPAGE_IDEAS", "false")
    assert hc.weekly("RBP", client(db), TUESDAY) == "off"
    monkeypatch.setenv("CRO_HOMEPAGE_IDEAS", "true")
    monkeypatch.setattr(hc.claude, "configured", lambda: False)
    assert hc.weekly("RBP", client(db), TUESDAY) == "not_configured"
    assert ai.asked == [] and db.writes == []


@pytest.mark.parametrize(
    "db",
    [
        ideas_db(sites=("a.example",)),  # one brand read
        ideas_db({"week_start": WEEK, "figures": {"ga4": None}, "marks": {}}),  # no figures
        ideas_db({"week_start": "2026-12-07", "figures": FIGURES, "marks": {}}),  # last week's row
    ],
)
def test_nothing_is_asked_before_the_week_is_ready(ai: FakeClaude, db: FakeDb) -> None:
    assert hc.weekly("RBP", client(db), TUESDAY) == "not_ready"
    assert ai.asked == [] and saved(db) == []


def test_a_refused_budget_sends_nothing_and_keeps_last_weeks_ideas(ai: FakeClaude) -> None:
    ai.refuse_budget = True
    ai.pending = {"model": "an earlier call on this thread", "calls": 3}
    db = ideas_db()
    assert hc.weekly("RBP", client(db), TUESDAY) == "failed"
    assert ai.asked == [] and ai.recorded == []
    [body] = saved(db)
    assert body["ideas"]["error"].startswith("This week's Claude limit")
    assert "cost_usd" not in body


def test_only_this_calls_usage_is_booked_to_the_ideas(ai: FakeClaude) -> None:
    ai.pending = {"model": "an earlier call on this thread", "calls": 3}
    assert hc.weekly("RBP", client(ideas_db()), TUESDAY) == "made"
    assert ai.usages == [{"model": "claude-opus-5-5", "calls": 1}]


def test_a_failed_call_is_paid_for_and_keeps_the_ideas_already_made(ai: FakeClaude) -> None:
    ai.fail = hc.claude.ClaudeError(
        "Claude returned output that is not valid JSON.", "invalid_output"
    )
    made = {"made_at": "2026-12-15T09:00:00+00:00", "by": "x", "items": [{"key": "press"}]}
    row = {"week_start": WEEK, "figures": FIGURES, "marks": {}, "ideas": made, "cost_usd": 0.1}
    db = ideas_db(row)
    with pytest.raises(hc.claude.ClaudeError):
        hc._ask(client(db), hc._inputs("RBP", client(db), TUESDAY), TUESDAY, "x")
    [body] = saved(db)
    assert (
        body["ideas"]["items"] == [{"key": "press"}] and "not valid JSON" in body["ideas"]["error"]
    )
    assert ai.recorded == [("ridhi", "cro_homepage")] and body["cost_usd"] == pytest.approx(0.2234)


def test_ideas_are_asked_for_once_the_weekly_read_is_complete(
    figures: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CRO_HOMEPAGE_READ", "true")
    hi._state.clear()
    asked: list[str] = []
    monkeypatch.setattr(hc, "weekly", lambda store, c, now: asked.append(store) or "made")
    hr.set_sites("ridhi", ["a.example"], frozenset(), "x")
    got = week_run(FakeDb(), Sites({"a.example": "failed"}))
    assert asked == [] and got["complete"] is False  # a site to read again: not yet
    hi._state.clear()
    got = week_run(FakeDb(), Sites({}))
    assert asked == ["RBP"] and got["ideas"] == "made"
    hi._state.clear()


# ----------------------------------------------------------------------------- the button
class SyncThread:
    def __init__(self, target: Any, args: tuple[Any, ...], name: str, daemon: bool) -> None:
        self.target, self.args = target, args

    def start(self) -> None:
        self.target(*self.args)


def press(db: FakeDb, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setattr(hc, "cro_client", lambda: client(db))
    monkeypatch.setattr(hc.threading, "Thread", SyncThread)
    return hc.start("ridhi", "maya@ridhi.example", TUESDAY)


def test_the_button_makes_ideas_by_the_person_who_pressed(
    ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = ideas_db()
    assert press(db, monkeypatch) == {"running": True}
    assert saved(db)[0]["ideas"]["by"] == "maya@ridhi.example"
    assert not hc.running("ridhi")


def test_other_ideas_get_new_keys_each_time_ideas_are_made(
    ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    ai.answer = {"ideas": [idea(signal="other")]}
    db = ideas_db()
    press(db, monkeypatch)  # 14:00 in New York is 19:00 UTC
    assert saved(db)[0]["ideas"]["items"][0]["key"] == "idea-20261215190000-1"


def test_the_week_waits_while_the_buttons_call_runs(ai: FakeClaude) -> None:
    hc._running.add("ridhi")
    db = ideas_db()
    assert hc.weekly("RBP", client(db), TUESDAY) == "running"
    assert ai.asked == [] and saved(db) == []
    hc._running.clear()
    assert hc.weekly("RBP", client(db), TUESDAY) == "made"
    assert not hc.running("ridhi")


def test_the_button_refuses_a_second_time_the_same_store_day(
    ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 04:00 UTC on 15 Dec is still 14 Dec in New York: yesterday, so allowed
    yesterday = {"made_at": "2026-12-15T04:00:00+00:00", "items": []}
    row = {"week_start": WEEK, "figures": FIGURES, "ideas": yesterday, "cost_usd": 0.1}
    db = ideas_db(row)
    assert press(db, monkeypatch)
    assert saved(db)[0]["cost_usd"] == 0.2234  # the week's calls add up
    today = {"made_at": "2026-12-15T06:00:00+00:00", "items": []}
    with pytest.raises(hc.IdeasError, match="already asked for ideas today"):
        press(ideas_db({"week_start": WEEK, "figures": FIGURES, "ideas": today}), monkeypatch)
    failed = {"made_at": "2026-12-14T10:00:00+00:00", "error": "x", "error_at": today["made_at"]}
    with pytest.raises(hc.IdeasError, match="already asked for ideas today"):  # a paid failure
        press(ideas_db({"week_start": WEEK, "figures": FIGURES, "ideas": failed}), monkeypatch)
    assert not hc.running("ridhi") and len(ai.asked) == 1


def test_the_button_refuses_before_spending(
    ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    ai.refuse_budget = True
    with pytest.raises(HttpError) as e:
        press(ideas_db(), monkeypatch)
    assert e.value.status == 429 and ai.asked == [] and not hc.running("ridhi")
    ai.refuse_budget = False
    with pytest.raises(hc.IdeasError, match="at least 2"):
        press(ideas_db(sites=("a.example",)), monkeypatch)
    monkeypatch.setenv("CRO_HOMEPAGE_READ", "false")
    with pytest.raises(hc.IdeasError, match="homepage read is switched off"):
        press(ideas_db(), monkeypatch)
    monkeypatch.setenv("CRO_HOMEPAGE_IDEAS", "false")
    with pytest.raises(hc.IdeasError, match="switched off"):
        press(ideas_db(), monkeypatch)
    assert ai.asked == []


def test_a_second_press_while_running_starts_nothing(
    ai: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    hc._running.add("ridhi")
    db = ideas_db()
    assert press(db, monkeypatch) == {"running": True}
    assert ai.asked == [] and db.writes == []


# ----------------------------------------------------------------------------- marks and the page
def test_one_of_claudes_own_ideas_can_be_marked_done(store: Store) -> None:
    own = {"key": f"idea-{WEEK}-2", "title": "Gifts under $50 first", "change": "Move gifts up."}
    db = idea_db({"week_start": WEEK, "marks": {}, "ideas": {"items": [own]}})
    got = marked(db, {"key": own["key"], "state": "done", "live": "2026-12-14"})
    assert got["mark"]["label"] == "Gifts under $50 first"
    assert store.lines[0]["change"] == "Homepage: Gifts under $50 first"
    assert store.checks[0]["rec_key"] == f"homepage:idea-{WEEK}-2"
    assert store.checks[0]["hypothesis"].startswith("Move gifts up.")
    with pytest.raises(hi.MarkError, match="Choose one of the ideas"):
        marked(db, {"key": f"idea-{WEEK}-9", "state": "not_for_us"})


def test_an_idea_made_again_since_can_still_be_undone(store: Store) -> None:
    mark = {"state": "done", "label": "Gifts under $50 first", "at": "2026-12-14T10:00:00+00:00"}
    row = {"week_start": WEEK, "marks": {"idea-1": mark}, "ideas": {"items": []}}
    db = idea_db(row)
    assert marked(db, {"key": "idea-1", "state": "undone"})["mark"] is None
    [patch] = [w for w in db.writes if w[0] == "PATCH"]
    assert patch[3]["marks"]["idea-1"]["state"] == "undone"
    assert patch[3]["marks"]["idea-1"]["label"] == "Gifts under $50 first"


def test_the_page_carries_the_ideas_and_says_when_the_newest_failed(
    monkeypatch: pytest.MonkeyPatch, figures: list[str]
) -> None:
    made = {"made_at": "2026-12-08T10:00:00+00:00", "items": [{"key": "order_by"}]}
    db = FakeDb()
    db.tables[hi.IDEA_TABLE] = [
        {
            "week_start": WEEK,
            "figures": FIGURES,
            "marks": {},
            "ideas": {"error": "Over budget.", "error_at": "2026-12-15"},
        },
        {
            "week_start": "2026-12-07",
            "figures": FIGURES,
            "marks": {},
            "ideas": made,
            "cost_usd": 0.12,
        },
    ]
    monkeypatch.setattr(hi, "cro_client", lambda: client(db))
    got = hi.for_tab("ridhi", DONE_AT)
    assert got["ideas"]["items"] == [{"key": "order_by"}] and got["ideas"]["cost_usd"] == 0.12
    assert "Over budget." in got["notes"]["ideas"]
    assert [w for w in db.writes if w[0] != "GET"] == []


def test_the_button_route_needs_the_csrf_header_and_says_when_it_is_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.fixtures.seo import local_client

    from flowmerce.modules.cro.config import set_cro_client
    from flowmerce.modules.seo.app import create_app
    from flowmerce.modules.shipping.config import ShippingConfig

    monkeypatch.setenv("CRO_HOMEPAGE_IDEAS", "false")
    set_cro_client(SupabaseClient(ShippingConfig("", "", "cro", 5, 0)))
    try:
        c = local_client(create_app())
        url = "/api/cro/homepage-ideas/make?brand=ridhi"
        assert c.post(url).status_code == 403
        r = c.post(url, headers={"X-Requested-With": "blog-ops"})
        assert r.status_code == 400 and "switched off" in r.json()["error"]
        assert c.get(url).json() == {"running": False}
    finally:
        set_cro_client(None)

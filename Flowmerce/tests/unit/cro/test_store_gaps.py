"""CRO > Action plan > "What to do now", the gaps found by looking at other stores (owner, 18 Dec
2026; docs/plans/cro-decisions.md, section 3): which store gets which gap, the two Flowmerce checks
itself at their edges, the order in the list, what waits until January, "Fixed" and opening
again, and the reading. No network: the database is a stand-in."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import data, recommendations, tap_facts
from flowmerce.modules.cro import decisions as dc
from flowmerce.modules.cro import service as cro_service
from flowmerce.modules.cro import store_gaps as sg
from flowmerce.modules.shipping.supabase import SupabaseError

NY = ZoneInfo("America/New_York")
TODAY = date(2026, 12, 18)
FINE = sg.SiteFacts(chats="", tests=20, unfinished=0)
RIDHI = {
    "restarting_timer",
    "add_to_cart_low",
    "delivery_date",
    "size_help",
    "size_filter",
    "wishlist",
}


def keys(cards: list[sg.Card]) -> list[str]:
    return [c.key.removeprefix(sg.PREFIX) for c in cards]


def need(key: str, store: str = "RBP", site: sg.SiteFacts | None = FINE) -> sg.Card:
    return next(c for c in sg.cards(store, TODAY, site) if c.key in (key, sg.PREFIX + key))


# ------------------------------------------------------------------------------ the team's gaps
def test_each_store_gets_its_own_gaps() -> None:
    assert set(keys(sg.cards("RBP", TODAY, FINE))) == RIDHI
    assert set(keys(sg.cards("CPC", TODAY, FINE))) == (RIDHI - {"size_filter"}) | {"sold_claims"}
    assert sg.cards("", TODAY, None) == []


@pytest.mark.parametrize("store", ["RBP", "CPC"])
def test_every_gap_says_when_it_was_seen_and_how_to_check_it(store: str) -> None:
    for c in sg.cards(store, TODAY, None):
        assert c.seen == date(2026, 12, 18) and c.check and c.steps and c.why
        assert c.key.startswith("store_gap:") and len(c.key) <= 300


def test_the_wording_is_the_store_s_own() -> None:
    assert "every new visitor" in need("restarting_timer").why
    assert "reached zero" in need("restarting_timer", "CPC").why
    assert "1,319 px" in need("add_to_cart_low").facts[0]
    assert "1,170 px" in need("add_to_cart_low", "CPC").facts[0]


# ------------------------------------------------------------------------- what Flowmerce checks
def test_two_chat_tools_are_named() -> None:
    site = sg.SiteFacts("Freshworks chat, Shopify chat", 0, 0)
    ridhi, cpc = need("two_chats", "RBP", site), need("two_chats", "CPC", site)
    assert "more than one chat tool: Freshworks chat, Shopify chat." in ridhi.why
    assert "covered the price" in ridhi.why and "covered the price" not in cpc.why
    assert ridhi.seen is None  # Flowmerce checks it: no "Fixed" button
    for none in (None, ""):
        assert "two_chats" not in keys(sg.cards("RBP", TODAY, sg.SiteFacts(none, 0, 0)))


@pytest.mark.parametrize(
    ("tests", "unfinished", "fires"),
    [(13, 10, True), (8, 2, True), (8, 1, False), (9, 2, False), (6, 6, True), (5, 5, False)],
)
def test_heavy_pages_need_enough_tests_and_a_quarter_not_finished(
    tests: int, unfinished: int, fires: bool
) -> None:
    got = [
        c for c in sg.cards("CPC", TODAY, sg.SiteFacts("", tests, unfinished)) if "heavy" in c.key
    ]
    assert bool(got) is fires
    if fires:
        assert f"could not finish {unfinished} of {tests} tests" in got[0].why


def test_what_is_not_known_is_said() -> None:
    assert sg.not_judged(FINE) == [] and sg.not_judged(None) == []
    got = sg.not_judged(sg.SiteFacts(None, sg.MIN_TESTS - 1, 0))
    assert "chat tools" in got[0] and "too few phone tests" in got[1]


# ------------------------------------------------------------------------------ order and waiting
@pytest.mark.parametrize(
    ("day", "rush"),
    [
        (date(2026, 11, 14), False),
        (date(2026, 11, 15), True),
        (date(2026, 12, 31), True),
        (date(2027, 1, 1), False),
    ],
)
def test_large_changes_wait_until_the_holidays_are_over(day: date, rush: bool) -> None:
    waiting = {c.key.removeprefix(sg.PREFIX) for c in sg.cards("RBP", day, FINE) if c.wait}
    later = {"delivery_date", "size_help", "size_filter", "wishlist"}
    assert waiting == (later if rush else set())


def test_the_list_starts_with_what_is_not_true_and_ends_with_what_can_wait() -> None:
    sure: dict[str, Any] = {
        "codes": [dc.Code("CYBER20", "2026-11-28", False)],
        "use": dc.CodeUse(100, {"CYBER20": 40}, {}),
        "ships_to": ["US"],
        "home": dc.Home(
            [{"role": "top_bar", "text": "Spend $500, get $50 off", "headings": []}], TODAY
        ),
        "now": dc.Period(2000, 50_000, 16_000_000, 15_000_000, 3_800_000),
        "before": dc.Period(1500, 50_000, 18_000_000, 15_000_000, 1_800_000),
        "order_values": [80.0] * 100,
    }
    site = sg.SiteFacts("Freshworks chat, Shopify chat", 13, 10)
    got = dc.decide(dc.Facts("Cotton Print Club", TODAY, **sure, code="CPC", site=site))
    assert [c["key"].removeprefix(sg.PREFIX) for c in got] == [
        "sold_claims",
        "restarting_timer",
        "old_codes",
        "spend_target",
        "two_chats",
        "add_to_cart_low",
        "discount_return",  # not sure
        "heavy_pages",
        "delivery_date",
        "size_help",
        "wishlist",
    ]
    assert [c["order"] for c in got] == list(range(len(got)))  # each its own place


def test_the_message_says_when_it_was_seen_how_to_check_and_when_to_start() -> None:
    got = {
        c["key"]: c for c in dc.decide(dc.Facts("Ridhi Block Print", TODAY, code="RBP", site=FINE))
    }
    late = got["store_gap:delivery_date"]
    assert late["seen"] == "2026-12-18" and late["wait"] == "Start in January"
    assert "We saw this on 18 Dec. Please look first if it is still there." in late["message"]
    assert f"How to check: {late['check']}" in late["message"]
    assert "When: start in January." in late["message"]
    assert "When:" not in got["store_gap:restarting_timer"]["message"]


# --------------------------------------------------------------------------- "Fixed" by the team
def answer() -> dict[str, Any]:
    cards = ["store_gap:restarting_timer", "old_codes", "store_gap:wishlist"]
    return {"on": True, "not_checked": [], "decisions": [{"key": k} for k in cards]}


def test_a_fixed_gap_leaves_the_list_and_keeps_its_store_day() -> None:
    saved = {
        "store_gap:restarting_timer": {
            "status": "done",
            "updated_at": "2026-12-19T03:00:00+00:00",  # still the 18th in New York
        },
        "store_gap:wishlist": {"status": "done", "updated_at": "2026-12-20T12:00:00+00:00"},
        "old_codes": {"status": "done", "updated_at": "2026-12-19T12:00:00+00:00"},
    }
    kept = answer()
    got = sg.split_fixed(kept, saved, NY)
    assert [c["key"] for c in got["decisions"]] == ["old_codes"]  # Flowmerce checks it: it stays
    assert [(c["key"], c["fixed_on"]) for c in got["fixed"]] == [
        ("store_gap:wishlist", "2026-12-20"),
        ("store_gap:restarting_timer", "2026-12-18"),
    ]
    assert kept == answer()  # the kept answer is shared and must not change


def test_ignored_cards_leave_the_list_but_a_payment_alert_never_does() -> None:
    when = {"status": "ignored", "updated_at": "2026-12-20T12:00:00+00:00"}
    kept = answer()
    kept["decisions"].append({"key": "no_orders", "urgent": True})
    got = sg.split_fixed(kept, {"old_codes": when, "no_orders": when}, NY)
    assert "old_codes" not in [c["key"] for c in got["decisions"]]
    assert "no_orders" in [c["key"] for c in got["decisions"]]
    assert [(c["key"], c["fixed_on"]) for c in got["ignored"]] == [("old_codes", "2026-12-20")]
    assert got["fixed"] == []


def test_a_gap_opened_again_is_back_in_the_list() -> None:
    saved = {"store_gap:wishlist": {"status": "open", "updated_at": "2026-12-20T12:00:00+00:00"}}
    got = sg.split_fixed(answer(), saved, NY)
    assert len(got["decisions"]) == 3 and got["fixed"] == []


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    data.forget_reads()
    monkeypatch.setenv("CRO_DECISIONS", "on")
    monkeypatch.setattr(
        cro_service, "_ctx", lambda b: ("RBP", NY, datetime(2026, 12, 18, 15, tzinfo=UTC))
    )
    seen: dict[str, Any] = {"built": 0, "saved": {}}

    def build(*_: Any) -> dict[str, Any]:
        seen["built"] += 1
        return {**answer(), "complete": True}

    monkeypatch.setattr(cro_service.decisions, "decisions", build)
    monkeypatch.setattr(cro_service.data, "rec_statuses", lambda store: seen["saved"])
    return seen


def test_marking_fixed_uses_the_action_plan_s_own_status(
    served: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def save(store: str, key: str, status: str, by: str) -> None:
        data.forget_reads(store)
        cro_service.decisions_part("ridhi")  # somebody opens the page while it is being saved
        served["saved"] = {key: {"status": status, "updated_at": "2026-12-18T15:00:00+00:00"}}

    monkeypatch.setattr(cro_service.data, "set_rec_status", save)
    assert cro_service.decisions_part("ridhi")["fixed"] == []
    for c in sg.cards("RBP", TODAY, None):
        out = cro_service.set_rec_status("ridhi", {"key": c.key, "status": "done"}, "Asha")
        assert out["tracking"] is None  # no experiment is started for it
    assert "done" in recommendations.STATUSES and "open" in recommendations.STATUSES
    assert [c["key"] for c in cro_service.decisions_part("ridhi")["fixed"]] == [
        "store_gap:wishlist"  # the last one saved
    ]
    data.forget_reads()


def test_when_the_statuses_cannot_be_read_every_gap_shows_and_it_is_said(
    served: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(store: str) -> Any:
        raise SupabaseError("unreachable", "no answer")

    monkeypatch.setattr(cro_service.data, "rec_statuses", down)
    out = cro_service.decisions_part("ridhi")
    assert len(out["decisions"]) == 3 and out["fixed"] == []
    assert out["not_checked"] == ["what the team marked as fixed"]
    monkeypatch.setattr(cro_service.data, "rec_statuses", lambda store: {})
    again = cro_service.decisions_part("ridhi")
    assert again["not_checked"] == [] and served["built"] == 1  # the kept answer stayed clean
    data.forget_reads()


# ----------------------------------------------------------------------------------- the reading
def database(monkeypatch: pytest.MonkeyPatch, tools: list[str], home_day: str) -> list[Any]:
    asked: list[Any] = []

    def select(table: str, params: Any, limit: int) -> Any:
        asked.append((table, list(params)))
        if table == tap_facts.TABLE:
            row = {
                "lab": {"tools": [{"name": "Freshworks chat", "ms": 725}]},
                "lab_day": "2026-12-18",
                "home": {"tools": tools},
                "home_day": home_day,
            }
            return SimpleNamespace(rows=[row])
        return SimpleNamespace(rows=[{"status": "ok"}] * 3 + [{"status": "did_not_finish"}] * 10)

    monkeypatch.setattr(sg, "cro_client", lambda: SimpleNamespace(select=select))
    monkeypatch.setattr(sg, "is_new_db", lambda c: True)
    monkeypatch.setattr(sg.data, "store_row", lambda store, c: {"id": "s1"})
    return asked


def test_the_stored_facts_are_read_for_the_last_seven_days(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = database(monkeypatch, ["Shopify chat"], "2026-12-16")
    got = sg.read_site("RBP", TODAY)
    assert got == sg.SiteFacts("Freshworks chat, Shopify chat", 13, 10)
    tests = dict(asked[1][1])
    assert tests["day"] == "gte.2026-12-12"  # seven days with today
    assert tests["page_path"] == "like./products/*" and tests["device"] == "eq.mobile"
    assert tests["source"] == "eq.lab" and tests["store_id"] == "eq.s1"
    assert tests["status"] == "in.(ok,did_not_finish)"


def test_one_chat_is_fine_and_an_old_homepage_read_is_not_known(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database(monkeypatch, [], "2026-12-16")
    assert sg.read_site("RBP", TODAY).chats == ""
    database(monkeypatch, ["Shopify chat"], "2026-11-20")
    assert sg.read_site("RBP", TODAY).chats is None


def test_the_old_database_has_neither_table(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = database(monkeypatch, [], "2026-12-16")
    monkeypatch.setattr(sg, "is_new_db", lambda c: False)
    assert sg.read_site("RBP", TODAY) == sg.SiteFacts(None, 0, 0) and asked == []

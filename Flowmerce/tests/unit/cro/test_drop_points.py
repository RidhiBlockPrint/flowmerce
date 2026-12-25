"""Drop points phase 3 (owner, 8 Dec 2026): the witnesses' votes, the page's verdict, money at
stake and the likely cause (cro/drop_points.py). Plain functions; no network."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest

from flowmerce.modules.cro import drop_points as dp
from flowmerce.modules.cro.drop_points import (
    BETTER,
    TOO_LITTLE,
    USUAL,
    WORSE,
    Evidence,
    Seen,
    Share,
)

USUAL_DAYS = (date(2026, 11, 3), date(2026, 11, 30))  # 28 days ending on the last day of a month
NOW = (date(2026, 12, 1), date(2026, 12, 1))


def seen(now: tuple[int, int], usual: tuple[int, int], days: int = 28, **kw: Any) -> Seen:
    return Seen({"m": Share(*now)}, {"m": Share(*usual)}, days, **kw)


def stored(day: date, metrics: dict[str, Any]) -> dict[str, Any]:
    """A stored row read just after the store's midnight (New York), covering `day`."""
    start = datetime.combine(day + timedelta(days=1), time(5, 10), UTC) - timedelta(days=1)
    return {"window_start": start.isoformat(), "metrics": metrics}


# ----------------------------------------------------------------------------- a witness's vote
def test_a_lower_share_than_usual_is_worse() -> None:
    assert dp.vote(seen((10, 1000), (300, 10000))) == WORSE


def test_a_share_like_usual_is_usual() -> None:
    assert dp.vote(seen((30, 1000), (300, 10000))) == USUAL


def test_a_higher_share_is_better() -> None:
    assert dp.vote(seen((60, 1000), (300, 10000))) == BETTER


def test_for_clarity_a_higher_share_is_worse() -> None:
    assert dp.vote(seen((300, 1000), (1000, 10000), higher_is_worse=True)) == WORSE


@pytest.mark.parametrize(("days", "expected"), [(20, TOO_LITTLE), (21, WORSE), (0, TOO_LITTLE)])
def test_a_witness_votes_from_21_days_of_its_own_history(days: int, expected: str) -> None:
    assert dp.vote(seen((10, 1000), (300, 10000), days)) == expected


def test_under_30_visits_is_too_little() -> None:
    assert dp.vote(seen((0, 29), (300, 10000))) == TOO_LITTLE


def test_a_source_that_could_not_be_read_is_too_little() -> None:
    assert dp.vote(None) == TOO_LITTLE


def test_only_the_measures_a_witness_votes_on_count() -> None:
    clues_only = Seen(
        {"m": Share(100, 1000), "clue": Share(10, 1000)},
        {"m": Share(100, 1000), "clue": Share(300, 1000)},
        28,
        votes_on=frozenset({"m"}),
    )
    assert dp.vote(clues_only) == USUAL
    assert dp.measure_votes(clues_only)["clue"] == WORSE


def test_one_worse_measure_makes_the_witness_worse() -> None:
    mixed = Seen(
        {"a": Share(10, 1000), "b": Share(60, 1000)},
        {"a": Share(30, 1000), "b": Share(30, 1000)},
        28,
    )
    assert dp.vote(mixed) == WORSE


# ----------------------------------------------------------------------------- the page's verdict
@pytest.mark.parametrize(
    ("votes", "expected"),
    [
        ((WORSE, WORSE, TOO_LITTLE), "drop_point"),
        ((WORSE, WORSE, WORSE), "drop_point"),
        ((WORSE, USUAL, TOO_LITTLE), "watch"),
        ((WORSE, WORSE, BETTER), "drop_point"),  # two worse win over one better (owner, 9 Dec)
        ((WORSE, BETTER, USUAL), "disagree"),
        ((WORSE, BETTER, BETTER), "disagree"),
        ((USUAL, BETTER, TOO_LITTLE), "no_drop"),
        ((TOO_LITTLE, TOO_LITTLE, TOO_LITTLE), "no_drop"),
    ],
)
def test_the_page_needs_two_witnesses_saying_worse(votes: tuple[str, ...], expected: str) -> None:
    assert dp.page_verdict(dict(zip(("shopify", "ga4", "clarity"), votes, strict=True))) == expected


def test_before_clarity_has_history_shopify_and_ga4_together_make_a_drop_point() -> None:
    clarity = dp.clarity_seen([], NOW, USUAL_DAYS)
    votes = {"shopify": WORSE, "ga4": WORSE, "clarity": dp.vote(clarity)}
    assert votes["clarity"] == TOO_LITTLE and dp.page_verdict(votes) == "drop_point"


# ----------------------------------------------------------------------------- the witnesses
def test_shopify_counts_orders_out_of_visits() -> None:
    now = {"visits": 1000, "completed_checkout": 10}
    usual = {"visits": 10000, "completed_checkout": 300}
    got = dp.shopify_seen(now, usual)
    assert got is not None and got.now["orders"] == Share(10, 1000) and dp.vote(got) == WORSE


def test_shopify_without_a_usual_is_no_witness() -> None:
    assert dp.shopify_seen({"visits": 10, "completed_checkout": 1}, None) is None


def ga4(day: date, sessions: int, carts: int, engaged: int = 0) -> dict[str, Any]:
    figures = {"sessions": sessions, "addToCarts": carts, "engagedSessions": engaged}
    return stored(day, {"Page": figures})


def test_ga4_adds_up_each_window_and_counts_its_usual_days() -> None:
    usual = [ga4(USUAL_DAYS[0] + timedelta(days=i), 100, 10) for i in range(28)]
    rows = [*usual, ga4(NOW[0], 100, 1), ga4(date(2026, 10, 1), 999, 999)]
    got = dp.ga4_seen(rows, NOW, USUAL_DAYS)
    assert got.now["carts"] == Share(1, 100)
    assert got.usual["carts"] == Share(280, 2800) and got.usual_days == 28
    assert dp.vote(got) == WORSE


def test_the_first_and_last_day_of_a_window_count() -> None:
    edges = [ga4(USUAL_DAYS[0], 100, 1), ga4(USUAL_DAYS[1], 100, 1)]
    assert len(dp.in_days(edges, USUAL_DAYS)) == 2
    assert dp.in_days([ga4(USUAL_DAYS[1] + timedelta(days=1), 100, 1)], USUAL_DAYS) == []


def test_ga4_votes_on_carts_not_engagement() -> None:
    usual = [ga4(USUAL_DAYS[0] + timedelta(days=i), 100, 10, engaged=60) for i in range(28)]
    got = dp.ga4_seen([*usual, ga4(NOW[0], 1000, 100, engaged=100)], NOW, USUAL_DAYS)
    assert dp.measure_votes(got)["engaged"] == WORSE and dp.vote(got) == USUAL


def clarity(
    day: date, sessions: int, rage_pct: float, scroll: float | None = None
) -> dict[str, Any]:
    m: dict[str, Any] = {
        "RageClickCount": {"sessionsCount": sessions, "sessionsWithMetricPercentage": rage_pct},
        "Traffic": {"totalSessionCount": sessions},
    }
    if scroll is not None:
        m["ScrollDepth"] = {"averageScrollDepth": scroll}
    return stored(day, m)


def test_clarity_counts_the_visits_with_a_problem_from_its_share() -> None:
    got = dp.clarity_shares([clarity(NOW[0], 3, 33.3), clarity(NOW[0], 10, 50.0)])
    assert got["rage_clicks"] == Share(6, 13)
    assert got["dead_clicks"] == Share(0, 0)


def test_more_rage_clicks_than_usual_is_a_clarity_worse() -> None:
    usual = [clarity(USUAL_DAYS[0] + timedelta(days=i), 100, 2.0) for i in range(21)]
    got = dp.clarity_seen([*usual, clarity(NOW[0], 200, 10.0)], NOW, USUAL_DAYS)
    assert dp.vote(got) == WORSE


def test_clarity_script_errors_alone_do_not_vote() -> None:
    def row(day: date, pct: float) -> dict[str, Any]:
        figures = {"sessionsCount": 200, "sessionsWithMetricPercentage": pct}
        return stored(day, {"ScriptErrorCount": figures})

    usual = [row(USUAL_DAYS[0] + timedelta(days=i), 1.0) for i in range(28)]
    got = dp.clarity_seen([*usual, row(NOW[0], 30.0)], NOW, USUAL_DAYS)
    assert dp.measure_votes(got)["script_errors"] == WORSE and dp.vote(got) == TOO_LITTLE


def test_scroll_depth_is_weighted_by_visits() -> None:
    rows = [clarity(NOW[0], 100, 0, scroll=40.0), clarity(NOW[0], 300, 0, scroll=80.0)]
    assert dp.scroll_depth(rows) == 70.0
    assert dp.scroll_depth([clarity(NOW[0], 100, 0)]) is None


# ----------------------------------------------------------------------------- money at stake
def test_money_is_orders_lost_times_the_average_order() -> None:
    assert dp.money_at_stake(3, sales_cents=1_000_000, orders=100) == 30_000


def test_money_is_rounded_once_in_whole_cents() -> None:
    assert dp.money_at_stake(1, sales_cents=1001, orders=3) == 334  # 333.67
    assert dp.money_at_stake(3, sales_cents=1001, orders=3) == 1001  # not 3 x 334


def test_a_page_that_sold_more_than_usual_has_nothing_at_stake() -> None:
    assert dp.money_at_stake(-2, sales_cents=10_000, orders=4) == 0


@pytest.mark.parametrize(("lost", "orders"), [(None, 10), (3, 0)])
def test_no_money_figure_without_orders_lost_or_orders(lost: int | None, orders: int) -> None:
    assert dp.money_at_stake(lost, sales_cents=10_000, orders=orders) is None


def test_priced_pages_come_first_then_the_rest_by_visits() -> None:
    pages = [
        {"path": "/no-usual-small", "money": None, "visits": 50},
        {"path": "/cheap", "money": 1_000, "visits": 10},
        {"path": "/no-usual-busy", "money": None, "visits": 900},
        {"path": "/dear", "money": 50_000, "visits": 5},
    ]
    assert [p["path"] for p in dp.ranked(pages)] == [
        "/dear",
        "/cheap",
        "/no-usual-busy",
        "/no-usual-small",
    ]


# ----------------------------------------------------------------------------- the likely cause
FULL = {
    "promise_mismatch": Evidence(
        clarity={"quick_backs": WORSE}, scroll=(30.0, 45.0), one_source_share=0.6
    ),
    "broken_on_device": Evidence(
        clarity={"script_errors": WORSE, "rage_clicks": WORSE},
        clicks_worse_on=frozenset({"mobile"}),
    ),
    "not_clickable": Evidence(clarity={"dead_clicks": WORSE, "script_errors": USUAL}),
    "slow_on_phones": Evidence(clarity={}, drop_on=frozenset({"mobile"}), mobile_speed="poor"),
    "like_but_dont_buy": Evidence(
        clarity={}, engaged=USUAL, scroll=(60.0, 62.0), steps={"added_to_cart": WORSE}
    ),
    "cost_at_cart": Evidence(clarity={}, steps={"reached_checkout": WORSE}),
}


@pytest.mark.parametrize("key", list(FULL))
def test_each_cause_is_named_with_all_its_evidence(key: str) -> None:
    got = dp.likely_cause("drop_point", FULL[key])
    assert got is not None and got["key"] == key and got["cause"] and got["look_at"]


# One piece of evidence taken away (or not read): the cause is no longer named.
MISSING_ONE = {
    "promise_mismatch": [
        {"clarity": {"quick_backs": USUAL}},
        {"scroll": (40.0, 45.0)},
        {"scroll": None},
        {"one_source_share": 0.49},
        {"one_source_share": None},
    ],
    "broken_on_device": [
        {"clicks_worse_on": frozenset({"mobile", "desktop"})},
        {"clicks_worse_on": None},
        {"clarity": {"script_errors": USUAL, "rage_clicks": WORSE}},
    ],
    "not_clickable": [
        {"clarity": {"dead_clicks": WORSE, "script_errors": TOO_LITTLE}},
        {"clarity": {"dead_clicks": WORSE}},
        {"clarity": {"dead_clicks": USUAL, "script_errors": USUAL}},
    ],
    "slow_on_phones": [
        {"drop_on": frozenset({"mobile", "desktop"})},
        {"mobile_speed": "good"},
        {"mobile_speed": None},
    ],
    "like_but_dont_buy": [
        {"engaged": WORSE},
        {"engaged": TOO_LITTLE},
        {"scroll": (40.0, 62.0)},
        {"scroll": None},
        {"steps": {"added_to_cart": USUAL}},
    ],
    "cost_at_cart": [{"steps": {"reached_checkout": USUAL}}, {"steps": None}],
}


@pytest.mark.parametrize(
    ("key", "change"), [(k, c) for k, changes in MISSING_ONE.items() for c in changes]
)
def test_a_cause_missing_one_piece_of_evidence_is_unclear(key: str, change: dict[str, Any]) -> None:
    got = dp.likely_cause("drop_point", replace(FULL[key], **change))
    assert got is not None and got["key"] == "unclear"


def test_scrolling_exactly_10_points_less_counts_as_less() -> None:
    assert dp.scrolled_less(Evidence(clarity={}, scroll=(35.0, 45.0)))
    assert not dp.scrolled_less(Evidence(clarity={}, scroll=(35.1, 45.0)))


def test_a_page_on_watch_gets_a_cause_too() -> None:
    got = dp.likely_cause("watch", FULL["cost_at_cart"])
    assert got is not None and got["key"] == "cost_at_cart"


@pytest.mark.parametrize("page", ["disagree", "no_drop"])
def test_sources_that_disagree_or_no_drop_get_no_cause(page: str) -> None:
    assert dp.likely_cause(page, FULL["cost_at_cart"]) is None


def test_the_table_is_read_top_to_bottom() -> None:
    both = replace(FULL["not_clickable"], steps={"reached_checkout": WORSE})
    got = dp.likely_cause("drop_point", both)
    assert got is not None and got["key"] == "not_clickable"


# --------------------------------------------------------- "Compare to" (owner, 25 Dec 2026)
@pytest.mark.parametrize(("days", "need"), [(1, 1), (2, 2), (4, 3), (7, 6), (28, 21), (31, 24)])
def test_a_tool_needs_the_same_share_of_any_days_compared_with(days: int, need: int) -> None:
    first = date(2026, 11, 1)
    assert dp.min_history((first, first + timedelta(days=days - 1))) == need


def test_a_tool_votes_against_one_day_when_it_has_that_day() -> None:
    now, before = {"carts": dp.Share(10, 1000)}, {"carts": dp.Share(100, 1000)}
    assert dp.vote(dp.Seen(now, before, 1, need=1)) == dp.WORSE
    assert dp.vote(dp.Seen(now, before, 0, need=1)) == dp.TOO_LITTLE
    assert dp.vote(dp.Seen(now, before, 20)) == dp.TOO_LITTLE

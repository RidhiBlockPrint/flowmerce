"""Shopify's report allowance (1,000 points a minute per store): CRO's report reads ask once and say
when to try again, and the warm-up leaves room for pages (owner, 8 Dec 2026). No network."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from flowmerce.modules.cro import conversion, service, shopify
from flowmerce.modules.seo.integrations import shopify as seo_shopify

NOW = datetime(2026, 12, 8, 10, 24, 20, tzinfo=UTC)
RESETS = "2026-12-08T10:25:00+00:00"  # 40 s after NOW


def cost(left: int, resets: str = RESETS) -> dict[str, Any]:
    return {"shopifyqlCost": {"currentlyAvailable": left, "windowResetAt": resets}}


@pytest.fixture(autouse=True)
def _no_allowance_known() -> Iterator[None]:
    shopify._allowance.clear()
    conversion.clear_cache()
    yield
    shopify._allowance.clear()
    conversion.clear_cache()


# ------------------------------------------------------------------ what is left
def test_nothing_known_needs_no_wait() -> None:
    assert shopify.report_room_wait("CPC", 400, NOW) == 0.0


def test_exactly_enough_left_needs_no_wait() -> None:
    shopify.note_allowance("CPC", cost(400))
    assert shopify.report_room_wait("CPC", 400, NOW) == 0.0


def test_one_point_short_waits_until_the_minute_resets() -> None:
    shopify.note_allowance("CPC", cost(399))
    assert shopify.report_room_wait("CPC", 400, NOW) == 40.0


def test_after_the_reset_no_wait() -> None:
    shopify.note_allowance("CPC", cost(0))
    assert shopify.report_room_wait("CPC", 400, NOW + timedelta(seconds=40)) == 0.0


def test_each_store_has_its_own_allowance() -> None:
    shopify.note_allowance("CPC", cost(0))
    assert shopify.report_room_wait("RBP", 400, NOW) == 0.0


def test_an_answer_without_report_figures_changes_nothing() -> None:
    shopify.note_allowance("CPC", cost(0))
    shopify.note_allowance("CPC", {"cost": {"actualQueryCost": 3}})
    shopify.note_allowance("CPC", cost(900, resets="not a time"))
    assert shopify.report_room_wait("CPC", 400, NOW) == 40.0


# ------------------------------------------------------------------ what the page says
def slow_down(extensions: dict[str, Any], retry_after: float | None = None) -> Any:
    return seo_shopify.SlowDown(
        "Shopify asked Cotton Print Club to slow down", retry_after, extensions
    )


def test_the_page_is_told_how_many_seconds_to_wait() -> None:
    message = shopify.busy_message(slow_down(cost(0)), NOW)
    assert "report allowance" in message and "about 40 seconds" in message


def test_the_wait_shopify_gives_wins() -> None:
    assert "about 7 seconds" in shopify.busy_message(slow_down(cost(0), retry_after=7.0), NOW)


def test_without_a_reset_time_the_page_is_told_a_minute() -> None:
    assert shopify.busy_message(slow_down({}), NOW).endswith("Try again in a minute.")
    past = cost(0, resets="2026-12-08T10:24:00Z")
    assert shopify.busy_message(slow_down(past), NOW).endswith("a minute.")


def test_a_reset_time_without_a_zone_is_read_as_utc() -> None:
    shopify.note_allowance("CPC", cost(0, resets="2026-12-08T10:25:00"))
    assert shopify.report_room_wait("CPC", 400, NOW) == 40.0
    assert "about 40 seconds" in shopify.busy_message(
        slow_down(cost(0, "2026-12-08T10:25:00")), NOW
    )


def test_the_warm_up_never_waits_more_than_a_minute() -> None:
    shopify.note_allowance("CPC", cost(0, resets="2026-12-08T11:00:00Z"))
    assert shopify.report_room_wait("CPC", 400, NOW) == 60.0


def test_an_unreadable_figure_never_fails_the_answer() -> None:
    shopify.note_allowance(
        "CPC", {"shopifyqlCost": {"currentlyAvailable": "lots", "windowResetAt": RESETS}}
    )
    assert shopify.report_room_wait("CPC", 400, NOW) == 0.0


def test_within_one_minute_the_lowest_figure_wins() -> None:
    shopify.note_allowance("CPC", cost(100))
    shopify.note_allowance("CPC", cost(800))  # an earlier answer arriving late
    assert shopify.report_room_wait("CPC", 400, NOW) == 40.0


def test_a_new_minute_replaces_the_old_figure() -> None:
    shopify.note_allowance("CPC", cost(100))
    shopify.note_allowance("CPC", cost(900, resets="2026-12-08T10:26:00+00:00"))
    assert shopify.report_room_wait("CPC", 400, NOW) == 0.0


def test_a_used_up_allowance_is_an_explained_failure_at_once() -> None:
    def used_up(query: str, variables: dict[str, Any] | None) -> dict[str, Any]:
        raise seo_shopify.SlowDown("Shopify asked Cotton Print Club to slow down", None, cost(0))

    with pytest.raises(shopify.AnalyticsError) as e:
        shopify.shopifyql(used_up, "FROM sessions SHOW sessions")
    assert e.value.state == "shopify_error" and "Try again in" in e.value.message


# ------------------------------------------------------------------ report reads ask once
def test_report_reads_ask_once_and_note_what_is_left(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def ask_once(b: Any, query: str, variables: Any = None) -> dict[str, Any]:
        asked.append(query)
        return {"data": {"ok": True}, "extensions": cost(120)}

    monkeypatch.setattr(seo_shopify, "ask_once", ask_once)
    assert shopify.report_gql_for("CPC")("{ q }", None) == {"ok": True}
    assert len(asked) == 1 and shopify._allowance["CPC"][0] == 120


def test_a_refused_report_read_still_notes_what_is_left(monkeypatch: pytest.MonkeyPatch) -> None:
    def ask_once(b: Any, query: str, variables: Any = None) -> dict[str, Any]:
        raise seo_shopify.SlowDown("slow down", None, cost(5))

    monkeypatch.setattr(seo_shopify, "ask_once", ask_once)
    with pytest.raises(seo_shopify.SlowDown):
        shopify.report_gql_for("CPC")("{ q }", None)
    assert shopify._allowance["CPC"][0] == 5


def test_page_reports_use_the_single_ask(monkeypatch: pytest.MonkeyPatch) -> None:
    def waiting_caller(store: str) -> Any:
        raise AssertionError("report reads must not use the waiting caller")

    monkeypatch.setattr(shopify, "gql_for", waiting_caller)
    monkeypatch.setattr(shopify, "report_gql_for", lambda store: lambda q, v: _table())
    assert conversion.run("CPC", "FROM sessions SHOW sessions SINCE -1d") == [{"sessions": 9}]


def _table() -> dict[str, Any]:
    table = {"columns": [{"name": "sessions"}], "rows": [[9]]}
    return {"shopifyqlQuery": {"tableData": table, "parseErrors": None}}


# ------------------------------------------------------------------ the warm-up leaves room
def test_the_warm_up_waits_when_pages_would_have_no_room(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr(service.time, "sleep", slept.append)
    monkeypatch.setattr(
        shopify, "report_room_wait", lambda store, need, now: 40.0 if need == 400 else 0
    )
    service._leave_room_for_pages("CPC", "cpc")
    assert slept == [40.0]


def test_the_warm_up_goes_on_when_there_is_room(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr(service.time, "sleep", slept.append)
    monkeypatch.setattr(shopify, "report_room_wait", lambda store, need, now: 0.0)
    service._leave_room_for_pages("CPC", "cpc")
    assert slept == []

"""CRO > Action plan > the two payment alerts (owner, 18 Dec 2026; docs/plans/cro-decisions.md,
section 4): the silence rule at its limit, at night, after a busy season and over a clock change;
the failed-payments rule at its limits and on a late report; the cards' words and place; the two
reads. No network: every source is a stand-in and the time is passed in."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import decisions as dc
from flowmerce.modules.cro import payment_alert as pa

NY = ZoneInfo("America/New_York")
PHX = ZoneInfo("America/Phoenix")
TODAY = date(2026, 12, 18)
LOOK = datetime(2026, 12, 18, 15, 20, tzinfo=NY)


def at(text: str, tz: ZoneInfo = NY) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=tz).astimezone(UTC)


def busy(
    last: datetime, days: int = 28, hours: range = range(8, 22), each: int = 4, tz: ZoneInfo = NY
) -> list[datetime]:
    """`each` orders in every open hour of the `days` days before `last`'s day, then up to it."""
    day0 = last.astimezone(tz).date()
    out = []
    for back in range(days + 1):
        d = day0 - timedelta(days=back)
        for h in hours:
            for k in range(each):
                t = datetime(d.year, d.month, d.day, h, k * 60 // each, tzinfo=tz).astimezone(UTC)
                if t < last:
                    out.append(t)
    return [*out, last]


def missed(placed: list[datetime], until: datetime, tz: ZoneInfo = NY) -> float:
    return pa.silence(placed, placed[-1], until, tz).missed


# --------------------------------------------------------------------------------- 1 no orders
def test_the_usual_orders_of_the_silent_time_are_counted() -> None:
    last = at("2026-12-18T12:30")
    got = pa.silence(busy(last), last, at("2026-12-18T15:15"), NY)
    assert got.hours == 2.75 and got.last == last and got.last.hour == 12
    assert got.missed == pytest.approx(2.75 * 4)  # half of 12, all of 13 and 14, a quarter of 15


def test_the_night_counts_for_nothing() -> None:
    last = at("2026-12-17T22:00")
    assert missed(busy(last), at("2026-12-18T08:00")) < 0.1
    assert missed(busy(last), at("2026-12-18T10:00")) == pytest.approx(8, abs=0.1)


def test_a_slower_last_week_brings_the_usual_down_and_a_busier_one_does_not_raise_it() -> None:
    last, until = at("2026-12-18T09:00"), at("2026-12-18T13:00")
    week = at("2026-12-11T00:00")
    slow = [t for t in busy(last) if t < week or t.astimezone(NY).minute in (0, 15)]
    # 28 days hold 21 full and 7 half days (3.5 an hour); the last week was 2 an hour
    assert missed(slow, until) == pytest.approx(4 * 2)
    fast = [t for t in busy(last) if t >= week or t.astimezone(NY).minute in (0, 15)]
    assert missed(fast, until) == pytest.approx(4 * 2.5)


def test_today_and_days_before_the_28_do_not_count_as_usual() -> None:
    today = [at("2026-12-18T10:00"), at("2026-11-19T10:30")]
    edge = [at("2026-11-20T10:00"), at("2026-12-17T10:00")]
    assert sum(pa.usual_by_hour(today, TODAY, NY)) == 0
    assert pa.usual_by_hour(today + edge, TODAY, NY)[10] == pytest.approx(2 / 28)


def test_store_hours_are_used_over_a_clock_change() -> None:
    # New York goes from UTC-4 to UTC-5 on 1 Nov 2026: 10 o'clock stays 10 o'clock
    last = at("2026-11-02T10:00")
    assert missed(busy(last, hours=range(10, 12)), at("2026-11-02T12:00")) == pytest.approx(8)


def test_an_order_newer_than_the_sync_is_no_silence() -> None:
    last = at("2026-12-18T11:00")
    got = pa.silence(busy(last), last, at("2026-12-18T10:00"), NY)
    assert got.hours == 0 and got.missed == 0 and got.until == last


@pytest.mark.parametrize(("store", "limit"), [("RBP", 12.0), ("CPC", 8.0), ("NEW", 12.0)])
def test_the_alert_fires_at_the_store_s_limit(store: str, limit: float) -> None:
    s = pa.Silence(datetime(2026, 12, 18, 9, 20, tzinfo=NY), LOOK, 3.2, limit)
    assert [c.key for c in pa.cards(store, pa.OrderFlow(s), None)] == ["no_orders"]
    assert pa.cards(store, pa.OrderFlow(replace(s, missed=limit - 0.1)), None) == []


def test_the_no_orders_card_says_check_and_not_broken() -> None:
    s = pa.Silence(datetime(2026, 12, 18, 12, 5, tzinfo=NY), LOOK, 3.2, 13.4)
    c = pa.cards("RBP", pa.OrderFlow(s), None)[0]
    assert c.title == "Check the checkout now: no order for 3 hours"
    assert (
        "About 13 orders usually come" in c.why
        and "18 Dec at 12:05 PM (store time; last look 3:20 PM)" in c.why
    )
    assert "may have stopped" in c.why and "A quiet day can look the same" in c.why
    assert not c.needs_yes
    night = replace(s, last=datetime(2026, 12, 18, 0, 5, tzinfo=NY), hours=1.2)
    c = pa.cards("RBP", pa.OrderFlow(night), None)[0]
    assert "for 1 hour" in c.title and "hours" not in c.title and "12:05 AM" in c.why


# ----------------------------------------------------------------------------- 2 failed payments
def row(day: str, shoppers: int, paid: int, failed: int) -> dict[str, Any]:
    return {
        "day": day,
        "unique_payment_attempts": str(shoppers),
        "successful_payments": str(paid),
        "failed_payment_attempts": str(failed),
    }


def test_the_worst_real_day_is_found_with_its_usual() -> None:
    rows = [
        row("2026-11-30", 61, 49, 12),
        row("2026-11-29", 60, 58, 2),
        row("2026-11-02", 40, 38, 2),
    ]
    rows.append(row("2026-11-01", 100, 0, 100))  # 29 days before: not usual any more
    d = pa.payment_day(rows, {date(2026, 11, 30): 52}, date(2026, 12, 1))
    assert d == pa.PaymentDay(date(2026, 11, 30), 61, 49, 12, pytest.approx(0.04))
    c = pa.cards("CPC", None, pa.PaymentReport(d))[0]
    assert c.title == "Find out why payments failed on 30 Nov"
    assert c.why == (
        "12 payment tries failed, and 61 shoppers tried to pay: 20 for every 100. "
        "Usually it is about 4 in 100. 12 of them did not pay in the end."
    )


def test_a_day_the_report_has_not_caught_up_with_is_not_judged() -> None:
    rows = [row("2026-12-17", 30, 30, 0), row("2026-12-16", 75, 75, 0)]
    orders = {date(2026, 12, 17): 59, date(2026, 12, 16): 78}
    got = pa.payment_day(rows, orders, TODAY)
    assert got and got.day == date(2026, 12, 16)
    caught_up = {**orders, date(2026, 12, 17): 37}  # 30 is 81% of 37
    got = pa.payment_day(rows, caught_up, TODAY)
    assert got and got.day == date(2026, 12, 17) and got.usual == 0
    assert pa.payment_day(rows, {d: 999 for d in orders}, TODAY) is None
    assert pa.payment_day(rows, {}, date(2026, 12, 19)) is not None  # the day before yesterday
    assert pa.payment_day(rows, {}, date(2026, 12, 20)) is None  # older is not news
    assert pa.payment_day([row("2026-12-18", 50, 10, 40)], {}, TODAY) is None  # today is not over


def test_a_day_when_every_payment_failed_is_judged() -> None:
    d = pa.payment_day([row("2026-12-17", 20, 0, 25)], {}, TODAY)
    assert d and d.usual is None
    c = pa.cards("CPC", None, pa.PaymentReport(d))[0]
    assert "Usually" not in c.why and "20 of them did not pay" in c.why


@pytest.mark.parametrize(
    ("shoppers", "failed", "fires"), [(50, 5, True), (51, 5, False), (10, 4, False), (40, 5, True)]
)
def test_both_limits_must_be_reached(shoppers: int, failed: int, fires: bool) -> None:
    d = pa.PaymentDay(TODAY, shoppers, shoppers - 1, failed, 0.03)
    got = pa.cards("RBP", None, pa.PaymentReport(d))
    assert bool(got) is fires
    if got:
        assert "One of them did not pay" in got[0].why
        every = replace(d, paid=shoppers)
        assert "All of them paid" in pa.cards("RBP", None, pa.PaymentReport(every))[0].why


# ------------------------------------------------------------------------------- in the whole list
def test_the_alerts_stand_first_and_only_they_are_urgent() -> None:
    s = pa.Silence(datetime(2026, 12, 18, 9, 20, tzinfo=NY), LOOK, 3.0, 20.0)
    d = pa.PaymentDay(date(2026, 12, 17), 50, 40, 10, 0.03)
    f = dc.Facts("Ridhi", TODAY, code="RBP", flow=pa.OrderFlow(s), payments=pa.PaymentReport(d))
    got = dc.decide(f)
    assert [c["key"] for c in got[:2]] == ["no_orders", "payments_failed"]
    assert got[2]["key"] == "store_gap:restarting_timer"
    assert [c["urgent"] for c in got] == [True, True] + [False] * (len(got) - 2)
    assert all(c["sure"] and c["seen"] is None and not c["wait"] for c in got[:2])
    assert "reply yes or no" not in got[0]["message"]


def test_a_late_copy_or_report_is_named_and_not_called_fine() -> None:
    late = (pa.OrderFlow(None), pa.PaymentReport(None))
    assert pa.cards("RBP", *late) == []
    names = pa.not_judged(*late)
    assert len(names) == 2 and "order copy is late" in names[0] and "copy is late" in names[1]
    assert dc.not_judged(dc.Facts("Ridhi", TODAY, flow=late[0], payments=late[1]))[:2] == names
    assert pa.not_judged(None, None) == []  # a failed read is named by read_facts
    s = pa.Silence(datetime(2026, 12, 18, 9, tzinfo=NY), LOOK, 0.1, 0.1)
    d = pa.PaymentDay(TODAY, 50, 50, 0, 0.0)
    assert pa.not_judged(pa.OrderFlow(s), pa.PaymentReport(d)) == []


# ------------------------------------------------------------------------------------ the reading
@pytest.fixture
def copy(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    last = at("2026-12-18T10:00")
    seen: dict[str, Any] = {
        "orders": busy(last),
        "last": last.isoformat(),
        "state": {"last_status": "ok", "last_run_at": "2026-12-18T18:00:00+00:00"},
        "loaded": at("2026-12-18T13:05"),
        "reads": [],
    }

    def snapshot(store: str) -> Any:
        rows = [SimpleNamespace(placed_at=t) for t in seen["orders"]]
        return SimpleNamespace(orders=rows, loaded_at=seen["loaded"])

    def state(store: str) -> Any:
        seen["reads"].append("state")
        return seen["state"]

    def select(table: str, params: Any, limit: int) -> Any:
        seen["reads"].append("newest")
        seen["query"] = (table, dict(params), limit)
        return SimpleNamespace(rows=[{"src_created_at": seen["last"]}] if seen["last"] else [])

    monkeypatch.setattr(pa.data, "sync_state", state)
    monkeypatch.setattr(pa.data, "snapshot", snapshot)
    monkeypatch.setattr(pa.data, "store_row", lambda store, c: {"id": "s1"})
    monkeypatch.setattr(pa, "cro_client", lambda: SimpleNamespace(select=select))
    monkeypatch.setattr(pa, "is_new_db", lambda c: True)
    return seen


def test_the_silence_runs_to_the_last_good_sync_not_to_now(copy: dict[str, Any]) -> None:
    got = pa.read_orders("RBP", NY, at("2026-12-18T13:40")).silence
    assert got and got.hours == 3 and got.until == at("2026-12-18T13:00")
    assert copy["reads"] == ["state", "newest"]  # in this order, so nothing falls between them
    table, params, limit = copy["query"]
    assert table == "shop_order" and limit == 1 and params["store_id"] == "eq.s1"
    assert params["is_test"] == "is.false" and params["order"] == "src_created_at.desc.nullslast"


def test_orders_that_came_in_after_a_sync_outage_are_not_silence(copy: dict[str, Any]) -> None:
    # the orders in memory end at 10:00, loaded while the sync was down; the sync caught up since
    copy["last"] = at("2026-12-18T12:57").isoformat()
    got = pa.read_orders("RBP", NY, at("2026-12-18T13:06")).silence
    assert got and got.hours == pytest.approx(0.05)


def test_a_late_or_failed_sync_is_not_silence(copy: dict[str, Any]) -> None:
    assert pa.read_orders("RBP", NY, at("2026-12-18T13:45")).silence is not None
    assert pa.read_orders("RBP", NY, at("2026-12-18T13:46")) == pa.OrderFlow(None)
    now, good = at("2026-12-18T13:05"), copy["state"]
    for state in ({**good, "last_status": "failed"}, {"last_status": "ok"}, None):
        copy["state"] = state
        assert pa.read_orders("RBP", NY, now) == pa.OrderFlow(None)
    copy.update(state=good, last=None)
    assert pa.read_orders("RBP", NY, now) == pa.OrderFlow(None)


def test_the_old_database_is_not_judged(
    copy: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pa, "is_new_db", lambda c: False)
    assert pa.read_orders("RBP", NY, at("2026-12-18T13:05")) == pa.OrderFlow(None)


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    out: list[str] = []

    def run(store: str, query: str) -> list[dict[str, Any]]:
        out.append(query)
        return [row("2026-12-17", 60, 8, 9), row("2026-12-16", 60, 55, 9)]

    monkeypatch.setattr(pa.conversion, "run", run)
    return out


def test_the_report_is_set_against_the_store_s_days(copy: dict[str, Any], asked: list[str]) -> None:
    # 11 orders on the 17th in Phoenix: one of them is the 18th in UTC
    copy["orders"] = [at("2026-12-17T09:00", PHX)] * 10 + [at("2026-12-17T23:30", PHX)]
    got = pa.read_payments("CPC", PHX, TODAY)
    assert got.day and got.day.day == date(2026, 12, 16)  # 8 of 11 is under 80%
    copy["orders"].pop()
    got = pa.read_payments("CPC", PHX, TODAY)
    assert got.day and got.day.day == date(2026, 12, 17)  # 8 of 10 is enough
    assert len(asked) == 2 and "TIMESERIES day SINCE 2026-11-18 UNTIL 2026-12-18" in asked[0]


def test_the_report_waits_until_our_copy_holds_all_of_yesterday(
    copy: dict[str, Any], asked: list[str]
) -> None:
    copy["orders"] = []
    midnight = {"last_status": "ok", "last_run_at": at("2026-12-18T00:00").isoformat()}
    copy.update(state=midnight, loaded=at("2026-12-18T00:00"))
    assert pa.read_payments("RBP", NY, TODAY).day is not None
    copy["loaded"] = at("2026-12-17T23:59")
    assert pa.read_payments("RBP", NY, TODAY) == pa.PaymentReport(None)
    evening = {**midnight, "last_run_at": at("2026-12-17T23:59").isoformat()}
    copy.update(state=evening, loaded=at("2026-12-18T00:00"))
    assert pa.read_payments("RBP", NY, TODAY) == pa.PaymentReport(None)
    copy["state"] = {**midnight, "last_status": "failed"}
    assert pa.read_payments("RBP", NY, TODAY) == pa.PaymentReport(None)

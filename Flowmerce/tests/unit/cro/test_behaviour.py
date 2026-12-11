"""The daily Clarity read (cro/behaviour.py): which reads are due in the store's own day, what it
stores, how it counts and caps calls, that a read only counts once saved, and that it never breaks
the CRO round. No network: Supabase and Clarity are MockTransports.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest

from flowmerce.modules.cro import behaviour, data
from flowmerce.modules.shipping.config import ShippingConfig
from flowmerce.modules.shipping.supabase import SupabaseClient

NY = ZoneInfo("America/New_York")
CFG = ShippingConfig("https://example.supabase.co", "service-key", "flowmerce", 5, 0)
STORE = {
    "id": "5e58aef9-939c-4148-a1b5-2b5947cafe3c",
    "workspace_id": "d4073f80-2226-42a5-986b-189ff6bcebb5",
    "code": "RBP",
    "timezone": "America/New_York",
}
# 00:10 in New York on 8 Dec 2026 = 05:10 UTC: the first round after the store's midnight.
JUST_AFTER_MIDNIGHT = datetime(2026, 12, 8, 0, 10, 42, tzinfo=NY)
ALL_READS = tuple(behaviour.READS)


@pytest.fixture(autouse=True)
def _setup(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CRO_CLARITY_READ", "true")
    monkeypatch.setenv("RIDHI_CLARITY_TOKEN", "token-1")
    data._stores.clear()
    yield
    data._stores.clear()


class FakeDb:
    """PostgREST in schema `flowmerce`: GET answers `tables[table]`, writes are recorded.
    `fail` refuses everything; `refuse_rows` refuses saving behaviour rows only."""

    def __init__(
        self,
        calls: list[dict[str, Any]] | None = None,
        fail: bool = False,
        refuse_rows: bool = False,
    ) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "store": [STORE],
            "cro_clarity_call": calls or [],
        }
        self.fail = fail
        self.refuse_rows = refuse_rows
        self.writes: list[tuple[str, str, dict[str, str], Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        if self.fail or (self.refuse_rows and table == "cro_behaviour_daily"):
            return httpx.Response(400, json={"code": "23514", "message": "check violation"})
        if request.method == "GET":
            rows = self.tables.get(table, [])
            return httpx.Response(200, json=rows, headers={"content-range": f"*/{len(rows)}"})
        body = json.loads(request.content) if request.content else None
        self.writes.append((request.method, table, dict(request.url.params), body))
        return httpx.Response(200, json=[]) if request.method == "DELETE" else httpx.Response(201)

    def posted(self, table: str) -> list[Any]:
        return [w for w in self.writes if w[0] == "POST" and w[1] == table]

    def logged_calls(self) -> list[tuple[str, str]]:
        return [(b["dimensions"], b["status"]) for _, _, _, b in self.posted("cro_clarity_call")]


def clarity_answering(*answers: httpx.Response) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    seen: list[httpx.Request] = []
    queue = list(answers)

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return queue.pop(0)

    return httpx.MockTransport(handle), seen


def page(url: str, sessions: int, **dims: str) -> httpx.Response:
    info = {"totalSessionCount": str(sessions), "URL": url, **dims}
    return httpx.Response(200, json=[{"metricName": "Traffic", "information": [info]}])


def run(
    db: FakeDb, clarity_transport: httpx.MockTransport, now: datetime = JUST_AFTER_MIDNIGHT
) -> dict[str, Any]:
    conn = behaviour.Connections(
        SupabaseClient(CFG, httpx.MockTransport(db)), clarity_transport, lambda s: None
    )
    return behaviour.read_clarity_if_due("RBP", now, conn)


def call(at: datetime, status: str = "ok", dimensions: str = "URL") -> dict[str, Any]:
    return {"called_at": at.astimezone(UTC).isoformat(), "dimensions": dimensions, "status": status}


# ------------------------------------------------------------------ which reads are due
def test_every_read_is_due_with_no_calls_yet() -> None:
    assert behaviour.reads_due([], JUST_AFTER_MIDNIGHT) == ALL_READS


def test_a_read_saved_since_the_stores_midnight_is_not_due_again() -> None:
    midnight = datetime(2026, 12, 8, 0, 0, tzinfo=NY)
    due = behaviour.reads_due([call(midnight, dimensions="URL")], JUST_AFTER_MIDNIGHT)
    assert due == ("URL+Device", "URL+Channel")


def test_nothing_is_due_once_all_three_were_saved_today() -> None:
    calls = [call(JUST_AFTER_MIDNIGHT, dimensions=name) for name in ALL_READS]
    assert behaviour.reads_due(calls, JUST_AFTER_MIDNIGHT) == ()


def test_a_read_saved_before_the_stores_midnight_is_due_again() -> None:
    # 04:59 UTC on 8 Dec is still 23:59 on 7 Dec in New York: yesterday's read.
    calls = [call(datetime(2026, 12, 8, 4, 59, tzinfo=UTC), dimensions=n) for n in ALL_READS]
    assert behaviour.reads_due(calls, JUST_AFTER_MIDNIGHT) == ALL_READS


def test_a_failed_read_today_stays_due() -> None:
    calls = [call(JUST_AFTER_MIDNIGHT, "server_error", "URL+Device")]
    assert "URL+Device" in behaviour.reads_due(calls, JUST_AFTER_MIDNIGHT)


@pytest.mark.parametrize("status", ["token_refused", "daily_limit"])
def test_nothing_is_due_for_24_hours_after_a_refused_token_or_clarity_limit(status: str) -> None:
    calls = [call(JUST_AFTER_MIDNIGHT - timedelta(hours=23), status)]
    assert behaviour.reads_due(calls, JUST_AFTER_MIDNIGHT) == ()


@pytest.mark.parametrize(
    ("failed", "due"), [(behaviour.CALL_CAP - 1, ALL_READS), (behaviour.CALL_CAP, ())]
)
def test_failed_attempts_count_towards_the_cap(failed: int, due: tuple[str, ...]) -> None:
    calls = [
        call(JUST_AFTER_MIDNIGHT - timedelta(minutes=15 * i), "server_error") for i in range(failed)
    ]
    assert behaviour.reads_due(calls, JUST_AFTER_MIDNIGHT) == due


# ------------------------------------------------------------------ switches
def test_switched_off_asks_nobody(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CRO_CLARITY_READ")
    db, (transport, seen) = FakeDb(), clarity_answering()
    assert run(db, transport) == {"state": "off"} and seen == [] and db.writes == []


def test_no_token_asks_nobody(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RIDHI_CLARITY_TOKEN")
    db, (transport, seen) = FakeDb(), clarity_answering()
    assert run(db, transport) == {"state": "not_configured"} and seen == []


def test_not_due_asks_nobody() -> None:
    db = FakeDb(calls=[call(JUST_AFTER_MIDNIGHT, dimensions=name) for name in ALL_READS])
    transport, seen = clarity_answering()
    assert run(db, transport) == {"state": "not_due"} and seen == []


# ------------------------------------------------------------------ the read
def test_three_reads_are_stored_as_one_24_hour_utc_window() -> None:
    db = FakeDb()
    transport, seen = clarity_answering(
        page("/a", 30), page("/a", 20, Device="Mobile"), page("/a", 25, Channel="PaidSearch")
    )
    out = run(db, transport)
    assert out["state"] == "ok" and len(seen) == 3
    stored = [row for _, _, _, rows in db.posted("cro_behaviour_daily") for row in rows]
    assert {(r["device"], r["channel"]) for r in stored} == {
        ("all", "all"),
        ("Mobile", "all"),
        ("all", "PaidSearch"),
    }
    assert {r["window_end"] for r in stored} == {"2026-12-08T05:10:00+00:00"}
    assert {r["window_start"] for r in stored} == {"2026-12-07T05:10:00+00:00"}
    assert all(r["store_id"] == STORE["id"] and r["source"] == "clarity" for r in stored)
    # Upserted on the full key, so the same window saved twice keeps one copy.
    assert {p["on_conflict"] for _, _, p, _ in db.posted("cro_behaviour_daily")} == {
        behaviour.CONFLICT
    }
    assert db.logged_calls() == [(name, "ok") for name in ALL_READS]


def test_only_the_reads_still_due_are_asked() -> None:
    db = FakeDb(calls=[call(JUST_AFTER_MIDNIGHT, dimensions="URL")])
    transport, seen = clarity_answering(
        page("/a", 20, Device="PC"), page("/a", 9, Channel="Direct")
    )
    out = run(db, transport)
    assert [r.url.params.get("dimension2") for r in seen] == ["Device", "Channel"]
    assert set(out["reads"]) == {"URL+Device", "URL+Channel"} and out["state"] == "ok"


def test_a_refused_token_stops_the_other_reads() -> None:
    db = FakeDb()
    transport, seen = clarity_answering(httpx.Response(401))
    out = run(db, transport)
    assert out["state"] == "failed" and len(seen) == 1
    assert out["reads"] == {"URL": {"state": "token_refused"}}
    assert db.posted("cro_behaviour_daily") == []
    assert db.logged_calls() == [("URL", "token_refused")]


def test_one_failed_read_leaves_the_others_stored() -> None:
    db = FakeDb()
    transport, _ = clarity_answering(
        page("/a", 30), *[httpx.Response(503)] * 3, page("/a", 9, Channel="Direct")
    )
    out = run(db, transport)
    assert out["state"] == "partly"
    assert out["reads"]["URL+Device"] == {"state": "server_error"}
    assert out["reads"]["URL+Channel"]["state"] == "ok"
    assert db.logged_calls() == [
        ("URL", "ok"),
        *[("URL+Device", "server_error")] * 3,
        ("URL+Channel", "ok"),
    ]


def test_a_refused_save_is_logged_and_leaves_the_read_due() -> None:
    db = FakeDb(refuse_rows=True)
    transport, seen = clarity_answering(page("/a", 30))
    out = run(db, transport)
    assert out["state"] == "failed" and len(seen) == 1  # the round's read stops there
    assert db.logged_calls() == [("URL", "save_failed")]
    # Next round: the read is still due, and the failed save counted as an attempt.
    calls = [call(JUST_AFTER_MIDNIGHT, "save_failed", "URL")]
    assert behaviour.reads_due(calls, JUST_AFTER_MIDNIGHT) == ALL_READS


def test_reads_stop_at_the_cap_counting_earlier_calls() -> None:
    earlier = [call(JUST_AFTER_MIDNIGHT - timedelta(hours=20), "server_error")] * (
        behaviour.CALL_CAP - 1
    )
    db = FakeDb(calls=earlier)
    transport, seen = clarity_answering(page("/a", 30))
    out = run(db, transport)
    assert len(seen) == 1 and out["reads"]["URL"]["state"] == "ok"
    assert out["reads"]["URL+Device"] == {"state": "daily_limit"}


def test_old_rows_are_removed_after_a_read() -> None:
    db = FakeDb()
    transport, _ = clarity_answering(page("/a", 30), page("/a", 30), page("/a", 30))
    run(db, transport)
    deletes = {t: p for m, t, p, _ in db.writes if m == "DELETE"}
    assert deletes["cro_behaviour_daily"]["window_end"] == "lt.2025-11-03T05:10:00+00:00"  # 400 d
    assert deletes["cro_clarity_call"]["called_at"] == "lt.2026-11-08T05:10:00+00:00"  # 30 days


def test_a_database_failure_never_breaks_the_round() -> None:
    transport, seen = clarity_answering()
    out = run(FakeDb(fail=True), transport)
    assert out["state"] == "failed" and seen == []


def test_figures_with_no_merge_rule_are_logged_and_counted(
    caplog: pytest.LogCaptureFixture,
) -> None:
    info = {"totalSessionCount": 9, "URL": "/a", "brandNewFigure": 1}
    answer = httpx.Response(200, json=[{"metricName": "Traffic", "information": [info]}])
    transport, _ = clarity_answering(
        answer, page("/a", 9, Device="Mobile"), page("/a", 9, Channel="Direct")
    )
    out = run(FakeDb(), transport)
    assert out["reads"]["URL"]["unknown_fields"] == 1
    assert out["reads"]["URL+Device"]["unknown_fields"] == 0
    assert "brandNewFigure" in caplog.text and "no merge rule" in caplog.text

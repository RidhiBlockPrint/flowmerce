"""The daily GA4 page report (cro/behaviour.py, phase 2 of docs/plans/cro-drop-points.md): how
GA4's rows become one stored row per GA4 day and page, when the read is due, how GA4 is asked
(retries, paging) and that it never breaks the CRO round. No network: GA4 and Supabase are
MockTransports, and Google sign-in is faked.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import httpx
import pytest
from tests.unit.cro.test_behaviour import CFG, JUST_AFTER_MIDNIGHT, NY, FakeDb

from flowmerce.modules.cro import behaviour, clarity, data
from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.integrations import google
from flowmerce.modules.shipping.supabase import SupabaseClient

RIDHI = config.brands["ridhi"]
DEVICE = behaviour.GA4_READS["page+device"]
CHANNEL = behaviour.GA4_READS["page+channel"]


@pytest.fixture(autouse=True)
def _ga4(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CRO_GA4_PAGE_READ", "true")
    monkeypatch.setattr(google, "_token", lambda scope: "google-token")
    monkeypatch.setattr(google, "ga4_configured", lambda b: True)
    behaviour.GA4_PAGES.state.clear()
    data._stores.clear()
    yield
    behaviour.GA4_PAGES.state.clear()
    data._stores.clear()


def ga4_row(day: str, path: str, sessions: int, split: str | None = None) -> dict[str, Any]:
    """A GA4 answer row: every figure 1 except sessions."""
    dims = [day, path] + ([split] if split is not None else [])
    figures = [sessions if m == "sessions" else 1 for m in behaviour.GA4_METRICS]
    return {
        "dimensionValues": [{"value": d} for d in dims],
        "metricValues": [{"value": str(v)} for v in figures],
    }


def answer(
    *rows: dict[str, Any], zone: str = "America/New_York", total: int | None = None
) -> httpx.Response:
    body = {
        "rows": list(rows),
        "rowCount": len(rows) if total is None else total,
        "metadata": {"timeZone": zone},
    }
    return httpx.Response(200, json=body)


def ga4_answering(
    *answers: httpx.Response | Exception,
) -> tuple[httpx.MockTransport, list[dict[str, Any]]]:
    """A GA4 that gives `answers` in turn; the request bodies it saw are kept."""
    seen: list[dict[str, Any]] = []
    queue = list(answers)

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        got = queue.pop(0)
        if isinstance(got, Exception):
            raise got
        return got

    return httpx.MockTransport(handle), seen


def connections(db: FakeDb, transport: httpx.MockTransport) -> behaviour.Connections:
    return behaviour.Connections(
        SupabaseClient(CFG, httpx.MockTransport(db)),
        google_transport=transport,
        sleep=lambda s: None,
    )


# ------------------------------------------------------------------ GA4 rows -> stored rows
def test_a_pages_spellings_are_added_up_into_one_row_on_the_store_address() -> None:
    rows = [ga4_row("20261205", "/Products/Cloth/", 3), ga4_row("20261205", "/products/cloth", 4)]
    [page] = behaviour.ga4_rows(rows, behaviour.Ga4Shape(None, "America/New_York", "shop.com"))
    assert page["page_url"] == "https://shop.com/products/cloth"
    assert page["page_path"] == "/products/cloth"
    assert (page["device"], page["channel"]) == (clarity.ALL, clarity.ALL)
    assert page["metrics"][behaviour.GA4_BLOCK]["sessions"] == 7
    assert page["metrics"][behaviour.GA4_BLOCK]["addToCarts"] == 2


def test_every_day_is_its_own_row() -> None:
    rows = [ga4_row("20261205", "/a", 9), ga4_row("20261206", "/a", 9)]
    got = behaviour.ga4_rows(rows, behaviour.Ga4Shape(None, "America/New_York", "shop.com"))
    assert sorted(r["window_start"] for r in got) == [
        "2026-12-05T05:00:00+00:00",
        "2026-12-06T05:00:00+00:00",
    ]


@pytest.mark.parametrize(("sessions", "kept"), [(0, False), (4, False), (5, True)])
def test_pages_below_the_minimum_sessions_that_day_are_left_out(sessions: int, kept: bool) -> None:
    rows = [ga4_row("20261205", "/a", sessions)]
    assert (
        bool(behaviour.ga4_rows(rows, behaviour.Ga4Shape(None, "America/New_York", "shop.com")))
        is kept
    )


@pytest.mark.parametrize(
    "path", ["", "(not set)", "(other)", "products/no-slash", "/p" + "x" * clarity.MAX_URL_LENGTH]
)
def test_unusable_paths_are_left_out(path: str) -> None:
    assert (
        behaviour.ga4_rows(
            [ga4_row("20261205", path, 9)], behaviour.Ga4Shape(None, "America/New_York", "shop.com")
        )
        == []
    )


def test_the_device_split_fills_the_device_and_the_channel_split_the_channel() -> None:
    device = behaviour.ga4_rows(
        [ga4_row("20261205", "/a", 9, "mobile")], behaviour.Ga4Shape(DEVICE, "UTC", "shop.com")
    )
    channel = behaviour.ga4_rows(
        [ga4_row("20261205", "/a", 9, "Paid Social")],
        behaviour.Ga4Shape(CHANNEL, "UTC", "shop.com"),
    )
    assert (device[0]["device"], device[0]["channel"]) == ("mobile", clarity.ALL)
    assert (channel[0]["device"], channel[0]["channel"]) == (clarity.ALL, "Paid Social")


@pytest.mark.parametrize("value", ["", "(not set)"])
def test_an_empty_split_value_is_unknown_not_all(value: str) -> None:
    [page] = behaviour.ga4_rows(
        [ga4_row("20261205", "/a", 9, value)], behaviour.Ga4Shape(DEVICE, "UTC", "shop.com")
    )
    assert page["device"] == clarity.UNKNOWN


def test_the_day_is_placed_in_ga4s_own_time_zone() -> None:
    # Cotton Print Club's GA4 property counts days in Los Angeles time (seen 8 Dec 2026).
    [page] = behaviour.ga4_rows(
        [ga4_row("20261205", "/a", 9)], behaviour.Ga4Shape(None, "America/Los_Angeles", "shop.com")
    )
    assert page["window_start"] == "2026-12-05T08:00:00+00:00"
    assert page["window_end"] == "2026-12-06T08:00:00+00:00"


def test_the_day_the_clocks_go_forward_is_23_hours_long() -> None:
    [page] = behaviour.ga4_rows(
        [ga4_row("20270314", "/a", 9)], behaviour.Ga4Shape(None, "America/New_York", "shop.com")
    )
    assert page["window_start"] == "2027-03-14T05:00:00+00:00"
    assert page["window_end"] == "2027-03-15T04:00:00+00:00"


def test_no_rows_give_nothing() -> None:
    assert behaviour.ga4_rows([], behaviour.Ga4Shape(None, "UTC", "shop.com")) == []


# ------------------------------------------------------------------ when the read is due
def test_due_with_no_read_yet() -> None:
    assert behaviour.daily_read_due({}, JUST_AFTER_MIDNIGHT) is True


def test_not_due_again_on_the_same_store_day() -> None:
    late = JUST_AFTER_MIDNIGHT.replace(hour=23, minute=59)
    assert behaviour.daily_read_due({"done": JUST_AFTER_MIDNIGHT.date()}, late) is False


def test_due_again_after_the_stores_midnight() -> None:
    done = (JUST_AFTER_MIDNIGHT - timedelta(days=1)).date()
    assert behaviour.daily_read_due({"done": done}, JUST_AFTER_MIDNIGHT) is True


@pytest.mark.parametrize(("minutes", "due"), [(-1, False), (0, True)])
def test_after_a_failure_it_waits(minutes: int, due: bool) -> None:
    state = {"wait_until": JUST_AFTER_MIDNIGHT}
    assert behaviour.daily_read_due(state, JUST_AFTER_MIDNIGHT + timedelta(minutes=minutes)) is due


def test_a_refused_ga4_waits_until_the_stores_next_day_and_other_failures_an_hour() -> None:
    evening = datetime(2026, 12, 8, 21, 30, tzinfo=NY)
    assert behaviour.wait_after_failure("refused", evening) == datetime(
        2026, 12, 9, 0, 0, tzinfo=NY
    )
    assert behaviour.wait_after_failure("server_error", evening) == evening + timedelta(hours=1)


# ------------------------------------------------------------------ asking GA4
def test_a_server_error_is_asked_again_after_a_pause() -> None:
    transport, seen = ga4_answering(httpx.Response(503), answer())
    pauses: list[float] = []
    got = google.ga4_run_report(RIDHI, {"x": 1}, google.Hooks(transport, pauses.append))
    assert got["rowCount"] == 0 and len(seen) == 2 and pauses == [5.0]


@pytest.mark.parametrize(
    ("status", "state"), [(401, "refused"), (403, "refused"), (429, "quota"), (400, "error")]
)
def test_a_refusal_or_the_quota_is_not_asked_again(status: int, state: str) -> None:
    transport, seen = ga4_answering(httpx.Response(status, json={"error": {"message": "no"}}))
    with pytest.raises(google.GoogleApiError) as e:
        google.ga4_run_report(RIDHI, {}, google.Hooks(transport, lambda s: None))
    assert e.value.state == state and len(seen) == 1
    assert RIDHI.id in e.value.message and "google-token" not in e.value.message


def test_network_failures_stop_after_three_attempts_with_growing_pauses() -> None:
    transport, seen = ga4_answering(*[httpx.ConnectError("down")] * 3)
    pauses: list[float] = []
    with pytest.raises(google.GoogleApiError) as e:
        google.ga4_run_report(RIDHI, {}, google.Hooks(transport, pauses.append))
    assert e.value.state == "connection_failed" and len(seen) == 3 and pauses == [5.0, 20.0]


def test_the_report_pages_through_every_row(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(behaviour, "GA4_PAGE_ROWS", 2)
    first = answer(ga4_row("20261205", "/a", 9), ga4_row("20261205", "/b", 9), total=3)
    transport, seen = ga4_answering(first, answer(ga4_row("20261205", "/c", 9), total=3))
    rows, zone = behaviour.ga4_page_report(RIDHI, None, connections(FakeDb(), transport))
    assert len(rows) == 3 and zone == "America/New_York"
    assert [b["offset"] for b in seen] == [0, 2] and {b["limit"] for b in seen} == {2}
    assert seen[0]["dateRanges"] == [{"startDate": "3daysAgo", "endDate": "yesterday"}]
    assert [d["name"] for d in seen[0]["dimensions"]] == ["date", "pagePath"]
    # US visitors only on every page of the report: GA4 keeps bot visits from abroad (11 Dec 2026)
    us = {"filter": {"fieldName": "country", "stringFilter": {"value": "United States"}}}
    assert [b["dimensionFilter"] for b in seen] == [us, us]


def test_a_report_without_a_time_zone_is_an_error() -> None:
    transport, _ = ga4_answering(answer(zone=""))
    with pytest.raises(google.GoogleApiError):
        behaviour.ga4_page_report(RIDHI, DEVICE, connections(FakeDb(), transport))


# ------------------------------------------------------------------ the daily read
def with_history() -> FakeDb:
    """A database that already holds GA4 days from 40 days before the read: no history read."""
    db = FakeDb()
    old = JUST_AFTER_MIDNIGHT - timedelta(days=40)
    db.tables["cro_behaviour_daily"] = [{"window_start": old.astimezone(UTC).isoformat()}]
    return db


def three_reads() -> tuple[httpx.MockTransport, list[dict[str, Any]]]:
    return ga4_answering(
        answer(ga4_row("20261205", "/a", 30)),
        answer(ga4_row("20261205", "/a", 20, "mobile")),
        answer(ga4_row("20261205", "/a", 25, "Direct")),
    )


def test_the_three_reads_are_stored_and_the_day_counts_as_done() -> None:
    db = with_history()
    transport, seen = three_reads()
    out = behaviour.read_ga4_pages_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out["state"] == "ok" and len(seen) == 3
    assert [d["name"] for d in seen[1]["dimensions"]][-1] == "deviceCategory"
    assert [d["name"] for d in seen[2]["dimensions"]][-1] == "sessionDefaultChannelGroup"
    stored = [row for _, _, _, rows in db.posted("cro_behaviour_daily") for row in rows]
    assert {(r["device"], r["channel"]) for r in stored} == {
        ("all", "all"),
        ("mobile", "all"),
        ("all", "Direct"),
    }
    assert {r["source"] for r in stored} == {"ga4"}
    assert {p["on_conflict"] for _, _, p, _ in db.posted("cro_behaviour_daily")} == {
        behaviour.CONFLICT
    }
    again, _ = ga4_answering()
    later = JUST_AFTER_MIDNIGHT + timedelta(hours=3)
    assert behaviour.read_ga4_pages_if_due("RBP", later, connections(db, again)) == {
        "state": "not_due"
    }


def test_switched_off_asks_nobody(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CRO_GA4_PAGE_READ")
    transport, seen = ga4_answering()
    assert behaviour.read_ga4_pages_if_due(
        "RBP", JUST_AFTER_MIDNIGHT, connections(FakeDb(), transport)
    ) == {"state": "off"}
    assert seen == []


def test_not_set_up_asks_nobody(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(google, "ga4_configured", lambda b: False)
    transport, seen = ga4_answering()
    out = behaviour.read_ga4_pages_if_due(
        "RBP", JUST_AFTER_MIDNIGHT, connections(FakeDb(), transport)
    )
    assert out == {"state": "not_configured"} and seen == []


def test_a_failed_read_is_tried_again_an_hour_later_and_never_breaks_the_round() -> None:
    transport, _ = ga4_answering(*[httpx.Response(500)] * 3)
    out = behaviour.read_ga4_pages_if_due(
        "RBP", JUST_AFTER_MIDNIGHT, connections(FakeDb(), transport)
    )
    assert out["state"] == "failed"
    assert (
        behaviour.daily_read_due(
            behaviour.GA4_PAGES.state["RBP"], JUST_AFTER_MIDNIGHT + timedelta(minutes=59)
        )
        is False
    )
    assert (
        behaviour.daily_read_due(
            behaviour.GA4_PAGES.state["RBP"], JUST_AFTER_MIDNIGHT + timedelta(hours=1)
        )
        is True
    )


def test_a_database_failure_never_breaks_the_round() -> None:
    transport, _ = three_reads()
    out = behaviour.read_ga4_pages_if_due(
        "RBP", JUST_AFTER_MIDNIGHT, connections(FakeDb(fail=True), transport)
    )
    assert out["state"] == "failed" and "done" not in behaviour.GA4_PAGES.state["RBP"]


def test_old_ga4_rows_are_removed_after_a_read() -> None:
    db = with_history()
    transport, _ = three_reads()
    behaviour.read_ga4_pages_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    deletes = [p for m, t, p, _ in db.writes if m == "DELETE" and t == "cro_behaviour_daily"]
    assert [p["source"] for p in deletes] == ["eq.ga4"]
    cut_off = JUST_AFTER_MIDNIGHT - timedelta(days=behaviour.KEEP_DAYS)  # the read's own time
    assert deletes[0]["window_end"] == f"lt.{cut_off.isoformat()}"


# ------------------------------------------------------------------ the one-time history read
TODAY = date(2026, 12, 8)
RECENT = {"startDate": "3daysAgo", "endDate": "yesterday"}
HISTORY = [
    {"startDate": "10daysAgo", "endDate": "4daysAgo"},
    {"startDate": "17daysAgo", "endDate": "11daysAgo"},
    {"startDate": "24daysAgo", "endDate": "18daysAgo"},
    {"startDate": "31daysAgo", "endDate": "25daysAgo"},
]


def test_with_nothing_stored_the_read_goes_back_31_days_in_week_pieces_newest_first() -> None:
    assert behaviour.ga4_ranges(None, TODAY) == [RECENT, *HISTORY]


def test_the_pieces_cover_every_day_once() -> None:
    days = []
    for r in behaviour.ga4_ranges(None, TODAY)[1:]:
        start, end = (int(r[k].removesuffix("daysAgo")) for k in ("startDate", "endDate"))
        days += range(end, start + 1)
    assert sorted(days) == list(range(4, 32))


@pytest.mark.parametrize(
    ("days_back", "history"), [(29, False), (40, False), (28, True), (5, True)]
)
def test_a_short_stored_history_is_read_again(days_back: int, history: bool) -> None:
    got = behaviour.ga4_ranges(TODAY - timedelta(days=days_back), TODAY)
    assert (len(got) > 1) is history


class SplitDb(FakeDb):
    """GA4 rows kept per read (page, page+device, page+channel); a GET answers the oldest row of the
    asked read from the asked time on, as PostgREST would."""

    def __init__(self, oldest: dict[str, str]) -> None:
        super().__init__()
        self.oldest = oldest  # read name -> its oldest window_start

    def __call__(self, request: httpx.Request) -> httpx.Response:
        params = request.url.params
        if request.method != "GET" or not request.url.path.endswith("cro_behaviour_daily"):
            return super().__call__(request)
        read = {"neq.all": {"device": "page+device", "channel": "page+channel"}}
        name = next(
            (read["neq.all"][k] for k in ("device", "channel") if params.get(k) == "neq.all"),
            "page",
        )
        since = datetime.fromisoformat(params["window_start"].removeprefix("gte."))
        start = self.oldest.get(name)
        rows = [{"window_start": start}] if start and datetime.fromisoformat(start) >= since else []
        return httpx.Response(200, json=rows, headers={"content-range": f"*/{len(rows)}"})


def oldest(db: FakeDb, since: date = TODAY - timedelta(days=31)) -> date | None:
    return behaviour.oldest_ga4_day("store-1", SupabaseClient(CFG, httpx.MockTransport(db)), since)


NOV_7 = "2026-11-07T05:00:00+00:00"  # New York's 7 Nov


def test_the_oldest_day_is_the_latest_of_the_three_reads_oldest_days() -> None:
    db = SplitDb({"page": NOV_7, "page+device": NOV_7, "page+channel": "2026-11-20T05:00:00+00:00"})
    assert oldest(db) == date(2026, 11, 20)


def test_a_read_that_saved_nothing_means_no_history() -> None:
    # the oldest piece saved its page rows, then its device read failed
    assert oldest(SplitDb({"page": NOV_7, "page+channel": NOV_7})) is None


def test_days_before_the_last_31_do_not_count() -> None:
    # the read was off for a month: only rows from 60 days back are stored
    old = (datetime.combine(TODAY - timedelta(days=60), time(5), UTC)).isoformat()
    assert oldest(SplitDb(dict.fromkeys(behaviour.GA4_READS, old))) is None


def test_a_half_saved_oldest_piece_is_read_again() -> None:
    db = SplitDb({"page": NOV_7, "page+channel": NOV_7})
    replies = [answer(ga4_row("20261120", "/a", 9))] * 15
    transport, seen = ga4_answering(*replies)
    out = behaviour.read_ga4_pages_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out["history"] is True and len(seen) == 15


def test_after_a_month_switched_off_the_read_fills_the_last_31_days_again() -> None:
    sixty_days = JUST_AFTER_MIDNIGHT - timedelta(days=60)
    db = SplitDb(dict.fromkeys(behaviour.GA4_READS, sixty_days.astimezone(UTC).isoformat()))
    transport, seen = ga4_answering(*[answer(ga4_row("20261120", "/a", 9))] * 15)
    out = behaviour.read_ga4_pages_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out["history"] is True and len(seen) == 15


@pytest.mark.parametrize(
    ("window_start", "day"),
    [
        (
            "2026-12-06T05:10:00+00:00",
            date(2026, 12, 6),
        ),  # Clarity window ending just after New York midnight
        (
            "2026-12-06T08:00:00+00:00",
            date(2026, 12, 6),
        ),  # GA4 day in Los Angeles (Cotton Print Club)
        (
            "2026-12-05T18:30:00+00:00",
            date(2026, 12, 6),
        ),  # GA4 day in Kolkata: starts the evening before
        ("2026-12-06T00:00:00Z", date(2026, 12, 6)),  # GA4 day in UTC, written with a Z
    ],
)
def test_a_stored_row_counts_for_the_day_it_covers(window_start: str, day: date) -> None:
    assert behaviour.stored_day({"window_start": window_start}) == day


def test_the_first_read_asks_the_recent_days_then_the_history_and_saves_each_piece() -> None:
    db = FakeDb()
    replies = [answer(ga4_row("20261120", "/a", 9))] * 15
    transport, seen = ga4_answering(*replies)
    out = behaviour.read_ga4_pages_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out["state"] == "ok" and out["history"] is True
    assert [b["dateRanges"][0] for b in seen[::3]] == [RECENT, *HISTORY]
    assert len(db.posted("cro_behaviour_daily")) == 15
    assert out["reads"]["page"]["rows"] == 5


def test_a_history_read_that_fails_part_way_keeps_what_it_saved() -> None:
    db = FakeDb()
    transport, _ = ga4_answering(
        *[answer(ga4_row("20261120", "/a", 9))] * 6, *[httpx.ConnectError("down")] * 3
    )
    out = behaviour.read_ga4_pages_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out["state"] == "failed"
    assert len(db.posted("cro_behaviour_daily")) == 6


# The CRO round (scheduler.run_once): the behaviour and search reads run after every store's
# orders, each with the store's own local time, and their answers are filed under the store.

STORE_ZONES = {"RBP": "America/New_York", "CPC": "America/Los_Angeles"}


def quiet_round(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, str]]:
    """Fake everything in the round except the behaviour reads' wiring; returns the reads asked."""
    from zoneinfo import ZoneInfo

    from flowmerce.modules.cro import (
        alarms,
        brief_mail,
        journey,
        scheduler,
        search_pages,
        service,
        speed_tests,
        sync,
    )

    monkeypatch.setenv("CRO_WARM_VIEWS", "false")
    monkeypatch.setattr(sync, "sync_store", lambda store: {"store": store, "state": "skipped"})
    monkeypatch.setattr(alarms, "check_store", lambda store, today: {})
    monkeypatch.setattr(service, "today_for", lambda store: datetime(2026, 12, 8).date())
    monkeypatch.setattr(service, "store_timezone", lambda store: ZoneInfo(STORE_ZONES[store]))
    monkeypatch.setattr(scheduler, "_warm_catalog", lambda store: "cached")
    monkeypatch.setattr(brief_mail, "send_due", lambda brand, now: "not_due")
    asked: list[tuple[str, str, str]] = []

    def reader(name: str) -> Any:
        def read(store: str, local_now: datetime) -> dict[str, Any]:
            asked.append((name, store, str(local_now.tzinfo)))
            return {"state": f"{name} read for {store}"}

        return read

    monkeypatch.setattr(behaviour, "read_clarity_if_due", reader("clarity"))
    monkeypatch.setattr(behaviour, "read_ga4_pages_if_due", reader("ga4"))
    monkeypatch.setattr(search_pages, "read_if_due", reader("search"))
    monkeypatch.setattr(speed_tests, "read_field_if_due", reader("crux"))
    monkeypatch.setattr(journey, "read_journey_if_due", reader("journey"))
    return asked


def test_the_round_asks_every_read_with_each_stores_own_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from flowmerce.modules.cro import scheduler

    asked = quiet_round(monkeypatch)
    scheduler.run_once()
    assert sorted(asked) == sorted(
        [
            ("clarity", "RBP", "America/New_York"),
            ("ga4", "RBP", "America/New_York"),
            ("search", "RBP", "America/New_York"),
            ("crux", "RBP", "America/New_York"),
            ("journey", "RBP", "America/New_York"),
            ("clarity", "CPC", "America/Los_Angeles"),
            ("ga4", "CPC", "America/Los_Angeles"),
            ("search", "CPC", "America/Los_Angeles"),
            ("crux", "CPC", "America/Los_Angeles"),
            ("journey", "CPC", "America/Los_Angeles"),
        ]
    )


def test_the_round_files_each_read_under_its_own_name(monkeypatch: pytest.MonkeyPatch) -> None:
    from flowmerce.modules.cro import scheduler

    quiet_round(monkeypatch)
    out = scheduler.run_once()
    assert out["stores"]["RBP"]["clarity"] == {"state": "clarity read for RBP"}
    assert out["stores"]["RBP"]["ga4_pages"] == {"state": "ga4 read for RBP"}
    assert out["stores"]["CPC"]["ga4_pages"] == {"state": "ga4 read for CPC"}
    assert out["stores"]["CPC"]["search_pages"] == {"state": "search read for CPC"}
    assert out["stores"]["CPC"]["visitor_report"] == {"state": "crux read for CPC"}
    assert out["stores"]["RBP"]["journey"] == {"state": "journey read for RBP"}
    assert out["stores"]["RBP"]["state"] == "skipped"  # the order sync's answer is kept beside them


def test_a_store_without_a_time_zone_skips_every_read_and_the_round_goes_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from flowmerce.modules.cro import scheduler, service

    asked = quiet_round(monkeypatch)

    def no_zone(store: str) -> Any:
        raise KeyError(f"no time zone saved for {store}")

    monkeypatch.setattr(service, "store_timezone", no_zone)
    out = scheduler.run_once()
    assert asked == []
    assert out["stores"]["RBP"]["clarity"]["state"] == "failed"
    assert out["stores"]["CPC"]["ga4_pages"]["state"] == "failed"
    assert out["stores"]["CPC"]["search_pages"]["state"] == "failed"
    assert out["stores"]["CPC"]["visitor_report"]["state"] == "failed"
    assert out["stores"]["CPC"]["journey"]["state"] == "failed"

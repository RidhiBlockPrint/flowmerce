"""CRO > Competitors, the weekly speed read (cro/competitor_speed.py): when Google's week is new,
how CrUX's answer becomes weekly rows, what each failure does to the round, and the page's answer.
Google and the database are fakes; the time is a test input."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from flowmerce.modules.cro import competitor_speed as speed
from flowmerce.modules.seo.integrations import google
from flowmerce.modules.shipping.supabase import Page

OURS = "https://ours.example.com"
THEIRS = "https://theirs.example.com"
# Wednesday 10 Dec 2026; Google's latest week counts from Monday 7 Dec 05:00 UTC.
WEDNESDAY = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _switched_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    speed._wait.clear()
    monkeypatch.setattr(speed, "competitors_on", lambda: True)
    monkeypatch.setattr(speed, "speed_key", lambda: "test-key")
    monkeypatch.setattr(speed, "is_new_db", lambda c: True)
    monkeypatch.setattr(
        speed,
        "our_sites",
        lambda brand: [{"key": "ridhi", "name": "Ridhi", "website": OURS, "ours": True}],
    )
    yield
    speed._wait.clear()


class FakeDb:
    """The competitor list, the stored checks and weeks, and every write."""

    def __init__(self, checks: list[dict[str, Any]] | None = None) -> None:
        self.list = [
            {
                "id": "c1",
                "name": "Theirs",
                "website": THEIRS,
                "competes_with": "both",
                "kind": "direct",
                "active": True,
                "compare_speed": True,
            },
        ]
        self.checks = checks or []
        self.weeks: list[dict[str, Any]] = []
        self.upserts: list[tuple[str, list[dict[str, Any]]]] = []
        self.deletes = 0

    def select(self, table: str, params: Any = None, **_: Any) -> Page:
        rows = {"competitor": self.list, speed.CHECKS: self.checks, speed.WEEKS: self.weeks}[table]
        return Page(list(rows), None)

    def upsert(self, table: str, rows: list[dict[str, Any]], on_conflict: str) -> None:
        self.upserts.append((table, rows))

    def delete_returning(self, table: str, filters: Any) -> list[dict[str, Any]]:
        self.deletes += 1
        return []


def _google(
    status: int, body: dict[str, Any] | None = None
) -> tuple[google.Hooks, list[httpx.Request]]:
    asked: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(status, json=body or {})

    return google.Hooks(transport=httpx.MockTransport(answer), sleep=lambda _s: None), asked


def _answer(lcp: list[Any], cls: list[Any] | None = None) -> dict[str, Any]:
    periods = [
        {
            "firstDate": {"year": 2026, "month": 11, "day": 1 + 7 * i},
            "lastDate": {"year": 2026, "month": 11, "day": 28 - 7 * (len(lcp) - 1 - i)},
        }
        for i in range(len(lcp))
    ]
    return {
        "record": {
            "collectionPeriods": periods,
            "metrics": {
                "largest_contentful_paint": {"percentilesTimeseries": {"p75s": lcp}},
                "cumulative_layout_shift": {
                    "percentilesTimeseries": {"p75s": cls or [None] * len(lcp)}
                },
            },
        }
    }


# ------------------------------------------------------------------------------------ when
@pytest.mark.parametrize(
    ("now", "update"),
    [
        (datetime(2026, 12, 7, 4, 59, tzinfo=UTC), datetime(2026, 11, 30, 5, tzinfo=UTC)),
        (datetime(2026, 12, 7, 5, 0, tzinfo=UTC), datetime(2026, 12, 7, 5, tzinfo=UTC)),
        (datetime(2026, 12, 13, 23, 59, tzinfo=UTC), datetime(2026, 12, 7, 5, tzinfo=UTC)),
        (datetime(2027, 1, 1, 0, 0, tzinfo=UTC), datetime(2026, 12, 28, 5, tzinfo=UTC)),
    ],
)
def test_googles_week_starts_monday_five_utc(now: datetime, update: datetime) -> None:
    assert speed.latest_update(now) == update


def test_a_monday_in_another_time_zone_counts_in_utc() -> None:
    # 00:30 Tuesday in Kolkata is still Monday 19:00 UTC: this week's update is already out.
    from zoneinfo import ZoneInfo

    tuesday_kolkata = datetime(2026, 12, 8, 0, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert speed.latest_update(tuesday_kolkata) == datetime(2026, 12, 7, 5, tzinfo=UTC)


def test_a_check_before_the_update_is_due_and_after_it_is_not() -> None:
    assert speed.is_due(None, WEDNESDAY)
    assert speed.is_due(datetime(2026, 12, 7, 4, 59, tzinfo=UTC), WEDNESDAY)
    assert not speed.is_due(datetime(2026, 12, 7, 5, 0, tzinfo=UTC), WEDNESDAY)


def test_never_asked_websites_come_first() -> None:
    checks = {
        (OURS, "phone"): {"checked_at": "2026-12-01T05:00:00+00:00"},
        (OURS, "desktop"): {"checked_at": "2026-12-08T05:00:00+00:00"},
    }
    assert speed.due_targets([OURS, THEIRS], checks, WEDNESDAY) == [
        (THEIRS, "desktop"),
        (THEIRS, "phone"),
        (OURS, "phone"),
    ]


# ------------------------------------------------------------------------------------ rows
def test_cls_comes_as_text_and_weeks_without_any_figure_are_left_out() -> None:
    rows = speed.weekly_rows(OURS, "phone", _answer([2400, None, 2600.4], ["0.05", None, "0.123"]))
    assert [(r["lcp_p75_ms"], r["cls_p75"]) for r in rows] == [(2400, 0.05), (2600, 0.123)]
    assert rows[0]["period_end"] == "2026-11-14" and rows[0]["inp_p75_ms"] is None


def test_an_empty_answer_gives_no_rows() -> None:
    assert speed.weekly_rows(OURS, "phone", {}) == []


# ------------------------------------------------------------------------------------ the round
def test_a_due_round_asks_every_website_and_device_once_and_saves_the_weeks() -> None:
    db = FakeDb()
    hooks, asked = _google(200, _answer([2400]))
    got = speed.read_if_due(WEDNESDAY, db, hooks)  # type: ignore[arg-type]
    assert got["state"] == "ok" and got["asked"] == 4 and got["saved_weeks"] == 4
    assert len(asked) == 4 and all(r.headers["X-goog-api-key"] == "test-key" for r in asked)
    assert "test-key" not in str(asked[0].url)
    assert db.deletes == 1


def test_nothing_is_asked_when_every_check_is_this_weeks() -> None:
    fresh = "2026-12-08T05:00:00+00:00"
    db = FakeDb(
        [
            {"origin": o, "device": d, "checked_at": fresh}
            for o in (OURS, THEIRS)
            for d in ("phone", "desktop")
        ]
    )
    hooks, asked = _google(200, _answer([2400]))
    assert speed.read_if_due(WEDNESDAY, db, hooks)["state"] == "not_due"  # type: ignore[arg-type]
    assert asked == [] and db.upserts == [] and db.deletes == 0


def test_a_website_google_has_no_figures_for_is_stored_as_no_data() -> None:
    db = FakeDb()
    hooks, _ = _google(404, {"error": {"message": "chrome ux report data not found"}})
    got = speed.read_if_due(WEDNESDAY, db, hooks)  # type: ignore[arg-type]
    assert got["state"] == "ok" and got["no_data"] == 4
    checks = [row for table, rows in db.upserts if table == speed.CHECKS for row in rows]
    assert {c["status"] for c in checks} == {"no_data"}


def test_a_refused_key_stops_the_round_until_the_next_utc_day() -> None:
    db = FakeDb()
    hooks, asked = _google(403, {"error": {"message": "API key not valid"}})
    got = speed.read_if_due(WEDNESDAY, db, hooks)  # type: ignore[arg-type]
    assert got["state"] == "failed" and got["until"] == "2026-12-11T00:00:00+00:00"
    assert len(asked) == 1 and db.upserts == []
    later, again = _google(200, _answer([2400]))
    assert (
        speed.read_if_due(datetime(2026, 12, 10, 23, 0, tzinfo=UTC), db, later)["state"]
        == "waiting"
    )  # type: ignore[arg-type]
    assert again == []


def test_one_website_failing_is_stored_as_error_and_the_round_goes_on() -> None:
    # A 400 is not retried and does not stop the round: each website and device is stored, so
    # none is asked again until next week.
    db = FakeDb()
    hooks, asked = _google(400, {"error": {"message": "bad origin"}})
    got = speed.read_if_due(WEDNESDAY, db, hooks)  # type: ignore[arg-type]
    assert got["state"] == "ok" and got["errors"] == 4 and len(asked) == 4
    checks = [row for table, rows in db.upserts if table == speed.CHECKS for row in rows]
    assert {c["status"] for c in checks} == {"error"} and "bad origin" in checks[0]["message"]
    assert speed._wait == {}


def test_googles_quota_waits_an_hour() -> None:
    hooks, _ = _google(429)
    got = speed.read_if_due(WEDNESDAY, FakeDb(), hooks)  # type: ignore[arg-type]
    assert got["until"] == "2026-12-10T10:00:00+00:00"


def test_switched_off_or_without_a_key_nothing_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    hooks, asked = _google(200)
    monkeypatch.setattr(speed, "speed_key", lambda: "")
    assert speed.read_if_due(WEDNESDAY, FakeDb(), hooks)["state"] == "not_configured"  # type: ignore[arg-type]
    monkeypatch.setattr(speed, "competitors_on", lambda: False)
    assert speed.read_if_due(WEDNESDAY, FakeDb(), hooks)["state"] == "off"  # type: ignore[arg-type]
    assert asked == []


# ------------------------------------------------------------------------------------ the page
def test_the_page_shows_the_latest_week_its_rating_and_the_phone_trend() -> None:
    db = FakeDb(
        [
            {
                "origin": OURS,
                "device": "phone",
                "checked_at": "2026-12-08T05:00:00+00:00",
                "status": "ok",
                "message": "",
            }
        ]
    )
    db.weeks = [
        {
            "origin": OURS,
            "device": "phone",
            "period_end": "2026-11-29",
            "lcp_p75_ms": 2600,
            "inp_p75_ms": 150,
            "cls_p75": "0.05",
        },
        {
            "origin": OURS,
            "device": "phone",
            "period_end": "2026-12-06",
            "lcp_p75_ms": 2400,
            "inp_p75_ms": 520,
            "cls_p75": "0.30",
        },
    ]
    view = speed.speed_view("ridhi", WEDNESDAY, db)  # type: ignore[arg-type]
    ours, theirs = view["sites"]
    phone = ours["devices"]["phone"]
    assert (phone["lcp"], phone["inp"]["rating"], phone["cls"]["rating"]) == (
        {"p75": 2400.0, "rating": "good"},
        "poor",
        "poor",
    )
    assert [t["lcp_ms"] for t in ours["trend"]] == [2600, 2400]
    assert ours["status"] == "ok" and theirs["status"] == "not_read_yet"
    assert view["listed"] == 1 and view["last_checked"] == "2026-12-08T05:00:00+00:00"


def week(origin: str, device: str, end: str, lcp: Any, inp: Any, cls: Any) -> dict[str, Any]:
    return {
        "origin": origin,
        "device": device,
        "period_end": end,
        "lcp_p75_ms": lcp,
        "inp_p75_ms": inp,
        "cls_p75": cls,
    }


def test_site_health_gets_each_competitors_newest_figures_for_both_devices() -> None:
    db = FakeDb()
    db.list.append(
        {**db.list[0], "id": "c2", "name": "No figure", "website": "https://none.example"}
    )
    db.list.append({**db.list[0], "id": "c3", "name": "No website", "website": None})
    db.list.append({**db.list[0], "id": "c4", "name": "Gone", "active": False})
    db.list.append({**db.list[0], "id": "c5", "name": "Only CPC", "competes_with": "cpc"})
    db.weeks = [  # newest first, as the read asks
        week(THEIRS, "phone", "2026-12-06", 900, 180, "0.30"),
        week(OURS, "phone", "2026-12-06", 1, 1, "0"),  # ours is not a competitor
        week(THEIRS, "phone", "2026-11-29", 2600, 260, "0.10"),
        week(THEIRS, "desktop", "2026-11-29", 800, None, 0),  # 0 is a figure
    ]
    asked: list[Any] = []
    select = db.select
    db.select = lambda table, params=None, **kw: (  # type: ignore[method-assign]
        asked.append((table, params)) or select(table, params, **kw)
    )
    got = speed.newest_figures("ridhi", WEDNESDAY, db)  # type: ignore[arg-type]
    nothing = {"lcp": None, "inp": None, "cls": None}
    assert got == [
        {
            "name": "Theirs",
            "to": "2026-12-06",
            "phone": {"lcp": 900.0, "inp": 180.0, "cls": 0.3},
            "desktop": {"lcp": 800.0, "inp": None, "cls": 0.0},
        },
        {"name": "No figure", "to": None, "phone": nothing, "desktop": nothing},
    ]
    assert sorted(t for t, _ in asked) == ["competitor", speed.WEEKS]  # two reads, however many
    (params,) = [p for t, p in asked if t == speed.WEEKS]
    assert ("period_end", "gte.2026-11-19") in params  # 3 weeks: an older figure is not used
    assert ("order", "period_end.desc") in params


def test_the_two_reads_run_at_the_same_time_and_are_shared_by_the_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = FakeDb()
    batches: list[int] = []

    def together(*calls: Any) -> list[Any]:
        batches.append(len(calls))
        return [call() for call in calls]

    monkeypatch.setattr(speed, "cro_client", lambda: db)
    speed.data.forget_reads()
    first = speed.kept_figures("ridhi", WEDNESDAY, together)
    assert speed.kept_figures("ridhi", WEDNESDAY, together) == first and batches == [2]
    speed.kept_figures("cpc", WEDNESDAY, together)
    speed.data.forget_reads()
    assert batches == [2, 2]  # each store has its own competitors


def test_no_competitor_compared_on_speed_gives_no_figures() -> None:
    db = FakeDb()
    db.list[0]["compare_speed"] = False
    assert speed.newest_figures("ridhi", WEDNESDAY, db) == []  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("origin", "phone", "status"),
    [(None, "ok", "no_website"), (OURS, "no_data", "no_data"), (OURS, "error", "error")],
)
def test_a_row_without_figures_says_why(origin: str | None, phone: str, status: str) -> None:
    devices = {
        "phone": {"status": phone, "period_end": None},
        "desktop": {"status": "ok", "period_end": None},
    }
    assert speed.site_status(origin, devices) == status

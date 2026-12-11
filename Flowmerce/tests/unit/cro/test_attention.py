"""CRO Page attention (cro/attention.py, owner 11 Dec 2026): each page's Clarity figures per device,
the ranking worst first, the pages too quiet to rank, the stored days read and the Open in Clarity
links. No network: Supabase is a MockTransport over FakeDb.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, timedelta
from typing import Any

import httpx
import pytest
from tests.unit.cro.test_behaviour import CFG, FakeDb

from flowmerce.modules.cro import attention, clarity, data
from flowmerce.modules.shipping.supabase import SupabaseClient

TODAY = date(2026, 12, 11)


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.delenv("RIDHI_CLARITY_PROJECT_ID", raising=False)
    monkeypatch.delenv("CPC_CLARITY_PROJECT_ID", raising=False)
    monkeypatch.setattr(clarity, "web_address", lambda b: "ridhi.example")
    data._stores.clear()
    yield
    data._stores.clear()


def block(sessions: float, percent: float) -> dict[str, float]:
    return {"sessionsCount": sessions, "sessionsWithMetricPercentage": percent}


def row(
    path: str = "/a",
    device: str = "all",
    visits: float = 100,
    quick: float = 0,
    rage: float = 0,
    dead: float = 0,
    errors: float = 0,
    scroll: float | None = 50,
    time: float | None = 60,
    active: float | None = 20,
    day: date = date(2026, 12, 9),
) -> dict[str, Any]:
    """One stored Clarity row (as_row's shape) covering `day` (Clarity reads just after midnight
    New York time, 05:00 UTC)."""
    start = datetime(day.year, day.month, day.day, 5, tzinfo=None)
    engagement = {} if time is None else {"totalTime": time, "activeTime": active}
    return {
        "window_start": f"{start.isoformat()}+00:00",
        "window_end": f"{(start + timedelta(hours=24)).isoformat()}+00:00",
        "page_path": path,
        "device": device,
        "metrics": {
            "Traffic": {"totalSessionCount": visits},
            "ScrollDepth": {} if scroll is None else {"averageScrollDepth": scroll},
            "EngagementTime": engagement,
            "RageClickCount": block(visits, rage),
            "DeadClickCount": block(visits, dead),
            "QuickbackClick": block(visits, quick),
            "ScriptErrorCount": block(visits, errors),
        },
    }


# ----------------------------------------------------------------------------- figures
def test_the_figures_add_the_days_and_weight_scroll_and_time_by_visits() -> None:
    got = attention.figures(
        [
            row(visits=100, quick=10, scroll=40, time=30, active=10),
            row(visits=300, quick=20, scroll=80, time=90, active=50),
        ]
    )
    assert got["visits"] == 400
    assert got["problems"]["quick_backs"] == {"went": 70, "of": 400, "rate": 0.175}
    assert got["scroll"] == 70.0  # (40*100 + 80*300) / 400
    assert got["time_s"] == 75.0  # (30*100 + 90*300) / 400
    assert got["active_s"] == 40.0


def test_no_rows_give_no_visits_and_no_rates() -> None:
    got = attention.figures([])
    assert got["visits"] == 0
    assert got["problems"]["rage_clicks"] == {"went": 0, "of": 0, "rate": None}
    assert (got["scroll"], got["time_s"], got["active_s"]) == (None, None, None)


def test_a_day_without_a_time_does_not_pull_the_average_down() -> None:
    got = attention.figures([row(visits=100, time=60, active=30), row(visits=100, time=None)])
    assert got["visits"] == 200
    assert got["time_s"] == 60.0
    assert got["active_s"] == 30.0


def test_a_day_with_no_visits_has_no_say_in_the_time() -> None:
    got = attention.figures([row(visits=0, time=600), row(visits=50, time=40)])
    assert got["time_s"] == 40.0


# ----------------------------------------------------------------------------- ranking
@pytest.mark.parametrize(("visits", "ranked"), [(29, False), (30, True), (0, False)])
def test_pages_below_the_minimum_visits_are_only_counted(visits: int, ranked: bool) -> None:
    got = attention.rank([row("/a", visits=visits, quick=50), row("/b", visits=500)])
    assert [p["path"] for p in got["pages"]] == (["/a", "/b"] if ranked else ["/b"])
    assert got["too_few"] == (0 if ranked else 1)


def test_the_worst_page_comes_first_on_any_of_the_three_problems() -> None:
    got = attention.rank(
        [
            row("/quick", quick=20),
            row("/rage", rage=30),
            row("/dead", dead=10),
            row("/clean", visits=900),
        ]
    )
    assert [p["path"] for p in got["pages"]] == ["/rage", "/quick", "/dead", "/clean"]


def test_script_errors_are_shown_but_do_not_rank() -> None:
    got = attention.rank([row("/errors", errors=100), row("/quick", quick=5)])
    assert [p["path"] for p in got["pages"]] == ["/quick", "/errors"]
    assert got["pages"][1]["devices"]["all"]["problems"]["script_errors"]["rate"] == 1.0


def test_equal_pages_go_busiest_first_then_by_path() -> None:
    got = attention.rank([row("/b", visits=50), row("/c", visits=80), row("/a", visits=50)])
    assert [p["path"] for p in got["pages"]] == ["/c", "/a", "/b"]


def test_clarity_devices_are_ours_and_email_is_left_out() -> None:
    got = attention.rank(
        [
            row("/a", "all", visits=100),
            row("/a", "Mobile", visits=70, quick=10),
            row("/a", "PC", visits=25),
            row("/a", "Tablet", visits=5),
            row("/a", "Email", visits=999),
        ]
    )
    devices = got["pages"][0]["devices"]
    assert {d: devices[d]["visits"] for d in attention.DEVICES} == {
        "all": 100,
        "mobile": 70,
        "desktop": 25,
        "tablet": 5,
    }
    assert devices["mobile"]["problems"]["quick_backs"]["rate"] == 0.1


def test_a_device_split_does_not_rank_a_page_without_its_all_row() -> None:
    """The minimum is on the whole-page row: a page only in device rows is counted, not ranked."""
    got = attention.rank([row("/a", "Mobile", visits=500)])
    assert got["pages"] == []
    assert got["too_few"] == 1


def test_only_the_first_50_are_listed_and_the_rest_are_counted() -> None:
    got = attention.rank([row(f"/p{n:02d}", visits=100 + n) for n in range(53)])
    assert len(got["pages"]) == 50
    assert got["more"] == 3
    assert got["pages"][0]["path"] == "/p52"


# ----------------------------------------------------------------------------- stored rows
def stored_shape(r: dict[str, Any]) -> dict[str, Any]:
    """A row as PostgREST gives it for SELECT: each Clarity block under its own name."""
    return {**{k: v for k, v in r.items() if k != "metrics"}, **r["metrics"]}


def client(db: FakeDb) -> SupabaseClient:
    return SupabaseClient(CFG, httpx.MockTransport(db))


def test_the_read_keeps_the_seven_days_before_today_only() -> None:
    db = FakeDb()
    db.tables["cro_behaviour_daily"] = [
        stored_shape(row(day=TODAY - timedelta(days=n), path=f"/d{n}")) for n in range(0, 9)
    ]
    got = attention.stored("store-1", TODAY, client(db))
    assert sorted(r["page_path"] for r in got) == [f"/d{n}" for n in range(1, 8)]
    assert got[0]["metrics"]["Traffic"] == {"totalSessionCount": 100}


def test_the_read_asks_for_clarity_whole_page_rows_after_the_first_day() -> None:
    seen: list[httpx.Request] = []
    db = FakeDb()

    def spy(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return db(request)

    attention.stored("store-1", TODAY, SupabaseClient(CFG, httpx.MockTransport(spy)))
    params = dict(seen[0].url.params)
    assert params["source"] == "eq.clarity"
    assert params["channel"] == "eq.all"
    assert params["store_id"] == "eq.store-1"
    assert params["window_end"] == "gt.2026-12-04"
    assert params["order"] == "window_start.desc,page_url.asc,device.asc"  # unique, newest first
    assert "Traffic:metrics->Traffic" in params["select"]


def test_the_read_pages_through_a_full_thousand() -> None:
    asked: list[str] = []
    full = [stored_shape(row(path=f"/p{n}")) for n in range(1000)]

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.headers.get("range", request.url.params.get("offset", "")))
        rows = full if len(asked) == 1 else full[:5]
        return httpx.Response(200, json=rows, headers={"content-range": f"*/{len(rows)}"})

    got = attention.stored("s", TODAY, SupabaseClient(CFG, httpx.MockTransport(answer)))
    assert len(asked) == 2
    assert len(got) == 1005


# ----------------------------------------------------------------------------- links
@pytest.mark.parametrize(
    ("raw", "links"),
    [
        ("abc123xyz9", True),
        ("  ABC123XYZ9 ", True),
        ("", False),
        ("abc", False),
        ("abc/../evil", False),
        ("https://clarity.microsoft.com/projects/view/abc123", False),
    ],
)
def test_the_links_need_a_clarity_project_id(
    monkeypatch: pytest.MonkeyPatch, raw: str, links: bool
) -> None:
    monkeypatch.setenv("RIDHI_CLARITY_PROJECT_ID", raw)
    got = attention.project_links("ridhi")
    if not links:
        assert got is None
        return
    assert got == {
        "heatmaps": "https://clarity.microsoft.com/projects/view/abc123xyz9/heatmaps",
        "recordings": "https://clarity.microsoft.com/projects/view/abc123xyz9/impressions",
    }


def test_each_brand_has_its_own_project(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RIDHI_CLARITY_PROJECT_ID", "ridhi12345")
    assert attention.project_links("cpc") is None
    assert attention.project_links("nobrand") is None


# ----------------------------------------------------------------------------- the tab
@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> FakeDb:
    fake = FakeDb()
    monkeypatch.setattr(attention, "cro_client", lambda: client(fake))
    return fake


def test_the_tab_ranks_the_stored_days_and_names_them(db: FakeDb) -> None:
    db.tables["cro_behaviour_daily"] = [
        stored_shape(row("/a", day=date(2026, 12, 7), quick=10)),
        stored_shape(row("/a", day=date(2026, 12, 10), quick=30)),
    ]
    got = attention.for_tab("ridhi", "RBP", TODAY)
    assert (got["from"], got["to"]) == ("2026-12-07", "2026-12-10")
    assert got["pages"][0]["devices"]["all"]["problems"]["quick_backs"]["rate"] == 0.2
    assert got["home"] == "ridhi.example"
    assert got["clarity"] is None
    assert set(got["notes"]) == {"links"}


def test_with_a_project_id_there_is_no_links_note(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RIDHI_CLARITY_PROJECT_ID", "ridhi12345")
    db.tables["cro_behaviour_daily"] = [stored_shape(row())]
    got = attention.for_tab("ridhi", "RBP", TODAY)
    assert got["clarity"]["heatmaps"].endswith("/ridhi12345/heatmaps")
    assert got["notes"] == {}


def test_no_stored_rows_give_a_note_and_no_pages(db: FakeDb) -> None:
    got = attention.for_tab("ridhi", "RBP", TODAY)
    assert got["pages"] == []
    assert "no stored figures for the last 7 days" in got["notes"]["clarity"]


def test_a_failed_read_gives_a_note_and_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    broken = FakeDb(fail=True)
    monkeypatch.setattr(attention, "cro_client", lambda: client(broken))
    got = attention.for_tab("ridhi", "RBP", TODAY)
    assert got["pages"] == []
    assert got["notes"]["clarity"].startswith("Clarity's stored figures could not be read")


def test_the_old_database_gives_a_note(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(attention, "is_new_db", lambda c: False)
    monkeypatch.setattr(attention, "cro_client", lambda: client(FakeDb()))
    got = attention.for_tab("ridhi", "RBP", TODAY)
    assert got["notes"] == {"clarity": "Page attention needs the new database."}

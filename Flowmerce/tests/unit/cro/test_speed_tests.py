"""CRO Site health's Google reads (cro/speed_tests.py, owner 10 Dec 2026): the lab score bands,
reading Google's PageSpeed and Chrome UX Report answers, which pages get a lab test, what is
stored, what the tab gets back and the notes it shows when something is missing. No network:
Google and Supabase are MockTransports and Shopify's landing-page report is faked.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from tests.unit.cro.test_behaviour import CFG, JUST_AFTER_MIDNIGHT, STORE, FakeDb

from flowmerce.modules.cro import behaviour, clarity, data, scheduler, speed_tests
from flowmerce.modules.shipping.supabase import SupabaseClient

TODAY = JUST_AFTER_MIDNIGHT.date()  # 8 Dec 2026 in New York
SITE = "https://ridhi.example"


@pytest.fixture(autouse=True)
def _speed(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CRO_LAB_TEST_READ", "true")
    monkeypatch.setenv("CRO_CRUX_READ", "true")
    monkeypatch.setenv("CRO_LAB_TEST_PAGES", "2")
    monkeypatch.setenv("GOOGLE_SPEED_API_KEY", "AIza-test")
    monkeypatch.setattr(clarity, "web_address", lambda b: "ridhi.example")
    speed_tests.LAB_TESTS.state.clear()
    speed_tests.VISITOR_REPORT.state.clear()
    data._stores.clear()
    yield
    speed_tests.LAB_TESTS.state.clear()
    speed_tests.VISITOR_REPORT.state.clear()
    data._stores.clear()


# ----------------------------------------------------------------------------- lab score bands
@pytest.mark.parametrize(
    ("score", "rating"),
    [
        (100, "good"),
        (90, "good"),
        (89, "needs_improvement"),
        (50, "needs_improvement"),
        (49, "poor"),
        (0, "poor"),
        (None, None),
    ],
)
def test_lab_scores_on_googles_bands(score: int | None, rating: str | None) -> None:
    assert speed_tests.score_rating(score) == rating


# ----------------------------------------------------------------------------- PageSpeed answers
def audit(score: float | None, savings: dict[str, float] | None = None, **rest: Any) -> dict:
    return {"score": score, "title": rest.get("title", "A fix"), "metricSavings": savings or {}}


def psi(score: float | None = 0.49, refs: list[dict] | None = None, **audits: Any) -> dict:
    perf = {"score": score, "auditRefs": refs or []}
    return {"lighthouseResult": {"categories": {"performance": perf}, "audits": audits}}


@pytest.mark.parametrize(
    ("raw", "shown"), [(0.49, 49), (1, 100), (0, 0), (0.005, 1), (0.999, 100), (0.885, 89)]
)
def test_the_score_is_rounded_as_google_shows_it(raw: float, shown: int) -> None:
    assert speed_tests.lab_result(psi(raw))["score"] == shown


def test_the_lab_timings_are_read_by_our_names() -> None:
    got = speed_tests.lab_result(
        psi(
            **{
                "largest-contentful-paint": {"numericValue": 4126.4},
                "first-contentful-paint": {"numericValue": 1500.6},
                "total-blocking-time": {"numericValue": 1360},
                "cumulative-layout-shift": {"numericValue": 0.16084},
                "speed-index": {"numericValue": 6136.2},
                "server-response-time": {"numericValue": 17.4},
                "interactive": {"numericValue": 9000},  # not one we show
            }
        )
    )
    assert got["metrics"] == {
        "lcp": 4126.0,
        "fcp": 1501.0,
        "tbt": 1360.0,
        "cls": 0.161,
        "si": 6136.0,
        "ttfb": 17.0,
    }


@pytest.mark.parametrize(("ms", "kept"), [(2500.5, 2501.0), (2499.5, 2500.0), (4000.5, 4001.0)])
def test_half_a_millisecond_rounds_up_so_it_stays_over_a_limit(ms: float, kept: float) -> None:
    lab = speed_tests.lab_result(psi(**{"largest-contentful-paint": {"numericValue": ms}}))
    assert lab["metrics"]["lcp"] == kept
    field = speed_tests.field_result(crux(largest_contentful_paint=crux_metric(ms)))
    assert field["metrics"]["lcp"]["p75"] == kept


def test_an_empty_answer_gives_no_score_no_timings_no_fixes() -> None:
    assert speed_tests.lab_result({}) == {"score": None, "metrics": {}, "fixes": [], "error": None}


def test_the_fixes_are_failing_insights_biggest_time_saving_first() -> None:
    refs = [
        {"id": "a", "group": "insights"},
        {"id": "b", "group": "diagnostics"},
        {"id": "passed", "group": "insights"},
        {"id": "no-score", "group": "diagnostics"},
        {"id": "metric", "group": "metrics"},
        {"id": "c", "group": "insights"},
        {"id": "d", "group": "insights"},
    ]
    got = speed_tests.lab_result(
        psi(
            refs=refs,
            a=audit(0.5, {"LCP": 150}),
            b=audit(0, {"TBT": 1350, "CLS": 0.2}),
            passed=audit(0.9, {"LCP": 5000}),  # 0.9 counts as passed
            **{"no-score": audit(None, {"LCP": 9000})},
            metric=audit(0, {"LCP": 9000}),
            c=audit(0.3, {}),
            d=audit(0.2, {"FCP": 100, "LCP": 100}),
        )
    )["fixes"]
    assert [f["id"] for f in got] == ["b", "a", "d"]  # 1350, 150, then 100 (not 100 + 100)
    assert got[0]["savings"] == {"TBT": 1350.0, "CLS": 0.2}


def test_without_time_savings_the_lowest_score_comes_first() -> None:
    refs = [{"id": "x", "group": "insights"}, {"id": "y", "group": "insights"}]
    got = speed_tests.top_fixes(
        {"auditRefs": refs}, {"x": audit(0.6), "y": audit(0.1, {"CLS": 0.3})}
    )
    assert [f["id"] for f in got] == ["y", "x"]  # a layout saving is not a time saving


# ----------------------------------------------------------------------------- visitor report
def crux_metric(p75: Any, *densities: float) -> dict:
    return {"percentiles": {"p75": p75}, "histogram": [{"density": d} for d in densities]}


def crux(**metrics: Any) -> dict:
    period = {
        "firstDate": {"year": 2026, "month": 11, "day": 8},
        "lastDate": {"year": 2026, "month": 12, "day": 5},
    }
    return {"record": {"metrics": metrics, "collectionPeriod": period}}


def test_no_visitor_report_is_no_data() -> None:
    assert speed_tests.field_result(None) == {"status": "no_data", "period": None, "metrics": {}}


def test_the_visitor_report_gives_p75_rating_and_shares_per_measure() -> None:
    got = speed_tests.field_result(
        crux(
            largest_contentful_paint=crux_metric(2500, 0.8, 0.15, 0.05),
            interaction_to_next_paint=crux_metric(218, 0.7, 0.2, 0.1),
            cumulative_layout_shift=crux_metric("0.10", 0.9, 0.05, 0.05),
            experimental_time_to_first_byte=crux_metric(1801),
        )
    )
    assert got["status"] == "ok" and got["period"] == {"from": "2026-11-08", "to": "2026-12-05"}
    m = got["metrics"]
    assert m["lcp"] == {"p75": 2500.0, "rating": "good", "good_share": 80.0, "poor_share": 5.0}
    assert m["inp"]["rating"] == "needs_improvement" and m["inp"]["poor_share"] == 10.0
    assert m["cls"]["p75"] == 0.1 and m["cls"]["rating"] == "good"  # CLS comes as a string
    assert m["ttfb"] == {"p75": 1801.0, "rating": "poor", "good_share": None, "poor_share": None}
    assert "fcp" not in m


# ----------------------------------------------------------------------------- pages to test
def test_the_homepage_comes_first_then_the_busiest_pages_each_once() -> None:
    rows = [
        {"landing_page_path": "/collections/towels"},
        {"landing_page_path": "/"},
        {"landing_page_path": "/Collections/Towels/?variant=1"},
        {"landing_page_path": None},
        {"landing_page_path": "https://other.example/x"},
        {"landing_page_path": "/products/runner"},
        {"landing_page_path": "/pages/about"},
    ]
    assert speed_tests.pages_to_test(rows, 2) == ["/", "/collections/towels", "/products/runner"]
    assert speed_tests.pages_to_test([], 10) == ["/"]


@pytest.mark.parametrize(
    ("today", "window"),
    [
        (date(2026, 12, 10), "SINCE 2026-12-03 UNTIL 2026-12-09"),
        (date(2026, 12, 1), "SINCE 2026-11-24 UNTIL 2026-11-30"),
        (date(2027, 1, 1), "SINCE 2026-12-25 UNTIL 2026-12-31"),
    ],
)
def test_the_busiest_pages_are_the_last_7_complete_days(today: date, window: str) -> None:
    q = speed_tests.top_pages_query(today)
    assert window in q and "human_or_bot_session = 'Human'" in q and "LIMIT 50" in q


# ----------------------------------------------------------------------------- reading and saving
def google_answering(
    *answers: httpx.Response | Exception,
) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    """A Google that gives `answers` in turn (then a lab answer scoring 0.8)."""
    seen: list[httpx.Request] = []
    queue = list(answers)

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        got = queue.pop(0) if queue else httpx.Response(200, json=psi(0.8))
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


def saved(db: FakeDb) -> list[dict[str, Any]]:
    return [row for _, _, _, rows in db.posted("cro_page_speed") for row in rows]


@pytest.fixture
def top_pages(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    asked: list[str] = []

    def run(store: str, query: str) -> list[dict[str, Any]]:
        asked.append(query)
        return [{"landing_page_path": "/collections/towels"}, {"landing_page_path": "/products/a"}]

    monkeypatch.setattr(speed_tests, "run", run)
    return asked


def test_the_lab_tests_each_page_on_both_devices_and_saves_each(top_pages: list[str]) -> None:
    db = FakeDb()
    transport, seen = google_answering()
    out = speed_tests.read_lab_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out == {"state": "ok", "pages": 3, "ok": 6, "did_not_finish": 0, "failed": 0}
    assert [(r.url.params["url"], r.url.params["strategy"]) for r in seen] == [
        (f"{SITE}/", "mobile"),
        (f"{SITE}/", "desktop"),
        (f"{SITE}/collections/towels", "mobile"),
        (f"{SITE}/collections/towels", "desktop"),
        (f"{SITE}/products/a", "mobile"),
        (f"{SITE}/products/a", "desktop"),
    ]
    rows = saved(db)
    assert (
        len(db.posted("cro_page_speed")) == 6
    )  # one save per test: a crash keeps the earlier ones
    first = rows[0]
    assert first["site"] == SITE and first["source"] == "lab" and first["day"] == "2026-12-08"
    assert first["store_id"] == STORE["id"] and first["workspace_id"] == STORE["workspace_id"]
    assert first["score"] == 80 and first["status"] == "ok" and first["metrics"]["rank"] == 0
    assert [r["metrics"]["rank"] for r in rows] == [0, 0, 1, 1, 2, 2]
    assert "SINCE 2026-12-01 UNTIL 2026-12-07" in top_pages[0]


def test_with_tap_checks_on_the_days_phone_tests_are_kept_once(
    top_pages: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CRO_TAP_CHECKS", "on")
    db = FakeDb()
    transport, _ = google_answering()
    speed_tests.read_lab_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    ((_, _, params, rows),) = db.posted("cro_site_check")  # one save, after the day's tests
    assert params["on_conflict"] == "store_id"
    assert rows[0]["lab"]["pages"] == ["/", "/collections/towels", "/products/a"]  # phones only
    assert rows[0]["lab_day"] == "2026-12-08" and "home" not in rows[0]
    assert all("tools" not in r for r in saved(db))  # the speed rows are as before


def test_with_tap_checks_off_nothing_new_is_saved(
    top_pages: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CRO_TAP_CHECKS", raising=False)

    def never(*args: object) -> None:
        raise AssertionError("the tap summary ran while switched off")

    monkeypatch.setattr(speed_tests.tap_facts, "lab_summary", never)
    db = FakeDb()
    transport, _ = google_answering()
    speed_tests.read_lab_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert db.posted("cro_site_check") == [] and len(saved(db)) == 6


def test_a_lab_answer_the_tap_summary_cannot_read_never_stops_the_days_tests(
    top_pages: list[str], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("CRO_TAP_CHECKS", "on")

    def broken(*args: object) -> None:
        raise ValueError("Invalid IPv6 URL")

    monkeypatch.setattr(speed_tests.tap_facts, "lab_summary", broken)
    db = FakeDb()
    transport, _ = google_answering()
    speed_tests.read_lab_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert len(saved(db)) == 6  # every page and device still tested and saved
    assert db.posted("cro_site_check") == []  # no summary, nothing to save
    assert "could not be summarised" in caplog.text


def test_a_page_google_cannot_finish_is_stored_and_the_next_page_is_tested(
    top_pages: list[str],
) -> None:
    db = FakeDb()
    transport, seen = google_answering(
        httpx.ReadTimeout("slow"),
        httpx.Response(500, json={"error": {"message": "x"}}),
        httpx.Response(500),
        httpx.Response(500),
    )
    out = speed_tests.read_lab_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert (
        out["state"] == "ok"
        and out["did_not_finish"] == 1
        and out["failed"] == 1
        and out["ok"] == 4
    )
    assert len(seen) == 1 + 3 + 4  # the time-out is not asked again; the 500s are, twice
    rows = saved(db)
    assert rows[0]["status"] == "did_not_finish" and rows[0]["score"] is None
    assert "ridhi / (mobile)" in rows[0]["message"]
    assert rows[1]["status"] == "failed" and "500" in rows[1]["message"]


def test_an_answer_without_a_score_is_a_failed_test_with_googles_reason(
    top_pages: list[str],
) -> None:
    db = FakeDb()
    broken = {
        "lighthouseResult": {
            "runtimeError": {"code": "NO_FCP", "message": "The page did not paint"},
            "categories": {"performance": {"score": None}},
        }
    }
    transport, _ = google_answering(httpx.Response(200, json=broken))
    out = speed_tests.read_lab_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out["failed"] == 1 and out["ok"] == 5
    first = saved(db)[0]
    assert first["status"] == "failed" and "The page did not paint" in first["message"]
    assert "ridhi / (mobile)" in first["message"] and "error" not in first


def test_a_refused_key_stops_the_days_tests_and_waits_for_the_next_day(
    top_pages: list[str],
) -> None:
    db = FakeDb()
    transport, seen = google_answering(httpx.Response(200, json=psi(0.8)), httpx.Response(403))
    out = speed_tests.read_lab_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out["state"] == "failed" and "PageSpeed answered 403" in out["error"]
    assert len(seen) == 2 and len(saved(db)) == 1  # the test before stays saved
    state = speed_tests.LAB_TESTS.state["RBP"]
    assert behaviour.daily_read_due(state, JUST_AFTER_MIDNIGHT + timedelta(hours=23)) is False
    assert behaviour.daily_read_due(state, JUST_AFTER_MIDNIGHT + timedelta(hours=24)) is True


def test_the_lab_runs_once_a_day_and_old_rows_are_removed(top_pages: list[str]) -> None:
    db = FakeDb()
    transport, seen = google_answering()
    conn = connections(db, transport)
    speed_tests.read_lab_if_due("RBP", JUST_AFTER_MIDNIGHT, conn)
    again = speed_tests.read_lab_if_due("RBP", JUST_AFTER_MIDNIGHT + timedelta(hours=5), conn)
    assert again == {"state": "not_due"} and len(seen) == 6
    deletes = [p for m, t, p, _ in db.writes if m == "DELETE" and t == "cro_page_speed"]
    assert deletes == [
        {"store_id": f"eq.{STORE['id']}", "day": "lt.2025-11-03", "select": "day"}
    ]  # 400 days before 8 Dec 2026


@pytest.mark.parametrize("switch", ["CRO_LAB_TEST_READ", "GOOGLE_SPEED_API_KEY"])
def test_switched_off_or_without_a_key_asks_nobody(
    monkeypatch: pytest.MonkeyPatch, top_pages: list[str], switch: str
) -> None:
    monkeypatch.delenv(switch)
    transport, seen = google_answering()
    out = speed_tests.read_lab_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(FakeDb(), transport))
    assert out["state"] in ("off", "not_configured") and seen == [] and top_pages == []


def test_the_visitor_report_is_saved_under_the_last_day_it_covers() -> None:
    db = FakeDb()
    transport, seen = google_answering(
        httpx.Response(200, json=crux(largest_contentful_paint=crux_metric(1321, 0.9, 0.06, 0.04))),
        httpx.Response(404, json={"error": {"message": "chrome ux report data not found"}}),
    )
    out = speed_tests.read_field_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out == {"state": "ok", "devices": {"mobile": "ok", "desktop": "no_data"}}
    assert [json.loads(r.content)["formFactor"] for r in seen] == ["PHONE", "DESKTOP"]
    phone, desktop = saved(db)
    assert phone["source"] == "field" and phone["page_path"] == "" and phone["day"] == "2026-12-05"
    assert phone["metrics"]["lcp"]["p75"] == 1321.0
    assert phone["metrics"]["period"] == {"from": "2026-11-08", "to": "2026-12-05"}
    assert desktop["status"] == "no_data" and desktop["day"] == "2026-12-08"


# ----------------------------------------------------------------------------- the tab's view
def lab_row(path: str, device: str, day: str, score: int | None, rank: int, **rest: Any) -> dict:
    return {
        "source": "lab",
        "day": day,
        "page_path": path,
        "device": device,
        "status": rest.get("status", "ok"),
        "score": score,
        "metrics": {"rank": rank, "lcp": 2600.0, "cls": 0.1, "tbt": 300.0},
        "fixes": [],
        "message": None,
    }


def test_the_tab_gets_the_newest_test_day_only_busiest_page_first() -> None:
    rows = [  # newest first, as stored() reads them
        lab_row("/b", "mobile", "2026-12-08", 40, 1),
        lab_row("/", "mobile", "2026-12-08", 91, 0),
        lab_row("/", "desktop", "2026-12-08", 99, 0),
        lab_row("/", "mobile", "2026-12-07", 20, 0),
        lab_row("/old", "mobile", "2026-11-30", 10, 0),  # no longer busiest: must not look current
        {
            "source": "field",
            "day": "2026-12-05",
            "page_path": "",
            "device": "mobile",
            "status": "ok",
            "score": None,
            "metrics": {"lcp": {"p75": 1321.0}},
            "fixes": [],
            "message": None,
        },
    ]
    view = speed_tests.shape_stored(rows)
    lab = view["lab"]
    assert lab["tested_on"] == "2026-12-08" and [p["path"] for p in lab["pages"]] == ["/", "/b"]
    home = lab["pages"][0]["devices"]
    assert home["mobile"]["score"] == 91 and home["mobile"]["rating"] == "good"
    assert home["desktop"]["score"] == 99 and len(lab["pages"]) == 2
    assert home["mobile"]["ratings"] == {"lcp": "needs_improvement", "cls": "good"}  # no TBT limit
    assert "rank" not in home["mobile"]["metrics"]
    assert view["field"] == {
        "mobile": {"day": "2026-12-05", "status": "ok", "lcp": {"p75": 1321.0}}
    }


def test_the_visitor_report_read_last_wins_whatever_its_day() -> None:
    def field(day: str, status: str, read_at: str) -> dict[str, Any]:
        return {
            "source": "field",
            "day": day,
            "page_path": "",
            "device": "mobile",
            "status": status,
            "score": None,
            "metrics": {},
            "fixes": [],
            "message": None,
            "read_at": read_at,
        }

    rows = [  # newest day first, as stored() reads them
        field("2026-12-10", "no_data", "2026-12-10T05:00:00+00:00"),
        field("2026-12-08", "ok", "2026-12-11T05:00:00+00:00"),  # read a day later
    ]
    assert speed_tests.shape_stored(rows)["field"]["mobile"]["status"] == "ok"


def test_nothing_stored_gives_nothing() -> None:
    assert speed_tests.shape_stored([]) == {"lab": None, "field": None}


@pytest.mark.parametrize(
    ("lab_on", "field_on", "key", "lab_note", "field_note"),
    [
        (False, False, True, "switched off (CRO_LAB_TEST_READ", "switched off (CRO_CRUX_READ"),
        (True, True, False, "need GOOGLE_SPEED_API_KEY", "need GOOGLE_SPEED_API_KEY"),
        (True, True, True, "nothing stored from the last 10 days", "nothing stored"),
    ],
)
def test_the_tab_says_why_a_part_is_missing(
    lab_on: bool, field_on: bool, key: bool, lab_note: str, field_note: str
) -> None:
    got = speed_tests.notes({"lab": None, "field": None}, lab_on, field_on, key)
    assert lab_note in got["lab"] and field_note in got["field"]


def test_a_part_that_is_shown_has_no_note() -> None:
    assert (
        speed_tests.notes({"lab": {"pages": []}, "field": {"mobile": {}}}, False, False, False)
        == {}
    )


def test_the_tab_reads_the_stored_rows_of_the_last_10_days_in_one_request() -> None:
    db = FakeDb()
    db.tables["cro_page_speed"] = [lab_row("/", "mobile", "2026-12-08", 91, 0)]
    asked: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return db(request)

    c = SupabaseClient(CFG, httpx.MockTransport(handle))
    view = speed_tests.stored("RBP", TODAY, c)
    reads = [r for r in asked if r.url.path.endswith("cro_page_speed")]
    assert len(reads) == 1 and reads[0].url.params["day"] == "gte.2026-11-28"
    assert reads[0].url.params["store_id"] == f"eq.{STORE['id']}"
    assert view["lab"]["pages"][0]["path"] == "/"


def test_a_missing_table_tells_which_sql_file_to_run(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("cro_page_speed"):
            return httpx.Response(404, json={"code": "PGRST205", "message": "no table"})
        return FakeDb()(request)

    monkeypatch.setattr(
        speed_tests, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(missing))
    )
    got = speed_tests.for_tab("RBP", TODAY)
    assert got["speed"] == {"lab": None, "field": None}
    assert got["speed_notes"] == {
        "google": "Google's lab tests and visitor report could not be read: run "
        "new-database-sql/cro_page_speed.sql in Supabase."
    }


# ----------------------------------------------------------------------------- the lab thread
def test_the_lab_thread_starts_only_when_switched_on(monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[str] = []

    class Thread:
        def __init__(self, target: Any, name: str, daemon: bool) -> None:
            self.name = name

        def start(self) -> None:
            started.append(self.name)

        def is_alive(self) -> bool:
            return bool(started)

    monkeypatch.setattr(scheduler.threading, "Thread", Thread)
    monkeypatch.setattr(scheduler, "_lab_thread", None)
    monkeypatch.delenv("CRO_LAB_TEST_READ")
    assert scheduler._start_lab_tests() is False and started == []
    monkeypatch.setenv("CRO_LAB_TEST_READ", "true")
    assert scheduler._start_lab_tests() is True and started == ["cro-lab-tests"]
    assert scheduler._start_lab_tests() is False and started == ["cro-lab-tests"]  # one thread


def test_a_crash_never_ends_the_lab_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    waits = iter(
        [False, False, True]
    )  # start, after the first crash (go on), after the second (stop)
    monkeypatch.setattr(scheduler._stop, "wait", lambda s: next(waits))
    rounds: list[int] = []

    def crash() -> dict[str, Any]:
        rounds.append(1)
        raise RuntimeError("database gone")

    monkeypatch.setattr(scheduler, "lab_round", crash)
    scheduler._lab_loop()  # returns on stop instead of raising
    assert rounds == [1, 1]  # the round after a crash still ran


def test_the_lab_round_tests_each_store_in_its_own_time(monkeypatch: pytest.MonkeyPatch) -> None:
    from zoneinfo import ZoneInfo

    from flowmerce.modules.cro import service

    zones = {"RBP": "America/New_York", "CPC": "America/Los_Angeles"}
    monkeypatch.setattr(service, "store_timezone", lambda store: ZoneInfo(zones[store]))
    asked: list[tuple[str, str]] = []
    monkeypatch.setattr(
        speed_tests,
        "read_lab_if_due",
        lambda store, now: asked.append((store, str(now.tzinfo))) or {"state": "ok"},
    )
    assert scheduler.lab_round() == {"RBP": {"state": "ok"}, "CPC": {"state": "ok"}}
    assert sorted(asked) == sorted(zones.items())

"""The daily Search Console read for every page (cro/search_pages.py, owner 8 Dec 2026): how its
rows become one stored row per Pacific day and page, which days a read asks for (the first read
goes back 400 days, later ones re-read the last 3 stored days), that it never breaks the CRO round,
and how Drop points reads the stored figures back. No network: Search Console and Supabase are
MockTransports, and Google sign-in is faked.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from tests.unit.cro.test_behaviour import CFG, JUST_AFTER_MIDNIGHT, STORE, FakeDb

from flowmerce.modules.cro import behaviour, data, search_pages, service
from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.integrations import google
from flowmerce.modules.shipping.supabase import SupabaseClient

RIDHI = config.brands["ridhi"]
# JUST_AFTER_MIDNIGHT is 00:10 on 8 Dec in New York: still 7 Dec in Search Console's Pacific time.
PACIFIC_TODAY = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def _gsc(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CRO_GSC_PAGE_READ", "true")
    monkeypatch.setattr(google, "_token", lambda scope: "google-token")
    monkeypatch.setattr(google, "gsc_configured", lambda b: True)
    search_pages.SEARCH_PAGES.state.clear()
    data._stores.clear()
    yield
    search_pages.SEARCH_PAGES.state.clear()
    data._stores.clear()


def gsc_row(day: str, url: str, clicks: int = 0, impressions: int = 1) -> dict[str, Any]:
    return {"keys": [day, url], "clicks": clicks, "impressions": impressions}


def answer(*rows: dict[str, Any]) -> httpx.Response:
    return httpx.Response(200, json={"rows": list(rows)} if rows else {})


def gsc_answering(
    *answers: httpx.Response,
) -> tuple[httpx.MockTransport, list[dict[str, Any]]]:
    """A Search Console that gives `answers` in turn (then empty ones); request bodies are kept."""
    seen: list[dict[str, Any]] = []
    queue = list(answers)

    def handle(request: httpx.Request) -> httpx.Response:
        assert "searchAnalytics/query" in request.url.path
        seen.append(json.loads(request.content))
        return queue.pop(0) if queue else answer()

    return httpx.MockTransport(handle), seen


def connections(db: FakeDb, transport: httpx.MockTransport) -> behaviour.Connections:
    return behaviour.Connections(
        SupabaseClient(CFG, httpx.MockTransport(db)),
        google_transport=transport,
        sleep=lambda s: None,
    )


def read(db: FakeDb, transport: httpx.MockTransport, now: Any = JUST_AFTER_MIDNIGHT) -> Any:
    return search_pages.read_if_due("RBP", now, connections(db, transport))


def stored(db: FakeDb) -> list[dict[str, Any]]:
    return [row for _, _, _, rows in db.posted("cro_behaviour_daily") for row in rows]


def with_newest(day_start_utc: str) -> FakeDb:
    db = FakeDb()
    db.tables["cro_behaviour_daily"] = [{"window_start": day_start_utc}]
    return db


# ------------------------------------------------------------------ Search Console rows -> rows
def test_a_pages_spellings_are_added_up_into_one_row_on_the_store_address() -> None:
    rows = search_pages.search_rows(
        [
            gsc_row("2026-12-05", "https://www.ridhiblockprint.com/products/Runner-A/", 2, 40),
            gsc_row("2026-12-05", "http://ridhiblockprint.com/products/runner-a?variant=9", 1, 10),
        ],
        RIDHI,
    )
    assert len(rows) == 1
    assert rows[0]["page_path"] == "/products/runner-a"
    assert rows[0]["page_url"] == "https://ridhiblockprint.com/products/runner-a"
    assert rows[0]["metrics"] == {"Search": {"clicks": 3, "impressions": 50}}
    assert (rows[0]["device"], rows[0]["channel"]) == ("all", "all")


def test_every_day_is_its_own_row() -> None:
    rows = search_pages.search_rows(
        [
            gsc_row("2026-12-05", "https://ridhiblockprint.com/"),
            gsc_row("2026-12-06", "https://ridhiblockprint.com/"),
        ],
        RIDHI,
    )
    assert sorted(r["window_start"][:10] for r in rows) == ["2026-12-05", "2026-12-06"]


def test_every_page_is_kept_however_few_its_showings() -> None:
    rows = search_pages.search_rows(
        [gsc_row("2026-12-05", "https://ridhiblockprint.com/pages/faq", 0, 1)], RIDHI
    )
    assert [r["metrics"]["Search"] for r in rows] == [{"clicks": 0, "impressions": 1}]


def test_the_day_is_the_pacific_day_stored_in_utc() -> None:
    (row,) = search_pages.search_rows(
        [gsc_row("2026-12-05", "https://ridhiblockprint.com/")], RIDHI
    )
    assert row["window_start"] == "2026-12-05T08:00:00+00:00"
    assert row["window_end"] == "2026-12-06T08:00:00+00:00"


def test_the_day_the_clocks_go_forward_is_23_hours_long() -> None:
    (row,) = search_pages.search_rows(
        [gsc_row("2026-03-08", "https://ridhiblockprint.com/")], RIDHI
    )
    assert row["window_start"] == "2026-03-08T08:00:00+00:00"
    assert row["window_end"] == "2026-03-09T07:00:00+00:00"


@pytest.mark.parametrize(
    "url",
    [
        "/products/a",
        "",
        "https://ridhiblockprint.com/" + "a" * 2000,
        "https://shop.ridhiblockprint.com/products/a",  # another subdomain of the same domain
        "https://example.com/products/a",
    ],
)
def test_rows_that_are_not_a_page_of_the_store_are_left_out(url: str) -> None:
    assert search_pages.search_rows([gsc_row("2026-12-05", url)], RIDHI) == []


@pytest.mark.parametrize(
    "url",
    [
        "https://www.ridhiblockprint.com/products/a",
        "https://RidhiBlockPrint.com/products/a",
        "https://guz0he-21.myshopify.com/products/a",
    ],
)
def test_the_stores_own_hosts_are_kept(url: str) -> None:
    rows = search_pages.search_rows([gsc_row("2026-12-05", url)], RIDHI)
    assert [r["page_path"] for r in rows] == ["/products/a"]


def test_no_rows_give_nothing() -> None:
    assert search_pages.search_rows([], RIDHI) == []


# ------------------------------------------------------------------ which days a read asks for
def test_the_first_read_goes_back_400_days() -> None:
    first = search_pages.first_day(None, PACIFIC_TODAY)
    assert (PACIFIC_TODAY - first).days == behaviour.KEEP_DAYS - 1


def test_later_reads_read_the_last_3_stored_days_again() -> None:
    assert search_pages.first_day(date(2026, 12, 4), PACIFIC_TODAY) == date(2026, 12, 2)


def test_a_read_after_a_long_stop_never_goes_back_further_than_400_days() -> None:
    first = search_pages.first_day(date(2025, 1, 1), PACIFIC_TODAY)
    assert first == search_pages.first_day(None, PACIFIC_TODAY)


def test_400_days_are_read_in_pieces_of_at_most_31_days_end_to_end() -> None:
    days = (date(2025, 11, 3), date(2026, 12, 6))
    pieces = search_pages.spans(days)
    assert pieces[0][0] == days[0] and pieces[-1][1] == days[1]
    assert all((b - a).days < search_pages.SPAN_DAYS for a, b in pieces)
    gaps = [nxt[0] - prev[1] for prev, nxt in zip(pieces, pieces[1:], strict=False)]
    assert set(gaps) == {timedelta(days=1)}
    assert len(pieces) == 13


def test_one_day_is_one_piece_and_no_days_no_piece() -> None:
    day = date(2026, 12, 6)
    assert search_pages.spans((day, day)) == [(day, day)]
    assert search_pages.spans((day, day - timedelta(days=1))) == []


# ------------------------------------------------------------------ the read
def test_the_first_read_asks_400_days_of_final_figures_and_stores_them() -> None:
    db = FakeDb()
    transport, seen = gsc_answering(
        answer(gsc_row("2025-11-03", "https://ridhiblockprint.com/collections/runners", 4, 90))
    )
    out = read(db, transport)
    assert out["state"] == "ok" and out["rows"] == 1
    assert (seen[0]["startDate"], seen[-1]["endDate"]) == ("2025-11-03", "2026-12-06")
    assert len(seen) == 13
    assert {(b["dataState"], tuple(b["dimensions"]), b["type"]) for b in seen} == {
        ("final", ("date", "page"), "web")
    }
    assert [(r["source"], r["page_path"]) for r in stored(db)] == [("gsc", "/collections/runners")]
    assert {p["on_conflict"] for _, _, p, _ in db.posted("cro_behaviour_daily")} == {
        behaviour.CONFLICT
    }


def test_a_later_read_starts_3_days_before_the_newest_stored_day() -> None:
    transport, seen = gsc_answering()
    read(with_newest("2026-12-04T08:00:00+00:00"), transport)
    assert [(b["startDate"], b["endDate"]) for b in seen] == [("2026-12-02", "2026-12-06")]


def test_the_day_counts_as_done_and_is_not_read_again_that_day() -> None:
    db = with_newest("2026-12-04T08:00:00+00:00")
    read(db, gsc_answering()[0])
    again, seen = gsc_answering()
    later = JUST_AFTER_MIDNIGHT + timedelta(hours=3)
    assert read(db, again, later) == {"state": "not_due"} and seen == []


def test_the_report_pages_through_every_row(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search_pages, "REPORT_ROWS", 2)
    full = answer(
        gsc_row("2026-12-05", "https://ridhiblockprint.com/a"),
        gsc_row("2026-12-05", "https://ridhiblockprint.com/b"),
    )
    transport, seen = gsc_answering(
        full, answer(gsc_row("2026-12-05", "https://ridhiblockprint.com/c"))
    )
    db = with_newest("2026-12-04T08:00:00+00:00")
    out = read(db, transport)
    assert [b["startRow"] for b in seen] == [0, 2]
    assert out["rows"] == 3


def test_rows_are_saved_a_thousand_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search_pages, "SAVE_ROWS", 2)
    pages = [gsc_row("2026-12-05", f"https://ridhiblockprint.com/p{n}") for n in range(5)]
    db = with_newest("2026-12-04T08:00:00+00:00")
    read(db, gsc_answering(answer(*pages))[0])
    assert [len(rows) for _, _, _, rows in db.posted("cro_behaviour_daily")] == [2, 2, 1]


def test_pieces_saved_before_a_failure_stay_saved() -> None:
    db = with_newest("2026-10-28T07:00:00+00:00")  # 28 Oct: two pieces to read
    transport, seen = gsc_answering(
        answer(gsc_row("2026-10-26", "https://ridhiblockprint.com/a")), httpx.Response(403)
    )
    out = read(db, transport)
    assert out["state"] == "failed" and len(seen) == 2
    assert [r["page_path"] for r in stored(db)] == ["/a"]


def test_old_search_rows_are_removed_after_a_read() -> None:
    db = with_newest("2026-12-04T08:00:00+00:00")
    read(db, gsc_answering()[0])
    deletes = [p for m, t, p, _ in db.writes if m == "DELETE" and t == "cro_behaviour_daily"]
    assert [p["source"] for p in deletes] == ["eq.gsc"]
    cut_off = JUST_AFTER_MIDNIGHT - timedelta(days=behaviour.KEEP_DAYS)  # the read's own time
    assert deletes[0]["window_end"] == f"lt.{cut_off.isoformat()}"


def test_switched_off_asks_nobody(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CRO_GSC_PAGE_READ")
    transport, seen = gsc_answering()
    assert read(FakeDb(), transport) == {"state": "off"} and seen == []


def test_not_set_up_asks_nobody(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(google, "gsc_configured", lambda b: False)
    transport, seen = gsc_answering()
    assert read(FakeDb(), transport) == {"state": "not_configured"} and seen == []


def test_a_refused_search_console_waits_until_the_stores_next_day() -> None:
    out = read(FakeDb(), gsc_answering(httpx.Response(403))[0])
    assert out["state"] == "failed" and "Search Console answered 403" in out["error"]
    late = JUST_AFTER_MIDNIGHT + timedelta(hours=23)
    assert behaviour.daily_read_due(search_pages.SEARCH_PAGES.state["RBP"], late) is False
    assert (
        behaviour.daily_read_due(search_pages.SEARCH_PAGES.state["RBP"], late + timedelta(hours=1))
        is True
    )


def test_a_server_error_is_asked_3_times_then_waits_an_hour() -> None:
    transport, seen = gsc_answering(*[httpx.Response(500)] * 3)
    assert read(FakeDb(), transport)["state"] == "failed" and len(seen) == 3
    state = search_pages.SEARCH_PAGES.state["RBP"]
    assert behaviour.daily_read_due(state, JUST_AFTER_MIDNIGHT + timedelta(minutes=59)) is False
    assert behaviour.daily_read_due(state, JUST_AFTER_MIDNIGHT + timedelta(hours=1)) is True


def test_a_database_failure_never_breaks_the_round() -> None:
    out = read(FakeDb(fail=True), gsc_answering()[0])
    assert out["state"] == "failed" and "done" not in search_pages.SEARCH_PAGES.state["RBP"]


# ------------------------------------------------------------------ Drop points reads them back
def rpc_answering(
    body: Any,
) -> tuple[SupabaseClient, list[tuple[str, dict[str, Any]]]]:
    seen: list[tuple[str, dict[str, Any]]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json=[STORE], headers={"content-range": "*/1"})
        seen.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json=body)

    return SupabaseClient(CFG, httpx.MockTransport(handle)), seen


def test_drop_points_reads_each_period_in_one_request_by_pacific_day() -> None:
    c, seen = rpc_answering({"/products/a": [3, 120], "/": [0, 9]})
    got = search_pages.stored_by_page("RBP", (date(2026, 12, 1), date(2026, 12, 7)), c)
    assert got == {
        "/products/a": {"clicks": 3, "impressions": 120},
        "/": {"clicks": 0, "impressions": 9},
    }
    ((path, args),) = seen
    assert path.endswith("/rpc/cro_search_by_page")
    assert args == {
        "p_store": STORE["id"],
        "p_from": "2026-12-01T08:00:00+00:00",
        "p_to": "2026-12-08T08:00:00+00:00",
    }


def test_no_stored_search_figures_give_no_pages() -> None:
    c, _ = rpc_answering({})
    assert search_pages.stored_by_page("RBP", (date(2026, 12, 1), date(2026, 12, 7)), c) == {}


def test_switched_on_drop_points_uses_every_page(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        search_pages, "stored_by_page", lambda store, days: {"/collections/x": {"store": store}}
    )
    got = service._search_impressions("ridhi", (date(2026, 12, 1), date(2026, 12, 7)))
    assert got == {"/collections/x": {"store": "RBP"}}


def test_switched_off_drop_points_keeps_the_seo_blog_figures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from flowmerce.modules.seo.services import analytics

    monkeypatch.delenv("CRO_GSC_PAGE_READ")
    monkeypatch.setattr(
        analytics,
        "search_pages",
        lambda brand, frm, to: {"https://x.com/blogs/news/a": {"clicks": 1, "impressions": 7}},
    )
    got = service._search_impressions("ridhi", (date(2026, 12, 1), date(2026, 12, 7)))
    assert got == {"/blogs/news/a": {"clicks": 1, "impressions": 7}}


# ------------------------------------------------------------------ the Google delay note
TODAY = date(2026, 12, 8)
STORED_UP_TO_6_DEC = "2026-12-06T08:00:00+00:00"  # midnight of 6 Dec, Pacific
REACHES_6_DEC = service.GoogleReach(date(2026, 12, 6), known=True)
ESTIMATE = service.GoogleReach(date(2026, 12, 5), known=False)  # 3 days before 8 Dec


def newest_answering(*rows: dict[str, Any]) -> SupabaseClient:
    """A database whose store table holds STORE and whose behaviour table holds `rows`."""

    def handle(request: httpx.Request) -> httpx.Response:
        found = list(rows) if "cro_behaviour_daily" in request.url.path else [STORE]
        return httpx.Response(200, json=found, headers={"content-range": f"*/{len(found)}"})

    return SupabaseClient(CFG, httpx.MockTransport(handle))


def test_the_newest_stored_day_is_read_as_a_pacific_day() -> None:
    c = newest_answering({"window_start": STORED_UP_TO_6_DEC})
    assert search_pages.stored_newest_day("RBP", c) == date(2026, 12, 6)


def test_before_the_first_read_there_is_no_newest_day() -> None:
    assert search_pages.stored_newest_day("RBP", newest_answering()) is None


def test_switched_on_google_reaches_the_newest_stored_day(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search_pages, "stored_newest_day", lambda store: date(2026, 12, 6))
    assert service._search_reaches("RBP", TODAY) == service.GoogleReach(date(2026, 12, 6), True)


def test_with_nothing_stored_google_is_estimated_3_days_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(search_pages, "stored_newest_day", lambda store: None)
    assert service._search_reaches("RBP", TODAY) == ESTIMATE


def test_a_failed_read_falls_back_to_the_estimate(monkeypatch: pytest.MonkeyPatch) -> None:
    def fails(store: str) -> date:
        raise RuntimeError("database down")

    monkeypatch.setattr(search_pages, "stored_newest_day", fails)
    assert service._search_reaches("RBP", TODAY) == ESTIMATE


def test_switched_off_google_is_estimated_without_asking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CRO_GSC_PAGE_READ")

    def must_not_ask(store: str) -> date:
        raise AssertionError("the blog figures never read the stored days")

    monkeypatch.setattr(search_pages, "stored_newest_day", must_not_ask)
    assert service._search_reaches("RBP", TODAY) == ESTIMATE


def late_note(ends: date, reach: Any = REACHES_6_DEC, device: str = "all") -> dict[str, str]:
    return service._search_late((date(2026, 11, 23), ends), reach, device)


def test_a_range_ending_on_the_newest_google_day_has_no_note() -> None:
    assert late_note(date(2026, 12, 6)) == {}


def test_a_range_ending_one_day_later_says_how_far_google_reaches() -> None:
    note = late_note(date(2026, 12, 7))
    assert list(note) == ["search_late"]
    assert "2-3 days late" in note["search_late"] and "6 Dec" in note["search_late"]


def test_yesterday_alone_gets_the_note() -> None:
    assert service._search_late((date(2026, 12, 7), date(2026, 12, 7)), REACHES_6_DEC, "all")


def test_one_device_has_no_google_line_so_no_note() -> None:
    assert late_note(date(2026, 12, 7), device="mobile") == {}


def test_an_estimate_names_no_day_and_says_may() -> None:
    note = late_note(date(2026, 12, 6), reach=ESTIMATE)["search_late"]
    assert "may have none yet" in note and "Dec" not in note


def test_a_range_ending_on_the_estimated_day_has_no_note() -> None:
    assert late_note(date(2026, 12, 5), reach=ESTIMATE) == {}

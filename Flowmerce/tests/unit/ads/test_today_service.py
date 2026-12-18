"""Ads > Today's answer and its marks (owner, 11 Dec 2026; docs/plans/ads-today.md), on the
in-memory fake of the ad data: the switch, one read of the ad rows, a source that fails quietly,
and Done, Dismiss (with a reason), Look again (with a day) and Undo."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

import httpx
import pytest
from tests.fixtures.seo import local_client
from tests.unit.ads.test_action_checks import add_ad
from tests.unit.ads.test_new_database import STORE_ID, FakeDb
from tests.unit.ads.test_sync_service import CSRF, TODAY, FakeData, iso

from flowmerce.modules.ads import data, service, today_service
from flowmerce.modules.ads.service import InputError, NotReadyError
from flowmerce.modules.shipping.supabase import SupabaseError

# Kept before any fixture replaces it: the freeze test needs Diagnosis's own reads.
REAL_DIAGNOSIS = service.diagnosis


@pytest.fixture(autouse=True)
def no_audience_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """Meta's audience figures not read yet (ads_audience.sql run, no daily read): no cards, no
    note. Tests about those cards replace data.audience_rows themselves."""
    monkeypatch.setattr(data, "audience_rows", lambda key, c=None: [])


@pytest.fixture
def on(fake: FakeData, monkeypatch: pytest.MonkeyPatch) -> FakeData:
    """Today's set-up: Diagnosis with nothing to say, and the marks kept with their reason and day
    (the fake keeps the status only)."""
    monkeypatch.setattr(service, "diagnosis", lambda brand, days=7: {"findings": []})
    extras: dict[str, dict[str, Any]] = {}
    saved = fake.set_action_status

    def set_status(brand: str, action: dict[str, Any], status: str, by: str, c: Any = None) -> None:
        saved(brand, action, status, by)
        extras[action["id"]] = {k: action.get(k) for k in ("reason", "look_again")}

    def marks(brand: str, c: Any = None) -> dict[str, dict[str, Any]]:
        return {
            k: {
                "status": s,
                "updated_at": f"{TODAY.isoformat()}T09:00:00+00:00",
                **extras.get(k, {}),
            }
            for k, s in fake.marks.items()
        }

    monkeypatch.setattr(data, "set_action_status", set_status)
    monkeypatch.setattr(data, "action_marks", marks)
    return fake


def ids(answer: dict[str, Any], part: str = "cards") -> list[str]:
    return [c["id"] for c in answer[part]]


def a_starved_test_ad(fake: FakeData) -> str:
    # $40 of its $110 test spend after 5 days: a Fair test card (from 14 days it is stalled).
    add_ad(fake, "a5", "c_abo", 40.0, created_time=launched(days_ago=5))
    return "test:a5"


def launched(days_ago: int) -> str:
    return iso(TODAY - timedelta(days=days_ago)) + "T10:00:00+0000"


# --- the list ------------------------------------------------------------------------------------


def test_a_starved_test_ad_is_on_today_once(on: FakeData) -> None:
    card_id = a_starved_test_ad(on)
    answer = today_service.today("ridhi")
    assert ids(answer).count(card_id) == 1
    assert answer["as_of"] == (TODAY - timedelta(days=1)).isoformat()  # full days only


def test_the_ad_rows_are_read_once_for_the_whole_list(
    on: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    reads: list[str] = []
    windows = data.ad_windows

    def counted(*args: Any, **kwargs: Any) -> Any:
        reads.append("ad_windows")
        return windows(*args, **kwargs)

    monkeypatch.setattr(data, "ad_windows", counted)
    today_service.today("ridhi")
    assert reads == ["ad_windows"]


def test_a_source_that_fails_is_named_and_the_rest_still_shows(
    on: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(brand: str, days: int = 7) -> dict[str, Any]:
        raise SupabaseError("connection_failed", "Supabase did not answer")

    monkeypatch.setattr(service, "diagnosis", broken)
    card_id = a_starved_test_ad(on)
    answer = today_service.today("ridhi")
    assert card_id in ids(answer)
    assert answer["notes"] == [
        "Couldn't check Diagnosis just now (Supabase did not answer); the rest of the list is "
        "complete."
    ]


def test_a_brand_without_google_has_no_google_cards_and_no_warning(
    on: FakeData, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger=today_service.__name__):
        answer = today_service.today("ridhi")
    assert not [c for c in answer["cards"] if c["platform"] == "google"]
    assert answer["notes"] == []
    assert "Ads > Today has no Google search terms" in caplog.text  # a quiet fallback still logs


def test_a_test_ad_stalled_for_weeks_is_on_its_ad_sets_card_not_waiting(on: FakeData) -> None:
    # $40 of its $110 test spend after 40 days, no purchase, and a sale that has ended.
    add_ad(on, "a6", "c_abo", 40.0, primary_text="Up to 75% off")
    add_ad(on, "a7", "c_abo", 40.0, primary_text="Up to 75% off", created_time=launched(5))
    answer = today_service.today("ridhi")
    stalled = [c for c in answer["cards"] if c["group"] == "stalled"]
    assert [(c["id"], c["proposed"]) for c in stalled] == [("stalled:s2", "Turn off 1")]
    assert "test:a6" not in ids(answer) and "offer:a6" not in ids(answer)
    assert "a6" not in [w["id"] for w in answer["waiting"]]
    assert "offer:a7" in ids(answer), "a younger ad keeps its Old sale text card"


def test_the_store_line_is_judged_against_the_brands_break_even(on: FakeData) -> None:
    store = today_service.today("ridhi")["store"]
    assert store["break_even"] == 3.0
    assert store["mer"] is not None
    assert store["state"] == (
        "above" if store["mer"] > 3.0 else "at" if store["mer"] == 3.0 else "below"
    )


# --- marks ---------------------------------------------------------------------------------------


def test_done_takes_the_card_off_the_list_and_undo_brings_it_back(on: FakeData) -> None:
    card_id = a_starved_test_ad(on)
    out = today_service.mark("ridhi", {"id": card_id, "status": "done"}, "owner@example.com")
    assert out["state"] == "done" and on.marks[card_id] == "done"
    answer = today_service.today("ridhi")
    assert card_id not in ids(answer) and card_id in ids(answer, "marked")
    assert answer["history"][0]["status"] == "done"
    today_service.mark("ridhi", {"id": card_id, "status": "open"}, "owner@example.com")
    assert card_id in ids(today_service.today("ridhi"))


def test_until_the_sql_file_is_run_a_mark_names_it_and_saves_nothing(
    on: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    card_id = a_starved_test_ad(on)

    def no_column(*_a: Any, **_k: Any) -> None:
        raise SupabaseError("request_failed", "Could not find the 'reason' column", 400, "PGRST204")

    monkeypatch.setattr(data, "set_action_status", no_column)
    with pytest.raises(NotReadyError, match="ads_today.sql") as e:
        today_service.mark("ridhi", {"id": card_id, "status": "done"}, "x")
    assert e.value.code == "today_sql_missing"
    assert card_id in ids(today_service.today("ridhi"))


def test_any_other_database_failure_on_a_mark_is_passed_on_as_it_is(
    on: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    card_id = a_starved_test_ad(on)

    def down(*_a: Any, **_k: Any) -> None:
        raise SupabaseError("request_failed", "The database did not answer", 503)

    monkeypatch.setattr(data, "set_action_status", down)
    with pytest.raises(SupabaseError, match="did not answer"):
        today_service.mark("ridhi", {"id": card_id, "status": "done"}, "x")


@pytest.mark.parametrize("reason", [None, "", "  ", "no"])
def test_a_dismiss_needs_a_reason(on: FakeData, reason: str | None) -> None:
    card_id = a_starved_test_ad(on)
    with pytest.raises(InputError, match="Say why"):
        today_service.mark("ridhi", {"id": card_id, "status": "dismissed", "reason": reason}, "x")
    assert card_id not in on.marks


def test_a_dismiss_keeps_its_reason(on: FakeData) -> None:
    card_id = a_starved_test_ad(on)
    change = {"id": card_id, "status": "dismissed", "reason": "  Seasonal ad,   keep it  "}
    out = today_service.mark("ridhi", change, "x")
    assert out["reason"] == "Seasonal ad, keep it" and on.marks[card_id] == "skipped"
    assert card_id in ids(today_service.today("ridhi"), "marked")


@pytest.mark.parametrize(("days", "ok"), [(0, False), (1, True), (60, True), (61, False)], ids=str)
def test_look_again_takes_a_day_after_today_and_within_60_days(
    on: FakeData, days: int, ok: bool
) -> None:
    card_id = a_starved_test_ad(on)
    day = (TODAY + timedelta(days=days)).isoformat()
    change = {"id": card_id, "status": "later", "look_again": day}
    if not ok:
        with pytest.raises(InputError):
            today_service.mark("ridhi", change, "x")
        return
    today_service.mark("ridhi", change, "x")
    later = today_service.today("ridhi")["later"]
    assert [(c["id"], c["look_again"]) for c in later] == [(card_id, day)]


def test_look_again_without_a_proper_day_is_refused(on: FakeData) -> None:
    card_id = a_starved_test_ad(on)
    with pytest.raises(InputError, match="YYYY-MM-DD"):
        today_service.mark("ridhi", {"id": card_id, "status": "later", "look_again": "Friday"}, "x")


def test_a_card_no_longer_on_the_list_cannot_be_marked(on: FakeData) -> None:
    with pytest.raises(LookupError):
        today_service.mark("ridhi", {"id": "stop:gone", "status": "done"}, "x")


def test_an_unknown_choice_is_refused(on: FakeData) -> None:
    card_id = a_starved_test_ad(on)
    with pytest.raises(InputError, match="status"):
        today_service.mark("ridhi", {"id": card_id, "status": "skipped"}, "x")


# --- the routes ----------------------------------------------------------------------------------


def test_the_routes_answer_and_explain_a_bad_mark(
    app: Any, on: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RIDHI_META_AD_ACCOUNT_ID", "123")
    monkeypatch.setenv("RIDHI_META_ACCESS_TOKEN", "test-token")
    card_id = a_starved_test_ad(on)
    c = local_client(app)
    r = c.get("/api/ads/today?brand=ridhi")
    assert r.status_code == 200 and card_id in ids(r.json())
    r = c.post(
        "/api/ads/today/mark?brand=ridhi", json={"id": card_id, "status": "dismissed"}, headers=CSRF
    )
    assert r.status_code == 400 and r.json()["code"] == "bad_request"
    r = c.post(
        "/api/ads/today/mark?brand=ridhi", json={"id": card_id, "status": "done"}, headers=CSRF
    )
    assert r.status_code == 200 and r.json()["state"] == "done"


def test_until_the_sql_file_is_run_the_mark_route_names_that_file(
    app: Any, on: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Reviewer, 11 Dec 2026: on the new database the routes replaced the message with advice to run
    # ads_functions.sql, which would not have helped.
    monkeypatch.setenv("SHIPPING_SCHEMA", "flowmerce")
    monkeypatch.setenv("RIDHI_META_AD_ACCOUNT_ID", "123")
    monkeypatch.setenv("RIDHI_META_ACCESS_TOKEN", "test-token")
    card_id = a_starved_test_ad(on)

    def no_column(*_a: Any, **_k: Any) -> None:
        raise SupabaseError("bad_request", "Could not find the 'reason' column", 400, "PGRST204")

    monkeypatch.setattr(data, "set_action_status", no_column)
    r = local_client(app).post(
        "/api/ads/today/mark?brand=ridhi", json={"id": card_id, "status": "done"}, headers=CSRF
    )
    assert r.status_code == 503 and "new-database-sql/ads_today.sql" in r.json()["error"]


# --- several people at once ----------------------------------------------------------------------
SLOW_READS = (
    "account",
    "rules",
    "fx_rate",
    "structure",
    "account_days",
    "store_days",
    "ad_windows",
    "action_status",
    "snapshots",
    "action_history",
)


def _slow(read: Callable[..., Any]) -> Callable[..., Any]:
    def run(*a: Any, **k: Any) -> Any:
        time.sleep(0.05)
        return read(*a, **k)

    return run


@pytest.fixture
def fresh_pools(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Pools of the real sizes for one test, so a freeze cannot spill into other tests. At the end
    queued reads are dropped and running ones finish while the test's fakes are still in place, so
    no read reaches a real database after the test (reviewer, 11 Dec 2026)."""
    reads = ThreadPoolExecutor(max_workers=8, thread_name_prefix="test-ads-read")
    sources = ThreadPoolExecutor(max_workers=6, thread_name_prefix="test-ads-today")
    monkeypatch.setattr(service, "_READS", reads)
    monkeypatch.setattr(today_service, "_SOURCES", sources)
    yield
    reads.shutdown(wait=True, cancel_futures=True)
    sources.shutdown(wait=True, cancel_futures=True)


@pytest.mark.parametrize("people", [3, 4])
def test_several_people_opening_today_at_once_never_freeze_the_ads_pages(
    on: FakeData, monkeypatch: pytest.MonkeyPatch, fresh_pools: None, people: int
) -> None:
    # Reviewer, 11 Dec 2026: when Today's sources shared the read pool with the reads they wait on,
    # three answers at once left every worker waiting and nothing ever finished.
    monkeypatch.setattr(service, "diagnosis", REAL_DIAGNOSIS)
    a_starved_test_ad(on)
    for name in SLOW_READS:
        monkeypatch.setattr(data, name, _slow(getattr(data, name)))
    finished: list[str] = []
    people_waiting = [
        threading.Thread(target=lambda: finished.append(today_service._today("ridhi")["brand"]))
        for _ in range(people)
    ]
    for t in people_waiting:
        t.daemon = True
        t.start()
    deadline = time.monotonic() + 30
    for t in people_waiting:
        t.join(max(0.0, deadline - time.monotonic()))
    assert finished == ["ridhi"] * people


@pytest.fixture
def held_up(monkeypatch: pytest.MonkeyPatch, fresh_pools: None) -> Iterator[threading.Event]:
    """A source made to hang until the test ends; Today waits at most 0.2 s."""
    monkeypatch.setattr(today_service, "SOURCE_WAIT_S", 0.2)
    released = threading.Event()
    yield released
    released.set()


def test_a_slow_diagnosis_leaves_the_rest_of_the_list_with_a_note(
    on: FakeData, monkeypatch: pytest.MonkeyPatch, held_up: threading.Event
) -> None:
    # Reviewer, 11 Dec 2026: a slow quiet source used to blank the whole page.
    def slow(brand: str, days: int = 7) -> dict[str, Any]:
        held_up.wait(5)
        return {"findings": []}

    monkeypatch.setattr(service, "diagnosis", slow)
    card_id = a_starved_test_ad(on)
    answer = today_service._today("ridhi")
    assert card_id in ids(answer)
    assert answer["notes"] == [
        "Couldn't check Diagnosis just now (no answer in 0.2 s); the rest of the list is complete."
    ]


def test_slow_ad_rows_ask_the_person_to_reload_in_a_minute(
    on: FakeData, monkeypatch: pytest.MonkeyPatch, held_up: threading.Event
) -> None:
    # Once released, the stand-in answers with no rows: it never reaches a real database, even
    # after the test's fakes are gone (reviewer, 11 Dec 2026).
    def slow(c: Any) -> Any:
        held_up.wait(5)
        return [], {}, {}

    monkeypatch.setattr(service, "_ads", slow)
    with pytest.raises(NotReadyError, match="reload Today in a minute") as e:
        today_service._today("ridhi")
    assert e.value.code == "slow_database"


# --- the marks in the database -------------------------------------------------------------------
@pytest.fixture
def db() -> Iterator[None]:
    """The new database's fake (test_new_database.FakeDb), with nothing kept between tests."""
    data.forget()
    yield
    data.forget()


class NoTodayColumns(FakeDb):
    """The new database before new-database-sql/ads_today.sql: no reason or look_again column."""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and b"look_again" in request.content:
            self.calls.append(("REFUSED", request.url.path.rsplit("/", 1)[-1], [], None))
            return httpx.Response(400, json={"code": "PGRST204", "message": "no look_again"})
        return super().__call__(request)


TODAY_MARK = {"id": "stop:a1", "title": "CR1", "group": "stop", "reason": None}


def test_the_marks_are_read_with_their_reason_and_day(db: None) -> None:
    row = {
        "action_id": "stop:a1",
        "status": "skipped",
        "reason": None,
        "look_again": "2026-12-14",
        "updated_at": "2026-12-11T09:00:00+00:00",
        "updated_by": "Asha",
    }
    fake = FakeDb({"ads_action_status": [row]})
    marks = data.action_marks("ridhi", fake.client())
    fields = ("status", "reason", "look_again", "updated_at", "updated_by")
    assert marks == {"stop:a1": {k: row[k] for k in fields}}
    params = fake.sent("GET", "ads_action_status")[0][0]
    assert ("select", "*") in params and ("store_id", f"eq.{STORE_ID}") in params


def test_a_snooze_saves_its_day_on_the_mark_and_in_the_history(db: None) -> None:
    fake = FakeDb()
    data.set_action_status(
        "ridhi", {**TODAY_MARK, "look_again": "2026-12-14"}, "skipped", "Asha", fake.client()
    )
    (_, body) = fake.sent("POST", "ads_action_status")[0]
    assert body[0]["look_again"] == "2026-12-14" and body[0]["reason"] is None
    (_, hist) = fake.sent("POST", "ads_action_history")[0]
    assert hist["look_again"] == "2026-12-14" and hist["status"] == "skipped"


def test_a_done_from_actions_or_diagnosis_clears_an_older_snooze(db: None) -> None:
    # Reviewer, 11 Dec 2026: the snooze day stayed, so Today kept the card snoozed after a Done.
    fake = FakeDb()
    data.set_action_status(
        "ridhi", {"id": "stop:a1", "title": "CR1", "group": "stop"}, "done", "Asha", fake.client()
    )
    (_, body) = fake.sent("POST", "ads_action_status")[0]
    assert (
        body[0]["status"] == "done" and body[0]["look_again"] is None and body[0]["reason"] is None
    )


def test_before_the_sql_file_a_done_from_actions_is_saved_as_before(db: None) -> None:
    fake = NoTodayColumns()
    data.set_action_status(
        "ridhi", {"id": "stop:a1", "title": "CR1", "group": "stop"}, "done", "Asha", fake.client()
    )
    (_, body) = fake.sent("POST", "ads_action_status")[0]
    assert body[0]["status"] == "done" and "look_again" not in body[0]
    assert [k for k, *_ in fake.calls if k in ("REFUSED", "POST")] == ["REFUSED", "POST", "POST"]


def test_before_the_sql_file_an_undo_on_today_removes_the_mark_and_writes_its_line(
    db: None,
) -> None:
    # Reviewer, 11 Dec 2026: the history line named the missing columns, so the mark was removed
    # yet the person was told nothing was saved.
    fake = NoTodayColumns()
    undo = {**TODAY_MARK, "look_again": None}
    data.set_action_status("ridhi", undo, "open", "Asha", fake.client())
    assert [k for k, *_ in fake.calls if k != "GET"] == ["DELETE", "POST"]
    (_, line) = fake.sent("POST", "ads_action_history")[0]
    assert line["status"] == "open" and "reason" not in line and "look_again" not in line


def test_a_dismiss_reason_is_kept_in_the_history_line(db: None) -> None:
    fake = FakeDb()
    dismissed = {**TODAY_MARK, "reason": "Seasonal print", "look_again": None}
    data.set_action_status("ridhi", dismissed, "skipped", "Asha", fake.client())
    (_, line) = fake.sent("POST", "ads_action_history")[0]
    assert line["reason"] == "Seasonal print" and "look_again" not in line


def test_before_the_sql_file_a_today_mark_is_refused_and_nothing_is_saved(db: None) -> None:
    fake = NoTodayColumns()
    with pytest.raises(SupabaseError) as e:
        data.set_action_status(
            "ridhi", {**TODAY_MARK, "look_again": "2026-12-14"}, "skipped", "x", fake.client()
        )
    assert e.value.code == "PGRST204"
    assert fake.writes() == [("REFUSED", "ads_action_status")]


def test_the_old_database_keeps_actions_marks_but_refuses_todays(db: None) -> None:
    old = FakeDb(schema="ads")
    with pytest.raises(SupabaseError, match="new database only") as e:
        data.set_action_status(
            "ridhi", {**TODAY_MARK, "look_again": None}, "done", "x", old.client()
        )
    assert e.value.state == "not_configured" and old.writes() == []
    data.set_action_status(
        "ridhi", {"id": "stop:a1", "title": "CR1", "group": "stop"}, "done", "x", old.client()
    )
    assert ("POST", "action_status") in old.writes()


def test_a_weak_tablet_across_the_account_is_on_today(
    on: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = {"window_from": "2026-11-10", "window_to": "2026-12-09"}
    rows = [
        ("CBO | Quilt", "facebook|feed|iphone", 9000.0, 30, 27000.0),
        ("ABO | Rect", "facebook|feed|ipad", 1000.0, 2, 600.0),
    ]
    saved = [
        {
            **window,
            "campaign_id": name,
            "campaign_name": name,
            "split": "placement",
            "segment": seg,
            "spend": spend,
            "impressions": 1000,
            "link_clicks": 10,
            "purchases": buys,
            "purchase_value": value,
        }
        for name, seg, spend, buys, value in rows
    ]
    monkeypatch.setattr(data, "audience_rows", lambda key, c=None: saved)
    answer = today_service.today("ridhi")
    assert "audience:device:tablet" in ids(answer) and answer["notes"] == []


def test_audience_figures_that_cannot_be_read_leave_a_note_and_the_rest_of_the_list(
    on: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    card_id = a_starved_test_ad(on)

    def broken(key: str, c: Any = None) -> list[dict[str, Any]]:
        raise SupabaseError("connection_failed", "Supabase did not answer")

    monkeypatch.setattr(data, "audience_rows", broken)
    answer = today_service.today("ridhi")
    assert card_id in ids(answer)
    assert [n for n in answer["notes"] if "Meta's audience figures" in n] == [
        "Couldn't check Meta's audience figures just now (Supabase did not answer); "
        "the rest of the list is complete."
    ]


def test_before_the_audience_table_exists_today_has_no_audience_cards_and_no_note(
    on: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(key: str, c: Any = None) -> list[dict[str, Any]]:
        raise SupabaseError("schema_missing", "no ads_audience")

    monkeypatch.setattr(data, "audience_rows", missing)
    answer = today_service.today("ridhi")
    assert not [c for c in answer["cards"] if c["group"] == "audience"] and answer["notes"] == []


# --- unread spend is not "Not spending" (tester review, 18 Dec 2026) --------------------------
def with_an_idle_card(monkeypatch: pytest.MonkeyPatch, complete: bool) -> None:
    made = today_service._ad_cards

    def cards(c: Any, rows: Any) -> Any:
        found, young, runs = made(c, rows)
        idle = {**found[0], "id": "idle:x", "group": "idle"} if found else None
        return [*found, *([idle] if idle else [])], young, runs

    line = today_service._store
    monkeypatch.setattr(today_service, "_ad_cards", cards)
    monkeypatch.setattr(today_service, "_store", lambda c: {**line(c), "complete": complete})


def test_while_the_last_days_spend_is_unread_no_not_spending_card_shows(
    on: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    a_starved_test_ad(on)
    with_an_idle_card(monkeypatch, complete=False)
    assert "idle:x" not in ids(today_service.today("ridhi"))


def test_once_the_spend_is_read_a_not_spending_card_shows(
    on: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    a_starved_test_ad(on)
    with_an_idle_card(monkeypatch, complete=True)
    assert "idle:x" in ids(today_service.today("ridhi"))

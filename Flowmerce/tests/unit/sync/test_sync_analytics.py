"""The Shopify analytics job: where it carries on, when it refreshes, how a failing report waits,
and that one table or store failing never stops the rest. Fake database and Shopify; no network."""

from __future__ import annotations

import re
from typing import Any

import pytest

from flowmerce.modules.cro.shopify import AnalyticsError
from flowmerce.modules.sync import analytics
from flowmerce.modules.sync.analytics import (
    ANALYTICS_SECONDS,
    ReportReader,
    run_store,
    waiting_to_retry,
)
from flowmerce.modules.sync.analytics_map import REPORTS, ROW_LIMIT
from flowmerce.modules.sync.job_runs import iso, seconds
from flowmerce.modules.sync.shopify_store import ShopifyReader

NOW = seconds("2026-12-15T06:00:00Z")  # today is 15 Dec; 11 Dec is the last final day
HOUR = 3600.0
TABLES = [r.table for r in REPORTS]
SPAN = re.compile(r"SINCE (\S+) UNTIL (\S+)")


class FakeDatabase:
    """Answers job_start with the given cursor and keeps every call."""

    def __init__(self, cursor: dict[str, Any] | None = None, *, locked: bool = False) -> None:
        self.cursor = cursor or {}
        self.locked = locked
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def rpc(self, fn: str, args: dict[str, Any]) -> Any:
        self.calls.append((fn, args))
        if fn == "job_start":
            if self.locked:
                return {"ok": False, "reason": "locked by another run"}
            return {"ok": True, "job_id": "j1", "run_id": "r1", "cursor": dict(self.cursor)}
        return len(args.get("p_rows") or [])

    def saved(self, table: str) -> list[dict[str, Any]]:
        return [
            row
            for fn, a in self.calls
            if fn == "sq_ingest" and a["p_table"] == table
            for row in a["p_rows"]
        ]

    def finish(self) -> dict[str, Any]:
        found = [a for fn, a in self.calls if fn == "job_finish"]
        assert len(found) == 1
        return found[0]


class FakeShop:
    """Answers every report with one row per day asked (or an error for a dataset); each question
    takes `seconds_each` on the clock."""

    def __init__(
        self,
        clock: list[float],
        *,
        fail: dict[str, Exception] | None = None,
        seconds_each: float = 1.0,
        humans: str | None = "human",
        rows_each: int = 1,
        full: str = "",
    ) -> None:
        self.clock = clock
        self.fail = fail or {}
        self.seconds_each = seconds_each
        self.humans = humans
        self.rows_each = rows_each
        self.full = full  # a question with this word is answered with ROW_LIMIT rows
        self.asked: list[str] = []
        self.currency_asked = 0
        self.calls = 0

    def rows(self, question: str) -> list[dict[str, Any]]:
        self.asked.append(question)
        self.calls += 1
        self.clock[0] += self.seconds_each
        for word, error in self.fail.items():
            if word in question:
                raise error
        span = SPAN.search(question)
        since = span.group(1) if span else ""
        return [
            {
                "day": since,
                "hour": f"{since}T0{i % 10}:00:00Z",
                "sessions": 3,
                "orders": 1,
                "product_id": f"p{i}",
                "discount_code": f"C{i}",
                "payment_method": f"m{i}",
                "search_query": f"s{i}",
                "new_or_returning_customer": "New",
                "landing_page_path": f"/p{i}",
                "device_type": f"d{i}",
            }
            for i in range(ROW_LIMIT if self.full and self.full in question else self.rows_each)
        ]

    def currency(self) -> str:
        self.currency_asked += 1
        return "USD"

    def human_spelling(self, today: str) -> str | None:
        self.asked.append(f"human check {today}")
        return self.humans


def firebase_cursor(
    done: str = "2026-12-10", refreshed: str = "2026-12-14T00:54:49.879Z"
) -> dict[str, Any]:
    """The cursor the Firebase backend left on 14 Dec 2026 (same shape for both stores)."""
    return {
        "human": "human",
        "currency": "USD",
        "tables": {t: {"done": done, "refreshed_at": refreshed} for t in TABLES}
        | {"sq_product_sessions_daily": {}},
    }


def run(db: FakeDatabase, shop: FakeShop, clock: list[float]) -> analytics.AnalyticsResult:
    return run_store(db, shop, "RBP", "test-owner", clock=lambda: clock[0])  # type: ignore[arg-type]


def spans(shop: FakeShop, dataset_word: str) -> list[tuple[str, str]]:
    found = [SPAN.search(q) for q in shop.asked if dataset_word in q]
    return [(m.group(1), m.group(2)) for m in found if m]


# ------------------------------------------------------------------------------ carrying on
def test_it_carries_on_where_firebase_stopped_and_refreshes_the_last_days() -> None:
    clock = [NOW]
    db, shop = FakeDatabase(firebase_cursor()), FakeShop(clock)
    res = run(db, shop, clock)
    assert res.status == "ok"
    assert spans(shop, "GROUP BY day, order_referrer_source") == [
        ("2026-12-11", "2026-12-11"),  # the one day that became final since 10 Dec
        ("2026-12-12", "2026-12-15"),  # the days not final yet
    ]
    cursor = db.finish()["p_cursor"]
    assert cursor["tables"]["sq_sales_daily"]["done"] == "2026-12-11"
    assert cursor["tables"]["sq_sales_daily"]["refreshed_at"].startswith("2026-12-15T06:")
    assert cursor["tables"]["sq_product_sessions_daily"] == {}  # untouched, as Firebase left it
    assert shop.currency_asked == 0  # kept in the cursor


def test_saved_rows_are_marked_final_or_not_by_their_day() -> None:
    clock = [NOW]
    db = FakeDatabase(firebase_cursor())
    run(db, FakeShop(clock), clock)
    assert [(r["day"], r["is_final"]) for r in db.saved("sq_sales_daily")] == [
        ("2026-12-11", True),
        ("2026-12-12", False),
    ]
    assert db.finish()["p_rows_written"] == sum(
        len(a["p_rows"]) for fn, a in db.calls if fn == "sq_ingest"
    )


def test_nothing_is_asked_when_every_table_is_fresh() -> None:
    clock = [NOW]
    db = FakeDatabase(firebase_cursor(done="2026-12-11", refreshed=iso(NOW - 5 * HOUR)))
    shop = FakeShop(clock)
    assert run(db, shop, clock).status == "ok"
    assert shop.asked == [] and db.finish()["p_rows_written"] == 0


def test_the_refresh_comes_back_after_five_and_a_half_hours() -> None:
    clock = [NOW]
    db = FakeDatabase(firebase_cursor(done="2026-12-11", refreshed=iso(NOW - 5.5 * HOUR)))
    shop = FakeShop(clock)
    run(db, shop, clock)
    assert spans(shop, "GROUP BY day, order_referrer_source") == [("2026-12-12", "2026-12-15")]


def test_a_first_run_starts_13_months_back_in_chunks_and_stops_on_time() -> None:
    clock = [NOW]
    db, shop = FakeDatabase({}), FakeShop(clock, seconds_each=10)
    res = run(db, shop, clock)
    assert res.status == "partial"  # out of time, nothing wrong
    asked = spans(shop, "GROUP BY day, order_referrer_source")
    assert asked[0] == ("2025-11-14", "2025-12-14")  # 396 days back, 31-day chunks
    assert asked[1][0] == "2025-12-15"
    assert clock[0] - NOW <= ANALYTICS_SECONDS + 10
    done = db.finish()["p_cursor"]["tables"]["sq_sales_daily"]["done"]
    assert done == asked[-1][1]  # the next run carries on from the last span saved
    assert shop.currency_asked == 1


def test_a_run_that_carries_on_does_not_ask_a_saved_span_again() -> None:
    clock = [NOW]
    cursor = firebase_cursor(done="2026-12-01")
    db, shop = FakeDatabase(cursor), FakeShop(clock)
    run(db, shop, clock)
    assert spans(shop, "GROUP BY day, product_id")[0] == ("2026-12-02", "2026-12-08")


# ------------------------------------------------------------------------------ failures
def test_a_failing_optional_table_keeps_its_reason_but_the_run_is_ok() -> None:
    clock = [NOW]
    db = FakeDatabase(firebase_cursor())
    shop = FakeShop(clock, fail={"payment_attempts": AnalyticsError("query_error", "no dataset")})
    res = run(db, shop, clock)
    assert res.status == "ok" and res.error is None
    state = db.finish()["p_cursor"]["tables"]["sq_payments_daily"]
    assert state["error"] == "no dataset" and state["failed_at"].startswith("2026-12-15")
    assert db.saved("sq_site_search_daily")  # the tables after it still ran


def test_a_failing_required_table_makes_the_run_partial_with_the_reason() -> None:
    clock = [NOW]
    db = FakeDatabase(firebase_cursor())
    shop = FakeShop(clock, fail={"FROM sessions": AnalyticsError("shopify_error", "boom")})
    res = run(db, shop, clock)
    assert res.status == "partial"
    assert db.finish()["p_error"] == (
        "sq_sessions_daily: boom | sq_sessions_hourly: boom | sq_landing_page_daily: boom"
    )


def test_a_run_that_saves_nothing_and_fails_is_failed() -> None:
    clock = [NOW]
    db = FakeDatabase(firebase_cursor())
    shop = FakeShop(clock, fail={"FROM": AnalyticsError("shopify_error", "down")})
    assert run(db, shop, clock).status == "failed"


def test_a_failed_table_waits_a_day_before_it_is_asked_again() -> None:
    clock = [NOW]
    cursor = firebase_cursor()
    cursor["tables"]["sq_payments_daily"] |= {"failed_at": iso(NOW - 23 * HOUR), "error": "no"}
    shop = FakeShop(clock)
    run(FakeDatabase(cursor), shop, clock)
    assert not [q for q in shop.asked if "payment_attempts" in q]


def test_a_required_table_waiting_to_retry_still_shows_its_reason() -> None:
    clock = [NOW]
    cursor = firebase_cursor()
    cursor["tables"]["sq_sales_daily"] |= {"failed_at": iso(NOW - HOUR), "error": "no access"}
    db = FakeDatabase(cursor)
    run(db, FakeShop(clock), clock)
    assert db.finish()["p_error"] == "sq_sales_daily: no access"


@pytest.mark.parametrize(
    ("error", "minutes_ago", "waits"),
    [
        ("no dataset", 23 * 60, True),
        ("no dataset", 24 * 60, False),
        ("Shopify: still asked to slow down after 6 asks", 19, True),
        ("Shopify asked Ridhi to slow down (throttled)", 20, False),
    ],
)
def test_how_long_a_failed_table_waits(error: str, minutes_ago: int, waits: bool) -> None:
    state = {"failed_at": iso(NOW - minutes_ago * 60), "error": error}
    assert waiting_to_retry(state, NOW) is waits
    assert waiting_to_retry({}, NOW) is False


def test_a_table_that_works_again_forgets_its_old_reason() -> None:
    clock = [NOW]
    cursor = firebase_cursor()
    cursor["tables"]["sq_payments_daily"] |= {"failed_at": iso(NOW - 25 * HOUR), "error": "no"}
    db = FakeDatabase(cursor)
    run(db, FakeShop(clock), clock)
    state = db.finish()["p_cursor"]["tables"]["sq_payments_daily"]
    assert "error" not in state and "failed_at" not in state


def test_an_answer_cut_at_the_row_limit_is_not_saved() -> None:
    clock = [NOW]
    db = FakeDatabase(firebase_cursor())
    run(db, FakeShop(clock, rows_each=ROW_LIMIT), clock)
    assert not db.saved("sq_sales_daily")
    assert "more than 10000 rows" in db.finish()["p_error"]


def test_the_lock_is_released_even_when_the_currency_cannot_be_read() -> None:
    clock = [NOW]
    db, shop = FakeDatabase({}), FakeShop(clock)
    shop.currency = lambda: (_ for _ in ()).throw(RuntimeError("Shopify 503: down"))  # type: ignore[method-assign]
    res = run(db, shop, clock)
    assert res.status == "failed" and "503" in db.finish()["p_error"]


def test_a_second_copy_is_skipped_and_asks_nothing() -> None:
    clock = [NOW]
    shop = FakeShop(clock)
    res = run(FakeDatabase(locked=True), shop, clock)
    assert res.status == "skipped" and shop.asked == []


# ------------------------------------------------------------------------------ visitors
def test_the_human_spelling_is_learnt_once_and_kept() -> None:
    clock = [NOW]
    cursor = firebase_cursor()
    del cursor["human"]
    db, shop = FakeDatabase(cursor), FakeShop(clock, humans="Human")
    run(db, shop, clock)
    assert db.finish()["p_cursor"]["human"] == "Human"
    assert len([q for q in shop.asked if q.startswith("human check")]) == 1
    assert all("'Human'" in q for q in shop.asked if "FROM sessions" in q)


def test_with_no_visits_either_way_the_documented_spelling_is_used_but_not_kept() -> None:
    clock = [NOW]
    cursor = firebase_cursor()
    del cursor["human"]
    db, shop = FakeDatabase(cursor), FakeShop(clock, humans=None)
    run(db, shop, clock)
    assert "human" not in db.finish()["p_cursor"]
    assert all("'human'" in q for q in shop.asked if "FROM sessions" in q)


def test_landing_pages_get_their_orders_and_sales() -> None:
    clock = [NOW]
    db = FakeDatabase(firebase_cursor())
    shop = FakeShop(clock)
    run(db, shop, clock)
    assert spans(shop, "order_landing_page_path") == [
        ("2026-12-11", "2026-12-11"),
        ("2026-12-12", "2026-12-15"),
    ]
    assert all("sales" in r for r in db.saved("sq_landing_page_daily"))


# ------------------------------------------------------------------------------ the reader
def test_the_reader_turns_shopifys_columns_into_rows() -> None:
    answer = {
        "data": {
            "shopifyqlQuery": {
                "tableData": {
                    "columns": [{"name": "day"}, {"name": "orders"}],
                    "rows": [["2026-12-10", 4]],
                },
                "parseErrors": [],
            }
        }
    }
    reader = ReportReader(ShopifyReader(lambda q, v: answer, sleep=lambda s: None))
    assert reader.rows("FROM sales SHOW orders") == [{"day": "2026-12-10", "orders": 4}]
    assert reader.calls == 1


def test_a_question_shopify_cannot_read_raises_its_reason() -> None:
    answer = {"data": {"shopifyqlQuery": {"tableData": None, "parseErrors": ["bad column"]}}}
    reader = ReportReader(ShopifyReader(lambda q, v: answer, sleep=lambda s: None))
    with pytest.raises(AnalyticsError, match="bad column"):
        reader.rows("FROM sales SHOW nonsense")


def test_the_reader_finds_the_spelling_that_returns_sessions() -> None:
    def ask(q: str, v: dict[str, Any]) -> dict[str, Any]:
        n = 5 if "'Human'" in v["q"] else 0
        table = {"columns": [{"name": "sessions"}], "rows": [[n]]}
        return {"data": {"shopifyqlQuery": {"tableData": table, "parseErrors": []}}}

    reader = ReportReader(ShopifyReader(ask, sleep=lambda s: None))
    assert reader.human_spelling("2026-12-15") == "Human"


# ------------------------------------------------------------------------------ the round
def test_a_round_skips_stores_without_keys_and_one_failing_store_never_stops_the_other(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ran: list[str] = []
    monkeypatch.setattr(analytics, "sync_app", lambda s: None if s == "CPC" else object())
    monkeypatch.setattr(analytics, "asker", lambda app: None)

    def fake_run(db: Any, shop: Any, store: str, owner: str) -> Any:
        ran.append(store)
        raise RuntimeError("database down")

    monkeypatch.setattr(analytics, "run_store", fake_run)
    assert analytics.run_round(FakeDatabase()) == []
    assert ran == ["RBP"]

    monkeypatch.setattr(analytics, "sync_app", lambda s: object())
    ran.clear()
    analytics.run_round(FakeDatabase())
    assert ran == ["RBP", "CPC"]


@pytest.mark.parametrize(
    ("fills", "minutes", "starts"),
    [("ads,dhl", "5", False), ("shopify.analytics", "0", False), ("shopify.analytics", "5", True)],
)
def test_the_job_starts_only_when_switched_on(
    monkeypatch: pytest.MonkeyPatch, fills: str, minutes: str, starts: bool
) -> None:
    monkeypatch.setattr(analytics, "flowmerce_fills", lambda s: s in fills.split(","))
    monkeypatch.setenv("SYNC_ANALYTICS_MINUTES", minutes)
    monkeypatch.setattr(analytics, "shipping_config", lambda: type("C", (), {"configured": True}))
    monkeypatch.setattr(analytics, "client", lambda: None)
    monkeypatch.setattr(analytics, "is_new_db", lambda c: True)
    assert analytics.should_start() is starts


def test_never_on_the_old_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analytics, "flowmerce_fills", lambda s: True)
    monkeypatch.setattr(analytics, "shipping_config", lambda: type("C", (), {"configured": True}))
    monkeypatch.setattr(analytics, "client", lambda: None)
    monkeypatch.setattr(analytics, "is_new_db", lambda c: False)
    assert analytics.should_start() is False


def test_the_refresh_is_saved_even_at_the_row_limit_as_in_firebase() -> None:
    clock = [NOW]
    db = FakeDatabase(firebase_cursor(done="2026-12-11"))
    res = run(db, FakeShop(clock, full="payment_attempts"), clock)
    assert res.status == "ok"
    assert len(db.saved("sq_payments_daily")) == ROW_LIMIT


def test_a_14_day_search_refresh_cut_at_the_row_limit_is_not_saved() -> None:
    clock = [NOW]
    db = FakeDatabase(firebase_cursor(done="2026-12-11"))
    run(db, FakeShop(clock, full="search_queries_with_clicks"), clock)
    assert db.saved("sq_site_search_daily") == []
    assert len(db.saved("sq_payments_daily")) > 0  # the other reports still ran


def test_a_landing_sales_answer_cut_at_the_row_limit_fails_the_table() -> None:
    clock = [NOW]
    db = FakeDatabase(firebase_cursor())
    res = run(db, FakeShop(clock, full="order_landing_page_path"), clock)
    assert res.status == "partial"
    assert "sq_landing_page_daily: more than 10000 rows" in db.finish()["p_error"]
    assert not db.saved("sq_landing_page_daily")


def test_a_damaged_cursor_entry_starts_that_table_again_and_the_run_still_closes() -> None:
    clock = [NOW]
    cursor = firebase_cursor()
    cursor["tables"]["sq_sales_daily"] = None
    cursor["tables"]["sq_payments_daily"] = "broken"
    db, shop = FakeDatabase(cursor), FakeShop(clock, seconds_each=20)
    run(db, shop, clock)
    assert spans(shop, "order_referrer_source")[0] == ("2025-11-14", "2025-12-14")
    assert db.finish()["p_cursor"]["tables"]["sq_sales_daily"]["done"]


# -------------------------------------------------------- site search fills in late (15 Dec)
def test_site_search_stays_open_for_14_days_and_refills_the_days_firebase_missed() -> None:
    clock = [NOW]
    db, shop = FakeDatabase(firebase_cursor()), FakeShop(clock)
    run(db, shop, clock)
    # Firebase marked search done to 10 Dec; 2-15 Dec are read again, nothing older
    assert spans(shop, "search_queries_with_clicks") == [("2026-12-02", "2026-12-15")]
    assert [(r["day"], r["is_final"]) for r in db.saved("sq_site_search_daily")] == [
        ("2026-12-02", False)
    ]


def test_other_reports_keep_firebases_four_days() -> None:
    clock = [NOW]
    db, shop = FakeDatabase(firebase_cursor()), FakeShop(clock)
    run(db, shop, clock)
    assert spans(shop, "payment_attempts")[-1] == ("2026-12-12", "2026-12-15")


def test_a_search_day_becomes_final_after_14_days() -> None:
    clock = [NOW]
    cursor = firebase_cursor(done="2026-11-01")
    db, shop = FakeDatabase(cursor), FakeShop(clock)
    run(db, shop, clock)
    asked = spans(shop, "search_queries_with_clicks")
    assert asked[-2][1] == "2026-12-01"  # the last history chunk ends 14 days back
    days = {r["day"]: r["is_final"] for r in db.saved("sq_site_search_daily")}
    assert days["2026-11-16"] is True and days["2026-12-02"] is False

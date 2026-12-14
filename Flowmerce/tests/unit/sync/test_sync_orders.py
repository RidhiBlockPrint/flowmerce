"""The Shopify orders job: cursor, pages, saving, the run log and the switch (sync/orders.py,
sync/shopify_orders.py). Shopify and the database are fakes; time is a test input."""

from __future__ import annotations

import re
from typing import Any

import httpx
import pytest

from flowmerce.modules.seo.integrations.shopify import SlowDown
from flowmerce.modules.sync import orders
from flowmerce.modules.sync.shopify_orders import OrderReader
from flowmerce.modules.sync.shopify_store import leave_room_seconds, sync_app

NOON = 1_765_713_600.0  # 2025-12-14 12:00:00 UTC


class FakeDatabase:
    """Answers the database functions the job calls and remembers every call."""

    def __init__(
        self,
        cursor: dict[str, Any] | None = None,
        start: dict[str, Any] | None = None,
        fail_save: bool = False,
    ) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.start = start or {
            "ok": True,
            "job_id": "job-1",
            "run_id": "run-1",
            "cursor": cursor or {},
        }
        self.fail_save = fail_save

    def rpc(self, fn: str, args: dict[str, Any]) -> Any:
        self.calls.append((fn, args))
        if fn == "job_start":
            return self.start
        if fn == "ingest_shopify_orders":
            if self.fail_save:
                raise RuntimeError("database refused the page")
            return {"orders": len(args["p_orders"])}
        return None

    def called(self, fn: str) -> list[dict[str, Any]]:
        return [a for f, a in self.calls if f == fn]

    def finish(self) -> dict[str, Any]:
        (args,) = self.called("job_finish")
        return args


def order(n: int, updated: str) -> dict[str, Any]:
    return {
        "id": f"gid://shopify/Order/{n}",
        "name": f"#RBP{n}",
        "createdAt": updated,
        "updatedAt": updated,
        "tags": [],
        "note": "made-up note",
        "lineItems": {"nodes": []},
        "fulfillments": [],
    }


def shopify_pages(*pages: list[dict[str, Any]], errors: dict[int, Exception] | None = None) -> Any:
    """A fake Shopify: answers the pages in turn; `errors` raises on the n-th ask (0-based)."""
    asked: list[dict[str, Any]] = []
    answered: list[int] = []

    def ask(query: str, variables: dict[str, Any]) -> dict[str, Any]:
        n = len(asked)
        asked.append(dict(variables, query=query))
        if errors and n in errors:
            raise errors[n]
        i = min(len(answered), len(pages) - 1)
        answered.append(i)
        last = i == len(pages) - 1
        return {
            "data": {
                "orders": {
                    "nodes": pages[i],
                    "pageInfo": {"hasNextPage": not last, "endCursor": f"c{i}"},
                }
            }
        }

    ask.asked = asked  # type: ignore[attr-defined]
    return ask


def run(db: FakeDatabase, ask: Any, clock: list[float] | None = None) -> orders.RunResult:
    ticks = iter(clock or [NOON] * 50)
    return orders.run_store(
        db, OrderReader(ask, sleep=lambda s: None), "RBP", "owner-1", now=lambda: next(ticks)
    )


def test_saves_every_page_and_moves_the_cursor_to_the_newest_change() -> None:
    db = FakeDatabase(cursor={"updated_at": "2025-12-14T11:00:00Z", "kept": 1})
    ask = shopify_pages(
        [order(1, "2025-12-14T11:05:00Z"), order(2, "2025-12-14T11:20:00Z")],
        [order(3, "2025-12-14T11:10:00Z")],
    )
    res = run(db, ask)
    assert (res.status, res.pages, res.read, res.written) == ("ok", 2, 3, 3)
    assert [len(a["p_orders"]) for a in db.called("ingest_shopify_orders")] == [2, 1]
    assert db.called("ingest_shopify_orders")[0]["p_run"] == "run-1"
    finish = db.finish()
    assert finish["p_cursor"] == {"updated_at": "2025-12-14T11:20:00Z", "kept": 1}
    assert (
        finish["p_status"],
        finish["p_rows_read"],
        finish["p_rows_written"],
        finish["p_api_calls"],
    ) == ("ok", 3, 3, 2)
    assert ask.asked[1]["after"] == "c0"


def test_starts_ten_minutes_before_the_last_saved_change() -> None:
    ask = shopify_pages([])
    run(FakeDatabase(cursor={"updated_at": "2025-12-14T11:00:00Z"}), ask)
    assert ask.asked[0]["q"] == "updated_at:>='2025-12-14T10:50:00.000Z'"


def test_the_first_run_ever_reads_three_days_and_remembers_when_it_started() -> None:
    db, ask = FakeDatabase(), shopify_pages([])
    run(db, ask)
    assert ask.asked[0]["q"] == "updated_at:>='2025-12-11T12:00:00.000Z'"
    assert db.finish()["p_cursor"] == {"updated_at": "2025-12-14T12:00:00.000Z"}


def test_overlap_across_midnight_and_a_month_end() -> None:
    assert (
        orders.changed_since({"updated_at": "2025-12-01T00:05:00Z"}, NOON)
        == "2025-11-30T23:55:00.000Z"
    )


def test_an_older_page_never_moves_the_cursor_back() -> None:
    db = FakeDatabase(cursor={"updated_at": "2025-12-14T11:30:00Z"})
    run(db, shopify_pages([order(1, "2025-12-14T11:25:00Z")]))
    assert db.finish()["p_cursor"]["updated_at"] == "2025-12-14T11:30:00Z"


def test_another_copy_running_means_this_one_skips() -> None:
    db = FakeDatabase(start={"ok": False, "reason": "locked"})
    ask = shopify_pages([order(1, "2025-12-14T11:05:00Z")])
    res = run(db, ask)
    assert (res.status, res.note) == ("skipped", "locked")
    assert ask.asked == [] and db.called("job_finish") == []


def test_a_failed_save_keeps_the_cursor_and_says_so() -> None:
    db = FakeDatabase(cursor={"updated_at": "2025-12-14T11:00:00Z"}, fail_save=True)
    res = run(db, shopify_pages([order(1, "2025-12-14T11:05:00Z")]))
    finish = db.finish()
    assert (res.status, finish["p_status"]) == ("failed", "failed")
    assert finish["p_cursor"] == {"updated_at": "2025-12-14T11:00:00Z"}
    assert "database refused the page" in finish["p_error"]


def test_a_failure_after_a_saved_page_is_partial_and_keeps_that_page() -> None:
    db = FakeDatabase(cursor={"updated_at": "2025-12-14T11:00:00Z"})
    ask = shopify_pages(
        [order(1, "2025-12-14T11:05:00Z")],
        [order(2, "2025-12-14T11:06:00Z")],
        errors={1: RuntimeError("Shopify: internal error")},
    )
    res = run(db, ask)
    assert res.status == "partial"
    assert db.finish()["p_cursor"]["updated_at"] == "2025-12-14T11:05:00Z"


def test_a_run_stops_on_time_and_carries_on_next_time() -> None:
    db = FakeDatabase(cursor={"updated_at": "2025-12-14T11:00:00Z"})
    clock = [NOON, NOON, NOON + orders.RUN_SECONDS + 1]
    ask = shopify_pages([order(1, "2025-12-14T11:05:00Z")], [order(2, "2025-12-14T11:06:00Z")])
    res = run(db, ask, clock)
    assert (res.status, res.pages) == ("partial", 1)
    assert db.finish()["p_cursor"]["updated_at"] == "2025-12-14T11:05:00Z"


def test_no_note_or_street_reaches_the_database() -> None:
    db = FakeDatabase()
    run(db, shopify_pages([order(1, "2025-12-14T11:05:00Z")]))
    (saved,) = db.called("ingest_shopify_orders")[0]["p_orders"]
    assert "made-up note" not in str(saved)


# ------------------------------------------------------------------------------ Shopify's limits
def test_a_too_expensive_query_halves_the_page() -> None:
    ask = shopify_pages([], errors={0: RuntimeError("Shopify: Query has max cost exceeded")})
    reader = OrderReader(ask, sleep=lambda s: None)
    reader.changed_since("2025-12-14T11:00:00.000Z", None)
    assert [a["n"] for a in ask.asked] == [25, 12]


def test_a_refused_visit_or_address_is_left_out() -> None:
    ask = shopify_pages(
        [],
        errors={
            0: RuntimeError("Shopify: Access denied for customerJourneySummary"),
            1: RuntimeError("Shopify: Access denied for shippingAddress field"),
        },
    )
    OrderReader(ask, sleep=lambda s: None).changed_since("2025-12-14T11:00:00.000Z", None)
    assert "customerJourneySummary" in ask.asked[0]["query"]
    assert (
        "customerJourneySummary" not in ask.asked[1]["query"]
        and "shippingAddress" in ask.asked[1]["query"]
    )
    assert "shippingAddress" not in ask.asked[2]["query"]


def test_any_other_error_is_not_hidden() -> None:
    ask = shopify_pages([], errors={0: RuntimeError("Shopify 401: token refused")})
    with pytest.raises(RuntimeError, match="token refused"):
        OrderReader(ask, sleep=lambda s: None).changed_since("x", None)


def test_slow_down_waits_and_asks_again() -> None:
    waits: list[float] = []
    ask = shopify_pages(
        [], errors={0: SlowDown("throttled", retry_after=3.0), 1: SlowDown("throttled")}
    )
    reader = OrderReader(ask, sleep=waits.append)
    reader.changed_since("x", None)
    assert waits[:2] == [3.0, SlowDown.step * 2] and reader.calls == 3


def test_keeps_half_the_allowance_free() -> None:
    def status(have: float) -> dict[str, Any]:
        return {
            "cost": {
                "throttleStatus": {
                    "currentlyAvailable": have,
                    "maximumAvailable": 2000,
                    "restoreRate": 100,
                }
            }
        }

    assert leave_room_seconds(status(1000)) == 0
    assert leave_room_seconds(status(950)) == 1
    assert leave_room_seconds(status(0)) == 10  # never more than 10 s
    assert leave_room_seconds({}) == 0


# ------------------------------------------------------------------------------ keys and the switch
def test_the_sync_app_login_is_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLOWMERCE_RBP_CLIENT_ID", "made-up-id")
    monkeypatch.setenv("FLOWMERCE_RBP_CLIENT_SECRET", "made-up-secret")
    app = sync_app("RBP")
    if app is None:
        pytest.skip("no Ridhi shop address in this environment")
    assert (app.id, app.client_id, app.admin_token) == ("sync-RBP", "made-up-id", "")


def test_without_the_sync_app_keys_the_store_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FLOWMERCE_CPC_CLIENT_ID", raising=False)
    monkeypatch.setenv("FLOWMERCE_CPC_CLIENT_SECRET", "made-up-secret")
    assert sync_app("CPC") is None
    assert sync_app("XYZ") is None


def test_round_skips_stores_without_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(orders, "sync_app", lambda store: None)
    db = FakeDatabase()
    assert orders.run_round(db) == [] and db.calls == []


def test_one_store_failing_does_not_stop_the_other(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(orders, "sync_app", lambda store: store)
    monkeypatch.setattr(orders, "asker", lambda app: shopify_pages([]))

    class BrokenFirst(FakeDatabase):
        def rpc(self, fn: str, args: dict[str, Any]) -> Any:
            if fn == "job_start" and args["p_store"] == "RBP":
                raise RuntimeError("database not reachable")
            return super().rpc(fn, args)

    results = orders.run_round(BrokenFirst())
    assert [r.store for r in results] == ["CPC"]


@pytest.mark.parametrize(
    ("fills", "mins", "expected"),
    [
        ("ads,shopify.orders", "15", True),
        ("ads,dhl", "15", False),
        ("", "15", False),
        ("shopify.orders", "0", False),
    ],
)
def test_switched_on_only_by_the_fills_setting(
    monkeypatch: pytest.MonkeyPatch, fills: str, mins: str, expected: bool
) -> None:
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", fills)
    monkeypatch.setenv("SYNC_ORDERS_MINUTES", mins)
    monkeypatch.setattr(orders, "shipping_config", lambda: type("Cfg", (), {"configured": True})())
    monkeypatch.setattr(orders, "client", lambda: object())
    monkeypatch.setattr(orders, "is_new_db", lambda c: True)
    assert orders.should_start() is expected


def test_never_on_the_old_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "shopify.orders")
    monkeypatch.setattr(orders, "shipping_config", lambda: type("Cfg", (), {"configured": True})())
    monkeypatch.setattr(orders, "client", lambda: object())
    monkeypatch.setattr(orders, "is_new_db", lambda c: False)
    assert orders.should_start() is False


def test_round_length_falls_back_when_unreadable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SYNC_ORDERS_MINUTES", "soon")
    assert orders.minutes() == orders.DEFAULT_MINUTES


# ------------------------------------------------------------------------- review fixes (14 Dec)
def test_a_shopify_server_error_is_asked_again_with_growing_waits() -> None:
    waits: list[float] = []
    ask = shopify_pages(
        [order(1, "2025-12-14T11:05:00Z")],
        errors={0: RuntimeError("Shopify 502: bad gateway"), 1: httpx.ConnectTimeout("slow")},
    )
    page = OrderReader(ask, sleep=waits.append).changed_since("x", None)
    assert len(page.orders) == 1
    assert waits[:2] == [2.0, 4.0]


def test_a_shopify_server_error_gives_up_after_four_asks() -> None:
    ask = shopify_pages([], errors={i: RuntimeError("Shopify 503: down") for i in range(10)})
    with pytest.raises(RuntimeError, match="503"):
        OrderReader(ask, sleep=lambda s: None).changed_since("x", None)
    assert len(ask.asked) == 4


def test_a_refused_login_names_what_the_sync_app_needs() -> None:
    ask = shopify_pages([], errors={0: RuntimeError("Shopify 403: the access token was refused")})
    with pytest.raises(RuntimeError, match="sync app.*read_all_orders"):
        OrderReader(ask, sleep=lambda s: None).changed_since("x", None)
    assert len(ask.asked) == 1  # a refusal is not asked again


def test_an_unreadable_cursor_still_closes_the_run() -> None:
    db = FakeDatabase(cursor={"updated_at": "not a date"})
    res = run(db, shopify_pages([]))
    assert res.status == "failed"
    assert db.finish()["p_status"] == "failed" and "not a date" in db.finish()["p_error"]


PERSONAL_FIELDS = (
    "customer",
    "email",
    "phone",
    "address1",
    "address2",
    "zip",
    "firstName",
    "lastName",
    "billingAddress",
)


@pytest.mark.parametrize("journey", [True, False])
@pytest.mark.parametrize("address", [True, False])
def test_shopify_is_never_asked_for_personal_details(journey: bool, address: bool) -> None:
    from flowmerce.modules.sync.shopify_orders import order_fields

    asked = order_fields(journey, address)
    for word in PERSONAL_FIELDS:
        assert not re.search(rf"\b{word}\b", asked), word
    assert ("shippingAddress { city provinceCode countryCodeV2 }" in asked) is address

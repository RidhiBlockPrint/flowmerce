"""The Amazon MCF and FBA stock jobs: when they are due, that every stock page asks for its
counts, where they carry on, and what Amazon having nothing does. Fake database, Amazon and
clock; no network."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from flowmerce.modules.sync import amazon as jobs
from flowmerce.modules.sync.amazon import (
    FBA_EVERY,
    MCF_FROM,
    fba_due,
    list_since,
    run_fba,
    run_mcf,
    run_round,
    stock_query,
)
from flowmerce.modules.sync.amazon_sp import AmazonError
from flowmerce.modules.sync.job_runs import iso, seconds

NOON = seconds("2026-12-14T12:00:00Z")
HOUR = 3600.0


class Clock:
    """Starts at noon; every Amazon call takes `per_call` seconds."""

    def __init__(self, per_call: float = 1.0) -> None:
        self.t = NOON
        self.per_call = per_call

    def __call__(self) -> float:
        return self.t


class FakeAmazon:
    """Answers each path with the given function and moves the clock on each call."""

    def __init__(self, clock: Clock, answer: Callable[[str, dict[str, str]], dict[str, Any]]):
        self.clock = clock
        self.answer = answer
        self.calls = 0
        self.asked: list[tuple[str, dict[str, str]]] = []

    def get(self, what: str, path: str, query: dict[str, str] | None = None) -> dict[str, Any]:
        self.calls += 1
        self.clock.t += self.clock.per_call
        self.asked.append((path, dict(query or {})))
        return self.answer(path, dict(query or {}))


class FakeDatabase:
    """job_start with the given cursor; the MCF to-do lists empty as orders and parcels are
    saved."""

    def __init__(
        self,
        cursor: dict[str, Any] | None = None,
        *,
        need_detail: list[str] | None = None,
        need_tracking: list[dict[str, Any]] | None = None,
    ) -> None:
        self.cursor = cursor or {}
        self.need_detail = list(need_detail or [])
        self.need_tracking = list(need_tracking or [])
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def rpc(self, fn: str, args: dict[str, Any]) -> Any:
        self.calls.append((fn, args))
        if fn == "job_start":
            return {"ok": True, "job_id": "j1", "run_id": "r1", "cursor": dict(self.cursor)}
        if fn == "cat_ingest":
            return len(args["p_rows"])
        if fn == "mcf_need_detail":
            return self.need_detail[: args["p_limit"]]
        if fn == "mcf_need_tracking":
            return self.need_tracking[: args["p_limit"]]
        if fn == "mcf_ingest":
            done = {r["seller_fulfillment_order_id"] for r in args["p_rows"] if "items" in r}
            self.need_detail = [i for i in self.need_detail if i not in done]
        if fn == "mcf_mark_detail":
            self.need_detail = [i for i in self.need_detail if i not in args["p_ids"]]
        if fn == "mcf_package_update":
            done = {(r["seller_fulfillment_order_id"], r["package_number"]) for r in args["p_rows"]}
            self.need_tracking = [w for w in self.need_tracking if (w["o"], w["n"]) not in done]
        return None

    def sent(self, fn: str) -> list[dict[str, Any]]:
        return [a for f, a in self.calls if f == fn]

    def finish(self) -> dict[str, Any]:
        [found] = self.sent("job_finish")
        return found


def stock_pages(pages: int, per_page: int = 2) -> Callable[[str, dict[str, str]], dict[str, Any]]:
    """Amazon's stock, `pages` pages long; counts only when the details were asked for."""

    def answer(path: str, query: dict[str, str]) -> dict[str, Any]:
        page = int(query.get("nextToken", "0"))
        details = {"fulfillableQuantity": 5} if query.get("details") == "true" else None
        summaries = [
            {"sellerSku": f"SKU-{page}-{i}", "inventoryDetails": details} for i in range(per_page)
        ]
        more = {"nextToken": str(page + 1)} if page + 1 < pages else {}
        return {"payload": {"inventorySummaries": summaries}, "pagination": more}

    return answer


# ---------------------------------------------------------------------------- amazon.fba
def test_every_stock_page_asks_for_the_counts() -> None:
    assert stock_query(None)["details"] == "true"
    assert stock_query("next-page")["details"] == "true"
    assert stock_query("next-page")["nextToken"] == "next-page"


def test_fba_reads_every_page_with_counts_and_finishes() -> None:
    clock = Clock()
    db = FakeDatabase()
    res = run_fba(db, FakeAmazon(clock, stock_pages(60)), "RBP", "me", now=clock)
    saved = [r for a in db.sent("cat_ingest") for r in a["p_rows"]]
    assert len(saved) == 120
    assert all(r["fulfillable"] == 5 for r in saved)  # later pages are not saved as 0 units
    assert res.status == "ok"
    assert db.finish()["p_cursor"]["at"] == iso(NOON)
    assert db.finish()["p_api_calls"] == 60


def test_fba_that_runs_out_of_time_stays_due() -> None:
    clock = Clock(per_call=10.0)
    db = FakeDatabase()
    res = run_fba(db, FakeAmazon(clock, stock_pages(60)), "RBP", "me", budget=60, now=clock)
    assert res.status == "partial"
    assert "at" not in db.finish()["p_cursor"]
    assert fba_due(db.finish()["p_cursor"], clock())


def test_fba_waits_six_hours_after_a_complete_read() -> None:
    last = iso(NOON - FBA_EVERY + 60)
    assert not fba_due({"at": last}, NOON)
    assert fba_due({"at": last}, NOON + 60)
    assert fba_due({}, NOON)


def test_fba_not_due_reads_nothing() -> None:
    clock = Clock()
    db = FakeDatabase({"at": iso(NOON - HOUR)})
    amazon = FakeAmazon(clock, stock_pages(1))
    res = run_fba(db, amazon, "RBP", "me", now=clock)
    assert (res.status, res.note, amazon.calls) == ("skipped", "not due", 0)
    assert db.finish()["p_status"] == "skipped"


def test_fba_failure_keeps_what_was_saved_as_partial() -> None:
    clock = Clock()

    def answer(path: str, query: dict[str, str]) -> dict[str, Any]:
        if query.get("nextToken"):
            raise AmazonError("Amazon FBA stock", 403, "Unauthorized")
        return stock_pages(5)(path, query)

    db = FakeDatabase()
    res = run_fba(db, FakeAmazon(clock, answer), "CPC", "me", now=clock)
    assert res.status == "partial"
    assert "Unauthorized" in db.finish()["p_error"]
    assert "at" not in db.finish()["p_cursor"]


# ---------------------------------------------------------------------------- amazon.mcf
def mcf_amazon(
    clock: Clock,
    *,
    list_pages: int = 1,
    gone_orders: tuple[str, ...] = (),
    gone_parcels: tuple[int, ...] = (),
) -> FakeAmazon:
    def answer(path: str, query: dict[str, str]) -> dict[str, Any]:
        if path.endswith("/fulfillmentOrders"):
            page = int(query.get("nextToken", "0"))
            orders = [{"sellerFulfillmentOrderId": f"MCF-L{page}"}]
            more = {"nextToken": str(page + 1)} if page + 1 < list_pages else {}
            return {"payload": {"fulfillmentOrders": orders, **more}}
        if "/fulfillmentOrders/" in path:
            order_id = path.rsplit("/", 1)[1]
            if order_id in gone_orders:
                raise AmazonError("Amazon MCF order", 404, "NotFound")
            return {"payload": {"fulfillmentOrder": {"sellerFulfillmentOrderId": order_id}}}
        if int(query["packageNumber"]) in gone_parcels:
            raise AmazonError("Amazon MCF tracking", 400, "InvalidInput")
        return {"payload": {"currentStatus": "IN_TRANSIT"}}

    return FakeAmazon(clock, answer)


def test_mcf_first_run_lists_from_june() -> None:
    assert list_since({}) == MCF_FROM
    assert list_since({"updated_at": "2026-12-14T12:00:00.000Z"}) == "2026-12-14T11:50:00.000Z"


def test_mcf_reads_list_detail_and_tracking_then_moves_the_cursor() -> None:
    clock = Clock()
    db = FakeDatabase(
        {"updated_at": iso(NOON - HOUR)},
        need_detail=["MCF-1", "MCF-2"],
        need_tracking=[{"o": "MCF-1", "n": 11}],
    )
    amazon = mcf_amazon(clock)
    res = run_mcf(db, amazon, "RBP", "me", now=clock)
    assert res.status == "ok"
    assert db.finish()["p_cursor"]["updated_at"] == iso(NOON)
    assert amazon.asked[0] == (
        "/fba/outbound/2020-07-01/fulfillmentOrders",
        {"queryStartDate": iso(NOON - HOUR - 600)},
    )
    assert db.need_detail == [] and db.need_tracking == []
    assert db.finish()["p_rows_written"] == 1 + 2 + 1


def test_mcf_half_read_list_keeps_the_cursor() -> None:
    clock = Clock(per_call=10.0)
    db = FakeDatabase({"updated_at": iso(NOON - HOUR)})
    run_mcf(db, mcf_amazon(clock, list_pages=50), "RBP", "me", now=clock)
    assert db.finish()["p_cursor"]["updated_at"] == iso(NOON - HOUR)
    assert db.finish()["p_status"] == "partial"


def test_mcf_order_amazon_has_nothing_for_is_marked_and_not_asked_again() -> None:
    clock = Clock()
    db = FakeDatabase({"updated_at": iso(NOON)}, need_detail=["MCF-GONE", "MCF-2"])
    run_mcf(db, mcf_amazon(clock, gone_orders=("MCF-GONE",)), "RBP", "me", now=clock)
    assert db.sent("mcf_mark_detail") == [{"p_store": "RBP", "p_ids": ["MCF-GONE"]}]
    assert db.need_detail == []


def test_mcf_parcel_amazon_has_nothing_for_is_marked_checked() -> None:
    clock = Clock()
    db = FakeDatabase({"updated_at": iso(NOON)}, need_tracking=[{"o": "MCF-1", "n": 7}])
    run_mcf(db, mcf_amazon(clock, gone_parcels=(7,)), "RBP", "me", now=clock)
    [update] = db.sent("mcf_package_update")
    assert update["p_rows"] == [{"seller_fulfillment_order_id": "MCF-1", "package_number": 7}]


def test_mcf_tracking_gets_time_even_with_a_long_detail_queue() -> None:
    clock = Clock()
    db = FakeDatabase(
        {"updated_at": iso(NOON)},
        need_detail=[f"MCF-{i}" for i in range(500)],
        need_tracking=[{"o": "MCF-1", "n": 1}],
    )
    res = run_mcf(db, mcf_amazon(clock), "RBP", "me", now=clock)
    assert db.need_tracking == []
    assert res.status == "partial"  # detail still has orders waiting


def test_mcf_order_ids_are_sent_safely_in_the_address() -> None:
    clock = Clock()
    db = FakeDatabase({"updated_at": iso(NOON)}, need_detail=["A/B C"])
    amazon = mcf_amazon(clock)
    run_mcf(db, amazon, "RBP", "me", now=clock)
    assert any(path.endswith("/fulfillmentOrders/A%2FB%20C") for path, _ in amazon.asked)


def test_mcf_failure_is_recorded_and_never_raised() -> None:
    clock = Clock()

    def refuse(path: str, query: dict[str, str]) -> dict[str, Any]:
        raise AmazonError("Amazon MCF list", 403, "Unauthorized")

    db = FakeDatabase({"updated_at": iso(NOON)})
    res = run_mcf(db, FakeAmazon(clock, refuse), "CPC", "me", now=clock)
    assert res.status == "failed"
    assert "Unauthorized" in db.finish()["p_error"]
    assert db.finish()["p_cursor"]["updated_at"] == iso(NOON)


# ---------------------------------------------------------------------------- one round
def test_round_skips_a_store_without_amazon_keys(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(jobs, "flowmerce_fills", lambda s: s == "amazon.fba")
    clock = Clock()
    db = FakeDatabase()

    def amazon_for(store: str) -> FakeAmazon | None:
        return FakeAmazon(clock, stock_pages(1)) if store == "CPC" else None

    results = run_round(db, amazon_for)
    assert [(r.store, r.stream) for r in results] == [("CPC", "amazon.fba")]
    assert "AMAZON_RBP_REFRESH_TOKEN" in caplog.text


def test_round_does_nothing_when_switched_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jobs, "flowmerce_fills", lambda s: False)
    db = FakeDatabase()
    assert run_round(db, lambda store: None) == []
    assert db.calls == []


def test_mcf_detail_gets_all_the_time_when_nothing_needs_tracking() -> None:
    clock = Clock()
    db = FakeDatabase({"updated_at": iso(NOON)}, need_detail=[f"MCF-{i}" for i in range(100)])
    res = run_mcf(db, mcf_amazon(clock), "RBP", "me", now=clock)
    assert res.note.startswith("listed 1, detail 5")  # about 52 of the 60 seconds, not half


def test_mcf_list_leaves_time_for_detail_and_tracking() -> None:
    clock = Clock()
    db = FakeDatabase({"updated_at": iso(NOON)}, need_tracking=[{"o": "MCF-1", "n": 1}])
    amazon = mcf_amazon(clock, list_pages=500)
    run_mcf(db, amazon, "RBP", "me", now=clock)
    list_calls = sum(1 for path, _ in amazon.asked if path.endswith("/fulfillmentOrders"))
    assert list_calls == 42  # 70% of 60 seconds
    assert db.need_tracking == []


def test_mcf_detail_is_saved_ten_orders_at_a_time() -> None:
    clock = Clock()
    db = FakeDatabase({"updated_at": iso(NOON)}, need_detail=[f"MCF-{i}" for i in range(25)])
    run_mcf(db, mcf_amazon(clock), "RBP", "me", now=clock)
    batches = [len(a["p_rows"]) for a in db.sent("mcf_ingest") if "items" in a["p_rows"][0]]
    assert batches == [10, 10, 5]


def test_mcf_refused_order_never_logs_amazons_message() -> None:
    clock = Clock()

    def answer(path: str, query: dict[str, str]) -> dict[str, Any]:
        if "/fulfillmentOrders/" in path:
            raise AmazonError("Amazon MCF order", 403, "Denied for order Made Up Person")
        return {"payload": {}}

    db = FakeDatabase({"updated_at": iso(NOON)}, need_detail=["Made Up Person"])
    run_mcf(db, FakeAmazon(clock, answer), "RBP", "me", now=clock)
    assert "Made Up Person" not in db.finish()["p_error"]
    assert "403" in db.finish()["p_error"]

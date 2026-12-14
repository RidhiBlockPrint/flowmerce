"""The Shopify catalog and refunds jobs: when they are due, where they carry on, what they save,
and that one failure never stops the rest. Fake database and Shopify; no network."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import pytest

from flowmerce.modules.sync import catalog
from flowmerce.modules.sync.catalog import (
    catalog_due,
    changed_products_search,
    refunds_due,
    refunds_search,
    run_catalog,
    run_refunds,
)
from flowmerce.modules.sync.job_runs import iso, seconds
from flowmerce.modules.sync.shopify_catalog import CatalogReader

NOON = seconds("2026-12-14T12:00:00Z")
MINUTE = 60.0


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
        if fn == "cat_ingest":
            return len(args["p_rows"])
        return None

    def saved(self, kind: str) -> list[dict[str, Any]]:
        return [
            row
            for fn, a in self.calls
            if fn == "cat_ingest" and a["p_kind"] == kind
            for row in a["p_rows"]
        ]

    def kinds(self) -> list[str]:
        return [a["p_kind"] for fn, a in self.calls if fn == "cat_ingest"]

    def finish(self) -> dict[str, Any]:
        found = [a for fn, a in self.calls if fn == "job_finish"]
        assert len(found) == 1
        return found[0]


def page(nodes: list[dict[str, Any]], more: bool = False, end: str | None = None) -> dict[str, Any]:
    return {"pageInfo": {"hasNextPage": more, "endCursor": end}, "nodes": nodes}


class FakeShopify:
    """Answers each kind of query from its own list of answers (or errors), in order."""

    # products first: a products query also asks for each product's collections
    KINDS = (
        ("products(", "products"),
        ("orders(", "orders"),
        ("shop {", "shop"),
        ("locations(", "locations"),
        ("collections(", "collections"),
    )

    def __init__(self, **answers: list[Any]) -> None:
        self.answers = {k: list(v) for k, v in answers.items()}
        self.asked: list[tuple[str, str, dict[str, Any]]] = []

    def __call__(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        kind = next(k for marker, k in self.KINDS if marker in query)
        self.asked.append((kind, query, variables))
        queue = self.answers.get(kind) or [self.default(kind)]
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, Exception):
            raise answer
        return {"data": {kind: answer}}

    @staticmethod
    def default(kind: str) -> Any:
        if kind == "shop":
            return {
                "id": "gid://shopify/Shop/1",
                "name": "Ridhi Block Print",
                "currencyCode": "USD",
            }
        if kind == "locations":
            return {"nodes": [{"id": "gid://shopify/Location/5", "name": "Jaipur"}]}
        return page([])

    def searches(self, kind: str) -> list[Any]:
        return [v.get("q") for k, _, v in self.asked if k == kind]


def a_product(n: int) -> dict[str, Any]:
    return {
        "id": f"gid://shopify/Product/{n}",
        "title": f"Product {n}",
        "updatedAt": "2026-12-14T11:00:00Z",
    }


def clock(*moments: float) -> Callable[[], float]:
    """Gives the moments in turn, then keeps giving the last."""
    left = list(moments)
    return lambda: left.pop(0) if len(left) > 1 else left[0]


def reader(shop: FakeShopify) -> CatalogReader:
    return CatalogReader(shop, sleep=lambda s: None)


def catalog_run(
    db: FakeDatabase, shop: FakeShopify, now: Callable[[], float] = lambda: NOON
) -> catalog.RunResult:
    return run_catalog(db, reader(shop), "RBP", "test-owner", now=now)


def refunds_run(
    db: FakeDatabase, shop: FakeShopify, now: Callable[[], float] = lambda: NOON
) -> catalog.RunResult:
    return run_refunds(db, reader(shop), "RBP", "test-owner", now=now)


HOURLY = {
    "synced_at": iso(NOON - 60 * MINUTE),
    "since": iso(NOON - 60 * MINUTE),
    "full_at": iso(NOON - 6 * 3600),
    "currency": "USD",
}


# ---- when the catalog is due
@pytest.mark.parametrize(
    ("cursor", "due"),
    [
        ({}, True),  # first run ever
        ({"synced_at": iso(NOON - 55 * MINUTE)}, True),
        ({"synced_at": iso(NOON - 55 * MINUTE + 1)}, False),
        ({"synced_at": iso(NOON - MINUTE), "pass": {"after": "c9"}}, True),  # unfinished full pass
    ],
)
def test_the_catalog_is_due_about_hourly(cursor: dict[str, Any], due: bool) -> None:
    assert catalog_due(cursor, NOON) is due


def test_a_catalog_run_that_is_not_due_asks_shopify_nothing() -> None:
    db, shop = FakeDatabase({"synced_at": iso(NOON - 10 * MINUTE)}), FakeShopify()
    res = catalog_run(db, shop)
    assert res.status == "skipped" and shop.asked == []
    assert db.finish()["p_status"] == "skipped" and db.finish()["p_api_calls"] == 0


def test_a_locked_job_is_left_alone() -> None:
    db, shop = FakeDatabase(locked=True), FakeShopify()
    res = catalog_run(db, shop)
    assert res.status == "skipped" and "locked" in res.note
    assert shop.asked == [] and [fn for fn, _ in db.calls] == ["job_start"]


# ---- an hourly run
def test_an_hourly_run_reads_products_changed_since_the_last_run_minus_ten_minutes() -> None:
    db, shop = FakeDatabase(HOURLY), FakeShopify(products=[page([a_product(1)])])
    catalog_run(db, shop)
    assert shop.searches("products") == [f"updated_at:>='{iso(NOON - 70 * MINUTE)}'"]
    assert "sweep" not in db.kinds()  # only a full pass marks products removed


def test_an_hourly_run_saves_shop_locations_collections_products_then_links() -> None:
    collections = [page([{"id": "c1"}], more=True, end="k1"), page([{"id": "c2"}])]
    db, shop = (
        FakeDatabase(HOURLY),
        FakeShopify(collections=collections, products=[page([a_product(1)])]),
    )
    res = catalog_run(db, shop)
    assert db.kinds() == [
        "shop",
        "location",
        "collection",
        "collection",
        "product",
        "link",
        "attribution",
    ]
    assert res.status == "ok" and res.written == 5
    finish = db.finish()
    assert finish["p_cursor"]["synced_at"] == iso(NOON) and finish["p_cursor"]["since"] == iso(NOON)
    assert finish["p_rows_written"] == 5 and finish["p_api_calls"] == len(shop.asked) == 5
    assert db.saved("product")[0]["variants"] == [] and finish["p_error"] is None


def test_the_store_currency_is_kept_for_the_next_run() -> None:
    shop = FakeShopify(
        shop=[{"id": "s", "currencyCode": "EUR"}],
        products=[page([{**a_product(1), "variants": {"nodes": [{"id": "v", "price": "5"}]}}])],
    )
    db = FakeDatabase(HOURLY)
    catalog_run(db, shop)
    assert db.finish()["p_cursor"]["currency"] == "EUR"
    assert db.saved("product")[0]["variants"][0]["currency"] == "EUR"


# ---- the daily full pass
@pytest.mark.parametrize(("hours", "full"), [(24, True), (23.99, False)])
def test_a_full_pass_starts_a_day_after_the_last(hours: float, full: bool) -> None:
    cursor = {**HOURLY, "full_at": iso(NOON - hours * 3600)}
    db, shop = FakeDatabase(cursor), FakeShopify()
    catalog_run(db, shop)
    assert (shop.searches("products") == [None]) is full


def test_a_full_pass_marks_products_it_did_not_see_as_removed() -> None:
    db = FakeDatabase({})  # first run ever: a full pass
    shop = FakeShopify(products=[page([a_product(1)], more=True, end="p1"), page([a_product(2)])])
    res = catalog_run(db, shop)
    assert shop.searches("products") == [None, None]
    assert db.saved("sweep") == [{"before": iso(NOON)}]
    assert db.kinds().index("sweep") > db.kinds().index("product")
    cursor = db.finish()["p_cursor"]
    assert cursor["full_at"] == iso(NOON) and "pass" not in cursor and res.status == "ok"


def test_a_full_pass_that_runs_out_of_time_carries_on_next_round() -> None:
    db = FakeDatabase({})
    shop = FakeShopify(products=[page([a_product(1)], more=True, end="p1"), page([a_product(2)])])
    # 115 s gone after the first page: no time left of the 60 s
    res = run_catalog(db, reader(shop), "RBP", "o", now=clock(NOON, NOON, NOON + 115))
    cursor = db.finish()["p_cursor"]
    assert res.status == "partial" and cursor["pass"] == {"after": "p1", "started": iso(NOON)}
    assert "synced_at" not in cursor and "sweep" not in db.kinds()

    later = NOON + 5 * MINUTE
    db2 = FakeDatabase(cursor)
    shop2 = FakeShopify(products=[page([a_product(2)])])
    run_catalog(db2, reader(shop2), "RBP", "o", now=lambda: later)
    products_asked = [v for k, _, v in shop2.asked if k == "products"]
    assert products_asked[0]["after"] == "p1"
    assert db2.saved("sweep") == [{"before": iso(NOON)}]  # the pass's own start, not this run's
    assert db2.finish()["p_cursor"]["full_at"] == iso(NOON)
    assert db2.finish()["p_cursor"]["synced_at"] == iso(later)


# ---- one part failing
def test_one_part_failing_does_not_stop_the_others() -> None:
    shop = FakeShopify(
        locations=[RuntimeError("Shopify: Access denied for locations field")],
        products=[page([a_product(1)])],
    )
    db = FakeDatabase(HOURLY)
    res = catalog_run(db, shop)
    assert "product" in db.kinds() and "link" in db.kinds()
    finish = db.finish()
    assert res.status == "partial" and finish["p_status"] == "partial"
    assert finish["p_error"].startswith("locations: Shopify: Access denied")
    assert finish["p_cursor"]["synced_at"] == iso(NOON)  # products were all read


def test_nothing_saved_and_a_failure_is_failed() -> None:
    boom = RuntimeError("Shopify: Internal error. Looks like something went wrong")
    shop = FakeShopify(shop=[boom], locations=[boom], collections=[boom], products=[boom])
    db = FakeDatabase(HOURLY)
    db.rpc = _no_saves(db.rpc)  # type: ignore[method-assign]
    res = catalog_run(db, shop)
    finish = db.finish()
    assert (
        res.status == "failed" and finish["p_error"].count("|") == 4
    )  # shop, locations, collections, products, link
    assert finish["p_cursor"]["synced_at"] == HOURLY["synced_at"]  # tried again next round


def _no_saves(rpc: Callable[[str, dict[str, Any]], Any]) -> Callable[[str, dict[str, Any]], Any]:
    def without(fn: str, args: dict[str, Any]) -> Any:
        if fn == "cat_ingest" and args["p_kind"] in ("link", "attribution"):
            raise RuntimeError("database unreachable")
        return rpc(fn, args)

    return without


def test_a_full_pass_that_fails_is_not_marked_done() -> None:
    shop = FakeShopify(
        products=[page([a_product(1)], more=True, end="p1"), RuntimeError("Shopify: boom")]
    )
    db = FakeDatabase({})
    catalog_run(db, shop)
    cursor = db.finish()["p_cursor"]
    assert cursor["pass"]["after"] == "p1" and "synced_at" not in cursor and "full_at" not in cursor
    assert "sweep" not in db.kinds()


def test_changed_products_fall_back_to_the_last_full_pass() -> None:
    assert (
        changed_products_search({"full_at": "2026-12-14T00:05:00Z"})
        == "updated_at:>='2026-12-13T23:55:00.000Z'"
    )


# ---- the products query
def test_a_too_expensive_products_query_asks_again_with_half_the_page() -> None:
    shop = FakeShopify(
        products=[
            RuntimeError(
                "Shopify: Query cost is 1500, which exceeds the single query max cost limit (1000)."
            ),
            page([]),
        ]
    )
    r = reader(shop)
    r.products(None, None)
    assert [v["n"] for k, _, v in shop.asked] == [25, 12]


def test_refused_stock_or_cost_fields_are_left_out() -> None:
    shop = FakeShopify(
        products=[
            RuntimeError(
                "Shopify: Access denied for inventoryLevels field. Required access: read_inventory"
            ),
            RuntimeError("Shopify: Access denied for unitCost field"),
            page([]),
        ]
    )
    r = reader(shop)
    r.products(None, None)
    last = shop.asked[-1][1]
    assert "inventoryLevels" not in last and "unitCost" not in last and not r.levels and not r.cost
    assert "inventoryLevels" in shop.asked[0][1]


def test_locations_include_amazon_fulfilment() -> None:
    shop = FakeShopify()
    reader(shop).locations()
    query = shop.asked[0][1]
    assert "includeLegacy: true" in query and "fulfillmentService { serviceName }" in query


def test_a_refused_login_is_not_taken_for_a_refused_field() -> None:
    refused = RuntimeError("Shopify 403: the access token for Ridhi was refused or lacks a scope")
    shop = FakeShopify(products=[refused], orders=[refused])
    r = reader(shop)
    with pytest.raises(RuntimeError, match="sync app"):
        r.products(None, None)
    with pytest.raises(RuntimeError, match="sync app"):
        r.refunded_orders("q", None)
    assert len(shop.asked) == 2 and r.levels and r.cost and r.return_parcels


def test_any_other_products_error_is_passed_on() -> None:
    shop = FakeShopify(products=[RuntimeError("Shopify: Field 'nope' doesn't exist")])
    with pytest.raises(RuntimeError, match="nope"):
        reader(shop).products(None, None)


# ---- refunds
@pytest.mark.parametrize(
    ("cursor", "due"),
    [
        ({}, True),
        ({"caught_up_at": iso(NOON - 25 * MINUTE)}, True),
        ({"caught_up_at": iso(NOON - 25 * MINUTE + 1)}, False),
        ({"updated_at": "2026-12-14T11:00:00Z"}, True),  # the last run did not finish
    ],
)
def test_refunds_are_due_every_25_minutes(cursor: dict[str, Any], due: bool) -> None:
    assert refunds_due(cursor, NOON) is due


def test_refunds_search_goes_back_ten_minutes_even_across_midnight() -> None:
    assert refunds_search({"updated_at": "2026-12-01T00:05:00Z"}).startswith(
        "updated_at:>='2026-11-30T23:55:00.000Z' AND ("
    )
    assert refunds_search({}).startswith(
        "updated_at:>='2020-01-01T00:00:00Z' AND (financial_status:refunded"
    )


def test_refunds_and_returns_are_saved_and_the_cursor_moves_page_by_page() -> None:
    order1 = {
        "id": "o1",
        "updatedAt": "2026-12-14T11:10:00Z",
        "refunds": [{"id": "rf1"}],
        "returns": {"nodes": []},
    }
    order2 = {
        "id": "o2",
        "updatedAt": "2026-12-14T11:20:00Z",
        "refunds": [],
        "returns": {"nodes": [{"id": "rt1"}]},
    }
    shop = FakeShopify(orders=[page([order1], more=True, end="e1"), page([order2])])
    db = FakeDatabase({"updated_at": "2026-12-14T11:00:00Z"})
    res = refunds_run(db, shop)
    assert db.kinds() == ["refund", "return"] and res.status == "ok" and res.written == 2
    assert [v["after"] for _, _, v in shop.asked] == [None, "e1"]
    cursor = db.finish()["p_cursor"]
    assert cursor == {"updated_at": "2026-12-14T11:20:00Z", "caught_up_at": iso(NOON)}


def test_refunds_not_due_ask_shopify_nothing() -> None:
    db, shop = FakeDatabase({"caught_up_at": iso(NOON - MINUTE)}), FakeShopify()
    assert refunds_run(db, shop).status == "skipped" and shop.asked == []


def test_refunds_that_run_out_of_time_are_not_caught_up() -> None:
    shop = FakeShopify(
        orders=[page([{"id": "o1", "updatedAt": "2026-12-14T11:10:00Z"}], more=True, end="e1")]
    )
    db = FakeDatabase({"caught_up_at": iso(NOON - 30 * MINUTE)})
    res = run_refunds(db, reader(shop), "RBP", "o", now=clock(NOON, NOON, NOON + 50))
    cursor = db.finish()["p_cursor"]
    assert res.status == "partial" and "caught_up_at" not in cursor
    assert cursor["updated_at"] == "2026-12-14T11:10:00Z"


def test_a_refunds_failure_keeps_the_pages_already_saved() -> None:
    first = page(
        [{"id": "o1", "updatedAt": "2026-12-14T11:10:00Z", "refunds": [{"id": "rf1"}]}],
        more=True,
        end="e1",
    )
    shop = FakeShopify(orders=[first, RuntimeError("Shopify: Internal error")])
    db = FakeDatabase(
        {"updated_at": "2026-12-14T11:00:00Z", "caught_up_at": iso(NOON - 30 * MINUTE)}
    )
    res = refunds_run(db, shop)
    finish = db.finish()
    assert res.status == "partial" and "Internal error" in finish["p_error"]
    assert finish["p_cursor"]["updated_at"] == "2026-12-14T11:10:00Z"
    assert finish["p_cursor"]["caught_up_at"] == iso(NOON - 30 * MINUTE)  # untouched on a failure


def test_refused_return_parcels_are_left_out() -> None:
    shop = FakeShopify(
        orders=[RuntimeError("Shopify: Access denied for reverseFulfillmentOrders field"), page([])]
    )
    r = reader(shop)
    r.refunded_orders("q", None)
    assert (
        "reverseFulfillmentOrders" in shop.asked[0][1]
        and "reverseFulfillmentOrders" not in shop.asked[1][1]
    )


def test_the_refunds_query_asks_for_no_customer_data() -> None:
    shop = FakeShopify(orders=[page([])])
    reader(shop).refunded_orders("q", None)
    query = shop.asked[0][1]
    for word in ("note", "customer", "email", "phone", "address", "name"):
        assert not re.search(rf"\b{word}\b", query), word


# ---- the round and the switch
def test_the_round_runs_only_the_jobs_that_are_switched_on(monkeypatch: pytest.MonkeyPatch) -> None:
    ran: list[tuple[str, str]] = []
    monkeypatch.setattr(catalog, "flowmerce_fills", lambda s: s == catalog.REFUNDS)
    monkeypatch.setattr(catalog, "sync_app", lambda store: store)
    monkeypatch.setattr(catalog, "asker", lambda app: FakeShopify())
    for stream in (catalog.CATALOG, catalog.REFUNDS):
        monkeypatch.setitem(catalog.JOBS, stream, _recorder(stream, ran))
    catalog.run_round(FakeDatabase())
    assert ran == [(catalog.REFUNDS, "RBP"), (catalog.REFUNDS, "CPC")]


def test_nothing_runs_when_both_are_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(catalog, "flowmerce_fills", lambda s: False)
    assert catalog.run_round(FakeDatabase()) == []


def test_a_store_without_keys_is_skipped_and_one_failure_does_not_stop_the_other(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ran: list[tuple[str, str]] = []
    monkeypatch.setattr(catalog, "flowmerce_fills", lambda s: True)
    monkeypatch.setattr(catalog, "sync_app", lambda store: store if store == "CPC" else None)
    monkeypatch.setattr(catalog, "asker", lambda app: FakeShopify())

    def broken(*args: Any, **kwargs: Any) -> catalog.RunResult:
        raise RuntimeError("run log unwritable")

    monkeypatch.setitem(catalog.JOBS, catalog.CATALOG, broken)
    monkeypatch.setitem(catalog.JOBS, catalog.REFUNDS, _recorder(catalog.REFUNDS, ran))
    catalog.run_round(FakeDatabase())
    assert ran == [(catalog.REFUNDS, "CPC")]


def _recorder(stream: str, ran: list[tuple[str, str]]) -> Callable[..., catalog.RunResult]:
    def job(db: Any, reader: Any, store: str, owner: str) -> catalog.RunResult:
        ran.append((stream, store))
        return catalog.RunResult(store, stream, "ok")

    return job


@pytest.mark.parametrize(
    ("fills", "minutes", "new_db", "expected"),
    [
        ({"shopify.catalog"}, "5", True, True),
        ({"shopify.refunds"}, "5", True, True),
        ({"shopify.orders"}, "5", True, False),
        ({"shopify.catalog"}, "0", True, False),
        ({"shopify.catalog"}, "5", False, False),
    ],
)
def test_starts_only_when_switched_on_with_the_new_database(
    monkeypatch: pytest.MonkeyPatch, fills: set[str], minutes: str, new_db: bool, expected: bool
) -> None:
    monkeypatch.setattr(catalog, "flowmerce_fills", lambda s: s in fills)
    monkeypatch.setenv("SYNC_CATALOG_MINUTES", minutes)
    monkeypatch.setattr(catalog, "shipping_config", lambda: type("Cfg", (), {"configured": True})())
    monkeypatch.setattr(catalog, "client", lambda: object())
    monkeypatch.setattr(catalog, "is_new_db", lambda c: new_db)
    assert catalog.should_start() is expected

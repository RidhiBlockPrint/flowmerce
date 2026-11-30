"""Shipping on the new database (SHIPPING_SCHEMA=flowmerce): "Refresh now" asks the shared
Shopify sync to run instead of reading Shopify, the background job only reloads the page, and the
reship signals come from the new tables. No network: Supabase is an httpx.MockTransport."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from tests.unit.shipping.test_shipping import Recorder

from flowmerce.modules.shipping import board, scheduler, service, shopify_source
from flowmerce.modules.shipping.config import ShippingConfig, is_new_db
from flowmerce.modules.shipping.supabase import SupabaseClient, set_client

NEW = ShippingConfig(
    url="https://example.supabase.co", key="k", schema="flowmerce", timeout=5, refresh_minutes=0
)
RBP, CPC = "5e58aef9-939c-4148-a1b5-2b5947cafe3c", "c4b83d98-826d-4234-89c2-67c88e219a2d"


def use_new(routes: dict[str, object]) -> Recorder:
    rec = Recorder(routes)
    set_client(SupabaseClient(NEW, transport=httpx.MockTransport(rec)))
    return rec


@pytest.fixture(autouse=True)
def _reset() -> Any:
    yield
    set_client(None)


def test_the_new_database_is_told_apart_by_the_clients_schema() -> None:
    assert is_new_db(SupabaseClient(NEW)) and not is_new_db(
        SupabaseClient(NEW.__class__(**{**NEW.__dict__, "schema": "ops"}))
    )


def test_refresh_asks_the_shared_shopify_sync_and_never_reads_shopify(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_shopify(*_a: Any, **_k: Any) -> Any:
        pytest.fail("on the new database Flowmerce must not read Shopify itself")

    monkeypatch.setattr(shopify_source, "sync_all", no_shopify)
    rec = use_new({"rpc/refresh_from_tracker": {"mode": "sync_jobs", "jobs_queued": 4}})
    res = service.refresh("ops@x")
    assert res == {"ok": True, "result": {"mode": "sync_jobs", "jobs_queued": 4}, "shopify": []}
    assert [r.url.path for r in rec.requests] == ["/rest/v1/rpc/refresh_from_tracker"]
    assert json.loads(rec.requests[0].content) == {}


def test_the_background_job_only_reloads_the_page(monkeypatch: pytest.MonkeyPatch) -> None:
    use_new({})
    done: list[str] = []

    class Once:
        """Lets the loop start, run one round, then stop."""

        def __init__(self) -> None:
            self.calls = 0
            self.stopped = False

        def wait(self, _seconds: float) -> bool:
            self.calls += 1
            self.stopped = self.calls > 1
            return self.stopped

        def is_set(self) -> bool:
            return self.stopped

    monkeypatch.setattr(scheduler, "_stop", Once())
    monkeypatch.setattr(
        service, "refresh", lambda *_a, **_k: pytest.fail("no Shopify refresh on the new database")
    )
    monkeypatch.setattr(
        board, "snapshot", lambda force=False: done.append(f"snapshot force={force}")
    )
    monkeypatch.setattr(board, "warm", lambda: done.append("warm"))
    scheduler._loop(15)
    assert done == ["snapshot force=True", "warm"]


def test_reship_signals_come_from_the_new_tables() -> None:
    rec = use_new(
        {
            "shipment": [
                {
                    "id": "sh1",
                    "fulfillment": {
                        "tracking_numbers": ["tba123 ", "1Z9"],
                        "fulfillment_line": [{"order_line_id": "l1"}, {"order_line_id": "l2"}],
                    },
                },
                {"id": "sh2", "fulfillment": None},
            ],
            "store": [{"id": RBP, "code": "RBP"}, {"id": CPC, "code": "CPC"}],
            "shop_order": [
                # a replacement that names the order it replaces
                {
                    "external_id": "gid://shopify/Order/7001",
                    "name": "# RBP9366",
                    "store_id": RBP,
                    "src_created_at": "2026-11-24T10:00:00+00:00",
                    "reship_of_order_name": "#RBP8800",
                },
                # names itself: the order says it was reshipped
                {
                    "external_id": "gid://shopify/Order/7002",
                    "name": "# RBP9371",
                    "store_id": RBP,
                    "src_created_at": "2026-11-24T11:00:00+00:00",
                    "reship_of_order_name": "#RBP9371",
                },
                # reshipped, no order named
                {
                    "external_id": "gid://shopify/Order/7003",
                    "name": "#9037",
                    "store_id": CPC,
                    "src_created_at": "2026-11-27T09:00:00+00:00",
                    "reship_of_order_name": None,
                },
            ],
        }
    )
    items, replacements, notes, numbers = board._reship_signals()
    assert items == {"sh1": {"l1", "l2"}} and numbers == {"sh1": {"TBA123", "1Z9"}}
    assert replacements == [
        {
            "id": 7001,
            "name": "# RBP9366",
            "store": "RBP",
            "placed_at": "2026-11-24T10:00:00+00:00",
            "refs": ["8800"],
        }
    ]
    assert notes == {7002, 7003}
    paths = {r.url.path.rsplit("/", 1)[-1] for r in rec.requests}
    assert paths == {"shipment", "store", "shop_order"}  # never the old tracker's order notes
    shop_q = dict(
        rec.params(next(i for i, r in enumerate(rec.requests) if r.url.path.endswith("shop_order")))
    )
    assert shop_q["is_reship"] == "is.true" and shop_q["is_test"] == "is.false"


def test_the_freshness_banner_counts_the_shared_shopify_sync() -> None:
    from datetime import UTC, datetime, timedelta

    now = datetime(2026, 11, 27, 12, tzinfo=UTC)
    feeds = [
        {
            "source": "shopify",
            "kind": "shopify.orders",
            "store": "RBP",
            "last_status": "skipped",
            "last_ok_at": (now - timedelta(minutes=20)).isoformat(),
            "last_error": None,
        },
        {
            "source": "shopify",
            "kind": "shopify.orders",
            "store": "CPC",
            "last_status": "ok",
            "last_ok_at": (now - timedelta(minutes=8)).isoformat(),
            "last_error": None,
        },
        {
            "source": "amazon",
            "kind": "import",
            "store": None,
            "last_status": "ok",
            "last_ok_at": now.isoformat(),
        },
    ]
    snap = board.Snapshot([], feeds, now, {}, {}, [], set(), [], {}, {})
    out = board.freshness(snap, now)
    assert out["state"] == "fresh" and out["message"] == ""
    assert out["lastChecked"].startswith("2026-11-27T11:52")
    assert {s["store"] for s in out["stores"]} == {"RBP", "CPC"}
    old_style = board.freshness(
        board.Snapshot([], feeds[2:], now, {}, {}, [], set(), [], {}, {}), now
    )
    assert (
        old_style["state"] == "no_runs"
    )  # neither the old refresh nor the shared sync: still said


def test_leftover_trial_runs_do_not_hide_the_shared_shopify_sync() -> None:
    """The new database still holds failed 'poll' / 'import' rows from trials of Flowmerce's own
    Shopify read (27 Nov 2026). The banner must follow the shared sync, which ran minutes ago, not
    those leftovers."""
    from datetime import UTC, datetime, timedelta

    now = datetime(2026, 11, 30, 4, 40, tzinfo=UTC)
    ok = (now - timedelta(minutes=8)).isoformat()
    trial = (now - timedelta(days=3)).isoformat()

    def feed(kind: str, store: str | None, status: str, last_ok: str | None, error: str | None):
        return {"source": "shopify", "kind": kind, "store": store, "last_status": status,
                "last_ok_at": last_ok, "last_attempt_at": trial, "last_error": error}

    feeds = [
        feed("shopify.orders", "RBP", "skipped", ok, None),
        feed("shopify.orders", "CPC", "skipped", ok, None),
        feed("poll", "RBP", "failed", None, "Supabase error 404: operator does not exist"),
        feed("poll", "CPC", "failed", None, "Supabase error 404: operator does not exist"),
        feed("import", None, "failed", None, "The Flowmerce tables are not set up in Supabase yet"),
    ]
    out = board.freshness(board.Snapshot([], feeds, now, {}, {}, [], set(), [], {}, {}), now)
    assert out["state"] == "fresh" and out["message"] == ""
    assert out["lastChecked"] == "2026-11-30T04:32:00Z"
    stores = [(s["store"], s["status"], s["error"]) for s in out["stores"]]
    assert stores == [("RBP", "skipped", ""), ("CPC", "skipped", "")]


def _run_log(running: list[dict[str, Any]]) -> tuple[Recorder, list[str]]:
    """sync_runs: GET answers `running`, POST adds a run with a uuid id, PATCH is recorded."""
    seen: list[str] = []

    def route(request: httpx.Request) -> httpx.Response:
        seen.append(request.method)
        if request.method == "GET":
            return httpx.Response(200, json=running)
        if request.method == "POST":
            return httpx.Response(201, json=[{"id": "2d7f1135-b809-499d-89de-b5583f95c31d"}])
        return httpx.Response(204)

    return use_new({"sync_runs": route}), seen


def test_a_fedex_check_on_the_new_database_takes_a_text_id_and_closes_stuck_runs() -> None:
    from flowmerce.modules.shipping import fedex
    from flowmerce.modules.shipping.supabase import client

    rec, seen = _run_log([])
    assert fedex._begin(client(), "job:fedex") == "2d7f1135-b809-499d-89de-b5583f95c31d"
    assert seen == ["PATCH", "GET", "POST"]  # stuck runs closed first, then none running: a new run
    closed = dict(rec.params(0))
    assert closed["status"] == "eq.running" and closed["started_at"].startswith("lt.")
    _, seen = _run_log([{"id": "another"}])
    assert fedex._begin(client(), "job:fedex") is None and seen == ["PATCH", "GET"]

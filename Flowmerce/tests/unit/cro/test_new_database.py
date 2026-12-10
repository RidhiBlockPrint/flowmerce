"""CRO on the new database (SHIPPING_SCHEMA=flowmerce): the data layer reads and writes the
`flowmerce` tables (shop_order, order_line, sync_job, setting, cro_*) and hands the rest of CRO the
old row shapes. No network: Supabase is an httpx.MockTransport that records every request.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from tests.fixtures.seo import local_client

from flowmerce.modules.cro import alarms, config, data, service, shopify, sync
from flowmerce.modules.cro.config import set_cro_client
from flowmerce.modules.shipping.config import ShippingConfig
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

CFG = ShippingConfig("https://example.supabase.co", "service-key", "flowmerce", 5, 0)
NOW = datetime(2026, 11, 19, 12, tzinfo=UTC)
STORE_ID = "5e58aef9-939c-4148-a1b5-2b5947cafe3c"
WORKSPACE_ID = "d4073f80-2226-42a5-986b-189ff6bcebb5"
STORE = {
    "id": STORE_ID,
    "workspace_id": WORKSPACE_ID,
    "code": "RBP",
    "timezone": "America/New_York",
}
NEW_ID = "0b6f7c1e-5a0d-4d8e-9a43-3f1c2b9d7e55"
RULE_ID = "7d1b0c2a-1111-4c3e-8f00-aa00bb11cc22"


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    data.forget_snapshots()
    data._first.clear()
    yield
    data.forget_snapshots()
    data._first.clear()
    set_cro_client(None)


class FakeDb:
    """PostgREST in schema `flowmerce`. GET answers `tables[table]` (filters are not applied: the
    tests check the request instead); POST returns the body with an id; PATCH and DELETE return
    `changed[table]`. `refuse[table]` = (status, Postgres code) refuses POSTs to that table."""

    def __init__(
        self,
        tables: dict[str, list[dict[str, Any]]] | None = None,
        changed: dict[str, list[dict[str, Any]]] | None = None,
        refuse: dict[str, tuple[int, str]] | None = None,
    ) -> None:
        self.tables = {"store": [STORE], **(tables or {})}
        self.changed = changed or {}
        self.refuse = refuse or {}
        self.calls: list[tuple[str, str, list[tuple[str, str]], Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Accept-Profile"] == "flowmerce"
        table = request.url.path.rsplit("/", 1)[-1]
        params = list(request.url.params.multi_items())
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, table, params, body))
        if request.method == "GET":
            rows = self.tables.get(table, [])
            return httpx.Response(200, json=rows, headers={"content-range": f"*/{len(rows)}"})
        if request.method == "POST" and table in self.refuse:
            status, code = self.refuse[table]
            return httpx.Response(status, json={"code": code, "message": "refused"})
        if request.method == "POST":
            return httpx.Response(201, json=[{"id": NEW_ID, **body}])
        return httpx.Response(200, json=self.changed.get(table, []))

    def client(self) -> SupabaseClient:
        return SupabaseClient(CFG, transport=httpx.MockTransport(self))

    def sent(self, method: str, table: str) -> list[tuple[list[tuple[str, str]], Any]]:
        return [(p, b) for m, t, p, b in self.calls if m == method and t == table]

    def writes(self) -> list[tuple[str, str]]:
        return [(m, t) for m, t, _, _ in self.calls if m != "GET"]


# ------------------------------------------------------------------------------------------ config
def test_cro_uses_the_flowmerce_schema_only_on_the_new_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SHIPPING_SCHEMA", "flowmerce")
    assert config.cro_schema() == "flowmerce"
    monkeypatch.setenv("SHIPPING_SCHEMA", "ops")  # the live app: the old `cro` schema stays
    assert config.cro_schema() == "cro"
    assert config.is_new_db(FakeDb().client())
    old = SupabaseClient(ShippingConfig("https://x", "k", "cro", 5, 0))
    assert not config.is_new_db(old)


def test_an_unknown_store_code_is_explained() -> None:
    fake = FakeDb({"store": []})
    with pytest.raises(SupabaseError) as e:
        data.store_row("RBP", fake.client())
    assert e.value.state == "not_found" and "flowmerce.store" in e.value.message


# ------------------------------------------------------------------------------------------ orders
def _order(gid: int, placed: str, **kw: Any) -> dict[str, Any]:
    return {
        "external_id": f"gid://shopify/Order/{gid}",
        "name": f"#{gid}",
        "src_created_at": placed,
        "cancelled_at": None,
        "financial_status": "PARTIALLY_REFUNDED",
        "currency": "USD",
        "total": "79.99",
        "subtotal": "79.99",
        "discounts": "0.00",
        "shipping": "0.00",
        "tax": "0.00",
        "total_refunded": "8.00",
        **kw,
    }


def _line(line: int, order: int, placed: str, **kw: Any) -> dict[str, Any]:
    return {
        "external_id": f"gid://shopify/LineItem/{line}",
        "product_external_id": "gid://shopify/Product/555",
        "title": "Quilt",
        "product_type": None,
        "tags": ["bedding", "cotton"],
        "quantity": 2,
        "unit_price": "39.99",
        "shop_order": {"external_id": f"gid://shopify/Order/{order}", "src_created_at": placed},
        **kw,
    }


def test_snapshot_reads_shop_order_and_order_line() -> None:
    fake = FakeDb(
        {
            "shop_order": [
                _order(11, "2026-11-18T10:00:00+00:00"),
                _order(12, "2026-11-18T11:00:00+00:00", cancelled_at="2026-11-18T12:00:00+00:00"),
                _order(0, "2026-11-18T11:00:00+00:00", external_id="not-a-shopify-id"),
            ],
            "order_line": [
                _line(2, 12, "2026-11-18T11:00:00+00:00", product_external_id=None, tags=[]),
                _line(1, 11, "2026-11-18T10:00:00+00:00"),
            ],
        }
    )
    snap = data.load_snapshot("RBP", now=NOW, c=fake.client())
    assert [o.id for o in snap.orders] == [11, 12]  # a row without a Shopify number is left out
    first = snap.orders[0]
    assert (first.refunded, first.total, first.financial_status) == (
        8.0,
        79.99,
        "partially_refunded",
    )
    assert snap.orders[1].cancelled_at is not None
    assert [ln.order_id for ln in snap.lines] == [11, 12]  # sorted by when the order was placed
    assert snap.lines[0].product_id == 555 and snap.lines[0].tags == "bedding, cotton"
    assert snap.lines[1].product_id is None and snap.lines[1].tags == ""
    # the new tables, this store's uuid, no test orders; never the old copy
    orders_q = dict(fake.sent("GET", "shop_order")[0][0])
    assert orders_q["store_id"] == f"eq.{STORE_ID}" and orders_q["is_test"] == "is.false"
    assert orders_q["src_created_at"].startswith("gte.2026-09-17")
    lines_q = dict(fake.sent("GET", "order_line")[0][0])
    assert "shop_order!inner(" in lines_q["select"]
    assert lines_q["shop_order.is_test"] == "is.false"
    assert lines_q["shop_order.src_created_at"].startswith("gte.2026-09-17")
    assert {t for _, t, _, _ in fake.calls} == {"store", "shop_order", "order_line"}
    assert fake.writes() == []


def test_first_order_day_reads_shop_order() -> None:
    fake = FakeDb({"shop_order": [{"src_created_at": "2025-12-28T16:15:28+00:00"}]})
    assert data.first_order_day("RBP", fake.client()) == "2025-12-28"
    assert dict(fake.sent("GET", "shop_order")[0][0])["order"] == "src_created_at.asc"


# ------------------------------------------------------------------------------------------ sync
def test_sync_copies_nothing_and_takes_no_lock() -> None:
    fake = FakeDb()

    def no_shopify(*_a: Any, **_k: Any) -> Any:
        pytest.fail("the shared Shopify sync fills the orders: CRO must not read Shopify")

    res = sync.sync_store("RBP", c=fake.client(), gql=no_shopify, now=NOW)
    assert res["state"] == "ok" and res["orders_written"] == 0 and "shared" in res["message"]
    assert fake.calls == []  # no lock, no order write, no run row


def _jobs(back_done: bool = True, locked_until: str | None = None) -> list[dict[str, Any]]:
    return [
        {
            "id": "job-incremental",
            "mode": "incremental",
            "cursor": {"updated_at": "2026-11-19T11:46:58Z"},
            "locked_until": locked_until,
            "last_run_at": "2026-11-19T11:47:05+00:00",
            "last_ok_at": "2026-11-19T11:47:08+00:00",
        },
        {
            "id": "job-backfill",
            "mode": "backfill",
            "cursor": {"done": True} if back_done else {"before": "2026-01-01T00:00:00Z"},
        },
    ]


def test_sync_state_comes_from_the_shared_shopify_sync() -> None:
    run = {"status": "ok", "finished_at": "2026-11-19T11:47:08+00:00", "rows_written": 4}
    fake = FakeDb({"sync_job": _jobs(), "sync_run": [run]})
    state = data.sync_state("RBP", fake.client())
    assert state is not None
    assert state["cursor"] == "2026-11-19T11:46:58Z" and state["last_status"] == "ok"
    assert state["last_run_at"] == "2026-11-19T11:47:08+00:00" and state["last_orders"] == 4
    assert state["running_since"] is None
    assert service.order_data_state(state)["first_load_complete"] is True
    job_q = dict(fake.sent("GET", "sync_job")[0][0])
    assert job_q["stream"] == "eq.shopify.orders" and job_q["store_id"] == f"eq.{STORE_ID}"
    run_q = dict(fake.sent("GET", "sync_run")[0][0])
    assert run_q["sync_job_id"] == "eq.job-incremental" and run_q["order"] == "started_at.desc"
    # product alarms trust it while it is recent
    assert alarms._fresh(state, datetime(2026, 11, 19, 12, 20, tzinfo=UTC))
    assert not alarms._fresh(state, datetime(2026, 11, 19, 13, 0, tzinfo=UTC))


def test_sync_state_while_the_first_load_runs_or_after_a_failure() -> None:
    loading = FakeDb({"sync_job": _jobs(back_done=False, locked_until="2999-01-01T00:00:00Z")})
    state = data.sync_state("RBP", loading.client())
    assert state is not None and state["cursor"] is None and state["running_since"]
    assert service.order_data_state(state)["first_load_complete"] is False
    run = {"status": "failed", "finished_at": "2026-11-19T11:47:08+00:00", "error": "Shopify 503"}
    failed = FakeDb({"sync_job": _jobs(), "sync_run": [run]})
    state = data.sync_state("RBP", failed.client())
    assert state is not None and state["last_status"] == "failed"
    assert "Shopify 503" in service.order_data_state(state)["note"]
    assert data.sync_state("RBP", FakeDb({"sync_job": []}).client()) is None


# ----------------------------------------------------------------------------------------- settings
def test_settings_are_setting_rows() -> None:
    assert data.alarms_enabled("RBP", FakeDb().client()) is True  # no row: alarms on
    off = FakeDb({"setting": [{"value": False}]})
    assert data.alarms_enabled("RBP", off.client()) is False
    assert dict(off.sent("GET", "setting")[0][0])["key"] == "eq.cro_alarms_enabled"
    assert data.free_shipping("RBP", FakeDb({"setting": [{"value": 99}]}).client()) == 99.0
    assert data.free_shipping("RBP", FakeDb().client()) is None

    fresh = FakeDb()  # nothing to update: a row is added, with workspace and store
    data.set_alarms_enabled("RBP", False, "Asha", fresh.client())
    (_, body) = fresh.sent("POST", "setting")[0]
    assert body == {
        "workspace_id": WORKSPACE_ID,
        "store_id": STORE_ID,
        "key": "cro_alarms_enabled",
        "value": False,
    }
    existing = FakeDb(changed={"setting": [{"id": NEW_ID}]})
    data.set_free_shipping("RBP", 75.0, "Asha", existing.client())
    assert existing.writes() == [("PATCH", "setting")]
    assert existing.sent("PATCH", "setting")[0][1] == {"value": 75.0}
    cleared = FakeDb()
    data.set_free_shipping("RBP", None, "Asha", cleared.client())
    (params, _) = cleared.sent("DELETE", "setting")[0]
    assert ("key", "eq.cro_free_shipping_threshold") in params


# ------------------------------------------------------------------------------------------ rules
def test_alarm_rules_map_to_cro_alarm_rule() -> None:
    rows = [
        {
            "id": RULE_ID,
            "code": "cvr_drop",
            "description": "Conversion rate drop 20%",
            "threshold": 20,
            "product_keyword": None,
            "is_active": True,
        },
        {
            "id": NEW_ID,
            "code": "no_product_orders:quilt",
            "description": "No quilt orders",
            "threshold": 12,
            "product_keyword": "Quilt",
            "is_active": True,
        },
        {"id": "x", "code": "bounce_spike", "description": "Another tool's rule", "threshold": 5},
    ]
    rules = data.alarm_rules("RBP", FakeDb({"cro_alarm_rule": rows}).client())
    assert [(r["kind"], r["title"]) for r in rules] == [
        ("cvr_drop", "Conversion rate drop 20%"),
        ("no_product_orders", "No quilt orders"),
    ]
    assert rules[0]["id"] == RULE_ID and rules[0]["store"] == "RBP"

    fake = FakeDb()
    made = data.create_rule(
        {
            "store": "RBP",
            "kind": "no_product_orders",
            "title": "No quilt orders",
            "threshold": 12,
            "product_keyword": " Quilt ",
            "is_active": True,
            "updated_by": "Asha",
        },
        fake.client(),
    )
    (_, body) = fake.sent("POST", "cro_alarm_rule")[0]
    assert body["code"] == "no_product_orders:quilt" and body["description"] == "No quilt orders"
    assert (body["metric"], body["comparison"]) == ("hours_since_product_order", "above")
    assert body["workspace_id"] == WORKSPACE_ID and body["store_id"] == STORE_ID
    assert made["kind"] == "no_product_orders" and made["id"] == NEW_ID

    fake = FakeDb()
    data.update_rule("RBP", RULE_ID, {"product_keyword": "Rug", "title": "No rugs"}, fake.client())
    (params, body) = fake.sent("PATCH", "cro_alarm_rule")[0]
    assert ("store_id", f"eq.{STORE_ID}") in params and ("id", f"eq.{RULE_ID}") in params
    assert body["code"] == "no_product_orders:rug" and body["description"] == "No rugs"
    assert "updated_at" in body and "title" not in body

    fake = FakeDb()
    assert data.alarm_rule("RBP", "12", fake.client()) is None  # not a uuid: no request
    assert fake.calls == []


def test_a_rule_with_a_text_id_is_checked_and_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    checked: list[Any] = []
    monkeypatch.setattr(
        data, "sync_state", lambda _s: {"last_status": "ok", "last_run_at": NOW.isoformat()}
    )
    monkeypatch.setattr(data, "snapshot", lambda _s: data.Snapshot("RBP", (), (), NOW, NOW))
    monkeypatch.setattr(data, "open_alert", lambda rid: None)
    monkeypatch.setattr(data, "mark_checked", lambda rid, at: checked.append(rid))
    rule = {
        "id": RULE_ID,
        "kind": "no_product_orders",
        "is_active": True,
        "product_keyword": "quilt",
        "threshold": 12,
    }
    out = alarms.check_rule(rule, "RBP", date(2026, 11, 19), NOW)
    assert out["status"] == "no_matching_orders" and checked == [RULE_ID]


# ------------------------------------------------------------------------------------------ alerts
def test_alerts_map_to_cro_alert() -> None:
    fake = FakeDb()
    made = data.insert_alert(
        {
            "rule_id": RULE_ID,
            "store": "RBP",
            "period_date": None,
            "message": "No quilt orders",
            "details": {"hours_elapsed": 13},
        },
        fake.client(),
    )
    (_, body) = fake.sent("POST", "cro_alert")[0]
    assert body["dedupe_key"] == f"rule:{RULE_ID}" and body["title"] == "No quilt orders"
    assert body["severity"] == "warning" and body["store_id"] == STORE_ID
    assert made is not None and made["message"] == "No quilt orders"

    # a conversion-rate drop: one alert per rule and day, even after the first was resolved
    seen = FakeDb({"cro_alert": [{"id": NEW_ID}]})
    row = {"rule_id": RULE_ID, "store": "RBP", "period_date": "2026-11-18", "message": "Drop"}
    assert data.insert_alert(row, seen.client()) is None
    assert seen.writes() == []
    # one open alert per rule: the database refuses a second
    refused = FakeDb(refuse={"cro_alert": (409, "23505")})
    assert data.insert_alert({**row, "period_date": None}, refused.client()) is None

    opened = {
        "id": NEW_ID,
        "store_id": STORE_ID,
        "rule_id": RULE_ID,
        "title": "Drop",
        "opened_at": "2026-11-19T08:00:00+00:00",
        "resolved_at": None,
        "period_date": None,
    }
    listed = data.alerts("RBP", 50, FakeDb({"cro_alert": [opened]}).client())
    assert listed[0]["triggered_at"] == "2026-11-19T08:00:00+00:00"
    assert listed[0]["message"] == "Drop" and listed[0]["store"] == "RBP"
    open_q = FakeDb({"cro_alert": [opened]})
    assert data.open_alert(RULE_ID, open_q.client()) is not None
    assert ("status", "in.(open,acknowledged,snoozed)") in open_q.sent("GET", "cro_alert")[0][0]

    fake = FakeDb()
    data.resolve_alert(NEW_ID, NOW, fake.client())
    (params, body) = fake.sent("PATCH", "cro_alert")[0]
    assert body == {"status": "resolved", "resolved_at": NOW.isoformat()}
    assert ("status", "in.(open,acknowledged,snoozed)") in params


# --------------------------------------------------------------------------------------- change log
def test_change_log_days_follow_the_store_timezone() -> None:
    fake = FakeDb()
    entry = data.add_change(
        {
            "store": "RBP",
            "entry_date": "2026-11-19",
            "change": "New theme",
            "area": "theme",
            "owner": "Ravi",
            "created_by": "asha@example.com",
        },
        fake.client(),
    )
    (_, body) = fake.sent("POST", "cro_change_log")[0]
    assert body["changed_at"] == "2026-11-19T12:00:00-05:00"  # noon in New York
    assert body["description"] == "New theme" and body["owner"] == "Ravi"
    assert "created_by" not in body  # a user id (uuid) in the new design, not a name
    assert entry["entry_date"] == "2026-11-19" and entry["change"] == "New theme"

    rows = [
        {
            "id": NEW_ID,
            "changed_at": "2026-11-20T03:00:00+00:00",
            "description": "Sale",
            "area": "promo",
            "owner": None,
        }
    ]
    fake = FakeDb({"cro_change_log": rows})
    out = data.change_log("RBP", "2026-11-01", fake.client())
    assert out[0]["entry_date"] == "2026-11-19"  # 03:00 UTC is still the 19th in New York
    assert out[0]["change"] == "Sale" and out[0]["store"] == "RBP"
    assert ("changed_at", "gte.2026-11-01T00:00:00-04:00") in fake.sent("GET", "cro_change_log")[0][
        0
    ]

    gone = FakeDb(changed={"cro_change_log": [{"id": NEW_ID}]})
    assert data.delete_change("RBP", NEW_ID, gone.client()) is True
    (params, _) = gone.sent("DELETE", "cro_change_log")[0]
    assert ("store_id", f"eq.{STORE_ID}") in params
    assert data.delete_change("RBP", NEW_ID, FakeDb().client()) is False  # nothing matched
    not_uuid = FakeDb()
    assert data.delete_change("RBP", 12, not_uuid.client()) is False and not_uuid.calls == []


# ---------------------------------------------------------------------------------- recommendations
def test_recommendation_statuses_use_the_new_names() -> None:
    rows = [
        {
            "code": "landing_fix:/collections/quilts",
            "status": "dismissed",
            "status_at": "2026-11-19T08:00:00+00:00",
        },
        {"code": "pay", "status": "new"},
    ]
    out = data.rec_statuses("RBP", FakeDb({"cro_recommendation": rows}).client())
    assert out["landing_fix:/collections/quilts"]["status"] == "ignored"
    assert out["pay"]["status"] == "open"

    existing = FakeDb(changed={"cro_recommendation": [{"id": NEW_ID}]})
    data.set_rec_status("RBP", "pay", "ignored", "Asha", existing.client())
    assert existing.writes() == [("PATCH", "cro_recommendation")]
    assert existing.sent("PATCH", "cro_recommendation")[0][1]["status"] == "dismissed"
    fresh = FakeDb()
    data.set_rec_status("RBP", "pay", "done", "Asha", fresh.client())
    (_, body) = fresh.sent("POST", "cro_recommendation")[0]
    assert body["code"] == "pay" and body["title"] == "pay" and body["status"] == "done"
    assert body["workspace_id"] == WORKSPACE_ID


def test_action_owners_and_due_dates_live_on_cro_recommendation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(data, "owner_columns_missing", False)
    rows = [
        {"code": "pay", "status": "in_progress", "owner": "Design team", "due_date": "2026-12-10"}
    ]
    db = FakeDb({"cro_recommendation": rows})
    out = data.rec_statuses("RBP", db.client())
    assert out["pay"]["owner"] == "Design team" and out["pay"]["due_date"] == "2026-12-10"
    (params, _) = db.sent("GET", "cro_recommendation")[0]
    assert ("select", "code,status,status_at,owner,due_date") in params

    existing = FakeDb(changed={"cro_recommendation": [{"id": NEW_ID}]})
    data.set_rec_owner("RBP", "pay", "Ads", "2026-12-12", "Asha", existing.client())
    assert existing.writes() == [("PATCH", "cro_recommendation")]
    (params, body) = existing.sent("PATCH", "cro_recommendation")[0]
    assert body == {"owner": "Ads", "due_date": "2026-12-12"} and ("code", "eq.pay") in params

    fresh = FakeDb()  # no row yet: one is added, still open
    data.set_rec_owner("RBP", "pay", "Ads", None, "Asha", fresh.client())
    (_, body) = fresh.sent("POST", "cro_recommendation")[0]
    assert body["status"] == "new" and body["owner"] == "Ads" and body["store_id"] == STORE_ID
    assert fresh.sent("POST", "recommendation_status") == []  # never the old table


def test_saving_an_owner_before_the_sql_says_which_file_to_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(data, "owner_columns_missing", False)
    db = FakeDb(refuse={"cro_recommendation": (400, "PGRST204")})
    with pytest.raises(SupabaseError) as e:
        data.set_rec_owner("RBP", "pay", "Ads", None, "Asha", db.client())
    assert e.value.state == "schema_missing" and "main_catch_up.sql" in e.value.message


# -------------------------------------------------------------------------------------- experiments
def test_experiments_map_to_cro_experiment() -> None:
    fields = {
        "name": "Bigger photos",
        "hypothesis": "More add to carts",
        "metric": "added_to_cart_rate",
        "page_path": "/products/quilt",
        "start_date": "2026-11-10",
        "end_date": None,
        "owner": "Ravi",
        "rec_key": "landing_fix:/products/quilt",
    }
    fake = FakeDb()
    made = data.add_experiment({**fields, "store": "RBP", "created_by": "asha"}, fake.client())
    (_, body) = fake.sent("POST", "cro_experiment")[0]
    assert body["primary_metric"] == "atc_rate" and body["status"] == "running"
    assert body["started_at"] == "2026-11-10T12:00:00-05:00" and body["ended_at"] is None
    assert "created_by" not in body and "store" not in body
    assert made["metric"] == "added_to_cart_rate" and made["start_date"] == "2026-11-10"
    assert made["end_date"] is None and made["name"] == "Bigger photos"

    fake = FakeDb()
    data.update_experiment("RBP", NEW_ID, {**fields, "end_date": "2026-11-17"}, fake.client())
    (_, body) = fake.sent("PATCH", "cro_experiment")[0]
    assert body["status"] == "concluded" and body["ended_at"] == "2026-11-17T12:00:00-05:00"

    refused = FakeDb(refuse={"cro_experiment": (400, "23514")})
    with pytest.raises(SupabaseError) as e:
        data.add_experiment({**fields, "metric": "aov", "store": "RBP"}, refused.client())
    assert "cro_experiment_aov.sql" in e.value.message

    rows = [
        {
            "id": NEW_ID,
            "name": "A",
            "hypothesis": "h",
            "primary_metric": "conversion_rate",
            "started_at": "2026-11-10T17:00:00+00:00",
            "ended_at": None,
        },
        {
            "id": "b",
            "hypothesis": "proposed by another tool",
            "primary_metric": "checkout_rate",
            "started_at": "2026-11-01T17:00:00+00:00",
        },
        {
            "id": "c",
            "name": "No start",
            "hypothesis": "h",
            "primary_metric": "conversion_rate",
            "started_at": None,
        },
    ]
    listed = data.experiments("RBP", FakeDb({"cro_experiment": rows}).client())
    assert [x["id"] for x in listed] == [NEW_ID]  # only what CRO can show
    assert listed[0]["start_date"] == "2026-11-10"


# ----------------------------------------------------------------------------------------- timezone
def test_timezone_fallback_reads_flowmerce_store() -> None:
    assert data.db_timezone("RBP", FakeDb().client()) == "America/New_York"


def test_the_store_timezone_comes_from_the_database_not_shopify(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Owner, 10 Dec 2026: a page request never asks Shopify. Phoenix is Cotton Print Club's own
    zone, corrected in flowmerce.store on 10 Dec, and it does not change its clocks."""
    phoenix = {**STORE, "code": "CPC", "timezone": "America/Phoenix"}
    fake = FakeDb({"store": [phoenix]})
    set_cro_client(fake.client())
    monkeypatch.setattr(
        shopify, "gql_for", lambda *a, **k: pytest.fail("a page must not ask Shopify")
    )
    assert data.store_zone("CPC") == ZoneInfo("America/Phoenix")
    assert service.store_timezone("CPC") == ZoneInfo("America/Phoenix")
    summer = datetime(2026, 7, 1, 2, 30, tzinfo=UTC)  # 19:30 the day before, in Phoenix
    assert summer.astimezone(service.store_timezone("CPC")).date() == date(2026, 6, 30)


def test_a_store_without_a_timezone_falls_back_to_utc() -> None:
    no_zone = {k: v for k, v in STORE.items() if k != "timezone"}
    set_cro_client(FakeDb({"store": [no_zone]}).client())
    assert data.store_zone("RBP") == ZoneInfo("UTC")


@pytest.mark.parametrize("stored", ["", "Not/A_Zone", "../x"])
def test_a_blank_or_unknown_timezone_falls_back_to_utc(stored: str) -> None:
    set_cro_client(FakeDb({"store": [{**STORE, "timezone": stored}]}).client())
    assert data.store_zone("RBP") == ZoneInfo("UTC")


# ------------------------------------------------------------------------------------------ routes
@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> Any:
    from flowmerce.modules.seo.app import create_app

    monkeypatch.setattr(service, "store_timezone", lambda _s: ZoneInfo("UTC"))
    set_cro_client(SupabaseClient(ShippingConfig("", "", "cro", 5, 0)))
    yield create_app()
    set_cro_client(None)


def test_routes_take_text_ids(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Any] = []

    def delete_change(_brand: str, entry_id: Any) -> bool:
        seen.append(entry_id)
        return entry_id != "missing"

    monkeypatch.setattr(service, "delete_change", delete_change)
    c = local_client(app)
    headers = {"X-Requested-With": "blog-ops"}
    r = c.delete(f"/api/cro/change-log/{NEW_ID}?brand=ridhi", headers=headers)
    assert r.status_code == 200 and r.json() == {"deleted": NEW_ID}
    r = c.delete("/api/cro/change-log/12?brand=ridhi", headers=headers)
    assert r.status_code == 200 and r.json() == {"deleted": 12}  # the old schema's number ids
    r = c.delete("/api/cro/change-log/missing?brand=ridhi", headers=headers)
    assert r.status_code == 404
    assert seen == [NEW_ID, 12, "missing"]


# ------------------------------------------------------------------------------- product list
GID = "gid://shopify/Product/"


def catalog_db() -> FakeDb:
    return FakeDb(
        {
            "product": [
                {"id": "p1", "external_id": f"{GID}101", "title": "Taupe Quilt", "handle": "taupe",
                 "product_type": "Quilt",
                 "variant": [{"price": "97.99", "removed_at": None},
                             {"price": "84.50", "removed_at": None},
                             {"price": "12.00", "removed_at": "2026-12-01T00:00:00Z"},
                             {"price": "n/a", "removed_at": None}]},
                {"id": "p2", "external_id": f"{GID}102", "title": "Napkins", "handle": None,
                 "product_type": None, "variant": []},
                {"id": "p3", "external_id": "not-a-shopify-id", "title": "Odd", "variant": []},
            ]
        }
    )  # fmt: skip


@pytest.fixture
def no_catalog_kept() -> Iterator[None]:
    data._catalogs.clear()
    yield
    data._catalogs.clear()


@pytest.mark.usefixtures("no_catalog_kept")
def test_the_product_list_comes_from_the_database_by_shopify_number() -> None:
    fake = catalog_db()
    got = data.product_catalog("RBP", fake.client())
    assert got == {
        101: {"title": "Taupe Quilt", "handle": "taupe", "product_type": "Quilt", "price": 84.5},
        102: {"title": "Napkins", "handle": None, "product_type": "", "price": None},
    }  # the removed $12 variant is not the "from" price; an id that is not Shopify's is left out
    ((params, _),) = fake.sent("GET", "product")
    assert ("store_id", f"eq.{STORE_ID}") in params and ("removed_at", "is.null") in params


@pytest.mark.usefixtures("no_catalog_kept")
def test_the_product_list_is_read_once_then_refreshed_before_it_runs_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = catalog_db()
    clock = [1000.0]
    monkeypatch.setattr(data.time, "monotonic", lambda: clock[0])
    assert data.warm_catalog("RBP", fake.client()) is True
    data.product_catalog("RBP", fake.client())  # a page: served from memory
    assert data.warm_catalog("RBP", fake.client()) is False  # fresh: kept
    assert len(fake.sent("GET", "product")) == 1
    clock[0] += data.CATALOG_SECONDS - data.CATALOG_REFRESH_LEFT + 1
    assert data.warm_catalog("RBP", fake.client()) is True  # under half an hour left
    assert len(fake.sent("GET", "product")) == 2


@pytest.mark.usefixtures("no_catalog_kept")
def test_the_old_database_has_no_product_list() -> None:
    old = SupabaseClient(ShippingConfig("https://x", "k", "cro", 5, 0))
    with pytest.raises(SupabaseError) as e:
        data.product_catalog("RBP", old)
    assert e.value.state == "not_found"

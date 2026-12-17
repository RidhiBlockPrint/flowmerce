"""Ads on the new database (SHIPPING_SCHEMA=flowmerce): the data layer reads the new design's tables
and saves and adds up through the ads_* functions of new-database-sql/ads_functions.sql, handing the
rest of Ads the old row shapes. No network: Supabase is an httpx.MockTransport that records every
request.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import httpx
import pytest

from flowmerce.modules.ads import config, data
from flowmerce.modules.shipping.config import ShippingConfig
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

CFG = ShippingConfig("https://example.supabase.co", "service-key", "flowmerce", 5, 0)
OLD = ShippingConfig("https://example.supabase.co", "service-key", "ads", 5, 0)
STORE_ID = "5e58aef9-939c-4148-a1b5-2b5947cafe3c"
WORKSPACE_ID = "d4073f80-2226-42a5-986b-189ff6bcebb5"
STORE = {"id": STORE_ID, "workspace_id": WORKSPACE_ID, "code": "RBP"}
ACCOUNT_ID = "a1b2c3d4-0000-4000-8000-000000000001"
CONN_ID = "c0c0c0c0-0000-4000-8000-000000000002"
NOW = datetime(2026, 11, 27, 10, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    data.forget()
    yield
    data.forget()


class FakeDb:
    """PostgREST in schema `flowmerce`. GET answers `tables[table]` (filters are not applied: the
    tests check the request instead); a function call answers `rpc[name]`; POST to a table returns
    the body with ids; PATCH and DELETE return `changed[table]`."""

    def __init__(
        self,
        tables: dict[str, list[dict[str, Any]]] | None = None,
        rpc: dict[str, Any] | None = None,
        changed: dict[str, list[dict[str, Any]]] | None = None,
        schema: str = "flowmerce",
    ) -> None:
        self.tables = {"store": [STORE], "ads_account": [{"id": ACCOUNT_ID}], **(tables or {})}
        self.rpc = rpc or {}
        self.changed = changed or {}
        self.schema = schema
        self.calls: list[tuple[str, str, list[tuple[str, str]], Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Accept-Profile"] == self.schema
        path = request.url.path
        name = path.rsplit("/", 1)[-1]
        params = list(request.url.params.multi_items())
        body = json.loads(request.content) if request.content else None
        kind = "RPC" if "/rpc/" in path else request.method
        self.calls.append((kind, name, params, body))
        if kind == "RPC":
            return httpx.Response(200, json=self.rpc.get(name))
        if request.method == "GET":
            rows = self.tables.get(name, [])
            return httpx.Response(200, json=rows, headers={"content-range": f"*/{len(rows)}"})
        if request.method == "POST":
            new_id = CONN_ID if name == "connection" else ACCOUNT_ID
            rows = body if isinstance(body, list) else [body]
            return httpx.Response(201, json=[{"id": new_id, **r} for r in rows])
        return httpx.Response(200, json=self.changed.get(name, []))

    def client(self) -> SupabaseClient:
        cfg = CFG if self.schema == "flowmerce" else OLD
        return SupabaseClient(cfg, transport=httpx.MockTransport(self))

    def sent(self, kind: str, name: str) -> list[tuple[list[tuple[str, str]], Any]]:
        return [(p, b) for k, n, p, b in self.calls if k == kind and n == name]

    def writes(self) -> list[tuple[str, str]]:
        return [(k, n) for k, n, _, _ in self.calls if k not in ("GET",)]


# ------------------------------------------------------------------------------------------ config
def test_ads_uses_the_flowmerce_schema_only_on_the_new_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SHIPPING_SCHEMA", "flowmerce")
    assert config.ads_schema() == "flowmerce"
    monkeypatch.setenv("SHIPPING_SCHEMA", "ops")  # the live app: the old `ads` schema stays
    assert config.ads_schema() == "ads"
    assert config.is_new_db(FakeDb().client()) and not config.is_new_db(
        FakeDb(schema="ads").client()
    )


# ------------------------------------------------------------------------------------------ account
def test_saving_the_account_keeps_its_sign_in_on_a_connection() -> None:
    fake = FakeDb()
    data.save_account(
        {
            "key": "meta:ridhi",
            "brand": "ridhi",
            "platform": "meta",
            "external_id": "act_123",
            "name": "Ridhi ads",
            "currency": "INR",
            "timezone": "Asia/Kolkata",
            "account_status": 1,
            "token_expires_at": "2027-01-20T00:00:00+00:00",
            "updated_at": NOW.isoformat(),
        },
        fake.client(),
    )
    (conn_q, conn), (acc_q, acc) = (
        fake.sent("POST", "connection")[0],
        fake.sent("POST", "ads_account")[0],
    )
    assert ("on_conflict", "store_id,provider_code,account_ref") in conn_q
    assert conn[0]["provider_code"] == "meta_ads" and conn[0]["account_ref"] == "act_123"
    assert conn[0]["token_expires_at"] == "2027-01-20T00:00:00+00:00"
    assert conn[0]["secret_name"] == "RIDHI_META_ACCESS_TOKEN"  # the setting's name, not the token
    assert ("on_conflict", "platform,external_id") in acc_q
    assert acc[0]["connection_id"] == CONN_ID and acc[0]["status"] == "active"
    assert acc[0]["store_id"] == STORE_ID and acc[0]["workspace_id"] == WORKSPACE_ID
    assert data._ids["meta:ridhi"] == ACCOUNT_ID


def test_the_account_row_has_its_sync_state_from_sync_run() -> None:
    account = {
        "id": ACCOUNT_ID,
        "external_id": "act_123",
        "name": "Ridhi ads",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "status": "active",
        "last_full_at": "2026-11-27T02:00:00+00:00",
        "first_day": "2026-08-29",
        "synced_at": "2026-11-27T09:00:00+00:00",
        "connection": {"token_expires_at": "2027-01-20T00:00:00+00:00"},
    }
    runs = [
        {"status": "running", "started_at": "2026-11-27T09:59:00+00:00"},
        {
            "status": "failed",
            "started_at": "2026-11-27T09:00:00+00:00",
            "finished_at": "2026-11-27T09:01:00+00:00",
            "error": "Meta 500",
        },
        {"status": "ok", "started_at": "2026-11-27T08:00:00+00:00"},
    ]
    fake = FakeDb({"ads_account": [account], "sync_run": runs})
    row = data.account("meta:ridhi", fake.client())
    assert row is not None
    assert (
        row["first_day"] == "2026-08-29" and row["currency"] == "INR" and row["key"] == "meta:ridhi"
    )
    assert row["token_expires_at"] == "2027-01-20T00:00:00+00:00"
    assert row["running_since"] == "2026-11-27T09:59:00+00:00"
    assert (row["last_status"], row["last_error"]) == ("failed", "Meta 500")
    assert row["last_run_at"] == "2026-11-27T09:01:00+00:00"
    # Ads > Checks' "fixed" marks wait for the newest read that worked: the 08:00 one.
    assert row["last_read_from"] == "2026-11-27T08:00:00+00:00"
    run_q = dict(fake.sent("GET", "sync_run")[0][0])
    assert run_q["source"] == "eq.meta_ads" and run_q["stream"] == "eq.ads.daily"
    acc_q = dict(fake.sent("GET", "ads_account")[0][0])
    assert "connection(token_expires_at)" in acc_q["select"] and acc_q["platform"] == "eq.meta"
    assert data.account("meta:ridhi", FakeDb({"ads_account": []}).client()) is None


def test_an_account_whose_reads_all_failed_has_no_read_to_judge_marks_by() -> None:
    runs = [{"status": "failed", "started_at": "2026-11-27T09:00:00+00:00"}]
    fake = FakeDb({"ads_account": [{"id": ACCOUNT_ID, "status": "active"}], "sync_run": runs})
    row = data.account("meta:ridhi", fake.client())
    assert row is not None and row["last_read_from"] is None


def test_one_ad_read_again_replaces_its_saved_pictures() -> None:
    fake = FakeDb()
    rows = [{"ad_id": "a2", "media_key": "v9", "kind": "video", "width": 1080, "height": 1920}]
    assert data.replace_ad_media("meta:ridhi", "a2", rows, fake.client()) == 1
    ((gone, _),) = fake.sent("DELETE", "ads_ad_media")
    assert ("ad_id", "eq.a2") in gone and ("ad_account_id", f"eq.{ACCOUNT_ID}") in gone
    assert ("media_key", 'not.in.("v9")') in gone  # only the pictures no longer used
    ((_, saved),) = fake.sent("POST", "ads_ad_media")
    assert saved[0]["media_key"] == "v9" and saved[0]["ad_account_id"] == ACCOUNT_ID
    order = [k for k, n, _p, _b in fake.calls if n == "ads_ad_media"]
    assert order == ["POST", "DELETE"]  # saved before the old ones go


def test_no_pictures_read_keeps_the_saved_ones() -> None:
    fake = FakeDb()
    assert data.replace_ad_media("meta:ridhi", "a2", [], fake.client()) == 0
    assert fake.sent("DELETE", "ads_ad_media") == []


# ------------------------------------------------------------------------------------------ sync
def test_the_sync_saves_through_the_ads_functions() -> None:
    lock = [{"got_lock": True, "full_at": None, "loaded_from": None}]
    fake = FakeDb(rpc={"ads_begin_sync": lock, "ads_replace_daily": 7, "ads_save_lifetime": 3})
    c = fake.client()
    assert data.begin_sync("meta:ridhi", c) == lock[0]
    data.save_structure("campaigns", [{"id": "c1", "account_key": "meta:ridhi"}], c)
    data.save_structure(
        "ad_sets", [{"id": "s1", "campaign_id": "c1", "account_key": "meta:ridhi"}], c
    )
    data.save_structure("ads", [{"id": "a1", "creative_id": "cr1", "account_key": "meta:ridhi"}], c)
    day = date(2026, 11, 20)
    assert (
        data.replace_daily("meta:ridhi", day, day, [{"ad_id": "a1", "day": "2026-11-20"}], c) == 7
    )
    assert data.save_lifetime("meta:ridhi", [{"ad_id": "a1", "spend": 5}], NOW, c) == 3
    data.end_sync("meta:ridhi", True, None, True, day, c)
    data.mark_loaded_from("meta:ridhi", day, c)
    assert [n for k, n, _, _ in fake.calls if k == "RPC"] == [
        "ads_begin_sync",
        "ads_save_campaigns",
        "ads_save_groups",
        "ads_save_ads",
        "ads_replace_daily",
        "ads_save_lifetime",
        "ads_end_sync",
    ]
    assert all(
        b["p_account"] == ACCOUNT_ID
        for _, b in (fake.sent("RPC", n)[0] for n in ("ads_begin_sync", "ads_end_sync"))
    )
    (_, ads) = fake.sent("RPC", "ads_save_ads")[0]
    assert ads["p_rows"][0]["creative_id"] == "cr1"  # kept: the new design stores creatives
    (_, end) = fake.sent("RPC", "ads_end_sync")[0]
    assert end == {
        "p_account": ACCOUNT_ID,
        "p_ok": True,
        "p_error": None,
        "p_full": True,
        "p_first_day": "2026-11-20",
    }
    (params, body) = fake.sent("PATCH", "ads_account")[0]
    assert ("first_day", "is.null") in params and body == {"first_day": "2026-11-20"}


def test_the_old_database_never_gets_the_creative_id() -> None:
    fake = FakeDb(schema="ads")
    data.save_structure(
        "ads", [{"id": "a1", "creative_id": "cr1", "account_key": "meta:ridhi"}], fake.client()
    )
    (_, body) = fake.sent("POST", "ads")[0]
    assert body == [{"id": "a1", "account_key": "meta:ridhi"}]


def test_an_account_not_read_yet_is_explained() -> None:
    fake = FakeDb({"ads_account": []})
    with pytest.raises(SupabaseError) as e:
        data.begin_sync("google:cpc", fake.client())
    assert e.value.state == "not_found" and "google:cpc" in e.value.message


# ------------------------------------------------------------------------------------------ reads
def test_structure_comes_back_with_meta_ids() -> None:
    fake = FakeDb(
        {
            "ads_campaign": [
                {
                    "external_id": "c1",
                    "name": "CBO | Quilt",
                    "status": "ACTIVE",
                    "daily_budget": 1000,
                    "budget_changed_at": None,
                    "objective": "SALES",
                }
            ],
            "ads_group": [
                {
                    "external_id": "s1",
                    "name": "Broad",
                    "status": "ACTIVE",
                    "daily_budget": None,
                    "ads_campaign": {"external_id": "c1"},
                }
            ],
            "ads_ad": [
                {
                    "external_id": "a1",
                    "name": "CR1",
                    "status": "ACTIVE",
                    "src_created_at": "2026-11-01T00:00:00+00:00",
                    "post_id": "p_1",
                    "lt_spend": 50,
                    "lt_purchases": 2,
                    "lt_value": 120,
                    "ads_group": {"external_id": "s1", "ads_campaign": {"external_id": "c1"}},
                    "ads_creative": {"format": "video", "video_seconds": 15},
                }
            ],
        }
    )
    out = data.structure("meta:ridhi", fake.client(), fresh=True)
    assert out["campaigns"][0]["id"] == "c1" and out["campaigns"][0]["daily_budget"] == 1000
    assert out["ad_sets"][0] == {
        "id": "s1",
        "campaign_id": "c1",
        "name": "Broad",
        "status": "ACTIVE",
        "daily_budget": None,
    }
    ad = out["ads"][0]
    assert (ad["id"], ad["campaign_id"], ad["ad_set_id"], ad["format"]) == (
        "a1",
        "c1",
        "s1",
        "video",
    )
    assert ad["created_time"] == "2026-11-01T00:00:00+00:00" and ad["video_length_s"] == 15
    assert ad["lt_spend"] == 50 and ad["post_id"] == "p_1"
    ads_q = dict(fake.sent("GET", "ads_ad")[0][0])
    assert ads_q["store_id"] == f"eq.{STORE_ID}" and ads_q["platform"] == "eq.meta"


def test_the_ad_s_words_come_from_its_creative() -> None:
    """Ads > Today checks these words for old sale text (owner, 9 Dec 2026)."""
    creative = {"format": "image", "primary_text": "Up to 75% off", "headline": "Black Friday"}
    fake = FakeDb(
        {
            "ads_campaign": [{"external_id": "c1", "name": "CBO | Quilt", "status": "ACTIVE"}],
            "ads_group": [
                {"external_id": "s1", "name": "Broad", "ads_campaign": {"external_id": "c1"}}
            ],
            "ads_ad": [
                {
                    "external_id": "a1",
                    "name": "CR1",
                    "status": "ACTIVE",
                    "ads_group": {"external_id": "s1", "ads_campaign": {"external_id": "c1"}},
                    "ads_creative": creative,
                },
                {"external_id": "a2", "name": "CR2", "status": "ACTIVE", "ads_creative": None},
            ],
        }
    )
    ads = data.structure("meta:ridhi", fake.client(), fresh=True)["ads"]
    assert (ads[0]["primary_text"], ads[0]["headline"]) == ("Up to 75% off", "Black Friday")
    assert (ads[1]["primary_text"], ads[1]["headline"]) == ("", "")
    ads_q = dict(fake.sent("GET", "ads_ad")[0][0])
    assert "primary_text" in ads_q["select"] and "headline" in ads_q["select"]


def test_ad_links_come_from_the_ad_s_creative() -> None:
    """CRO's Ads x landing pages: the new database keeps the link on ads_creative (2 Dec 2026)."""
    fake = FakeDb(
        {
            "ads_ad": [
                {"external_id": "a1", "ads_creative": {"link_url": "https://x.com/collections/q"}},
                {"external_id": "a2", "ads_creative": {"link_url": None}},
            ]
        }
    )
    assert data.ad_links("meta:ridhi", fake.client()) == {"a1": "https://x.com/collections/q"}
    params = dict(fake.sent("GET", "ads_ad")[0][0])
    assert params["select"] == "external_id,ads_creative!inner(link_url)"
    assert params["ads_creative.link_url"] == "not.is.null"
    assert params["platform"] == "eq.meta"


def test_budgets_and_totals_use_the_account_id() -> None:
    fake = FakeDb(
        {"ads_campaign": [{"external_id": "c1", "daily_budget": 10, "budget_changed_at": None}]},
        rpc={
            "ads_account_days": [{"day": "2026-11-20"}],
            "ads_ad_windows": [{"ad_id": "a1"}],
            "ads_store_days": [{"day": "2026-11-20", "orders": 70}],
        },
    )
    c = fake.client()
    assert data.budgets("meta:ridhi", c) == {
        "c1": {"id": "c1", "daily_budget": 10, "budget_changed_at": None}
    }
    d1, d2 = date(2026, 11, 14), date(2026, 11, 20)
    assert data.account_days("meta:ridhi", d1, d2, c) == [{"day": "2026-11-20"}]
    assert data.ad_windows("meta:ridhi", d1, d2, d1, d2, c) == [{"ad_id": "a1"}]
    assert data.store_days("RBP", "America/New_York", d1, d2, 500, c)[0]["orders"] == 70
    (_, args) = fake.sent("RPC", "ads_ad_windows")[0]
    assert args["p_account"] == ACCOUNT_ID and args["p_prev_from"] == "2026-11-14"
    (_, args) = fake.sent("RPC", "ads_store_days")[0]
    assert args["p_store"] == "RBP" and args["p_bulk_min"] == 500


def test_the_newest_saved_day_reads_the_account_totals() -> None:
    fake = FakeDb({"ads_daily": [{"day": "2026-11-26"}], "ads_google_item_daily": []})
    assert data.latest_day("meta:ridhi", fake.client()) == date(2026, 11, 26)
    q = dict(fake.sent("GET", "ads_daily")[0][0])
    assert q["level"] == "eq.account" and q["entity_id"] == f"eq.{ACCOUNT_ID}"
    assert data.g_latest_day("google:ridhi", fake.client()) is None


# ------------------------------------------------------------------------------------------ rate
def test_the_rupee_rate_is_usd_to_inr_in_fx_rate() -> None:
    fake = FakeDb({"fx_rate": [{"rate": 88.5, "valid_from": "2026-11-01"}]})
    assert data.fx_rate("INR", date(2026, 11, 27), fake.client()) == 88.5
    q = dict(fake.sent("GET", "fx_rate")[0][0])
    assert q["from_currency"] == "eq.USD" and q["to_currency"] == "eq.INR"
    assert q["valid_from"] == "lte.2026-11-27" and q["workspace_id"] == f"eq.{WORKSPACE_ID}"
    assert data.fx_rate("USD", date(2026, 11, 27), fake.client()) == 1.0
    assert data.fx_rate("INR", date(2026, 11, 27), FakeDb().client()) == 1.0  # none set
    fake = FakeDb()
    data.set_fx_rate("INR", date(2026, 11, 27), 89.0, "Asha", fake.client())
    (params, body) = fake.sent("POST", "fx_rate")[0]
    assert ("on_conflict", "workspace_id,from_currency,to_currency,valid_from") in params
    assert body == [
        {
            "workspace_id": WORKSPACE_ID,
            "from_currency": "USD",
            "to_currency": "INR",
            "valid_from": "2026-11-27",
            "rate": 89.0,
            "note": "Set by Asha",
        }
    ]


# ------------------------------------------------------------------------------------------ rules
def test_rules_are_a_setting_row() -> None:
    assert data.rules("ridhi", FakeDb({"setting": [{"value": {"min_roas": 2}}]}).client()) == {
        "min_roas": 2
    }
    assert data.rules("ridhi", FakeDb().client()) == {}
    fresh = FakeDb()  # nothing to update: a row is added
    data.save_rules("ridhi", {"min_roas": 2.5}, "Asha", fresh.client())
    assert fresh.writes() == [("PATCH", "setting"), ("POST", "setting")]
    (_, body) = fresh.sent("POST", "setting")[0]
    assert body == {
        "workspace_id": WORKSPACE_ID,
        "store_id": STORE_ID,
        "key": "ads_rules",
        "value": {"min_roas": 2.5},
    }
    existing = FakeDb(changed={"setting": [{"id": "x"}]})
    data.save_rules("ridhi", {"min_roas": 3}, "Asha", existing.client())
    assert existing.writes() == [("PATCH", "setting")]


# ------------------------------------------------------------------------------------------ actions
def test_action_marks_and_their_history() -> None:
    marks = FakeDb({"ads_action_status": [{"action_id": "pause:a1", "status": "done"}]})
    assert data.action_status("ridhi", marks.client()) == {"pause:a1": "done"}
    action = {"id": "pause:a1", "title": "Pause CR1", "group": "stop"}
    fake = FakeDb()
    data.set_action_status("ridhi", action, "skipped", "Asha", fake.client())
    (params, body) = fake.sent("POST", "ads_action_status")[0]
    assert ("on_conflict", "store_id,action_id") in params and body[0]["status"] == "skipped"
    (_, hist) = fake.sent("POST", "ads_action_history")[0]
    assert hist == {
        "workspace_id": WORKSPACE_ID,
        "store_id": STORE_ID,
        "action_id": "pause:a1",
        "title": "Pause CR1",
        "grp": "stop",
        "status": "skipped",
        "by_user": "Asha",
    }
    fake = FakeDb()
    data.set_action_status("ridhi", action, "open", "Asha", fake.client())
    assert fake.writes() == [("DELETE", "ads_action_status"), ("POST", "ads_action_history")]
    fake = FakeDb({"ads_action_history": [{"id": 1, "status": "open"}]})
    assert data.action_history("ridhi", 5, fake.client()) == [{"id": 1, "status": "open"}]
    assert dict(fake.sent("GET", "ads_action_history")[0][0])["order"] == "at.desc"


# ------------------------------------------------------------------------------------------ Google
def test_google_goes_through_the_ads_functions_too() -> None:
    fake = FakeDb(
        {
            "ads_campaign": [
                {
                    "external_id": "g1",
                    "name": "Search | Quilts",
                    "channel": None,
                    "status": "ENABLED",
                    "daily_budget": 20,
                    "bid_strategy": "MAX",
                }
            ]
        },
        rpc={
            "ads_g_replace": 12,
            "ads_g_days": [{"day": "2026-11-20"}],
            "ads_g_sum": [{"item": "quilt"}],
        },
    )
    c = fake.client()
    data.save_g_campaigns([{"id": "g1", "account_key": "google:ridhi", "channel": "SEARCH"}], c)
    day = date(2026, 11, 20)
    assert data.g_replace("google:ridhi", "term", day, day, [{"item": "quilt"}], c) == 12
    assert data.g_days("google:ridhi", day, day, c) == [{"day": "2026-11-20"}]
    assert data.g_sum("google:ridhi", "term", day, day, c) == [{"item": "quilt"}]
    assert data.g_campaigns("google:ridhi", c) == [
        {
            "id": "g1",
            "name": "Search | Quilts",
            "channel": "",
            "status": "ENABLED",
            "daily_budget": 20,
            "bid_strategy": "MAX",
        }
    ]
    (_, args) = fake.sent("RPC", "ads_g_replace")[0]
    assert args["p_account"] == ACCOUNT_ID and args["p_kind"] == "term"
    acc_q = dict(fake.sent("GET", "ads_account")[0][0])
    assert acc_q["platform"] == "eq.google"


# ------------------------------------------------------------------ snapshot
def test_the_7_day_snapshot_is_saved_read_and_trimmed() -> None:
    fake = FakeDb({"ads_snapshot": [{"level": "account"}]})
    c = fake.client()
    end = date(2026, 11, 29)
    assert data.snapshot_saved("meta:ridhi", end, c) is True
    q = dict(fake.sent("GET", "ads_snapshot")[0][0])
    assert q["level"] == "eq.account" and q["window_to"] == "eq.2026-11-29"
    assert q["ad_account_id"] == f"eq.{ACCOUNT_ID}"
    rows = [{"level": "ad", "external_id": "a1", "reach": 5}, {"level": "ad", "external_id": ""}]
    assert data.save_snapshot("meta:ridhi", date(2026, 11, 23), end, rows, c) == 1
    ((params, body),) = fake.sent("POST", "ads_snapshot")
    assert dict(params)["on_conflict"] == "ad_account_id,level,external_id,window_to"
    assert body == [
        {
            "level": "ad",
            "external_id": "a1",
            "reach": 5,
            "workspace_id": WORKSPACE_ID,
            "store_id": STORE_ID,
            "ad_account_id": ACCOUNT_ID,
            "window_from": "2026-11-23",
            "window_to": "2026-11-29",
        }
    ]
    ((params, _),) = fake.sent("DELETE", "ads_snapshot")
    assert ("window_to", "lt.2026-08-01") in params  # 120 days kept
    data.snapshots("meta:ridhi", [end, date(2026, 11, 22)], c)
    q = dict(fake.sent("GET", "ads_snapshot")[-1][0])
    assert q["window_to"] == "in.(2026-11-29,2026-11-22)"


def test_the_old_database_has_no_snapshot() -> None:
    fake = FakeDb(schema="ads")
    c = fake.client()
    assert data.snapshot_saved("meta:ridhi", date(2026, 11, 29), c) is True  # never asks Meta
    assert (
        data.save_snapshot("meta:ridhi", date(2026, 11, 23), date(2026, 11, 29), [{"x": 1}], c) == 0
    )
    assert data.snapshots("meta:ridhi", [date(2026, 11, 29)], c) == []
    assert fake.calls == []

# --------------------------------------------------------------------- Ads > Tests (9 Dec 2026)

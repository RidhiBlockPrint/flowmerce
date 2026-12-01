"""scripts/copy_team_data.py: the one-off copy of the team's entries from the old database to the
new one.
No network: both databases are small in-memory fakes."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "copy_team_data.py"
spec = importlib.util.spec_from_file_location("copy_team_data", SCRIPT)
assert spec and spec.loader
copy = importlib.util.module_from_spec(spec)
sys.modules["copy_team_data"] = copy  # dataclasses look their module up while it loads
spec.loader.exec_module(copy)

RBP = {"id": "s-rbp", "workspace_id": "w1", "code": "RBP", "timezone": "America/New_York"}
CPC = {"id": "s-cpc", "workspace_id": "w1", "code": "CPC", "timezone": "America/New_York"}
STORES = copy.Stores({"RBP": RBP, "CPC": CPC})


class Fake:
    """A database: table -> rows. select ignores filters (the tests give each table only what it
    needs);
    writes are recorded."""

    def __init__(self, tables: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.tables = tables or {}
        self.writes: list[tuple[str, str, Any]] = []

    def select(self, table: str, params: Any, offset: int = 0, limit: int = 1000) -> Any:
        return SimpleNamespace(rows=self.tables.get(table, [])[offset : offset + limit])

    def insert(self, table: str, row: dict[str, Any]) -> None:
        self.writes.append(("insert", table, row))

    def update(self, table: str, filters: Any, values: dict[str, Any]) -> None:
        self.writes.append(("update", table, (filters, values)))

    def delete_returning(self, table: str, filters: Any) -> list[dict[str, Any]]:
        self.writes.append(("delete", table, filters))
        return []


def test_the_old_database_can_only_be_read() -> None:
    old = copy.ReadOnly(Fake({"rules": [{"brand": "ridhi"}]}), "old")
    assert old.select("rules", []).rows == [{"brand": "ridhi"}]
    for write in ("insert", "update", "upsert", "rpc", "delete_returning", "insert_returning"):
        with pytest.raises(RuntimeError, match="read-only"):
            getattr(old, write)


def test_only_the_address_and_key_are_read_from_the_live_env(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "# comment\nANTHROPIC_API_KEY=sk-should-not-matter\n"
        'SUPABASE_URL="https://old.supabase.co/"\nSUPABASE_SERVICE_ROLE_KEY=secret-key  # note\n',
        encoding="utf-8",
    )
    assert copy.old_database_settings(env) == ("https://old.supabase.co", "secret-key")
    env.write_text("SUPABASE_URL=https://old.supabase.co\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="Nothing was done"):
        copy.old_database_settings(env)


def test_the_plan_adds_changes_and_removes() -> None:
    t = copy.Target(
        "cro_change_log",
        "change log",
        desired=[
            {
                "store_id": "s",
                "changed_at": "2026-11-19T17:00:00+00:00",
                "description": "A",
                "area": "theme",
            },
            {
                "store_id": "s",
                "changed_at": "2026-11-20T17:00:00+00:00",
                "description": "B",
                "area": "app",
            },
            {
                "store_id": "s",
                "changed_at": "2026-11-21T17:00:00Z",
                "description": "C",
                "area": "ad",
            },
        ],
        existing=[
            # the same entry, its time spelled the database's way
            {
                "id": 1,
                "store_id": "s",
                "changed_at": "2026-11-19 17:00:00.000000+00",
                "description": "A",
                "area": "theme",
            },
            {
                "id": 2,
                "store_id": "s",
                "changed_at": "2026-11-20T17:00:00+00:00",
                "description": "B",
                "area": "promo",
            },
            {
                "id": 3,
                "store_id": "s",
                "changed_at": "2026-11-01T17:00:00+00:00",
                "description": "test entry",
                "area": "other",
            },
        ],
        key=lambda r: (r["store_id"], copy.canon(r["changed_at"]), r["description"]),
        compare=("area",),
    ).plan()
    assert t.same == 1
    assert [r["description"] for r in t.add] == ["C"]
    assert [(h["id"], w["area"]) for h, w in t.change] == [(2, "app")]
    assert [r["id"] for r in t.remove] == [3]
    new = Fake()
    copy.apply(new, t)
    assert [(kind, table) for kind, table, _ in new.writes] == [
        ("delete", "cro_change_log"),
        ("update", "cro_change_log"),
        ("insert", "cro_change_log"),
    ]
    assert new.writes[0][2] == [("id", "eq.3")] and new.writes[1][2] == (
        [("id", "eq.2")],
        {"area": "app"},
    )


def test_numbers_and_json_compare_by_value() -> None:
    assert copy.canon(75) == copy.canon("75.00") == copy.canon(75.0)
    assert copy.canon({"b": 1, "a": 2}) == copy.canon({"a": 2, "b": 1})
    assert copy.canon(True) is True and copy.canon(None) is None


def test_settings_and_rules_become_setting_rows() -> None:
    old = {
        "cro": Fake(
            {
                "store_settings": [
                    {"store": "RBP", "alarms_enabled": False, "free_shipping_threshold": 99}
                ]
            }
        ),
        "ads": Fake(
            {
                "rules": [
                    {"brand": "cpc", "rules": {"min_roas": 2.5}},
                    {"brand": "ridhi", "rules": {}},
                ]
            }
        ),
    }
    new = Fake(
        {"setting": [{"id": "x", "store_id": "s-rbp", "key": "cro_alarms_enabled", "value": True}]}
    )
    t = copy.settings_target(old, new, STORES).plan()
    assert [(c[1]["key"], c[1]["value"]) for c in t.change] == [("cro_alarms_enabled", False)]
    assert sorted(
        (r["store_id"], r["key"], r["value"] if not isinstance(r["value"], dict) else "rules")
        for r in t.add
    ) == [("s-cpc", "ads_rules", "rules"), ("s-rbp", "cro_free_shipping_threshold", 99.0)]


def test_alarm_rules_and_their_alerts() -> None:
    old = {
        "cro": Fake(
            {
                "alarm_rules": [
                    {
                        "id": 7,
                        "store": "RBP",
                        "kind": "no_product_orders",
                        "title": "No quilts",
                        "threshold": 12,
                        "product_keyword": "Quilt",
                        "is_active": True,
                        "created_at": "2026-11-01T00:00:00+00:00",
                    },
                ],
                "alerts": [
                    {
                        "id": 1,
                        "rule_id": 7,
                        "store": "RBP",
                        "message": "No quilt orders for 13h",
                        "details": {"h": 13},
                        "triggered_at": "2026-11-20T10:00:00+00:00",
                        "resolved_at": None,
                        "period_date": None,
                    },
                ],
            }
        )
    }
    new = Fake(
        {
            "cro_alarm_rule": [
                {"id": "r-uuid", "store_id": "s-rbp", "code": "no_product_orders:quilt"}
            ]
        }
    )
    rules = copy.rules_target(old, new, STORES).plan()
    assert rules.desired[0]["code"] == "no_product_orders:quilt"
    assert rules.desired[0]["comparison"] == "above" and rules.desired[0]["window_days"] == 7
    alerts = copy.alerts_target(old, new, STORES).plan()
    (a,) = alerts.add
    assert a["rule_id"] == "r-uuid" and a["dedupe_key"] == "rule:r-uuid"
    assert (a["status"], a["title"], a["opened_at"]) == (
        "open",
        "No quilt orders for 13h",
        "2026-11-20T10:00:00+00:00",
    )
    assert "_code" not in copy._row_for_db(a)


def test_change_log_days_and_experiments() -> None:
    old = {
        "cro": Fake(
            {
                "change_log": [
                    {
                        "id": 1,
                        "store": "RBP",
                        "entry_date": "2026-11-19",
                        "change": "New theme",
                        "area": "theme",
                        "owner": "Ravi",
                    }
                ],
                "experiments": [
                    {
                        "id": 2,
                        "store": "RBP",
                        "name": "Bigger photos",
                        "hypothesis": "h",
                        "metric": "added_to_cart_rate",
                        "start_date": "2026-11-10",
                        "end_date": None,
                    },
                    {
                        "id": 3,
                        "store": "RBP",
                        "name": "AOV",
                        "hypothesis": "h",
                        "metric": "aov",
                        "start_date": "2026-11-11",
                        "end_date": "2026-11-18",
                    },
                ],
            }
        )
    }
    log = copy.change_log_target(old, Fake(), STORES).plan()
    assert (
        log.add[0]["changed_at"] == "2026-11-19T12:00:00-05:00"
    )  # noon in the store's time, as CRO reads it
    exp = copy.experiments_target(old, Fake(), STORES).plan()
    first, second = exp.add
    assert (first["primary_metric"], first["status"]) == ("atc_rate", "running")
    assert (second["primary_metric"], second["status"]) == ("aov", "concluded")
    assert any("cro_experiment_aov.sql" in p for p in exp.problems)


def test_team_marks_are_matched_by_tracking_number() -> None:
    old = {
        "ops": Fake(
            {
                "tracking_numbers": [
                    {
                        "id": "o1",
                        "store": "RBP",
                        "tracking_number": "1z 999 aa1",
                        "team_mark": "delivered",
                        "team_mark_by": "Asha",
                        "team_mark_at": "2026-11-20T10:00:00+00:00",
                        "team_note": "Customer said yes",
                    },
                    {"id": "o2", "store": "RBP", "tracking_number": "GONE123", "team_mark": "lost"},
                ]
            }
        )
    }
    new = Fake(
        {
            "tracking": [
                {
                    "id": "t1",
                    "store_id": "s-rbp",
                    "shipment_id": "sh1",
                    "tracking_number": "1Z999AA1",
                }
            ]
        }
    )
    t = copy.team_marks_target(old, new, STORES).plan()
    (mark,) = t.add
    assert (mark["tracking_id"], mark["mark"], mark["marked_by"]) == ("t1", "delivered", "Asha")
    assert t.problems == ["mark on GONE123: not in the new database"]


def test_a_table_that_cannot_be_read_is_skipped_not_emptied() -> None:
    class Broken(Fake):
        def select(self, *a: Any, **k: Any) -> Any:
            raise copy.SupabaseError("schema_missing", "relation does not exist")

    new = Fake({"creative_concept": [{"id": "c1", "store_id": "s-rbp", "title": "Keep me"}]})
    t = copy.concepts_target({"creative": Broken()}, new, STORES).plan()
    assert t.skipped and t.remove == [] and "could not be read" in t.skipped
    copy.apply(new, t)  # nothing to do
    assert new.writes == []


def test_ideas_saved_by_the_creative_test_are_left_out() -> None:
    old = {
        "creative": Fake(
            {
                "concept": [
                    {
                        "id": 1,
                        "store": "RBP",
                        "title": "A new idea",
                        "created_by": "owner",
                        "origin": "ai",
                        "created_at": "2026-11-27T04:48:37+00:00",
                    },
                    {
                        "id": 2,
                        "store": "RBP",
                        "title": "A new idea",
                        "created_by": "asha@example.com",
                        "hook": "One block.",
                        "created_at": "2026-11-27T05:00:00+00:00",
                    },
                ]
            }
        )
    }
    t = copy.concepts_target(old, Fake(), STORES).plan()
    assert [r["created_by"] for r in t.add] == [
        "asha@example.com"
    ]  # a real idea with that title is kept
    assert len(t.left_out) == 1 and "left out on purpose 1" in copy.report(t)


def _sheet(
    sfo: str, parcel: str, tracking: str | None, status: str = "DELIVERED"
) -> dict[str, Any]:
    """One old ops.amazon_mcf_sheet row (as the old daily copy saved it)."""
    return {
        "sfo_id": sfo,
        "package_key": parcel,
        "store": "CPC",
        "order_number": sfo.lstrip("#"),
        "order_status": "Complete",
        "received_on": "2026-08-22",
        "speed": "Standard",
        "tracking_number": tracking,
        "carrier": "Amazon Logistics",
        "shipped_on": "2026-08-23",
        "arrives_by": "2026-08-24",
        "tracking_status": status,
        "tracking_status_text": "Package delivered near the front door or porch.",
        "delivered_at": "2026-08-23T21:20:46+00:00" if status == "DELIVERED" else None,
        "last_event_at": "2026-08-23T21:20:46+00:00",
        "last_event_city": "Ridgefield",
        "last_event_state": "US",
        "sheet_flag": "Delivered",
        "checked_at": "2026-11-18T22:22:00+00:00",
        "first_synced_at": "2026-11-19T05:22:17+00:00",
        "synced_at": "2026-11-20T03:36:41+00:00",
    }


def test_amazon_sheet_history_only_adds_what_the_new_copy_lacks() -> None:
    """Today's MCF sheet starts on 29 Aug 2026; the old database's copies still hold earlier
    parcels. They are added in the daily copy's own row shape; nothing the daily copy wrote is ever
    changed or removed."""
    old = {
        "ops": Fake(
            {
                "amazon_mcf_sheet": [
                    _sheet("#6184", "2039723451", "TBA333951505435"),  # only in the old copy: added
                    _sheet("#7001", "1", "TBA_IN_BOTH"),  # the daily copy has it: left as it is
                    _sheet("#7002", "1", None, status="PLANNING"),  # no tracking number yet
                    _sheet("#7003", "9", "tba_moved"),  # number already there under another parcel
                    {
                        **_sheet("#7004", "1", "TBA_ELSEWHERE"),
                        "store": "XYZ",
                    },  # not one of our stores
                ]
            }
        )
    }
    new = Fake(
        {
            "mcf_sheet_row": [
                {
                    "id": "n1",
                    "store_id": "s-cpc",
                    "mcf_id": "#7001",
                    "parcel": "1",
                    "tracking": "TBA_IN_BOTH",
                },
                {
                    "id": "n2",
                    "store_id": "s-cpc",
                    "mcf_id": "#7003",
                    "parcel": "1",
                    "tracking": "TBA_MOVED",
                },
                {
                    "id": "n3",
                    "store_id": "s-cpc",
                    "mcf_id": "#9999",
                    "parcel": "",
                    "tracking": "TBA_NEW_ONLY",
                },
            ]
        }
    )
    t = copy.amazon_history_target(old, new, STORES).plan()
    (row,) = t.add
    assert (row["store_id"], row["workspace_id"], row["mcf_id"], row["parcel"]) == (
        "s-cpc",
        "w1",
        "#6184",
        "2039723451",
    )
    assert (row["tracking"], row["current_status"], row["delivered_at"]) == (
        "TBA333951505435",
        "DELIVERED",
        "2026-08-23T21:20:46+00:00",
    )
    assert (row["last_scan_where"], row["received_at"], row["shipped_at"], row["sync_run_id"]) == (
        "Ridgefield, US",
        "2026-08-22",
        "2026-08-23",
        None,
    )
    assert (
        t.same == 1 and t.change == [] and t.remove == []
    )  # #7001 is the daily copy's; #9999 is never removed
    assert sorted(t.left_out) == [
        "its tracking number is already in the new copy under another MCF id / parcel",
        "no tracking number yet (Amazon had not shipped it)",
    ]
    assert len(t.problems) == 1 and "XYZ is not RBP or CPC" in t.problems[0]
    text = copy.report(t)
    assert "add 1, change 0, remove 0" in text and "of the 1 to add: 1 delivered; CPC 1" in text

    copy.apply(new, t)  # one bulk insert, no update, no delete
    assert [(kind, table) for kind, table, _ in new.writes] == [("insert", "mcf_sheet_row")]
    assert isinstance(new.writes[0][2], list) and new.writes[0][2][0]["mcf_id"] == "#6184"


def test_amazon_sheet_history_never_changes_or_removes_even_when_planned() -> None:
    t = copy.Target(
        "mcf_sheet_row",
        "x",
        desired=[{"k": 1, "v": "old"}],
        existing=[{"id": "a", "k": 1, "v": "new"}, {"id": "b", "k": 2, "v": "daily"}],
        key=lambda r: (r["k"],),
        compare=("v",),
        add_only=True,
        bulk=True,
    ).plan()
    assert t.change == [] and t.remove == [] and t.add == []


def test_ticks_from_the_carrier_tracking_check_survive_the_switch_copy() -> None:
    """The team-mark copy mirrors the old database, but a tick the carrier tracking check made in
    the new database is not the old database's to remove; a person's mark on the same parcel in the
    old database still wins."""
    old = {
        "ops": Fake(
            {
                "tracking_numbers": [
                    {
                        "id": 1,
                        "store": "RBP",
                        "tracking_number": "TBA2",
                        "team_mark": "lost",
                        "team_mark_by": "Asha",
                        "team_mark_at": "2026-11-29T10:00:00+00:00",
                        "team_note": None,
                    },
                ]
            }
        )
    }
    new = Fake(
        {
            "tracking": [
                {"id": "t1", "store_id": "s-rbp", "shipment_id": "sh1", "tracking_number": "TBA1"},
                {"id": "t2", "store_id": "s-rbp", "shipment_id": "sh2", "tracking_number": "TBA2"},
            ],
            "team_mark": [
                {
                    "tracking_id": "t1",
                    "store_id": "s-rbp",
                    "mark": "delivered",
                    "marked_by": copy.CARRIER_CHECK,
                },
                {
                    "tracking_id": "t2",
                    "store_id": "s-rbp",
                    "mark": "delivered",
                    "marked_by": copy.CARRIER_CHECK,
                },
            ],
        }
    )
    t = copy.team_marks_target(old, new, STORES).plan()
    assert t.remove == []  # t1's tick is kept
    assert [(h["tracking_id"], w["mark"]) for h, w in t.change] == [
        ("t2", "lost")
    ]  # the person's mark wins

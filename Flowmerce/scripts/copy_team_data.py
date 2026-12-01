"""Copy the team's own entries from the OLD Flowmerce database to the NEW one (schema `flowmerce`).

The plan, in plain words: TEAM_DATA_COPY_PLAN.md (the folder above Flowmerce). Run from the Flowmerce folder:

    .venv\\Scripts\\python.exe scripts\\copy_team_data.py                rehearsal: reads both, writes nothing
    .venv\\Scripts\\python.exe scripts\\copy_team_data.py --write        the copy (after the rehearsal was checked)
    ... --details FILE                                                   also save every row it would add / change
                                                                         / remove to FILE (JSON, no keys in it)

* The OLD database is only ever read: its client is wrapped so that anything but a read is refused.
* The old database's address and service key are read from D:\\Flowmerce Main\\Flowmerce\\.env (only those two
  settings). They are never printed, logged or written anywhere.
* The NEW database is the one this folder's .env points at; SHIPPING_SCHEMA must be `flowmerce`.
* Mirror: for each kind of entry below, the new database ends up with exactly the old database's entries (adding,
  changing and removing rows), limited to the two stores and to what Flowmerce owns there: its own `setting`
  keys, USD -> INR rates, person-raised shipping problems. An old table that cannot be read is skipped, never
  treated as empty, so nothing is removed because of a read problem.
* Safe to run again: a second run only does what changed in the old database since the first.
* One exception to the mirror: the Amazon MCF sheet history only ADDS the old database's sheet rows that the new
  database lacks (parcels today's sheet no longer lists, which nothing else can bring back). It never changes or
  removes a row there: those belong to the daily sheet copy. Rows without a tracking number, and rows whose tracking
  number the new copy already has under another MCF id / parcel, are left out and counted.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from flowmerce.modules.cro.data import (  # noqa: E402 - the same translation CRO uses when it reads back
    METRIC_TO_NEW,
    REC_STATUS_TO_NEW,
    _day_ts,
    _rule_code,
)
from flowmerce.modules.shipping.config import ShippingConfig, shipping_config  # noqa: E402
from flowmerce.modules.shipping.mcf_sync import (  # noqa: E402 - the daily sheet copy's own row shape
    row_for_sheet_row,
)
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError  # noqa: E402

MAIN_ENV = Path(r"D:\Flowmerce Main\Flowmerce\.env")
NEW_SCHEMA = "flowmerce"
BRAND_STORE = {"ridhi": "RBP", "cpc": "CPC"}
PAGE = 1000
SETTING_KEYS = ("cro_alarms_enabled", "cro_free_shipping_threshold", "ads_rules")
# old shipping problem states -> the new table's
EXCEPTION_STATUS = {"investigating": "in_progress", "claim_filed": "waiting_carrier"}
CARRIER_CHECK = "Amazon tracking check"  # marked_by of scripts/mark_carrier_delivered.py's ticks (kept, never removed)


# ------------------------------------------------------------------ connections
class ReadOnly:
    """A database client that can only read. Anything else (insert, update, delete, function call) raises."""

    def __init__(self, client: Any, name: str) -> None:
        self._client = client
        self._name = name

    def select(self, *args: Any, **kwargs: Any) -> Any:
        return self._client.select(*args, **kwargs)

    def __getattr__(self, attr: str) -> Any:
        raise RuntimeError(f"The {self._name} database is read-only here: '{attr}' refused.")


def old_database_settings(path: Path = MAIN_ENV) -> tuple[str, str]:
    """SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY from the live app's .env (nothing else is read from it)."""
    url = key = ""
    for line in path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        name, _, value = text.partition("=")
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        if name.strip() == "SUPABASE_URL":
            url = value.rstrip("/")
        elif name.strip() == "SUPABASE_SERVICE_ROLE_KEY":
            key = value
    if not url or not key:
        raise SystemExit(
            f"The old database's address or key is not set in {path}. Nothing was done."
        )
    return url, key


def connect(write: bool) -> tuple[dict[str, ReadOnly], Any]:
    """Read-only clients for the old database's schemas, and the new database's client (read-only too
    unless writing)."""
    url, key = old_database_settings()
    new_cfg = shipping_config()
    if new_cfg.schema != NEW_SCHEMA:
        raise SystemExit(
            f"This folder's .env must point at the new database (SHIPPING_SCHEMA={NEW_SCHEMA})."
        )
    if url == new_cfg.url:
        raise SystemExit("The old and the new database are the same project. Nothing was done.")
    old = {
        schema: ReadOnly(SupabaseClient(ShippingConfig(url, key, schema, 60.0, 0)), "old")
        for schema in ("cro", "ads", "creative", "ops")
    }
    new: Any = SupabaseClient(new_cfg)
    return old, (new if write else ReadOnly(new, "new"))


def all_rows(c: Any, table: str, params: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Every row of a read, 1,000 at a time."""
    out: list[dict[str, Any]] = []
    offset = 0
    while True:
        rows = c.select(table, params, offset=offset, limit=PAGE).rows
        out.extend(rows)
        if len(rows) < PAGE:
            return out
        offset += PAGE


# ------------------------------------------------------------------ comparing
def ts(value: Any) -> str | None:
    """A timestamp in one spelling (UTC, microseconds), so old and new compare equal."""
    if value in (None, ""):
        return None
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return (
        (dt if dt.tzinfo else dt.replace(tzinfo=UTC))
        .astimezone(UTC)
        .isoformat(timespec="microseconds")
    )


def canon(value: Any) -> Any:
    """A value in one spelling for comparing: numbers as floats, timestamps in UTC, JSON sorted."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, dict | list):
        return json.dumps(value, sort_keys=True)
    text = str(value)
    if len(text) >= 19 and text[4] == "-" and text[10] in "T ":
        try:
            return ts(text)
        except ValueError:
            pass
    try:
        return float(text)
    except ValueError:
        return text


@dataclass
class Target:
    """One kind of entry: what the new database should hold (desired), what it holds (existing), and the plan."""

    table: str
    label: str
    desired: list[dict[str, Any]]
    existing: list[dict[str, Any]]
    key: Callable[[dict[str, Any]], tuple[Any, ...]]
    compare: tuple[str, ...]
    pk: tuple[str, ...] = ("id",)
    problems: list[str] = field(default_factory=list)
    skipped: str | None = None  # why nothing is done (an old table could not be read)
    left_out: list[str] = field(default_factory=list)  # old rows deliberately not copied, and why
    # one reason for every row left out; None: left_out holds each row's own reason (counted by reason)
    left_out_why: str | None = "test leftovers, not team entries"
    # never change or remove a row in the new database, only add missing ones
    add_only: bool = False
    bulk: bool = False  # add 500 rows per request (big tables)
    note: str | None = None  # one more line for the report
    add: list[dict[str, Any]] = field(default_factory=list)
    change: list[tuple[dict[str, Any], dict[str, Any]]] = field(default_factory=list)
    remove: list[dict[str, Any]] = field(default_factory=list)
    same: int = 0

    def plan(self) -> Target:
        have: dict[tuple[Any, ...], dict[str, Any]] = {}
        extra: list[dict[str, Any]] = []
        for row in self.existing:
            k = self.key(row)
            (extra.append(row) if k in have else have.__setitem__(k, row))
        want: dict[tuple[Any, ...], dict[str, Any]] = {}
        for row in self.desired:
            k = self.key(row)
            if k in want:
                self.problems.append(
                    f"two old entries are the same ({_short(k)}); the later one is kept"
                )
            want[k] = row
        self.add = [r for k, r in want.items() if k not in have]
        self.change = [
            (have[k], r)
            for k, r in want.items()
            if k in have and any(canon(have[k].get(f)) != canon(r.get(f)) for f in self.compare)
        ]
        self.remove = [r for k, r in have.items() if k not in want] + extra
        if self.add_only:
            self.change, self.remove = [], []
        self.same = len(want) - len(self.add) - len(self.change)
        return self


def _short(key: tuple[Any, ...]) -> str:
    return ", ".join(str(k)[:40] for k in key)


def skipped(table: str, label: str, why: str) -> Target:
    return Target(table, label, [], [], lambda r: (), (), skipped=why)


def read_old(old: Any, table: str, params: list[tuple[str, str]]) -> list[dict[str, Any]] | str:
    """The old table's rows, or why it could not be read (then the target is skipped, never emptied)."""
    try:
        return all_rows(old, table, params)
    except SupabaseError as e:
        return f"the old table {table} could not be read ({e.state}): {e.message[:120]}"


# ------------------------------------------------------------------ what each kind of entry becomes
@dataclass
class Stores:
    """The new database's two stores: code -> {id, workspace_id, timezone}."""

    rows: dict[str, dict[str, Any]]

    def ids(self, code: str) -> dict[str, str] | None:
        row = self.rows.get(code)
        return (
            {"workspace_id": str(row["workspace_id"]), "store_id": str(row["id"])} if row else None
        )

    def tz(self, code: str) -> ZoneInfo:
        try:
            return ZoneInfo(str(self.rows[code].get("timezone") or "UTC"))
        except KeyError, ZoneInfoNotFoundError:
            return ZoneInfo("UTC")

    def id_list(self) -> str:
        return ",".join(str(r["id"]) for r in self.rows.values())

    @property
    def workspace(self) -> str:
        return str(next(iter(self.rows.values()))["workspace_id"])


def in_stores(stores: Stores) -> tuple[str, str]:
    return ("store_id", f"in.({stores.id_list()})")


def settings_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    label = "Settings (CRO alarms on/off, free-shipping amount, Ads rules)"
    cro = read_old(old["cro"], "store_settings", [("select", "*")])
    ads = read_old(old["ads"], "rules", [("select", "*")])
    if isinstance(cro, str) or isinstance(ads, str):
        return skipped("setting", label, cro if isinstance(cro, str) else str(ads))
    desired: list[dict[str, Any]] = []
    problems: list[str] = []
    for r in cro:
        ids = stores.ids(str(r.get("store")))
        if ids is None:
            problems.append(f"CRO settings of unknown store {r.get('store')}")
            continue
        desired.append(
            {**ids, "key": "cro_alarms_enabled", "value": bool(r.get("alarms_enabled", True))}
        )
        if r.get("free_shipping_threshold") is not None:
            desired.append(
                {
                    **ids,
                    "key": "cro_free_shipping_threshold",
                    "value": float(r["free_shipping_threshold"]),
                }
            )
    for r in ads:
        ids = stores.ids(BRAND_STORE.get(str(r.get("brand")), ""))
        if ids is None:
            problems.append(f"Ads rules of unknown brand {r.get('brand')}")
        elif r.get("rules"):
            desired.append({**ids, "key": "ads_rules", "value": r["rules"]})
    existing = all_rows(
        new,
        "setting",
        [("select", "*"), in_stores(stores), ("key", f"in.({','.join(SETTING_KEYS)})")],
    )
    return Target(
        "setting",
        label,
        desired,
        existing,
        lambda r: (r["store_id"], r["key"]),
        ("value",),
        problems=problems,
    )


def rules_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    label = "CRO alarm rules"
    rows = read_old(old["cro"], "alarm_rules", [("select", "*"), ("order", "id.asc")])
    if isinstance(rows, str):
        return skipped("cro_alarm_rule", label, rows)
    desired, problems = [], []
    for r in rows:
        ids = stores.ids(str(r.get("store")))
        if ids is None:
            problems.append(f"alarm rule {r.get('id')} of unknown store {r.get('store')}")
            continue
        cvr = r.get("kind") == "cvr_drop"
        desired.append(
            {
                **ids,
                "code": _rule_code(str(r["kind"]), r.get("product_keyword")),
                "description": r.get("title") or str(r["kind"]),
                "metric": "conversion_rate" if cvr else "hours_since_product_order",
                "comparison": "drop_pct" if cvr else "above",
                "threshold": r.get("threshold"),
                "window_days": 28 if cvr else 7,
                "product_keyword": r.get("product_keyword"),
                "is_active": bool(r.get("is_active")),
                "last_checked_at": r.get("last_checked_at"),
                "updated_by": r.get("updated_by"),
                "updated_at": r.get("updated_at"),
                "created_at": r.get("created_at"),
                "_old_id": r.get("id"),
            }
        )
    existing = all_rows(new, "cro_alarm_rule", [("select", "*"), in_stores(stores)])
    compare = (
        "description",
        "metric",
        "comparison",
        "threshold",
        "window_days",
        "product_keyword",
        "is_active",
        "last_checked_at",
        "updated_by",
        "updated_at",
    )
    return Target(
        "cro_alarm_rule",
        label,
        desired,
        existing,
        lambda r: (r["store_id"], r["code"]),
        compare,
        problems=problems,
    )


def alerts_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    """Alerts, each linked to its copied rule (found by store and code in the new database as it is now)."""
    label = "CRO alerts (alarm history)"
    rules_old = read_old(old["cro"], "alarm_rules", [("select", "id,store,kind,product_keyword")])
    rows = read_old(old["cro"], "alerts", [("select", "*"), ("order", "id.asc")])
    if isinstance(rules_old, str) or isinstance(rows, str):
        return skipped("cro_alert", label, rules_old if isinstance(rules_old, str) else str(rows))
    code_of_old = {r["id"]: _rule_code(str(r["kind"]), r.get("product_keyword")) for r in rules_old}
    rules_new = all_rows(new, "cro_alarm_rule", [("select", "id,store_id,code"), in_stores(stores)])
    rule_id = {(r["store_id"], r["code"]): r["id"] for r in rules_new}
    code_of_new = {r["id"]: r["code"] for r in rules_new}
    desired, problems = [], []
    for r in rows:
        ids = stores.ids(str(r.get("store")))
        code = code_of_old.get(r.get("rule_id"))
        if ids is None or code is None:
            problems.append(f"alert {r.get('id')}: its store or rule is not known")
            continue
        rid = rule_id.get((ids["store_id"], code))  # None until the rule itself is copied
        desired.append(
            {
                **ids,
                "rule_id": rid,
                "_code": code,
                "title": r.get("message") or "",
                "details": r.get("details") or {},
                "dedupe_key": f"rule:{rid}" if rid else "",
                "severity": "warning",
                "status": "resolved" if r.get("resolved_at") else "open",
                "opened_at": r.get("triggered_at"),
                "resolved_at": r.get("resolved_at"),
                "period_date": r.get("period_date"),
            }
        )
    existing = all_rows(new, "cro_alert", [("select", "*"), in_stores(stores)])
    for e in existing:
        e["_code"] = code_of_new.get(e.get("rule_id"), "")

    def key(r: dict[str, Any]) -> tuple[Any, ...]:
        return (r["store_id"], r["_code"], canon(r.get("opened_at")))

    return Target(
        "cro_alert",
        label,
        desired,
        existing,
        key,
        ("title", "details", "status", "resolved_at", "period_date"),
        problems=problems,
    )


def change_log_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    label = "CRO change log"
    rows = read_old(old["cro"], "change_log", [("select", "*"), ("order", "id.asc")])
    if isinstance(rows, str):
        return skipped("cro_change_log", label, rows)
    desired, problems = [], []
    for r in rows:
        code = str(r.get("store"))
        ids = stores.ids(code)
        if ids is None or not r.get("entry_date"):
            problems.append(f"change-log entry {r.get('id')}: store or day not known")
            continue
        desired.append(
            {
                **ids,
                "changed_at": _day_ts(str(r["entry_date"]), stores.tz(code)),
                "description": r.get("change") or "",
                "area": r.get("area") or "other",
                "owner": r.get("owner"),
            }
        )
    existing = all_rows(new, "cro_change_log", [("select", "*"), in_stores(stores)])
    return Target(
        "cro_change_log",
        label,
        desired,
        existing,
        lambda r: (r["store_id"], canon(r.get("changed_at")), r.get("description")),
        ("area", "owner"),
        problems=problems,
    )


def experiments_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    label = "CRO experiments"
    rows = read_old(old["cro"], "experiments", [("select", "*"), ("order", "id.asc")])
    if isinstance(rows, str):
        return skipped("cro_experiment", label, rows)
    desired, problems = [], []
    for r in rows:
        code = str(r.get("store"))
        ids = stores.ids(code)
        if ids is None or not r.get("start_date"):
            problems.append(f"experiment {r.get('id')}: store or start day not known")
            continue
        tz = stores.tz(code)
        metric = str(r.get("metric") or "conversion_rate")
        if metric == "aov":
            problems.append(
                f"experiment '{r.get('name')}' measures average order value: "
                "new-database-sql/cro_experiment_aov.sql must be run before the copy"
            )
        desired.append(
            {
                **ids,
                "name": r.get("name"),
                "hypothesis": r.get("hypothesis") or "",
                "primary_metric": METRIC_TO_NEW.get(metric, metric),
                "page_path": r.get("page_path"),
                "started_at": _day_ts(str(r["start_date"]), tz),
                "ended_at": _day_ts(str(r["end_date"]), tz) if r.get("end_date") else None,
                "owner": r.get("owner"),
                "rec_key": r.get("rec_key"),
                "status": "concluded" if r.get("end_date") else "running",
                "created_at": r.get("created_at"),
                "updated_at": r.get("updated_at"),
            }
        )
    existing = all_rows(new, "cro_experiment", [("select", "*"), in_stores(stores)])
    return Target(
        "cro_experiment",
        label,
        desired,
        existing,
        lambda r: (r["store_id"], r.get("name"), canon(r.get("started_at"))),
        (
            "hypothesis",
            "primary_metric",
            "page_path",
            "ended_at",
            "owner",
            "rec_key",
            "status",
            "updated_at",
        ),
        problems=problems,
    )


def recommendations_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    label = "CRO recommendation marks (in progress / done / ignored)"
    rows = read_old(old["cro"], "recommendation_status", [("select", "*")])
    if isinstance(rows, str):
        return skipped("cro_recommendation", label, rows)
    desired, problems = [], []
    for r in rows:
        ids = stores.ids(str(r.get("store")))
        if ids is None:
            problems.append(
                f"recommendation mark {r.get('rec_key')} of unknown store {r.get('store')}"
            )
            continue
        code = str(r["rec_key"])
        desired.append(
            {
                **ids,
                "code": code,
                "title": code,  # set when added only: CRO works its titles out on every read
                "status": REC_STATUS_TO_NEW.get(str(r.get("status")), "new"),
                "status_at": r.get("updated_at"),
            }
        )
    existing = all_rows(new, "cro_recommendation", [("select", "*"), in_stores(stores)])
    return Target(
        "cro_recommendation",
        label,
        desired,
        existing,
        lambda r: (r["store_id"], r["code"]),
        ("status", "status_at"),
        problems=problems,
    )


def fx_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    label = "Ads rupee rates (rupees for one US dollar, from a day on)"
    rows = read_old(old["ads"], "fx_rates", [("select", "*")])
    if isinstance(rows, str):
        return skipped("fx_rate", label, rows)
    desired = [
        {
            "workspace_id": stores.workspace,
            "from_currency": "USD",
            "to_currency": str(r["currency"]).strip(),
            "valid_from": str(r["valid_from"])[:10],
            "rate": r.get("rate"),
            "note": f"Set by {r['set_by']}"[:200] if r.get("set_by") else None,
            "created_at": r.get("set_at"),
        }
        for r in rows
    ]
    currencies = sorted({str(r["currency"]).strip() for r in rows} | {"INR"})
    existing = all_rows(
        new,
        "fx_rate",
        [
            ("select", "*"),
            ("workspace_id", f"eq.{stores.workspace}"),
            ("from_currency", "eq.USD"),
            ("to_currency", f"in.({','.join(currencies)})"),
        ],
    )
    return Target(
        "fx_rate",
        label,
        desired,
        existing,
        lambda r: (str(r["to_currency"]).strip(), str(r["valid_from"])[:10]),
        ("rate", "note"),
        pk=("workspace_id", "from_currency", "to_currency", "valid_from"),
    )


def action_status_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    label = "Ads suggestion marks (done / skipped)"
    rows = read_old(old["ads"], "action_status", [("select", "*")])
    if isinstance(rows, str):
        return skipped("ads_action_status", label, rows)
    desired, problems = [], []
    for r in rows:
        ids = stores.ids(BRAND_STORE.get(str(r.get("brand")), ""))
        if ids is None:
            problems.append(
                f"suggestion mark {r.get('action_id')} of unknown brand {r.get('brand')}"
            )
            continue
        desired.append(
            {
                **ids,
                "action_id": r["action_id"],
                "status": r["status"],
                "updated_by": r.get("updated_by"),
                "updated_at": r.get("updated_at"),
            }
        )
    existing = all_rows(new, "ads_action_status", [("select", "*"), in_stores(stores)])
    return Target(
        "ads_action_status",
        label,
        desired,
        existing,
        lambda r: (r["store_id"], r["action_id"]),
        ("status", "updated_by", "updated_at"),
        pk=("store_id", "action_id"),
        problems=problems,
    )


def action_history_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    label = "Ads suggestion mark history"
    rows = read_old(old["ads"], "action_history", [("select", "*"), ("order", "id.asc")])
    if isinstance(rows, str):
        return skipped("ads_action_history", label, rows)
    desired, problems = [], []
    for r in rows:
        ids = stores.ids(BRAND_STORE.get(str(r.get("brand")), ""))
        if ids is None:
            problems.append(f"history line {r.get('id')} of unknown brand {r.get('brand')}")
            continue
        desired.append(
            {
                **ids,
                "action_id": r["action_id"],
                "title": r.get("title") or "",
                "grp": r.get("grp") or "",
                "status": r["status"],
                "by_user": r.get("by_user"),
                "at": r.get("at"),
            }
        )
    existing = all_rows(new, "ads_action_history", [("select", "*"), in_stores(stores)])
    return Target(
        "ads_action_history",
        label,
        desired,
        existing,
        lambda r: (r["store_id"], r["action_id"], r["status"], canon(r.get("at"))),
        ("title", "grp", "by_user"),
        problems=problems,
    )


def concepts_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    label = "Creative saved ideas"
    rows = read_old(old["creative"], "concept", [("select", "*"), ("order", "id.asc")])
    if isinstance(rows, str):
        return skipped("creative_concept", label, rows)
    fields = (
        "hook",
        "angle",
        "message",
        "offer",
        "funnel_stage",
        "persona",
        "evidence",
        "origin",
        "status",
        "created_by",
        "updated_at",
    )
    desired, problems, left_out = [], [], []
    for r in rows:
        ids = stores.ids(str(r.get("store")))
        if ids is None:
            problems.append(f"idea {r.get('id')} of unknown store {r.get('store')}")
            continue
        if is_test_leftover(r):
            left_out.append(
                f"idea {r.get('id')} ('A new idea' by 'owner', {str(r.get('created_at'))[:16]})"
            )
            continue
        desired.append(
            {
                **ids,
                "title": r.get("title"),
                "created_at": r.get("created_at"),
                **{f: r.get(f) for f in fields},
            }
        )
    existing = all_rows(new, "creative_concept", [("select", "*"), in_stores(stores)])
    return Target(
        "creative_concept",
        label,
        desired,
        existing,
        lambda r: (r["store_id"], r.get("title"), canon(r.get("created_at"))),
        fields,
        problems=problems,
        left_out=left_out,
    )


def is_test_leftover(concept: dict[str, Any]) -> bool:
    """An idea saved by Creative's own test (tests/unit/creative/test_insights_service.py), not by the team.
    Until 27 Nov 2026 that test did not clear CPC's Meta settings, so when the tests ran with the live .env it
    saved a real row: title 'A new idea', by 'owner', and nothing else filled in."""
    return (
        concept.get("title") == "A new idea"
        and concept.get("created_by") == "owner"
        and not any(concept.get(f) for f in ("hook", "angle", "message", "offer", "persona"))
    )


def _tracking(
    new: Any, stores: Stores, numbers: set[str]
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """The new database's tracking rows for these tracking numbers, by (store id, number)."""
    found: dict[tuple[str, str], list[dict[str, Any]]] = {}
    numbers_list = sorted(numbers)
    for i in range(0, len(numbers_list), 100):
        batch = ",".join(f'"{n}"' for n in numbers_list[i : i + 100])
        for t in all_rows(
            new,
            "tracking",
            [
                ("select", "id,store_id,shipment_id,tracking_number"),
                in_stores(stores),
                ("tracking_number", f"in.({batch})"),
            ],
        ):
            found.setdefault((str(t["store_id"]), str(t["tracking_number"])), []).append(t)
    return found


def _number(value: Any) -> str:
    """A tracking number as the new database keeps it: upper case, no spaces."""
    return "".join(str(value or "").split()).upper()


def team_marks_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    label = "Shipping team marks and notes on parcels"
    rows = read_old(
        old["ops"],
        "tracking_numbers",
        [
            ("select", "id,store,tracking_number,team_mark,team_mark_by,team_mark_at,team_note"),
            ("or", "(team_mark.not.is.null,team_note.not.is.null)"),
        ],
    )
    if isinstance(rows, str):
        return skipped("team_mark", label, rows)
    tracking = _tracking(new, stores, {_number(r.get("tracking_number")) for r in rows})
    desired, problems = [], []
    for r in rows:
        ids = stores.ids(str(r.get("store")))
        number = _number(r.get("tracking_number"))
        hits = tracking.get((ids["store_id"], number), []) if ids else []
        if ids is None or len(hits) != 1:
            problems.append(
                f"mark on {number or '(no number)'}: "
                + ("not in the new database" if not hits else "more than one parcel has it")
            )
            continue
        desired.append(
            {
                **ids,
                "tracking_id": hits[0]["id"],
                "mark": r.get("team_mark"),
                "note": r.get("team_note"),
                "marked_by": r.get("team_mark_by") or "team",
                "marked_at": r.get("team_mark_at") or datetime.now(UTC).isoformat(),
            }
        )
    existing = all_rows(new, "team_mark", [("select", "*"), in_stores(stores)])
    # Ticks made in the new database by the carrier tracking check (scripts/mark_carrier_delivered.py) are not the old
    # database's to remove; a person's mark on the same parcel in the old database still wins.
    wanted = {str(d["tracking_id"]) for d in desired}
    existing = [
        m
        for m in existing
        if not (m.get("marked_by") == CARRIER_CHECK and str(m["tracking_id"]) not in wanted)
    ]
    return Target(
        "team_mark",
        label,
        desired,
        existing,
        lambda r: (r["tracking_id"],),
        ("mark", "note", "marked_by", "marked_at"),
        pk=("tracking_id",),
        problems=problems,
    )


def exceptions_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    label = "Shipping problems raised by a person (still open)"
    rows = read_old(
        old["ops"],
        "shipping_exceptions",
        [
            ("select", "*,tracking_numbers(tracking_number)"),
            ("source", "eq.person"),
            ("closed_at", "is.null"),
        ],
    )
    if isinstance(rows, str):
        return skipped("ship_exception", label, rows)
    numbers = {_number((r.get("tracking_numbers") or {}).get("tracking_number")) for r in rows}
    tracking = _tracking(new, stores, {n for n in numbers if n})
    desired, problems = [], []
    for r in rows:
        ids = stores.ids(str(r.get("store")))
        number = _number((r.get("tracking_numbers") or {}).get("tracking_number"))
        hits = tracking.get((ids["store_id"], number), []) if ids and number else []
        if ids is None or len(hits) != 1:
            problems.append(
                f"problem '{r.get('kind')}' on {number or '(no tracking number)'}: "
                + ("not in the new database" if not hits else "more than one parcel has it")
            )
            continue
        status = str(r.get("status") or "open")
        desired.append(
            {
                **ids,
                "shipment_id": hits[0]["shipment_id"],
                "tracking_id": hits[0]["id"],
                "kind": r.get("kind"),
                "severity": r.get("severity") or "amber",
                "source": "person",
                "detected_at": r.get("detected_at"),
                "description": r.get("description"),
                "status": EXCEPTION_STATUS.get(status, status),
                "owner": r.get("owner"),
                "resolution": r.get("resolution"),
                "closed_at": None,
            }
        )
    existing = all_rows(
        new, "ship_exception", [("select", "*"), in_stores(stores), ("source", "eq.person")]
    )
    return Target(
        "ship_exception",
        label,
        desired,
        existing,
        lambda r: (r.get("tracking_id"), r.get("kind"), canon(r.get("detected_at"))),
        ("shipment_id", "severity", "description", "status", "owner", "resolution"),
        problems=problems,
    )


def _sheet_package(r: dict[str, Any]) -> dict[str, Any]:
    """An old ops.amazon_mcf_sheet row back in the sheet's own shape (mcf_sheet.load), so the daily copy's
    row_for_sheet_row turns it into the very row the daily copy would have written (the inverse of row_for_db)."""
    return {
        "sfo_id": str(r.get("sfo_id") or ""),
        "package_number": r.get("package_key") or "",
        "store": r.get("store"),
        "displayable_order_id": r.get("order_number"),
        "order_status": r.get("order_status"),
        "received_at": r.get("received_on"),
        "speed": r.get("speed"),
        "tracking_number": r.get("tracking_number"),
        "carrier_code": r.get("carrier"),
        "shipped_at": r.get("shipped_on"),
        "estimated_arrival": r.get("arrives_by"),
        "tracking_status": r.get("tracking_status"),
        "tracking_status_text": r.get("tracking_status_text"),
        "delivered_at": r.get("delivered_at"),
        "last_event_at": r.get("last_event_at"),
        "last_event_city": r.get("last_event_city"),
        "last_event_state": r.get("last_event_state"),
        "sheet_flag": r.get("sheet_flag"),
        "fetched_at": r.get("checked_at"),
    }


def amazon_history_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    """Add-only (see the module notes): the old copies of the MCF sheet keep parcels today's sheet no longer lists
    (it starts on 29 Aug 2026), and no other table of the new database has them (MIGRATION_PLAN.md, "Missing Amazon
    parcels")."""
    label = "Amazon MCF sheet history (parcels the sheet no longer lists)"
    rows = read_old(old["ops"], "amazon_mcf_sheet", [("select", "*")])
    if isinstance(rows, str):
        return skipped("mcf_sheet_row", label, rows)
    have = all_rows(
        new, "mcf_sheet_row", [("select", "id,store_id,mcf_id,parcel,tracking"), in_stores(stores)]
    )

    def key(r: dict[str, Any]) -> tuple[str, str, str]:
        return (str(r["store_id"]), str(r.get("mcf_id") or ""), str(r.get("parcel") or ""))

    keys = {key(r) for r in have}
    numbers = {_number(r.get("tracking")) for r in have if r.get("tracking")}
    now = datetime.now(UTC)
    desired: list[dict[str, Any]] = []
    left_out: list[str] = []
    problems: list[str] = []
    for r in rows:
        ids = stores.ids(str(r.get("store")))
        if ids is None or not r.get("sfo_id"):
            problems.append(
                f"sheet row {str(r.get('sfo_id') or '(no MCF id)')[:20]}: store "
                f"{r.get('store') or '(none)'} is not RBP or CPC"
            )
            continue
        row = row_for_sheet_row(
            _sheet_package(r),
            now,
            {"id": ids["store_id"], "workspace_id": ids["workspace_id"]},
            None,
        )
        if key(row) in keys:
            desired.append(row)  # the daily copy has it: counted as already there, never changed
        elif not _number(row.get("tracking")):
            left_out.append("no tracking number yet (Amazon had not shipped it)")
        elif _number(row.get("tracking")) in numbers:
            left_out.append(
                "its tracking number is already in the new copy under another MCF id / parcel"
            )
        else:
            desired.append(row)
    wanted = {key(d) for d in desired}
    new_rows = [d for d in desired if key(d) not in keys]
    note = None
    if new_rows:
        delivered = sum(
            1 for r in new_rows if str(r.get("current_status") or "").upper() == "DELIVERED"
        )
        shipped = sorted(
            str(r.get("shipped_at") or "")[:10] for r in new_rows if r.get("shipped_at")
        )
        code = {str(s["id"]): c for c, s in stores.rows.items()}
        by_store = Counter(code.get(str(r["store_id"]), "?") for r in new_rows)
        note = (
            f"of the {len(new_rows)} to add: {delivered} delivered; "
            + ", ".join(f"{c} {n}" for c, n in sorted(by_store.items()))
            + (f"; shipped {shipped[0]} to {shipped[-1]}" if shipped else "")
        )
    return Target(
        "mcf_sheet_row",
        label,
        desired,
        [r for r in have if key(r) in wanted],
        key,
        (),
        problems=problems,
        left_out=left_out,
        left_out_why=None,
        add_only=True,
        bulk=True,
        note=note,
    )


BUILDERS: list[Callable[[dict[str, Any], Any, Stores], Target]] = [
    settings_target,
    rules_target,
    alerts_target,  # after the rules: it links each alert to its copied rule
    change_log_target,
    experiments_target,
    recommendations_target,
    fx_target,
    action_status_target,
    action_history_target,
    concepts_target,
    team_marks_target,
    exceptions_target,
    amazon_history_target,
]


# ------------------------------------------------------------------ doing it
def _row_for_db(row: dict[str, Any]) -> dict[str, Any]:
    """Drop the helper fields (starting with _) and empty creation times (the database fills them)."""
    out = {k: v for k, v in row.items() if not k.startswith("_")}
    for k in ("created_at", "updated_at"):
        if k in out and out[k] is None:
            out.pop(k)
    return out


def apply(new: Any, t: Target) -> None:
    """Remove, change, then add: the new database ends up with what the old one has. An add-only target only
    adds; a bulk one adds 500 rows per request (a plain insert: if the daily copy wrote one of those rows in the
    meantime, the database refuses the batch instead of overwriting it)."""
    if not t.add_only:
        for r in t.remove:
            new.delete_returning(t.table, [(f, f"eq.{r[f]}") for f in t.pk])
        for have, want in t.change:
            new.update(
                t.table, [(f, f"eq.{have[f]}") for f in t.pk], {f: want.get(f) for f in t.compare}
            )
    if t.bulk:
        rows = [_row_for_db(r) for r in t.add]
        for i in range(0, len(rows), 500):
            new.insert(t.table, rows[i : i + 500])  # PostgREST takes a list of rows as one insert
        return
    for r in t.add:
        new.insert(t.table, _row_for_db(r))


def report(t: Target) -> str:
    if t.skipped:
        return f"- {t.label}: SKIPPED, {t.skipped}"
    line = (
        f"- {t.label}: {t.same} already the same, add {len(t.add)}, change {len(t.change)}, "
        f"remove {len(t.remove)}"
    )
    if t.note:
        line += f"\n    {t.note}"
    if t.left_out and t.left_out_why:
        line += f"\n    left out on purpose {len(t.left_out)}: {t.left_out_why}"
    elif t.left_out:
        for why, n in Counter(t.left_out).most_common():
            line += f"\n    left out on purpose {n}: {why}"
    if t.problems:
        shown = "; ".join(t.problems[:5]) + (
            f"; and {len(t.problems) - 5} more" if len(t.problems) > 5 else ""
        )
        line += f"\n    could not copy {len(t.problems)}: {shown}"
    return line


def details(t: Target) -> dict[str, Any]:
    return {
        "table": t.table,
        "skipped": t.skipped,
        "problems": t.problems,
        "add": [_row_for_db(r) for r in t.add],
        "change": [
            {"now": {f: h.get(f) for f in t.compare}, "becomes": {f: w.get(f) for f in t.compare}}
            for h, w in t.change
        ],
        "remove": t.remove,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--write", action="store_true", help="copy for real (default: rehearsal, writes nothing)"
    )
    parser.add_argument(
        "--details", type=Path, help="save every row it would add / change / remove (JSON)"
    )
    args = parser.parse_args()
    old, new = connect(args.write)
    stores = Stores(
        {
            r["code"]: r
            for r in all_rows(new, "store", [("select", "id,workspace_id,code,timezone")])
            if r["code"] in BRAND_STORE.values()
        }
    )
    if len(stores.rows) != 2:
        raise SystemExit(
            "The new database does not have both stores (RBP and CPC). Nothing was done."
        )
    print(
        "COPY" if args.write else "REHEARSAL (nothing is written)", "- old database -> new database"
    )
    done: list[Target] = []
    for build in BUILDERS:
        t = build(old, new, stores).plan()
        if args.write and not t.skipped:
            try:
                apply(new, t)
            except SupabaseError as e:
                t.problems.append(f"the copy stopped here: {e.message[:200]}")
                print(report(t))
                done.append(t)
                break
        print(report(t))
        done.append(t)
    if args.details:
        args.details.write_text(
            json.dumps([details(t) for t in done], indent=2, default=str), encoding="utf-8"
        )
        print(f"Details: {args.details}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

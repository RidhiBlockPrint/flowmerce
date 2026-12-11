"""Copy the SEO & Blog module's data (its own SQLite file) into the ERP database's `flowmerce` schema:
Search Console, GA4, keywords, topics, articles and their revisions, review notes, the content calendar,
workflow runs, brand settings and the automation switch.

Runs by itself every 15 minutes inside the SEO scheduler (services/scheduler.py) when SEO_ERP_COPY=true, so
the ERP copy is never more than about 15 minutes behind. Only rows that changed since the last copy are sent.
scripts/copy_seo_to_erp.py runs the same copy by hand (with a rehearsal mode).

* Add-or-update only, never deletes. Each row's ERP id is made from its local id, so a second copy updates
  the same row instead of adding another.
* Turn SEO_ERP_COPY on in ONE place only (the Flowmerce whose SQLite file the team works in). Two copies with
  their own SQLite files would overwrite each other's rows, because their local ids overlap.
* Local people are not ERP members, so every person column (created_by, user_id, approved_by...) stays empty.
* Values the ERP tables do not allow are translated (the *_MAP dicts below).
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

BRAND_STORE = {"ridhi": "RBP", "cpc": "CPC"}
NS = uuid.UUID("6f1c2a7e-3b0d-4d7e-9a51-5e0f00c0ffee")
BATCH = 500

ARTICLE_STATUS_MAP = {"idea": "draft", "draft": "draft", "published": "published"}  # publish_requested: below
ARTICLE_ORIGIN_MAP = {"app": "app", "claude": "app", "shopify_admin": "shopify", "shopify_public": "shopify"}
TOPIC_STATUS_MAP = {"in_production": "drafting"}
TOPIC_SOURCE_MAP = {"claude": "ai", "excel": "import", "manual": "manual"}
REVIEW_KIND_MAP = {"approved": "approve", "changes_requested": "request_changes", "submitted": "comment"}
RUN_STATUS_MAP = {"succeeded": "ok", "skipped": "cancelled", "failed": "failed", "running": "running"}
INTENTS = {"informational", "commercial", "transactional", "navigational", "mixed"}
TOPIC_STATUSES = {"proposed", "approved", "drafting", "drafted", "published", "rejected", "parked"}

Rows = Callable[[str], list[dict[str, Any]]]
Stores = dict[str, dict[str, str]]  # store code -> {workspace_id, store_id}


def uid(kind: str, brand: str, local_id: Any) -> str:
    return str(uuid.uuid5(NS, f"{kind}:{brand}:{local_id}"))


def split_list(text: Any) -> list[str]:
    return [p.strip() for p in str(text or "").split(",") if p.strip()]


def as_json(text: Any) -> Any:
    try:
        return json.loads(text) if text else {}
    except ValueError:
        return {"text": str(text)}


def _intent(v: Any) -> str | None:
    return v if v in INTENTS else None


@dataclass
class Table:
    name: str
    on_conflict: str
    rows: list[dict[str, Any]]


@dataclass
class Plan:
    tables: list[Table] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def build(rows: Rows, stores: Stores) -> Plan:
    """Every row the ERP tables should hold, from the SEO SQLite file (read through `rows`)."""
    p = Plan()

    def ids(brand: str) -> dict[str, str] | None:
        return stores.get(BRAND_STORE.get(brand, ""))

    def add(name: str, on_conflict: str, out: list[dict[str, Any]]) -> None:
        p.tables.append(Table(name, on_conflict, out))

    add("gsc_page_daily", "store_id,day,page_url,source", [
        {**s, "day": r["date"], "page_url": r["page"], "clicks": r["clicks"] or 0,
         "impressions": r["impressions"] or 0, "ctr": r["ctr"], "position": r["position"],
         "source": r["source"], "pulled_at": r["imported_at"]}
        for r in rows("SELECT * FROM gsc_page_daily WHERE source != 'demo'") if (s := ids(r["brand_id"]))])

    add("gsc_page_query_period", "store_id,period_end,page_url,query,source", [
        {**s, "period_start": r["start_date"], "period_end": r["end_date"], "page_url": r["page"],
         "query": r["query"], "clicks": r["clicks"] or 0, "impressions": r["impressions"] or 0,
         "ctr": r["ctr"], "position": r["position"], "source": r["source"], "pulled_at": r["imported_at"]}
        for r in rows("SELECT * FROM gsc_query_period WHERE source != 'demo'") if (s := ids(r["brand_id"]))])

    add("ga4_landing_page_daily", "store_id,day,landing_page,source", [
        {**s, "day": r["date"], "landing_page": r["page_path"], "sessions": r["sessions"] or 0,
         "engaged_sessions": r["engaged_sessions"] or 0, "engagement_rate": r["engagement_rate"],
         "engagement_seconds": r["avg_engagement_seconds"], "key_events": r["key_events"],
         "source": r["source"], "pulled_at": r["imported_at"]}
        for r in rows("SELECT * FROM ga4_page_daily WHERE source != 'demo'") if (s := ids(r["brand_id"]))])
    p.notes.append("ga4_landing_page_daily.engagement_seconds holds the AVERAGE seconds per session.")

    add("seo_brand_settings", "store_id", [
        {**s, "settings": as_json(r["settings_json"]), "updated_at": r["updated_at"]}
        for r in rows("SELECT * FROM brand_settings") if (s := ids(r["brand_id"]))])
    add("seo_automation_state", "store_id", [
        {**s, "paused": bool(r["paused"]), "paused_at": r["paused_at"], "reason": r["reason"]}
        for r in rows("SELECT * FROM automation_state") if (s := ids(r["brand_id"]))])

    add("seo_keyword", "id", [
        {"id": uid("keyword", r["brand_id"], r["id"]), **s, "keyword": r["keyword"],
         "keyword_norm": r["keyword_norm"], "search_volume": r["search_volume"],
         "keyword_difficulty": r["keyword_difficulty"], "intent": _intent(r["intent"]),
         "source_tool": r["source_tool"], "source_date": str(r["source_date"])[:10] if r["source_date"] else None,
         "notes": r["notes"], "created_at": r["created_at"], "updated_at": r["updated_at"]}
        for r in rows("SELECT * FROM keywords") if (s := ids(r["brand_id"]))])

    topic_ids: set[int] = set()
    topics = []
    for r in rows("SELECT * FROM topics"):
        if not (s := ids(r["brand_id"])):
            continue
        topic_ids.add(r["id"])
        status = TOPIC_STATUS_MAP.get(r["status"], r["status"])
        topics.append({
            "id": uid("topic", r["brand_id"], r["id"]), **s, "title": r["title"],
            "primary_keyword": r["primary_keyword"], "keyword_norm": r["keyword_norm"],
            "secondary_keywords": split_list(r["secondary_keywords"]), "intent": _intent(r["intent"]),
            "search_volume": r["search_volume"], "keyword_difficulty": r["keyword_difficulty"],
            "volume_source": r["volume_source"], "rationale": r["rationale"], "notes": r["notes"],
            "validation_note": r["validation_note"],
            "status": status if status in TOPIC_STATUSES else "proposed",
            "source": TOPIC_SOURCE_MAP.get(r["source"], "manual"),
            "created_at": r["created_at"], "updated_at": r["updated_at"]})
    add("seo_topic", "id", topics)

    article_brand: dict[int, str] = {}
    arts = []
    for r in rows("SELECT * FROM articles"):
        b = r["brand_id"]
        if not (s := ids(b)):
            continue
        article_brand[r["id"]] = b
        if r["status"] == "publish_requested":
            status = "scheduled" if r["publish_at"] else "approved"
        else:
            status = ARTICLE_STATUS_MAP.get(r["status"], "draft")
        arts.append({
            "id": uid("article", b, r["id"]), **s,
            "topic_id": uid("topic", b, r["topic_id"]) if r["topic_id"] in topic_ids else None,
            "title": r["title"], "handle": r["handle"], "primary_keyword": r["primary_keyword"],
            "meta_title": r["meta_title"], "meta_description": r["meta_description"],
            "summary_html": r["summary_html"], "body_html": r["body_html"], "tags": split_list(r["tags"]),
            "author": r["author"], "image_url": r["image_url"], "image_alt": r["image_alt"],
            "status": status, "version": r["version"] or 1, "content_hash": r["content_hash"],
            "approved_hash": r["approved_hash"], "approved_at": r["approved_at"],
            "shopify_article_external_id": str(r["shopify_article_id"]) if r["shopify_article_id"] else None,
            "live_hash": r["live_hash"], "live_url": r["live_url"], "publish_at": r["publish_at"],
            "published_at": r["published_at"], "origin": ARTICLE_ORIGIN_MAP.get(r["origin"], "app"),
            "last_error": r["last_error"], "created_at": r["created_at"], "updated_at": r["updated_at"]})
    add("seo_article", "id", arts)

    revs = []
    for r in rows("SELECT * FROM article_revisions"):
        if (b := article_brand.get(r["article_id"])) and (s := ids(b)):
            revs.append({"id": uid("revision", b, r["id"]), **s, "article_id": uid("article", b, r["article_id"]),
                         "version": r["version"], "data": as_json(r["data_json"]),
                         "content_hash": r["content_hash"], "note": r["note"], "created_at": r["created_at"]})
    add("seo_article_revision", "id", revs)

    notes = []
    for r in rows("SELECT * FROM review_notes"):
        if (b := article_brand.get(r["article_id"])) and (s := ids(b)):
            who = f"{r['reviewer_name']}: " if r.get("reviewer_name") else ""
            notes.append({"id": uid("review", b, r["id"]), **s, "article_id": uid("article", b, r["article_id"]),
                          "kind": REVIEW_KIND_MAP.get(r["kind"], "comment"),
                          "note": f"{who}{r['note'] or ''}" or None, "version": r["version"],
                          "created_at": r["created_at"]})
    add("seo_review_note", "id", notes)

    # The ERP allows one calendar slot per store and day: a day's entries share one slot, all named in its note.
    slots: dict[tuple[str, str], dict[str, Any]] = {}
    for r in rows("SELECT * FROM content_schedule ORDER BY id"):
        b = r["brand_id"]
        if not (s := ids(b)):
            continue
        line = f"{r['action']}: {r['event_name'] or r['event_key'] or ''} ({r['status']})"
        art = uid("article", b, r["article_id"]) if r["article_id"] in article_brand else None
        if (slot := slots.get((b, r["run_on"]))) is not None:
            slot["note"] += "; " + line
            slot["article_id"] = slot["article_id"] or art
            continue
        slots[(b, r["run_on"])] = {"id": uid("slot", b, r["run_on"]), **s,
                                   "slot_at": f"{r['run_on']}T00:00:00Z", "article_id": art, "note": line}
    add("seo_schedule_slot", "id", list(slots.values()))

    add("seo_workflow_run", "id", [
        {"id": uid("run", r["brand_id"], r["id"]), **s, "stage": r["stage"],
         "status": RUN_STATUS_MAP.get(r["status"], "failed"), "trigger_kind": r["trigger_kind"],
         "message": r["message"], "error": r["error"], "details": as_json(r["details_json"]),
         "retry_of": None, "started_at": r["started_at"], "finished_at": r["finished_at"]}
        for r in rows("SELECT * FROM workflow_runs") if (s := ids(r["brand_id"]))])
    return p


# ------------------------------------------------------------------ sending only what changed
def _row_key(t: Table, r: dict[str, Any]) -> str:
    return "|".join(str(r.get(c)) for c in t.on_conflict.split(","))


def _digest(r: dict[str, Any]) -> str:
    return hashlib.sha1(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()


_sent: dict[str, dict[str, str]] = {}  # table -> row key -> digest of what was last sent (this process)
_lock = threading.Lock()


def changed(plan: Plan, sent: dict[str, dict[str, str]]) -> list[Table]:
    """The plan's rows that differ from what `sent` says was copied before."""
    out = []
    for t in plan.tables:
        before = sent.get(t.name, {})
        rows = [r for r in t.rows if before.get(_row_key(t, r)) != _digest(r)]
        if rows:
            out.append(Table(t.name, t.on_conflict, rows))
    return out


def remember(tables: list[Table], sent: dict[str, dict[str, str]]) -> None:
    for t in tables:
        seen = sent.setdefault(t.name, {})
        for r in t.rows:
            seen[_row_key(t, r)] = _digest(r)


def send(client: Any, tables: list[Table]) -> int:
    n = 0
    for t in tables:
        for i in range(0, len(t.rows), BATCH):
            client.upsert(t.name, t.rows[i:i + BATCH], on_conflict=t.on_conflict)
            n += len(t.rows[i:i + BATCH])
    return n


def erp_stores(client: Any) -> Stores:
    return {r["code"]: {"workspace_id": str(r["workspace_id"]), "store_id": str(r["id"])}
            for r in client.select("store", [("select", "id,code,workspace_id")]).rows}


def tick() -> int:
    """The scheduler's copy: send the rows that changed since the last copy. Returns rows sent (0 when off)."""
    from ..config import config
    from ..db import all_rows

    if not config.seo_erp_copy:
        return 0
    from ...shipping.config import shipping_config
    from ...shipping.supabase import SupabaseClient

    cfg = shipping_config()
    if cfg.schema != "flowmerce":
        log.warning("SEO copy to ERP is on, but SHIPPING_SCHEMA is not flowmerce: nothing copied.")
        return 0
    if not _lock.acquire(blocking=False):
        return 0
    try:
        client = SupabaseClient(cfg)
        stores = erp_stores(client)
        plan = build(lambda sql: all_rows(sql), stores)
        todo = changed(plan, _sent)
        n = send(client, todo)
        remember(todo, _sent)
        if n:
            log.info("SEO copy to ERP: %d row(s) in %s", n, ", ".join(t.name for t in todo))
        return n
    finally:
        _lock.release()

"""Learning from the team (owner request 2026-12-05): "make the SEO and blog agent learn from our behaviour, the blogs,
drafts, images and topics we choose, so that in future only scheduling them gives the results we want."

Claude and Gemini cannot be retrained, so Flowmerce keeps a memory instead: short lessons per brand, in three areas
(topics, writing, pictures), that go into every prompt of that kind.

  1. signals()   what people did since the last run, read from records Flowmerce already keeps (no cost):
                 topics approved / rejected / left untouched, how a Claude draft was changed before approval,
                 reviewers' change requests, revision instructions, pictures remade, changed and discarded,
                 and the live blogs that got the most and fewest search clicks.
  2. run()       once a week per brand (owner choice 2026-12-05), Claude reads those signals and the lessons already
                 in use, and proposes new lessons (each with its evidence) or replacements. About $0.40 a brand, from
                 the shared weekly Claude budget. Too few signals: no call, nothing spent.
  3. A person approves each lesson first (owner choice 2026-12-05). Only approved lessons reach the prompts
     (prompt_block). A lesson can be edited, rejected, or retired later.

Lessons never override the hard rules: no invented facts, and pictures show only the store's own products.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from ..audit import audit
from ..config import BRAND_IDS
from ..db import Row, all_rows, get, now, run
from ..util import HttpError, s, safe_json

log = logging.getLogger(__name__)

AREAS = ("topics", "writing", "pictures")
AREA_LABEL = {"topics": "Choosing topics", "writing": "Writing drafts", "pictures": "Pictures"}
EVERY_DAYS = 7               # owner choice: once a week
FIRST_LOOK_DAYS = 90         # the first run reads the last 90 days
RETRY_HOURS = 6              # after a failed run
MIN_SIGNALS = 3              # fewer than this: nothing to learn from, no Claude call
MAX_IN_PROMPT = 15           # approved lessons per area sent with a prompt (newest first)
IGNORED_AFTER_DAYS = 14      # a Claude topic nobody approved or rejected in two weeks counts as passed over

_TAGS = re.compile(r"<[^>]+>")


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", _TAGS.sub(" ", html or "").replace("&nbsp;", " ").replace("&amp;", "&")).strip()


def _blocks(html: str) -> list[str]:
    parts = re.split(r"(?=<(?:h[1-6]|p|ul|ol|blockquote|table|figure)\b)", html or "", flags=re.I)
    return [b for b in (_plain(p) for p in parts) if b]


def _ago(days: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


# ---------------------------------------------------------------- 1. what the team did

def signals(brand_id: str, since: str) -> dict[str, Any]:
    """Everything people decided since `since`, in short form. Only reads; costs nothing."""
    out: dict[str, Any] = {}

    rows = all_rows("""SELECT title, primary_keyword, source, status, notes, rationale FROM topics
                       WHERE brand_id = ? AND updated_at >= ? AND status IN ('approved','in_production','rejected')
                       ORDER BY updated_at DESC LIMIT 60""", brand_id, since)
    out["topicsChosen"] = [{"title": r["title"], "keyword": r["primary_keyword"], "from": r["source"]}
                           for r in rows if r["status"] != "rejected"]
    out["topicsRejected"] = [{"title": r["title"], "keyword": r["primary_keyword"], "from": r["source"],
                              "note": s(r["notes"], 300)} for r in rows if r["status"] == "rejected"]
    out["topicsPassedOver"] = [{"title": r["title"], "keyword": r["primary_keyword"]} for r in all_rows(
        """SELECT title, primary_keyword FROM topics WHERE brand_id = ? AND source = 'claude' AND status IN ('proposed','validated')
           AND created_at >= ? AND created_at <= ? ORDER BY created_at DESC LIMIT 20""", brand_id, since, _ago(IGNORED_AFTER_DAYS))]

    edits = []
    for a in all_rows("""SELECT id, title, body_html, meta_title, meta_description, status FROM articles
                         WHERE brand_id = ? AND updated_at >= ? AND status IN ('approved','publish_requested','scheduled','published')
                         ORDER BY updated_at DESC LIMIT 12""", brand_id, since):
        first = get("SELECT data_json, note FROM article_revisions WHERE article_id = ? ORDER BY version LIMIT 1", a["id"])
        if not first or "AI" not in (first["note"] or "") and "Claude" not in (first["note"] or ""):
            continue                     # only drafts Claude wrote: what people changed in them is the lesson
        d = safe_json(first["data_json"], {})
        old_b, new_b = _blocks(d.get("body_html", "")), _blocks(a["body_html"])
        removed = [x for x in old_b if x not in new_b]
        added = [x for x in new_b if x not in old_b]
        fields = [f for f in ("title", "meta_title", "meta_description") if (d.get(f) or "") != (a[f] or "")]
        if not removed and not added and not fields:
            edits.append({"article": a["title"], "changed": "nothing: approved as Claude wrote it"})
            continue
        edits.append({"article": a["title"],
                      "titleBefore": d.get("title", "") if "title" in fields else None, "titleAfter": a["title"] if "title" in fields else None,
                      "fieldsChanged": fields,
                      "wordsBefore": len(" ".join(old_b).split()), "wordsAfter": len(" ".join(new_b).split()),
                      "paragraphsRemoved": [s(x, 280) for x in removed[:5]], "paragraphsAdded": [s(x, 280) for x in added[:5]]})
    out["draftEdits"] = edits

    out["changeRequests"] = [s(r["note"], 400) for r in all_rows(
        """SELECT n.note FROM review_notes n JOIN articles a ON a.id = n.article_id
           WHERE a.brand_id = ? AND n.kind = 'changes_requested' AND n.created_at >= ? AND n.note != '' ORDER BY n.created_at DESC LIMIT 20""",
        brand_id, since)]
    out["revisionRequests"] = [s(safe_json(r["input_json"], {}).get("instructions", ""), 400) for r in all_rows(
        """SELECT input_json FROM ai_jobs WHERE brand_id = ? AND task_type = 'content_revision' AND created_at >= ?
           ORDER BY created_at DESC LIMIT 20""", brand_id, since)]
    out["revisionRequests"] = [x for x in out["revisionRequests"] if x]

    pics = all_rows("""SELECT mode, instruction, status, slot FROM picture_studio WHERE brand_id = ? AND created_at >= ?
                       ORDER BY created_at DESC LIMIT 60""", brand_id, since)
    out["pictureChangeRequests"] = [s(p["instruction"], 300) for p in pics if p["mode"] == "change" and p["instruction"]][:20]
    out["picturesRemade"] = sum(1 for p in pics if p["mode"] == "remake")
    out["picturesDiscarded"] = [s(r["summary"].split(": ", 1)[-1], 300) for r in all_rows(
        """SELECT summary FROM audit_log WHERE brand_id = ? AND action = 'article.scene_discarded' AND ts >= ? ORDER BY ts DESC LIMIT 20""",
        brand_id, since)]
    kept = []
    for sc in all_rows("""SELECT sc.description, sc.image_url, a.body_html FROM article_scenes sc JOIN articles a ON a.id = sc.article_id
                          WHERE sc.brand_id = ? AND sc.status = 'ready' AND sc.updated_at >= ? ORDER BY sc.updated_at DESC LIMIT 40""",
                       brand_id, since):
        if sc["image_url"] and sc["image_url"] in (sc["body_html"] or ""):
            kept.append(s(sc["description"], 200))
    out["picturesKept"] = kept[:12]

    out["searchResults"] = _performance(brand_id)
    return out


def _performance(brand_id: str) -> dict[str, list[dict]]:
    """The live blogs with the most and the fewest Search Console clicks in the last 28 days (only blogs live 28+ days)."""
    rows = all_rows("""SELECT a.title, SUM(g.clicks) clicks, SUM(g.impressions) impressions, AVG(g.position) position
                       FROM articles a JOIN gsc_page_daily g ON g.brand_id = a.brand_id AND g.page = a.live_url
                       WHERE a.brand_id = ? AND a.shopify_published = 1 AND a.live_url != '' AND g.date >= ?
                         AND (a.published_at IS NULL OR a.published_at <= ?)
                       GROUP BY a.id HAVING SUM(g.impressions) > 0 ORDER BY clicks DESC""",
                    brand_id, _ago(28)[:10], _ago(28))
    fmt = [{"title": r["title"], "clicks": int(r["clicks"] or 0), "impressions": int(r["impressions"] or 0),
            "position": round(float(r["position"] or 0), 1)} for r in rows]
    if len(fmt) < 4:
        return {"best": fmt, "worst": []}
    return {"best": fmt[:5], "worst": fmt[-5:][::-1]}


def count(sig: dict[str, Any]) -> int:
    """How many separate things people did: what decides whether a run is worth a Claude call."""
    n = 0
    for k in ("topicsChosen", "topicsRejected", "topicsPassedOver", "draftEdits", "changeRequests", "revisionRequests",
              "pictureChangeRequests", "picturesDiscarded", "picturesKept"):
        n += len(sig.get(k) or [])
    return n + int(sig.get("picturesRemade") or 0)


# ---------------------------------------------------------------- 2. the weekly run

def last_run(brand_id: str) -> Row | None:
    return get("SELECT * FROM learning_runs WHERE brand_id = ? ORDER BY id DESC LIMIT 1", brand_id)


def _since(brand_id: str) -> str:
    ok = get("SELECT started_at FROM learning_runs WHERE brand_id = ? AND status IN ('done','skipped') ORDER BY id DESC LIMIT 1", brand_id)
    return ok["started_at"] if ok else _ago(FIRST_LOOK_DAYS)


def next_run_at(brand_id: str) -> str:
    r = last_run(brand_id)
    if not r:
        return now()
    hours = RETRY_HOURS if r["status"] == "failed" else EVERY_DAYS * 24
    t = datetime.fromisoformat(r["started_at"].replace("Z", "+00:00")) + timedelta(hours=hours)
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def is_due(brand_id: str) -> bool:
    r = last_run(brand_id)
    return not r or (r["status"] != "running" and next_run_at(brand_id) <= now())


def lessons(brand_id: str, status: str | None = None) -> list[Row]:
    if status:
        return all_rows("SELECT * FROM learned_lessons WHERE brand_id = ? AND status = ? ORDER BY area, id DESC", brand_id, status)
    return all_rows("SELECT * FROM learned_lessons WHERE brand_id = ? ORDER BY id DESC", brand_id)


def run_now(brand_id: str, user: Row | None = None, trigger: str = "scheduler") -> Row:
    """Read the signals and, when there are enough, ask Claude for lessons. Returns the run."""
    from ..integrations import claude
    from . import ai_budget
    from .brands import brand, brand_settings
    if brand_id not in BRAND_IDS:
        raise HttpError(400, "Unknown brand.")
    r = last_run(brand_id)
    if r and r["status"] == "running" and r["started_at"] > _ago(1 / 24):
        raise HttpError(409, "Flowmerce is already learning from this brand's choices. Wait a minute.", "busy")
    since = _since(brand_id)
    sig = signals(brand_id, since)
    n = count(sig)
    rid = run("INSERT INTO learning_runs (brand_id, trigger, status, since, signals_json, started_at) VALUES (?,?,?,?,?,?)",
              brand_id, trigger, "running", since, json.dumps(sig, ensure_ascii=False), now()).last_id

    def finish(status: str, message: str, proposed: int = 0, cost: float = 0.0) -> Row:
        run("UPDATE learning_runs SET status = ?, message = ?, proposed = ?, cost_usd = ?, finished_at = ? WHERE id = ?",
            status, message, proposed, cost, now(), rid)
        return get("SELECT * FROM learning_runs WHERE id = ?", rid)  # type: ignore[return-value]

    if n < MIN_SIGNALS:
        return finish("skipped", f"Only {n} choice{'s' if n != 1 else ''} since the last look: too few to learn from. Nothing was spent.")
    if not claude.configured():
        return finish("failed", "ANTHROPIC_API_KEY is not set, so Claude could not read the choices.")
    try:
        ai_budget.check("learning")
    except HttpError as e:
        return finish("failed", e.message)
    current = [{"id": x["id"], "area": x["area"], "lesson": x["lesson"]} for x in lessons(brand_id, "approved")]
    waiting = [{"area": x["area"], "lesson": x["lesson"]} for x in lessons(brand_id, "proposed")]
    rejected = [{"area": x["area"], "lesson": x["lesson"]} for x in all_rows(
        "SELECT area, lesson FROM learned_lessons WHERE brand_id = ? AND status = 'rejected' ORDER BY id DESC LIMIT 30", brand_id)]
    try:
        data, _model = claude.learn_lessons(brand(brand_id), brand_settings(brand_id), sig, current, waiting, rejected)
    except claude.ClaudeError as e:
        cost = ai_budget.record(claude.take_usage(), brand_id, "learning")
        return finish("failed", f"Claude could not write the lessons: {e}", cost=cost)
    cost = ai_budget.record(claude.take_usage(), brand_id, "learning")
    ids = {x["id"] for x in current}
    made = 0
    for item in (data.get("lessons") or [])[:12]:
        area, text = item.get("area"), s(item.get("lesson"), 400).strip()
        if area not in AREAS or not text:
            continue
        rep = item.get("replaces")
        run("""INSERT INTO learned_lessons (brand_id, area, lesson, evidence, examples, status, run_id, replaces_id, created_at, updated_at)
               VALUES (?,?,?,?,?, 'proposed', ?,?,?,?)""", brand_id, area, text, s(item.get("evidence"), 800),
            max(0, int(item.get("examples") or 0)), rid, rep if isinstance(rep, int) and rep in ids else None, now(), now())
        made += 1
    if user:
        audit(user, "learning.run", "brand", brand_id, brand_id, f"{made} new lesson(s) proposed from {n} choices")
    return finish("done", f"Read {n} choices since {since[:10]}; {made} new lesson{'s' if made != 1 else ''} to review.", made, cost)


def tick() -> None:
    """Called by the scheduler: each brand whose weekly look is due."""
    for b in BRAND_IDS:
        if not is_due(b):
            continue
        try:
            run_now(b)
        except Exception:  # noqa: BLE001 — one brand's failure must not stop the other
            log.exception("Learning run for %s failed", b)


# ---------------------------------------------------------------- 3. a person decides

def decide(user: Row, lesson_id: int, decision: str, text: str | None = None) -> Row:
    """approve | reject | retire | restore (a rejected or retired lesson back to waiting). `text` edits the lesson first."""
    x = get("SELECT * FROM learned_lessons WHERE id = ?", lesson_id)
    if not x:
        raise HttpError(404, "Lesson not found.")
    allowed = {"approve": ("proposed",), "reject": ("proposed",), "retire": ("approved",), "restore": ("rejected", "retired")}
    if decision not in allowed:
        raise HttpError(400, "Decision must be approve, reject, retire or restore.")
    if x["status"] not in allowed[decision]:
        raise HttpError(409, f"A lesson that is {x['status']} cannot be {decision}d.")
    lesson = s(text, 400).strip() if text is not None else x["lesson"]
    if not lesson:
        raise HttpError(400, "A lesson needs some text.")
    status = {"approve": "approved", "reject": "rejected", "retire": "retired", "restore": "proposed"}[decision]
    run("UPDATE learned_lessons SET status = ?, lesson = ?, decided_by = ?, decided_at = ?, updated_at = ? WHERE id = ?",
        status, lesson, user["id"], now(), now(), lesson_id)
    if decision == "approve" and x["replaces_id"]:
        run("UPDATE learned_lessons SET status = 'retired', updated_at = ? WHERE id = ? AND status = 'approved'", now(), x["replaces_id"])
    audit(user, f"learning.{decision}", "lesson", lesson_id, x["brand_id"], f"[{x['area']}] {s(lesson, 160)}")
    return get("SELECT * FROM learned_lessons WHERE id = ?", lesson_id)  # type: ignore[return-value]


def add(user: Row, brand_id: str, area: str, text: str) -> Row:
    """A lesson a person writes themselves: approved at once."""
    if brand_id not in BRAND_IDS or area not in AREAS:
        raise HttpError(400, "Choose a brand and an area.")
    lesson = s(text, 400).strip()
    if not lesson:
        raise HttpError(400, "A lesson needs some text.")
    lid = run("""INSERT INTO learned_lessons (brand_id, area, lesson, evidence, status, decided_by, decided_at, created_at, updated_at)
                 VALUES (?,?,?, 'Written by a person', 'approved', ?,?,?,?)""", brand_id, area, lesson, user["id"], now(), now(), now()).last_id
    audit(user, "learning.add", "lesson", lid, brand_id, f"[{area}] {s(lesson, 160)}")
    return get("SELECT * FROM learned_lessons WHERE id = ?", lid)  # type: ignore[return-value]


# ---------------------------------------------------------------- what the prompts get

def prompt_lines(brand_id: str, areas: tuple[str, ...]) -> list[str]:
    """The approved lessons for these areas, newest first, at most MAX_IN_PROMPT each."""
    out: list[str] = []
    for area in areas:
        rows = all_rows("""SELECT lesson FROM learned_lessons WHERE brand_id = ? AND area = ? AND status = 'approved'
                           ORDER BY COALESCE(decided_at, created_at) DESC LIMIT ?""", brand_id, area, MAX_IN_PROMPT)
        out += [f"- {AREA_LABEL[area]}: {r['lesson']}" for r in rows]
    return out


def prompt_block(brand_id: str, areas: tuple[str, ...]) -> str:
    """For a prompt: the approved lessons, or "" when there are none (or the lessons table is not there yet)."""
    try:
        lines = prompt_lines(brand_id, areas)
    except Exception:  # noqa: BLE001 — a prompt must never fail because of its lessons
        log.exception("Could not read the learned lessons")
        return ""
    if not lines:
        return ""
    return "\n".join(["Lessons learned from this team's past choices (the team approved each one; follow them, but they never "
                      "override the rule against invented facts or the rule that pictures show only the store's own products):", *lines])


def overview(brand_ids: list[str]) -> dict[str, Any]:
    """What the Learning page shows, for one or both brands, in one answer."""
    out = []
    for b in brand_ids:
        rows = lessons(b)
        lr = last_run(b)
        out.append({"brand": b, "lastRun": lr and {k: lr[k] for k in ("id", "status", "message", "proposed", "cost_usd", "started_at", "finished_at", "since")},
                    "nextRunAt": next_run_at(b),
                    "lessons": [{k: x[k] for k in ("id", "area", "lesson", "evidence", "examples", "status", "replaces_id", "decided_at", "created_at")}
                                for x in rows if x["status"] in ("proposed", "approved")]
                               + [{k: x[k] for k in ("id", "area", "lesson", "evidence", "examples", "status", "replaces_id", "decided_at", "created_at")}
                                  for x in rows if x["status"] in ("rejected", "retired")][:20]})
    return {"brands": out, "everyDays": EVERY_DAYS, "areas": AREA_LABEL}

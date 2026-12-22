"""Learning from the team (owner request 2026-12-05): "make the SEO and blog agent learn from our behaviour, the blogs,
drafts, images and topics we choose, so that in future only scheduling them gives the results we want."

Claude and Gemini cannot be retrained, so Flowmerce keeps a memory instead: short lessons per brand, in three areas
(topics, writing, pictures), that go into every prompt of that kind.

  1. signals()   what people did since the last run, read from records Flowmerce already keeps (no cost). What Flowmerce
                 did by itself (automatic approvals, the quality check and its Claude revisions, added photos) is left
                 out: it says nothing about the team's taste (owner, 2026-12-22).
                 topics approved / rejected / left untouched, how a Claude draft was changed before approval,
                 reviewers' change requests, revision instructions, pictures remade, changed and discarded,
                 and the live blogs that got the most and fewest search clicks.
  2. run()       once a week per brand (owner choice 2026-12-05), Claude reads those signals and the lessons already
                 in use, and proposes new lessons (each with its evidence) or replacements. About $0.40 a brand, from
                 the shared weekly Claude budget. Too few signals: no call, nothing spent.
  3. A person approves each lesson first (owner choice 2026-12-05). Only approved lessons reach the prompts
     (prompt_block). A lesson can be edited, rejected, or retired later.

Lessons are there to improve the blogs, never to change their character (owner, 2026-12-22): the brand's voice wins over
every lesson, a lesson that would force the same wording or layout on every blog is not proposed, and caution() marks the
ones a person should read twice. They never override the hard rules: no invented facts, and pictures show only the
store's own products.

When something fails: a person's own decision or "Look now" shows the error. A failed weekly look is kept as a failed run
and tried again after RETRY_HOURS; one cut off by a restart after RUN_LIMIT_HOURS. Lessons that cannot be read are left out
of the prompt and logged.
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

_AVOID = re.compile(r"\b(never|avoid|not|cut|drop|remove|delete|skip|without|instead of|rather than|stop|leave out)\b|n['’]t\b", re.I)
_CLAUSE = re.compile(r"[.;:,]\s|\b(?:and|then|but)\b", re.I)

AREAS = ("topics", "writing", "pictures")
AREA_LABEL = {"topics": "Choosing topics", "writing": "Writing drafts", "pictures": "Pictures"}
EVERY_DAYS = 7               # owner choice: once a week
FIRST_LOOK_DAYS = 90         # the first run reads the last 90 days
RETRY_HOURS = 6              # after a failed run
RUN_LIMIT_HOURS = 1          # a run still "running" after this was cut off (a restart): look again
MIN_EXAMPLES = 2             # one choice is not a pattern
SET_WORDING_WORDS = 4        # a quoted passage this long in a writing lesson is a sentence every blog would share
MIN_SIGNALS = 3              # fewer than this: nothing to learn from, no Claude call
MAX_IN_PROMPT = 15           # approved lessons per area sent with a prompt (newest first)
IGNORED_AFTER_DAYS = 14      # a Claude topic nobody approved or rejected in two weeks counts as passed over

_TAGS = re.compile(r"<[^>]+>")
# "..." or '...'; a single quote only counts at the edge of a word, so "the reader's" does not open a quotation.
_QUOTED = re.compile(r"[\"“]([^\"“”]+)[\"”]|(?<!\w)['‘](.+?)['’](?!\w)")


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", _TAGS.sub(" ", html or "").replace("&nbsp;", " ").replace("&amp;", "&")).strip()


def _blocks(html: str) -> list[str]:
    parts = re.split(r"(?=<(?:h[1-6]|p|ul|ol|blockquote|table|figure)\b)", html or "", flags=re.I)
    return [b for b in (_plain(p) for p in parts) if b]


def _ago(days: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _earlier(moment: str, days: float) -> str:
    return (datetime.fromisoformat(moment.replace("Z", "+00:00")) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


# ---------------------------------------------------------------- 1. what the team did

def signals(brand_id: str, since: str) -> dict[str, Any]:
    """Everything people decided since `since`, in short form. Only reads; costs nothing."""
    out: dict[str, Any] = {}

    rows = all_rows("""SELECT title, primary_keyword, source, status, notes, rationale FROM topics t
                       WHERE brand_id = ? AND updated_at >= ? AND status IN ('approved','in_production','rejected')
                         AND (status = 'rejected' OR (SELECT action FROM audit_log WHERE entity_type = 'topic' AND entity_id = CAST(t.id AS TEXT)
                              AND action IN ('topic.approve','topic.decision','topic.auto_approve') ORDER BY id DESC LIMIT 1) IS NOT 'topic.auto_approve')
                       ORDER BY updated_at DESC LIMIT 60""", brand_id, since)
    out["topicsChosen"] = [{"title": r["title"], "keyword": r["primary_keyword"], "from": r["source"]}
                           for r in rows if r["status"] != "rejected"]
    out["topicsRejected"] = [{"title": r["title"], "keyword": r["primary_keyword"], "from": r["source"],
                              "note": s(r["notes"], 300)} for r in rows if r["status"] == "rejected"]
    out["topicsPassedOver"] = [{"title": r["title"], "keyword": r["primary_keyword"]} for r in all_rows(
        # Those that reached two weeks since the last look. Ideas from a run where Flowmerce picks the topic itself were
        # never put to the team, so leaving them says nothing.
        """SELECT title, primary_keyword FROM topics WHERE brand_id = ? AND source = 'claude' AND status IN ('proposed','validated')
           AND created_at >= ? AND created_at < ?
           AND id NOT IN (SELECT p.value FROM ai_jobs j, json_each(j.result_json, '$.topicIds') p
                          WHERE j.brand_id = topics.brand_id AND j.task_type = 'topic_research'
                            AND j.id IN (SELECT research_job_id FROM autopilot_runs WHERE research_job_id IS NOT NULL))
           ORDER BY created_at DESC LIMIT 20""", brand_id, _earlier(since, IGNORED_AFTER_DAYS), _ago(IGNORED_AFTER_DAYS))]

    drafts = all_rows("""SELECT id, title, body_html, approved_by FROM articles
                         WHERE brand_id = ? AND updated_at >= ? AND status IN ('approved','publish_requested','scheduled','published')
                         ORDER BY updated_at DESC LIMIT 12""", brand_id, since)
    out["draftEdits"] = [e for e in map(_draft_edit, drafts) if e]

    out["changeRequests"] = [s(r["note"], 400) for r in all_rows(
        """SELECT n.note FROM review_notes n JOIN articles a ON a.id = n.article_id
           WHERE a.brand_id = ? AND n.kind = 'changes_requested' AND n.created_at >= ? AND n.note != '' ORDER BY n.created_at DESC LIMIT 20""",
        brand_id, since)]
    out["revisionRequests"] = [s(safe_json(r["input_json"], {}).get("instructions", ""), 400) for r in all_rows(
        """SELECT input_json FROM ai_jobs WHERE brand_id = ? AND task_type = 'content_revision' AND created_by IS NOT NULL AND created_at >= ?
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
                          WHERE sc.brand_id = ? AND sc.status = 'ready' AND a.approved_by IS NOT NULL AND sc.updated_at >= ? ORDER BY sc.updated_at DESC LIMIT 40""",
                       brand_id, since):
        if sc["image_url"] and sc["image_url"] in (sc["body_html"] or ""):
            kept.append(s(sc["description"], 200))
    out["picturesKept"] = kept[:12]

    out["searchResults"] = _performance(brand_id)
    return out


def _draft_edit(a: Row) -> dict[str, Any] | None:
    """What people changed in one of Claude's drafts, each saved version against the one before it. None when it was not
    Claude's draft, or when nobody touched it and nobody approved it (Flowmerce did)."""
    versions = all_rows("SELECT data_json, note, user_id FROM article_revisions WHERE article_id = ? ORDER BY version", a["id"])
    first_note = (versions[0]["note"] or "") if versions else ""
    if "AI" not in first_note and "Claude" not in first_note:
        return None
    removed: list[str] = []
    added: list[str] = []
    fields: dict[str, tuple[str, str]] = {}      # field: (before the first person changed it, after the last one did)
    for before, after in zip(versions, versions[1:]):
        if after["user_id"] is None or "made by AI" in (after["note"] or ""):
            continue                     # Flowmerce or Claude saved it, or a person only put a made picture in
        old, new = safe_json(before["data_json"], {}), safe_json(after["data_json"], {})
        old_b, new_b = _blocks(old.get("body_html", "")), _blocks(new.get("body_html", ""))
        removed += [x for x in old_b if x not in new_b]
        added += [x for x in new_b if x not in old_b]
        for f in ("title", "meta_title", "meta_description"):
            was, became = old.get(f) or "", new.get(f) or ""
            if was != became:
                fields[f] = (fields[f][0] if f in fields else was, became)
    # What a person tried and took back is not a change.
    final = _blocks(a["body_html"])
    added = [x for x in added if x in final and x not in removed]
    removed = [x for x in removed if x not in final]
    fields = {f: v for f, v in fields.items() if v[0] != v[1]}
    title = fields.get("title", (None, None))
    if not (removed or added or fields):
        return {"article": a["title"], "changed": "nothing: a person approved it as Claude wrote it"} if a["approved_by"] is not None else None
    return {"article": a["title"], "titleBefore": title[0], "titleAfter": title[1], "fieldsChanged": list(fields),
            "wordsRemoved": len(" ".join(removed).split()), "wordsAdded": len(" ".join(added).split()),
            "paragraphsRemoved": [s(x, 280) for x in removed[:5]], "paragraphsAdded": [s(x, 280) for x in added[:5]]}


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
    """The last look that was learned from. A quiet week that was skipped does not count: its few choices are kept and add up."""
    ok = get("SELECT started_at FROM learning_runs WHERE brand_id = ? AND status = 'done' ORDER BY id DESC LIMIT 1", brand_id)
    return ok["started_at"] if ok else _ago(FIRST_LOOK_DAYS)


def next_run_at(brand_id: str) -> str:
    r = last_run(brand_id)
    if not r:
        return now()
    hours = {"failed": RETRY_HOURS, "running": RUN_LIMIT_HOURS}.get(r["status"], EVERY_DAYS * 24)
    t = datetime.fromisoformat(r["started_at"].replace("Z", "+00:00")) + timedelta(hours=hours)
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def is_due(brand_id: str) -> bool:
    return next_run_at(brand_id) <= now()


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
    if r and r["status"] == "running" and r["started_at"] > _ago(RUN_LIMIT_HOURS / 24):
        raise HttpError(409, "Flowmerce is already learning from this brand's choices. Wait a minute.", "busy")
    run("UPDATE learning_runs SET status = 'failed', message = 'Cut off before it finished (a restart).', finished_at = ? WHERE brand_id = ? AND status = 'running'",
        now(), brand_id)
    since = _since(brand_id)
    sig = signals(brand_id, since)
    n = count(sig)
    rid = run("INSERT INTO learning_runs (brand_id, trigger, status, since, signals_json, started_at) VALUES (?,?,?,?,?,?)",
              brand_id, trigger, "running", since, json.dumps({**sig, "peopleOnly": True}, ensure_ascii=False), now()).last_id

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
    except Exception as e:  # noqa: BLE001 — closed as failed, so it waits RETRY_HOURS instead of being paid for every hour
        log.exception("Learning run %s for %s failed", rid, brand_id)
        cost = ai_budget.record(claude.take_usage(), brand_id, "learning")
        return finish("failed", f"Unexpected error while reading the choices: {type(e).__name__}", cost=cost)
    cost = ai_budget.record(claude.take_usage(), brand_id, "learning")
    try:
        made = _propose(brand_id, rid, data.get("lessons") or [], {x["id"] for x in current})
    except Exception as e:  # noqa: BLE001 — as above: Claude is paid by now
        log.exception("Lessons of learning run %s for %s could not be saved", rid, brand_id)
        return finish("failed", f"The lessons could not be saved: {type(e).__name__}", cost=cost)
    if user:
        audit(user, "learning.run", "brand", brand_id, brand_id, f"{made} new lesson(s) proposed from {n} choices")
    return finish("done", f"Read {n} choices since {since[:10]}; {made} new lesson{'s' if made != 1 else ''} to review.", made, cost)


def _propose(brand_id: str, run_id: int, items: list[dict[str, Any]], in_use: set[int]) -> int:
    """Save Claude's lessons for a person to decide, without those that would make every blog alike. Returns how many."""
    made = 0
    for item in items[:12]:
        area, text = item.get("area"), s(item.get("lesson"), 400).strip()
        if area not in AREAS or not text:
            continue
        if int(item.get("examples") or 0) < MIN_EXAMPLES or item.get("same_in_every_blog") or sets_wording(area, text):
            log.info("Lesson for %s not proposed (one example, or it would make every blog alike): %s", brand_id, text)
            continue
        rep = item.get("replaces")
        run("""INSERT INTO learned_lessons (brand_id, area, lesson, evidence, examples, status, run_id, replaces_id, created_at, updated_at)
               VALUES (?,?,?,?,?, 'proposed', ?,?,?,?)""", brand_id, area, text, s(item.get("evidence"), 800),
            int(item["examples"]), run_id, rep if isinstance(rep, int) and rep in in_use else None, now(), now())
        made += 1
    return made


def tick() -> None:
    """Called by the scheduler: each brand whose weekly look is due."""
    for b in BRAND_IDS:
        if not is_due(b):
            continue
        try:
            run_now(b)
        except Exception:  # noqa: BLE001 — one brand's failure must not stop the other
            log.exception("Learning run for %s failed", b)


# ---------------------------------------------------------------- lessons to read twice

def sets_wording(area: str, lesson: str) -> bool:
    """A writing lesson that quotes a sentence to use: every blog would then say the same words. A quotation the lesson
    tells Claude to avoid ("Cut filler like ...") is the opposite, and welcome. Only the instruction right before the
    quotation counts: "Cut the introduction and open with ..." still sets the wording."""
    if area != "writing":
        return False
    end, avoided = 0, False
    for m in _QUOTED.finditer(lesson):
        said_before = lesson[end:m.start()]
        if said_before.strip(" ,") not in ("", "or", "and"):      # 'x' or 'y': both belong to the same instruction
            avoided = bool(_AVOID.search(_CLAUSE.split(said_before)[-1]))
        end = m.end()
        if len((m[1] or m[2]).split()) >= SET_WORDING_WORDS and not avoided:
            return True
    return False


def _people_only_runs(brand_id: str) -> set[int]:
    """The runs that read only what people did. Those before 22 Dec 2026 also counted Flowmerce's own automatic changes."""
    return {r["id"] for r in all_rows("SELECT id, signals_json FROM learning_runs WHERE brand_id = ?", brand_id)
            if safe_json(r["signals_json"], {}).get("peopleOnly")}


def caution(x: Row, people_only: set[int]) -> str:
    """Why a person should read this lesson twice before using it, or ""."""
    why = []
    if x["run_id"] and x["run_id"] not in people_only:
        why.append("Flowmerce's own automatic changes were counted as the team's when this was suggested, so it may not be what your team wants.")
    if sets_wording(x["area"], x["lesson"]):
        why.append("It quotes set wording, which could make every blog sound the same.")
    return " ".join(why)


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
    return "\n".join(["Lessons learned from this team's past choices (the team approved each one). Use them as guidance to improve this "
                      "piece, not as a template. The brand's own documents, voice and standing instructions always win over a lesson, and so "
                      "do the rule against invented facts, the rule that pictures show only the store's own products, and any camera view, "
                      "light or setting this request asks for. Never repeat the same sentence, opening, heading pattern or picture "
                      "arrangement from one blog to the next because of a lesson:", *lines])


_SHOWN = ("id", "area", "lesson", "evidence", "examples", "status", "replaces_id", "decided_at", "created_at")


def overview(brand_ids: list[str]) -> dict[str, Any]:
    """What the Learning page shows, for one or both brands, in one answer."""
    out = []
    for b in brand_ids:
        rows = lessons(b)
        people_only = _people_only_runs(b)
        lr = last_run(b)
        out.append({"brand": b, "lastRun": lr and {k: lr[k] for k in ("id", "status", "message", "proposed", "cost_usd", "started_at", "finished_at", "since")},
                    "nextRunAt": next_run_at(b),
                    "lessons": [{**{k: x[k] for k in _SHOWN}, "caution": caution(x, people_only)}
                                for x in rows if x["status"] in ("proposed", "approved")]
                               + [{k: x[k] for k in _SHOWN} for x in rows if x["status"] in ("rejected", "retired")][:20]})
    return {"brands": out, "everyDays": EVERY_DAYS, "areas": AREA_LABEL}

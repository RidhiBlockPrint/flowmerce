"""The Instagram content engine, part A: once a week Flowmerce studies what is current in the United
States and writes ideas for both stores, for a person to approve (owner, 22 Dec 2026: "Yes, build
part A"; docs/plans/instagram-content-engine.md).

One read (`read_week`): the shared study (engine_study.py), then one list per store
(engine_write.py), the plain checks (engine_checks.py), and only then the week's ideas are stored
and last week's untouched ones make room. Nothing is posted, no ad or shop is changed, and an idea
becomes a post only when somebody approves it (engine_ideas.py).

The background thread looks every 15 minutes, on the copy of Flowmerce that runs the jobs, and reads
from Monday 8:00 India time; a missed Monday is made up later in the week. "Read again" does the
same by hand. The week's row in the database is the lock (engine_data.claim_week), so two copies
never pay twice.

Error strategy
  * loud, before a cent is spent: no Claude key, no brand guide on this computer, or not enough of
    the week's money (`check_can_read`). "Read again" shows the reason; the job waits quietly and
    the page says why;
  * a read that fails part-way keeps last week's ideas, says why on the page, and the job tries
    again 6 hours later, 3 times a week at most, from the study it already paid for. Running out
    of money is final for the week;
  * a read that took so long that a newer one took the week over stops before it writes another
    idea list;
  * quiet, logged and noted: a source that is missing (engine_inputs.py, engine_study.py);
  * the log: every idea and page left out, with the reason.
Memory and processor: text only, one read a week on its own thread, nothing kept afterwards.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, date, datetime, timedelta
from typing import Any, Final
from zoneinfo import ZoneInfo

from ..seo.config import config as seo_config
from ..seo.integrations import claude
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import (
    checks,
    data,
    engine_budget,
    engine_checks,
    engine_data,
    engine_inputs,
    engine_study,
    engine_write,
    pack_data,
    script,
    script_data,
    service,
)
from .config import BRANDS, TEAM_TIMEZONE, content_engine_on

log = logging.getLogger(__name__)

Row = dict[str, Any]
START_HOUR: Final = 8  # Monday, team time (India)
EVERY_SECONDS: Final = 15 * 60
MAX_TRIES: Final = 3  # a week, by the job itself
RETRY_AFTER: Final = timedelta(hours=6)
STALE_AFTER: Final = timedelta(minutes=35)  # a read still "running" after this was cut off
CUT_OFF: Final = "The read stopped half-way (Flowmerce was restarted, or Claude took too long)."

_stop = threading.Event()
_thread: threading.Thread | None = None


class NothingWrittenError(Exception):
    """The read worked but left nothing to show; said on the page."""


class TakenOverError(Exception):
    """A newer read has the week: this one stops spending and stores nothing."""


def monday_of(now: datetime) -> date:
    """The Monday of this week where the team works: the week's name everywhere."""
    today = _local(now).date()
    return today - timedelta(days=today.weekday())


def _local(now: datetime) -> datetime:
    return now.astimezone(ZoneInfo(TEAM_TIMEZONE))


# ------------------------------------------------------------------------------- may it run now?
def check_can_read(promised: float) -> None:
    """Raise HttpError with what to do when a read cannot be paid for or written properly.
    `promised` is the money kept for final packs and scripts still to write."""
    if not claude.configured():
        raise HttpError(412, "Claude is not connected on this server.", "pending_setup")
    without = [str(seo_config.brands[b].name) for b in BRANDS if not engine_inputs.guide(b)]
    if without:
        raise HttpError(
            412,
            f"The brand guide of {' and '.join(without)} is not on this server, so no ideas are "
            "written: without it they would not sound like the brand.",
            "pending_setup",
        )
    engine_budget.check(engine_budget.READ, promised)


def _promised(now: datetime) -> float:
    """The week's money kept for final packs and scripts still to write: a new read never takes it
    (owner, 22 Dec 2026). Nothing is promised before their tables are in the database."""
    packs = pack_data.owed_usd(now)
    try:
        rows = script_data.open_scripts(data.store(BRANDS[0])["workspace_id"])
    except SupabaseError as e:
        if not engine_data.not_set_up(e):
            raise
        return packs
    return round(packs + script.promised_usd(rows, now), 2)


def is_running(week: Row | None, now: datetime) -> bool:
    """Whether a read is under way; one older than STALE_AFTER was cut off."""
    return bool(
        week
        and week["state"] == engine_data.RUNNING
        and now - datetime.fromisoformat(week["started_at"]) < STALE_AFTER
    )


def is_due(week: Row | None, now: datetime) -> bool:
    """Whether the job should read now: from Monday START_HOUR, until the week's ideas are there or
    MAX_TRIES failed, RETRY_AFTER apart."""
    local = _local(now)
    if local.weekday() == 0 and local.hour < START_HOUR:
        return False
    if week is None:
        return True
    if week["state"] == engine_data.READY or is_running(week, now) or week["tries"] >= MAX_TRIES:
        return False
    return now - datetime.fromisoformat(week["started_at"]) >= RETRY_AFTER


# --------------------------------------------------------------------------------------- the read
def start(by: str, now: datetime) -> None:
    """ "Read again" (or the first read): check, claim the week, and read in the background."""
    check_can_read(_promised(now))
    workspace, monday = data.store(BRANDS[0])["workspace_id"], monday_of(now)
    stored = engine_data.week(workspace, monday)
    if is_running(stored, now):
        return
    claimed = engine_data.claim_week(stored, workspace, monday, by, now)
    if claimed is None:
        return  # somebody else pressed it at the same moment: theirs is running
    threading.Thread(
        target=read_week, args=(claimed, now), name="instagram-ideas", daemon=True
    ).start()


def read_week(claimed: Row, now: datetime) -> None:
    """One read of a week already claimed. Never raises: the page reads the outcome."""
    spent: list[float] = []
    notes: list[str] = []
    try:
        study, ideas, dropped = _written(claimed, now, notes, spent)
        _keep(claimed, study, ideas, dropped, notes, _cost(claimed, spent))
    except TakenOverError:
        log.warning("Instagram ideas: a newer read took the week over; this one stopped.")
    except (NothingWrittenError, claude.ClaudeError) as e:
        _fail(claimed, str(e), _cost(claimed, spent))
    except HttpError as e:
        _fail(claimed, e.message, _cost(claimed, spent), final=e.code == "daily_limit")
    except SupabaseError as e:
        _fail(claimed, f"The database did not answer: {e.message}", _cost(claimed, spent))
    except Exception as e:  # noqa: BLE001 - background thread boundary; shown on the page
        log.exception("Instagram ideas: the read crashed")
        _fail(claimed, f"Unexpected error: {type(e).__name__}", _cost(claimed, spent))


def _written(
    claimed: Row, now: datetime, notes: list[str], spent: list[float]
) -> tuple[engine_study.Study, dict[str, list[Row]], list[Row]]:
    """The study and each store's checked ideas, with everything that was left out."""
    brands = engine_inputs.similar_brands(notes)
    today = _local(now).date()
    study = _study(claimed, today, brands, notes, spent)
    if not study.findings:
        notes.append("No finding could be confirmed on its own page: only our own figures count.")
    frame = service._frame(service._stores("all"), now)
    ideas: dict[str, list[Row]] = {}
    dropped = list(study.dropped)
    for brand in BRANDS:
        others = [i for rows in ideas.values() for i in rows]
        _keep_the_week(claimed, {"cost_usd": _cost(claimed, spent)})
        ideas[brand], left_out = _for_store(
            brand, claimed, now, frame, study.findings, others, brands, notes, spent
        )
        dropped += left_out
    if not any(ideas.values()):
        raise NothingWrittenError(
            "None of the ideas passed the checks, so none is shown. Read again to try once more."
        )
    return study, ideas, dropped


def _study(
    claimed: Row, today: date, brands: list[str], notes: list[str], spent: list[float]
) -> engine_study.Study:
    """The week's study: the one a failed try already paid for, or a new one, stored at once."""
    if saved := engine_data.saved_study(claimed):
        log.info("Instagram ideas: the study of the earlier try is used again.")
        notes.extend(n for n in saved["notes"] if n not in notes)
        return engine_study.Study(
            engine_study.by_code(saved["findings"]),
            saved["dropped"],
            saved["trend_notes"],
            saved["pattern_notes"],
        )
    study = engine_study.study(today, brands, notes, spent)
    _keep_the_week(claimed, _learned(study, study.dropped, notes, _cost(claimed, spent)))
    return study


def _learned(study: engine_study.Study, dropped: list[Row], notes: list[str], cost: float) -> Row:
    """The study as the week's row keeps it."""
    return {
        "trend_notes": study.trend_notes,
        "pattern_notes": study.pattern_notes,
        "findings": list(study.findings.values()),
        "dropped": dropped,
        "notes": notes,
        "cost_usd": cost,
    }


def _keep_the_week(claimed: Row, values: Row) -> None:
    """Store what is known so far; stop here when a newer read has the week."""
    if not engine_data.save_try(claimed, values):
        raise TakenOverError


def _for_store(
    brand: str,
    claimed: Row,
    now: datetime,
    frame: Row,
    findings: dict[str, Row],
    others: list[Row],
    other_brands: list[str],
    notes: list[str],
    spent: list[float],
) -> tuple[list[Row], list[Row]]:
    """One store's ideas as they will be stored, and those left out."""
    today = date.fromisoformat(frame["today"])
    figures, best = engine_inputs.figures(brand, now, notes)
    products = engine_inputs.products(brand, best, date.fromisoformat(claimed["week"]))
    if not products:
        notes.append(f"No product photos of {seo_config.brands[brand].name} were found.")
        return [], []
    used, passed = engine_inputs.used(brand, today)
    known = engine_checks.Known(
        findings=findings,
        figures=figures,
        products=products,
        formats=[x["key"] for x in frame["lists"]["format"]],
        purposes=[x["key"] for x in frame["lists"]["purpose"]],
        used=[*used, *(form for i in others for form in engine_checks.both_forms(i))],
        other_brands=other_brands,
        confirmed_claims=checks.confirmed_for(brand),
    )
    days = posting_days(brand, frame, [])
    written = engine_write.write_ideas(
        engine_write.Material(
            brand=brand,
            guide=engine_inputs.guide(brand),
            products=products,
            findings=findings,
            figures=figures,
            passed=passed,
            other_store=[i["title"] for i in others],
            first_day=days.free_day("reel") or today,
            formats=list(known.formats),
            purposes=list(known.purposes),
            confirmed_claims=known.confirmed_claims,
        ),
        notes,
        spent,
    )
    kept, dropped = engine_checks.checked_ideas(written, known, days)
    rows = [_stored(claimed, brand, n, i, known) for n, i in enumerate(kept, 1)]
    return rows, dropped


def posting_days(brand: str, frame: Row, taken: list[str]) -> engine_checks.Days:
    """The store's free posting days from today: no post there yet, none of `taken`, and none held
    by an idea the team changed (those stay when new ones come)."""
    store, today = data.store(brand), date.fromisoformat(frame["today"])
    last = today + timedelta(days=engine_checks.MAX_DAYS_AHEAD)
    posts = data.posts_between([store["id"]], today, last)
    waiting = engine_data.open_ideas([store["id"]])
    held = [str(i["proposed_day"]) for i in waiting if int(i["version"]) > 1]
    busy = {str(p["publish_day"]) for p in posts if not p.get("archived")}
    return engine_checks.Days(today, service._on_time(frame, today), busy | set(taken) | set(held))


def _stored(claimed: Row, brand: str, n: int, idea: Row, known: engine_checks.Known) -> Row:
    """An idea as ig_idea keeps it. Links, our figure and the pattern are the confirmed words, put
    in here; Claude only named their codes."""
    store = data.store(brand)
    pattern = known.findings.get(idea["pattern_id"]) if idea["pattern_id"][:1] == "B" else None
    trends = [known.findings[c] for c in idea["trend_ids"] if c in known.findings]
    proof = [*trends, *([pattern] if pattern else [])]
    products = [known.products[c] for c in idea["product_codes"]]
    return {
        "id": engine_data.idea_id(claimed, brand, n),
        "workspace_id": store["workspace_id"],
        "store_id": store["id"],
        "title": idea["title"][:300],
        "description": idea["what_happens"][:5000],
        "format": idea["format"],
        "purpose": idea["purpose"],
        "products": [{"id": p["id"], "title": p["title"]} for p in products],
        "source": engine_data.BY,
        "engine_state": engine_data.PROPOSED,
        "week": claimed["week"],
        "who_for": idea["who_for"][:500],
        "why_now": idea["why_now"][:1000],
        "pattern": pattern["what"][:1000] if pattern else "",
        "difference": idea["difference"][:1000],
        "own_figure": known.figures.get(idea["figure_id"], "")[:500],
        "sources": [
            {"kind": f["kind"], "title": f["title"][:200], "url": f["page"], "site": f["site"]}
            for f in proof
        ],
        "proposed_day": idea["day"],
        "created_by": engine_data.BY,
        "updated_by": engine_data.BY,
    }


def _keep(
    claimed: Row,
    study: engine_study.Study,
    ideas: dict[str, list[Row]],
    dropped: list[Row],
    notes: list[str],
    cost: float,
) -> None:
    """Store the study, then the ideas, then let the older untouched ones go, and only then call the
    week ready. A store that got no new idea keeps its older ones."""
    for d in dropped:
        log.info("Instagram ideas: left out %s: %s", d["what"], d["why"])
    _keep_the_week(claimed, _learned(study, dropped, notes, cost))
    engine_data.add_ideas([row for rows in ideas.values() for row in rows])
    for brand, rows in ideas.items():
        if rows:
            engine_data.retire_untouched(data.store(brand)["id"], [r["id"] for r in rows])
    engine_data.save_try(claimed, {"state": engine_data.READY, "finished_at": data.now_iso()})


def _cost(claimed: Row, spent: list[float]) -> float:
    """What the week has cost, earlier tries included."""
    return round(float(claimed.get("cost_usd") or 0) + sum(spent), 4)


def _fail(claimed: Row, message: str, cost: float, final: bool = False) -> None:
    """Say why there are no new ideas; the earlier ones stay. `final`: the job does not try again
    this week (a person still can)."""
    log.warning("Instagram ideas: the read failed after $%.2f: %s", cost, message)
    values: Row = {"state": engine_data.FAILED, "error": message[:1000], "cost_usd": cost}
    if final:
        values["tries"] = max(MAX_TRIES, int(claimed["tries"]))
    try:
        engine_data.save_try(claimed, values)
    except SupabaseError as e:  # the row stays "running" and counts as cut off after STALE_AFTER
        log.error("Instagram ideas: the failure could not be stored (%s)", e.message)


# ---------------------------------------------------------------------------------- every Monday
def run_due(now: datetime) -> bool:
    """One look: read the week if it is due. Whether it read."""
    if not content_engine_on():
        return False
    workspace, monday = data.store(BRANDS[0])["workspace_id"], monday_of(now)
    stored = engine_data.week(workspace, monday)
    if not is_due(stored, now):
        return False
    try:
        check_can_read(_promised(now))
    except HttpError as e:
        log.info("Instagram ideas: waiting: %s", e.message)
        return False
    claimed = engine_data.claim_week(stored, workspace, monday, engine_data.BY, now)
    if claimed is None:
        return False
    read_week(claimed, now)
    return True


def _loop() -> None:
    if _stop.wait(180):  # after the reads that start with the server
        return
    while not _stop.is_set():
        try:
            run_due(datetime.now(UTC))
        except Exception:  # noqa: BLE001 - never let the thread die
            log.exception("Instagram ideas: the weekly look crashed")
        if _stop.wait(EVERY_SECONDS):
            return


def start_background() -> bool:
    """Start the weekly job's thread, unless the engine is off or this process runs no jobs."""
    global _thread
    if not content_engine_on() or not seo_config.scheduler or (_thread and _thread.is_alive()):
        return False
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="instagram-ideas-weekly", daemon=True)
    _thread.start()
    return True

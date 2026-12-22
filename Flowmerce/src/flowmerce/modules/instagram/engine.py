"""The Instagram content engine, part A: once a week Flowmerce studies what is current in the United
States and writes ideas for both stores, for a person to approve (owner, 22 Dec 2026: "Yes, build
part A"; docs/plans/instagram-content-engine.md).

One read (`read_week`): which days of each store need an idea (week_plan.py), the shared study
(engine_study.py), then one list per store that needs one (engine_write.py), the plain checks
(engine_checks.py), and only then the week's ideas are stored and last week's untouched ones make
room. Nothing is posted, no ad or shop is changed, and an idea becomes a post only when somebody
approves it (engine_ideas.py).

The background thread looks every 15 minutes, on the copy of Flowmerce that runs the jobs, and reads
from Monday 8:00 India time; a missed Monday is made up later in the week. "Read again" does the
same by hand. "Write ideas again" (`write_again`) writes only one store's list anew, from the study
already paid for, after the month's focus changed (instagram-content-planner-fixes.md, 3.1). The
week's row in the database is the lock (engine_data.claim_week), so two copies never pay twice.

Error strategy
  * loud, before a cent is spent: no Claude key, no brand guide on this computer, or not enough of
    the week's money (`check_can_read`). "Read again" shows the reason; the job waits quietly and
    the page says why;
  * a read that fails part-way keeps last week's ideas, says why on the page, and the job tries
    again 6 hours later, 3 times a week at most, from the study it already paid for. Running out
    of money is final for the week;
  * when neither store needs an idea the read does not start and nothing is spent; the job counts
    the week as looked at, with the reason;
  * "Write ideas again" that fails keeps the earlier ideas and the finished week, says why, and is
    never tried again by itself;
  * a read that took so long that a newer one took the week over stops before it writes another
    idea list;
  * quiet, logged and noted: a source that is missing (engine_inputs.py, engine_study.py);
  * the log: every idea and page left out, with the reason.
Memory and processor: text only, one read a week on its own thread, nothing kept afterwards.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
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
    week_plan,
)
from .config import BRANDS, TEAM_TIMEZONE, content_engine_on

log = logging.getLogger(__name__)

Row = dict[str, Any]
START_HOUR: Final = 8  # Monday, team time (India)
EVERY_SECONDS: Final = 15 * 60
MAX_TRIES: Final = 3  # a week, by the job itself
RETRY_AFTER: Final = timedelta(hours=6)
STALE_AFTER: Final = timedelta(minutes=35)  # a read still "running" after this was cut off
REWRITE_CUT_OFF: Final = "The ideas were not written again: it stopped half-way."
CUT_OFF: Final = "The read stopped half-way (Flowmerce was restarted, or Claude took too long)."
NO_STUDY: Final = "There is no study of this week to write from: press Read now first."
PUSHED_AT_LEAST: Final = 2  # ideas with a product to push; fewer is said on the page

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
def check_can_read(promised: float, kinds: tuple[str, ...]) -> None:
    """Raise HttpError with what to do when these calls cannot be paid for or written properly.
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
    engine_budget.check(kinds, promised)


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
    """Whether a read, or one store's list, is being written; one older than STALE_AFTER was cut
    off."""
    return bool(
        week
        and (week["state"] == engine_data.RUNNING or is_rewrite(week))
        and now - datetime.fromisoformat(week["started_at"]) < STALE_AFTER
    )


def is_rewrite(week: Row) -> bool:
    """Whether a finished week had one store's ideas being written again when it was last stored."""
    return week["state"] == engine_data.READY and not week["finished_at"]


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
    workspace, monday = data.store(BRANDS[0])["workspace_id"], monday_of(now)
    need = _needs(now)
    if not need.stores:
        raise HttpError(409, " ".join(need.why_not.values()), "nothing_needed")
    check_can_read(_promised(now), engine_budget.read_kinds(len(need.stores)))
    stored = engine_data.week(workspace, monday)
    if is_running(stored, now):
        return
    claimed = engine_data.claim_week(stored, workspace, monday, by, now)
    if claimed is None:
        return  # somebody else pressed it at the same moment: theirs is running
    _in_background(read_week, claimed, now)


def write_again(brand: str, by: str, now: datetime) -> None:
    """ "Write ideas again": one store's list anew from the week's study, in the background."""
    if brand not in BRANDS:
        raise service.InputError("Choose Ridhi or Cotton Print Club.")
    workspace, monday = data.store(brand)["workspace_id"], monday_of(now)
    stored = engine_data.week(workspace, monday)
    if is_running(stored, now):
        return
    if not stored or stored["state"] != engine_data.READY or not engine_data.saved_study(stored):
        raise HttpError(409, NO_STUDY, "nothing_needed")
    if why := _needs(now).why_not.get(brand):
        raise HttpError(409, why, "nothing_needed")
    check_can_read(_promised(now), (engine_budget.IDEAS,))
    claimed = engine_data.claim_rewrite(stored, by, now)
    if claimed is None:
        return
    _in_background(rewrite, claimed, brand, now)


def _in_background(work: Callable[..., None], *args: Any) -> None:
    threading.Thread(target=work, args=args, name="instagram-ideas", daemon=True).start()


def read_week(claimed: Row, now: datetime) -> None:
    """One read of a week already claimed. Never raises: the page reads the outcome."""

    def work(notes: list[str], spent: list[float]) -> None:
        study, ideas, dropped = _written(claimed, now, notes, spent)
        _keep(claimed, study, ideas, dropped, notes, _cost(claimed, spent))

    _carefully(claimed, work, _fail)


def rewrite(claimed: Row, brand: str, now: datetime) -> None:
    """One store's list written again, in a week claimed for it. Never raises, as read_week."""

    def work(notes: list[str], spent: list[float]) -> None:
        rows, dropped = _written_again(claimed, brand, now, notes, spent)
        _keep_again(claimed, brand, rows, dropped, notes, _cost(claimed, spent))

    def fail(week: Row, message: str, cost: float, final: bool = False) -> None:
        name = str(seo_config.brands[brand].name)
        _fail_again(week, f"{name}'s ideas were not written again: {message}", cost)

    _carefully(claimed, work, fail)


def _carefully(
    claimed: Row, work: Callable[[list[str], list[float]], None], fail: Callable[..., None]
) -> None:
    """Do the work with its notes and spending; whatever goes wrong is stored by `fail`."""
    spent: list[float] = []
    try:
        work([], spent)
    except TakenOverError:
        log.warning("Instagram ideas: a newer read took the week over; this one stopped.")
    except (NothingWrittenError, claude.ClaudeError) as e:
        fail(claimed, str(e), _cost(claimed, spent))
    except HttpError as e:
        fail(claimed, e.message, _cost(claimed, spent), final=e.code == "daily_limit")
    except SupabaseError as e:
        fail(claimed, f"The database did not answer: {e.message}", _cost(claimed, spent))
    except Exception as e:  # noqa: BLE001 - background thread boundary; shown on the page
        log.exception("Instagram ideas: the read crashed")
        fail(claimed, f"Unexpected error: {type(e).__name__}", _cost(claimed, spent))


@dataclass(frozen=True)
class Needs:
    """Which stores need ideas this week, and what is planned already."""

    seen: engine_inputs.Ahead
    frame: Row
    stores: dict[str, list[week_plan.IdeaDay]]  # each store that needs ideas, with its days
    why_not: dict[str, str]  # each other store, with the reason


def _needs(now: datetime) -> Needs:
    frame = service._frame(service._stores("all"), now)
    seen = engine_inputs.ahead(date.fromisoformat(frame["today"]))
    return needs(seen, frame, monday_of(now), date.fromisoformat(frame["today"]))


def needs(seen: engine_inputs.Ahead, frame: Row, monday: date, today: date) -> Needs:
    """What each store needs when the week of `monday` is read on `today`."""
    stores, why_not = {}, {}
    for brand in BRANDS:
        calendar = engine_inputs.calendar(brand, seen, frame)
        if days := week_plan.days_needed(calendar, monday, today):
            stores[brand] = days
        else:
            why_not[brand] = engine_inputs.why_no_ideas(brand, calendar, monday, seen.until)
    return Needs(seen, frame, stores, why_not)


def _written(
    claimed: Row, now: datetime, notes: list[str], spent: list[float]
) -> tuple[engine_study.Study, dict[str, list[Row]], list[Row]]:
    """The study and the checked ideas of each store that needs some, with everything that was left
    out."""
    need = _needs(now)
    notes.extend(need.why_not.values())
    if not need.stores:  # the calendar filled up since the read was asked for
        raise NothingWrittenError(" ".join(notes))
    brands = engine_inputs.similar_brands(notes)
    today = _local(now).date()
    study = _study(claimed, today, brands, notes, spent)
    if not study.findings:
        notes.append("No finding could be confirmed on its own page: only our own figures count.")
    ideas: dict[str, list[Row]] = {}
    dropped = list(study.dropped)
    for brand in need.stores:
        others = [i for rows in ideas.values() for i in rows]
        _keep_the_week(claimed, {"cost_usd": _cost(claimed, spent)})
        ideas[brand], left_out = _for_store(
            brand, claimed, now, need, study.findings, others, brands, notes, spent
        )
        dropped += left_out
    if not any(ideas.values()):
        raise NothingWrittenError(
            "None of the ideas passed the checks, so none is shown. Read again to try once more."
        )
    return study, ideas, dropped


def _written_again(
    claimed: Row, brand: str, now: datetime, notes: list[str], spent: list[float]
) -> tuple[list[Row], list[Row]]:
    """One store's new list and what was left out. Never a new study."""
    saved = engine_data.saved_study(claimed)
    if saved is None:
        raise NothingWrittenError(NO_STUDY)
    need = _needs(now)
    if brand not in need.stores:
        raise NothingWrittenError(need.why_not[brand])
    store_id = data.store(brand)["id"]
    others = [i for i in need.seen.ideas if i["store_id"] != store_id]
    rows, dropped = _for_store(
        brand,
        claimed,
        now,
        need,
        engine_study.by_code(saved["findings"]),
        others,
        engine_inputs.similar_brands(notes),
        notes,
        spent,
    )
    if not rows:
        raise NothingWrittenError("none of the new ideas passed the checks.")
    return rows, dropped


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
    need: Needs,
    findings: dict[str, Row],
    others: list[Row],
    other_brands: list[str],
    notes: list[str],
    spent: list[float],
) -> tuple[list[Row], list[Row]]:
    """One store's ideas as they will be stored, and those left out."""
    without_focus = f"{need.seen.no_focus} The ideas were written without a focus."
    if need.seen.no_focus and without_focus not in notes:
        notes.append(without_focus)
    days = {f"D{n}": d for n, d in enumerate(need.stores[brand], 1)}
    focus = engine_inputs.to_push(brand, need.seen, need.stores[brand])
    figures, best = engine_inputs.figures(brand, now, notes)
    products = engine_inputs.products(
        brand,
        best,
        date.fromisoformat(claimed["week"]),
        [p["id"] for month in focus.values() for p in month["products"]],
    )
    if not products:
        notes.append(f"No product photos of {seo_config.brands[brand].name} were found.")
        return [], []
    used, passed = engine_inputs.used(
        brand,
        date.fromisoformat(need.frame["today"]),
        rewritten=claimed["week"] if is_rewrite(claimed) else None,
    )
    known = engine_checks.Known(
        findings=findings,
        figures=figures,
        products=products,
        used=[*used, *(form for i in others for form in engine_checks.both_forms(i))],
        other_brands=other_brands,
        confirmed_claims=checks.confirmed_for(brand),
        plans=engine_inputs.month_plans(brand, focus, products, notes),
    )
    written = engine_write.write_ideas(
        engine_write.Material(
            brand=brand,
            guide=engine_inputs.guide(brand),
            products=products,
            findings=findings,
            figures=figures,
            passed=passed,
            other_store=[i["title"] for i in others],
            days=days,
            plans=known.plans,
            confirmed_claims=known.confirmed_claims,
        ),
        notes,
        spent,
    )
    checked = engine_checks.checked_ideas(written, known, days)
    notes.extend(_missing(brand, checked, known))
    rows = [_stored(claimed, brand, n, i, known) for n, i in enumerate(checked.kept, 1)]
    return rows, [{**d, "brand": brand} for d in checked.dropped]


def _missing(brand: str, checked: engine_checks.Checked, known: engine_checks.Known) -> list[str]:
    """What the page says about a list that is not all it should be: the days without an idea, and
    too few ideas with the products to push."""
    name, out = str(seo_config.brands[brand].name), []
    if checked.without:
        days = ", ".join(f"{d.day:%A} {d.day.day} {d.day:%B}" for d in checked.without)
        out.append(f"{name} has no idea for {days}: none passed the checks.")
    push = {code for plan in known.plans.values() for code in plan.products}
    pushed = [i for i in checked.kept if push & set(i["product_codes"])]
    if push and len(pushed) < min(PUSHED_AT_LEAST, len(checked.kept)):
        out.append(f"Only {len(pushed)} of {name}'s ideas use a product you want to push.")
    return out


def _stored(claimed: Row, brand: str, n: int, idea: Row, known: engine_checks.Known) -> Row:
    """An idea as ig_idea keeps it. Links, our figure and the pattern are the confirmed words, put
    in here; Claude only named their codes."""
    store = data.store(brand)
    pattern = known.findings.get(idea["pattern_id"]) if idea["pattern_id"][:1] == "B" else None
    trends = [known.findings[c] for c in idea["trend_ids"] if c in known.findings]
    proof = [*trends, *([pattern] if pattern else [])]
    plan = engine_checks.month_plan(idea, known, date.fromisoformat(idea["day"]))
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
        ]
        + ([{"kind": "plan", "title": f"Your plan for {plan.name}"}] if plan else []),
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


def _keep_again(
    claimed: Row, brand: str, rows: list[Row], dropped: list[Row], notes: list[str], cost: float
) -> None:
    """Store one store's new list. The other store's ideas, notes and left-out list stay."""
    saved = engine_data.saved_study(claimed) or {"dropped": [], "notes": []}
    name = str(seo_config.brands[brand].name)
    learned = {
        "dropped": [d for d in saved["dropped"] if d.get("brand") != brand] + dropped,
        "notes": [n for n in saved["notes"] if name not in n and n not in notes] + notes,
        "cost_usd": cost,
    }
    _keep_the_week(claimed, learned)
    engine_data.add_ideas(rows)
    engine_data.retire_untouched(data.store(brand)["id"], [r["id"] for r in rows])
    engine_data.save_try(claimed, {"finished_at": data.now_iso()})


def _fail_again(claimed: Row, message: str, cost: float) -> None:
    """Say why the store's list was not written again; the earlier ideas and the week stay."""
    log.warning("Instagram ideas: %s ($%.2f)", message, cost)
    values = {"error": message[:1000], "cost_usd": cost, "finished_at": data.now_iso()}
    try:
        engine_data.save_try(claimed, values)
    except SupabaseError as e:  # it counts as cut off after STALE_AFTER
        log.error("Instagram ideas: the failure could not be stored (%s)", e.message)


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
    need = _needs(now)
    try:
        if need.stores:
            check_can_read(_promised(now), engine_budget.read_kinds(len(need.stores)))
    except HttpError as e:
        log.info("Instagram ideas: waiting: %s", e.message)
        return False
    claimed = engine_data.claim_week(stored, workspace, monday, engine_data.BY, now)
    if claimed is None:
        return False
    if not need.stores:
        _looked_at(claimed, list(need.why_not.values()))
        return False
    read_week(claimed, now)
    return True


def _looked_at(claimed: Row, notes: list[str]) -> None:
    """Close a week in which neither store needs an idea: nothing was read or spent."""
    log.info("Instagram ideas: nothing to write this week. %s", " ".join(notes))
    done = {"state": engine_data.READY, "finished_at": data.now_iso(), "notes": notes}
    engine_data.save_try(claimed, {**done, "dropped": []})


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

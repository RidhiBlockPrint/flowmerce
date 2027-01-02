"""The weekly Creative agent: every Monday it tags what is new, reads the figures and writes at most
five pieces of work per brand, which a person approves or skips (owner, 3 Dec 2026).

One run for a brand (`_work`): read the products from Shopify, tag new ads and products, work out
the facts (agent_facts.py), ask Claude once for the week's plan, keep it. Approving a piece of work
that needs a new ad saves it as a concept; its designer brief is a second, separate call. Nothing
here changes an ad, a budget or the shop, and nothing is published.

Claims guard (ADS_CLAIMS_GUARD, owner 17 Dec 2026): an open piece of work whose words claim
something the owner has not confirmed for the brand (ads/claims_guard.py) shows the problems and
cannot be approved, only skipped. Reading the confirmed claims falls back to "none confirmed"
(logged in ads/service.py), the strictest answer.

Off until somebody switches it on: each copy of Flowmerce keeps its own database and only one should
spend. What it may spend is in agent_budget.py. Kept in app_settings: `creative_agent` (on or off)
and `creative_agent:<brand>` (this week's plan and the last decisions), so no table is added.

While CREATIVE_TEST_PLAN is on, the same thread stores the result of every card's test once a day
(test_plan.py) and the plan is given what those tests taught; no Claude call is added.

While CREATIVE_FRESH_IDEAS is on the plan is given the sources of fresh ideas (fresh_facts.py); one
that cannot be read is left out and said in the plan's notes.

While CREATIVE_TREND_STUDY is on too, the same thread makes the month's paid study of outside trends
(trend_study.py, its own $3 a month) before it looks at the plans, so a Monday the 1st can use it.

The background thread looks every 15 minutes (one small read of the local database). The hosted copy
sleeps when nobody visits, so a missed Monday morning is made up on the next visit that week.
"""

from __future__ import annotations

import itertools
import logging
import threading
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..ads import claims_guard
from ..ads.config import claims_guard_on
from ..seo.db import now
from ..seo.integrations import claude
from ..seo.services import ai_budget
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import (
    agent_budget,
    agent_facts,
    fresh_facts,
    generate,
    products,
    prompts,
    service,
    tagging,
    tracking,
    trend_study,
    watch,
)
from .config import (
    BRAND_STORE,
    creative_config,
    fresh_ideas_on,
    store_for,
    test_plan_on,
    to_make_on,
)
from .patterns import season_for

log = logging.getLogger(__name__)

START_HOUR = 8  # Monday, business time (India)
EVERY_SECONDS = 15 * 60
MAX_TRIES = 3  # a week and brand, RETRY_HOURS apart
RETRY_HOURS = 6
TAG_BATCHES = 10  # of tagging.BATCH, per run and kind
STALE_DAYS = 3  # without a Meta read for this long there is nothing new to plan from
MAX_HISTORY = 30
SKIP_REASONS = ("not_now", "not_useful", "already_done", "wrong")
BY = "Weekly agent"
SETTINGS_KEY = "creative_agent"

_lock = threading.RLock()  # around every read-change-write of a brand's plan
_running: set[str] = set()
_briefing: set[tuple[str, str]] = set()
_stop = threading.Event()
_thread: threading.Thread | None = None


class NothingToPlanError(Exception):
    """The figures cannot carry a plan; said on the page, and Claude is not asked."""


def _key(brand: str) -> str:
    return f"creative_agent:{brand}"


def _local_now() -> datetime:
    local: datetime = datetime.now(UTC) + ai_budget.UTC_OFFSET
    return local


def _week() -> str:
    """This week's Monday (business time)."""
    today = date.fromisoformat(ai_budget.today())
    return (today - timedelta(days=today.weekday())).isoformat()


# ------------------------------------------------------------------------------------- settings
def enabled() -> bool:
    return bool(generate._read(SETTINGS_KEY).get("enabled"))


def set_enabled(on: bool, by: str) -> None:
    """Switch the Monday run on or off, for both brands."""
    generate._write(SETTINGS_KEY, {"enabled": on, "by": by, "at": now()})


# --------------------------------------------------------------------------------------- state
def state(brand: str) -> dict[str, Any]:
    """This week's page: the plan, the agent's switch and what it has spent."""
    store_for(brand)
    saved = generate._read(_key(brand))
    with _lock:
        running = brand in _running
    return {
        "brand": brand,
        "demo": creative_config().demo,
        "configured": claude.configured(),
        "enabled": enabled(),
        "running": running,
        "thisWeek": _week(),
        "week": saved.get("week"),
        "generatedAt": saved.get("generated_at"),
        "by": saved.get("by"),
        "from": saved.get("from"),
        "to": saved.get("to"),
        "summary": saved.get("summary"),
        "notes": saved.get("notes") or [],
        "items": _with_claims(brand, saved.get("items") or []),
        "error": saved.get("error"),
        "budget": agent_budget.state(),
    }


def _with_claims(brand: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each open piece of work with `claimProblems`: what in its words is not confirmed (empty while
    the claims guard is off). New dicts: the saved plan is not changed."""
    if not claims_guard_on():
        return items
    confirmed = _confirmed_claims(brand)
    return [
        {**i, "claimProblems": _claim_problems(i, confirmed) if i["status"] == "open" else []}
        for i in items
    ]


def _confirmed_claims(brand: str) -> frozenset[str]:
    from ..ads import service as ads_service

    return ads_service.confirmed_claims(brand)


def _claim_problems(item: dict[str, Any], confirmed: frozenset[str]) -> list[str]:
    return claims_guard.problems(agent_facts.item_words(item), confirmed)


def waiting(brand: str) -> dict[str, Any]:
    """How many pieces of work wait for a decision or still have to be done, for the Tasks list."""
    saved = generate._read(_key(brand))
    items = saved.get("items") or []
    return {
        "open": sum(1 for i in items if i["status"] == "open"),
        "todo": sum(1 for i in items if _unfinished(i)),
        "since": saved.get("generated_at"),
    }


def _unfinished(item: dict[str, Any]) -> bool:
    """Approved, and something is still to happen: a job to do, or a brief to write. With To make
    on, an approved new ad goes on there, its card being the brief."""
    if item.get("conceptId") and to_make_on():
        return False
    return bool(item["status"] == "approved" and not item.get("briefId"))


# ----------------------------------------------------------------------------------- the run
def start(brand: str, by: str) -> dict[str, Any]:
    """Write this week's plan now, in the background ("Run now")."""
    products.require_live("The weekly agent")
    generate._need_claude("the weekly plan")
    store_for(brand)
    agent_budget.check(agent_budget.PLAN_KIND, brand)
    with _lock:
        if brand in _running:
            return state(brand)
        _running.add(brand)
    threading.Thread(
        target=_work, args=(brand, by), name=f"creative-agent-{brand}", daemon=True
    ).start()
    return state(brand)


def _work(brand: str, by: str) -> None:
    """One run. The caller has put the brand in `_running`. Never raises: the page reads it."""
    try:
        agent_budget.check(agent_budget.PLAN_KIND, brand)
        notes = _prepare(brand)
        plan = _plan(brand, notes)
        _keep(brand, by, notes, plan)
    except NothingToPlanError as e:
        _fail(brand, str(e))
    except claude.ClaudeError as e:
        _fail(brand, str(e))
    except HttpError as e:
        _fail(brand, e.message, final=e.code == "daily_limit")
    except Exception as e:  # noqa: BLE001 - background thread boundary; shown on the page
        log.exception("Creative agent for %s failed", brand)
        _fail(brand, f"Unexpected error: {type(e).__name__}")
    finally:
        with _lock:
            _running.discard(brand)


def _prepare(brand: str) -> list[str]:
    """Read the products and tag what is new. What does not work is noted on the page: the plan is
    still written from what is there."""
    notes: list[str] = []
    try:
        products.sync(brand)
    except Exception as e:  # noqa: BLE001 - an older product list still serves
        log.warning("Creative agent: products of %s not read", brand, exc_info=True)
        notes.append(f"The products were not read from Shopify ({type(e).__name__}).")
    for what, tag in (("ads", tagging.tag_ads), ("products", tagging.tag_products)):
        seen: set[str] = set()
        left = 0
        try:
            for _ in range(TAG_BATCHES):
                done = tag(brand, tagging.BATCH, skip=seen, kind=agent_budget.TAG_KIND)
                seen.update(done["taggedIds"], (f["id"] for f in done["failed"]))
                left = done["untaggedLeft"]
                if not done["tagged"]:
                    break
            if left:
                notes.append(f"{left} {what} are still without tags.")
        except HttpError:
            notes.append(f"Some {what} are still without tags: this week's tagging share is used.")
        except Exception as e:  # noqa: BLE001 - the plan can be written without the last tags
            log.warning("Creative agent: %s of %s not tagged", what, brand, exc_info=True)
            notes.append(f"Some {what} could not be tagged ({type(e).__name__}).")
    service.forget_to_tag()
    return notes


def _plan(brand: str, notes: list[str]) -> dict[str, Any]:
    """Work out the facts and ask Claude for the week's plan. What was missing goes in `notes`."""
    _need_fresh_figures(brand)
    patterns = service.creative_patterns(brand)
    rows, _source, _currency = service._rows(
        brand, date.fromisoformat(patterns["from"]), date.fromisoformat(patterns["to"])
    )
    calendar = service.rules(brand)["seasons"]
    listing = fresh_facts.tagged_products(brand)
    today = date.fromisoformat(ai_budget.today())
    findings = _findings(brand)
    if findings is None:
        notes.append("The Ads diagnosis could not be read, so tiring ads are not in this plan.")
    ideas, results = _ideas(brand, notes)
    results = results + _lessons(brand)
    given = None
    if fresh_ideas_on():
        given = fresh_facts.gather(brand, datetime.now(UTC), calendar, listing, patterns)
        notes.extend(given.left_out)
    facts = agent_facts.build(
        patterns,
        agent_facts.last_days(rows),
        findings or [],
        calendar,
        listing,
        today,
        results,
        watch.told(watch.build(patterns, rows)),
        given.sources if given else None,
    )
    if not facts:
        raise NothingToPlanError(
            "No ad has enough spend and impressions in the last weeks to be judged, so no plan "
            "was written."
        )
    # Products for the season four weeks from now first: an ad made this week runs then.
    season = season_for((today + timedelta(days=28)).isoformat(), calendar)
    listing.sort(key=lambda p: p.get("season_fit") != season)
    saved = generate._read(_key(brand))
    agent_budget.check(agent_budget.PLAN_KIND, brand)  # tagging has spent since the first check
    try:
        data, model = claude._structured(
            prompts.agent_system(given is not None),
            prompts.agent_prompt(
                facts,
                given.products if given else listing[: fresh_facts.MAX_PRODUCTS],
                [_told(h) for h in [*_decided(saved), *(saved.get("history") or [])]],
                ideas,
                brand,
                generate._team_notes(brand),
            ),
            prompts.AGENT_SCHEMA,
            "medium",
            max_tokens=10000,  # with the prompt's size, keeps one plan under its $0.30 estimate
        )
    finally:
        ai_budget.record(claude.take_usage(), brand, agent_budget.PLAN_KIND)
    plan = agent_facts.clean_plan(data, facts)
    if not plan["items"]:
        raise NothingToPlanError("Claude's plan did not rest on the figures, so it was not kept.")
    return {**plan, "model": model, "from": patterns["from"], "to": patterns["to"]}


def _need_fresh_figures(brand: str) -> None:
    from ..ads import data as ads_data

    read = (ads_data.account(f"meta:{brand}") or {}).get("last_run_at")
    if not read or datetime.now(UTC) - datetime.fromisoformat(str(read)) > timedelta(
        days=STALE_DAYS
    ):
        raise NothingToPlanError(
            f"The Meta ads were last read {str(read)[:10] if read else 'never'}, so the figures "
            "are too old for a plan. Check Ads first."
        )


def _findings(brand: str) -> list[dict[str, Any]] | None:
    """The Ads module's findings (tiring ads, weak hooks); None when it cannot answer."""
    try:
        from ..ads import service as ads_service

        return list(ads_service.diagnosis(brand)["findings"])
    except Exception:  # noqa: BLE001 - the plan still has the ads' own figures
        log.warning("Creative agent: no Ads diagnosis for %s", brand, exc_info=True)
        return None


def _ideas(brand: str, notes: list[str]) -> tuple[list[str], list[str]]:
    """The newest saved ideas with where each stands, and how those that became ads did."""
    try:
        seen = tracking.overview(brand)
    except Exception:  # noqa: BLE001 - a plan can be written without them
        log.warning("Creative agent: results of ideas of %s not read", brand, exc_info=True)
        notes.append("The results of earlier ideas could not be read for this plan.")
        return [str(c.get("title") or "") for c in service.concepts(brand)["concepts"][:20]], []
    titles = [f"{c.get('title') or ''} ({_STANDS[c['stage']]})" for c in seen["concepts"][:20]]
    return titles, tracking.told(seen)


def _lessons(brand: str) -> list[str]:
    from . import test_plan  # it reads the board, which imports this file

    return [f"A finished test of ours: {text}" for text in test_plan.lessons(brand)]


_STANDS = {
    "to_brief": "no ad yet",
    "to_make": "no ad yet",
    "live": "ad live, no result yet",
    "result": "has a result",
    "dropped": "dropped by the team",
}


# ----------------------------------------------------------------------------- keeping the plan
def _decided(saved: dict[str, Any]) -> list[dict[str, Any]]:
    """The pieces of work of a kept plan, as history entries."""
    return [
        {
            "week": i.get("week"),
            "title": i["title"],
            "status": i["status"],
            "reason": i.get("reason"),
        }
        for i in saved.get("items") or []
    ]


def _told(h: dict[str, Any]) -> str:
    """One earlier piece of work, as Claude reads it."""
    status = "not decided" if h["status"] == "open" else h["status"]
    reason = f" ({str(h['reason']).replace('_', ' ')})" if h.get("reason") else ""
    return f"{h.get('week')}: {status}{reason}: {h['title']}"


def _keep(brand: str, by: str, notes: list[str], plan: dict[str, Any]) -> None:
    """Put the new plan in place of the old one. Approved work that is not finished stays, below the
    new work; the rest moves to the history Claude reads next time."""
    with _lock:
        prev = generate._read(_key(brand))
        carried = [i for i in prev.get("items") or [] if _unfinished(i)]
        gone = {i["id"] for i in carried}
        history = _decided({"items": [i for i in prev.get("items") or [] if i["id"] not in gone]})
        week, stamp = _week(), now()
        # The id is the moment plus a number. Two plans in one millisecond (a fast test machine)
        # would give new work the id of work carried over, so an id already in use is skipped.
        free = (f"{stamp}-{n}" for n in itertools.count(1) if f"{stamp}-{n}" not in gone)
        items = [{**i, "id": next(free), "week": week, "status": "open"} for i in plan["items"]]
        generate._write(
            _key(brand),
            {
                "week": week,
                "generated_at": stamp,
                "by": by,
                "model": plan["model"],
                "from": plan["from"],
                "to": plan["to"],
                "summary": plan["summary"],
                "notes": notes,
                "items": items + carried,
                "history": (history + (prev.get("history") or []))[:MAX_HISTORY],
                "error": None,
            },
        )
    service.forget_to_tag()


def _fail(brand: str, message: str, final: bool = False) -> None:
    """Say why there is no new plan; an earlier one stays. `final`: not tried again this week."""
    with _lock:
        saved = generate._read(_key(brand))
        tries = {**(saved.get("tries") or {}), **({"gave_up": True} if final else {})}
        generate._write(_key(brand), {**saved, "error": message, "tries": tries})


# ---------------------------------------------------------------------------------- decisions
def _find(saved: dict[str, Any], item_id: str) -> dict[str, Any]:
    item = next((i for i in saved.get("items") or [] if i["id"] == item_id), None)
    if item is None:
        raise products.NotFoundError(
            "That piece of work is no longer in the plan; reload the page."
        )
    return dict(item)


def _update(brand: str, item_id: str, **values: Any) -> None:
    with _lock:
        saved = generate._read(_key(brand))
        saved["items"] = [
            {**i, **values} if i["id"] == item_id else i for i in saved.get("items") or []
        ]
        generate._write(_key(brand), saved)


_FROM = {"approve": ("open",), "skip": ("open",), "done": ("approved",), "reopen": ("skipped",)}
_TO = {"approve": "approved", "skip": "skipped", "done": "done", "reopen": "open"}


def decide(brand: str, item_id: str, action: str, reason: str, by: str) -> dict[str, Any]:
    """Approve, skip, finish or bring back one piece of work. Approving work that needs a new ad
    saves it as a concept (its brief is `write_brief`)."""
    store_for(brand)
    if action not in _TO:
        raise ValueError(f"action must be one of {', '.join(_TO)}.")
    if reason and reason not in SKIP_REASONS:
        raise ValueError(f"reason must be one of {', '.join(SKIP_REASONS)}.")
    with _lock:  # held while the concept is saved: a double click must not save it twice
        item = _find(generate._read(_key(brand)), item_id)
        if item["status"] == _TO[action]:
            return state(brand)
        if item["status"] not in _FROM[action]:
            raise ValueError(f"This is already {item['status']}; reload the page.")
        if action == "approve" and claims_guard_on():
            found = _claim_problems(item, _confirmed_claims(brand))
            if found:
                raise ValueError(
                    "This idea cannot be approved: " + " ".join(found) + " Skip it, or confirm "
                    "the claim on Ads > Rules if it is true."
                )
        values: dict[str, Any] = {
            "status": _TO[action],
            "decidedBy": by,
            "decidedAt": now(),
            "reason": reason if action == "skip" else None,
        }
        if action == "approve" and item.get("concept"):
            saved = service.save_concept(
                brand,
                {
                    **item["concept"],
                    "title": item["title"],
                    "evidence": item["evidence"],
                    "origin": "ai",
                },
                by,
            )
            values["conceptId"] = str(saved["concept"]["id"])
        _update(brand, item_id, **values)
    if values.get("conceptId") and to_make_on():
        _to_board(brand, dict(saved["concept"]), by)
    service.forget_to_tag()
    return state(brand)


def _to_board(brand: str, concept: dict[str, Any], by: str) -> None:
    """An approved new ad is a card on To make too. When that cannot be saved the approval stands:
    the idea is in Concepts, so the board's Idea column still offers it."""
    from . import cards
    from .versions import NotReadyError

    try:
        cards.start_concept(brand, concept, by)
    except (NotReadyError, SupabaseError) as exc:
        log.warning("Creative %s: approved idea not put on the board (%s)", brand, exc)


def write_brief(brand: str, item_id: str, by: str) -> dict[str, Any]:
    """Claude writes the designer brief of an approved piece of work, in the caller's request. When
    that fails (a limit, Claude busy) the idea stays saved and the page offers it again."""
    store_for(brand)
    with _lock:
        item = _find(generate._read(_key(brand)), item_id)
        if item["status"] != "approved" or not item.get("conceptId"):
            raise ValueError("Only approved work that needs a new ad gets a brief.")
        if item.get("briefId") or (brand, item_id) in _briefing:
            return state(brand)
        _briefing.add((brand, item_id))
    try:
        out = generate.designer_brief(brand, item["conceptId"], by, kind=agent_budget.BRIEF_KIND)
        _update(brand, item_id, briefId=str(out["brief"]["id"]))
    finally:
        with _lock:
            _briefing.discard((brand, item_id))
    service.forget_to_tag()
    return state(brand)


# ------------------------------------------------------------------------------ every Monday
def is_due(saved: dict[str, Any], local: datetime) -> bool:
    """Whether a brand's plan for this week is still to be written: from Monday START_HOUR, until
    it is there, the budget said no, or MAX_TRIES runs failed."""
    monday = (local.date() - timedelta(days=local.weekday())).isoformat()
    if local.weekday() == 0 and local.hour < START_HOUR:
        return False
    if saved.get("week") == monday:
        return False
    tries = saved.get("tries") or {}
    if tries.get("week") != monday:
        return True
    if tries.get("gave_up") or int(tries.get("n") or 0) >= MAX_TRIES:
        return False
    last = datetime.fromisoformat(str(tries["last"]))
    return local - last >= timedelta(hours=RETRY_HOURS)


def run_due() -> list[str]:
    """One look: write the plans that are due. Returns the brands it ran for."""
    ran: list[str] = []
    if not enabled() or creative_config().demo or not claude.configured():
        return ran
    for brand in BRAND_STORE:
        local = _local_now()
        with _lock:
            saved = generate._read(_key(brand))
            if brand in _running or not is_due(saved, local):
                continue
            tries = saved.get("tries") or {}
            n = int(tries.get("n") or 0) if tries.get("week") == _week() else 0
            # Counted before the run, so a run cut off by a restart counts too.
            saved["tries"] = {"week": _week(), "n": n + 1, "last": local.isoformat()}
            generate._write(_key(brand), saved)
            _running.add(brand)
        _work(brand, BY)
        ran.append(brand)
    return ran


def keep_results_due() -> list[str]:
    """Once a day, after the day's first Meta read: where the test of every live card stands
    (test_plan.py). A brand that fails is logged and waits for the next day; the other still
    runs."""
    from . import test_plan

    ran: list[str] = []
    if not test_plan_on() or creative_config().demo:
        return ran
    for brand in BRAND_STORE:
        try:
            if test_plan.is_due(brand):
                kept = test_plan.keep_results(brand)
                log.info("Creative %s: results of %d live cards stored", brand, kept)
                ran.append(brand)
        except Exception:  # noqa: BLE001 - background boundary; the board shows what was stored
            log.exception("Creative %s: results of the live cards not stored", brand)
    return ran


def _loop() -> None:
    if _stop.wait(120):  # after the Ads round that starts a minute after start-up
        return
    while not _stop.is_set():
        try:
            trend_study.run_due()
        except Exception:  # noqa: BLE001 - never let the thread die
            log.exception("Creative trend study round crashed")
        try:
            run_due()
        except Exception:  # noqa: BLE001 - never let the thread die
            log.exception("Creative agent round crashed")
        try:
            keep_results_due()
        except Exception:  # noqa: BLE001 - never let the thread die
            log.exception("Creative results round crashed")
        if _stop.wait(EVERY_SECONDS):
            return


def start_background() -> bool:
    """Start the weekly job's thread, unless this process runs no background jobs."""
    global _thread
    from ..seo.config import config

    if not config.scheduler or (_thread and _thread.is_alive()):
        return False
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="creative-agent", daemon=True)
    _thread.start()
    return True

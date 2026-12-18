"""Ads > Today's answer (owner, 11 Dec 2026; docs/plans/ads-today.md): for one brand, what the media
buyer should change today, ranked by money, from the rules Flowmerce already has. It replaced
Actions, Tests, Search terms and the media buyer's numbered plan pages, which were deleted.

Sources, all read at the same time, each once: the ad rows of the last 7 full days (service._ads,
shared by the suggestion rules, the losing ads, the copy and audience tests, the waiting list and
the not-spending check), the team's marks, Diagnosis (its own answer, kept 5 minutes), Google's
search terms of the last 30 full days, the store's sales against all ad spend (Overview's answer)
the marks' history and what Ads > Checks compares ads with (links, the store's products and
collections, the live offer; never Shopify's codes, so Today does not wait for Shopify) and Meta's
saved whole-account audience figures (Ads > Audiences, team feedback point 6, 12 Dec 2026). The
rules themselves are in today.py.

Error strategy:
- loudly to the person: a mark that cannot be saved (a missing column names
  new-database-sql/ads_today.sql), a mark on a card no longer on the list, a Dismiss without a
  reason, a Look again day outside the next 60 days; Meta not read yet (the page explains it, as
  every Ads page does); the ad rows not read within SOURCE_WAIT_S ("reload Today in a minute");
- quietly, with a log line: a source that cannot be read, or not within SOURCE_WAIT_S (Diagnosis,
  Google, the store line, the marks, the history, the set-up checks, Meta's audience figures): the
  page says "Couldn't check ..." for it and every other card still shows; with no marks, every card
  shows as open; before ads_audience.sql is run or its first daily read, there are simply no
  audience cards and no note (logged at info);
- the log only: nothing else.
Nothing is ever written to Meta or Google: Done only records that the buyer made the change there.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping
from concurrent.futures import Future, ThreadPoolExecutor, wait
from datetime import date, timedelta
from typing import Any

from ..shipping.supabase import SupabaseError
from . import ad_tests, buyer_plan, check_fixes, data, service
from . import today as rules
from .config import check_fix_on
from .service import GoogleNotConnectedError, InputError, NotReadyError

log = logging.getLogger(__name__)

READ_ONLY = (
    "Flowmerce changes nothing in Meta or Google. Make each change in Ads Manager or Google Ads, "
    "then press Done here so the team knows."
)
# How a person's choice on a card is saved (ads_action_status keeps only done and skipped).
MARK_STATUS = {"done": "done", "dismissed": "skipped", "later": "skipped", "open": "open"}
# Diagnosis judges the same last 7 full days as the rest of the list.
DIAGNOSIS_DAYS = 7
# A Dismiss names why, in a few words (the column holds up to 300 characters).
REASON_CHARS = (3, 300)
# The most waiting ads and tests listed (owner, 2 Dec 2026: lists show 15 rows).
WAITING_SHOWN = 15
# The most history lines shown under "Recent marks".
HISTORY_SHOWN = 30
# The file that adds a mark's reason and look-again day.
SQL_FILE = "new-database-sql/ads_today.sql"
# Today's sources (the ad rows and seven quiet ones) each wait on the shared read pool
# (service._READS), so they run on their own small pool: a worker never waits on its own pool.
# Sharing it, three Today answers at once left every read worker waiting and froze every Ads page
# (reviewer, 11 Dec 2026). One answer's eight jobs run together (one worker each: idle threads cost
# well under 1 MB of memory each); a second answer at the same moment waits its turn.
_SOURCES = ThreadPoolExecutor(max_workers=8, thread_name_prefix="ads-today")
# The longest Today waits for its sources, all together (a first read takes about 1 s locally).
SOURCE_WAIT_S = 60
# Errors a source can raise that leave the rest of the list worth showing.
QUIET = (SupabaseError, NotReadyError, InputError, GoogleNotConnectedError)


def today(brand: str) -> dict[str, Any]:
    """Ads > Today for one brand (kept 5 minutes, cleared by every mark and every Meta read)."""
    return data.answer(("ads_today", brand), lambda: _today(brand))


def _today(brand: str) -> dict[str, Any]:
    c = service._recent(brand)
    until = time.monotonic() + SOURCE_WAIT_S
    ads = _SOURCES.submit(service._ads, c)
    marks, dx, google, store, history, setup, aud = _all_quietly(
        until,
        ("the team's marks", {}, lambda: _marks(c)),
        ("Diagnosis", [], lambda: _diagnosis(brand)),
        ("Google search terms", [], lambda: _google(c)),
        ("store sales against ad spend", None, lambda: _store(c)),
        ("the history of marks", [], lambda: data.action_history(brand)),
        ("the ad set-up checks", None, lambda: service.setup_inputs(c)),
        (
            "Meta's audience figures",
            {"flags": [], "window": None},
            lambda: service.audience_cards_input(c),
        ),
    )
    rows, st, _w = _ad_rows(ads, until)
    found, young, runs = _ad_cards(c, rows)
    if store[0] is not None and not store[0]["complete"]:
        # Days not read yet look like $0 spend: no "Not spending" card until they are (tester
        # review, 18 Dec 2026).
        found = [x for x in found if x["group"] != "idle"]
    if setup[0] is not None:  # Shopify's codes are judged on Ads > Checks only
        inputs = service.with_planned(c, rows, st, {**setup[0], "codes": None})
        problems = service.setup_problems(c, rows, st, inputs)
        found += rules.setup_cards(problems)
    found += rules.audience_cards(aud[0])
    act, too_young = rules.too_early(
        rules.stop_wins([*found, *dx[0], *google[0]]), _by_id(rows), c.to
    )
    marked = rules.with_marks(act, marks[0], c.today)
    waiting = _unique([*too_young, *young, *runs])
    open_cards = [x for x in marked if x["state"] == "open"]
    return {
        "brand": brand,
        "as_of": c.to.isoformat(),
        "today": c.today.isoformat(),
        "store": store[0],
        "cards": rules.ranked(open_cards),
        "held_back": rules.held_back(open_cards),
        "later": sorted(
            _unique([x for x in marked if x["state"] == "later"]), key=lambda x: x["look_again"]
        ),
        "marked": _unique([x for x in marked if x["state"] in ("done", "dismissed")]),
        "waiting": waiting[:WAITING_SHOWN],
        "waiting_count": len(waiting),
        "history": [_history_line(h) for h in history[0][:HISTORY_SHOWN]],
        "groups": rules.GROUPS,
        "notes": [
            n for n in (marks[1], dx[1], google[1], store[1], history[1], setup[1], aud[1]) if n
        ],
        "rule": {
            "min_full_days": rules.MIN_FULL_DAYS,
            "mark_holds_days": rules.MARK_HOLDS_DAYS,
            "look_again_max_days": rules.LOOK_AGAIN_MAX_DAYS,
            "google_days": rules.GOOGLE_DAYS,
        },
        "read_only": READ_ONLY,
    }


def _ad_cards(
    c: service.Ctx, rows: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """(cards, ads in their test, running tests) from the ad rows."""
    r, by_id = c.rules, _by_id(rows)
    actions = service._action_cards(c, rows)
    copy_runs, audience_runs = ad_tests.copy_results(rows, r), ad_tests.audience_results(rows, r)
    grow = {"rules": r, "audience_running": ad_tests.running_audience_tests(rows)}
    cards = [
        *rules.action_cards(actions, by_id),
        *rules.losing_cards(buyer_plan.losing_ads(rows, r["win_roas"], r["test_spend"])),
        *rules.idle_cards(rows),
        *rules.stalled_cards(rows, r, rules.old_sale_ads(actions)),
        *rules.result_cards(copy_runs, audience_runs),
        *rules.grow_cards(
            ad_tests.copy_candidates(rows, r), ad_tests.audience_candidates(rows, r), grow
        ),
    ]
    runs = rules.running_tests(copy_runs, audience_runs, {"rules": r, "to": c.to})
    return (
        rules.left_to_stalled_cards(cards, by_id),
        rules.waiting(rows, c.to, r["test_spend"]),
        runs,
    )


def _by_id(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(a["id"]): a for a in rows}


def _unique(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The first of each id."""
    seen: set[str] = set()
    out = []
    for x in items:
        if x["id"] not in seen:
            seen.add(x["id"])
            out.append(x)
    return out


# ------------------------------------------------------------------ the sources
# A quiet source: what the page calls it, its answer when it cannot be read, and the read.
type QuietSource = tuple[str, Any, Callable[[], Any]]


def _all_quietly(until: float, *sources: QuietSource) -> list[tuple[Any, str | None]]:
    """Each source's (answer, note), read at the same time on Today's pool. One that fails, or has
    not answered by `until`, gives its empty answer and a note."""
    futures = [_SOURCES.submit(_quietly, what, empty, read) for what, empty, read in sources]
    wait(futures, timeout=max(0.0, until - time.monotonic()))
    return [
        f.result() if f.done() else _too_slow(what, empty)
        for f, (what, empty, _read) in zip(futures, sources, strict=True)
    ]


def _too_slow[T](what: str, empty: T) -> tuple[T, str]:
    log.warning("Ads > Today had no answer for %s within %s s", what, SOURCE_WAIT_S)
    return (
        empty,
        f"Couldn't check {what} just now (no answer in {SOURCE_WAIT_S} s); "
        "the rest of the list is complete.",
    )


def _ad_rows(ads: Future[Any], until: float) -> Any:
    """The ad rows every card comes from: without them there is no list, so a slow read is loud."""
    try:
        return ads.result(timeout=max(0.0, until - time.monotonic()))
    except TimeoutError:
        log.warning("Ads > Today had no ad rows within %s s", SOURCE_WAIT_S)
        raise NotReadyError(
            "slow_database", "The database is slow to answer just now: reload Today in a minute."
        ) from None


def _quietly[T](what: str, empty: T, read: Callable[[], T]) -> tuple[T, str | None]:
    """A source's answer and no note, or `empty` and the note the page shows when it fails."""
    try:
        return read(), None
    except GoogleNotConnectedError as e:
        # No Google Ads account set, or not read yet: no Google cards, and no note on the page.
        log.info("Ads > Today has no %s: %s", what, e.message)
        return empty, None
    except QUIET as e:
        log.warning("Ads > Today could not read %s: %s", what, e)
        return empty, f"Couldn't check {what} just now ({e}); the rest of the list is complete."


def _marks(c: service.Ctx) -> dict[str, dict[str, Any]]:
    """{card id: {status, look_again, marked_on}}, days in the ad account's own time zone. With
    ADS_CHECK_FIX on, a Checks card marked done that a later Meta read still found is open again,
    as on Ads > Checks (check_fixes.outlived)."""
    read_from = check_fixes.moment(c.account.get("last_read_from")) if check_fix_on() else None
    return {
        card_id: {
            "status": m["status"],
            "look_again": date.fromisoformat(str(m["look_again"])) if m["look_again"] else None,
            "marked_on": service._local_day(m["updated_at"], c),
        }
        for card_id, m in data.action_marks(c.brand).items()
        if not _outlived_check(card_id, m, read_from)
    }


def _outlived_check(card_id: str, mark: Mapping[str, Any], read_from: Any) -> bool:
    """A Checks card marked done that a later Meta read still found (check_fixes.outlived)."""
    if not card_id.startswith(check_fixes.CARD_PREFIX):
        return False
    return check_fixes.outlived(mark, read_from, check_fixes.check_of(card_id))


def _diagnosis(brand: str) -> list[dict[str, Any]]:
    return rules.diagnosis_cards(
        service.diagnosis(brand, days=DIAGNOSIS_DAYS)["findings"], DIAGNOSIS_DAYS
    )


def _google(c: service.Ctx) -> list[dict[str, Any]]:
    frm = c.to - timedelta(days=rules.GOOGLE_DAYS - 1)
    terms = service.search_terms(c.brand, frm.isoformat(), c.to.isoformat())
    return rules.google_cards(terms, c.brand, c.rules)


def _store(c: service.Ctx) -> dict[str, Any]:
    overview = service.overview(c.brand, "all", None, None, None)
    return rules.store_line(overview, c.rules["break_even_mer"])


def _history_line(h: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "id": h["id"],
        "card_id": h["action_id"],
        "title": h["title"],
        "group": h["grp"],
        "status": h["status"],
        "reason": h.get("reason"),
        "look_again": h.get("look_again"),
        "by": h.get("by_user") or "team",
        "at": h["at"],
    }


# ------------------------------------------------------------------ marking a card
def mark(brand: str, change: Mapping[str, Any], by: str) -> dict[str, Any]:
    """Mark one card (`change`: id, status and, as the status needs, reason or look_again): done,
    dismissed with a reason, later with a look-again day, or open again. InputError when the
    status, reason or day cannot be used; LookupError when the card is no longer on the list."""
    status = str(change.get("status") or "")
    if status not in MARK_STATUS:
        raise InputError("status must be 'done', 'dismissed', 'later' or 'open'.")
    answer = today(brand)
    card_id = str(change.get("id") or "")
    everyone = [*answer["cards"], *answer["later"], *answer["marked"]]
    card = next((x for x in everyone if x["id"] == card_id), None)
    if card is None:
        raise LookupError("That card is no longer on Today: reload the page.")
    extras = _extras(status, change, date.fromisoformat(answer["today"]))
    action = {"id": card["id"], "title": card["title"], "group": card["group"], **extras}
    _save(brand, action, MARK_STATUS[status], by)
    return {**card, "state": status, **extras}


def _save(brand: str, action: dict[str, Any], status: str, by: str) -> None:
    """Save the mark; until SQL_FILE has been run the database has no place for its reason and
    day, and the person is told which file to run (nothing is saved)."""
    try:
        data.set_action_status(brand, action, status, by)
    except SupabaseError as e:
        if e.code not in data.MISSING_COLUMN:
            raise
        raise NotReadyError(
            "today_sql_missing",
            f"Today's marks need {SQL_FILE} run in Supabase first. Nothing was saved.",
        ) from e


def _extras(status: str, change: Mapping[str, Any], on: date) -> dict[str, Any]:
    """The reason and the look-again day to save with `status` (None clears an older one)."""
    if status == "dismissed":
        return {"reason": _reason(change.get("reason")), "look_again": None}
    if status == "later":
        return {"reason": None, "look_again": _look_again(change.get("look_again"), on)}
    return {"reason": None, "look_again": None}


def _reason(value: Any) -> str:
    text = " ".join(str(value or "").split())
    lo, hi = REASON_CHARS
    if not lo <= len(text) <= hi:
        raise InputError(f"Say why in {lo} to {hi} characters, so the team knows next time.")
    return text


def _look_again(value: Any, on: date) -> str:
    try:
        day = date.fromisoformat(str(value or ""))
    except ValueError:
        raise InputError("Pick the day to look again (YYYY-MM-DD).") from None
    problem = rules.check_look_again(day, on)
    if problem:
        raise InputError(problem)
    return day.isoformat()

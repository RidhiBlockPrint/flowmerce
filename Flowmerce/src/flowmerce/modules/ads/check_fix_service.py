"""Ads > Checks: "Mark fixed", "Not fixed" and "Read again now" (owner, 17 Dec 2026; behind
ADS_CHECK_FIX; the rules are in check_fixes.py, the plan in docs/plans/ads-check-fixed.md).
Flowmerce only: nothing is changed in Meta.

Errors:
  * fail loudly to the person: the switch is off, the problem or ad is no longer on the list, a
    read again asked for too soon or on a copy that does not read Meta, Meta refusing or not
    answering (nothing is saved), and a mark the database could not save. Each message names the
    ad and says what to do next.
  * logged: every Meta failure of a read again (without secrets).
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Mapping
from typing import Any

from ..shipping.supabase import SupabaseError
from . import check_fixes, data, service, sync
from .config import check_fix_on
from .meta import MetaError
from .service import InputError, NotReadyError

log = logging.getLogger(__name__)

# The mark Today and Checks share is a Today card of this group (today.setup_cards).
CARD_GROUP = "setup"
OFF = "Mark fixed and Read again are switched off (ADS_CHECK_FIX)."
ELSEWHERE = (
    "Read again works on the live Flowmerce only, the copy that reads Meta. Open the ad there, "
    "or wait for the hourly read."
)

# When each ad was last read again, in this process: {(brand, ad id): time.monotonic()}.
_last_read: dict[tuple[str, str], float] = {}
_last_read_lock = threading.Lock()


def mark_fixed(brand: str, problem_id: str, by: str) -> dict[str, Any]:
    """Mark one Checks problem fixed: it waits under Clear until the next Meta read. LookupError
    when the problem is no longer on To fix or To look at."""
    problem = _problem(brand, problem_id)
    _save(brand, problem, "done", by)
    return {"id": problem_id, "name": problem["name"], "state": "marked"}


def mark_not_fixed(brand: str, problem_id: str, by: str) -> dict[str, Any]:
    """Take a "fixed" mark back: the problem shows on To fix (or To look at) again."""
    problem = _problem(brand, problem_id)
    _save(brand, problem, "open", by)
    return {"id": problem_id, "name": problem["name"], "state": "open"}


def read_again(
    brand: str, ad_id: str, by: str, clock: Callable[[], float] = time.monotonic
) -> dict[str, Any]:
    """Read one ad from Meta now and check it again. The ad's problems that the read can settle
    (check_fixes.REREAD_CHECKS) and that are still found lose their "fixed" mark, so they show
    on To fix again. Returns {ad_id, name, still: [problems], cleared: how many went}."""
    _require_on()
    if not service.reads_meta_here(brand):
        raise NotReadyError("reads_meta_elsewhere", ELSEWHERE)
    before = [p for p in _all_problems(brand) if p.get("ad_id") == ad_id]
    settled = [p for p in before if check_fixes.can_reread(p)]
    if not settled:
        raise LookupError("That ad has nothing Read again can check now: reload the page.")
    name = str(settled[0]["name"])
    _claim_turn(brand, ad_id, name, clock())
    _read(brand, ad_id, name)
    after = {
        str(p["id"]): p
        for p in _all_problems(brand)
        if p.get("ad_id") == ad_id and check_fixes.can_reread(p)
    }
    still = [after[str(p["id"])] for p in settled if str(p["id"]) in after]
    for p in still:
        if p.get("marked"):
            _save(brand, p, "open", by)
    return {"ad_id": ad_id, "name": name, "still": still, "cleared": len(settled) - len(still)}


def _require_on() -> None:
    if not check_fix_on():
        raise NotReadyError("check_fix_off", OFF)


def _all_problems(brand: str) -> list[dict[str, Any]]:
    """Every problem on Checks, shown or waiting (a waiting one carries `marked`)."""
    answer = service.checks(brand)
    return [*answer["problems"], *answer["marked"]]


def _problem(brand: str, problem_id: str) -> dict[str, Any]:
    _require_on()
    found = next((p for p in _all_problems(brand) if str(p["id"]) == problem_id), None)
    if found is None:
        raise LookupError("That problem is no longer on Checks: reload the page.")
    return found


def _save(brand: str, problem: Mapping[str, Any], status: str, by: str) -> None:
    """The shared Today and Checks mark, with a line in the history of marks."""
    action = {
        "id": check_fixes.card_id(str(problem["id"])),
        "title": problem["name"],
        "group": CARD_GROUP,
    }
    data.set_action_status(brand, action, status, by)


def _claim_turn(brand: str, ad_id: str, name: str, now: float) -> None:
    """One read again per ad every check_fixes.REREAD_GAP_S seconds; the check and the claim are
    one step, so two clicks at once make one read."""
    with _last_read_lock:
        last = _last_read.get((brand, ad_id))
        if last is not None and now - last < check_fixes.REREAD_GAP_S:
            wait = int(check_fixes.REREAD_GAP_S - (now - last)) // 60 + 1
            raise InputError(f"“{name}” was read again just now: try again in {wait} min.")
        _last_read[(brand, ad_id)] = now


def _read(brand: str, ad_id: str, name: str) -> None:
    """Read the ad from Meta; a failure names the ad and leaves the saved copy as it was. The
    turn stays used (Meta counted the call), and the message says when to try again."""
    wait = check_fixes.REREAD_GAP_S // 60
    try:
        found = sync.read_one_ad(brand, ad_id)
    except MetaError as e:
        log.warning("Ads %s: ad %s was not read again: %s", brand, ad_id, e.message)
        raise NotReadyError(
            "meta_failed",
            f"Meta did not give “{name}” just now ({e.message}). Nothing was changed: try "
            f"again in {wait} min.",
        ) from None
    except SupabaseError as e:
        log.warning("Ads %s: ad %s read again but not saved: %s", brand, ad_id, e.state)
        raise
    if not found:
        raise LookupError(f"Meta no longer has “{name}”: it leaves Checks on the next hourly read.")

"""Ads > Checks: "Mark fixed" and "Read again now" (owner, 17 Dec 2026: "Both"; behind
ADS_CHECK_FIX; docs/plans/ads-check-fixed.md). Pure rules: no database, no network, no clock.

A problem marked fixed moves off To fix at once and waits under Clear until Meta is read again.
If a Meta read that started after the mark still finds it, it comes back to To fix with who marked
it and when. A vertical-version mark is the exception: the hourly read never reads an ad's
pictures again once they are saved, so only "Read again now" can confirm it (reviewer, 17 Dec
2026); until then it waits, for 30 days at most (owner, 18 Dec 2026). The mark is Ads > Today's
mark for the same card ("setup:<problem id>", status "done"), so marking on either page marks
both, and the change history stays in one
place.

"Read again now" reads one ad from Meta (its words, link, status and pictures). It settles only
the checks that look at the ad itself (REREAD_CHECKS); checks on a whole ad set, campaign or
product line, and those judged on spend or clicks, wait for the hourly read.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from typing import Any

# Today's cards for Checks' problems carry this before the problem's id (today.setup_cards).
CARD_PREFIX = "setup:"
# Today's saved status for a card marked done (today_service.MARK_STATUS["done"]).
DONE = "done"
# The checks a fresh read of the ad itself can settle: its page, offer or code, claims and
# pictures. Page loads and rules for specific ads are judged on spend and clicks, which only the
# hourly read brings; the others look at a whole ad set, campaign or product line.
REREAD_CHECKS = frozenset({"page", "offer", "claim", "vertical"})
# Checks the hourly read cannot confirm: it reads an ad's pictures only once (sync.ads_to_size).
PICTURE_CHECKS = frozenset({"vertical"})
# A picture check's "fixed" mark holds this long without a "Read again now" (owner, 18 Dec 2026).
PICTURE_MARK_DAYS = 30
# One "Read again now" per ad in this many seconds, so a busy button cannot use up Meta's calls.
REREAD_GAP_S = 300


def card_id(problem_id: str) -> str:
    """The Today card (and mark) of one Checks problem."""
    return f"{CARD_PREFIX}{problem_id}"


def can_reread(problem: Mapping[str, Any]) -> bool:
    """Whether "Read again now" can settle this problem: one ad's own set-up."""
    return problem.get("check") in REREAD_CHECKS and bool(problem.get("ad_id"))


def outlived(mark: Mapping[str, Any], read_from: datetime | None, check: str) -> bool:
    """Whether a Meta read that started after a "fixed" mark of this check has run since. `mark`:
    the saved mark (status, updated_at); `read_from`: when the last finished Meta read started
    (None: no read finished yet). A picture check, which the hourly read cannot confirm, is outlived
    only PICTURE_MARK_DAYS after the mark: then it shows again unless "Read again now" cleared it
    (owner, 18 Dec 2026)."""
    if mark.get("status") != DONE or read_from is None:
        return False
    marked_at = moment(mark.get("updated_at"))
    if marked_at is None:
        return False
    if check in PICTURE_CHECKS:
        return read_from - marked_at >= timedelta(days=PICTURE_MARK_DAYS)
    return read_from > marked_at


def sort_marked(
    problems: Iterable[Mapping[str, Any]],
    marks: Mapping[str, Mapping[str, Any]],
    read_from: datetime | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(problems still to show, problems waiting for Meta to confirm a fix), as new dicts. A problem
    marked fixed waits; one a later Meta read still found shows again with `still_found` (who
    marked it and when). Problems with no "fixed" mark are unchanged."""
    shown, waiting = [], []
    for p in problems:
        mark = marks.get(card_id(str(p["id"])))
        if not mark or mark.get("status") != DONE:
            shown.append(dict(p))
        elif outlived(mark, read_from, str(p["check"])):
            shown.append({**p, "still_found": _who(mark)})
        else:
            waiting.append({**p, "marked": _who(mark)})
    return shown, waiting


def check_of(card: str) -> str:
    """The check of a Today card for a Checks problem ("setup:<check>:<where>:<key>")."""
    return card.removeprefix(CARD_PREFIX).split(":", 1)[0]


def _who(mark: Mapping[str, Any]) -> dict[str, Any]:
    return {"by": mark.get("updated_by") or "team", "at": mark.get("updated_at")}


def moment(value: Any) -> datetime | None:
    """A saved time (ISO text from the database) as a datetime, or None when there is none."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None

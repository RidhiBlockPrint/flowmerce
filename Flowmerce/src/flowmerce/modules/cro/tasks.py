"""CRO team tasks: an Action plan card given to a person (rules only, no I/O).

Managers' request, 10 Dec 2026 (docs/plans/cro-team-tasks.md): turn the Action plan into work the
team does. Flowmerce never changes the Shopify stores, so "Fix" means "Assign": a card becomes a
task with a role, a person, a due date and a status (To do, Doing, Done). The task keeps a copy of
the card as it was when given (page, one line of evidence, the suggested fix, the money at stake),
because the card itself is worked out again from the figures on every read and may change or go.
When a task is Done, a Change log line is written on the Done day and the card's before/after check
starts from that day (service.set_task_status).

Error strategy for the feature:
  * loud: saving an assignment, a status or the team list fails with a message naming the card or
    the person, and what to do next (ValueError here, InputError / HTTP 400 at the route);
  * quiet fallback: while the tables are missing or the switch CRO_TEAM_TASKS is off, the Action
    plan works exactly as before and Assign is not offered (the reason goes to the log and to the
    page's Updates);
  * logged: a Done whose Change log line or check could not be started keeps the Done, returns a
    warning naming the card and is retried on the next Done press, still dated the first Done day.

Safe to repeat: each side step of Done (the Change log line, the check) is claimed in one step by
writing a claim (`claim_token`) in its column; only the claimant writes it, and saves the result
over its own claim. A claim left by a stopped request goes stale after CLAIM_STALE_MINUTES and the
next Done press takes it over. A Change log line already written for the task is found again
instead of being written twice (reviewer, 10 Dec 2026).

Dates are store business dates (YYYY-MM-DD) in the store's own time zone; the moment and the zone
are passed in, never read from the clock here. Money at stake is kept in whole USD cents, rounded
once.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

MODULE = "cro"  # the team_task.module this module writes
ROLES: dict[str, str] = {
    "developer": "Developer",
    "graphic_designer": "Graphic designer",
    "listing": "Listing",
    "pricing": "Pricing",
    "other": "Other",
}
STATUSES: dict[str, str] = {"todo": "To do", "doing": "Doing", "done": "Done"}
# The Action plan card's own status each task status sets, so the card's filters and the existing
# "Did our fixes work?" check keep working unchanged.
CARD_STATUS: dict[str, str] = {"todo": "open", "doing": "in_progress", "done": "done"}
# The Change log area a Done task is filed under (cro.service.AREAS).
ROLE_AREA: dict[str, str] = {
    "developer": "theme",
    "graphic_designer": "theme",
    "listing": "other",
    "pricing": "price",
    "other": "other",
}
TITLE_MAX = 300
PAGE_MAX = 500
EVIDENCE_MAX = 1000
FIX_MAX = 2000
PERSON_MAX = 100
CHANGE_MAX = 1000  # cro.service.add_change's own limit
TEAM_MAX = 50  # people on the team list at most
DONE_SHOWN_DAYS = 30  # the board shows Done tasks of the last 30 days
CHECK_DAYS = 14  # a card without its own "check after" days is checked after 14 days
CLAIM_PREFIX = "writing:"  # change_log_id / experiment_id while a request is writing that step
CLAIM_STALE_MINUTES = 5  # far longer than one write takes (a few seconds), short enough to retry


def assignment(body: dict[str, Any], title: str) -> dict[str, Any]:
    """The role, person and due date of an Assign request. Raises ValueError naming the card."""
    role = str(body.get("role") or "")
    if role not in ROLES:
        raise ValueError(f"Choose a role for '{title}': {', '.join(ROLES.values())}.")
    person = str(body.get("person") or "").strip() or None
    if person and len(person) > PERSON_MAX:
        raise ValueError(f"Keep the person for '{title}' to {PERSON_MAX} characters.")
    return {"role": role, "person": person, "due_date": due_date(body.get("due_date"), title)}


def due_date(value: Any, title: str) -> str | None:
    """A due date as YYYY-MM-DD, or None when empty. Raises ValueError for a day that does not
    exist (29 Feb in a year that is not a leap year, 31 Nov)."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        raise ValueError(
            f"The due date for '{title}' is not a real day: use YYYY-MM-DD, like 2026-12-31."
        ) from None


def status(value: Any, title: str) -> str:
    """A task status from a request. Raises ValueError naming the card."""
    text = str(value or "")
    if text not in STATUSES:
        raise ValueError(
            f"The status for '{title}' must be one of: {', '.join(STATUSES.values())}."
        )
    return text


def money_cents(impact: Any) -> int | None:
    """The card's money at stake (USD over 28 days) in whole cents, rounded once, half up. None
    when the card has no estimate (never 0: "not estimated" is not "nothing at stake")."""
    if impact is None:
        return None
    try:
        cents = (Decimal(str(impact)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None
    return int(cents) if cents >= 0 else None


def card_page(rec: dict[str, Any]) -> str | None:
    """The landing page a card is about: its own page, or the path in a landing card's key
    ('landing_fix:/collections/quilts'), as the Experiments form works it out."""
    page = str(rec.get("page_path") or "").strip()
    key = str(rec.get("key") or "")
    if not page and key.startswith("landing_") and ":" in key:
        page = key.split(":", 1)[1]
    return page[:PAGE_MAX] if page.startswith("/") else None


def task_copy(rec: dict[str, Any]) -> dict[str, Any]:
    """What a task keeps of the card it was given from: title, page, one line of evidence, the
    suggested fix (the card's steps, one per line) and the money at stake in cents."""
    steps = rec.get("steps") or ([rec["suggested_action"]] if rec.get("suggested_action") else [])
    title = str(rec.get("title") or rec.get("key") or "")[:TITLE_MAX]
    return {
        "title": title,
        "page_path": card_page(rec),
        "evidence": str(rec.get("evidence") or "")[:EVIDENCE_MAX] or None,
        "suggested_fix": "\n".join(str(s) for s in steps)[:FIX_MAX] or None,
        "money_at_stake_cents": money_cents(rec.get("impact")),
    }


def business_day(now: datetime, tz: ZoneInfo) -> date:
    """The store's own date at the moment `now` (an aware time): the day a task was done."""
    return now.astimezone(tz).date()


def overdue(task: dict[str, Any], today: date) -> bool:
    """A task not yet Done whose due date is before the store's today (due today is not late)."""
    due = str(task.get("due_date") or "")[:10]
    return bool(due) and task.get("status") != "done" and due < today.isoformat()


def change_line(task: dict[str, Any]) -> str:
    """The Change log text of a Done task: what was fixed and by whom."""
    who = ROLES.get(str(task.get("role")), "Other")
    if task.get("person"):
        who = f"{who}, {task['person']}"
    return f"Fixed: {task.get('title') or task.get('source_key')} ({who})"[:CHANGE_MAX]


def change_area(role: str) -> str:
    """The Change log area a Done task is filed under."""
    return ROLE_AREA.get(role, "other")


def track_of(task: dict[str, Any], rec: dict[str, Any] | None) -> dict[str, Any]:
    """What cro.service.track_fields needs to follow a Done task's result: the card's own metric
    and check days when the card is still on the Action plan, else the task's copy."""
    rec = rec or {}
    measure = rec.get("measure") or {}
    return {
        "metric": rec.get("experiment_metric") or "conversion_rate",
        "page_path": task.get("page_path") or "",
        "title": task.get("title") or task.get("source_key"),
        "hypothesis": rec.get("diagnosis") or task.get("evidence") or task.get("title"),
        "days": measure.get("check_after_days") or CHECK_DAYS,
    }


def board_order(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Tasks for the board: open ones first by due date (no date last), then Done by Done day,
    newest first. Ties by title so the order is the same every time."""
    by_title = sorted(tasks, key=lambda t: str(t.get("title") or ""))
    open_ = [t for t in by_title if t.get("status") != "done"]
    done = [t for t in by_title if t.get("status") == "done"]
    open_.sort(key=lambda t: str(t.get("due_date") or "9999-12-31"))
    done.sort(key=lambda t: str(t.get("done_on") or ""), reverse=True)
    return open_ + done


def team(body: Any) -> list[dict[str, Any]]:
    """The team list from a request: [{name, roles}], names unique (ignoring case), roles from
    ROLES. Raises ValueError naming the person."""
    people = body.get("people") if isinstance(body, dict) else None
    if not isinstance(people, list) or len(people) > TEAM_MAX:
        raise ValueError(f"Send the team as a list of at most {TEAM_MAX} people.")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for p in people:
        name = str((p or {}).get("name") or "").strip() if isinstance(p, dict) else ""
        if not 1 <= len(name) <= PERSON_MAX:
            raise ValueError(f"Each person needs a name of 1 to {PERSON_MAX} characters.")
        if name.lower() in seen:
            raise ValueError(f"'{name}' is on the list twice.")
        roles = [str(r) for r in (p.get("roles") or [])]
        wrong = [r for r in roles if r not in ROLES]
        if wrong:
            raise ValueError(f"'{name}' has a role Flowmerce does not know: {', '.join(wrong)}.")
        seen.add(name.lower())
        out.append({"name": name, "roles": list(dict.fromkeys(roles))})
    return out


def claim_token(moment: datetime) -> str:
    """The claim a request writes in a task column while it writes that step: the prefix and the
    UTC moment, so claims sort by age as text (`stale_before`)."""
    return f"{CLAIM_PREFIX}{moment.astimezone(ZoneInfo('UTC')).strftime('%Y-%m-%dT%H:%M:%S')}"


def stale_before(moment: datetime) -> str:
    """Claims sorting before this are stale: their request stopped without finishing."""
    return claim_token(moment - timedelta(minutes=CLAIM_STALE_MINUTES))


def is_finished(value: object) -> bool:
    """Whether a task's change_log_id or experiment_id holds a real id (not empty, not a claim)."""
    return bool(value) and not str(value).startswith(CLAIM_PREFIX)

"""The rules for one barter gift round (owner, 17 Dec 2026; docs/plans/instagram-creators.md, 2.3).

Pure: no database, no clock. Today, the team's timings and days off are passed in.

A round goes Shortlisted → Warming up → Contacted → Follow-ups → Agreed / Declined / No reply →
Print chosen → Gift sent → Posted / Not posted → Reshared → Rights → Closed. Each stage carries the
date it happened or a "skipped" tick; the team may skip any stage. What the team presses, and which
stages a press dates, is in round_steps.py; Gift sent and Arrival checked can also be dated by a
real gift order (gift_send.py, gift_arrivals.py).

Reminders are worked out from those dates. A reminder date that lands on a day off moves LATER, to
the next working day, so it is never missed (part 1's work steps move earlier instead).

Code sales: a round's window starts on its Gift sent date and lasts the team's window (60 days to
start with); when a later round with the same code (same store, any capitals) starts inside it, the
earlier window ends the day before, so a day's orders belong to one round only.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Any, Final

from .workflow import TODAY_HORIZON_DAYS, next_working_day

STAGES: Final = (
    "shortlisted",
    "warming_up",
    "contacted",
    "follow_up_1",
    "follow_up_2",
    "agreed",
    "declined",
    "no_reply",
    "print_chosen",
    "gift_sent",
    "arrival_checked",
    "reminder_1",
    "reminder_2",
    "posted",
    "not_posted",
    "reshared",
    "rights_asked",
    "rights_given",
    "rights_refused",
    "closed",
)
STAGE_LABELS: Final = {
    "shortlisted": "Shortlisted",
    "warming_up": "Warming up",
    "contacted": "Contacted",
    "follow_up_1": "Follow-up 1",
    "follow_up_2": "Follow-up 2",
    "agreed": "Agreed",
    "declined": "Declined",
    "no_reply": "No reply",
    "print_chosen": "Print chosen",
    "gift_sent": "Gift sent",
    "arrival_checked": "Arrival checked",
    "reminder_1": "Reminder 1 sent",
    "reminder_2": "Reminder 2 sent",
    "posted": "Posted",
    "not_posted": "Not posted",
    "reshared": "Reshared",
    "rights_asked": "Rights asked",
    "rights_given": "Rights given",
    "rights_refused": "Rights refused",
    "closed": "Closed",
}
# The Collaborations page's groups, in order: each stage belongs to one.
GROUPS: Final[dict[str, tuple[str, ...]]] = {
    "reaching": ("shortlisted", "warming_up", "contacted", "follow_up_1", "follow_up_2"),
    "agreed": ("agreed", "print_chosen"),
    "gifted": ("gift_sent", "arrival_checked", "reminder_1", "reminder_2"),
    "posted": ("posted", "reshared", "rights_asked", "rights_given", "rights_refused"),
    "closed": ("declined", "no_reply", "not_posted", "closed"),
}
REPLIES: Final = ("agreed", "declined", "no_reply")
POST_OUTCOMES: Final = ("posted", "not_posted")
RIGHTS: Final = ("rights_given", "rights_refused")
# Any of these done means reaching out is over, even when no reply was dated (the team may go
# straight to "Gift sent").
PAST_REACHING: Final = tuple(s for s in STAGES if s not in GROUPS["reaching"])

# Starting values in days (owner's decision 4); the team changes them in Lists.
STARTING_TIMINGS: Final[dict[str, int]] = {
    "warm_up_days": 7,  # warming up lasts this long before contact is due
    "follow_up_1_days": 4,  # after contact
    "follow_up_2_days": 7,  # after follow-up 1; also how long after follow-up 2 "No reply?" asks
    "arrival_check_days": 7,  # "did it arrive?" after Gift sent
    "content_due_days": 28,  # content due after Gift sent
    "reminder_gap_days": 7,  # each of the two gentle reminders, after content due
    "recheck_days": 90,  # a creator's next re-check
    "code_window_days": 60,  # how long a code's orders count for its round
}
MAX_TIMING_DAYS: Final = 365
# A date the team types (a stage, content due, rights, a re-check) lies within this many years of
# today: a mistyped year (0002, 9999) is refused, not stored where it would break the reminders.
DATE_RANGE_YEARS: Final = 5


def stage_of(stages: Mapping[str, Any]) -> str:
    """The round's stage: the latest stage, in the stage order, that has a date."""
    happened = [s for s in STAGES if dated(stages, s)]
    return happened[-1] if happened else STAGES[0]


def done(stages: Mapping[str, Any], stage: str) -> bool:
    """A stage that happened (has a date) or was skipped."""
    entry = stages.get(stage) or {}
    return bool(entry.get("on") or entry.get("skipped"))


def gift_sent_on(stages: Mapping[str, Any]) -> date | None:
    """The day the team handed the gift over to be sent: the start of the code window."""
    return dated(stages, "gift_sent")


def content_due(
    collab: Mapping[str, Any], timings: Mapping[str, int], days_off: Iterable[int]
) -> date | None:
    """The day content is due: the date typed on the round, else Gift sent + the team's days on a
    working day; None before the gift is sent."""
    typed = collab.get("content_due_on")
    if typed:
        return _as_date(typed)
    sent = gift_sent_on(collab.get("stages") or {})
    if sent is None:
        return None
    return on_working_day(sent + timedelta(days=timings["content_due_days"]), days_off)


def not_to_contact(collab: Mapping[str, Any]) -> bool:
    """The round's creator is marked "Do not work with" (the creator as read with the round)."""
    return bool((collab.get("creator") or {}).get("do_not_work"))


def in_date_range(day: date, today: date) -> bool:
    """A typed date no more than DATE_RANGE_YEARS from today, either way (29 Feb safe)."""
    reach = timedelta(days=round(365.25 * DATE_RANGE_YEARS))
    return today - reach <= day <= today + reach


def on_working_day(day: date, days_off: Iterable[int]) -> date:
    """`day` when it is a working day, else the next working day (part 1's next_working_day always
    returns a later day, so it is asked from the day before)."""
    return next_working_day(day - timedelta(days=1), days_off)


def reminders(
    collab: Mapping[str, Any], timings: Mapping[str, int], days_off: Iterable[int], today: date
) -> list[dict[str, Any]]:
    """What the round's owner should do next, each {kind, label, due_on}: at most one about reaching
    out, one about the gift's arrival and one about the content. Archived and closed rounds, rounds
    with a creator marked "Do not work with" (nobody contacts them again), and stages done or
    skipped remind nothing."""
    stages = collab.get("stages") or {}
    if collab.get("archived") or done(stages, "closed") or not_to_contact(collab):
        return []
    off = tuple(days_off)
    found = [
        _reaching_out(stages, timings),
        _arrival(stages, timings),
        _content(collab, timings, off, today),
    ]
    return [{**r, "due_on": on_working_day(r["due_on"], off)} for r in found if r]


def _reaching_out(stages: Mapping[str, Any], t: Mapping[str, int]) -> dict[str, Any] | None:
    if _any_done(stages, PAST_REACHING):
        return None
    steps = (
        ("warming_up", "contacted", "warm_up_days", "Contact"),
        ("contacted", "follow_up_1", "follow_up_1_days", "Follow up with"),
        ("follow_up_1", "follow_up_2", "follow_up_2_days", "Follow up again with"),
        ("follow_up_2", "no_reply", "follow_up_2_days", "No reply? Close the round for"),
    )
    for since, next_stage, days, label in reversed(steps):
        start = dated(stages, since)
        if start is not None:
            if done(stages, next_stage):
                return None
            return _reminder(next_stage, label, start + timedelta(days=t[days]))
    return None


def _arrival(stages: Mapping[str, Any], t: Mapping[str, int]) -> dict[str, Any] | None:
    sent = gift_sent_on(stages)
    if sent is None or done(stages, "arrival_checked") or _any_done(stages, POST_OUTCOMES):
        return None
    return _reminder(
        "arrival_checked",
        "Did the gift arrive? Ask",
        sent + timedelta(days=t["arrival_check_days"]),
    )


def _content(
    collab: Mapping[str, Any], t: Mapping[str, int], off: tuple[int, ...], today: date
) -> dict[str, Any] | None:
    """Content due; a week later the first gentle reminder; a week after that the second; then
    nothing more (two reminders at most)."""
    stages = collab.get("stages") or {}
    due = content_due(collab, t, off)
    if due is None or _any_done(stages, POST_OUTCOMES) or done(stages, "reminder_2"):
        return None
    gap = timedelta(days=t["reminder_gap_days"])
    if done(stages, "reminder_1"):
        first = dated(stages, "reminder_1") or due + gap
        return _reminder("reminder_2", "Send the last gentle reminder to", first + gap)
    if today >= due + gap:
        return _reminder("reminder_1", "Send a gentle reminder to", due + gap)
    return _reminder("content_due", "Content due from", due)


def reminder_groups(
    items: Iterable[Mapping[str, Any]], today: date
) -> dict[str, list[dict[str, Any]]]:
    """Reminders sorted into Late, Today and Next 7 days (part 1's horizon), soonest first; later
    ones are left out."""
    groups: dict[str, list[dict[str, Any]]] = {"late": [], "today": [], "week": []}
    last = today + timedelta(days=TODAY_HORIZON_DAYS)
    for it in items:
        due = _as_date(it["due_on"])
        key = "late" if due < today else "today" if due == today else "week" if due <= last else ""
        if key:
            groups[key].append({**it, "due_on": due.isoformat()})
    for rows in groups.values():
        rows.sort(key=lambda r: (r["due_on"], str(r.get("handle") or "")))
    return groups


def code_windows(
    rounds: Iterable[Mapping[str, Any]], window_days: int
) -> dict[str, tuple[date, date]]:
    """Each round's code window {round id: (first day, last day)}: from Gift sent for the team's
    window, cut the day before a later round of the same store and code starts. Rounds without a
    code or a Gift sent date have no window."""
    by_code: dict[tuple[str, str], list[tuple[date, str]]] = {}
    for r in rounds:
        start = gift_sent_on(r.get("stages") or {})
        code = str(r.get("discount_code") or "").casefold()
        if start is not None and code:
            by_code.setdefault((str(r["store_id"]), code), []).append((start, str(r["id"])))
    out: dict[str, tuple[date, date]] = {}
    for starts in by_code.values():
        starts.sort()
        for i, (start, rid) in enumerate(starts):
            end = start + timedelta(days=window_days - 1)
            if i + 1 < len(starts) and starts[i + 1][0] <= end:
                end = starts[i + 1][0] - timedelta(days=1)
            out[rid] = (start, max(start - timedelta(days=1), end))
    return out


def code_results(
    rounds: Iterable[Mapping[str, Any]],
    windows: Mapping[str, tuple[date, date]],
    sales: Iterable[Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Each round's code orders, net sales in cents and the currency they are in: the store's daily
    rows for the round's code (any capitals) inside its window. A round whose creator was forgotten
    keeps the results written on it then."""
    rows = list(sales)
    out: dict[str, dict[str, Any]] = {}
    for r in rounds:
        rid = str(r["id"])
        if r.get("kept_code_orders") is not None:
            out[rid] = {
                "orders": int(r["kept_code_orders"]),
                "net_cents": int(r.get("kept_code_net_cents") or 0),
                "currency": str(r.get("kept_currency") or ""),
            }
            continue
        window = windows.get(rid)
        if window is None:
            continue
        code = str(r.get("discount_code") or "").casefold()
        mine = [
            s
            for s in rows
            if s["store_id"] == r["store_id"]
            and str(s["discount_code"]).casefold() == code
            and window[0] <= _as_date(s["day"]) <= window[1]
        ]
        out[rid] = {
            "orders": sum(int(s.get("orders") or 0) for s in mine),
            "net_cents": sum(int(s.get("net_cents") or 0) for s in mine),
            "currency": next((str(s["currency"]) for s in mine if s.get("currency")), ""),
        }
    return out


def money_total(amounts: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Cents added up per currency: money in two currencies is never added together."""
    out: dict[str, int] = {}
    for a in amounts:
        if a.get("net_cents"):
            key = str(a.get("currency") or "")
            out[key] = out.get(key, 0) + int(a["net_cents"])
    return out


def _any_done(stages: Mapping[str, Any], names: Iterable[str]) -> bool:
    return any(done(stages, s) for s in names)


def _reminder(kind: str, label: str, due: date) -> dict[str, Any]:
    return {"kind": kind, "label": label, "due_on": due}


def dated(stages: Mapping[str, Any], stage: str) -> date | None:
    """The date a stage happened; None when it has none (not yet, or skipped)."""
    value = (stages.get(stage) or {}).get("on")
    return _as_date(value) if value else None


def _as_date(value: Any) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])

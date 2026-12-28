"""One status line and one next button for a gift round (owner, 24 Dec 2026: "so many dates", as
little effort as possible from the team).

Pure: no database, no clock. A round keeps its 20 dated stages exactly as they are (collabs.py);
the team sees six steps of them and presses what just happened. Each press says which stages the
server dates on the day it is saved, so the reminders, the weekly counts and the results go on
reading the same dates.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any, Final

from . import collabs

# The status line: each step and the stage whose date it shows.
STEPS: Final = (
    ("shortlisted", "Shortlisted"),
    ("contacted", "Contacted"),
    ("agreed", "Agreed"),
    ("gift_sent", "Gift sent"),
    ("posted", "Posted"),
    ("closed", "Closed"),
)
STEP_KEYS: Final = tuple(key for key, _ in STEPS)
# Where a round stands when its latest stage is not itself a step of the line.
STEP_OF: Final[dict[str, str]] = {
    "warming_up": "shortlisted",
    "follow_up_1": "contacted",
    "follow_up_2": "contacted",
    "print_chosen": "agreed",
    "arrival_checked": "gift_sent",
    "reminder_1": "gift_sent",
    "reminder_2": "gift_sent",
    "reshared": "posted",
    "rights_asked": "posted",
    "rights_given": "posted",
    "rights_refused": "posted",
}
# An ending takes the place of the step that did not happen.
ENDINGS: Final[dict[str, str]] = {
    "declined": "agreed",
    "no_reply": "agreed",
    "not_posted": "posted",
}
Row = dict[str, Any]


def round_steps(
    collab: Mapping[str, Any], due: Iterable[Mapping[str, Any]], today: date, *, send_gift: bool
) -> Row:
    """{path, main, others}: the six steps, the one thing to press next and what else may have
    happened. `due`: the round's reminders (collabs.reminders). `send_gift`: Flowmerce can send the
    gift itself, so Agreed leads to the gift form. Nothing to press on a closed or archived round,
    nor for a creator who was forgotten or is marked Do not work with."""
    stages = collab.get("stages") or {}
    now = place_of(stages)
    path = _path(stages, now)
    if collab.get("archived") or not collab.get("creator_id") or collabs.not_to_contact(collab):
        return {"path": path, "main": None, "others": []}
    late = {r["kind"] for r in due if r["due_on"] <= today}
    choices = _choices(now, stages, late, send_gift)
    return {"path": path, "main": choices[0] if choices else None, "others": choices[1:]}


def place_of(stages: Mapping[str, Any]) -> str:
    """Where the round stands: a step of the line, or an ending. A step ticked Skipped counts as
    passed, so the round is not asked for it again."""
    stage = collabs.stage_of(stages)
    place = STEP_OF.get(stage, stage)
    while place in STEP_KEYS[:-1]:
        following = STEP_KEYS[STEP_KEYS.index(place) + 1]
        if not collabs.done(stages, following):
            break
        place = following
    return place


def _path(stages: Mapping[str, Any], now: str) -> list[Row]:
    at = STEP_KEYS.index(ENDINGS.get(now, now))
    out = []
    for i, (key, label) in enumerate(STEPS):
        ended = i == at and now in ENDINGS
        on = collabs.dated(stages, now if ended else key)
        out.append(
            {
                "key": key,
                "label": collabs.STAGE_LABELS[now] if ended else label,
                "on": on.isoformat() if on else None,
                "state": _state(i, at, dated=on is not None),
            }
        )
    return out


def _state(i: int, at: int, *, dated: bool) -> str:
    if i == at:
        return "current"
    if i > at:
        return "later"
    return "done" if dated else "skipped"


def _choices(now: str, stages: Mapping[str, Any], late: set[str], send_gift: bool) -> list[Row]:
    """What can be pressed, the likeliest first."""
    if now == "shortlisted":
        return [
            _press("contacted", "I messaged them", message="first_message"),
            _already_yes(),
        ]
    if now == "contacted":
        return _waiting_for_a_reply(stages, late)
    if now == "agreed":
        return _gift_to_send(send_gift)
    if now == "gift_sent":
        return _waiting_for_the_post(stages, late)
    if now == "posted":
        return _after_the_post(stages)
    if now == "not_posted":
        return [_close("one_off", "Close as one-off"), _posted("They posted after all")]
    if now in ("declined", "no_reply"):
        return [_yes("They said yes after all")]
    return []


def _waiting_for_a_reply(stages: Mapping[str, Any], late: set[str]) -> list[Row]:
    yes = _yes("They said yes")
    no = _press("declined", "They said no")
    silent = _press("no_reply", "No reply, end the round")
    second_sent = collabs.dated(stages, "follow_up_2")
    follow_ups = () if second_sent else ("follow_up_1", "follow_up_2")
    waiting = [s for s in follow_ups if not collabs.done(stages, s)]
    if not waiting:
        return [silent, yes, no] if "no_reply" in late else [yes, no, silent]
    again = _press(waiting[0], "I followed up", message="follow_up")
    return [again, yes, no] if waiting[0] in late else [yes, no, again]


def _gift_to_send(send_gift: bool) -> list[Row]:
    if not send_gift:
        return [_press("gift_sent", "The gift is sent", message="agreement")]
    form: Row = {"key": "send_gift", "label": "Send the gift", "opens": "gift", "saves": None}
    return [
        {**form, "message": "agreement"},
        _press("gift_sent", "Already sent another way"),
    ]


def _waiting_for_the_post(stages: Mapping[str, Any], late: set[str]) -> list[Row]:
    posted = _posted("They posted")
    not_posted = _press("not_posted", "They will not post")
    arrived = _press("arrival_checked", "The gift arrived", message="arrival_check")
    unanswered = [] if collabs.done(stages, "arrival_checked") else [arrived]
    waiting = [s for s in ("reminder_1", "reminder_2") if s in late]
    if waiting:
        return [_press(waiting[0], "I sent a reminder"), posted, *unanswered, not_posted]
    if "arrival_checked" in late:
        return [arrived, posted, not_posted]
    return [posted, *unanswered, not_posted]


def _after_the_post(stages: Mapping[str, Any]) -> list[Row]:
    closing = [
        _close("repeat", "Close, work together again"),
        _close("one_off", "Close as one-off"),
    ]
    if any(collabs.done(stages, s) for s in collabs.RIGHTS):
        return closing
    return [*closing, _press("rights_given", "They allow a reshare")]


def _press(stage: str, label: str, message: str | None = None) -> Row:
    """One press: `saves` is what the page sends back, `message` the template to copy first."""
    saves = {"stages": {stage: {"today": True}}}
    return {"key": stage, "label": label, "opens": None, "saves": saves, "message": message}


def _yes(label: str) -> Row:
    """A yes also takes back an earlier no: a round cannot be both."""
    press = _press("agreed", label)
    press["saves"]["stages"] |= {"declined": None, "no_reply": None}
    return press


def _already_yes() -> Row:
    """They were in touch and agreed at once: both steps happened, so the weekly outreach counts
    the contact its yes belongs to."""
    press = _yes("They already said yes")
    press["saves"]["stages"] |= {"contacted": {"today": True}}
    return press


def _posted(label: str) -> Row:
    """Posted asks for the post's link first; a Story has none, so it may stay empty."""
    press = _press("posted", label)
    press["saves"]["stages"] |= {"not_posted": None}
    return {**press, "opens": "link"}


def _close(outcome: str, label: str) -> Row:
    """Closing saves the outcome; the round's own rule then dates Closed (collab_service.py)."""
    saves = {"close_outcome": outcome}
    return {"key": f"close_{outcome}", "label": label, "opens": None, "saves": saves}

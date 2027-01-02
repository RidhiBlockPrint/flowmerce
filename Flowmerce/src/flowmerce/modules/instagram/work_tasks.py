"""Instagram > Work: today's steps as tasks in plain words (owner, 29 Dec 2026: "a work tab" that
tells the team what to do today; docs/plans/instagram-work-page.md). Pure: service.today_page reads
the steps, sorts them into Late, Today and This week, and hands them here while INSTAGRAM_WORK_PAGE
is on.

Each step gets its `kind` and its `task`. A shoot still to come also gives a task of its own,
"Collect the props", on the working day before it. Nothing stores that one as done: on the shoot
day the shoot takes its place. Nothing here fails: a format the team added gets the step's general
words.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any, Final

from . import workflow

Row = dict[str, Any]
Groups = Mapping[str, list[Row]]
SHOOT: Final = "shoot"
PROPS: Final = "props"
# Every kind of work in the order it is done, as the page's buttons name it.
KINDS: Final = {
    "idea": "Ideas",
    "script": "Scripts",
    PROPS: "Props",
    SHOOT: "Shoots",
    "editing": "Editing",
    "verification": "Checks",
    "post": "Posting",
}
TASKS: Final = {
    "idea": "Think it through and review the idea",
    "script": "Write the script",
    SHOOT: "Shoot it",
    "editing": "Edit it",
    "verification": "Check it before it goes out",
    "post": "Post it on Instagram",
}
# (step, format) where the general words above would be wrong or vague.
TASKS_BY_FORMAT: Final = {
    ("script", "carousel"): "Write the slides",
    ("script", "image"): "Write the words",
    (SHOOT, "reel"): "Film the reel",
    (SHOOT, "carousel"): "Take the carousel's pictures",
    (SHOOT, "image"): "Take the picture",
    (SHOOT, "story"): "Shoot the story",
    ("editing", "reel"): "Edit the reel",
    ("editing", "carousel"): "Finish the pictures",
    ("editing", "image"): "Finish the picture",
    ("editing", "story"): "Finish the story",
}


def in_words(groups: Groups, today: date, days_off: Iterable[int]) -> dict[str, list[Row]]:
    """The page's groups with every step as a task, and the props to collect among them."""
    off = frozenset(days_off)
    steps = [_task(step) for rows in groups.values() for step in rows]
    props = [_collect_props(step, today, off) for step in steps if _is_to_come(step, today)]
    return workflow.today_groups(steps + props, today)


def counts(groups: Groups) -> list[Row]:
    """How many tasks of each kind the page lists, in the order the work is done; kinds with none
    left out."""
    listed = [task["kind"] for rows in groups.values() for task in rows]
    return [
        {"key": kind, "label": label, "count": listed.count(kind)}
        for kind, label in KINDS.items()
        if kind in listed
    ]


def shows_props(task: Mapping[str, Any], today: date) -> bool:
    """Whether the task lists what to collect: the props task, and a shoot that is due or late."""
    return task["kind"] == PROPS or (task["kind"] == SHOOT and not _is_to_come(task, today))


def _task(step: Row) -> Row:
    words = TASKS_BY_FORMAT.get((step["step"], step["format"]), TASKS[step["step"]])
    return {**step, "kind": step["step"], "task": words}


def _is_to_come(step: Mapping[str, Any], today: date) -> bool:
    return step["step"] == SHOOT and date.fromisoformat(str(step["due_on"])) > today


def _collect_props(shoot: Row, today: date, days_off: frozenset[int]) -> Row:
    day = date.fromisoformat(str(shoot["due_on"]))
    collect_on = max(today, workflow.working_days_before(day, 1, days_off))
    task = {
        **shoot,
        "kind": PROPS,
        "task": f"Collect the props for the shoot on {day.day} {day:%b}",
        "due_on": collect_on.isoformat(),
    }
    return {**task, "flag": workflow.flag(task, today)}

"""Who usually does each step (owner, 22 Dec 2026: "Build phase B";
docs/plans/instagram-content-planner-fixes.md, section 3.3). The team chooses one person per step
and store on Instagram > Lists. Every new post then starts with those people on its steps, and one
button gives them the open steps that have nobody.

Rules
  * someone who has left the team keeps their place on Lists until another person is chosen, and is
    given no new work;
  * an empty team list means it could not be read, never that everybody left: new posts are then
    made without people;
  * the button only touches steps that are To do, have nobody and belong to a post that is not
    archived. The write itself checks To do and nobody again, so a second press changes nothing and
    a person chosen meanwhile is never written over. It leaves the post's version alone: a post
    Fill month made still counts as untouched, so an approved idea can fill it in.

Error strategy
  * loud (PeopleError, with what to do): a person or step that cannot be saved, no team list, nobody
    chosen, and a run that stopped half-way (how many steps were given; press again for the rest);
  * quiet, logged: a stored choice that is not in the expected shape is left out.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Mapping
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import data, workflow
from .config import BRANDS

log = logging.getLogger(__name__)

SETTING: Final = "step_people"
POSTS_AT_ONCE: Final = 100  # post ids named in one write, so its address stays short

StepPeople = dict[str, str]  # step: a Settings → Team id; a step nobody usually does is left out
Row = dict[str, Any]


class PeopleError(ValueError):
    """A choice or a press that cannot be carried out; the message says what to do."""


# ----------------------------------------------------------------------------------- the choices
def stored(value: Any) -> dict[str, StepPeople]:
    """The saved choices, every store present; what is not a step with a person is left out."""
    saved = value if isinstance(value, dict) else {}
    return {brand: _readable(saved.get(brand), brand) for brand in BRANDS}


def checked(value: Any, before: dict[str, StepPeople], team: list[Row]) -> dict[str, StepPeople]:
    """The choices sent from Lists, over those saved before; a store that was not sent stays. A new
    person must be on the team now; one who left may stay until the team chooses another."""
    if not isinstance(value, dict) or set(value) - set(BRANDS):
        raise PeopleError("Send who usually does each step by brand (ridhi, cpc).")
    return {**before, **{b: _checked(value[b], before[b], team) for b in value}}


def usual(brand: str, frame: Mapping[str, Any]) -> StepPeople:
    """Who a new post of this store starts with: the chosen people who are on the team now."""
    return _on_team(frame[SETTING][brand], frame["people"])


# ----------------------------------------------------------------------------------- open steps
def give_open_steps(body: Row, by: str) -> Row:
    """Count, or with `write` true give, a store's open steps without a person to its usual people.
    `others` counts the steps without a person that no usual person does."""
    brand = str(body.get("brand") or "")
    if brand not in BRANDS:
        raise PeopleError("Choose Ridhi or Cotton Print Club to give its open steps.")
    store = data.store(brand)
    chosen = _chosen_now(brand, store["workspace_id"])
    waiting = data.steps_without_person(store["id"])
    mine = [s for s in waiting if s["step"] in chosen]
    written = body.get("write") is True
    given = _give(brand, store["workspace_id"], mine, chosen, by) if written else mine
    return {
        "brand": brand,
        "steps": len(given),
        "posts": len({s["post_id"] for s in given}),
        "others": len(waiting) - len(mine),
        "written": written,
    }


def _chosen_now(brand: str, workspace: str) -> StepPeople:
    team = data.team(workspace)
    if not team:
        raise PeopleError(
            "The team list could not be read, so nobody was given work. Try again in a minute."
        )
    saved = stored(data.settings(workspace).get(SETTING, {}).get("value"))
    chosen = _on_team(saved[brand], team)
    if not chosen:
        raise PeopleError("Choose who usually does each step and press Save lists first.")
    return chosen


def _give(brand: str, workspace: str, steps: list[Row], chosen: StepPeople, by: str) -> list[Row]:
    """Write the people on these steps; the steps that took one. What was written before a failure
    stays, and gets its history line too."""
    given: list[Row] = []
    stopped: SupabaseError | None = None
    try:
        for person, theirs in _steps_of_each(chosen).items():
            posts = sorted({s["post_id"] for s in steps if s["step"] in theirs})
            for n in range(0, len(posts), POSTS_AT_ONCE):
                given += data.give_steps(posts[n : n + POSTS_AT_ONCE], theirs, person, by)
    except SupabaseError as e:
        stopped = e
    if given:
        _note(brand, workspace, len(given), chosen, by)
    if stopped:
        raise SupabaseError(
            stopped.state,
            f"{len(given)} of {len(steps)} open steps were given, then saving stopped. Press the "
            "button again for the rest.",
        ) from stopped
    return given


def _note(brand: str, workspace: str, count: int, chosen: StepPeople, by: str) -> None:
    """The run's one history line. The steps are given by then, so a failure is only logged."""
    change = {"open_steps_given": count, "to": chosen}
    try:
        data.add_history(workspace, "setting", f"{SETTING} {brand}", change, by)
    except SupabaseError as e:
        log.error("Instagram: %d open steps given (%s), no history line: %s", count, brand, e)


def _steps_of_each(chosen: StepPeople) -> dict[str, list[str]]:
    """Each person with the steps they usually do, so each is written once."""
    out: dict[str, list[str]] = defaultdict(list)
    for step, person in chosen.items():
        out[person].append(step)
    return dict(out)


# ----------------------------------------------------------------------------------- helpers
def _on_team(chosen: StepPeople, team: list[Row]) -> StepPeople:
    active = {p["id"] for p in team if p["active"]}
    return {step: person for step, person in chosen.items() if person in active}


def _readable(value: Any, brand: str) -> StepPeople:
    given = value if isinstance(value, dict) else {}
    good = {s: p for s, p in given.items() if s in workflow.STEPS and isinstance(p, str) and p}
    if len(good) != len(given) or not isinstance(value, dict | None):
        log.warning("Instagram: some of who usually does the steps (%s) cannot be read.", brand)
    return good


def _checked(value: Any, before: StepPeople, team: list[Row]) -> StepPeople:
    if not isinstance(value, dict) or set(value) - set(workflow.STEPS):
        raise PeopleError("Send one person for each step of the workflow.")
    chosen = {step: str(person) for step, person in value.items() if person}
    active = _on_team(chosen, team)
    for step in workflow.STEPS:
        if step in chosen and step not in active and chosen[step] != before.get(step):
            raise PeopleError(_not_on_team(step, team))
    return chosen


def _not_on_team(step: str, team: list[Row]) -> str:
    label = workflow.STEP_LABELS[step]
    if not team:
        return f"{label}: the team list could not be read, so nobody new can be chosen. Try later."
    return f"{label}: that person is not on the team in Settings > Team. Choose somebody else."

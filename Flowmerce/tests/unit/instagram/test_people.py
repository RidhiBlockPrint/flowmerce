"""Who usually does each step (modules/instagram/people.py; owner, 22 Dec 2026, phase B of
docs/plans/instagram-content-planner-fixes.md): new posts start with the store's usual people, the
team changes them on Lists, and "Give open steps" fills only open steps that have nobody. Against
the in-memory database of test_service.py, with made-up people."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from typing import Any

import httpx
import pytest

from flowmerce.modules.instagram import api, data, people, service, week_series, workflow
from flowmerce.modules.instagram.config import set_instagram_client
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

from .test_service import ALICE, CFG, NOW, WORKSPACE, FakeDb, new_post
from .test_service import _no_claims_list as _no_claims_list

WRITER, FILMER, LEFT = (f"{n}1111111-1111-4111-8111-111111111111" for n in "123")
TEAM = [
    {"id": WRITER, "name": "Writer", "active": True},
    {"id": FILMER, "name": "Filmer", "active": True},
    {"id": LEFT, "name": "Gone", "active": False},
]
USUAL = {"idea": WRITER, "script": WRITER, "shoot": FILMER}
NOBODY = dict.fromkeys(workflow.STEPS)


class PeopleDb(FakeDb):
    """FakeDb that also understands owner_id=is.null and the filters on a step's own post, and can
    refuse the writes after the first `steps_writes_left` ones on the steps."""

    steps_writes_left = 99

    def _answer(self, request: httpx.Request) -> httpx.Response:
        if request.method == "PATCH" and request.url.path.endswith("/ig_post_step"):
            self.steps_writes_left -= 1
            if self.steps_writes_left < 0:
                return httpx.Response(500, json={"code": "XX000", "message": "write failed"})
        return super()._answer(request)

    def _matches(self, row: dict[str, Any], params: list[tuple[str, str]]) -> bool:
        plain = [(k, v) for k, v in params if v != "is.null"]
        empty = [k for k, v in params if v == "is.null"]
        of_post = [(k.removeprefix("post."), v) for k, v in params if k.startswith("post.")]
        return (
            super()._matches(row, plain)
            and all(row.get(k) is None for k in empty)
            and all(self._post_has(row["post_id"], k, v) for k, v in of_post)
        )

    def _post_has(self, post_id: str, column: str, wanted: str) -> bool:
        have = self.post_row(post_id)[column]
        return wanted == f"eq.{str(have).lower() if isinstance(have, bool) else have}"


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> Iterator[PeopleDb]:
    fake = PeopleDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    team_is(monkeypatch, TEAM)
    yield fake
    set_instagram_client(None)
    data.forget_stores()


def team_is(monkeypatch: pytest.MonkeyPatch, team: list[dict[str, Any]]) -> None:
    monkeypatch.setattr(data, "team", lambda workspace: [dict(p) for p in team])


def usual_people(db: PeopleDb, **by_brand: dict[str, str]) -> None:
    """What the team saved on Lists before the test."""
    db.tables.setdefault("ig_setting", []).append(
        {"workspace_id": WORKSPACE, "key": "step_people", "value": by_brand, "version": 1}
    )


def saved_people(db: PeopleDb) -> Any:
    rows = [r for r in db.tables.get("ig_setting", []) if r["key"] == "step_people"]
    return rows[0]["value"] if rows else None


def make_post(**changes: Any) -> str:
    return str(service.create_post(new_post(**changes), ALICE, NOW)["post"]["id"])


def who(db: PeopleDb, post_id: str) -> dict[str, Any]:
    return {step: row.get("owner_id") for step, row in db.steps(post_id).items()}


def save(value: Any, version: int = 0) -> dict[str, Any]:
    body = {"step_people": value, "lists_version": version}
    return service.save_lists(body, ALICE, NOW)


def give(brand: str = "ridhi", write: bool = True) -> dict[str, Any]:
    return people.give_open_steps({"brand": brand, "write": write}, ALICE)


# ------------------------------------------------------------------------------- new posts
def test_a_new_post_starts_with_its_stores_usual_people(db: PeopleDb) -> None:
    usual_people(db, ridhi=USUAL, cpc={"idea": FILMER})

    assert who(db, make_post()) == {**NOBODY, **USUAL}
    assert who(db, make_post(brand="cpc")) == {**NOBODY, "idea": FILMER}


def test_with_nobody_chosen_a_new_post_has_nobody_as_before(db: PeopleDb) -> None:
    assert who(db, make_post()) == NOBODY


def test_a_person_sent_with_the_post_goes_before_the_usual_one(db: PeopleDb) -> None:
    usual_people(db, ridhi=USUAL)

    post = make_post(owners={"idea": FILMER, "script": None})

    assert who(db, post) == {**NOBODY, **USUAL, "idea": FILMER, "script": None}


def test_someone_who_left_the_team_or_is_not_on_it_gets_no_new_work(db: PeopleDb) -> None:
    unknown = "91111111-1111-4111-8111-111111111111"
    usual_people(db, ridhi={**USUAL, "idea": LEFT, "script": unknown})

    assert who(db, make_post()) == {**NOBODY, "shoot": FILMER}


def test_when_the_team_list_cannot_be_read_the_post_is_made_without_people(
    db: PeopleDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    usual_people(db, ridhi=USUAL)
    team_is(monkeypatch, [])

    assert who(db, make_post()) == NOBODY
    assert service.lists_page(NOW)["step_people"]["ridhi"] == USUAL  # nobody is taken off


def test_the_posts_of_fill_month_get_the_usual_people(db: PeopleDb) -> None:
    usual_people(db, cpc=USUAL)
    series = {"weekday": 5, "name": "Deal Drop", "format": "story", "purpose": "conversion"}
    week = {"cpc": [{**series, "pillar": None, "time": "10:00"}]}
    db.tables["ig_setting"].append(
        {"workspace_id": WORKSPACE, "key": "week_series", "value": week, "version": 1}
    )

    service.fill_month({"brand": "cpc", "month": "2027-01", "write": True}, ALICE, NOW)

    made = [p["id"] for p in db.tables["ig_post"]]
    assert len(made) == 5
    assert all(who(db, post) == {**NOBODY, **USUAL} for post in made)


def test_an_idea_put_in_a_filled_post_keeps_its_people_and_fills_the_gaps(db: PeopleDb) -> None:
    post = make_post(owners={"idea": FILMER})
    db.post_row(post)["idea_id"] = None
    usual_people(db, ridhi=USUAL)
    frame = service.lists_page(NOW)

    assert service.fill_in_post(post, new_post(), frame, ALICE, ("idea",))

    assert who(db, post) == {**NOBODY, **USUAL, "idea": FILMER}


def test_steps_missing_from_a_half_saved_post_are_added_with_their_people(db: PeopleDb) -> None:
    post = make_post()
    db.tables["ig_post_step"] = [db.steps(post)["idea"]]
    usual_people(db, ridhi=USUAL)

    service.save_step(post, "idea", {"state": "done", "version": 1}, ALICE, NOW)

    assert who(db, post) == {**NOBODY, **USUAL, "idea": None}


# ------------------------------------------------------------------------------- saving on Lists
def test_the_choice_is_saved_and_shown_for_both_stores(db: PeopleDb) -> None:
    page = save({"ridhi": {**NOBODY, **USUAL}, "cpc": {}})

    assert page["step_people"] == {"ridhi": USUAL, "cpc": {}}
    assert page["lists_version"] == 1
    assert service.lists_page(NOW)["step_people"] == {"ridhi": USUAL, "cpc": {}}


def test_a_store_that_is_not_sent_keeps_its_people(db: PeopleDb) -> None:
    usual_people(db, ridhi=USUAL, cpc=USUAL)

    save({"cpc": {"post": FILMER}})

    assert saved_people(db) == {"ridhi": USUAL, "cpc": {"post": FILMER}}


def test_a_lists_save_without_people_leaves_them_alone(db: PeopleDb) -> None:
    usual_people(db, ridhi=USUAL)

    service.save_lists({"days_off": [7], "lists_version": 0}, ALICE, NOW)

    assert saved_people(db) == {"ridhi": USUAL}


def test_everybody_can_be_taken_off_again(db: PeopleDb) -> None:
    usual_people(db, ridhi=USUAL)

    save({"ridhi": NOBODY})

    assert saved_people(db) == {"ridhi": {}, "cpc": {}}


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ({"ridhi": {"idea": LEFT}}, "Idea: that person is not on the team"),
        ({"ridhi": {"idea": "somebody"}}, "Idea: that person is not on the team"),
        ({"ridhi": {"filming": WRITER}}, "one person for each step"),
        ({"ridhi": [WRITER]}, "one person for each step"),
        ({"both": USUAL}, "by brand"),
        ([USUAL], "by brand"),
    ],
)
def test_people_that_cannot_be_used_are_refused_and_nothing_is_saved(
    db: PeopleDb, value: Any, reason: str
) -> None:
    with pytest.raises(people.PeopleError, match=reason):
        save(value)
    assert "ig_setting" not in db.tables or db.tables["ig_setting"] == []


def test_someone_who_left_may_stay_until_the_team_chooses_another(db: PeopleDb) -> None:
    usual_people(db, ridhi={"idea": LEFT})

    save({"ridhi": {"idea": LEFT, "script": WRITER}})
    assert saved_people(db)["ridhi"] == {"idea": LEFT, "script": WRITER}

    with pytest.raises(people.PeopleError, match="Shoot: that person is not on the team"):
        save({"ridhi": {"idea": LEFT, "shoot": LEFT}}, version=1)


def test_without_a_team_list_nobody_new_is_chosen_and_nobody_is_said_to_have_left(
    db: PeopleDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    usual_people(db, ridhi={"idea": WRITER})
    team_is(monkeypatch, [])

    save({"ridhi": {"idea": WRITER}})  # the same people are fine
    with pytest.raises(people.PeopleError, match="Script: the team list could not be read"):
        save({"ridhi": {"idea": WRITER, "script": FILMER}}, version=1)


@pytest.mark.parametrize("value", [None, "x", {"ridhi": "x"}, {"ridhi": {"filming": WRITER}}])
def test_a_stored_choice_that_cannot_be_read_counts_as_nobody(value: Any) -> None:
    assert people.stored(value) == {"ridhi": {}, "cpc": {}}


# ------------------------------------------------------------------------------- open steps
def test_the_button_first_only_counts(db: PeopleDb) -> None:
    posts = [make_post(), make_post()]
    usual_people(db, ridhi=USUAL)

    answer = give(write=False)

    # idea, script and shoot of two posts; editing, verification and post have no usual person
    assert answer == {"brand": "ridhi", "steps": 6, "posts": 2, "others": 6, "written": False}
    assert all(who(db, post) == NOBODY for post in posts)


def test_open_steps_without_a_person_are_given_once(db: PeopleDb) -> None:
    post = make_post()
    usual_people(db, ridhi=USUAL)

    assert (give()["steps"], who(db, post)) == (3, {**NOBODY, **USUAL})
    again = give()

    assert (again["steps"], again["posts"], again["others"]) == (0, 0, 3)
    assert len([h for h in db.tables["ig_history"] if h["entity"] == "setting"]) == 1


def test_done_skipped_and_named_steps_archived_posts_and_the_other_store_are_left_alone(
    db: PeopleDb,
) -> None:
    worked_on, archived, other = make_post(), make_post(), make_post(brand="cpc")
    steps = db.steps(worked_on)
    steps["idea"]["state"] = "done"
    steps["script"]["state"] = "skipped"
    steps["shoot"]["owner_id"] = WRITER
    db.post_row(archived)["archived"] = True
    usual_people(db, ridhi={**USUAL, "post": FILMER}, cpc=USUAL)

    assert give()["steps"] == 1

    assert who(db, worked_on) == {**NOBODY, "shoot": WRITER, "post": FILMER}
    assert who(db, archived) == who(db, other) == NOBODY


def test_a_person_chosen_after_the_count_is_never_written_over(
    db: PeopleDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    post = make_post()
    usual_people(db, ridhi=USUAL)
    read = data.steps_without_person

    def read_then_a_colleague_saves(store_id: str) -> list[dict[str, Any]]:
        rows = read(store_id)
        db.steps(post)["idea"]["owner_id"] = FILMER
        db.steps(post)["script"]["state"] = "done"
        return rows

    monkeypatch.setattr(data, "steps_without_person", read_then_a_colleague_saves)

    assert give()["steps"] == 1  # only Shoot
    assert who(db, post) == {**NOBODY, "idea": FILMER, "shoot": FILMER}


def test_a_post_of_fill_month_stays_untouched_so_an_idea_can_still_fill_it(db: PeopleDb) -> None:
    day = date(2027, 1, 14)
    post_id = week_series.post_id("ridhi", day, "At home")
    make_post(id=post_id, title="At home")
    usual_people(db, ridhi=USUAL)

    give()

    assert week_series.is_untouched(db.post_row(post_id), "ridhi")


def test_someone_who_left_is_not_given_open_steps(db: PeopleDb) -> None:
    post = make_post()
    usual_people(db, ridhi={"idea": LEFT, "shoot": FILMER})

    assert (give()["steps"], who(db, post)) == (1, {**NOBODY, "shoot": FILMER})


@pytest.mark.parametrize(
    ("chosen", "team", "reason"),
    [
        ({}, TEAM, "press Save lists first"),
        ({"idea": LEFT}, TEAM, "press Save lists first"),
        (USUAL, [], "team list could not be read"),
    ],
)
def test_the_button_says_why_nobody_can_be_given_work(
    db: PeopleDb,
    monkeypatch: pytest.MonkeyPatch,
    chosen: dict[str, str],
    team: list[dict[str, Any]],
    reason: str,
) -> None:
    post = make_post()
    usual_people(db, ridhi=chosen)
    team_is(monkeypatch, team)

    with pytest.raises(people.PeopleError, match=reason):
        give()
    assert who(db, post) == NOBODY


@pytest.mark.parametrize("brand", ["all", "", None])
def test_open_steps_are_given_for_one_store_at_a_time(db: PeopleDb, brand: Any) -> None:
    with pytest.raises(people.PeopleError, match="Ridhi or Cotton Print Club"):
        people.give_open_steps({"brand": brand, "write": True}, ALICE)


def test_more_steps_than_one_page_and_one_write_hold_are_all_given(
    db: PeopleDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    posts = [make_post() for _ in range(5)]
    usual_people(db, ridhi=USUAL)
    monkeypatch.setattr(data, "MAX_ROWS", 6)  # 30 steps: five full pages, then an empty one
    monkeypatch.setattr(people, "POSTS_AT_ONCE", 2)

    answer = give()

    assert (answer["steps"], answer["posts"], answer["others"]) == (15, 5, 15)
    assert all(who(db, post) == {**NOBODY, **USUAL} for post in posts)


def test_a_run_that_stops_half_way_says_how_many_and_the_next_press_does_the_rest(
    db: PeopleDb,
) -> None:
    post = make_post()
    usual_people(db, ridhi=USUAL)
    db.steps_writes_left = 1  # the writer's two steps are stored, the filmer's is refused

    with pytest.raises(SupabaseError, match="2 of 3 open steps were given.*Press the button again"):
        give()
    line = next(h for h in db.tables["ig_history"] if h["entity"] == "setting")
    assert (line["change"], line["by_user"]) == ({"open_steps_given": 2, "to": USUAL}, ALICE)

    db.steps_writes_left = 99
    assert give()["steps"] == 1
    assert who(db, post) == {**NOBODY, **USUAL}


def test_steps_given_are_reported_even_when_the_history_line_fails(db: PeopleDb) -> None:
    post = make_post()
    usual_people(db, ridhi=USUAL)
    db.failing = ("ig_history",)

    assert give()["steps"] == 3
    assert who(db, post) == {**NOBODY, **USUAL}


# ------------------------------------------------------------------------------- the route
def test_the_route_counts_first_and_keeps_an_audit_line_only_when_steps_are_given(
    db: PeopleDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines: list[Any] = []
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setattr(api, "require_perm", lambda request, perm: {"email": ALICE})
    monkeypatch.setattr(api, "audit", lambda *a, **k: lines.append((a[1], a[4], k["summary"])))
    post = make_post()
    usual_people(db, ridhi=USUAL)
    request: Any = None

    counted = api.give_open_steps(request, {"brand": "ridhi", "write": False})
    assert (counted["steps"], who(db, post), lines) == (3, NOBODY, [])

    api.give_open_steps(request, {"brand": "ridhi", "write": True})
    assert who(db, post) == {**NOBODY, **USUAL}
    given = "3 open steps of 1 posts given to the usual people"
    assert lines == [("instagram.open_steps", "ridhi", given)]


def test_a_choice_that_cannot_be_used_is_a_400_with_its_reason(
    db: PeopleDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")

    with pytest.raises(HttpError) as refused:
        api._call(lambda: save({"ridhi": {"idea": LEFT}}))

    assert (refused.value.status, refused.value.code) == (400, "bad_request")
    assert "not on the team" in str(refused.value)


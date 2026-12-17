"""CRO team tasks, the flow (cro/service.py + cro/task_data.py): assigning a card twice gives one
task, Done writes one Change log line and starts one before/after check on the store's own day,
side steps that fail keep the Done and are retried, and the switch hides it all. The tables are an
in-memory stand-in that keeps the same one-step rules as the database (`Tables`); the requests
task_data sends are checked against a recording PostgREST (`FakeDb` from test_new_database)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import service, task_data, tasks
from flowmerce.modules.shipping.supabase import SupabaseError

from .test_new_database import STORE_ID, FakeDb

PHOENIX = ZoneInfo("America/Phoenix")
KEY = "landing_fix:/collections/quilts"
CARD = {
    "key": KEY,
    "title": "Quilts page converts below the store",
    "evidence": "1.1% vs 2.4% on 3,120 visits",
    "steps": ["Move the size guide up"],
    "impact": 812.345,
    "experiment_metric": "added_to_cart_rate",
    "measure": {"check_after_days": 21},
    "diagnosis": "Visitors leave before adding to cart",
}
LATE_EVENING = datetime(2026, 12, 1, 6, 30, tzinfo=UTC)  # 23:30 on 30 Nov in Phoenix
NEXT_MONTH = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)  # a retry two days later, in December


class Tables:
    """team_task in memory with the database's one-step rules: one row per card, Done only while
    not Done, a side step claimed only while it is empty or its claim is stale."""

    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.history: list[dict[str, Any]] = []
        self.team: list[dict[str, Any]] = []
        self.fail_finish: list[str] = []  # side steps whose next finish fails once

    def tasks(self, store: str, since: str, c: Any = None) -> list[dict[str, Any]]:
        return [dict(r) for r in self.rows.values()]

    def task(self, store: str, key: str, c: Any = None) -> dict[str, Any] | None:
        return dict(self.rows[key]) if key in self.rows else None

    def assign(
        self, store: str, key: str, copy: dict[str, Any], fields: dict[str, Any], by: str
    ) -> tuple[dict[str, Any], bool]:
        created = key not in self.rows
        if created:
            self.rows[key] = {
                "source_key": key,
                **copy,
                "status": "todo",
                "done_on": None,
                "change_log_id": None,
                "experiment_id": None,
            }
        self.rows[key].update(fields)
        self.history.append({"key": key, **fields})
        return dict(self.rows[key]), created

    def mark_done(
        self, store: str, key: str, day: str, by: str
    ) -> tuple[dict[str, Any] | None, bool]:
        row = self.rows.get(key)
        if row is None:
            return None, False
        if row["status"] == "done":
            return dict(row), False
        row.update(status="done", done_on=day)
        return dict(row), True

    def set_status(self, store: str, key: str, status: str, by: str) -> dict[str, Any] | None:
        row = self.rows.get(key)
        if row is None:
            return None
        row.update(status=status, done_on=None)
        return dict(row)

    def claim(self, store: str, key: str, step: str, moment: datetime) -> str | None:
        row = self.rows[key]
        value = row[step]
        stale = value is not None and tasks.CLAIM_PREFIX <= value < tasks.stale_before(moment)
        if row["status"] != "done" or (value is not None and not stale):
            return None
        row[step] = tasks.claim_token(moment)
        return str(row[step])

    def finish(self, store: str, key: str, step: str, claimed: str, value: str | None) -> None:
        if step in self.fail_finish:
            self.fail_finish.remove(step)
            raise SupabaseError("error", "Supabase timeout")
        if self.rows[key][step] == claimed:
            self.rows[key][step] = value

    def people(self, store: str) -> list[dict[str, Any]]:
        return list(self.team)

    def set_people(self, store: str, team: list[dict[str, Any]], by: str) -> list[dict[str, Any]]:
        self.team = [{**p, "active": True} for p in team]
        return self.people(store)


class Store:
    """What the Done flow writes outside the task: Change log lines, checks and card statuses."""

    def __init__(self) -> None:
        self.changes: list[dict[str, Any]] = []
        self.experiments: list[dict[str, Any]] = []
        self.card_status: list[tuple[str, str]] = []
        self.fail_change = False

    def add_change(self, row: dict[str, Any]) -> dict[str, Any]:
        if self.fail_change:
            raise SupabaseError("error", "Supabase error 500")
        self.changes.append(row)
        return {**row, "id": f"chg-{len(self.changes)}"}

    def change_log(self, store: str, since: str) -> list[dict[str, Any]]:
        out = [{**r, "id": f"chg-{i + 1}"} for i, r in enumerate(self.changes)]
        return [r for r in out if r["entry_date"] >= since]

    def add_experiment(self, row: dict[str, Any]) -> dict[str, Any]:
        saved = {**row, "id": f"exp-{len(self.experiments) + 1}"}
        self.experiments.append(saved)
        return saved


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Tables, Store]]:
    monkeypatch.setenv("CRO_TEAM_TASKS", "on")
    tables, store = Tables(), Store()
    for name in (
        "tasks",
        "task",
        "assign",
        "mark_done",
        "set_status",
        "claim",
        "finish",
        "people",
        "set_people",
    ):
        monkeypatch.setattr(task_data, name, getattr(tables, name))
    monkeypatch.setattr(service, "store_timezone", lambda s: PHOENIX)
    monkeypatch.setattr(service, "_card", lambda b, k: CARD if k == KEY else None)
    monkeypatch.setattr(service, "_kept_card", lambda b, k: CARD if k == KEY else None)
    monkeypatch.setattr(service.data, "change_log", store.change_log)
    monkeypatch.setattr(service.data, "add_change", store.add_change)
    monkeypatch.setattr(service.data, "add_experiment", store.add_experiment)
    monkeypatch.setattr(service.data, "experiments", lambda s: store.experiments)
    monkeypatch.setattr(
        service.data, "set_rec_status", lambda s, k, st, by: store.card_status.append((k, st))
    )
    yield tables, store


def _assign(**kw: Any) -> dict[str, Any]:
    return service.assign_task("cpc", {"key": KEY, "role": "developer", **kw}, "manager")


def _done(now: datetime = LATE_EVENING) -> dict[str, Any]:
    return service.set_task_status("cpc", KEY, {"status": "done"}, "asha", now)


# ------------------------------------------------------------------------------------ assign
def test_assigning_a_card_twice_gives_one_task(world: tuple[Tables, Store]) -> None:
    tables, _ = world
    first = _assign(person="Asha", due_date="2026-12-31")
    second = _assign(role="graphic_designer", person="Ravi", due_date="2026-12-15")
    assert first["created"] and not second["created"]
    assert list(tables.rows) == [KEY]
    assert tables.rows[KEY]["person"] == "Ravi" and tables.rows[KEY]["role"] == "graphic_designer"
    assert len(tables.history) == 2


def test_a_task_keeps_the_cards_copy_and_money_in_cents(world: tuple[Tables, Store]) -> None:
    got = _assign(person="Asha")
    assert got["money_at_stake_cents"] == 81235 and got["page_path"] == "/collections/quilts"
    assert got["brand"] == "cpc" and got["role_label"] == "Developer"


def test_a_card_no_longer_on_the_plan_and_without_a_task_cannot_be_assigned(
    world: tuple[Tables, Store],
) -> None:
    with pytest.raises(service.InputError, match="no longer on the Action plan"):
        service.assign_task("cpc", {"key": "gone:/x", "role": "other"}, "manager")


def test_a_bad_role_is_refused_naming_the_card(world: tuple[Tables, Store]) -> None:
    with pytest.raises(service.InputError, match="Quilts page"):
        _assign(role="boss")


# ------------------------------------------------------------------------------------ Done
def test_done_writes_one_change_log_line_on_the_stores_own_day(
    world: tuple[Tables, Store],
) -> None:
    tables, store = world
    _assign(person="Asha")
    out = _done()
    assert out["warnings"] == [] and out["done_on"] == "2026-11-30"
    assert store.changes == [
        {
            "store": "CPC",
            "entry_date": "2026-11-30",
            "change": "Fixed: Quilts page converts below the store (Developer, Asha)",
            "area": "theme",
            "owner": "Asha",
            "created_by": "asha",
        }
    ]
    assert tables.rows[KEY]["change_log_id"] == "chg-1"
    assert (KEY, "done") in store.card_status


def test_done_starts_the_check_from_the_done_day_on_the_cards_metric(
    world: tuple[Tables, Store],
) -> None:
    tables, store = world
    _assign()
    _done()
    (exp,) = store.experiments
    assert exp["start_date"] == "2026-11-30" and exp["end_date"] == "2026-12-20"  # 21 days
    assert exp["metric"] == "added_to_cart_rate" and exp["page_path"] == "/collections/quilts"
    assert exp["rec_key"] == KEY and tables.rows[KEY]["experiment_id"] == "exp-1"


def test_done_pressed_twice_writes_one_line_and_one_check(world: tuple[Tables, Store]) -> None:
    _, store = world
    _assign()
    _done()
    _done()
    assert len(store.changes) == 1 and len(store.experiments) == 1


def test_done_then_doing_then_done_again_writes_no_second_line(
    world: tuple[Tables, Store],
) -> None:
    _, store = world
    _assign()
    _done()
    back = service.set_task_status("cpc", KEY, {"status": "doing"}, "asha", LATE_EVENING)
    assert back["status"] == "doing" and back["done_on"] is None
    _done(datetime(2026, 12, 3, 18, 0, tzinfo=UTC))
    assert len(store.changes) == 1 and len(store.experiments) == 1
    assert (KEY, "in_progress") in store.card_status


def test_a_change_log_failure_keeps_the_done_and_the_next_press_writes_it(
    world: tuple[Tables, Store],
) -> None:
    tables, store = world
    _assign()
    store.fail_change = True
    out = _done()
    assert out["status"] == "done" and "press Done again" in out["warnings"][0]
    assert "Quilts page" in out["warnings"][0]
    assert tables.rows[KEY]["change_log_id"] is None  # the claim was given back
    store.fail_change = False
    again = _done(NEXT_MONTH)
    assert again["warnings"] == [] and len(store.changes) == 1
    assert store.changes[0]["entry_date"] == "2026-11-30"  # the first Done day, not 2 Dec


def test_a_line_written_but_not_linked_is_never_written_twice(world: tuple[Tables, Store]) -> None:
    tables, store = world
    _assign()
    tables.fail_finish.append("change_log_id")
    assert _done()["warnings"] == []  # the line is written; only its link was lost
    assert str(tables.rows[KEY]["change_log_id"]).startswith(tasks.CLAIM_PREFIX)
    _done(LATE_EVENING + timedelta(minutes=1))  # the claim is still fresh: left alone
    assert str(tables.rows[KEY]["change_log_id"]).startswith(tasks.CLAIM_PREFIX)
    _done(LATE_EVENING + timedelta(minutes=tasks.CLAIM_STALE_MINUTES + 1))
    assert len(store.changes) == 1 and tables.rows[KEY]["change_log_id"] == "chg-1"


def test_a_claim_left_by_a_stopped_request_is_taken_over_once_stale(
    world: tuple[Tables, Store],
) -> None:
    tables, store = world
    _assign()
    _done()
    stuck = tasks.claim_token(LATE_EVENING)
    tables.rows[KEY].update(change_log_id=stuck)  # as if the request stopped after claiming
    store.changes.clear()
    _done(LATE_EVENING + timedelta(minutes=tasks.CLAIM_STALE_MINUTES - 1))
    assert tables.rows[KEY]["change_log_id"] == stuck and store.changes == []
    _done(LATE_EVENING + timedelta(minutes=tasks.CLAIM_STALE_MINUTES + 1))
    assert tables.rows[KEY]["change_log_id"] == "chg-1" and len(store.changes) == 1
    assert store.changes[0]["entry_date"] == "2026-11-30"


def test_a_check_being_started_by_another_press_is_not_started_again(
    world: tuple[Tables, Store],
) -> None:
    tables, store = world
    _assign()
    tables.mark_done("CPC", KEY, "2026-11-30", "ravi")  # the other device's press got there first
    tables.rows[KEY]["experiment_id"] = tasks.claim_token(LATE_EVENING)
    out = _done(LATE_EVENING + timedelta(seconds=1))
    assert store.experiments == []
    assert out["warnings"] == [
        "'Quilts page converts below the store' is Done; its before/after check is being saved by"
        " another press: look again in a few minutes."
    ]


def test_a_check_that_cannot_start_is_a_warning_not_a_failure(
    world: tuple[Tables, Store], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, store = world
    _assign()

    def refuse(row: dict[str, Any]) -> dict[str, Any]:
        raise SupabaseError("error", "Supabase error 500")

    monkeypatch.setattr(service.data, "add_experiment", refuse)
    out = _done()
    assert out["status"] == "done" and len(store.changes) == 1
    assert "before/after check did not start" in out["warnings"][0]
    assert world[0].rows[KEY]["experiment_id"] is None  # given back for the next press
    monkeypatch.setattr(service.data, "add_experiment", store.add_experiment)
    assert _done(NEXT_MONTH)["warnings"] == []
    (exp,) = store.experiments
    assert exp["start_date"] == "2026-11-30"  # from the first Done day


def test_a_check_already_following_the_card_is_linked_not_started_again(
    world: tuple[Tables, Store],
) -> None:
    tables, store = world
    _assign()
    store.experiments.append({"id": "exp-old", "rec_key": KEY})  # the card was marked Done before
    assert _done()["warnings"] == []
    assert tables.rows[KEY]["experiment_id"] == "exp-old" and len(store.experiments) == 1


TAP_KEY = "tap_check:freshworks_chat"
TAP_CARD = {**CARD, "key": TAP_KEY, "title": "Phone taps: Freshworks chat"}


def test_done_on_a_tap_speed_card_starts_no_check_and_never_asks_to_press_again(
    world: tuple[Tables, Store], monkeypatch: pytest.MonkeyPatch
) -> None:
    tables, store = world
    monkeypatch.setattr(service, "_card", lambda b, k: TAP_CARD if k == TAP_KEY else None)
    monkeypatch.setattr(service, "_kept_card", lambda b, k: TAP_CARD if k == TAP_KEY else None)
    service.assign_task("cpc", {"key": TAP_KEY, "role": "developer"}, "manager")
    out = service.set_task_status("cpc", TAP_KEY, {"status": "done"}, "asha", LATE_EVENING)
    assert out["warnings"] == []  # judged on Site health's tap trend: nothing to press again
    assert store.experiments == [] and tables.rows[TAP_KEY]["experiment_id"] is None
    assert len(store.changes) == 1  # the Change log line is still written


def test_marking_a_tap_speed_card_done_on_the_plan_starts_no_conversion_check(
    world: tuple[Tables, Store], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, store = world
    out = service._track_done("CPC", LATE_EVENING.date(), TAP_KEY, {"metric": "x"}, "asha")
    assert out == {"state": "tap_trend"} and store.experiments == []


def test_done_never_builds_the_action_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    def too_slow(brand: str) -> dict[str, Any]:
        raise AssertionError("the plan was built inside a Done press")

    service.data.forget_reads()
    monkeypatch.setattr(service, "_build_recommendations", too_slow)
    assert service._kept_card("cpc", KEY) is None
    kept = {"recommendations": [CARD]}
    assert service.data.recent(("recommendations", "CPC"), lambda: kept) is kept  # nothing kept
    assert service._kept_card("cpc", KEY) == CARD
    service.data.forget_reads()


def test_a_status_for_a_card_without_a_task_is_refused(world: tuple[Tables, Store]) -> None:
    with pytest.raises(service.InputError, match="assign the card first"):
        _done()
    with pytest.raises(service.InputError, match="To do, Doing, Done"):
        service.set_task_status("cpc", KEY, {"status": "finished"}, "asha")


# ------------------------------------------------------------------------------------ board
def test_the_board_on_all_shows_both_brands_late_in_their_own_zone(
    world: tuple[Tables, Store],
) -> None:
    _assign(due_date="2020-01-01")
    board = service.team_board("all")
    assert {t["brand"] for t in board["tasks"]} == {"ridhi", "cpc"}  # the stand-in shares rows
    assert all(t["overdue"] for t in board["tasks"])
    assert board["available"] and [r["key"] for r in board["roles"]][0] == "developer"
    assert set(board["today"]) == {"ridhi", "cpc"}


def test_cards_carry_their_task_without_changing_the_kept_answer(
    world: tuple[Tables, Store],
) -> None:
    _assign(person="Asha")
    base = {"recommendations": [{"key": KEY}, {"key": "other"}]}
    got = service._with_tasks("cpc", base, LATE_EVENING.date())
    assert got["recommendations"][0]["task"]["person"] == "Asha"
    assert got["recommendations"][1]["task"] is None and got["tasks_available"]
    assert got["people"] == []
    assert "task" not in base["recommendations"][0]  # the shared kept answer is untouched


def test_missing_tables_leave_the_action_plan_as_it_was(
    world: tuple[Tables, Store], monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(store: str, since: str) -> list[dict[str, Any]]:
        raise SupabaseError("schema_missing", "no table")

    monkeypatch.setattr(task_data, "tasks", missing)
    got = service._with_tasks("cpc", {"recommendations": [{"key": KEY}]}, LATE_EVENING.date())
    assert not got["tasks_available"] and "team_tasks.sql" in got["tasks_error"]
    assert got["recommendations"][0]["task"] is None


def test_the_team_list_is_saved_and_checked(world: tuple[Tables, Store]) -> None:
    got = service.set_team("ridhi", {"people": [{"name": "Asha", "roles": ["developer"]}]}, "m")
    assert got["people"] == [{"name": "Asha", "roles": ["developer"], "active": True}]
    with pytest.raises(service.InputError, match="twice"):
        service.set_team("ridhi", {"people": [{"name": "a"}, {"name": "A"}]}, "m")


# ------------------------------------------------------------------------------------ switch
def test_with_the_switch_off_nothing_is_offered(
    world: tuple[Tables, Store], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CRO_TEAM_TASKS")
    for call in (
        lambda: service.team_board("cpc"),
        lambda: _assign(),
        lambda: _done(),
        lambda: service.set_team("cpc", {"people": []}, "m"),
    ):
        with pytest.raises(service.InputError, match="switched off"):
            call()
    monkeypatch.setattr(
        service.data, "recent", lambda key, load, seconds=0: {"recommendations": []}
    )
    assert "tasks_available" not in service.recommendation_list("cpc")


# ------------------------------------------------------------------------------------ requests
@pytest.fixture
def fake_db() -> Iterator[FakeDb]:
    task_data.forget()
    yield FakeDb()
    task_data.forget()


def test_done_is_one_step_that_only_changes_a_task_not_yet_done(fake_db: FakeDb) -> None:
    fake_db.changed = {"team_task": [{"source_key": KEY, "status": "done"}]}
    row, flipped = task_data.mark_done("RBP", KEY, "2026-11-30", "asha", fake_db.client())
    assert flipped and row is not None
    ((params, body),) = fake_db.sent("PATCH", "team_task")
    assert ("status", "neq.done") in params and ("source_key", f"eq.{KEY}") in params
    assert ("store_id", f"eq.{STORE_ID}") in params and ("module", "eq.cro") in params
    assert body["status"] == "done" and body["done_on"] == "2026-11-30"
    assert len(fake_db.sent("POST", "team_task_history")) == 1


def test_a_task_already_done_is_read_not_changed(fake_db: FakeDb) -> None:
    fake_db.tables["team_task"] = [{"source_key": KEY, "status": "done"}]
    row, flipped = task_data.mark_done("RBP", KEY, "2026-11-30", "asha", fake_db.client())
    assert not flipped and row == {"source_key": KEY, "status": "done"}
    assert fake_db.sent("POST", "team_task_history") == []


def test_a_side_step_is_claimed_while_empty_or_stale_in_one_step(fake_db: FakeDb) -> None:
    claimed = task_data.claim("RBP", KEY, "change_log_id", LATE_EVENING, fake_db.client())
    assert claimed is None  # nothing matched either way
    (fresh, _), (stale, body) = fake_db.sent("PATCH", "team_task")
    assert ("change_log_id", "is.null") in fresh and ("status", "eq.done") in fresh
    assert ("change_log_id", "gte.writing:") in stale and ("status", "eq.done") in stale
    assert ("change_log_id", "lt.writing:2026-12-01T06:25:00") in stale  # 5 minutes before
    assert body == {"change_log_id": "writing:2026-12-01T06:30:00"}


def test_a_side_step_is_saved_only_over_its_own_claim(fake_db: FakeDb) -> None:
    task_data.finish("RBP", KEY, "experiment_id", "writing:x", "exp-9", fake_db.client())
    ((params, body),) = fake_db.sent("PATCH", "team_task")
    assert ("experiment_id", "eq.writing:x") in params and body == {"experiment_id": "exp-9"}


def test_only_real_ids_count_as_finished() -> None:
    assert tasks.is_finished("chg-1") and tasks.is_finished("42")
    assert not tasks.is_finished(None) and not tasks.is_finished("")
    assert not tasks.is_finished(tasks.claim_token(LATE_EVENING))
    # ids sort before every claim, so a claim range never catches one
    assert "ffffffff-ffff" < tasks.CLAIM_PREFIX and "99999" < tasks.CLAIM_PREFIX


def test_assigning_an_assigned_card_changes_only_who_and_when(fake_db: FakeDb) -> None:
    fake_db.refuse = {"team_task": (409, "23505")}
    fake_db.changed = {"team_task": [{"source_key": KEY, "status": "todo", "role": "pricing"}]}
    fields = {"role": "pricing", "person": "Ravi", "due_date": "2026-12-31"}
    row, created = task_data.assign(
        "RBP", KEY, {"title": "t", "evidence": "e"}, fields, "m", fake_db.client()
    )
    assert not created and row["role"] == "pricing"
    ((_, body),) = fake_db.sent("PATCH", "team_task")
    assert "evidence" not in body and "title" not in body and body["person"] == "Ravi"


def test_the_board_reads_open_tasks_and_recent_done_ones(fake_db: FakeDb) -> None:
    task_data.tasks("RBP", "2026-11-10", fake_db.client())
    ((params, _),) = [(p, b) for m, t, p, b in fake_db.calls if t == "team_task"]
    assert ("or", "(status.neq.done,done_on.gte.2026-11-10)") in params


def test_tasks_are_kept_only_in_the_new_database() -> None:
    from flowmerce.modules.shipping.config import ShippingConfig
    from flowmerce.modules.shipping.supabase import SupabaseClient

    old = SupabaseClient(ShippingConfig("https://x", "k", "cro", 5, 0))
    with pytest.raises(SupabaseError) as e:
        task_data.task("RBP", KEY, old)
    assert e.value.state == "schema_missing"


def test_every_card_status_a_task_sets_is_one_the_card_knows() -> None:
    from flowmerce.modules.cro import recommendations

    assert set(tasks.CARD_STATUS.values()) <= set(recommendations.STATUSES)


# ------------------------------------------------------------------------------------ routes
@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    from flowmerce.modules.cro.config import set_cro_client
    from flowmerce.modules.seo.app import create_app
    from flowmerce.modules.shipping.config import ShippingConfig
    from flowmerce.modules.shipping.supabase import SupabaseClient

    monkeypatch.setattr(service, "store_timezone", lambda _s: PHOENIX)
    set_cro_client(SupabaseClient(ShippingConfig("", "", "cro", 5, 0)))  # the old database
    task_data.forget()
    yield create_app()
    set_cro_client(None)
    task_data.forget()


WRITE = {"X-Requested-With": "blog-ops"}


def test_the_routes_say_when_the_switch_is_off(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.fixtures.seo import local_client

    monkeypatch.delenv("CRO_TEAM_TASKS", raising=False)
    c = local_client(app)
    r = c.get("/api/cro/tasks?brand=all")
    assert r.status_code == 400 and "switched off" in r.json()["error"]
    r = c.post(
        "/api/cro/tasks/status?brand=cpc", json={"key": KEY, "status": "done"}, headers=WRITE
    )
    assert r.status_code == 400 and "switched off" in r.json()["error"]


def test_without_the_tables_the_board_explains_what_to_run(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.fixtures.seo import local_client

    monkeypatch.setenv("CRO_TEAM_TASKS", "on")
    r = local_client(app).get("/api/cro/tasks?brand=all")
    assert r.status_code == 200
    body = r.json()
    assert not body["available"] and "team_tasks.sql" in body["error"] and body["tasks"] == []


def test_a_status_without_a_card_key_is_refused(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.fixtures.seo import local_client

    monkeypatch.setenv("CRO_TEAM_TASKS", "on")
    r = local_client(app).post(
        "/api/cro/tasks/status?brand=cpc", json={"status": "done"}, headers=WRITE
    )
    assert r.status_code == 400 and "card's key" in r.json()["error"]

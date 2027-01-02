"""Instagram pages and saves (modules/instagram/service.py and data.py) against an in-memory
PostgREST: putting a post in the calendar, the same click saved twice, moving a post, marking and
dating steps, sending back, two people saving at once, the lists' starting values, warnings by
brand and the switch. No network: the database is an httpx.MockTransport."""

from __future__ import annotations

import json
import logging
import operator
import threading
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from flowmerce.modules.instagram import api, checks, data, service, workflow
from flowmerce.modules.instagram.config import new_look_on, set_instagram_client
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.config import ShippingConfig
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

CFG = ShippingConfig("https://example.supabase.co", "service-key", "flowmerce", 5, 0)
WORKSPACE = "d4073f80-2226-42a5-986b-189ff6bcebb5"
RIDHI = {
    "id": "5e58aef9-939c-4148-a1b5-2b5947cafe3c",
    "workspace_id": WORKSPACE,
    "code": "RBP",
    "timezone": "America/New_York",
}
CPC = {
    "id": "6f69bf0a-a4ad-4259-b2c6-3c6a58dbf04d",
    "workspace_id": WORKSPACE,
    "code": "CPC",
    "timezone": "America/Phoenix",
}
# Thursday 17 Dec 2026, 10:00 in India.
NOW = datetime(2026, 12, 17, 4, 30, tzinfo=UTC)
ALICE, BEN = "alice@example.com", "ben@example.com"
PERSON = "11111111-1111-4111-8111-111111111111"  # a Settings → Team id


class FakeDb:
    """PostgREST in schema `flowmerce`, kept in memory: eq./lt./lte./gte./in. filters on the columns
    in FILTERED (the post's own filters are left to the code under test); posts carry their steps,
    steps carry their post; inserts refuse a duplicate id (409); upserts merge on their keys; a
    PATCH applies only where every filter matches. `missing` tables answer as not set up
    (PGRST205); a table in `failing` refuses every write (500). `calls` lists (method, table)."""

    KEYS = {
        "ig_post_step": ("post_id", "step"),
        "ig_list_item": ("workspace_id", "kind", "key"),
        "ig_setting": ("workspace_id", "key"),
    }
    DEFAULTS: dict[str, dict[str, Any]] = {
        "ig_post_step": {"due_by_hand": False, "state": "todo"},
        "ig_setting": {"version": 0},
    }
    FILTERED = (
        "id", "code", "post_id", "version", "step", "key", "owner_id", "due_on", "state",
        "archived",
    )
    OPS = {
        "eq": operator.eq,
        "lt": operator.lt,
        "lte": operator.le,
        "gte": operator.ge,
        "in": lambda have, wanted: have in wanted.strip("()").split(","),
    }

    def __init__(self, missing: tuple[str, ...] = ()) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {"store": [RIDHI, CPC]}
        self.missing = missing
        self.failing: tuple[str, ...] = ()
        self.calls: list[tuple[str, str]] = []
        self.select = ""
        self.one_at_a_time = threading.RLock()  # pages read side by side; `select` is one read's

    def __call__(self, request: httpx.Request) -> httpx.Response:
        with self.one_at_a_time:
            return self._answer(request)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        self.calls.append((request.method, table))
        if table in self.missing:
            return httpx.Response(404, json={"code": "PGRST205", "message": "no table"})
        if table in self.failing and request.method != "GET":
            return httpx.Response(500, json={"code": "XX000", "message": "write failed"})
        params = list(request.url.params.multi_items())
        body = json.loads(request.content) if request.content else None
        rows = self.tables.setdefault(table, [])
        if request.method == "GET":
            self.select = dict(params).get("select", "")  # what this read asked to embed
            found = [self._shaped(table, r) for r in rows if self._matches(r, params)]
            return httpx.Response(
                200,
                json=self._page(found, params, request),
                headers={"content-range": f"*/{len(found)}"},
            )
        if request.method == "POST" and table in self.KEYS:
            for new in body if isinstance(body, list) else [body]:
                self._merge(table, new)
            return httpx.Response(201)
        if request.method == "POST":
            if any(r.get("id") == body.get("id") for r in rows if body.get("id")):
                return httpx.Response(409, json={"code": "23505", "message": "duplicate"})
            rows.append({"version": 1, "archived": False, **body})
            return httpx.Response(201)
        changed = [r for r in rows if self._matches(r, params)]
        for r in changed:
            r.update(body)
        return httpx.Response(200, json=[self._shaped(table, r) for r in changed])

    def _merge(self, table: str, new: dict[str, Any]) -> None:
        keys = self.KEYS[table]
        rows = self.tables.setdefault(table, [])
        hit = next((r for r in rows if all(r.get(k) == new.get(k) for k in keys)), None)
        if hit is None:
            rows.append({**self.DEFAULTS.get(table, {}), **new})
        else:
            hit.update(new)

    @staticmethod
    def _page(
        rows: list[dict[str, Any]], params: list[tuple[str, str]], request: httpx.Request
    ) -> list[dict[str, Any]]:
        """The rows in the asked order (one column, .asc or .desc) and the asked Range."""
        order = dict(params).get("order", "")
        column, _, way = order.partition(".")
        if column:
            rows = sorted(rows, key=lambda r: str(r.get(column)), reverse=way == "desc")
        first, _, last = request.headers.get("Range", "0-999").partition("-")
        return rows[int(first) : int(last) + 1]

    def _matches(self, row: dict[str, Any], params: list[tuple[str, str]]) -> bool:
        for key, value in params:
            op, _, wanted = value.partition(".")
            if key in self.FILTERED and op in self.OPS:
                if not self.OPS[op](_as_text(row.get(key)), wanted):
                    return False
        return True

    def _shaped(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        if table == "ig_post":
            return {**row, "steps": self._steps_of(row["id"])}
        if table == "ig_post_step":
            post = dict(next(p for p in self.tables["ig_post"] if p["id"] == row["post_id"]))
            if "steps:ig_post_step(" in self.select:  # the step's post, with its own steps
                post["steps"] = self._steps_of(post["id"])
            return {**row, "post": post}
        return dict(row)

    def _steps_of(self, post_id: str) -> list[dict[str, Any]]:
        return [dict(s) for s in self.tables.get("ig_post_step", []) if s["post_id"] == post_id]

    def post_row(self, post_id: str) -> dict[str, Any]:
        return next(p for p in self.tables["ig_post"] if p["id"] == post_id)

    def steps(self, post_id: str) -> dict[str, dict[str, Any]]:
        return {s["step"]: s for s in self.tables["ig_post_step"] if s["post_id"] == post_id}


def _as_text(value: Any) -> str:
    """A stored value as PostgREST writes it in a filter: true/false for a flag."""
    return str(value).lower() if isinstance(value, bool) else str(value)


@pytest.fixture
def db() -> Iterator[FakeDb]:
    fake = FakeDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


@pytest.fixture(autouse=True)
def _no_claims_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(checks, "confirmed_for", lambda brand: frozenset())


def new_post(**changes: Any) -> dict[str, Any]:
    """What the page sends for a Ridhi Reel on Thursday 14 Jan 2027 at 10:00 New York time."""
    return {
        "id": str(uuid.uuid4()),
        "brand": "ridhi",
        "title": "Quilt flipped, side A then side B",
        "format": "reel",
        "purpose": "product",
        "publish_day": "2027-01-14",
        "publish_time": "10:00",
        **changes,
    }


def put_in_calendar(**changes: Any) -> dict[str, Any]:
    return service.create_post(new_post(**changes), ALICE, NOW)["post"]


# ------------------------------------------------------------------ putting a post in the calendar
def test_a_new_post_gets_six_steps_counted_back_from_its_date(db: FakeDb) -> None:
    post = put_in_calendar()

    due = {s["step"]: s["due_on"] for s in post["steps"]}
    assert due == {
        "idea": "2026-12-31",
        "script": "2027-01-04",
        "shoot": "2027-01-07",
        "editing": "2027-01-09",
        "verification": "2027-01-12",
        "post": "2027-01-14",
    }
    assert post["version"] == 1


def test_a_new_york_evening_post_is_stored_on_the_new_york_date(db: FakeDb) -> None:
    post = put_in_calendar(publish_day="2026-12-24", publish_time="21:00")

    stored = db.post_row(post["id"])
    assert stored["publish_day"] == "2026-12-24"
    assert stored["publish_at"] == "2026-12-25T02:00:00+00:00"


def test_the_same_click_saved_twice_makes_one_post_and_keeps_work_done_between(
    db: FakeDb,
) -> None:
    body = new_post()
    service.create_post(body, ALICE, NOW)
    db.steps(body["id"])["idea"]["state"] = "done"

    service.create_post(body, ALICE, NOW)

    assert len(db.tables["ig_post"]) == 1
    assert len(db.tables["ig_post_step"]) == 6
    assert db.steps(body["id"])["idea"]["state"] == "done"


def test_a_post_saved_before_its_steps_gets_them_on_the_second_click(db: FakeDb) -> None:
    body = new_post()
    db.tables["ig_post"] = [
        {
            "id": body["id"],
            "store_id": RIDHI["id"],
            "version": 1,
            "format": "reel",
            "publish_day": "2027-01-14",
            "publish_at": "2027-01-14T15:00:00+00:00",
            "title": "x",
            "archived": False,
        }
    ]

    service.create_post(body, ALICE, NOW)

    assert len(db.steps(body["id"])) == 6


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"title": ""}, "title"),
        ({"purpose": "sales"}, "purpose"),
        ({"format": "tiktok"}, "format"),
        ({"publish_time": "9am"}, "HH:MM"),
        ({"publish_day": "14/01/2027"}, "YYYY-MM-DD"),
        ({"brand": "all"}, "brand"),
        ({"id": "not-an-id"}, "reload"),
    ],
)
def test_a_post_that_cannot_be_used_is_refused_with_what_to_fix(
    db: FakeDb, change: dict[str, Any], message: str
) -> None:
    with pytest.raises(service.InputError, match=message):
        service.create_post(new_post(**change), ALICE, NOW)
    assert db.tables.get("ig_post", []) == []


# ------------------------------------------------------------------ changing a post
def test_moving_a_post_redates_open_steps_but_not_hand_set_or_done_ones(db: FakeDb) -> None:
    post = put_in_calendar()
    steps = db.steps(post["id"])
    steps["idea"]["state"] = "done"
    steps["script"].update(due_on="2027-01-02", due_by_hand=True)

    service.update_post(post["id"], {"publish_day": "2027-01-21", "version": 1}, ALICE, NOW)

    steps = db.steps(post["id"])
    assert steps["idea"]["due_on"] == "2026-12-31"
    assert steps["script"]["due_on"] == "2027-01-02"
    assert steps["shoot"]["due_on"] == "2027-01-14"
    assert steps["post"]["due_on"] == "2027-01-21"
    assert db.post_row(post["id"])["publish_at"] == "2027-01-21T15:00:00+00:00"  # time kept


def test_a_save_from_an_older_copy_is_refused_and_names_who_changed_it(db: FakeDb) -> None:
    post = put_in_calendar()
    service.update_post(post["id"], {"caption": "Ben's caption", "version": 1}, BEN, NOW)

    with pytest.raises(SupabaseError, match=f"changed by {BEN}") as refused:
        service.update_post(post["id"], {"caption": "Alice's", "version": 1}, ALICE, NOW)

    assert refused.value.state == "conflict"
    assert db.post_row(post["id"])["caption"] == "Ben's caption"


def test_a_text_over_its_limit_is_refused(db: FakeDb) -> None:
    post = put_in_calendar()

    with pytest.raises(service.InputError, match="at most 5,000"):
        service.update_post(post["id"], {"caption": "x" * 5001, "version": 1}, ALICE, NOW)


# ------------------------------------------------------------------ steps
def test_marking_a_step_done_dates_it_in_india_and_raises_the_posts_version(db: FakeDb) -> None:
    post = put_in_calendar()
    late_evening_utc = datetime(2026, 12, 17, 19, 0, tzinfo=UTC)  # 18 Dec, 00:30 in India

    out = service.save_step(
        post["id"], "idea", {"state": "done", "version": 1}, ALICE, late_evening_utc
    )

    assert db.steps(post["id"])["idea"]["done_on"] == "2026-12-18"
    assert out["post"]["version"] == 2


def test_a_step_saved_from_an_older_copy_is_refused(db: FakeDb) -> None:
    post = put_in_calendar()
    service.save_step(post["id"], "idea", {"state": "done", "version": 1}, BEN, NOW)

    with pytest.raises(SupabaseError, match="changed by"):
        service.save_step(post["id"], "script", {"state": "skipped", "version": 1}, ALICE, NOW)

    assert db.steps(post["id"])["script"]["state"] == "todo"


def test_a_date_set_by_hand_can_go_back_to_automatic(db: FakeDb) -> None:
    post = put_in_calendar()
    service.save_step(post["id"], "shoot", {"due_on": "2027-01-05", "version": 1}, ALICE, NOW)
    assert db.steps(post["id"])["shoot"]["due_by_hand"] is True

    service.save_step(post["id"], "shoot", {"due_auto": True, "version": 2}, ALICE, NOW)

    assert db.steps(post["id"])["shoot"]["due_on"] == "2027-01-07"
    assert db.steps(post["id"])["shoot"]["due_by_hand"] is False


def test_marking_the_post_step_done_records_when_it_went_out(db: FakeDb) -> None:
    post = put_in_calendar()

    service.save_step(post["id"], "post", {"state": "done", "version": 1}, ALICE, NOW)

    assert db.post_row(post["id"])["posted_at"] == NOW.isoformat()


def test_sending_back_reopens_the_script_and_keeps_the_note(db: FakeDb) -> None:
    post = put_in_calendar(publish_day="2026-12-20")  # Script was due 10 Dec
    for s in ("idea", "script", "shoot", "editing"):
        db.steps(post["id"])[s]["state"] = "done"

    service.send_back(
        post["id"], {"to": "script", "note": "Hook is too slow", "version": 1}, ALICE, NOW
    )

    steps = db.steps(post["id"])
    assert [steps[s]["state"] for s in ("idea", "script", "shoot", "editing")] == [
        "done",
        "todo",
        "todo",
        "todo",
    ]
    assert steps["script"]["due_on"] == "2026-12-18"  # India tomorrow, the old date had passed
    assert db.tables["ig_history"][-1]["note"] == "Hook is too slow"


# ------------------------------------------------------------------ pages
def test_today_shows_one_persons_steps_only(db: FakeDb) -> None:
    mine = put_in_calendar(publish_day="2026-12-20", owners={"script": PERSON})
    put_in_calendar(publish_day="2026-12-21")

    page = service.today_page("all", PERSON, NOW)

    steps = [i for g in page["groups"].values() for i in g]
    assert [(i["post_id"], i["step"]) for i in steps] == [(mine["id"], "script")]


def test_lists_fall_back_to_the_starting_values_while_the_table_is_missing(
    db: FakeDb,
) -> None:
    db.missing = ("ig_list_item", "ig_setting")

    page = service.lists_page(NOW)

    assert [p["key"] for p in page["lists"]["purpose"]][:4] == [
        "educational",
        "informational",
        "product",
        "conversion",
    ]
    assert page["days_off"] == [7]
    assert page["lead_times"]["reel"]["idea"] == 14


def test_saving_a_list_archives_the_items_left_out(db: FakeDb) -> None:
    purposes = [{"key": "educational", "label": "Teach"}, {"key": "promo", "label": "Promo"}]

    page = service.save_lists({"purpose": purposes, "lists_version": 0}, ALICE, NOW)

    assert [p["key"] for p in page["lists"]["purpose"]] == ["educational", "promo"]
    archived = {r["key"] for r in db.tables["ig_list_item"] if r["archived"]}
    assert "conversion" in archived


def test_a_list_key_with_capitals_or_spaces_is_refused(db: FakeDb) -> None:
    with pytest.raises(service.InputError, match="a-z"):
        service.save_lists({"pillar": [{"key": "Craft Work", "label": "Craft"}]}, ALICE, NOW)


def test_every_weekday_off_is_refused(db: FakeDb) -> None:
    with pytest.raises(service.InputError, match="working day"):
        service.save_lists({"days_off": [1, 2, 3, 4, 5, 6, 7]}, ALICE, NOW)


def test_a_posts_warnings_use_its_own_brands_confirmed_claims(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        checks,
        "confirmed_for",
        lambda brand: frozenset({"hand_quilted"} if brand == "ridhi" else ()),
    )
    ridhi = put_in_calendar(script="Each quilt is hand quilted.")
    cpc = put_in_calendar(brand="cpc", script="Each quilt is hand quilted.")

    assert service.post_page(ridhi["id"], NOW)["warnings"] == []
    assert [w["key"] for w in service.post_page(cpc["id"], NOW)["warnings"]] == [
        "claim:hand_quilted"
    ]


def test_a_month_in_the_wrong_shape_is_refused(db: FakeDb) -> None:
    with pytest.raises(service.InputError, match="YYYY-MM"):
        service.calendar_page("all", "December", NOW)


def test_the_calendar_counts_purposes_of_the_months_posts(db: FakeDb) -> None:
    put_in_calendar(publish_day="2027-01-05", purpose="educational")
    put_in_calendar(publish_day="2027-01-06", purpose="product")
    put_in_calendar(publish_day="2027-02-02", purpose="product")

    page = service.calendar_page("all", "2027-01", NOW)

    assert page["mix"] == {"educational": 1, "product": 1}


def test_the_calendar_counts_formats_of_the_months_posts_only(db: FakeDb) -> None:
    put_in_calendar(publish_day="2027-01-05", format="reel")
    put_in_calendar(publish_day="2027-01-06", format="story")
    put_in_calendar(publish_day="2027-02-02", format="reel")  # loaded for its steps, not in January

    page = service.calendar_page("all", "2027-01", NOW)

    assert page["counts"] == {"formats": {"reel": 1, "story": 1}, "feed": 1, "story_days": 1}


# ------------------------------------------------------------------ review fixes (17 Dec 2026)
def test_late_work_never_pushes_todays_steps_off_today(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "LATE_SHOWN", 2)
    for day in ("2026-12-20", "2026-12-22", "2026-12-23"):
        put_in_calendar(publish_day=day)  # their Idea and Script are long past due
    due_today = put_in_calendar(publish_day="2026-12-19")  # Verification due Thu 17 Dec

    page = service.today_page("all", "", NOW)

    assert [(i["post_id"], i["step"]) for i in page["groups"]["today"]] == [
        (due_today["id"], "verification")
    ]
    assert len(page["groups"]["late"]) == 2
    assert page["late_total"] > 2


def test_the_late_steps_shown_are_the_most_recent(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "LATE_SHOWN", 1)
    put_in_calendar(publish_day="2026-12-19")  # Editing was due Tue 15 Dec

    page = service.today_page("all", "", NOW)

    assert [(i["step"], i["due_on"]) for i in page["groups"]["late"]] == [("editing", "2026-12-15")]


def test_today_refuses_a_person_that_is_not_a_team_id(db: FakeDb) -> None:
    with pytest.raises(service.InputError, match="person"):
        service.today_page("all", "asha", NOW)


def test_today_and_work_rows_count_their_open_warnings(db: FakeDb) -> None:
    put_in_calendar(publish_day="2026-12-19", hashtags=" ".join(f"#t{i}" for i in range(7)))

    today = service.today_page("all", "", NOW)
    checks_due = service.work_page("all", "verification", 0, NOW)

    assert {i["warnings"] for g in today["groups"].values() for i in g} == {1}
    assert [i["warnings"] for i in checks_due["items"]] == [1]


def test_a_post_at_risk_offers_the_first_date_that_gives_its_steps_their_time(db: FakeDb) -> None:
    post = put_in_calendar(publish_day="2026-12-24")  # Reel: Idea was due 10 Dec

    page = service.post_page(post["id"], NOW)

    # Thu 17 Dec 2026 + 14 days for the Idea: 31 Dec puts it on today.
    assert page["post"]["at_risk"] is True
    assert page["post"]["move_to"] == "2026-12-31"


def test_a_post_on_time_offers_no_new_date(db: FakeDb) -> None:
    post = put_in_calendar()

    assert service.post_page(post["id"], NOW)["post"]["move_to"] is None


def test_a_save_reads_the_lists_and_the_team_once(db: FakeDb) -> None:
    post = put_in_calendar()
    db.calls.clear()

    service.update_post(post["id"], {"caption": "New", "version": 1}, ALICE, NOW)

    assert db.calls.count(("GET", "ig_list_item")) == 1
    assert db.calls.count(("GET", "ig_setting")) == 1


def test_a_post_sent_back_on_saturday_is_due_again_on_monday(db: FakeDb) -> None:
    post = put_in_calendar(publish_day="2026-12-28")
    db.steps(post["id"])["script"]["state"] = "done"
    saturday = datetime(2026, 12, 19, 4, 30, tzinfo=UTC)

    service.send_back(post["id"], {"to": "script", "note": "", "version": 1}, ALICE, saturday)

    assert db.steps(post["id"])["script"]["due_on"] == "2026-12-21"


# ------------------------- the new look's step dots (docs/plans/instagram-look.md, 21 Dec 2026)
def turn_on_new_look(monkeypatch: pytest.MonkeyPatch) -> None:
    """INSTAGRAM_NEW_LOOK on (it counts only with INSTAGRAM_CALENDAR on); conftest.py starts every
    test with it off."""
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_NEW_LOOK", "on")


def test_with_the_new_look_today_rows_carry_their_posts_six_steps_in_order(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on_new_look(monkeypatch)
    post = put_in_calendar(publish_day="2026-12-19")
    db.tables["ig_post_step"].reverse()  # the database gives no order

    rows = [i for g in service.today_page("all", "", NOW)["groups"].values() for i in g]

    assert rows, "the post has steps due this week"
    assert data.POST_STEP_DOTS == "steps:ig_post_step(step,state,due_on)"  # the due day: late dots
    for row in rows:
        assert [s["step"] for s in row["steps"]] == list(workflow.STEPS)
        assert all({"step", "state", "due_on"} <= set(s) for s in row["steps"])
    script = next(s for s in rows[0]["steps"] if s["step"] == "script")
    assert script["due_on"] == db.steps(post["id"])["script"]["due_on"]


def test_with_the_new_look_the_work_lists_carry_the_steps_too(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on_new_look(monkeypatch)
    put_in_calendar(publish_day="2026-12-19")

    page = service.work_page("all", "verification", 0, NOW)

    assert [len(i["steps"]) for i in page["items"]] == [6]


def test_without_the_new_look_rows_do_not_read_the_posts_steps(db: FakeDb) -> None:
    put_in_calendar(publish_day="2026-12-19")

    today = service.today_page("all", "", NOW)
    work = service.work_page("all", "verification", 0, NOW)

    rows = [i for g in today["groups"].values() for i in g] + work["items"]
    assert rows and not any("steps" in i for i in rows)


def test_with_the_new_look_a_post_missing_a_step_still_shows_the_other_five(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    turn_on_new_look(monkeypatch)
    post = put_in_calendar(publish_day="2026-12-19")
    db.tables["ig_post_step"] = [
        s for s in db.tables["ig_post_step"] if (s["post_id"], s["step"]) != (post["id"], "idea")
    ]

    rows = [i for g in service.today_page("all", "", NOW)["groups"].values() for i in g]

    assert rows and all([s["step"] for s in r["steps"]] == list(workflow.STEPS[1:]) for r in rows)
    assert f"post {post['id']} has 5 of its 6 steps" in caplog.text


def test_the_new_look_waits_for_the_instagram_module(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_NEW_LOOK", "on")
    monkeypatch.delenv("INSTAGRAM_CALENDAR", raising=False)
    assert not new_look_on()
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    assert new_look_on()


# --------------------------------- the calmer panel's two rules (plan phase C, 18 Dec 2026)
def turn_on_calmer_panel(monkeypatch: pytest.MonkeyPatch) -> None:
    """INSTAGRAM_STAGE_PANEL on (it counts only with INSTAGRAM_CALENDAR on); conftest.py starts
    every test with it off."""
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_STAGE_PANEL", "on")


def states(db: FakeDb, post: dict[str, Any]) -> dict[str, str]:
    return {step: row.get("state") or "todo" for step, row in db.steps(post["id"]).items()}


def test_with_the_calmer_panel_a_new_story_starts_with_script_skipped(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on_calmer_panel(monkeypatch)

    post = put_in_calendar(format="story")

    assert states(db, post) == {
        "idea": "todo",
        "script": "skipped",
        "shoot": "todo",
        "editing": "todo",
        "verification": "todo",
        "post": "todo",
    }
    assert db.steps(post["id"])["script"]["due_on"], "kept, so set back to To do it has a date"


@pytest.mark.parametrize("fmt", ["reel", "carousel", "image"])
def test_with_the_calmer_panel_other_formats_keep_all_six_steps(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch, fmt: str
) -> None:
    turn_on_calmer_panel(monkeypatch)

    post = put_in_calendar(format=fmt)

    assert set(states(db, post).values()) == {"todo"}


def test_without_the_calmer_panel_a_new_story_keeps_all_six_steps(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")  # the calmer panel stays off

    post = put_in_calendar(format="story")

    assert set(states(db, post).values()) == {"todo"}


def test_a_story_saved_twice_keeps_script_done_meanwhile(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on_calmer_panel(monkeypatch)
    body = new_post(format="story")
    post = service.create_post(body, ALICE, NOW)["post"]
    db.steps(post["id"])["script"]["state"] = "done"  # the team chose to script it after all

    service.create_post(body, ALICE, NOW)

    assert states(db, post)["script"] == "done"


def sent_to_verification(db: FakeDb) -> dict[str, Any]:
    post = put_in_calendar(publish_day="2026-12-28")
    for s in ("idea", "script", "shoot", "editing"):
        db.steps(post["id"])[s]["state"] = "done"
    return post


@pytest.mark.parametrize("note", ["", "   ", None])
def test_with_the_calmer_panel_send_back_without_a_note_is_refused_and_changes_nothing(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch, note: str | None
) -> None:
    turn_on_calmer_panel(monkeypatch)
    post = sent_to_verification(db)

    with pytest.raises(service.InputError, match=r"Quilt flipped.*what to change"):
        service.send_back(post["id"], {"to": "editing", "note": note, "version": 1}, ALICE, NOW)

    assert states(db, post)["editing"] == "done"
    assert db.post_row(post["id"])["version"] == 1


def test_with_the_calmer_panel_a_wrong_step_is_refused_for_the_step_not_the_note(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on_calmer_panel(monkeypatch)
    post = sent_to_verification(db)

    with pytest.raises(service.InputError) as refused:
        service.send_back(post["id"], {"to": "shoot", "note": "", "version": 1}, ALICE, NOW)

    assert "what to change" not in str(refused.value)


def test_with_the_calmer_panel_send_back_with_a_note_reopens_the_step(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on_calmer_panel(monkeypatch)
    post = sent_to_verification(db)

    service.send_back(post["id"], {"to": "editing", "note": "Cut 2 s", "version": 1}, ALICE, NOW)

    assert states(db, post)["editing"] == "todo"
    assert db.tables["ig_history"][-1]["note"] == "Cut 2 s"


def test_without_the_calmer_panel_send_back_without_a_note_still_works(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")  # the calmer panel stays off
    post = sent_to_verification(db)

    service.send_back(post["id"], {"to": "editing", "note": "", "version": 1}, ALICE, NOW)

    assert states(db, post)["editing"] == "todo"


# ------------------------------- the calendar sheets' boxes (owner, 18 Dec 2026; sheet-gaps plan)
def frame(text: str = "Friday's hosting edit is here.", **parts: str) -> dict[str, str]:
    return {"text": text, **parts}


def test_props_a_pinned_comment_and_story_frames_are_saved(db: FakeDb) -> None:
    post = put_in_calendar()
    frames = [
        frame(sticker="Poll: in / tell me more", asset="Wide: coordinated table"),
        frame("Hosting edit"),
    ]

    service.update_post(
        post["id"],
        {
            "props": "Linen samples",
            "pinned_comment": "Tablecloth or napkins first?",
            "story_frames": frames,
            "version": 1,
        },
        ALICE,
        NOW,
    )

    row = db.post_row(post["id"])
    assert (row["props"], row["pinned_comment"]) == (
        "Linen samples",
        "Tablecloth or napkins first?",
    )
    assert row["story_frames"] == [
        {
            "text": "Friday's hosting edit is here.",
            "sticker": "Poll: in / tell me more",
            "asset": "Wide: coordinated table",
        },
        {"text": "Hosting edit", "sticker": "", "asset": ""},
    ]


def test_editing_prompts_are_saved_up_to_their_limit(db: FakeDb) -> None:
    post = put_in_calendar()
    prompts = "SHOT 1: " + "x" * 9992

    service.update_post(post["id"], {"edit_prompts": prompts, "version": 1}, ALICE, NOW)

    assert db.post_row(post["id"])["edit_prompts"] == prompts


def test_a_whole_post_is_read_with_its_editing_prompts() -> None:
    assert "edit_prompts" in data.post_columns().split(",")


def test_a_frame_left_blank_is_dropped(db: FakeDb) -> None:
    post = put_in_calendar()

    service.update_post(
        post["id"],
        {"story_frames": [frame(), {"text": " ", "sticker": "", "asset": ""}], "version": 1},
        ALICE,
        NOW,
    )

    assert len(db.post_row(post["id"])["story_frames"]) == 1


def test_ten_frames_are_kept(db: FakeDb) -> None:
    post = put_in_calendar()

    service.update_post(post["id"], {"story_frames": [frame()] * 10, "version": 1}, ALICE, NOW)

    assert len(db.post_row(post["id"])["story_frames"]) == 10


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"story_frames": [frame()] * 11}, "at most 10"),
        ({"story_frames": "Frame one"}, "at most 10"),
        ({"story_frames": [frame(sticker="Poll")] + [{"sticker": "Quiz"}]}, "needs its words"),
        ({"story_frames": [frame("x" * 501)]}, "too long"),
        ({"props": "x" * 1001}, "props is too long"),
        ({"pinned_comment": "x" * 1001}, "pinned comment is too long"),
        ({"edit_prompts": "x" * 10001}, "edit prompts is too long"),
    ],
)
def test_frames_and_words_the_post_cannot_hold_are_refused_and_nothing_changes(
    db: FakeDb, change: dict[str, Any], says: str
) -> None:
    post = put_in_calendar()

    with pytest.raises(service.InputError, match=says):
        service.update_post(post["id"], {**change, "version": 1}, ALICE, NOW)

    assert db.post_row(post["id"])["version"] == 1


def test_a_step_that_cannot_be_stored_after_its_claim_says_so_and_names_the_post(
    db: FakeDb,
) -> None:
    post = put_in_calendar()
    db.failing = ("ig_post_step",)

    with pytest.raises(SupabaseError, match="Quilt flipped.*saved, but the idea step"):
        service.save_step(post["id"], "idea", {"state": "done", "version": 1}, ALICE, NOW)


def test_lists_saved_from_an_older_copy_are_refused_and_nothing_is_archived(db: FakeDb) -> None:
    mine = [{"key": "educational", "label": "Teach"}, {"key": "promo", "label": "Promo"}]
    service.save_lists({"purpose": mine, "lists_version": 0}, BEN, NOW)
    older = [{"key": "educational", "label": "Teach"}]

    with pytest.raises(SupabaseError, match=f"saved by {BEN}") as refused:
        service.save_lists({"purpose": older, "lists_version": 0}, ALICE, NOW)

    assert refused.value.state == "conflict"
    promo = next(r for r in db.tables["ig_list_item"] if r["key"] == "promo")
    assert promo["archived"] is False


def test_lists_saved_in_turn_each_raise_the_version(db: FakeDb) -> None:
    first = service.save_lists({"days_off": [7], "lists_version": 0}, ALICE, NOW)
    second = service.save_lists({"days_off": [6, 7], "lists_version": 1}, BEN, NOW)

    assert (first["lists_version"], second["lists_version"]) == (1, 2)
    assert second["days_off"] == [6, 7]


@pytest.mark.parametrize(
    "body",
    [
        {"purpose": ["educational"], "lists_version": 0},
        {"days_off": [7]},
    ],
)
def test_a_lists_save_in_the_wrong_shape_is_refused(db: FakeDb, body: dict[str, Any]) -> None:
    with pytest.raises(service.InputError):
        service.save_lists(body, ALICE, NOW)


def test_footage_links_given_as_plain_text_are_refused(db: FakeDb) -> None:
    post = put_in_calendar()

    with pytest.raises(service.InputError, match="label and url"):
        service.update_post(post["id"], {"assets": ["https://x.example"], "version": 1}, ALICE, NOW)


def test_footage_links_are_kept_with_the_post(db: FakeDb) -> None:
    post = put_in_calendar()
    links = [{"label": "Raw footage", "url": "https://drive.example/raw"}]

    page = service.update_post(post["id"], {"assets": links, "version": 1}, ALICE, NOW)

    assert page["post"]["assets"] == links


def test_unreadable_stored_days_off_fall_back_to_sunday_and_say_why(
    db: FakeDb, caplog: pytest.LogCaptureFixture
) -> None:
    db.tables["ig_setting"] = [
        {"workspace_id": WORKSPACE, "key": "days_off", "value": "weekends", "version": 0}
    ]

    with caplog.at_level(logging.WARNING):
        page = service.lists_page(NOW)

    assert page["days_off"] == [7]
    assert "days off" in caplog.text


def test_a_new_post_whose_steps_failed_says_to_press_put_in_calendar_again(db: FakeDb) -> None:
    db.failing = ("ig_post_step",)

    with pytest.raises(SupabaseError, match="Press the same button again"):
        put_in_calendar()


def test_a_step_saved_on_a_post_missing_its_steps_adds_them_first(db: FakeDb) -> None:
    db.failing = ("ig_post_step",)
    body = new_post()
    with pytest.raises(SupabaseError):
        service.create_post(body, ALICE, NOW)
    db.failing = ()

    service.save_step(body["id"], "idea", {"state": "done", "version": 1}, ALICE, NOW)

    steps = db.steps(body["id"])
    assert len(steps) == 6
    assert steps["idea"]["state"] == "done"
    assert steps["script"]["due_on"] == "2027-01-04"  # its automatic date


def test_a_lead_time_stored_as_a_bare_number_falls_back_and_says_why(
    db: FakeDb, caplog: pytest.LogCaptureFixture
) -> None:
    db.tables["ig_setting"] = [
        {"workspace_id": WORKSPACE, "key": "lead_times", "value": {"reel": 5}, "version": 0}
    ]

    with caplog.at_level(logging.WARNING):
        page = service.lists_page(NOW)

    assert page["lead_times"]["reel"]["idea"] == 14
    assert "lead times for reel" in caplog.text


# ------------------------------- Content and lists of 15 (docs/plans/instagram-content-board.md)
def idea(title: str) -> str:
    body = {"id": str(uuid.uuid4()), "brand": "ridhi", "title": title}
    made = service.create_idea(body, ALICE, NOW)
    return str(made["idea"]["id"])


def test_content_answers_each_column_exactly_as_its_own_page_does(db: FakeDb) -> None:
    put_in_calendar()
    idea("Napkin folds for a winter table")
    shelved = idea("Last year's gift guide")
    version = service.content_page("all", NOW)["ideas"]["ideas"][0]["version"]
    service.update_idea(shelved, {"archived": True, "version": version}, ALICE, NOW)

    board = service.content_page("all", NOW)

    assert board["ideas"] == service.ideas_page("all", False, 0, NOW)
    titles = [i["title"] for i in board["ideas"]["ideas"]]
    assert "Napkin folds for a winter table" in titles
    assert "Last year's gift guide" not in titles, "open ideas only"
    for kind in ("scripting", "shoot", "verification"):
        assert board[kind] == service.work_page("all", kind, 0, NOW), kind


def test_content_reads_the_lists_and_the_team_once_for_all_four_columns(db: FakeDb) -> None:
    put_in_calendar()
    db.calls.clear()

    service.content_page("all", NOW)

    assert db.calls.count(("GET", "ig_list_item")) == 1
    assert db.calls.count(("GET", "ig_setting")) == 1
    assert db.calls.count(("GET", "ig_idea")) == 1
    assert db.calls.count(("GET", "ig_post_step")) == 3, "one read per work column"


def test_lists_come_fifteen_to_a_page_and_say_so(db: FakeDb) -> None:
    for n in range(17):
        idea(f"Idea {n:02d}")

    first = service.ideas_page("all", False, 0, NOW)
    second = service.ideas_page("all", False, 1, NOW)

    assert (len(first["ideas"]), len(second["ideas"])) == (15, 2)
    assert first["total"] == 17 and first["page_size"] == 15
    assert not {i["id"] for i in first["ideas"]} & {i["id"] for i in second["ideas"]}


def test_a_work_list_comes_fifteen_to_a_page(db: FakeDb) -> None:
    for n in range(16):
        put_in_calendar(title=f"Post {n:02d}")

    page = service.work_page("all", "scripting", 0, NOW)

    assert len(page["items"]) == 15 and page["total"] == 16 and page["page_size"] == 15


def test_the_content_route_answers_not_found_while_its_switch_is_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setattr(api, "require_perm", lambda request, level: {"access": "full"})

    with pytest.raises(HttpError) as refused:
        api.content(None, "all")  # type: ignore[arg-type]

    assert refused.value.status == 404 and "INSTAGRAM_CONTENT_PAGE" in str(refused.value)


def test_the_content_route_answers_the_board_while_its_switch_is_on(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CONTENT_PAGE", "on")
    monkeypatch.setattr(api, "require_perm", lambda request, level: {"access": "view"})
    put_in_calendar()

    board = api.content(None, "ridhi")  # type: ignore[arg-type]

    assert set(board) == {"ideas", "scripting", "shoot", "verification"}
    assert board["scripting"]["total"] == 1


# ------------------------------------------------------------------ the switch
def test_every_route_answers_not_found_while_the_switch_is_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("INSTAGRAM_CALENDAR", raising=False)

    with pytest.raises(HttpError) as refused:
        api._call(lambda: "never")

    assert refused.value.status == 404


def test_a_missing_table_names_the_file_to_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")

    def missing() -> None:
        raise SupabaseError("schema_missing", "no table")

    with pytest.raises(HttpError, match="instagram_calendar.sql"):
        api._call(missing)

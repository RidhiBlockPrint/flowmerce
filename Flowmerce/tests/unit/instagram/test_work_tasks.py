"""Instagram > Work (owner, 29 Dec 2026; docs/plans/instagram-work-page.md): today's steps as tasks
in plain words, the props to collect before a shoot with their India stock, the removed posts, and
the switch. Against an in-memory database; today is Thursday 17 Dec 2026 in India."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import httpx
import pytest

from flowmerce.modules.instagram import (
    api,
    checks,
    data,
    props_stock,
    script_rules,
    service,
    work_tasks,
)
from flowmerce.modules.instagram.config import set_instagram_client, work_page_on
from flowmerce.modules.instagram.service import InputError
from flowmerce.modules.seo import section_access
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient

from .test_gift_results import web
from .test_script import answer
from .test_service import ALICE, CFG, CPC, NOW, RIDHI, FakeDb, put_in_calendar

TODAY = date(2026, 12, 17)
SUNDAY_OFF = [7]
CLOTH = {"id": "vine-cloth", "title": "Vine Cloth"}
NAPKINS = {"id": "rose-napkins", "title": "Rose Napkins"}
COUNTED = "2026-11-14T10:00:00+00:00"


class WorkDb(FakeDb):
    """FakeDb whose steps bring their post's props only when the read asks for them, as PostgREST
    does."""

    FILTERED = (*FakeDb.FILTERED, "store_id")

    def _shaped(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        shaped = super()._shaped(table, row)
        post = shaped["post"] if table == "ig_post_step" else shaped if table == "ig_post" else {}
        if "props" not in self.select:
            post.pop("props", None)
        if post and "written:ig_script(" in self.select:
            scripts = [s for s in self.tables.get("ig_script", []) if s["post_id"] == post["id"]]
            post["written"] = scripts[0] if scripts else None
        return shaped


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> Iterator[WorkDb]:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_WORK_PAGE", "on")
    monkeypatch.setattr(checks, "confirmed_for", lambda brand: frozenset())
    fake = WorkDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


def step(name: str, due: date, fmt: str = "reel", **over: Any) -> dict[str, Any]:
    return {
        "post_id": "p1",
        "step": name,
        "format": fmt,
        "due_on": due.isoformat(),
        "publish_day": "2026-12-24",
        "state": "todo",
        "flag": "",
        **over,
    }


def tasks_of(*steps: dict[str, Any], today: date = TODAY) -> dict[str, list[dict[str, Any]]]:
    return work_tasks.in_words({"any": [*steps]}, today, SUNDAY_OFF)


def props_task(*steps: dict[str, Any], today: date = TODAY) -> list[dict[str, Any]]:
    groups = tasks_of(*steps, today=today)
    return [t for rows in groups.values() for t in rows if t["kind"] == "props"]


def shoot_on(db: WorkDb, day: str, **post: Any) -> dict[str, Any]:
    """A post whose only open step is its shoot, on `day`."""
    made = put_in_calendar(**post)
    for name, row in db.steps(made["id"]).items():
        row |= {"due_on": day, "state": "todo"} if name == "shoot" else {"state": "done"}
    return made


def stock(
    left: int | None, found: int = 1, sizes: int = 1, as_of: str | None = COUNTED
) -> dict[str, Any]:
    return {"units_for_sale": left, "sizes_found": found, "sizes": sizes, "as_of": as_of}


def counted(
    store: dict[str, Any], product: dict[str, str], left: int, found: int, sizes: int
) -> dict[str, Any]:
    """One row of the stock view."""
    return {"store_id": store["id"], "handle": product["id"], **stock(left, found, sizes)}


def every_task() -> list[dict[str, Any]]:
    page = props_stock.with_props(service.today_page("all", "", NOW))
    return [t for g in page["groups"].values() for t in g]


# ------------------------------------------------------------------------------------- plain words
@pytest.mark.parametrize(
    ("name", "fmt", "words"),
    [
        ("idea", "reel", "Think it through and review the idea"),
        ("script", "reel", "Write the script"),
        ("script", "carousel", "Write the slides"),
        ("shoot", "reel", "Film the reel"),
        ("editing", "reel", "Edit the reel"),
        ("editing", "carousel", "Finish the pictures"),
        ("verification", "story", "Check it before it goes out"),
        ("post", "image", "Post it on Instagram"),
        ("editing", "a_format_the_team_added", "Edit it"),
    ],
)
def test_a_step_says_its_task_in_plain_words(name: str, fmt: str, words: str) -> None:
    assert tasks_of(step(name, TODAY, fmt))["today"][0]["task"] == words


def test_every_step_has_words_and_a_kind() -> None:
    assert set(work_tasks.TASKS) == set(service.workflow.STEPS)
    assert set(work_tasks.KINDS) == {*service.workflow.STEPS, "props"}


# ------------------------------------------------------------------------------- collect the props
def test_props_are_collected_on_the_working_day_before_the_shoot() -> None:
    monday = date(2026, 12, 21)

    task = props_task(step("shoot", monday))[0]

    assert task["due_on"] == "2026-12-19", "Saturday: Sunday is off"
    assert task["task"] == "Collect the props for the shoot on 21 Dec"


def test_a_shoot_after_a_day_off_asks_for_its_props_today_never_in_the_past() -> None:
    sunday, monday = date(2026, 12, 20), date(2026, 12, 21)

    groups = tasks_of(step("shoot", monday), today=sunday)

    assert [t["kind"] for t in groups["today"]] == ["props"]
    assert groups["late"] == []
    assert groups["today"][0]["flag"] == "soon", "flagged by its own day, not the shoot's"


@pytest.mark.parametrize("due", [TODAY, TODAY - timedelta(days=1)])
def test_a_shoot_due_today_or_late_has_no_props_task_and_lists_the_props_itself(due: date) -> None:
    assert props_task(step("shoot", due)) == []
    shoot = next(t for g in tasks_of(step("shoot", due)).values() for t in g)
    assert work_tasks.shows_props(shoot, TODAY)


def test_a_shoot_to_come_leaves_the_list_to_its_props_task() -> None:
    groups = tasks_of(step("shoot", TODAY + timedelta(days=1)))
    listed = {t["kind"]: work_tasks.shows_props(t, TODAY) for g in groups.values() for t in g}
    assert listed == {"props": True, "shoot": False}


def test_work_of_one_day_stands_in_the_order_it_is_done() -> None:
    tomorrow = TODAY + timedelta(days=1)
    groups = tasks_of(step("editing", TODAY), step("shoot", tomorrow), step("script", TODAY))
    assert [t["kind"] for t in groups["today"]] == ["script", "props", "editing"]


def test_kinds_are_counted_in_working_order_and_empty_ones_left_out() -> None:
    groups = tasks_of(step("post", TODAY), step("idea", TODAY), step("idea", TODAY))
    assert work_tasks.counts(groups) == [
        {"key": "idea", "label": "Ideas", "count": 2},
        {"key": "post", "label": "Posting", "count": 1},
    ]
    assert work_tasks.counts({"late": [], "today": [], "week": []}) == []


# ----------------------------------------------------------------------------------------- the page
def test_work_lists_the_props_with_their_india_stock_and_its_date(db: WorkDb) -> None:
    post = shoot_on(db, "2026-12-18", products=[CLOTH, NAPKINS], props="Two brass candle stands")
    db.tables["ig_prop_stock"] = [
        counted(RIDHI, CLOTH, 14, found=3, sizes=3),
        counted(CPC, NAPKINS, 9, found=1, sizes=1),
    ]

    task = next(t for t in every_task() if t["kind"] == "props")

    assert task["post_id"] == post["id"]
    assert task["props"] == {
        "words": "Two brass candle stands",
        "products": [
            {
                "title": "Vine Cloth",
                "stock": "14 in India, all sizes together (as of 14 Nov 2026)",
            },
            {"title": "Rose Napkins", "stock": "Not found in India stock"},  # the other store's
        ],
    }


def test_work_reads_the_stock_once_however_many_shoots(db: WorkDb) -> None:
    for _ in range(3):
        shoot_on(db, "2026-12-18", products=[CLOTH])
    db.calls.clear()

    every_task()

    assert db.calls.count(("GET", "ig_prop_stock")) == 1


def test_no_shoot_soon_reads_no_stock(db: WorkDb) -> None:
    shoot_on(db, "2027-01-20", products=[CLOTH])
    db.calls.clear()

    assert every_task() == []
    assert ("GET", "ig_prop_stock") not in db.calls


def test_the_props_show_without_stock_until_the_view_is_there(
    db: WorkDb, caplog: pytest.LogCaptureFixture
) -> None:
    db.missing = ("ig_prop_stock",)
    shoot_on(db, "2026-12-18", products=[CLOTH])

    task = next(t for t in every_task() if t["kind"] == "props")

    assert task["props"]["products"][0]["stock"] == "India stock is not connected yet"
    assert "instagram_prop_stock.sql" in caplog.text


@pytest.mark.parametrize(
    ("row", "words"),
    [
        (None, "Not found in India stock"),
        (stock(None, found=0, sizes=4), "Not found in India stock"),
        (stock(None, found=0, sizes=0), "Not found in India stock"),
        (stock(0), "None in India (as of 14 Nov 2026)"),
        (stock(-2), "None in India (as of 14 Nov 2026)"),
        (stock(14, found=3, sizes=3), "14 in India, all sizes together (as of 14 Nov 2026)"),
        (
            stock(0, found=1, sizes=4),
            "None in India for 1 of 4 sizes (as of 14 Nov 2026); "
            "the other sizes are not in the stock list",
        ),
        (
            stock(14, found=3, sizes=4),
            "14 in India for 3 of 4 sizes (as of 14 Nov 2026); "
            "the other sizes are not in the stock list",
        ),
        # Half past seven in the evening UTC is already the next day in India.
        (stock(1, as_of="2026-11-13T19:30:00+00:00"), "1 in India (as of 14 Nov 2026)"),
        (stock(3, as_of=None), "3 in India (date not known)"),
    ],
)
def test_stock_in_words_never_turns_not_found_into_none(row: Any, words: str) -> None:
    assert props_stock.in_words(row) == words


def test_a_size_without_a_quantity_is_not_found_and_never_breaks_the_page() -> None:
    assert props_stock.in_words(stock(None, found=1)) == "Not found in India stock"


def test_two_products_with_one_title_are_both_collected(db: WorkDb) -> None:
    twins = [{"id": "vine-60", "title": "Vine Cloth"}, {"id": "vine-90", "title": "Vine Cloth"}]
    post = {"id": "p1", "products": [*twins, twins[0]]}

    assert props_stock._products_of(post) == twins


def test_a_plans_product_without_an_id_is_listed_once_by_its_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cloth, unknown = {"id": "vine", "title": "Vine Cloth"}, {"id": "", "title": "P9"}
    rows = [{"products": [unknown, {"id": "", "title": "Vine Cloth"}]}, {"products": [unknown]}]
    monkeypatch.setattr(props_stock, "_plan_of", lambda post: {"rows": rows})

    assert props_stock._products_of({"products": [cloth]}) == [cloth, unknown]


def test_a_products_id_cannot_change_the_stock_read(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params["handle"])
        return httpx.Response(200, json=[])

    client = SupabaseClient(CFG, transport=httpx.MockTransport(answer))
    data.prop_stock([RIDHI["id"]], ['a),store_id.is.null"\\', *map(str, range(80))], client)

    assert asked[0].startswith('in.("a),store_id.is.null\\"\\\\","0",')
    assert len(asked) == 2 and asked[1] == 'in.("79")', "80 products a read"


def with_shot_plan(db: WorkDb, post_id: str) -> None:
    """Flowmerce's shot plan for the post, using the cloth; its words in the post's own boxes."""
    plan = script_rules.written_plan(answer(), "reel", {"P1": CLOTH})
    boxes = script_rules.fitting(script_rules.boxes(plan), service.TEXT_LIMITS)
    db.post_row(post_id).update(boxes)
    row = {"post_id": post_id, "state": "ready", "kind": "first", "plan": plan, "filled": boxes}
    db.tables.setdefault("ig_script", []).append(row)


@pytest.fixture
def scripts(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CONTENT_ENGINE", "CONTENT_PAGE", "STAGE_PANEL"):
        monkeypatch.setenv(f"INSTAGRAM_{name}", "on")


def titles(listed: dict[str, Any]) -> set[str]:
    return {p["title"] for p in listed["products"]}


def test_products_the_shot_plan_adds_are_collected_too(db: WorkDb, scripts: None) -> None:
    post = shoot_on(db, "2026-12-18", products=[NAPKINS])
    with_shot_plan(db, post["id"])

    on_work = next(t for t in every_task() if t["kind"] == "props")["props"]
    on_shoot_days = props_stock.day_page("all", "2026-12-18")["posts"][0]["props"]

    assert titles(on_work) == {"Rose Napkins", "Vine Cloth"}
    assert on_shoot_days == on_work
    assert len(on_work["products"]) == 2, "each product once"


def test_a_plan_the_team_wrote_over_adds_nothing(db: WorkDb, scripts: None) -> None:
    post = shoot_on(db, "2026-12-18", products=[NAPKINS])
    with_shot_plan(db, post["id"])
    db.post_row(post["id"]).update(shot_list="Our own shots", props="Our own props")

    listed = next(t for t in every_task() if t["kind"] == "props")["props"]

    assert titles(listed) == {"Rose Napkins"} and listed["words"] == "Our own props"


def test_a_shoot_days_props_are_one_list_a_post(db: WorkDb) -> None:
    ours = shoot_on(db, "2026-12-18", products=[CLOTH], props="Lemons")
    shoot_on(db, "2026-12-17", products=[NAPKINS])
    shoot_on(db, "2026-12-19", products=[NAPKINS])

    page = props_stock.day_page("all", "2026-12-18")

    assert [(p["post_id"], p["props"]["words"]) for p in page["posts"]] == [(ours["id"], "Lemons")]
    with pytest.raises(InputError):
        props_stock.day_page("all", "tomorrow")


# ---------------------------------------------------------------------------------- removed posts
def test_removed_posts_are_listed_last_removed_first_and_come_back(db: WorkDb) -> None:
    first, second, kept = (put_in_calendar(title=t) for t in ("First", "Second", "Kept"))
    for at, post in enumerate((first, second)):
        service.update_post(post["id"], {"archived": True, "version": 1}, ALICE, NOW)
        db.post_row(post["id"])["updated_at"] = f"2026-12-17T0{at}:00:00+00:00"

    page = service.removed_page("ridhi", 0)
    assert [p["title"] for p in page["posts"]] == ["Second", "First"] and page["total"] == 2
    assert service.removed_page("cpc", 0)["posts"] == []

    service.update_post(
        second["id"], {"archived": False, "version": page["posts"][0]["version"]}, ALICE, NOW
    )
    assert [p["title"] for p in service.removed_page("all", 0)["posts"]] == ["First"]
    assert not db.post_row(kept["id"])["archived"]


# ------------------------------------------------------------------------------------- the switch
def test_switched_off_today_is_as_before(db: WorkDb, monkeypatch: pytest.MonkeyPatch) -> None:
    shoot_on(db, "2026-12-18", products=[CLOTH])
    monkeypatch.setenv("INSTAGRAM_WORK_PAGE", "off")
    db.calls.clear()

    page = props_stock.with_props(service.today_page("all", "", NOW))

    rows = [t for g in page["groups"].values() for t in g]
    assert [t["step"] for t in rows] == ["shoot"]
    assert "kinds" not in page and not {"task", "kind", "props"} & set(rows[0])
    assert ("GET", "ig_prop_stock") not in db.calls


NEW_READS = ["/api/instagram/removed", "/api/instagram/props?day=2026-12-18"]


@pytest.mark.parametrize("address", NEW_READS)
def test_the_new_reads_answer_only_with_the_switch_and_access_to_instagram(
    db: WorkDb, monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    assert web(monkeypatch, "view").get(address).status_code == 200
    hidden = {"role": "member", "levels": {"instagram": "hidden"}}
    assert section_access.refusal(hidden, "GET", address.partition("?")[0])
    monkeypatch.setenv("INSTAGRAM_WORK_PAGE", "off")
    refused = web(monkeypatch).get(address)
    assert refused.status_code == 404 and "INSTAGRAM_WORK_PAGE" in refused.json()["error"]


@pytest.mark.parametrize("address", NEW_READS)
def test_the_new_reads_ask_who_is_there(
    db: WorkDb, monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    client = web(monkeypatch)

    def nobody(request: Any, perm: str) -> None:
        raise HttpError(403, f"no {perm}", "forbidden")

    monkeypatch.setattr(api, "require_perm", nobody)
    assert client.get(address).status_code == 403


def test_the_work_page_sends_the_props_with_its_tasks(
    db: WorkDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    shoot_on(db, "2026-12-18", props="Lemons")
    client = web(monkeypatch, "view")
    monkeypatch.setattr(api, "_now", lambda: NOW)
    page = client.get("/api/instagram/today").json()
    assert page["groups"]["today"][0]["props"]["words"] == "Lemons"


def test_work_waits_for_the_instagram_module(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_WORK_PAGE", "on")
    monkeypatch.delenv("INSTAGRAM_CALENDAR", raising=False)
    assert not work_page_on()
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    assert work_page_on()

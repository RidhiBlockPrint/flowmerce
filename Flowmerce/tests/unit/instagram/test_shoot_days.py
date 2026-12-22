"""Shoot days and the filming places (modules/instagram/shoot_days.py; owner, 22 Dec 2026: "Build
phase C"), against an in-memory database: whole days on a page, one list a day with the stores
apart, a post that cannot be filmed yet shown with its reason, what is offered together, and moving
posts to a day. Today is Thursday 17 Dec 2026 in India unless a test says otherwise."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest

from flowmerce.modules.instagram import (
    api,
    checks,
    data,
    script,
    script_rules,
    service,
    shoot_days,
    workflow,
)
from flowmerce.modules.instagram.config import set_instagram_client
from flowmerce.modules.instagram.service import InputError
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient

from .test_script import ScriptDb, answer
from .test_service import ALICE, BEN, CFG, NOW, WORKSPACE

TODAY = date(2026, 12, 17)
CLOTH = {"id": "vine", "title": "Vine Cloth"}
NAPKINS = {"id": "rose", "title": "Rose Napkins"}


class ShootDb(ScriptDb):
    """ScriptDb whose Shoot steps bring their post with its script, as the page asks for it."""

    def _shaped(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        shaped = super()._shaped(table, row)
        if table == "ig_post_step" and "written:ig_script(" in self.select:
            shaped["post"]["written"] = self.row_of("ig_script", row["post_id"])
        return shaped

    def _matches(self, row: dict[str, Any], params: list[tuple[str, str]]) -> bool:
        stores = dict(params).get("post.store_id")
        if stores and self.post_row(row["post_id"])["store_id"] not in stores:
            return False
        return super()._matches(row, params)

    def shoot(self, post_id: str) -> dict[str, Any]:
        (step,) = [s for s in self._steps_of(post_id) if s["step"] == "shoot"]
        return step


@pytest.fixture
def db() -> Iterator[ShootDb]:
    fake = ShootDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


@pytest.fixture(autouse=True)
def _switched_on(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CONTENT_ENGINE", "CALENDAR", "CONTENT_PAGE", "STAGE_PANEL"):
        monkeypatch.setenv(f"INSTAGRAM_{name}", "on")
    monkeypatch.setattr(checks, "confirmed_for", lambda brand: frozenset())


def to_film(db: ShootDb, day: date, script_due: date | None = None, **fields: Any) -> str:
    """A post to be filmed that day; its script is done unless `script_due` says when it is due."""
    post_id = str(uuid.uuid4())
    post = {
        "id": post_id, "brand": "ridhi", "title": "Lay the cloth", "format": "reel",
        "purpose": "product", "publish_day": "2027-03-10", "publish_time": "10:00", **fields,
    }  # fmt: skip
    service.create_post(post, ALICE, NOW)
    for step in db.tables["ig_post_step"]:
        if step["post_id"] == post_id and step["step"] == "shoot":
            step["due_on"] = day.isoformat()
        if step["post_id"] == post_id and step["step"] == "script":
            state = "todo" if script_due else "done"
            step.update(state=state, due_on=(script_due or day).isoformat())
    return post_id


def with_plan(
    db: ShootDb, post_id: str, state: str = "ready", good: bool = True, **answered: Any
) -> None:  # noqa: E501
    """Flowmerce's shot plan for the post, its words in the post's own boxes."""
    plan = script_rules.written_plan(answer(**answered), "reel", {"P1": CLOTH})
    boxes = script_rules.fitting(script_rules.boxes(plan), service.TEXT_LIMITS)
    db.post_row(post_id).update(boxes)
    db.tables.setdefault("ig_script", []).append(
        {
            "post_id": post_id, "workspace_id": WORKSPACE, "state": state, "kind": "first",
            "plan": plan, "filled": boxes, "started_at": NOW.isoformat(),
            "good_at": NOW.isoformat() if good else None,
        }
    )  # fmt: skip


def page(number: int = 0, brand: str = "all", now: datetime = NOW) -> dict[str, Any]:
    return shoot_days.page(brand, number, now)


def on_card(card: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for place in card["places"] for s in place["shoots"]]


def dec(day: int) -> date:
    return date(2026, 12, day)


# ------------------------------------------------------------------------------- the days shown
def test_late_shoots_stand_apart_and_days_come_soonest_first(db: ShootDb) -> None:
    to_film(db, dec(21), title="Later")
    to_film(db, dec(16), title="Late")
    to_film(db, dec(17), title="Today")
    shown = page()
    assert [s["title"] for s in shown["late"]] == ["Late"] and shown["late_total"] == 1
    assert [d["day"] for d in shown["days"]] == ["2026-12-17", "2026-12-21"]
    assert on_card(shown["days"][0])[0]["title"] == "Today" and shown["total"] == 2


def test_four_weeks_are_shown_and_not_a_day_more(db: ShootDb) -> None:
    to_film(db, TODAY + timedelta(days=27), title="Last day")
    to_film(db, TODAY + timedelta(days=28), title="Too far")
    shown = page()
    assert [s["title"] for d in shown["days"] for s in on_card(d)] == ["Last day"]
    assert shown["until"] == "2027-01-13"


def test_today_is_the_teams_day_not_londons(db: ShootDb) -> None:
    to_film(db, dec(17))
    after_midnight_in_india = datetime(2026, 12, 17, 18, 31, tzinfo=UTC)
    assert page(now=after_midnight_in_india)["late_total"] == 1


@pytest.mark.parametrize("state", ["done", "skipped"])
def test_a_shoot_that_is_done_or_skipped_leaves_the_page(db: ShootDb, state: str) -> None:
    post_id = to_film(db, dec(18))
    next(s for s in db.tables["ig_post_step"] if s["post_id"] == post_id and s["step"] == "shoot")[
        "state"
    ] = state
    shown = page()
    assert shown["days"] == [] and shown["total"] == 0 and shown["pages"] == 1


def test_only_the_chosen_store_is_shown(db: ShootDb) -> None:
    to_film(db, dec(18))
    to_film(db, dec(18), brand="cpc", title="Napkins")
    assert [s["title"] for s in on_card(page(brand="cpc")["days"][0])] == ["Napkins"]


# --------------------------------------------------------------------------- whole days on a page
def test_a_long_day_is_never_cut(db: ShootDb) -> None:
    for n in range(shoot_days.POSTS_A_PAGE + 3):
        to_film(db, dec(18), title=f"Post {n}")
    to_film(db, dec(19), title="Next day")
    first, second = page(0), page(1)
    assert len(on_card(first["days"][0])) == 18 and len(first["days"]) == 1
    assert [s["title"] for s in on_card(second["days"][0])] == ["Next day"]
    assert first["pages"] == second["pages"] == 2


def test_days_share_a_page_up_to_fifteen_posts(db: ShootDb) -> None:
    for day, posts in ((18, 10), (19, 5), (20, 1)):
        for _ in range(posts):
            to_film(db, dec(day))
    assert [len(d["places"][0]["shoots"]) for d in page(0)["days"]] == [10, 5]
    assert [d["day"] for d in page(1)["days"]] == ["2026-12-20"]


def test_the_late_shoots_and_offers_come_with_the_first_page_only(db: ShootDb) -> None:
    to_film(db, dec(10))
    for n in range(16):
        to_film(db, dec(18 + n % 2), place="kitchen")
    first, second = page(0), page(1)
    assert first["late"] and first["offers"]
    assert second["late"] == [] and second["offers"] == [] and second["late_total"] == 1


def test_a_page_past_the_last_shows_the_last(db: ShootDb) -> None:
    to_film(db, dec(18))
    assert page(9)["page"] == 0 and page(9)["days"]


# ------------------------------------------------------------------------------ places in the day
def test_a_day_goes_place_by_place_in_the_teams_order_without_a_place_last(db: ShootDb) -> None:
    for place in ("", "workshop", "kitchen", "dining_table", "kitchen"):
        to_film(db, dec(18), place=place)
    (card,) = page()["days"]
    order = [(p["place"], len(p["shoots"])) for p in card["places"]]
    assert order == [("dining_table", 1), ("kitchen", 2), ("workshop", 1), ("", 1)]


def test_a_place_the_team_took_off_its_list_still_shows(db: ShootDb) -> None:
    db.post_row(to_film(db, dec(18)))["place"] = "attic"
    to_film(db, dec(18), place="workshop")
    to_film(db, dec(18))
    assert [p["place"] for p in page()["days"][0]["places"]] == ["workshop", "attic", ""]


# ----------------------------------------------------------------------------- what to have ready
def test_the_days_list_keeps_the_stores_products_apart_and_says_each_thing_once(
    db: ShootDb,
) -> None:
    with_plan(db, to_film(db, dec(18)))
    to_film(db, dec(18), products=[CLOTH], props="plates")
    to_film(db, dec(18), brand="cpc", products=[NAPKINS], props="Candles")
    ready = page()["days"][0]["ready"]
    products = {s["brand"]: s["products"] for s in ready["stores"]}
    assert products == {"ridhi": ["Vine Cloth"], "cpc": ["Rose Napkins"]}
    assert ready["props"] == ["Plates", "Candles"]
    assert ready["people"] == ["One pair of hands"] and ready["times"] == ["Morning"]
    assert ready["stores"][0]["sizes"] == ["Your table's size"] and not ready["stores"][1]["sizes"]


def test_a_post_shows_its_shots_and_length(db: ShootDb) -> None:
    with_plan(db, to_film(db, dec(18)))
    to_film(db, dec(18), title="No plan")
    sizes = {s["title"]: s["shots"] for s in on_card(page()["days"][0])}
    assert sizes == {
        "Lay the cloth": {"name": "Shot", "count": 2, "seconds": 9},
        "No plan": None,
    }


def test_words_a_person_changed_count_over_the_old_shot_plan(db: ShootDb) -> None:
    post_id = to_film(db, dec(18), products=[NAPKINS])
    with_plan(db, post_id)
    db.post_row(post_id).update(script="We do it another way", props="A stool")
    (card,) = page()["days"]
    assert on_card(card)[0]["shots"] is None
    assert card["ready"]["props"] == ["A stool"]
    assert card["ready"]["stores"][0]["products"] == ["Rose Napkins"]


# -------------------------------------------------------------------------- not ready to be filmed
def why_not(db: ShootDb) -> str:
    return str(on_card(page()["days"][0])[0]["not_ready"])


def test_a_post_whose_script_is_not_done_is_shown_with_its_date(db: ShootDb) -> None:
    to_film(db, dec(18), script_due=dec(17))
    assert why_not(db) == "Its script is not done yet. It is due 17 Dec."


@pytest.mark.parametrize(
    ("state", "says"),
    [
        ("writing", "still writing"),
        ("ready", "press Good to shoot"),
        ("failed", "open the post to try again"),
    ],
)
def test_a_script_nobody_called_good_says_what_it_waits_for(
    db: ShootDb, state: str, says: str
) -> None:
    with_plan(db, to_film(db, dec(18), script_due=dec(17)), state=state, good=False)
    assert says in why_not(db)


def test_a_good_script_whose_step_was_opened_again_waits_for_the_step(db: ShootDb) -> None:
    with_plan(db, to_film(db, dec(18), script_due=dec(17)))
    assert "not done yet" in why_not(db)


def test_a_script_that_is_good_or_closed_by_the_team_is_ready(db: ShootDb) -> None:
    with_plan(db, to_film(db, dec(18)))
    with_plan(db, to_film(db, dec(18)), good=False)
    assert [s["not_ready"] for s in on_card(page()["days"][0])] == ["", ""]


# ------------------------------------------------------------------------ could be filmed together
def offered(db: ShootDb) -> list[tuple[str, str, int]]:
    return [(o["place"], o["day"], len(o["shoots"])) for o in page()["offers"]]


def test_posts_of_one_place_within_a_week_are_offered_the_earliest_day(db: ShootDb) -> None:
    to_film(db, dec(25), place="kitchen")
    to_film(db, dec(18), place="kitchen")
    to_film(db, dec(20), place="bedroom")
    assert offered(db) == [("kitchen", "2026-12-18", 2)]


@pytest.mark.parametrize(("second", "groups"), [(25, 1), (26, 0)])
def test_seven_days_apart_is_near_eight_is_not(db: ShootDb, second: int, groups: int) -> None:
    to_film(db, dec(18), place="kitchen")
    to_film(db, dec(second), place="kitchen")
    assert len(offered(db)) == groups


def test_a_late_shoot_is_never_offered_nor_its_past_day(db: ShootDb) -> None:
    to_film(db, dec(16), place="kitchen")
    to_film(db, dec(18), place="kitchen")
    assert offered(db) == []


def test_today_may_be_offered(db: ShootDb) -> None:
    to_film(db, dec(17), place="kitchen")
    to_film(db, dec(18), place="kitchen")
    assert offered(db) == [("kitchen", "2026-12-17", 2)]


@pytest.mark.parametrize(("script_due", "groups"), [(18, 1), (19, 0)])
def test_no_day_is_offered_before_an_unfinished_script_is_due(
    db: ShootDb, script_due: int, groups: int
) -> None:
    to_film(db, dec(18), place="kitchen")
    to_film(db, dec(20), place="kitchen", script_due=dec(script_due))
    assert len(offered(db)) == groups


def test_posts_already_on_one_day_or_without_a_place_are_not_offered(db: ShootDb) -> None:
    for _ in range(2):
        to_film(db, dec(18), place="kitchen")
    to_film(db, dec(18))
    to_film(db, dec(19))
    assert offered(db) == []


def test_a_post_is_offered_once_and_the_stores_may_share_a_day(db: ShootDb) -> None:
    for day, brand in ((18, "ridhi"), (24, "cpc"), (27, "ridhi"), (30, "cpc")):
        to_film(db, dec(day), place="kitchen", brand=brand)
    groups = page()["offers"]
    assert [(o["day"], len(o["shoots"])) for o in groups] == [("2026-12-18", 2), ("2026-12-27", 2)]
    assert {s["brand"] for s in groups[0]["shoots"]} == {"ridhi", "cpc"}


def test_the_soonest_offer_comes_first_whatever_its_place(db: ShootDb) -> None:
    for day, place in ((18, "kitchen"), (19, "kitchen"), (27, "kitchen"), (28, "kitchen")):
        to_film(db, dec(day), place=place)
    for day in (20, 21):
        to_film(db, dec(day), place="bedroom")
    assert [(place, day[-2:]) for place, day, _ in offered(db)] == [
        ("kitchen", "18"),
        ("bedroom", "20"),
        ("kitchen", "27"),
    ]


def test_the_page_says_which_step_comes_next_so_a_later_day_can_warn(db: ShootDb) -> None:
    post_id = to_film(db, dec(18), script_due=dec(17))
    editing = next(s for s in db._steps_of(post_id) if s["step"] == "editing")
    (shown,) = on_card(page()["days"][0])
    assert shown["next_step"] == {"label": "Editing", "due_on": editing["due_on"]}
    assert shown["script_due"] == "2026-12-17"


# ---------------------------------------------------------------------------------- moving to a day
def move(db: ShootDb, day: date, *post_ids: str, version: int | None = None) -> dict[str, Any]:
    posts = [
        {"post_id": p, "version": version or db.post_row(p)["version"]}
        for p in post_ids
    ]  # fmt: skip
    return shoot_days.move({"day": day.isoformat(), "posts": posts}, BEN, NOW)


def test_the_ticked_posts_get_the_day_and_it_counts_as_set_by_hand(db: ShootDb) -> None:
    first, second, other = (to_film(db, dec(d)) for d in (18, 20, 22))
    out = move(db, dec(19), first, second)
    assert out == {"day": "2026-12-19", "moved": 2, "not_moved": []}
    assert [db.shoot(p)["due_on"] for p in (first, second, other)] == [
        "2026-12-19", "2026-12-19", "2026-12-22",
    ]  # fmt: skip
    assert db.shoot(first)["due_by_hand"] and db.post_row(first)["updated_by"] == BEN
    changes = [h["change"] for h in db.tables["ig_history"] if h["by_user"] == BEN]
    assert len(changes) == 2 and all(c["due_on"] == "2026-12-19" for c in changes)


def test_a_post_changed_by_somebody_else_stays_and_is_named(db: ShootDb) -> None:
    mine, theirs = to_film(db, dec(18), title="Mine"), to_film(db, dec(20), title="Theirs")
    seen = [{"post_id": p, "version": db.post_row(p)["version"]} for p in (mine, theirs)]
    db.post_row(theirs)["version"] += 1
    out = shoot_days.move({"day": "2026-12-19", "posts": seen}, BEN, NOW)
    assert out["moved"] == 1 and [(n["title"]) for n in out["not_moved"]] == ["Theirs"]
    assert "changed by" in out["not_moved"][0]["why"]
    assert db.shoot(mine)["due_on"] == "2026-12-19" and db.shoot(theirs)["due_on"] == "2026-12-20"


@pytest.mark.parametrize("gone", ["filmed", "archived"])
def test_a_post_no_longer_to_be_filmed_is_not_moved(db: ShootDb, gone: str) -> None:
    post_id = to_film(db, dec(18))
    if gone == "filmed":
        step = next(s for s in db.tables["ig_post_step"]
                    if s["post_id"] == post_id and s["step"] == "shoot")  # fmt: skip
        step["state"] = "done"
    else:
        db.post_row(post_id)["archived"] = True
    out = move(db, dec(19), post_id)
    assert out["moved"] == 0 and "not waiting to be filmed" in out["not_moved"][0]["why"]
    assert db.shoot(post_id)["due_on"] == "2026-12-18"


def test_moving_to_the_day_it_has_changes_nothing(db: ShootDb) -> None:
    post_id = to_film(db, dec(18))
    before = db.post_row(post_id)["version"]
    assert move(db, dec(18), post_id)["not_moved"] == []
    assert db.post_row(post_id)["version"] == before and not db.shoot(post_id)["due_by_hand"]


def test_a_day_in_the_past_is_refused_and_today_is_not(db: ShootDb) -> None:
    post_id = to_film(db, dec(18))
    with pytest.raises(InputError, match="past"):
        move(db, dec(16), post_id)
    assert move(db, dec(17), post_id)["moved"] == 1


def test_a_lost_history_line_does_not_undo_the_move(db: ShootDb) -> None:
    post_id = to_film(db, dec(18))
    db.failing = ("ig_history",)
    assert move(db, dec(19), post_id)["not_moved"] == []
    assert db.shoot(post_id)["due_on"] == "2026-12-19"


def test_a_date_that_could_not_be_stored_names_the_post(db: ShootDb) -> None:
    post_id = to_film(db, dec(18))
    db.failing = ("ig_post_step",)
    (stayed,) = move(db, dec(19), post_id)["not_moved"]
    assert stayed["title"] == "Lay the cloth" and "could not be stored" in stayed["why"]


@pytest.mark.parametrize(
    ("posts", "says"),
    [
        ([], "at least one"),
        (None, "at least one"),
        (["x"], "Reload"),
        ([{"post_id": "x", "version": 1}], "not valid"),
        ([{"post_id": str(uuid.uuid4()), "version": 1}] * 51, "at most 50"),
    ],
)
def test_a_move_without_real_posts_says_what_to_do(db: ShootDb, posts: Any, says: str) -> None:
    with pytest.raises(InputError, match=says):
        shoot_days.move({"day": "2026-12-19", "posts": posts}, BEN, NOW)


# ------------------------------------------------------------------------------- the printed day
def test_the_printed_day_has_its_list_and_every_plan_in_the_days_order(db: ShootDb) -> None:
    to_film(db, dec(18), title="No place", hook="Say hello")
    with_plan(db, to_film(db, dec(18), title="Planned", place="kitchen"))
    to_film(db, dec(19), title="Another day")
    paper = shoot_days.paper("all", "2026-12-18", NOW)
    planned, plain = paper["posts"]
    assert (planned["title"], plain["title"]) == ("Planned", "No place")
    assert len(planned["script"]["plan"]["rows"]) == 2 and planned["script"]["form"]["row_name"]
    assert plain["script"] is None and plain["words"]["hook"] == "Say hello"
    assert paper["ready"]["props"] == ["Plates"]


def test_a_story_written_by_hand_is_printed_with_its_frames(db: ShootDb) -> None:
    frames = [{"text": "Pour the dye", "sticker": "Poll: red or blue?", "asset": ""}]
    to_film(db, dec(18), format="story", story_frames=frames)
    (story,) = shoot_days.paper("all", "2026-12-18", NOW)["posts"]
    assert story["script"] is None and story["words"]["story_frames"] == frames


# ---------------------------------------------------------------------- the filming place of a post
def change(post_id: str, version: int, **fields: Any) -> dict[str, Any]:
    out: dict[str, Any] = service.update_post(post_id, {**fields, "version": version}, BEN, NOW)
    return out["post"]


def test_a_person_can_choose_change_and_clear_a_posts_place(db: ShootDb) -> None:
    post_id = to_film(db, dec(18))
    chosen = change(post_id, db.post_row(post_id)["version"], place="kitchen")
    assert chosen["place"] == "kitchen"
    assert change(post_id, chosen["version"], place="")["place"] is None
    with pytest.raises(InputError, match="place"):
        change(post_id, chosen["version"] + 1, place="the moon")


def test_the_places_are_a_list_the_team_can_change(db: ShootDb) -> None:
    lists = page()["lists"]
    assert [p["label"] for p in lists["place"]] == [
        "Dining table", "Kitchen", "Living room", "Bedroom", "Outdoors", "Workshop",
    ]  # fmt: skip
    studio = {"key": "studio", "label": "Studio", "colour": "#112233"}
    service.save_lists({"place": [studio], "lists_version": 0}, ALICE, NOW)
    assert service.filming_places(WORKSPACE) == {"studio": "Studio"}


def test_with_the_engine_off_no_place_is_read_shown_or_saved(
    db: ShootDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    post_id = to_film(db, dec(18))
    monkeypatch.setenv("INSTAGRAM_CONTENT_ENGINE", "off")
    assert data.PLACE_COLUMN not in data.post_columns().split(",")
    out = service.update_post(post_id, {"title": "New", "place": "kitchen", "version": 1}, BEN, NOW)
    assert "place" not in out["lists"] and "place" not in db.post_row(post_id)


def test_flowmerces_plan_sets_the_place_only_while_the_post_has_none(db: ShootDb) -> None:
    empty, chosen = to_film(db, dec(18)), to_film(db, dec(18), place="bedroom")
    for post_id in (empty, chosen):
        with_plan(db, post_id, filming_place="kitchen")
        row = db.row_of("ig_script", post_id)
        assert row
        script.fill_boxes({**row, "try_id": "t", "version": 1}, row["plan"])
    assert db.post_row(empty)["place"] == "kitchen" and db.post_row(chosen)["place"] == "bedroom"


def test_the_shoot_step_is_the_only_one_the_page_reads() -> None:
    assert shoot_days.STEP in workflow.STEPS
    assert shoot_days.AFTER_SHOOT == ("editing", "verification", "post")


def test_with_the_engine_off_there_is_no_shoot_days_page(
    db: ShootDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert api._shoot_call(page)["days"] == []
    monkeypatch.setenv("INSTAGRAM_CONTENT_ENGINE", "off")
    with pytest.raises(HttpError) as refused:
        api._shoot_call(page)
    assert refused.value.status == 404


def test_missing_tables_name_the_file_to_run(db: ShootDb) -> None:
    db.missing = ("ig_post_step",)
    with pytest.raises(HttpError, match="instagram_month_plan.sql"):
        api._shoot_call(page)

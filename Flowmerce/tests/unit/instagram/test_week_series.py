"""Each brand's weekly series and Fill month (owner, 18 Dec 2026: "Build both";
docs/plans/instagram-calendar.md, section 9.3 item 1). The rules run as plain functions; the saves
run against an in-memory database. All series names and posts are made up."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from typing import Any

import httpx
import pytest
from tests.unit.instagram.test_service import ALICE, CFG, CPC, NOW, FakeDb

from flowmerce.modules.instagram import data, service, week_series, workflow
from flowmerce.modules.instagram.config import set_instagram_client
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

LISTS = {kind: [{"key": k} for k, _, _ in items] for kind, items in workflow.STARTING_LISTS.items()}
BRANDS = ("ridhi", "cpc")
MONDAY, FRIDAY = 1, 5
# NOW is Thursday 17 Dec 2026 in India, so a fill of December starts on Friday 18 Dec.
TODAY = date(2026, 12, 17)


def series(**changes: Any) -> dict[str, Any]:
    """A Friday Reel series at noon on the store's clock."""
    return {
        "weekday": FRIDAY,
        "name": "Deal Drop",
        "format": "reel",
        "purpose": "conversion",
        "pillar": "product_offer",
        "time": "12:00",
        **changes,
    }


def week(*rows: dict[str, Any], brand: str = "cpc") -> dict[str, list[dict[str, Any]]]:
    return {brand: list(rows)}


def saved(*rows: dict[str, Any]) -> list[dict[str, Any]]:
    return week_series.checked(week(*rows), LISTS, BRANDS)["cpc"]


def post_on(day: str, title: str, archived: bool = False) -> dict[str, Any]:
    return {
        "id": f"existing-{day}-{title}",
        "publish_day": day,
        "title": title,
        "archived": archived,
    }


def always(day: date, fmt: str) -> bool:
    return True


def fill(rows: list[dict[str, Any]], first: str, last: str, existing: list[dict[str, Any]]) -> list:
    days = (date.fromisoformat(first), date.fromisoformat(last))
    return week_series.planned_posts("cpc", rows, days, existing, always).posts


def test_the_same_series_twice_on_one_day_is_refused() -> None:
    with pytest.raises(week_series.SeriesError, match="deal drop: it is twice on the same day"):
        saved(series(), series(name="The deal drop", time="19:00"))


def test_the_same_series_on_two_days_is_kept() -> None:
    assert len(saved(series(), series(weekday=MONDAY))) == 2


# ------------------------------------------------------------------------------ too soon to fill
def test_days_too_soon_for_the_format_are_counted_not_planned() -> None:
    days = (date(2027, 1, 1), date(2027, 1, 8))  # two Fridays
    plan = week_series.planned_posts(
        "cpc", saved(series()), days, [], lambda day, fmt: day > date(2027, 1, 1)
    )

    assert ([p["publish_day"] for p in plan.posts], plan.too_soon) == (["2027-01-08"], 1)


REEL = workflow.lead_times_for("reel", {})


def due(lead: dict[str, int], days_off: list[int]) -> dict[str, date]:
    """The step dates of a post on Friday 1 Jan 2027."""
    return workflow.due_dates(date(2027, 1, 1), lead, days_off)


def test_a_post_whose_idea_is_due_today_is_on_time() -> None:
    # A Reel's Idea is due 14 days before: Friday 1 Jan 2027 -> Friday 18 Dec 2026.
    assert week_series.steps_on_time(due(REEL, [7]), date(2026, 12, 18))


def test_a_post_whose_idea_was_due_yesterday_is_too_soon() -> None:
    assert not week_series.steps_on_time(due(REEL, [7]), date(2026, 12, 19))


def test_every_step_counts_not_only_the_idea() -> None:
    # Lead times the team set with the Shoot booked furthest ahead (10 days, the Idea 2 days).
    lead = {"idea": 2, "script": 2, "shoot": 10, "editing": 1, "verification": 1, "post": 0}

    assert not week_series.steps_on_time(due(lead, []), date(2026, 12, 23))
    assert week_series.steps_on_time(due(lead, []), date(2026, 12, 22))


def test_a_day_off_that_moves_a_step_earlier_can_make_it_too_soon() -> None:
    # With Fridays off, the Idea step moves back to Thursday 17 Dec, before a today of 18 Dec.
    assert not week_series.steps_on_time(due(REEL, [5]), date(2026, 12, 18))


# ------------------------------------------------------------------------------ a week sent to save
def test_a_week_is_kept_in_day_then_time_order() -> None:
    rows = saved(series(weekday=FRIDAY), series(weekday=MONDAY, time="19:00", name="Diary"))

    assert [(r["weekday"], r["name"]) for r in rows] == [(MONDAY, "Diary"), (FRIDAY, "Deal Drop")]


def test_two_series_on_one_day_are_ordered_by_time() -> None:
    rows = saved(series(name="Evening", time="19:00"), series(name="Noon", time="12:00"))

    assert [r["name"] for r in rows] == ["Noon", "Evening"]


def test_a_series_without_a_pillar_is_kept_without_one() -> None:
    assert saved(series(pillar=""))[0]["pillar"] is None


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"name": ""}, "name"),
        ({"name": "x" * 121}, "at most 120"),
        ({"weekday": 0}, "day of the week"),
        ({"weekday": 8}, "day of the week"),
        ({"weekday": "5"}, "day of the week"),
        ({"weekday": True}, "day of the week"),
        ({"time": "24:00"}, "HH:MM"),
        ({"time": "7:00"}, "HH:MM"),
        ({"format": "podcast"}, "format"),
        ({"purpose": ""}, "purpose"),
        ({"pillar": "unknown"}, "pillar"),
    ],
)
def test_a_series_that_cannot_be_used_is_refused_by_name(
    change: dict[str, Any], message: str
) -> None:
    with pytest.raises(week_series.SeriesError, match=message):
        saved(series(**change))


def test_a_week_for_an_unknown_brand_is_refused() -> None:
    with pytest.raises(week_series.SeriesError, match="by brand"):
        week_series.checked(week(series(), brand="all"), LISTS, BRANDS)


def test_a_week_of_more_than_21_series_is_refused() -> None:
    with pytest.raises(week_series.SeriesError, match="at most 21"):
        saved(*[series(name=f"Series {n}") for n in range(22)])


def test_a_week_of_21_series_is_kept() -> None:
    assert len(saved(*[series(name=f"Series {n}") for n in range(21)])) == 21


# ------------------------------------------------------------------------------- a week as stored
def test_every_brand_has_a_week_even_when_nothing_is_stored() -> None:
    assert week_series.stored(None, LISTS, BRANDS) == {"ridhi": [], "cpc": []}


def test_a_stored_series_that_no_longer_fits_the_lists_is_left_out_and_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    value = week(series(), series(name="Old", purpose="archived_purpose"))

    kept = week_series.stored(value, LISTS, BRANDS)["cpc"]

    assert [r["name"] for r in kept] == ["Deal Drop"]
    assert "Old: choose its purpose" in caplog.text


# ------------------------------------------------------------------------------------ the fill days
def test_a_fill_starts_the_day_after_today() -> None:
    assert week_series.fill_days(date(2026, 12, 1), date(2026, 12, 31), TODAY) == (
        date(2026, 12, 18),
        date(2026, 12, 31),
    )


def test_a_later_month_is_filled_from_its_first_day() -> None:
    assert week_series.fill_days(date(2027, 1, 1), date(2027, 1, 31), date(2026, 12, 31)) == (
        date(2027, 1, 1),
        date(2027, 1, 31),
    )


def test_on_the_last_day_of_the_month_nothing_is_left_to_fill() -> None:
    assert week_series.fill_days(date(2026, 12, 1), date(2026, 12, 31), date(2026, 12, 31)) is None


def test_a_past_month_is_not_filled() -> None:
    assert week_series.fill_days(date(2026, 11, 1), date(2026, 11, 30), TODAY) is None


# ------------------------------------------------------------------------------------ planned posts
def test_each_matching_weekday_gets_one_post_at_the_series_time() -> None:
    planned = fill(saved(series()), "2027-01-01", "2027-01-31", [])

    assert [p["publish_day"] for p in planned] == [
        "2027-01-01",
        "2027-01-08",
        "2027-01-15",
        "2027-01-22",
        "2027-01-29",
    ]
    assert planned[0] | {"id": ""} == {
        "id": "",
        "brand": "cpc",
        "title": "Deal Drop",
        "format": "reel",
        "purpose": "conversion",
        "pillar": "product_offer",
        "publish_day": "2027-01-01",
        "publish_time": "12:00",
    }


def test_a_series_without_a_pillar_makes_posts_without_one() -> None:
    planned = fill(saved(series(pillar=None)), "2027-01-01", "2027-01-01", [])

    assert "pillar" not in planned[0]


def test_a_day_that_already_has_the_series_keeps_its_post() -> None:
    existing = [post_on("2027-01-08", "Deal Drop · New Year edit")]

    planned = fill(saved(series()), "2027-01-01", "2027-01-15", existing)

    assert [p["publish_day"] for p in planned] == ["2027-01-01", "2027-01-15"]


def test_a_day_with_another_post_is_left_alone() -> None:
    # CPC's January: a festive post on a series day stands in for the series (owner, 18 Dec 2026).
    existing = [post_on("2027-01-01", "Lohri Warmth")]

    assert fill(saved(series()), "2027-01-01", "2027-01-01", existing) == []


def test_a_day_with_a_post_leaves_out_every_series_of_that_day() -> None:
    rows = saved(series(), series(name="Founder note", time="19:00"))

    assert fill(rows, "2027-01-01", "2027-01-01", [post_on("2027-01-01", "Founder note")]) == []


def test_an_archived_post_does_not_fill_its_day() -> None:
    existing = [post_on("2027-01-01", "Dropped idea", archived=True)]

    assert len(fill(saved(series()), "2027-01-01", "2027-01-01", existing)) == 1


def test_the_series_on_another_day_does_not_stop_this_day() -> None:
    existing = [post_on("2027-01-08", "Deal Drop · next week")]

    assert len(fill(saved(series()), "2027-01-01", "2027-01-01", existing)) == 1


def test_two_series_on_one_day_both_get_a_post() -> None:
    rows = saved(series(), series(name="Founder note", time="19:00"))

    assert [p["title"] for p in fill(rows, "2027-01-01", "2027-01-01", [])] == [
        "Deal Drop",
        "Founder note",
    ]


def test_the_post_id_is_the_same_for_the_same_brand_day_and_series() -> None:
    day = date(2027, 1, 1)

    assert week_series.post_id("cpc", day, "Deal Drop") == week_series.post_id(
        "cpc", day, "deal drop"
    )
    assert week_series.post_id("cpc", day, "Deal Drop") != week_series.post_id(
        "ridhi", day, "Deal Drop"
    )


# ------------------------------------------------------------------------------ saves (in memory)
@pytest.fixture
def db() -> Iterator[FakeDb]:
    fake = FakeDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


def save_week(*rows: dict[str, Any]) -> dict[str, Any]:
    body = {"week_series": week(*rows), "lists_version": 0}
    return service.save_lists(body, ALICE, NOW)


def test_a_saved_week_comes_back_with_the_lists(db: FakeDb) -> None:
    save_week(series())

    assert service.lists_page(NOW)["week_series"]["cpc"][0]["name"] == "Deal Drop"
    assert service.lists_page(NOW)["week_series"]["ridhi"] == []


def test_a_week_that_cannot_be_used_is_refused_with_its_reason(db: FakeDb) -> None:
    with pytest.raises(service.InputError, match="Deal Drop: choose its format"):
        save_week(series(format="podcast"))

    assert not [r for r in db.tables.get("ig_setting", []) if r["key"] == "week_series"]


def lists_with(kind: str, keys: list[str]) -> dict[str, Any]:
    return {kind: [{"key": k, "label": k.title()} for k in keys]}


def test_a_series_may_use_a_pillar_added_in_the_same_save(db: FakeDb) -> None:
    pillars = [k for k, _, _ in workflow.STARTING_LISTS["pillar"]] + ["new_year"]
    body = {"week_series": week(series(pillar="new_year")), "lists_version": 0}

    service.save_lists({**body, **lists_with("pillar", pillars)}, ALICE, NOW)

    assert service.lists_page(NOW)["week_series"]["cpc"][0]["pillar"] == "new_year"


def test_a_series_may_not_use_a_purpose_taken_out_in_the_same_save(db: FakeDb) -> None:
    purposes = [k for k, _, _ in workflow.STARTING_LISTS["purpose"] if k != "conversion"]
    body = {"week_series": week(series()), "lists_version": 0}

    with pytest.raises(service.InputError, match="Deal Drop: choose its purpose"):
        service.save_lists({**body, **lists_with("purpose", purposes)}, ALICE, NOW)


def test_a_week_saved_before_its_sql_is_run_names_the_file(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse_the_new_key(workspace: str, key: str, value: Any, by: str) -> None:
        raise SupabaseError("rejected", "violates check constraint ig_setting_key_check")

    monkeypatch.setattr(data, "save_setting", refuse_the_new_key)

    with pytest.raises(SupabaseError, match="instagram_series_best_sellers.sql"):
        save_week(series())


def test_a_lists_save_without_a_week_never_mentions_the_sql(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(workspace: str, key: str, value: Any, by: str) -> None:
        raise SupabaseError("unavailable", "down")

    monkeypatch.setattr(data, "save_setting", refuse)

    with pytest.raises(SupabaseError) as e:
        service.save_lists({"days_off": [7], "lists_version": 0}, ALICE, NOW)
    assert "instagram_series_best_sellers.sql" not in str(e.value)


def test_saving_the_week_leaves_the_lead_times_alone(db: FakeDb) -> None:
    save_week(series())

    assert {r["key"] for r in db.tables["ig_setting"]} == {"lists", "week_series"}


def fill_month(write: bool, month: str = "2026-12", brand: str = "cpc") -> dict[str, Any]:
    body = {"brand": brand, "month": month, "write": write}
    return service.fill_month(body, ALICE, NOW)


def cpc_posts(db: FakeDb) -> list[dict[str, Any]]:
    return [p for p in db.tables.get("ig_post", []) if p["store_id"] == CPC["id"]]


def test_a_fill_without_write_only_counts(db: FakeDb) -> None:
    save_week(series())

    answer = fill_month(write=False, month="2027-01")

    assert (answer["added"], answer["first_day"], answer["written"]) == (5, "2027-01-01", False)
    assert cpc_posts(db) == []


def test_a_fill_adds_the_posts_with_their_six_steps_all_to_do_and_none_late(db: FakeDb) -> None:
    save_week(series())

    fill_month(write=True, month="2027-01")

    posts = cpc_posts(db)
    assert [p["publish_day"] for p in posts] == [f"2027-01-{d:02}" for d in (1, 8, 15, 22, 29)]
    steps = [s for p in posts for s in db.steps(p["id"]).values()]
    assert (len(steps), {s["state"] for s in steps}) == (30, {"todo"})
    assert not [s for s in steps if workflow.flag(s, TODAY) == "late"]


def test_reel_days_this_month_are_too_soon_and_counted(db: FakeDb) -> None:
    # A Reel needs its Idea 14 days ahead: Friday 18 and 25 Dec would be late at once.
    save_week(series())

    answer = fill_month(write=True)

    assert (answer["added"], answer["too_soon"], answer["first_day"]) == (0, 2, None)
    assert cpc_posts(db) == []


def test_a_story_this_month_is_filled_once_its_three_days_fit(db: FakeDb) -> None:
    # A Story needs its Idea 3 days ahead: Friday 18 Dec is too soon, Friday 25 Dec fits.
    save_week(series(format="story"))

    answer = fill_month(write=True)

    assert (answer["added"], answer["too_soon"], answer["first_day"]) == (1, 1, "2026-12-25")
    assert [p["publish_day"] for p in cpc_posts(db)] == ["2026-12-25"]


def test_with_the_calmer_panel_a_filled_story_starts_with_script_skipped(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Decision 4 of docs/plans/instagram-post-panel.md applies to Fill month as to New post.
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_STAGE_PANEL", "on")
    save_week(series(format="story"))

    fill_month(write=True)

    (post,) = cpc_posts(db)
    assert db.steps(post["id"])["script"]["state"] == "skipped"
    assert db.steps(post["id"])["idea"].get("state", "todo") == "todo"


def test_the_post_time_is_on_the_stores_clock(db: FakeDb) -> None:
    save_week(series())

    fill_month(write=True, month="2027-01")

    # Noon in Phoenix (UTC-7 all year) is 19:00 UTC.
    assert cpc_posts(db)[0]["publish_at"].startswith("2027-01-01T19:00")


def test_pressing_fill_twice_adds_nothing_the_second_time(db: FakeDb) -> None:
    save_week(series())
    fill_month(write=True, month="2027-01")

    again = fill_month(write=True, month="2027-01")

    assert again["added"] == 0
    assert len(cpc_posts(db)) == 5


def test_a_post_the_fill_made_and_the_team_renamed_is_not_made_again(db: FakeDb) -> None:
    save_week(series())
    fill_month(write=True, month="2027-01")
    cpc_posts(db)[0]["title"] = "Hosting essentials"

    assert fill_month(write=True, month="2027-01")["added"] == 0
    assert len(cpc_posts(db)) == 5


def test_a_filled_post_moved_to_another_day_is_not_filled_or_counted_again(db: FakeDb) -> None:
    save_week(series())
    fill_month(write=True, month="2027-01")
    first = next(p for p in cpc_posts(db) if p["publish_day"] == "2027-01-01")
    first["publish_day"] = "2027-02-03"

    assert fill_month(write=False, month="2027-01")["added"] == 0


def test_a_month_with_no_days_left_adds_nothing(db: FakeDb) -> None:
    save_week(series())

    answer = fill_month(write=True, month="2026-11")

    assert (answer["added"], answer["from_day"]) == (0, None)


def test_a_brand_without_a_week_is_told_where_to_set_it_up(db: FakeDb) -> None:
    save_week(series())

    with pytest.raises(service.InputError, match="Instagram > Lists"):
        fill_month(write=False, brand="ridhi")


def test_a_fill_needs_one_brand(db: FakeDb) -> None:
    with pytest.raises(service.InputError, match="brand"):
        fill_month(write=False, brand="all")


# ------------------------------------------------------------ a post nobody worked on yet
def test_a_filled_post_is_untouched_until_somebody_changes_anything_on_it() -> None:
    day = date(2027, 1, 5)
    made = {
        "id": week_series.post_id("ridhi", day, "Tuesday Reel"), "title": "Tuesday Reel",
        "publish_day": "2027-01-05", "version": 1, "archived": False,
    }  # fmt: skip
    assert week_series.is_untouched(made, "ridhi")
    changes = [{"version": 2}, {"title": "Quilts"}, {"publish_day": "2027-01-06"},
               {"archived": True}, {"id": "11111111-1111-4111-8111-111111111111"}]  # fmt: skip
    assert not any(week_series.is_untouched({**made, **c}, "ridhi") for c in changes)
    assert not week_series.is_untouched(made, "cpc")

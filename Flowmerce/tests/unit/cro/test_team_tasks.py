"""CRO team tasks, the rules (cro/tasks.py): assignments, due dates, the Done day in the store's own
time zone, money at stake in cents, the Change log line and the board's order. No I/O."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import tasks

CARD = "Collection page /quilts converts below the store"
PHOENIX = ZoneInfo("America/Phoenix")  # Cotton Print Club, UTC-7 all year
KOLKATA = ZoneInfo("Asia/Kolkata")  # a store east of UTC


def _task(**kw: object) -> dict[str, object]:
    return {"source_key": "landing_fix:/quilts", "title": CARD, "role": "developer", **kw}


# ------------------------------------------------------------------------------------ assignment
def test_an_assignment_keeps_role_person_and_due_date() -> None:
    got = tasks.assignment(
        {"role": "graphic_designer", "person": "  Asha ", "due_date": "2026-12-31"}, CARD
    )
    assert got == {"role": "graphic_designer", "person": "Asha", "due_date": "2026-12-31"}


def test_an_unknown_role_is_refused_naming_the_card() -> None:
    with pytest.raises(ValueError, match="quilts"):
        tasks.assignment({"role": "designer"}, CARD)


def test_a_person_and_a_due_date_may_be_left_empty() -> None:
    assert tasks.assignment({"role": "other", "person": " ", "due_date": ""}, CARD) == {
        "role": "other",
        "person": None,
        "due_date": None,
    }


def test_a_person_name_over_100_characters_is_refused() -> None:
    with pytest.raises(ValueError, match="100 characters"):
        tasks.assignment({"role": "other", "person": "x" * 101}, CARD)
    assert tasks.assignment({"role": "other", "person": "x" * 100}, CARD)["person"] == "x" * 100


@pytest.mark.parametrize("day", ["2026-12-31", "2026-11-30", "2028-02-29", "2027-01-01"])
def test_the_last_day_of_a_month_is_a_valid_due_date(day: str) -> None:
    assert tasks.due_date(day, CARD) == day


@pytest.mark.parametrize("day", ["2026-02-29", "2026-11-31", "31/12/2026", "tomorrow"])
def test_a_day_that_does_not_exist_is_refused(day: str) -> None:
    with pytest.raises(ValueError, match="not a real day"):
        tasks.due_date(day, CARD)


def test_only_the_three_statuses_are_accepted() -> None:
    assert [tasks.status(s, CARD) for s in ("todo", "doing", "done")] == ["todo", "doing", "done"]
    with pytest.raises(ValueError, match="To do, Doing, Done"):
        tasks.status("in_progress", CARD)


# ------------------------------------------------------------------------------------ time
def test_done_late_evening_in_phoenix_is_that_day_not_the_next_utc_day() -> None:
    # 06:30 UTC on 1 Dec is 23:30 on 30 Nov in Phoenix: the Done day is 30 Nov.
    assert tasks.business_day(datetime(2026, 12, 1, 6, 30, tzinfo=UTC), PHOENIX) == date(
        2026, 11, 30
    )


def test_the_same_moment_east_of_utc_is_already_the_first() -> None:
    assert tasks.business_day(datetime(2026, 12, 1, 6, 30, tzinfo=UTC), KOLKATA) == date(
        2026, 12, 1
    )


def test_done_at_store_midnight_is_the_new_day() -> None:
    # 07:00 UTC on 1 Jan 2027 is exactly midnight in Phoenix.
    assert tasks.business_day(datetime(2027, 1, 1, 7, 0, tzinfo=UTC), PHOENIX) == date(2027, 1, 1)
    assert tasks.business_day(datetime(2027, 1, 1, 6, 59, tzinfo=UTC), PHOENIX) == date(
        2026, 12, 31
    )


def test_a_task_due_on_the_last_day_of_the_month_is_late_only_the_next_day() -> None:
    t = _task(due_date="2026-12-31", status="todo")
    assert not tasks.overdue(t, date(2026, 12, 31))
    assert tasks.overdue(t, date(2027, 1, 1))


def test_a_done_task_or_one_without_a_due_date_is_never_late() -> None:
    assert not tasks.overdue(_task(due_date="2026-11-01", status="done"), date(2026, 12, 10))
    assert not tasks.overdue(_task(due_date=None, status="doing"), date(2026, 12, 10))
    assert tasks.overdue(_task(due_date="2026-11-01", status="doing"), date(2026, 12, 10))


# ------------------------------------------------------------------------------------ money
@pytest.mark.parametrize(
    ("impact", "cents"),
    [(1234.565, 123457), (0, 0), (0.005, 1), (19.99, 1999), (None, None), (-5.0, None)],
)
def test_money_at_stake_is_whole_cents_rounded_once(
    impact: float | None, cents: int | None
) -> None:
    assert tasks.money_cents(impact) == cents


# ------------------------------------------------------------------------------------ the copy
def test_a_task_keeps_a_copy_of_the_card_as_it_was() -> None:
    rec = {
        "key": "landing_fix:/collections/quilts",
        "title": CARD,
        "evidence": "1.1% conversion vs store 2.4% on 3,120 visits",
        "steps": ["Move the size guide above the fold", "Show the price on mobile"],
        "impact": 812.345,
        "page_path": "",
    }
    assert tasks.task_copy(rec) == {
        "title": CARD,
        "page_path": "/collections/quilts",
        "evidence": "1.1% conversion vs store 2.4% on 3,120 visits",
        "suggested_fix": "Move the size guide above the fold\nShow the price on mobile",
        "money_at_stake_cents": 81235,
    }


def test_a_card_without_page_steps_or_money_keeps_empty_fields() -> None:
    got = tasks.task_copy({"key": "payment_method:paypal", "title": "PayPal fails", "impact": None})
    assert got["page_path"] is None and got["suggested_fix"] is None
    assert got["money_at_stake_cents"] is None and got["evidence"] is None


def test_a_page_that_is_not_a_path_is_not_kept() -> None:
    assert tasks.card_page({"key": "x", "page_path": "PayPal"}) is None
    assert tasks.card_page({"key": "x", "page_path": "/products/quilt"}) == "/products/quilt"


# ------------------------------------------------------------------------------------ Done
@pytest.mark.parametrize(
    ("role", "area"),
    [
        ("developer", "theme"),
        ("graphic_designer", "theme"),
        ("pricing", "price"),
        ("listing", "other"),
        ("other", "other"),
    ],
)
def test_each_role_files_its_change_log_line_under_an_area(role: str, area: str) -> None:
    assert tasks.change_area(role) == area


def test_every_role_has_an_area() -> None:
    assert set(tasks.ROLE_AREA) == set(tasks.ROLES)


def test_the_change_log_line_says_what_was_fixed_and_by_whom() -> None:
    assert tasks.change_line(_task(person="Asha")) == f"Fixed: {CARD} (Developer, Asha)"
    assert tasks.change_line(_task(role="pricing")) == f"Fixed: {CARD} (Pricing)"
    assert len(tasks.change_line(_task(title="x" * 2000))) == 1000


def test_the_check_follows_the_cards_own_metric_and_days() -> None:
    rec = {
        "experiment_metric": "added_to_cart_rate",
        "measure": {"check_after_days": 21},
        "diagnosis": "Shoppers leave before adding to cart",
    }
    got = tasks.track_of(_task(page_path="/quilts", evidence="e"), rec)
    assert got == {
        "metric": "added_to_cart_rate",
        "page_path": "/quilts",
        "title": CARD,
        "hypothesis": "Shoppers leave before adding to cart",
        "days": 21,
    }


def test_a_card_gone_from_the_plan_is_checked_from_the_tasks_copy() -> None:
    got = tasks.track_of(_task(page_path=None, evidence="1.1% vs 2.4%"), None)
    assert got["metric"] == "conversion_rate" and got["days"] == 14
    assert got["hypothesis"] == "1.1% vs 2.4%" and got["page_path"] == ""


# ------------------------------------------------------------------------------------ board
def test_the_board_lists_open_tasks_by_due_date_then_done_newest_first() -> None:
    rows = [
        _task(title="b", status="done", done_on="2026-12-01"),
        _task(title="c", status="todo", due_date=None),
        _task(title="a", status="doing", due_date="2026-12-31"),
        _task(title="d", status="done", done_on="2026-12-09"),
        _task(title="e", status="todo", due_date="2026-12-15"),
    ]
    assert [t["title"] for t in tasks.board_order(rows)] == ["e", "a", "c", "d", "b"]


# ------------------------------------------------------------------------------------ team
def test_the_team_list_keeps_names_and_known_roles() -> None:
    got = tasks.team({"people": [{"name": " Asha ", "roles": ["developer", "developer"]}]})
    assert got == [{"name": "Asha", "roles": ["developer"]}]
    assert tasks.team({"people": []}) == []


@pytest.mark.parametrize(
    ("people", "message"),
    [
        ([{"name": "asha"}, {"name": "Asha"}], "twice"),
        ([{"name": ""}], "name of 1"),
        ([{"name": "Ravi", "roles": ["boss"]}], "Ravi"),
        ([{"name": f"p{i}"} for i in range(51)], "at most 50"),
    ],
)
def test_a_team_list_that_cannot_be_used_is_refused(
    people: list[dict[str, object]], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        tasks.team({"people": people})

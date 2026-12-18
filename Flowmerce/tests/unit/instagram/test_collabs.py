"""A barter gift round's rules (modules/instagram/collabs.py): the stage, reminder dates from the
team's timings, days off moving a reminder later, skipped stages, the two gentle reminders, code
windows that never count an order twice, and money never added across currencies. Today, the
timings and the days off are inputs."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from flowmerce.modules.instagram import collabs

T = dict(collabs.STARTING_TIMINGS)
SUNDAY = (7,)
STORE, OTHER_STORE = "store-ridhi", "store-cpc"


def gift_round(**stages: Any) -> dict[str, Any]:
    """A round with the given stages: a date string dates it, True skips it."""
    return {
        "stages": {s: ({"skipped": True} if v is True else {"on": v}) for s, v in stages.items()}
    }


def due(r: dict[str, Any], today: date) -> dict[str, str]:
    return {x["kind"]: x["due_on"].isoformat() for x in collabs.reminders(r, T, SUNDAY, today)}


# -------------------------------------------------------------------------------------------- stage
def test_the_stage_is_the_latest_dated_one() -> None:
    stages = gift_round(shortlisted="2026-12-01", contacted="2026-12-03", agreed="2026-12-05")

    assert collabs.stage_of(stages["stages"]) == "agreed"


def test_a_skipped_stage_is_not_the_stage() -> None:
    stages = gift_round(shortlisted="2026-12-01", warming_up=True)

    assert collabs.stage_of(stages["stages"]) == "shortlisted"
    assert collabs.stage_of({}) == "shortlisted"


# ------------------------------------------------------------------------------------- reaching out
def test_contact_is_due_a_week_after_warming_up_starts() -> None:
    # Warming up Tuesday 1 Dec: contact due Tuesday 8 Dec.
    assert due(gift_round(warming_up="2026-12-01"), date(2026, 12, 2)) == {
        "contacted": "2026-12-08"
    }


def test_follow_ups_are_due_four_then_seven_days_later() -> None:
    contacted = gift_round(contacted="2026-12-01")
    followed = gift_round(contacted="2026-12-01", follow_up_1="2026-12-05")

    assert due(contacted, date(2026, 12, 2)) == {"follow_up_1": "2026-12-05"}
    assert due(followed, date(2026, 12, 6)) == {"follow_up_2": "2026-12-12"}


def test_after_follow_up_two_the_round_asks_no_reply() -> None:
    r = gift_round(contacted="2026-12-01", follow_up_1="2026-12-05", follow_up_2="2026-12-12")

    assert due(r, date(2026, 12, 13)) == {"no_reply": "2026-12-19"}


def test_a_reply_ends_the_reaching_out_reminders() -> None:
    for reply in collabs.REPLIES:
        r = gift_round(contacted="2026-12-01", **{reply: "2026-12-03"})
        assert due(r, date(2026, 12, 4)) == {}, reply


def test_a_later_stage_ends_reaching_out_even_with_no_reply_dated() -> None:
    for later in ("print_chosen", "gift_sent", "posted", "closed"):
        r = gift_round(contacted="2026-12-01", **{later: "2026-12-03"})
        assert "follow_up_1" not in due(r, date(2026, 12, 4)), later


def test_a_skipped_follow_up_stops_its_reminder() -> None:
    r = gift_round(contacted="2026-12-01", follow_up_1=True)

    assert due(r, date(2026, 12, 9)) == {}


def test_a_reminder_on_a_sunday_moves_to_monday() -> None:
    # Contacted Wednesday 2 Dec + 4 days = Sunday 6 Dec: due Monday 7 Dec.
    assert due(gift_round(contacted="2026-12-02"), date(2026, 12, 3)) == {
        "follow_up_1": "2026-12-07"
    }


def test_a_reminder_on_a_working_day_stays_put() -> None:
    # Contacted Thursday 3 Dec + 4 days = Monday 7 Dec.
    assert due(gift_round(contacted="2026-12-03"), date(2026, 12, 4)) == {
        "follow_up_1": "2026-12-07"
    }


def test_with_saturday_and_sunday_off_a_saturday_date_moves_to_monday() -> None:
    r = gift_round(contacted="2026-12-01")  # + 4 = Saturday 5 Dec
    found = collabs.reminders(r, T, (6, 7), date(2026, 12, 2))

    assert [x["due_on"] for x in found] == [date(2026, 12, 7)]


# ----------------------------------------------------------------------------------------- the gift
def test_a_gift_sent_asks_did_it_arrive_and_dates_the_content() -> None:
    r = gift_round(gift_sent="2026-12-01")

    assert due(r, date(2026, 12, 2)) == {
        "arrival_checked": "2026-12-08",
        "content_due": "2026-12-29",
    }


def test_a_gift_sent_on_the_last_day_of_the_month_counts_into_the_next() -> None:
    r = gift_round(gift_sent="2027-01-31")

    assert due(r, date(2027, 2, 1)) == {
        "arrival_checked": "2027-02-08",  # 7 Feb is a Sunday
        "content_due": "2027-03-01",  # 28 Feb is a Sunday
    }


def test_a_content_date_typed_on_the_round_wins() -> None:
    r = {**gift_round(gift_sent="2026-12-01"), "content_due_on": "2027-01-15"}

    assert collabs.content_due(r, T, SUNDAY) == date(2027, 1, 15)


def test_no_gift_sent_means_no_content_date() -> None:
    assert collabs.content_due(gift_round(agreed="2026-12-01"), T, SUNDAY) is None


def test_a_week_after_content_due_the_first_gentle_reminder_is_due() -> None:
    r = gift_round(gift_sent="2026-12-01", arrival_checked="2026-12-08")

    assert due(r, date(2027, 1, 4)) == {"content_due": "2026-12-29"}
    assert due(r, date(2027, 1, 5)) == {"reminder_1": "2027-01-05"}


def test_the_second_reminder_follows_the_first_by_a_week() -> None:
    r = gift_round(gift_sent="2026-12-01", arrival_checked="2026-12-08", reminder_1="2027-01-06")

    assert due(r, date(2027, 1, 7)) == {"reminder_2": "2027-01-13"}


def test_reminders_stop_after_two() -> None:
    r = gift_round(
        gift_sent="2026-12-01",
        arrival_checked="2026-12-08",
        reminder_1="2027-01-06",
        reminder_2="2027-01-13",
    )

    assert due(r, date(2027, 3, 1)) == {}


def test_a_post_ends_every_gift_reminder() -> None:
    for outcome in collabs.POST_OUTCOMES:
        r = gift_round(gift_sent="2026-12-01", **{outcome: "2026-12-20"})
        assert due(r, date(2027, 1, 30)) == {}, outcome


def test_a_closed_or_archived_round_reminds_nothing() -> None:
    closed = gift_round(contacted="2026-12-01", closed="2026-12-02")
    archived = {**gift_round(contacted="2026-12-01"), "archived": True}

    assert due(closed, date(2026, 12, 9)) == {}
    assert due(archived, date(2026, 12, 9)) == {}


# -------------------------------------------------------------------------------------------- Today
def test_reminders_fall_into_late_today_and_the_next_seven_days() -> None:
    items = [
        {"due_on": date(2026, 12, 16), "handle": "b"},
        {"due_on": date(2026, 12, 17), "handle": "a"},
        {"due_on": date(2026, 12, 24), "handle": "c"},
        {"due_on": date(2026, 12, 25), "handle": "d"},
    ]

    groups = collabs.reminder_groups(items, date(2026, 12, 17))

    assert [[x["handle"] for x in groups[k]] for k in ("late", "today", "week")] == [
        ["b"],
        ["a"],
        ["c"],
    ]


# ------------------------------------------------------------------------------------- code windows
def coded(rid: str, sent: str, code: str = "LINEN15", store: str = STORE) -> dict[str, Any]:
    return {"id": rid, "store_id": store, "discount_code": code, **gift_round(gift_sent=sent)}


def sale(
    day: str, orders: int, cents: int, code: str = "LINEN15", store: str = STORE
) -> dict[str, Any]:
    return {
        "store_id": store,
        "day": day,
        "discount_code": code,
        "orders": orders,
        "net_cents": cents,
        "currency": "USD",
    }


def test_a_window_lasts_the_teams_days_from_gift_sent() -> None:
    windows = collabs.code_windows([coded("r1", "2026-12-01")], 60)

    assert windows == {"r1": (date(2026, 12, 1), date(2027, 1, 29))}


def test_a_later_round_with_the_same_code_ends_the_earlier_window_the_day_before() -> None:
    rounds = [coded("r2", "2026-12-21", "linen15"), coded("r1", "2026-12-01")]

    windows = collabs.code_windows(rounds, 60)

    assert windows["r1"] == (date(2026, 12, 1), date(2026, 12, 20))
    assert windows["r2"][0] == date(2026, 12, 21)


def test_two_rounds_with_the_same_code_never_count_an_order_twice() -> None:
    rounds = [coded("r1", "2026-12-01"), coded("r2", "2026-12-21")]
    sales = [sale("2026-12-20", 1, 4000), sale("2026-12-21", 2, 9000), sale("2027-03-01", 5, 1)]

    got = collabs.code_results(rounds, collabs.code_windows(rounds, 60), sales)

    assert got["r1"]["orders"] == 1 and got["r2"]["orders"] == 2
    assert got["r1"]["net_cents"] + got["r2"]["net_cents"] == 13000


def test_codes_match_whatever_their_capitals() -> None:
    rounds = [coded("r1", "2026-12-01", "Linen15")]
    got = collabs.code_results(
        rounds, collabs.code_windows(rounds, 60), [sale("2026-12-02", 3, 100, "LINEN15")]
    )

    assert got["r1"]["orders"] == 3


def test_each_store_counts_only_its_own_codes() -> None:
    rounds = [coded("r1", "2026-12-01"), coded("r2", "2026-12-01", store=OTHER_STORE)]
    sales = [sale("2026-12-02", 3, 100), sale("2026-12-02", 7, 700, store=OTHER_STORE)]

    got = collabs.code_results(rounds, collabs.code_windows(rounds, 60), sales)

    assert (got["r1"]["orders"], got["r2"]["orders"]) == (3, 7)


def test_sales_outside_the_window_do_not_count() -> None:
    rounds = [coded("r1", "2026-12-01")]
    sales = [sale("2026-11-30", 1, 1), sale("2027-01-29", 2, 2), sale("2027-01-30", 4, 4)]

    got = collabs.code_results(rounds, collabs.code_windows(rounds, 60), sales)

    assert got["r1"]["orders"] == 2


def test_a_round_without_a_code_or_a_gift_date_has_no_window() -> None:
    no_code = {**coded("r1", "2026-12-01"), "discount_code": None}
    no_gift = {"id": "r2", "store_id": STORE, "discount_code": "X1", "stages": {}}

    assert collabs.code_windows([no_code, no_gift], 60) == {}


def test_a_forgotten_creators_round_keeps_the_results_written_on_it() -> None:
    kept = {
        "id": "r1",
        "store_id": STORE,
        "kept_code_orders": 4,
        "kept_code_net_cents": 12000,
        "kept_currency": "USD",
    }

    assert collabs.code_results([kept], {}, [])["r1"] == {
        "orders": 4,
        "net_cents": 12000,
        "currency": "USD",
    }


def test_money_in_two_currencies_is_never_added() -> None:
    amounts = [
        {"net_cents": 1000, "currency": "USD"},
        {"net_cents": 500, "currency": "INR"},
        {"net_cents": 250, "currency": "USD"},
    ]

    assert collabs.money_total(amounts) == {"USD": 1250, "INR": 500}


# ------------------------------------------------------------------------- do not work with, dates
def test_a_round_whose_creator_is_marked_do_not_work_with_reminds_nothing() -> None:
    r = {**gift_round(contacted="2026-12-01"), "creator": {"do_not_work": True}}

    assert due(r, date(2026, 12, 2)) == {}
    assert due({**r, "creator": {"do_not_work": False}}, date(2026, 12, 2)) == {
        "follow_up_1": "2026-12-05"
    }


def test_a_round_whose_creator_was_forgotten_still_reminds() -> None:
    # Forget leaves the round without a creator; it is not "do not work with".
    r = {**gift_round(contacted="2026-12-01"), "creator": None}

    assert due(r, date(2026, 12, 2)) == {"follow_up_1": "2026-12-05"}


def test_a_typed_date_may_be_five_years_from_today_either_way_but_no_more() -> None:
    today = date(2026, 12, 17)
    reach = round(365.25 * collabs.DATE_RANGE_YEARS)

    assert collabs.in_date_range(today, today)
    assert collabs.in_date_range(today + timedelta(days=reach), today)
    assert collabs.in_date_range(today - timedelta(days=reach), today)
    assert not collabs.in_date_range(today + timedelta(days=reach + 1), today)
    assert not collabs.in_date_range(today - timedelta(days=reach + 1), today)
    assert not collabs.in_date_range(date(2, 12, 1), today), "a year typed half-way"

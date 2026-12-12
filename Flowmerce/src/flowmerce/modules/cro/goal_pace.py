"""This week's and this month's pace against the store's monthly revenue goal (managers' request,
10 Dec 2026; behind CRO_GOAL_PACE).

The monthly goal (cro/goals.py) is split over the month's days by how sales usually fall, then
added up per Monday-to-Sunday week. Each day's share of its month comes from the store's own
Shopify sales (total sales, the figure the goal bar already uses), in this order:
  1. "last_year": the same month a year ago, each day matched to the day 364 days earlier (the same
     weekday), when that month was fully trading (sales on at least MIN_TRADING_SHARE of its days);
  2. "weekdays": each weekday's usual sales over the last WEEKDAY_WEEKS complete weeks, when at
     least MIN_WEEKDAY_WEEKS of them had sales;
  3. "even": otherwise the goal is spread evenly over the days, and the screen says there is too
     little history to do better. No figure is invented.
A week that crosses two months takes each day's target from its own month (the goal is the same
number every month).

Only complete days are compared (through yesterday), so the pace does not jump at midnight. The
projected month end is sales so far divided by the usual share of the month already passed; it is
hidden until MIN_SHARE_FOR_PROJECTION of the month's usual sales have passed, because an early
guess swings too much.

Pure: `today` (the store's local date) and the daily sales are passed in. Money is in cents inside
and rounded once, on the way out (dollars with cents, like every other CRO figure).

Errors: nothing here reads or fails; the service decides what happens when the sales report cannot
be read (the card says so and the plain month bar stays).
"""

from __future__ import annotations

from calendar import monthrange
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Any

LAST_YEAR = timedelta(days=364)  # 52 weeks: the same weekday a year back
MIN_TRADING_SHARE = 0.8  # last year's month counts only if it had sales on 80% of its days
WEEKDAY_WEEKS = 12  # weekday pattern from the last 12 complete weeks
MIN_WEEKDAY_WEEKS = 8  # ...of which at least 8 had sales
MIN_SHARE_FOR_PROJECTION = 0.2  # no month-end projection before 20% of the usual month is in

DailySales = Mapping[date, int]  # store-local day -> total sales in cents (a day read = a key)


def history_start(today: date) -> date:
    """The first day the pace needs: last year's copy of the earliest month this week touches."""
    monday = today - timedelta(days=today.weekday())
    return monday.replace(day=1) - LAST_YEAR


def pace(goal_cents: int, sales: DailySales, today: date) -> dict[str, Any]:
    """This week's and this month's target, sales and gap through yesterday, the projected month
    end, and how the days were weighted."""
    shares, method = _shares_for(_months_of(_week_days(today) + _month_days(today)), sales, today)
    week = _period(_week_days(today), goal_cents, shares, sales, today)
    month = _period(_month_days(today), goal_cents, shares, sales, today)
    return {
        "method": method,
        "compared_through": (today - timedelta(days=1)).isoformat(),
        "week": week,
        "month": month,
        "projected_month_end": _projection(shares, sales, today),
        "min_share_for_projection": round(MIN_SHARE_FOR_PROJECTION * 100),
    }


# ------------------------------------------------------------------------------------ periods
def _week_days(today: date) -> list[date]:
    monday = today - timedelta(days=today.weekday())
    return [monday + timedelta(days=i) for i in range(7)]


def _month_days(day: date) -> list[date]:
    first = day.replace(day=1)
    return [first + timedelta(days=i) for i in range(monthrange(day.year, day.month)[1])]


def _months_of(days: Iterable[date]) -> list[date]:
    """The first day of each month the days fall in, in order."""
    return sorted({d.replace(day=1) for d in days})


def _period(
    days: list[date], goal_cents: int, shares: dict[date, float], sales: DailySales, today: date
) -> dict[str, Any]:
    done = [d for d in days if d < today]
    target = sum(goal_cents * shares[d] for d in days)
    target_so_far = sum(goal_cents * shares[d] for d in done)
    sold = sum(sales.get(d, 0) for d in done)
    gap = sold - target_so_far
    return {
        "from": days[0].isoformat(),
        "to": days[-1].isoformat(),
        "complete_days": len(done),
        "days": len(days),
        "target": _dollars(target),
        "target_so_far": _dollars(target_so_far),
        "sales_so_far": _dollars(sold),
        "state": _state(done, gap),
        "gap": _dollars(abs(gap)),
    }


def _state(done: list[date], gap: float) -> str:
    """'not_started' before the first complete day, else 'on_pace' or 'behind'."""
    if not done:
        return "not_started"
    return "on_pace" if round(gap) >= 0 else "behind"


def _projection(shares: dict[date, float], sales: DailySales, today: date) -> float | None:
    """Sales so far this month divided by the usual share of the month passed; None too early."""
    done = [d for d in _month_days(today) if d < today]
    passed = sum(shares[d] for d in done)
    if passed < MIN_SHARE_FOR_PROJECTION:
        return None
    return _dollars(sum(sales.get(d, 0) for d in done) / passed)


def _dollars(cents: float) -> float:
    return round(cents) / 100


# ------------------------------------------------------------------------------------- shares
def _shares_for(
    months: list[date], sales: DailySales, today: date
) -> tuple[dict[date, float], str]:
    """Each day's share of its own month. One method for all months shown, the best that every
    month has, so a week across two months is not weighted two different ways."""
    for name, method in _METHODS:
        found = [method(m, sales, today) for m in months]
        if all(found):
            return {d: s for one in found for d, s in one.items()}, name
    return {d: 1 / len(_month_days(m)) for m in months for d in _month_days(m)}, "even"


def _last_year_shares(month: date, sales: DailySales, today: date) -> dict[date, float]:
    """Shares from the same days 52 weeks back; empty when that month was not fully trading."""
    days = _month_days(month)
    back = [d - LAST_YEAR for d in days]
    if any(b not in sales for b in back) or not _trading(back, sales):
        return {}
    total = sum(sales[b] for b in back)
    return {d: sales[d - LAST_YEAR] / total for d in days}


def _trading(days: list[date], sales: DailySales) -> bool:
    return sum(1 for d in days if sales[d] > 0) >= MIN_TRADING_SHARE * len(days)


def _weekday_shares(month: date, sales: DailySales, today: date) -> dict[date, float]:
    """Shares from each weekday's usual sales over the last complete weeks; empty when fewer than
    MIN_WEEKDAY_WEEKS of them had sales."""
    usual = _usual_by_weekday(sales, today)
    if not usual:
        return {}
    days = _month_days(month)
    total = sum(usual[d.weekday()] for d in days)
    return {d: usual[d.weekday()] / total for d in days}


def _usual_by_weekday(sales: DailySales, today: date) -> dict[int, float]:
    """Mean sales per weekday (0 = Monday) over the WEEKDAY_WEEKS weeks before this one."""
    this_monday = today - timedelta(days=today.weekday())
    weeks = [
        [this_monday - timedelta(weeks=w) + timedelta(days=i) for i in range(7)]
        for w in range(1, WEEKDAY_WEEKS + 1)
    ]
    trading = [wk for wk in weeks if _week_traded(wk, sales)]
    if len(trading) < MIN_WEEKDAY_WEEKS:
        return {}
    return {i: sum(sales[wk[i]] for wk in trading) / len(trading) for i in range(7)}


def _week_traded(week: list[date], sales: DailySales) -> bool:
    """Every day of the week was read, and the week had sales."""
    return all(d in sales for d in week) and sum(sales[d] for d in week) > 0


_METHODS = (("last_year", _last_year_shares), ("weekdays", _weekday_shares))  # best first

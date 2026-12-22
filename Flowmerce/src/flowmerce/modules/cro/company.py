"""Home's summary (GET /api/cro/home-period): one store or both stores added, for a period.

Home is one dashboard for All, Ridhi and CPC (owner, 2026-11-27; layout "A · Bento" chosen the same
day from design-mockups/home-ceo/). It shows a period (today, yesterday, the last 7 or 30 complete
days, or the month to date) against the period just before it. This module reads each store's own
CRO reports (the functions the CRO page uses: overview, sales breakdown, sales trend, conversion)
and its monthly goal, and for both stores adds them up:

  * counts and money are added: orders, sales, visits (sessions), completed checkouts, goals;
  * rates are worked out again from the sums, never averaged: conversion = completed checkouts /
    visits, average order = sales / orders, revenue per visit = sales / visits;
  * the too-early rule is judged on the totals (20 orders, 500 visits);
  * each store counts its days in its own time zone, as on the CRO page; a day is only shown when
    every store has reached it, and both stores use the earlier store's "today".

For one store the CRO page's own figures are returned unchanged.

The shopper journey (`journey` and `seen`; owner, 19 Dec 2026, docs/plans/cro-overview-home-meta.md)
is the CRO Overview's: sessions, add to cart, checkout and purchases of the period's complete days,
from the conversion report already read here, and how often the store was shown in Google search and
Meta ads. Error strategy: a source of showings that cannot be read shows as not read (logged by
service.journey_seen) and the other steps stay; a period of only today has no journey, because
Shopify reports sessions for complete days only.
"""

from __future__ import annotations

import calendar
import logging
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from typing import Any

from . import conversion, goals, service
from .config import MIN_ORDERS_FOR_COMPARISON, MIN_SESSIONS_FOR_COMPARISON
from .periods import metric_block
from .shopify import AnalyticsError
from .traffic import rate

log = logging.getLogger(__name__)

BRANDS = ("ridhi", "cpc")
PERIODS = ("today", "yesterday", "7d", "30d", "mtd")
CHART_DAYS = 14  # the sales chart shows at least 14 days, ending on the period's last day
HISTORY_DAYS = 28  # conversion history behind the conversion tile's usual band
STEPS = ("sessions", "added_to_cart", "reached_checkout", "completed_checkout")  # the journey


def _num(v: Any) -> float:
    return float(v or 0)


def _ratio(a: float | None, b: float | None, scale: float = 1.0) -> float | None:
    """a / b (times `scale`) to 2 decimals, or None when either is missing or b is 0."""
    if a is None or not b:
        return None
    return round(a / b * scale, 2)


def period_range(
    period: str, today: date, span: tuple[date, date] | None = None
) -> tuple[date, date]:
    """The first and last day of a period, in store days: today; yesterday; the last 7 or 30
    complete days (yesterday back); the month to date (today included); or `span` for a custom
    period (a day, week or month picked on Home's strip, checked by home_period)."""
    if period == "custom" and span is not None:
        return span
    if period == "today":
        return today, today
    if period == "yesterday":
        y = today - timedelta(days=1)
        return y, y
    if period in ("7d", "30d"):
        n = 7 if period == "7d" else 30
        return today - timedelta(days=n), today - timedelta(days=1)
    if period == "mtd":
        return today.replace(day=1), today
    raise service.InputError(f"period must be one of {', '.join(PERIODS)}")


def store_days(
    trend: Sequence[dict[str, Any]], conv: Sequence[dict[str, Any]]
) -> list[dict[str, Any]]:
    """One store's days: orders and sales from its sales trend, with visits, completed checkouts
    and conversion from its conversion report (None for a day Shopify has not reported, such as
    today), and the day's average order."""
    by_date = {r["date"]: r for r in conv}
    out: list[dict[str, Any]] = []
    for r in trend:
        c = by_date.get(r["date"])
        revenue = round(_num(r.get("revenue")), 2)
        orders = int(r["orders"] or 0)
        out.append(
            {
                "date": r["date"],
                "orders": orders,
                "revenue": revenue,
                "net": round(_num(r.get("net")), 2),
                "aov": _ratio(revenue, orders),
                "sessions": int(c["sessions"]) if c else None,
                "completed_checkout": int(c["completed_checkout"]) if c else None,
                "conversion_rate": c.get("conversion_rate") if c else None,
            }
        )
    return out


def combine_days(stores: Sequence[Sequence[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Every store's days added up by date: only dates every store has, visits only when every
    store has them, and conversion and average order worked out again from the sums."""
    by_date: dict[str, list[dict[str, Any]]] = {}
    for days in stores:
        for d in days:
            by_date.setdefault(d["date"], []).append(d)
    out: list[dict[str, Any]] = []
    for day in sorted(by_date):
        rows = by_date[day]
        if len(rows) != len(stores):
            continue
        visits = all(r.get("sessions") is not None for r in rows)
        sessions = sum(int(r["sessions"]) for r in rows) if visits else None
        done = sum(int(r.get("completed_checkout") or 0) for r in rows) if visits else None
        orders = sum(int(r["orders"]) for r in rows)
        revenue = round(sum(_num(r.get("revenue")) for r in rows), 2)
        out.append(
            {
                "date": day,
                "orders": orders,
                "revenue": revenue,
                "net": round(sum(_num(r.get("net")) for r in rows), 2),
                "aov": _ratio(revenue, orders),
                "sessions": sessions,
                "completed_checkout": done,
                "conversion_rate": _ratio(done, sessions, 100) if visits else None,
            }
        )
    return out


def combine_series(stores: Sequence[Sequence[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Sales trend rows (date, orders, revenue, net) of several stores added up by position; the
    stores' series cover the same days, so the first store's dates are kept."""
    if not stores or any(len(s) != len(stores[0]) for s in stores):
        return []
    return [
        {
            "date": rows[0]["date"],
            "orders": sum(int(r["orders"] or 0) for r in rows),
            "revenue": round(sum(_num(r.get("revenue")) for r in rows), 2),
            "net": round(sum(_num(r.get("net")) for r in rows), 2),
        }
        for rows in zip(*stores, strict=True)
    ]


def _added(blocks: Sequence[dict[str, Any]]) -> tuple[float | None, float | None]:
    """The sum of the blocks' values and of their comparison values (None if any is missing)."""

    def total(key: str) -> float | None:
        vals: list[Any] = [b.get(key) for b in blocks]
        if any(v is None for v in vals):
            return None
        return round(sum(_num(v) for v in vals), 2)

    return total("value"), total("baseline_value")


def _visits(days: Sequence[dict[str, Any]], first: date, last: date) -> tuple[int, int]:
    """Visits and completed checkouts of the reported days from `first` to `last`."""
    picked = [
        d
        for d in days
        if first.isoformat() <= d["date"] <= last.isoformat() and d.get("sessions") is not None
    ]
    return sum(int(d["sessions"]) for d in picked), sum(
        int(d.get("completed_checkout") or 0) for d in picked
    )


def journey_steps(
    stores: Sequence[Sequence[dict[str, Any]]], first: date, last: date
) -> dict[str, Any] | None:
    """The shopper journey from `first` to `last`, from each store's daily visits (the conversion
    report's `trend`): sessions, carts, checkouts and purchases added up, and the conversion rate
    from the sums. Only days every store has reported count, as in combine_days. None when there is
    no such day (a period of only today) or nobody came (pure)."""
    span = (first.isoformat(), last.isoformat())
    by_day = [{r["date"]: r for r in rows if span[0] <= r["date"] <= span[1]} for rows in stores]
    days = sorted(set.intersection(*(set(d) for d in by_day)))
    rows = [d[k] for d in by_day for k in days]
    sums = {k: sum(int(r[k]) for r in rows) for k in STEPS}
    if not sums["sessions"]:
        return None
    return {
        "from": days[0],
        "to": days[-1],
        **sums,
        "conversion_rate": _ratio(sums["completed_checkout"], sums["sessions"], 100),
    }


def combine_seen(stores: Sequence[dict[str, Any] | None]) -> dict[str, Any] | None:
    """Several stores' Impressions figures (service.journey_seen) as one. A source counts only when
    it was read for every store and, for Google, when its figures have come in for every store (none
    yet: `search_to` is set and there are no showings), so one store's showings never pass for both;
    Google reaches as far as the store that is furthest behind. None when a store has none
    (a period of only today)."""
    parts = [s for s in stores if s is not None]
    if not parts or len(parts) != len(stores):
        return None
    if len(parts) == 1:
        return parts[0]
    sources = []
    for same in zip(*(s["sources"] for s in parts), strict=True):
        read = all(x["read"] for x in same)
        late = same[0]["key"] == "search" and any(
            s["search_to"] and not x["impressions"] for s, x in zip(parts, same, strict=True)
        )
        both = read and not late
        sources.append(
            {
                "key": same[0]["key"],
                "read": read,
                "impressions": sum(x["impressions"] for x in same) if both else 0,
                "clicks": sum(x["clicks"] for x in same) if both else 0,
            }
        )
    counted = [x for x in sources if x["read"]]
    shown = sum(x["impressions"] for x in counted)
    clicked = sum(x["clicks"] for x in counted)
    return {
        "impressions": shown if counted else None,
        "clicks": clicked if counted else None,
        "click_rate": rate(clicked, shown),
        "sources": sources,
        "search_pages": "all" if all(s["search_pages"] == "all" for s in parts) else "blogs",
        "search_to": min((s["search_to"] for s in parts if s["search_to"]), default=None),
    }


def combine_metrics(
    parts: Sequence[dict[str, Any]],
    days: Sequence[dict[str, Any]],
    current: tuple[date, date],
    previous: tuple[date, date],
    partial: bool,
) -> dict[str, Any]:
    """The overview's KPI blocks for several stores (`parts`: each store's overview `metrics`).
    Conversion and visits come from the added `days` (combine_days) of the `current` period and the
    `previous` one; today has no visits yet, and revenue per visit is left out while the period
    reaches today (`partial`), as on the CRO page."""
    label = str(parts[0]["orders"]["baseline_label"])
    orders, orders_b = _added([p["orders"] for p in parts])
    revenue, revenue_b = _added([p["revenue"] for p in parts])
    early = (orders or 0) < MIN_ORDERS_FOR_COMPARISON
    out: dict[str, Any] = {
        "orders": metric_block(orders, orders_b, early, label, 1),
        "revenue": metric_block(revenue, revenue_b, early, label),
        "aov": metric_block(_ratio(revenue, orders), _ratio(revenue_b, orders_b), early, label),
    }
    sessions, done = _visits(days, *current)
    base_sessions, base_done = _visits(days, *previous)
    if not sessions:
        out["conversion_rate"] = {
            **metric_block(None, None, True, label),
            "sessions": None,
            "base_label": "Shopify reports sessions for complete days only",
        }
        return out
    early_s = sessions < MIN_SESSIONS_FOR_COMPARISON
    base_s = base_sessions or None
    out["conversion_rate"] = {
        **metric_block(_ratio(done, sessions, 100), _ratio(base_done, base_s, 100), early_s, label),
        "sessions": sessions,
        "baseline_sessions": base_s,
        "base_label": f"{int(orders or 0)} orders from {sessions:,} sessions",
    }
    out["sessions"] = metric_block(sessions, base_s, early_s, label, 1)
    if not partial:
        out["revenue_per_session"] = metric_block(
            _ratio(revenue, sessions), _ratio(revenue_b, base_s), early_s, label
        )
    return out


def combine_breakdown(parts: Sequence[dict[str, Any]], too_early: bool) -> dict[str, Any]:
    """The sales breakdown (gross, discounts, returns, net, shipping, tax, total) of several stores,
    each line added up with its comparison. `too_early` comes from the added orders."""
    first = parts[0]
    label = str(first.get("baseline_label") or "")
    rows = []
    for row in first["rows"]:
        same = [next(r for r in p["rows"] if r["key"] == row["key"]) for p in parts]
        value, base = _added(same)
        block = metric_block(value, base, too_early, label)
        rows.append({"key": row["key"], "label": row["label"], **block})
    return {"rows": rows, "baseline_label": label, "too_early": too_early}


def month_goal(
    goal_values: Sequence[float], month_sales: Sequence[float | None], today: date
) -> dict[str, Any] | None:
    """The month's sales goal (the stores' goals added) against the month's sales so far, and the
    pace: sales so far against the goal's share for the days gone (today counted). None when a
    store has no goal (a partial goal would look reached too early) or its sales are unknown."""
    if not goal_values or any(g <= 0 for g in goal_values) or any(s is None for s in month_sales):
        return None
    goal = round(sum(goal_values), 2)
    sales = round(sum(_num(s) for s in month_sales), 2)
    days = calendar.monthrange(today.year, today.month)[1]
    expected = goal * today.day / days
    return {
        "month": today.strftime("%B"),
        "goal": goal,
        "sales": sales,
        "pct": round(sales / goal * 100, 1),
        "pace_pct": round(sales / expected * 100, 1) if expected else None,
        "day": today.day,
        "days": days,
    }


def chart_start(period: str, first: date, last: date) -> date:
    """First day of Home's sales chart. A week or month picked on the strip ("custom") is drawn
    exactly (owner, 7 Dec 2026: the tiles change the charts below); a preset, or one picked day,
    shows at least CHART_DAYS days."""
    n = (last - first).days + 1
    if period == "custom" and n >= 2:
        return first
    return last - timedelta(days=max(CHART_DAYS, n) - 1)


def _read(
    brand: str, period: str, today: date, picked: tuple[date, date] | None = None
) -> dict[str, Any]:
    """One store's reports for Home: the period against the one before, the chart's days (and the
    days before them), the daily visits behind the conversion band, and the month so far."""
    first, last = period_range(period, today, picked)
    n = (last - first).days + 1
    chart_first = chart_start(period, first, last)
    prev_first = first - timedelta(days=n)
    span_first = min(last - timedelta(days=HISTORY_DAYS - 1), chart_first, prev_first)

    def rq(a: date, b: date, compare: str) -> service.RangeQuery:
        return service.RangeQuery(frm=a.isoformat(), to=b.isoformat(), compare=compare)

    def conversion() -> dict[str, Any]:
        try:
            return service.conversion_trend(brand, rq(span_first, last, "none"))
        except AnalyticsError as e:
            return {"trend": [], "error": {"state": e.state, "message": e.message}}

    def seen() -> dict[str, Any] | None:
        reported = min(last, today - timedelta(days=1))  # complete days, as the journey's steps
        if reported < first:
            return None
        try:
            return service.journey_seen(brand, rq(first, reported, "none"))
        except Exception as e:  # noqa: BLE001 - Home keeps its sales when showings cannot be read
            log.warning("Home journey: impressions for %s could not be read: %s", brand, e)
            return None

    month_first = today.replace(day=1)
    calls: list[Callable[[], Any]] = [
        lambda: service.overview(brand, rq(first, last, "previous")),
        lambda: service.sales_breakdown(brand, rq(first, last, "previous")),
        lambda: service.sales_trend(brand, rq(chart_first, last, "previous")),
        lambda: service.sales_trend(brand, rq(span_first, last, "none")),
        conversion,
        lambda: (
            service.overview(brand, rq(month_first, today, "none")) if period != "mtd" else None
        ),
        lambda: goals.goal(brand),
        seen,
    ]
    overview, breakdown, chart, span, conv, month, goal, shown = service._together(*calls)
    month = month or overview
    return {
        "brand": brand,
        "overview": overview,
        "breakdown": breakdown,
        "chart": {"current": chart["current"], "previous": chart["previous"]},
        "days": store_days(span["current"], conv.get("trend") or []),
        "month_sales": month["metrics"]["revenue"]["value"],
        "goal": float(goal.get("monthly_revenue") or 0),
        "cvr_error": overview.get("cvr_error") or conv.get("error"),
        "visits": conv.get("trend") or [],
        "seen": shown,
        "range": (first, last),
    }


def _custom_span(frm: str | None, to: str | None, today: date) -> tuple[date, date]:
    """A custom period's days: both dates given, in order, not after today, at most 366 days."""
    try:
        first, last = date.fromisoformat(frm or ""), date.fromisoformat(to or "")
    except ValueError:
        raise service.InputError("A custom period needs from and to as YYYY-MM-DD.") from None
    if first > last or last > today:
        raise service.InputError("Pick days in order, ending today at the latest.")
    if (last - first).days + 1 > 366:
        raise service.InputError("Pick at most 366 days.")
    return first, last


def home_period(
    brand: str | None, period: str | None, frm: str | None = None, to: str | None = None
) -> dict[str, Any]:
    """Home for one store (`brand`) or both (`brand` None) for a period (default: yesterday), or
    for any days `frm`..`to` with period "custom" (a tile of Home's strip, owner 7 Dec 2026):
    the KPI blocks against the period before, the sales breakdown, the sales chart (at least 14
    days, with the days before them), the daily figures behind the small tiles, each brand's share
    of sales (both stores) and the month's goal. The module docstring says how stores are added."""
    period = period or "yesterday"
    if period not in (*PERIODS, "custom"):
        raise service.InputError(f"period must be one of {', '.join(PERIODS)} or custom")
    brands = [brand] if brand else list(BRANDS)
    ctx = {b: service._ctx(b) for b in brands}  # an unknown brand is an InputError
    today = min(service._today(tz, now) for _, tz, now in ctx.values())
    picked = _custom_span(frm, to, today) if period == "custom" else None
    parts = service._together(*(lambda b=b: _read(b, period, today, picked) for b in brands))
    first, last = parts[0]["range"]
    n = (last - first).days + 1
    partial = last == today
    if len(parts) == 1:
        p = parts[0]
        metrics, breakdown, days = p["overview"]["metrics"], p["breakdown"], p["days"]
        chart = p["chart"]
        by_brand: list[dict[str, Any]] = []
    else:
        days = combine_days([p["days"] for p in parts])
        metrics = combine_metrics(
            [p["overview"]["metrics"] for p in parts],
            days,
            (first, last),
            (first - timedelta(days=n), first - timedelta(days=1)),
            partial,
        )
        breakdown = combine_breakdown(
            [p["breakdown"] for p in parts],
            (metrics["orders"]["value"] or 0) < MIN_ORDERS_FOR_COMPARISON,
        )
        chart = {
            "current": combine_series([p["chart"]["current"] for p in parts]),
            "previous": combine_series([p["chart"]["previous"] for p in parts]),
        }
        total = _num(metrics["revenue"]["value"])
        by_brand = [
            {
                "brand": p["brand"],
                "revenue": p["overview"]["metrics"]["revenue"]["value"],
                "orders": p["overview"]["metrics"]["orders"]["value"],
                "share": _ratio(_num(p["overview"]["metrics"]["revenue"]["value"]), total, 100),
            }
            for p in parts
        ]
    last_orders = [p["overview"]["health"].get("last_order_at") for p in parts]
    synced = [(p["overview"].get("order_data") or {}).get("last_run_at") for p in parts]
    first_part = parts[0]["overview"]
    return {
        "brands": brands,
        "period": period,
        "from": first.isoformat(),
        "to": last.isoformat(),
        "today": today.isoformat(),
        "is_partial": partial,
        "period_label": first_part.get("period_label"),
        "baseline_label": metrics["orders"]["baseline_label"],
        "timezone": first_part.get("timezone") if len(parts) == 1 else None,
        "metrics": metrics,
        "breakdown": {
            "rows": breakdown["rows"],
            "baseline_label": breakdown.get("baseline_label"),
            "too_early": breakdown.get("too_early"),
        },
        "chart": chart,
        "days": days,
        "journey": journey_steps([p["visits"] for p in parts], first, last),
        "seen": combine_seen([p["seen"] for p in parts]),
        "by_brand": by_brand,
        "goal": month_goal([p["goal"] for p in parts], [p["month_sales"] for p in parts], today),
        "last_order_at": max((x for x in last_orders if x), default=None),
        "orders_synced_at": min((x for x in synced if x), default=None),
        "cvr_error": next((p["cvr_error"] for p in parts if p["cvr_error"]), None),
    }


STRIP_UNITS = ("day", "week", "month")


def strip_range(unit: str, today: date) -> tuple[date, date]:
    """The days Home's strip reads, ending today: 14 days; 13 weeks, Sunday to Saturday as in
    Shopify (12 shown, one more so the first has a week before it); or 12 months (a 13th would pass
    the 366-day limit)."""
    if unit == "week":
        sunday = today - timedelta(days=(today.weekday() + 1) % 7)
        return sunday - timedelta(weeks=12), today
    if unit == "month":
        months = today.year * 12 + today.month - 1 - 11
        return date(months // 12, months % 12 + 1, 1), today
    return today - timedelta(days=13), today


def _daily_visits(store: str, first: date, last: date, today: date) -> list[dict[str, Any]]:
    """Shopify's sessions and completed checkouts for each complete day, or none when Shopify
    analytics cannot be read (logged; the strip then shows visits as not reported)."""
    try:
        return conversion.daily_between(store, first, last, today)
    except AnalyticsError as e:
        log.warning("Home strip: visits for %s could not be read: %s", store, e)
        return []


def home_strip(brand: str | None, unit: str | None) -> dict[str, Any]:
    """Home's strip by day, week or month (owner, 7 Dec 2026): one store's days, or both stores'
    added up, ending today (orders, sales, visits and conversion a day). The page groups them into
    weeks or months; nothing else is worked out here.

    Visits are read as Shopify's daily sessions only, not the CRO page's full conversion report:
    that also asks for a year's split by device, which the strip never shows, and on All six
    year-long ShopifyQL queries at once got CPC throttled (measured 7 Dec 2026 on the
    local app, All, first read: 24 s before, 6 s after). Failures: sales fail loudly; visits
    Shopify cannot give fall back to "not reported" (logged), as on Home's tiles."""
    unit = unit or "day"
    if unit not in STRIP_UNITS:
        raise service.InputError(f"unit must be one of {', '.join(STRIP_UNITS)}")
    brands = [brand] if brand else list(BRANDS)
    ctx = {b: service._ctx(b) for b in brands}  # an unknown brand is an InputError
    today = min(service._today(tz, now) for _, tz, now in ctx.values())
    first, last = strip_range(unit, today)
    rq = service.RangeQuery(frm=first.isoformat(), to=last.isoformat(), compare="none")

    def one(b: str) -> list[dict[str, Any]]:
        trend = service.sales_trend(b, rq)
        return store_days(trend["current"], _daily_visits(ctx[b][0], first, last, today))

    parts = service._together(*(lambda b=b: one(b) for b in brands))
    return {
        "brands": brands,
        "unit": unit,
        "from": first.isoformat(),
        "to": last.isoformat(),
        "today": today.isoformat(),
        "days": parts[0] if len(parts) == 1 else combine_days(parts),
    }

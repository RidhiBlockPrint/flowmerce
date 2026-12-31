"""What each CRO page asks for, put together from the order snapshot, ShopifyQL and the cro tables.

Every function takes a brand id ('ridhi' or 'cpc'). Input checks live here so the routes stay thin;
a bad value raises InputError with a message the page can show.
"""

from __future__ import annotations

import functools
import logging
import sqlite3
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ..shipping.supabase import SupabaseError
from . import (
    ads_landing,
    alarms,
    attention,
    baskets,
    brief,
    checkout_why,
    conversion,
    data,
    decisions,
    designs,
    drop_cards,
    drop_funnel,
    experiments,
    goal_pace,
    goals,
    journey,
    landing,
    landing_detail,
    metrics,
    page_changes,
    page_clicks,
    payment_failures,
    payments,
    playbook,
    priority,
    promo_codes,
    recommendations,
    search_pages,
    set_aside,
    shopify,
    speed_benchmark,
    speed_tests,
    store_gaps,
    tap_checks,
    task_data,
    tasks,
    traffic,
)
from . import customers as customers_mod
from . import products as products_mod
from . import site_health as site_health_mod
from .config import (
    BRAND_STORE,
    MIN_ORDERS_FOR_COMPARISON,
    MIN_SESSIONS_FOR_COMPARISON,
    cro_client,
    cro_config,
    decisions_on,
    free_shipping_threshold,
    is_new_db,
    store_for,
    team_tasks_on,
)
from .metrics import SalesReport
from .periods import (
    Plan,
    RangeError,
    days_window,
    metric_block,
    parse_day,
    plan,
    range_plan,
)
from .shopify import AnalyticsError

log = logging.getLogger(__name__)
# Reads one answer needs are made at the same time. Some tasks here wait on more reads from this
# same pool (Home's per-store read, Drop points' stored behaviour); _together keeps that from
# freezing it. A page asks ~17 answers at once, so the pool is large enough that one answer's reads
# rarely queue behind another's.
_pool = ThreadPoolExecutor(max_workers=24, thread_name_prefix="cro-read")
# Shopify reads started early so a later call finds them cached or in flight (conversion.run shares
# one read between callers). Tasks here never use _pool.
_prefetch_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="cro-prefetch")


def _prefetch(fn: Callable[[], Any]) -> None:
    """Start a Shopify read in the background; its errors surface when the real call repeats it."""

    def quiet() -> None:
        try:
            fn()
        except Exception:  # noqa: BLE001, S110 - the real call raises and explains it
            pass

    _prefetch_pool.submit(quiet)


def _together(*calls: Callable[[], Any]) -> list[Any]:
    """Run the calls at the same time; results in order (the first error is raised).

    A call no worker has started yet is taken back and run by the thread that waits for it, so a
    call on the pool that waits on other calls (Home's per-store read, Drop points' stored
    behaviour) never waits on one queued behind it. Waiting with `f.result()` alone could freeze
    every CRO page and Home: with 16 people opening Home on All at once, all 24 workers waited on
    reads none of them could start (shown with the tests' fake reads, 11 Dec 2026)."""
    futures = [_pool.submit(f) for f in calls]
    return [f() if fut.cancel() else fut.result() for fut, f in zip(futures, calls, strict=True)]


# Page reads, kept for data.READ_CACHE_SECONDS and forgotten on every write (see data.recent).
def _sync_state(store: str) -> dict[str, Any] | None:
    return data.recent(("sync_state", store), lambda: data.sync_state(store))


def _alarms_enabled(store: str) -> bool:
    return data.recent(("alarms_enabled", store), lambda: data.alarms_enabled(store))


def _rules(store: str) -> list[dict[str, Any]]:
    return data.recent(("alarm_rules", store), lambda: data.alarm_rules(store))


def _alerts(store: str, limit: int) -> list[dict[str, Any]]:
    return data.recent(("alerts", store, str(limit)), lambda: data.alerts(store, limit))


AREAS = ("theme", "app", "price", "promo", "ad", "other")
KINDS = ("cvr_drop", "no_product_orders")


class InputError(ValueError):
    """A request value that cannot be used; the message says why."""


def store_timezone(store: str) -> ZoneInfo:
    """The store's timezone, from the database (`flowmerce.store`); UTC when it cannot be read."""
    return data.store_zone(store)


def today_for(store: str) -> date:
    """The store's current local date."""
    return datetime.now(UTC).astimezone(store_timezone(store)).date()


def _ctx(brand: str) -> tuple[str, ZoneInfo, datetime]:
    try:
        store = store_for(brand)
    except ValueError as e:
        raise InputError(str(e)) from None
    return store, store_timezone(store), datetime.now(UTC)


ANSWER_SECONDS = 300.0  # a page answer is kept 5 minutes; every CRO write and every sync forget it


def _kept[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    """Keep a page answer for ANSWER_SECONDS per store and arguments (data.recent): on the hosted
    server each answer is rebuilt from the order copy and Shopify in 1-3 s (2 Dec 2026), and pages,
    Home, the brief and the AI advice ask for the same ones. Callers only read the answer (checked
    2 Dec 2026: no caller changes it), so one copy is shared."""

    @functools.wraps(fn)
    def run(*args: P.args, **kwargs: P.kwargs) -> R:
        store = _ctx(str(args[0]) if args else str(kwargs["brand"]))[0]
        key = ("answer", store, fn.__name__, repr(args[1:]), repr(sorted(kwargs.items())))
        return data.recent(key, lambda: fn(*args, **kwargs), ANSWER_SECONDS)

    return run


def _today(tz: ZoneInfo, now: datetime) -> date:
    return now.astimezone(tz).date()


def order_data_state(row: dict[str, Any] | None) -> dict[str, Any]:
    """How complete CRO's order copy is, from the store's cro.sync_state row (pure).

    The first load is complete once a sync has finished (last_run_at) and saved a cursor. Until then
    the order figures only cover part of the period, and the pages say so."""
    row = row or {}
    complete = bool(row.get("cursor")) and bool(row.get("last_run_at"))
    if complete and row.get("last_status") == "failed":
        note = "The last order sync failed; figures may be behind: " + str(
            row.get("last_error") or ""
        )
    elif complete:
        note = ""
    elif row.get("running_since"):
        note = "The first order load is still running; order figures are incomplete."
    else:
        note = "The first order load has not finished yet; order figures are incomplete."
    return {
        "first_load_complete": complete,
        "running": bool(row.get("running_since")),
        "last_status": row.get("last_status"),
        "last_run_at": row.get("last_run_at"),
        "synced_up_to": row.get("cursor"),
        "note": note[:400],
    }


def _order_data(store: str, state: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        **order_data_state(state if state is not None else _sync_state(store)),
        "available_from": data.first_order_day(store),
    }


# ------------------------------------------------------------------------------------------
# periods
@dataclass(frozen=True)
class RangeQuery:
    """What the page asked for: a calendar range (`frm`/`to`, YYYY-MM-DD, store-local days) with a
    comparison, or one of the named periods when no range is given."""

    frm: str | None = None
    to: str | None = None
    compare: str = ""
    period: str = "yesterday"
    last: int | None = None  # "the last N days" when no range is given
    last_includes_today: bool = True
    compare_from: str | None = None  # the first day of a custom comparison (compare='custom')


def _plan(brand: str, rq: RangeQuery) -> tuple[str, ZoneInfo, datetime, Plan]:
    store, tz, now = _ctx(brand)
    try:
        start, end = parse_day(rq.frm), parse_day(rq.to)
        if start or end:
            first = start or end
            last = end or start
            assert first is not None and last is not None  # noqa: S101 - narrowed above
            p = range_plan(first, last, rq.compare, tz, now, parse_day(rq.compare_from))
        elif rq.last:
            today = _today(tz, now)
            last = today if rq.last_includes_today else today - timedelta(days=1)
            p = range_plan(last - timedelta(days=rq.last - 1), last, rq.compare, tz, now)
        else:
            p = plan(rq.period, rq.compare or "4week_avg", tz, now)
    except RangeError as e:
        raise InputError(str(e)) from None
    return store, tz, now, p


def _orders_for(store: str, p: Plan) -> data.Snapshot:
    """Orders covering the plan's current and comparison windows."""
    earliest = min([p.current.start, *(w.start for w in p.baselines)])
    return data.snapshot_since(store, earliest)


def _range_info(p: Plan) -> dict[str, Any]:
    days = p.current_days
    return {
        "period": p.period,
        "period_label": p.label,
        "compare": p.compare,
        "baseline_label": p.baseline_label,
        "is_partial": p.is_partial,
        "from": days[0].isoformat() if days else None,
        "to": days[-1].isoformat() if days else None,
    }


def _sales_report(store: str, p: Plan, today: date, *, trend: bool = False) -> SalesReport | None:
    """Shopify's own sales figures (ShopifyQL `sales`) for the plan's days, or None when the order
    copy must be used instead: Shopify did not answer, or (for KPI cards and the breakdown) the
    plan reaches today, whose comparison stops at the same time of day, which a daily report
    cannot do. For the trend (`trend=True`) the complete days still use the report: today and the
    comparison days lined up with it stay on the order copy."""
    if p.is_partial and not trend:
        return None
    days = [d for d in (*p.current_days, *(d for ds in p.baseline_days for d in ds)) if d < today]
    if not days:
        return None
    try:
        report = conversion.sales_daily(store, min(days), max(days))
    except Exception as e:  # noqa: BLE001 - any failure: the order copy is shown instead
        log.warning("CRO sales report unavailable for %s: %s", store, getattr(e, "message", e))
        return None
    if p.is_partial:
        for ds in p.baseline_days:
            report.pop(ds[-1].isoformat(), None)  # cut at today's time of day: keep the order copy
    return report


# ------------------------------------------------------------------------------------------
# overview
def _cvr_block(store: str, p: Plan, orders: float, today: date) -> dict[str, Any]:
    """Conversion rate for the plan's complete days with its baseline, from ShopifyQL. Today is
    left out (Shopify reports sessions for complete days only)."""
    all_days = [*p.current_days, *(d for days in p.baseline_days for d in days)]
    rows = conversion.daily_between(store, min(all_days), max(all_days), today)
    by_day = {r["date"]: r for r in rows}

    def period_cvr(days: tuple[date, ...]) -> tuple[float | None, int]:
        picked = [by_day[d.isoformat()] for d in days if d.isoformat() in by_day]
        sessions = sum(r["sessions"] for r in picked)
        done = sum(r["completed_checkout"] for r in picked)
        return (round(done / sessions * 100, 2) if sessions else None), sessions

    value, sessions = period_cvr(p.current_days)
    bases = [(v, s) for v, s in map(period_cvr, p.baseline_days) if v is not None and s]
    base_values = [v for v, _ in bases]
    baseline = round(sum(base_values) / len(base_values), 2) if base_values else None
    base_sessions = round(sum(s for _, s in bases) / len(bases), 1) if bases else None
    block = metric_block(value, baseline, sessions < MIN_SESSIONS_FOR_COMPARISON, p.baseline_label)
    note = " (today left out)" if p.is_partial and len(p.current_days) > 1 else ""
    return {
        **block,
        "sessions": sessions or None,
        "baseline_sessions": base_sessions,
        "base_label": f"{int(orders)} orders from {sessions:,} sessions{note}"
        if sessions
        else "sessions pending",
    }


def _visit_blocks(kpis: dict[str, Any], p: Plan) -> None:
    """Add visits and revenue per visit to the KPI cards when Shopify reported sessions. Revenue per
    visit is only given for complete days: a range that reaches today has today's revenue but not
    today's visits."""
    cvr = kpis.get("conversion_rate") or {}
    sessions, base = cvr.get("sessions"), cvr.get("baseline_sessions")
    if not sessions:
        return
    early = sessions < MIN_SESSIONS_FOR_COMPARISON
    kpis["sessions"] = metric_block(sessions, base, early, p.baseline_label, 1)
    if p.is_partial:
        return
    rev = kpis["revenue"]
    value = round(float(rev["value"] or 0) / sessions, 2)
    before = (
        round(float(rev["baseline_value"]) / base, 2)
        if base and rev.get("baseline_value") is not None
        else None
    )
    kpis["revenue_per_session"] = metric_block(value, before, early, p.baseline_label)


@_kept
def overview(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """KPI cards: orders, revenue, AOV and conversion rate for the chosen range, each against its
    comparison."""
    store, tz, now, p = _plan(brand, rq)
    today = _today(tz, now)
    if not (p.is_partial and len(p.current_days) == 1):
        days = [*p.current_days, *(d for ds in p.baseline_days for d in ds)]
        _prefetch(lambda: conversion.daily_between(store, min(days), max(days), today))
    snap = _orders_for(store, p)
    report = _sales_report(store, p, today)
    kpis: dict[str, Any] = metrics.order_kpis(snap, p, report)
    cvr_error = None
    if p.is_partial and len(p.current_days) == 1:
        kpis["conversion_rate"] = {
            **metric_block(None, None, True, p.baseline_label),
            "sessions": None,
            "base_label": "Shopify reports sessions for complete days only",
        }
    else:
        try:
            kpis["conversion_rate"] = _cvr_block(
                store, p, float(kpis["orders"]["value"] or 0), _today(tz, now)
            )
        except AnalyticsError as e:
            cvr_error = {"state": e.state, "message": e.message}
            kpis["conversion_rate"] = {
                **metric_block(None, None, True, p.baseline_label),
                "sessions": None,
                "base_label": "not available",
            }
    _visit_blocks(kpis, p)
    last = metrics.last_order_at(snap)
    return {
        "brand": brand,
        **_range_info(p),
        "timezone": str(tz),
        "as_of": now.astimezone(tz).isoformat(),
        "metrics": kpis,
        "health": {"last_order_at": last.isoformat() if last else None},
        "revenue_source": "shopify_sales" if report is not None else "orders",
        "cvr_error": cvr_error,
        "data_since": snap.since.isoformat(),
        "order_data": _order_data(store),
    }


@_kept
def sales_breakdown(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Gross to total sales for the chosen range."""
    store, tz, now, p = _plan(brand, rq)
    report = _sales_report(store, p, _today(tz, now))
    return {
        "brand": brand,
        **metrics.sales_breakdown(_orders_for(store, p), p, report),
        **_range_info(p),
        "order_data": _order_data(store),
    }


@_kept
def sales_trend(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Daily orders, total and net sales of the range and of its comparison period."""
    store, tz, now, p = _plan(brand, rq)
    report = _sales_report(store, p, _today(tz, now), trend=True)
    return {
        "brand": brand,
        **metrics.range_trend(_orders_for(store, p), tz, p, report),
        **_range_info(p),
        "order_data": _order_data(store),
    }


@_kept
def order_health(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Paid / refunded / cancelled / pending orders placed in the range."""
    store, _, _, p = _plan(brand, rq)
    return {
        "brand": brand,
        **metrics.order_health_in(_orders_for(store, p), p.current),
        **_range_info(p),
        "order_data": _order_data(store),
    }


@_kept
def products(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Every product sold in the range with its performance group."""
    store, _, _, p = _plan(brand, rq)
    return {
        "brand": brand,
        **metrics.products_in(_orders_for(store, p), p.current),
        **_range_info(p),
        "days": len(p.current_days),
        "order_data": _order_data(store),
    }


# ------------------------------------------------------------------------------------------
# conversion
@_kept
def conversion_trend(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Daily funnel of the range's complete days, the range's totals and its comparison's totals."""
    store, tz, now, p = _plan(brand, rq)
    today = _today(tz, now)
    days = p.current_days
    # The four Shopify reads below go out together (they used to run one after another).
    complete_last = min(days[-1], today - timedelta(days=1))
    if p.baseline_days:
        b0, b1 = p.baseline_days[0][0], p.baseline_days[0][-1]
        _prefetch(lambda: conversion.daily_between(store, b0, b1, today))
        if complete_last >= days[0]:
            _prefetch(
                lambda: conversion.funnel_by_device(store, b0, min(b1, today - timedelta(days=1)))
            )
    if complete_last >= days[0]:
        _prefetch(lambda: conversion.funnel_by_device(store, days[0], complete_last))
    rows = conversion.daily_between(store, days[0], days[-1], today)
    base_rows = (
        conversion.daily_between(store, p.baseline_days[0][0], p.baseline_days[0][-1], today)
        if p.baseline_days
        else []
    )
    total = conversion.totals(rows)
    base = conversion.totals(base_rows) if base_rows else None

    def device_split(r: list[dict[str, Any]]) -> dict[str, Any] | None:
        if not r:
            return None
        first, last = date.fromisoformat(r[0]["date"]), date.fromisoformat(r[-1]["date"])
        return conversion.funnel_by_device(store, first, last)

    by_device = device_split(rows)
    base_by_device = device_split(base_rows) if rows else None
    change = None
    if base and base["conversion_rate"] and total["conversion_rate"] is not None:
        change = round(
            (total["conversion_rate"] - base["conversion_rate"]) / base["conversion_rate"] * 100, 2
        )
    return {
        "brand": brand,
        **_range_info(p),
        "days": len(rows),
        "trend": rows,
        "baseline_trend": base_rows,
        "total": total,
        "baseline_total": base,
        "conversion_change_pct": change,
        "funnel": by_device,
        "baseline_funnel": base_by_device,
        "today_left_out": p.is_partial,
    }


def funnel(brand: str) -> dict[str, Any]:
    """Yesterday's funnel (the most recent complete day)."""
    store, tz, now = _ctx(brand)
    rows = conversion.daily(store, _today(tz, now), 1)
    return {"brand": brand, **(rows[-1] if rows else conversion.funnel_row("", {}))}


@_kept
def segments(brand: str, dimension: str, rq: RangeQuery) -> dict[str, Any]:
    """Device or channel split of the range against its comparison (complete days only)."""
    store, tz, now, p = _plan(brand, rq)
    cur, base = _windows(p, _today(tz, now))
    try:
        return {
            "brand": brand,
            **_range_info(p),
            **conversion.segments_between(store, dimension, cur, base),
        }
    except ValueError as e:
        raise InputError(str(e)) from None


# ------------------------------------------------------------------------------------------
# traffic, landing pages, site health, checkout extras
Days = tuple[date, date]
REC_DAYS = 28  # recommendations read the last 28 complete days


def _windows(p: Plan, today: date) -> tuple[Days, Days | None]:
    """The plan's days for Shopify session reports and its first comparison's, lined up. Today is
    left out (Shopify's figures for it are not complete) unless the range is only today."""
    last = min(p.current_days[-1], today - timedelta(days=1))
    if last < p.current_days[0]:
        last = p.current_days[0]  # a range of only today: Shopify's partial figures
    base = None
    if p.baseline_days:
        shift = p.current_days[0] - p.baseline_days[0][0]
        base = (p.baseline_days[0][0], last - shift)
    return (p.current_days[0], last), base


def _window_info(cur: Days, base: Days | None) -> dict[str, Any]:
    return {
        "window": {
            "from": cur[0].isoformat(),
            "to": cur[1].isoformat(),
            "base_from": base[0].isoformat() if base else None,
            "base_to": base[1].isoformat() if base else None,
        }
    }


def _session_report(
    brand: str, rq: RangeQuery, read: Callable[[str, Days, Days | None], dict[str, Any]]
) -> dict[str, Any]:
    store, tz, now, p = _plan(brand, rq)
    cur, base = _windows(p, _today(tz, now))
    return {"brand": brand, **_range_info(p), **_window_info(cur, base), **read(store, cur, base)}


@_kept
def product_insights(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """The Products tab: Shopify's sales and refunds per product, GA4 product views and the product
    groups, price bands and products bought together, for the range's complete days; with
    CRO_BUNDLES on, also the basket analysis and bundle ideas, from the same orders (with
    CRO_BASKET_RULES on, with the trust check and the matching designs, designs.py)."""
    store, tz, now, p = _plan(brand, rq)
    cur, base = _windows(p, _today(tz, now))
    snap = _orders_for(store, p)
    out = {
        "brand": brand,
        **_range_info(p),
        **_window_info(cur, base),
        **products_mod.insights(store, tz, cur, snap),
        "order_data": _order_data(store),
    }
    cfg = cro_config()
    if cfg.bundles:
        window = days_window(cur[0], cur[1], tz)
        report = baskets.trusted_analysis if cfg.basket_rules else baskets.analysis
        out["baskets"] = report(snap, window, products_mod.category)
        if cfg.basket_rules:
            out["baskets"]["designs"] = designs.matching(snap, window, products_mod.category)
    return out


# ------------------------------------------------------------------------------------------
# goal pace (managers, 10 Dec 2026; CRO_GOAL_PACE)
PACE_HISTORY_SECONDS = 6 * 3600.0  # one year of daily totals (~400 numbers), kept per store-day
PACE_UNREADABLE = "Shopify's daily sales could not be read just now, so there is no weekly pace."


def goal_pace_page(brand: str) -> dict[str, Any]:
    """This week's and this month's pace against the monthly goal. Quiet fallback: switched off,
    no goal set, or the sales report unreadable (logged) each answer without a pace, and the plain
    month bar stays as it is today."""
    if not cro_config().goal_pace:
        return {"on": False}
    store, tz, now = _ctx(brand)
    today = _today(tz, now)
    goal = float(goals.goal(brand)["monthly_revenue"])
    out: dict[str, Any] = {"on": True, "brand": brand, "today": today.isoformat(), "goal": goal}
    if not goal:
        return out
    try:
        sales = _daily_totals(store, goal_pace.history_start(today), today - timedelta(days=1))
    except Exception as e:  # noqa: BLE001 - any failure: the card says so, the month bar stays
        log.warning("CRO goal pace: no sales report for %s: %s", store, getattr(e, "message", e))
        return {**out, "error": PACE_UNREADABLE}
    return {**out, **goal_pace.pace(round(goal * 100), sales, today)}


def _daily_totals(store: str, first: date, last: date) -> dict[date, int]:
    """Shopify's total sales per store-local day, in cents; kept for the rest of the store's day
    (the days are complete, so they do not change)."""
    key = ("goal_pace", store, first.isoformat(), last.isoformat())

    def read() -> dict[date, int]:
        report = conversion.sales_daily(store, first, last)
        return {date.fromisoformat(d): round(r["total"] * 100) for d, r in report.items()}

    return data.recent(key, read, PACE_HISTORY_SECONDS)


def _live_codes(store: str) -> promo_codes.LiveCodes:
    """The store's live campaign codes, their start days in the store's own time zone."""
    return promo_codes.read_live(store, data.store_zone(store))


@_kept
def discount_codes(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Orders with vs without a discount code, and per code (Shopify), for the range; with
    CRO_CODE_HEALTH on, also each code's revenue and trend and the codes to check."""
    live = _live_codes if cro_config().code_health else None
    return _session_report(
        brand, rq, lambda store, cur, base: products_mod.discount_codes(store, cur, base, live=live)
    )


@_kept
def landing_pages(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Landing pages, page types and bounce by source and device for the range."""
    return _session_report(brand, rq, landing.landing_pages)


def landing_bounce(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """The Overview's landing page bounce card for the range (two of the Landing pages tab's
    queries, shared through the ShopifyQL cache)."""
    return _session_report(brand, rq, landing.bounce_summary)


def journey_seen(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """The Overview journey's Impressions step (owner, 16 Dec 2026; always on since the same day,
    the CRO_JOURNEY_SEEN switch removed: "switch hata do"): how often
    the store was shown in Google search and in Meta ads on the chosen days, and how many of those
    showings were clicked (search clicks, ad landing page views); the same reads as Drop points'
    Seen card, for the chosen days only. Not a step before Visited: visits also come from email,
    direct and other links. Quiet fallback: a source that cannot be read is shown as not read
    (logged) and the other still counts; when Google's figures stop before the range ends,
    `search_to` gives their last day. `on` is always true: the card draws the step only from an
    answer that has it, so a failed part leaves the journey's four steps."""
    store, tz, now, p = _plan(brand, rq)
    today = _today(tz, now)
    cur, _ = _windows(p, today)
    search, ads, reach = _together(
        lambda: _seen_now(brand, cur, _search_impressions),
        lambda: _seen_now(brand, cur, _ad_impressions),
        lambda: _search_reaches(store, today),
    )
    return {
        "on": True,
        "brand": brand,
        **_window_info(cur, None),
        **seen_totals(search, ads),
        "search_pages": "all" if cro_config().gsc_page_read else "blogs",
        "search_to": reach.day.isoformat() if cur[1] > reach.day else None,
    }


def _seen_now(
    brand: str, cur: Days, read: Callable[[str, Days], dict[str, dict[str, Any]]]
) -> dict[str, dict[str, Any]] | None:
    """One impressions source per page for the days; None when it cannot be read (logged)."""
    try:
        return read(brand, cur)
    except Exception as e:  # noqa: BLE001 - another module's read only hides this source
        log.info("CRO journey: %s for %s not read: %s", read.__name__, brand, e)
        return None


def seen_totals(
    search: dict[str, dict[str, Any]] | None, ads: dict[str, dict[str, Any]] | None
) -> dict[str, Any]:
    """The Impressions step from each source's per-page figures (None: not read): every showing
    added up, the clicks that reached the store (Google search clicks, Meta landing page views) and
    their share of the showings, and each source's own figures (pure)."""
    lines = [
        {"key": "search", **_seen_source(drop_funnel.add_up(search, ("impressions", "clicks")))},
        {"key": "ads", **_seen_source(drop_funnel.add_up(ads, ("impressions", "lpv")))},
    ]
    read = [x for x in lines if x["read"]]
    shown = sum(x["impressions"] for x in read)
    clicked = sum(x["clicks"] for x in read)
    return {
        "impressions": shown if read else None,
        "clicks": clicked if read else None,
        "click_rate": traffic.rate(clicked, shown),
        "sources": lines,
    }


def _seen_source(totals: dict[str, int] | None) -> dict[str, Any]:
    """One source's line: its showings and the clicks that reached the store (its second figure)."""
    if totals is None:
        return {"read": False, "impressions": 0, "clicks": 0}
    shown, went = totals.values()
    return {"read": True, "impressions": shown, "clicks": went}


def landing_compare(brand: str, mode: str) -> dict[str, Any]:
    """Every landing page week on week ('week') or month on month ('month'), complete days."""
    store, tz, now = _ctx(brand)
    yesterday = _today(tz, now) - timedelta(days=1)
    try:
        return {"brand": brand, **landing_detail.compare_pages(store, yesterday, mode)}
    except landing_detail.PathError as e:
        raise InputError(str(e)) from None


def landing_funnel(brand: str, mode: str) -> dict[str, Any]:
    """Every landing page's funnel week on week ('week') or month on month ('month')."""
    store, tz, now = _ctx(brand)
    yesterday = _today(tz, now) - timedelta(days=1)
    try:
        return {"brand": brand, **landing_detail.funnel_pages(store, yesterday, mode)}
    except landing_detail.PathError as e:
        raise InputError(str(e)) from None


def landing_daily(brand: str, paths: str, days: int) -> dict[str, Any]:
    """Landing pages side by side, day by day: `paths` comma-separated (empty = the busiest 8)."""
    store, tz, now = _ctx(brand)
    try:
        chosen = [landing_detail.clean_path(p) for p in paths.split(",") if p.strip()]
    except landing_detail.PathError as e:
        raise InputError(str(e)) from None
    yesterday = _today(tz, now) - timedelta(days=1)
    return {
        "brand": brand,
        **landing_detail.pages_daily(store, yesterday, chosen, max(7, min(days, 60))),
    }


def landing_page(brand: str, path: str) -> dict[str, Any]:
    """One landing page's deep dive: 60 days by day, week and month compare, sources, devices,
    countries and what changed."""
    store, tz, now = _ctx(brand)
    try:
        clean = landing_detail.clean_path(path)
    except landing_detail.PathError as e:
        raise InputError(str(e)) from None
    yesterday = _today(tz, now) - timedelta(days=1)
    return {"brand": brand, **landing_detail.page_detail(store, clean, yesterday)}


@_kept
def landing_grids(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Top landing pages x traffic source and page types x device."""
    return _session_report(brand, rq, lambda store, cur, _base: landing.grids(store, cur))


@_kept
def traffic_changes(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Device and channel changes against the comparison (the period just before when the range
    has none), with revenue per visit by channel and the top movers."""

    def read(store: str, cur: Days, base: Days | None) -> dict[str, Any]:
        n = cur[1] - cur[0] + timedelta(days=1)
        return traffic.where_changed(store, cur, base or (cur[0] - n, cur[1] - n))

    return _session_report(brand, rq, read)


@_kept
def geo(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Conversion by country and US state."""
    return _session_report(brand, rq, traffic.geo)


@_kept
def site_health(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Page speed and site search for the range (Shopify), with Google's stored lab tests and
    visitor report (speed_tests.py), that report against Google's limits and the competitors
    (speed_benchmark.py) and, behind CRO_TAP_CHECKS, "Why taps are slow on phones" (tap_checks.py),
    all read from the database at the same time; never from Google or the store."""
    store, tz, now = _ctx(brand)
    today = _today(tz, now)
    shopify_part, stored, tap, (rivals, rivals_note) = _together(
        lambda: _session_report(brand, rq, site_health_mod.site_health),
        lambda: speed_tests.for_tab(store, today),
        lambda: tap_checks.for_tab(store, now.astimezone(tz), _together),
        lambda: speed_benchmark.rivals(brand, now, _together),
    )
    benchmark = speed_benchmark.compare((stored.get("speed") or {}).get("field"), rivals)
    notes = {**stored.get("speed_notes", {}), **tap.get("tap_notes", {})}
    if rivals_note and benchmark:
        notes["rivals"] = rivals_note
    return {
        **shopify_part,
        **stored,
        "speed_notes": notes,
        "benchmark": benchmark,
        "tap": tap.get("tap"),
    }


def _at_most(cur: Days, most: int) -> None:
    """Refuses more days than a page can read at once."""
    if (cur[1] - cur[0]).days + 1 > most:
        raise InputError(f"Pick at most {most} days on this page.")


def page_attention(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Page attention: Clarity's stored figures per page and device over the picked days (when the
    page opens: the last week) against the days picked to compare with, busiest first, each beside
    the pages like it, with the Open in Clarity links (attention.py; no call to Clarity; kept per
    store and dates). `changed` holds the pages the team marked as changed in those days
    (page_changes), read on every open (5 minutes kept) so a new mark shows at once."""
    store, tz, now, p = _plan(brand, rq)
    today = _today(tz, now)
    cur, base = _windows(p, today)
    _at_most(cur, attention.MAX_DAYS)
    out = attention.for_dates(brand, store, today, cur, base)
    until = min(today, cur[1] + timedelta(days=1))
    changed, note = _attention_changes(store, (base or cur)[0], until)
    notes = {**out["notes"], **({"changes": note} if note else {})}
    return {"brand": brand, **out, "notes": notes, "changed": changed}


ATTENTION_CHANGES_SHOWN = 3  # per page, newest first
ATTENTION_CHANGE_WORDS = 200  # characters of a change's words sent to the screen


def _attention_changes(
    store: str, first: date, last: date
) -> tuple[dict[str, list[dict[str, str]]], str | None]:
    """{page: [{date, change}, newest first, at most ATTENTION_CHANGES_SHOWN]} of the change-log
    lines that name a page (written by "We changed this page"), from the first day compared with to
    the day after the last one shown (today when the page opens), and a note when the log could not
    be read (logged). The words are the team's own (the screen quotes them as the likely cause of a
    page's change), cut to ATTENTION_CHANGE_WORDS characters; the same words on the same day are
    listed once."""
    since = first.isoformat()
    try:
        rows = data.recent(("change_log", store, since), lambda: data.change_log(store, since))
    except Exception as e:  # noqa: BLE001 - quiet fallback: the page shows without the marks
        log.warning("CRO Page attention: change log for %s not read: %s", store, e)
        return {}, "The change log could not be read, so changed pages are not marked."
    out: dict[str, list[dict[str, str]]] = {}
    for entry in rows:
        page, words = page_changes.page_of(str(entry.get("change") or ""))
        day = str(entry.get("entry_date") or "")[:10]
        item = {"date": day, "change": words.strip()[:ATTENTION_CHANGE_WORDS]}
        if page and since <= day <= last.isoformat() and item not in out.get(page, []):
            out.setdefault(page, []).append(item)
    return {
        p: sorted(items, key=lambda i: (i["date"], i["change"]), reverse=True)[
            :ATTENTION_CHANGES_SHOWN
        ]
        for p, items in out.items()
    }, None


def visitor_journey(brand: str, rq: RangeQuery, compared: bool = False) -> dict[str, Any]:
    """The Visitor journey of the picked days, or with `compared` of the days they are compared
    with (journey.for_dates: the stored daily read when it has exactly those days, otherwise
    Shopify's part read now). `journey` is None when there is nothing to compare with."""
    store, tz, now, p = _plan(brand, rq)
    cur, base = _windows(p, _today(tz, now))
    w = base if compared else cur
    if w is None:
        return {"brand": brand, "journey": None}
    return {"brand": brand, **journey.for_dates(store, w, compared)}


def journey_product(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """GA4's "viewed a product" step of the picked days (`now`) and the days compared with
    (`before`, None without any): apart, because GA4 can take half a minute (journey.py)."""
    store, tz, now, p = _plan(brand, rq)
    cur, base = _windows(p, _today(tz, now))
    steps = _together(
        lambda: journey.product_step(store, cur, cur),
        lambda: journey.product_step(store, base, cur) if base else None,
    )
    return {"brand": brand, "now": steps[0], "before": steps[1]}


def _clicks_days(brand: str, rq: RangeQuery) -> tuple[str, Days, Days | None]:
    """(store, the days shown, the days compared with) for Page clicks. GA4 finishes a day's figures
    SETTLED_DAYS later, so later days are left out (and as many from the comparison's end); without
    picked days, the last DAYS finished days."""
    store, tz, now = _ctx(brand)
    settled = page_clicks.window(_today(tz, now))
    if not (rq.frm or rq.to):
        rq = replace(rq, frm=settled[0].isoformat(), to=settled[1].isoformat())
    _store, _tz, _now, p = _plan(brand, rq)
    cur, base = _windows(p, _today(tz, now))
    if cur[0] > settled[1]:
        raise InputError(
            "GA4 needs 2 days to finish its figures. Pick days up to "
            f"{settled[1].day} {settled[1]:%b %Y}."
        )
    late = max(timedelta(0), cur[1] - settled[1])
    cur = (cur[0], cur[1] - late)
    _at_most(cur, page_clicks.MAX_DAYS)
    return store, cur, (base[0], base[1] - late) if base else None


def page_clicks_tab(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Page clicks for the picked days, with each page the team marked as changed, before and after
    (page_changes; those keep their own days)."""
    _store, cur, _base = _clicks_days(brand, rq)
    days = page_changes.LOOK_BACK_DAYS
    return page_changes.view(brand, lambda: change_log(brand, days)["entries"], days=cur)


def page_clicks_before(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """The rates of the days Page clicks is compared with; `from` is None without any."""
    _store, _cur, base = _clicks_days(brand, rq)
    if base is None:
        return {"brand": brand, "from": None, "to": None, "notes": {}}
    return page_clicks.before(brand, base)


@_kept
def overview_trends(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Average order value by day and sales by sales channel."""
    return _session_report(brand, rq, traffic.trends)


def free_shipping_amount(store: str) -> tuple[float | None, str | None]:
    """(amount, where it came from): the amount saved in CRO settings, else
    CRO_FREE_SHIPPING_<store> in .env, else (None, None)."""
    saved = data.recent(("free_shipping", store), lambda: data.free_shipping(store))
    if saved:
        return saved, "settings"
    env = free_shipping_threshold(store)
    return (env, "env") if env else (None, None)


@_kept
def checkout_extras(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Payment methods and success rate (Shopify), and order values and items per order (order
    copy). A Shopify failure leaves `payments` None with its reason; the order figures still
    show."""
    store, tz, now, p = _plan(brand, rq)
    cur, base = _windows(p, _today(tz, now))
    pay: dict[str, Any] | None = None
    pay_error = None
    try:
        pay = payments.payments(store, cur, base)
    except AnalyticsError as e:
        pay_error = {"state": e.state, "message": e.message}
    snap = _orders_for(store, p)
    threshold, source = free_shipping_amount(store)
    return {
        "brand": brand,
        **_range_info(p),
        **_window_info(cur, base),
        "payments": pay,
        "payments_error": pay_error,
        "order_values": metrics.order_values(snap, p.current, threshold),
        "previous_order_values": (
            metrics.order_values(snap, p.baselines[0], threshold) if p.baselines else None
        ),
        "free_shipping_source": source,
        "order_data": _order_data(store),
    }


class _PartAnswerError(Exception):
    """Carries an answer that must not be kept (a part could not be read): data.recent keeps only
    answers that load without raising, so the next open asks Shopify again."""

    def __init__(self, answer: dict[str, Any]) -> None:
        super().__init__("not kept")
        self.answer = answer


def checkout_payment_reasons(brand: str) -> dict[str, Any]:
    """Why payments fail (payment_failures.py): the last 30 complete days' failed tries grouped by
    reason, read at most once per store day."""
    store, tz, now = _ctx(brand)
    return {
        "brand": brand,
        **payment_failures.kept_failure_reasons(store, _today(tz, now), tz),
    }


def checkout_why_card(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """Why checkouts are left (checkout_why.py) for the picked days: today left out, at most the
    last checkout_why.MAX_DAYS complete days (`cut` says when the range was shortened). A full
    answer is kept ANSWER_SECONDS like every page answer; one with a part missing is not."""
    store, tz, now, p = _plan(brand, rq)
    today = _today(tz, now)
    try:
        first, last, cut = checkout_why.window(p.current_days[0], p.current_days[-1], today)
    except ValueError as e:
        raise InputError(str(e)) from None

    def load() -> dict[str, Any]:
        card = checkout_why.checkout_why(store, first, last, tz, today=today)
        out = {"brand": brand, "cut": cut, **card}
        if out["missing"]:
            raise _PartAnswerError(out)
        return out

    # today is in the key: the ways to pay cover the 30 days before it, whatever days are picked
    key = ("answer", store, "checkout_why", first.isoformat(), last.isoformat(), today.isoformat())
    try:
        return data.recent(key, load, ANSWER_SECONDS)
    except _PartAnswerError as e:
        return e.answer


@_kept
def buy_heatmap(brand: str, days: int) -> dict[str, Any]:
    """Conversion by weekday x hour over the last `days` complete days. When Shopify's hourly
    visits cannot be read, the order copy's orders by hour are shown instead (and say so)."""
    store, tz, now = _ctx(brand)
    last = _today(tz, now) - timedelta(days=1)
    first = last - timedelta(days=days - 1)
    info = {"brand": brand, "days": days, "from": first.isoformat(), "to": last.isoformat()}
    try:
        return {**info, **traffic.heatmap(store, first, last, tz), "source": "shopify_sessions"}
    except AnalyticsError as e:
        snap = data.snapshot(store)
        return {
            **info,
            **metrics.orders_by_hour(snap, tz, days_window(first, last, tz)),
            "source": "orders",
            "note": "Shopify's hourly visits could not be read, so this shows when orders were "
            f"placed instead of conversion rate ({e.state}).",
        }


# ------------------------------------------------------------------------------------------
# Home
def _home_store(brand: str) -> dict[str, Any]:
    store, tz, now = _ctx(brand)
    snap = data.snapshot(store)
    y = plan("yesterday", "4week_avg", tz, now)
    t = plan("today", "last_week", tz, now)

    def block(p: Plan) -> dict[str, Any]:
        cur = metrics.sales_stats(snap.orders, p.current)
        bases = [metrics.sales_stats(snap.orders, w) for w in p.baselines]
        base = metrics.average(bases, ("orders", "net"))
        early = cur["orders"] < MIN_ORDERS_FOR_COMPARISON
        return {
            "label": p.label,
            "orders": metric_block(cur["orders"], base["orders"], early, p.baseline_label, 1),
            "net_sales": metric_block(cur["net"], base["net"], early, p.baseline_label),
        }

    today = _today(tz, now)
    cvr: dict[str, Any] | None = None
    cvr_state = None
    try:
        rows = conversion.daily(store, today, 2)
        cmp = conversion.cvr_comparison(rows, today)
        cvr = {
            "value": cmp["yesterday_cvr"],
            "previous": cmp["previous_cvr"],
            "date": cmp["yesterday_date"],
        }
    except AnalyticsError as e:
        cvr_state = e.state
    days = tuple(today - timedelta(days=i) for i in range(14, 0, -1))
    return {
        "brand": brand,
        "state": "ok",
        "timezone": str(tz),
        "yesterday": block(y),
        "today": block(t),
        "conversion": cvr,
        "conversion_state": cvr_state,
        "trend": metrics.daily_series(snap, tz, days),
        "last_order_at": (lambda d: d.isoformat() if d else None)(metrics.last_order_at(snap)),
        "order_data": _order_data(store),
    }


def home(brand: str | None) -> dict[str, Any]:
    """Sales summary for Home: per store, yesterday and today so far (orders and net sales against
    their comparison), yesterday's conversion rate and the last 14 days. Never raises: a store that
    cannot be read says why, so Home keeps working."""
    brands = [brand] if brand else ["ridhi", "cpc"]
    for b in brands:
        try:
            store_for(b)
        except ValueError as e:  # a bad brand is the caller's error, not a store state
            raise InputError(str(e)) from None
    futures = [(b, _pool.submit(_home_store, b)) for b in brands]  # both stores at once
    out = []
    for b, f in futures:
        try:
            out.append(f.result())
        except SupabaseError as e:
            out.append({"brand": b, "state": e.state, "reason": e.message})
        except Exception as e:  # noqa: BLE001 - Home must never fail because of CRO
            log.exception("CRO home summary for %s failed", b)
            out.append({"brand": b, "state": "error", "reason": str(e)[:300]})
    return {"stores": out}


# ------------------------------------------------------------------------------------------
# morning brief
STORE_NAMES = {"ridhi": "Ridhi Block Print", "cpc": "CPC"}


def morning_brief(brand: str) -> dict[str, Any]:
    """The morning brief (brief.compose) for one store: yesterday, what needs a look, today's three
    actions and the fixes measured in the last week. Parts that cannot be read are left out and
    listed in `skipped`."""
    store, tz, now = _ctx(brand)
    today = _today(tz, now)
    y = today - timedelta(days=1)
    skipped: list[str] = []

    def safe(name: str, fn: Callable[[], Any]) -> Any:
        try:
            return fn()
        except (AnalyticsError, SupabaseError, InputError) as e:
            skipped.append(f"{name} ({getattr(e, 'state', type(e).__name__)})")
            return None

    def fixes() -> list[dict[str, Any]]:
        rows = [r for r in data.experiments(store) if r.get("rec_key")]
        return [_with_result(r, today) for r in rows]

    # The small reads together; the action list and the fixes after them, on this thread: they run
    # their own reads on the shared pool, and waiting for them from inside it could use it all up.
    rows, sales, alerts_ = _together(
        lambda: safe("visits and conversion", lambda: conversion.daily(store, today, 29)),
        lambda: safe("sales", lambda: conversion.sales_daily(store, y, y)),
        lambda: safe("alarms", lambda: _alerts(store, 20)),
    )
    recs = safe("actions", lambda: recommendation_list(brand))
    fix_rows = safe("fix results", fixes)
    rows = rows or []
    out = brief.compose(
        store_name=STORE_NAMES.get(brand, brand),
        today=today,
        cvr=conversion.cvr_vs_weekday_average(rows, today) if rows else {},
        sales=sales.get(y.isoformat()) if sales else None,
        checkout=brief.checkout_check(rows, today),
        alerts=alerts_ or [],
        actions=(recs or {}).get("recommendations") or [],
        fixes=fix_rows or [],
        app_url=brief_link(),
    )
    return {"brand": brand, **out, "skipped": skipped}


def brief_link() -> str:
    """The Action plan's address for the brief's last line (FLOWMERCE_APP_URL, optional)."""
    import os

    base = (os.environ.get("FLOWMERCE_APP_URL") or "").strip().rstrip("/")
    return f"{base}/cro?tab=recommendations" if base else ""


# ------------------------------------------------------------------------------------------
# ads x landing pages
def _ad_spend(brand: str, cur: Days) -> tuple[dict[str, Any] | None, str | None]:
    """Meta ad spend per ad with its link for the window, or (None, why) when the Ads module cannot
    answer (not connected, not synced yet, link column missing...). CRO never fails because of
    Ads."""
    try:
        from ..ads import service as ads_service

        return ads_service.ad_spend_with_links(brand, cur[0].isoformat(), cur[1].isoformat()), None
    except Exception as e:  # noqa: BLE001 - any Ads problem only hides this one report
        log.info("CRO: ads x landing pages skipped for %s: %s", brand, e)
        return None, str(getattr(e, "message", "") or e)[:200] or type(e).__name__


@_kept
def ads_landing_report(brand: str) -> dict[str, Any]:
    """Meta ad spend per landing page for the last REC_DAYS complete days, joined with how each
    page converts in Shopify (ads_landing.join)."""
    store, tz, now = _ctx(brand)
    last = _today(tz, now) - timedelta(days=1)
    cur: Days = (last - timedelta(days=REC_DAYS - 1), last)
    base: Days = (cur[0] - timedelta(days=REC_DAYS), cur[0] - timedelta(days=1))
    (spend, why), land, report = _together(
        lambda: _ad_spend(brand, cur),
        lambda: landing.landing_pages(store, cur, base),
        lambda: conversion.sales_daily(store, cur[0], cur[1]),
    )
    store_cvr, aov = _store_rates(land, report)
    rows = ads_landing.join(spend["ads"], land["pages"], store_cvr, aov) if spend else []
    return {
        "brand": brand,
        "window": {"from": cur[0].isoformat(), "to": cur[1].isoformat()},
        "available": spend is not None,
        "reason": why,
        "store_conversion_rate": store_cvr,
        "aov": aov,
        "pages": rows,
        "total_spend": round(sum(r["spend"] for r in rows), 2),
        "unlinked_spend": spend["unlinked_spend"] if spend else None,
        "flagged_spend": round(sum(r["spend"] for r in rows if r["verdict"] == "fix_page"), 2),
    }


# ----------------------------------------------------------------------------- drop points
# The Drop points funnel (drop_funnel.py has the rules and the error strategy). Shopify not
# answering for the range fails the page; every other source falls back to "no figure", is listed
# under `missing` and logged here.
SeenByPeriod = dict[str, dict[str, dict[str, Any]] | None]


@dataclass(frozen=True)
class _DropRun:
    """One Drop points read: its answer and the raw figures the Why of a page is judged on."""

    answer: dict[str, Any]
    rows: dict[str, list[dict[str, Any]] | None]
    src: drop_funnel.Sources
    w: drop_funnel.Windows
    cur: Days
    store: str
    tz: ZoneInfo


def drop_points(brand: str, rq: RangeQuery, device: str) -> dict[str, Any]:
    """The store's funnel and every landing page with enough visits for one device ('all' for
    every device), against our usual and the same days last year, worst page first."""
    return _drop_run(brand, rq, device).answer


NORMAL = "usual"  # Drop points' own comparison: the 28 days before, the page's "normal"


@_kept
def _drop_run(brand: str, rq: RangeQuery, device: str) -> _DropRun:
    """One Drop points read, kept like a page answer (the Why of a page asks for the same one)."""
    if device not in drop_funnel.DEVICES:
        raise InputError(f"device must be one of: {', '.join(drop_funnel.DEVICES)}.")
    store, tz, now, p = _plan(brand, rq)
    today = _today(tz, now)
    cur, base = _windows(p, today)
    picked = rq.compare not in ("", "none", NORMAL)
    w = drop_funnel.windows(cur, base if picked else None)
    seen = _seen_by_period if device == "all" else _no_seen  # impressions are not split by device
    (rows, errors), (ads, ads_why), (search, search_why), reaches = _together(
        lambda: drop_funnel.read_shopify(store, w),
        lambda: seen(brand, w, _ad_impressions),
        lambda: seen(brand, w, _search_impressions),
        lambda: _search_reaches(store, today),
    )
    for name in ("pages_now", "store_now"):
        traffic.required(rows, errors, name)
    src = drop_funnel.Sources(
        pages={
            x: drop_funnel.page_counts(rows.get(f"pages_{x}"), device) for x in drop_funnel.PERIODS
        },
        store={
            x: drop_funnel.store_counts(rows.get(f"store_{x}"), device) for x in drop_funnel.PERIODS
        },
        search=search,
        ads=ads,
    )
    answer = {
        "brand": brand,
        **_window_info(cur, None),
        "normal": not picked,  # compared with our 28 days before, else with the picked days
        **drop_funnel.build(src, w, device),
        "cut_off": any(
            len(rows.get(f"pages_{x}") or []) >= drop_funnel.ROW_LIMIT for x in drop_funnel.PERIODS
        ),
        "missing": {
            **_drop_missing(brand, errors, {"ads": ads_why, "search": search_why}),
            **_search_late(cur, reaches, device),
        },
        "search_pages": "all" if cro_config().gsc_page_read else "blogs",
        **attention.link_info(brand),  # the Why card's Open in Clarity links
    }
    return _DropRun(answer, rows, src, w, cur, store, tz)


def drop_points_page(brand: str, rq: RangeQuery, device: str, offset: int) -> dict[str, Any]:
    """drop_points with GRID_ROWS landing pages from `offset`, each with GA4's behaviour figures and
    its Why (verdict, votes, money at stake, likely cause); both are read only for the pages
    shown. Errors: Shopify not answering fails loudly (drop_points); GA4, Clarity and the money
    figure fall back quietly, each named under `missing`."""
    run = _drop_run(brand, rq, device)
    shown = run.answer["pages"][offset : offset + drop_funnel.GRID_ROWS]
    behaviour, (average, money_why) = _together(
        lambda: _page_behaviour(run, [r["path"] for r in shown], device),
        lambda: _average_order(run),
    )
    ga4 = drop_funnel.ga4_figures(behaviour.ga4, run.cur)
    whys = _judge_pages(run, shown, behaviour, average, device)
    return {
        **run.answer,
        "pages": [{**r, "ga4": ga4.get(r["path"]), "why": whys[r["path"]]} for r in shown],
        "offset": offset,
        "page_size": drop_funnel.GRID_ROWS,
        "total_pages": len(run.answer["pages"]),
        "missing": {
            **run.answer["missing"],
            **_unread(behaviour, money_why, None),
            **_clarity_votes_note(whys, behaviour),
        },
    }


def drop_point_why(brand: str, rq: RangeQuery, device: str, path: str) -> dict[str, Any]:
    """The Why of one landing page, with its mobile speed (one more Shopify report, so only for the
    page whose card is open). The speed is the evidence for the 'too slow on phones' cause."""
    run = _drop_run(brand, rq, device)
    row = next((r for r in run.answer["pages"] if r["path"] == path), None)
    if row is None:
        raise InputError(f"{path} is not one of this store's landing pages for these days.")
    behaviour, (average, money_why), (speed, speed_why) = _together(
        lambda: _page_behaviour(run, [path], device),
        lambda: _average_order(run),
        lambda: _page_speed(run, path),
    )
    whys = _judge_pages(run, [row], behaviour, average, device, speed)
    return {
        "path": path,
        "why": whys[path],
        "missing": {
            **_unread(behaviour, money_why, speed_why),
            **_clarity_votes_note(whys, behaviour),
        },
    }


def _seen_by_period(
    brand: str, w: drop_funnel.Windows, read: Callable[[str, Days], dict[str, dict[str, Any]]]
) -> tuple[SeenByPeriod, str | None]:
    """One Seen source per period ({path: figures}); a period it cannot answer is None, with the
    first reason given."""
    out: SeenByPeriod = {}
    why = None
    for period in drop_funnel.PERIODS:
        try:
            out[period] = read(brand, getattr(w, period))
        except Exception as e:  # noqa: BLE001 - another module's read only hides this figure
            log.info("CRO drop points: %s for %s %s not read: %s", read.__name__, brand, period, e)
            out[period] = None
            why = why or str(getattr(e, "message", "") or e)[:200] or type(e).__name__
    return out, why


def _no_seen(
    brand: str, w: drop_funnel.Windows, read: Callable[[str, Days], dict[str, dict[str, Any]]]
) -> tuple[SeenByPeriod, str | None]:
    """No Seen read for one device: its figures are not split by device, so the page has none."""
    return dict.fromkeys(drop_funnel.PERIODS), None


def _ad_impressions(brand: str, w: Days) -> dict[str, dict[str, Any]]:
    """Meta ad impressions and landing page views per landing path (the Ads module's figures)."""
    from ..ads import service as ads_service

    spend = ads_service.ad_spend_with_links(brand, w[0].isoformat(), w[1].isoformat())
    return ads_landing.by_page(spend["ads"])


def _search_impressions(brand: str, w: Days) -> dict[str, dict[str, Any]]:
    """Google search clicks and impressions per path: every page from the stored Search Console
    rows (search_pages.py) when CRO_GSC_PAGE_READ is on; otherwise the SEO module's blog pages,
    as before 8 Dec 2026."""
    if cro_config().gsc_page_read:
        return search_pages.stored_by_page(store_for(brand), w)
    from ..seo.services import analytics

    out: dict[str, dict[str, Any]] = {}
    for url, figs in analytics.search_pages(brand, w[0].isoformat(), w[1].isoformat()).items():
        page = out.setdefault(landing.norm_path(url), {"clicks": 0, "impressions": 0})
        page["clicks"] += figs["clicks"]
        page["impressions"] += figs["impressions"]
    return out


@dataclass(frozen=True)
class GoogleReach:
    """The newest day Google's search figures cover; `known` when it is the newest stored day,
    otherwise Search Console's usual delay (an estimate)."""

    day: date
    known: bool


def _search_reaches(store: str, today: date) -> GoogleReach:
    """How far Google's search figures reach: the newest stored Search Console day when every page
    is read (CRO_GSC_PAGE_READ), otherwise an estimate from Search Console's usual delay (the SEO
    module's blog figures come from the same reports). A failed read falls back to the estimate,
    logged: only the note depends on it."""
    estimate = GoogleReach(today - timedelta(days=search_pages.SETTLE_DAYS), known=False)
    if not cro_config().gsc_page_read:
        return estimate
    try:
        newest = search_pages.stored_newest_day(store)
    except Exception as e:  # noqa: BLE001 - only the note falls back
        log.info("CRO drop points: newest Google search day for %s not read: %s", store, e)
        return estimate
    return GoogleReach(newest, known=True) if newest else estimate


def _search_late(cur: Days, reach: GoogleReach, device: str) -> dict[str, str]:
    """A note for the Updates drawer when the range ends after the day Google's search figures
    reach, so the Google search line counts fewer showings than there were, or none (owner, 8 Dec
    2026). One device has no Google line, so no note."""
    if device != "all" or cur[1] <= reach.day:
        return {}
    if not reach.known:
        return {
            "search_late": "Google sends its search figures 2-3 days late, so the last days of "
            "this range may have none yet and the Google search line may count too few showings."
        }
    return {
        "search_late": f"Google sends its search figures 2-3 days late. They reach "
        f"{reach.day.day} {reach.day:%b}, so the Google search line has nothing for the days "
        "after that. For a full count, pick a range that ends on or before that day."
    }


DROP_MISSING = {
    "usual": "Shopify did not answer for the days before, so there is nothing to compare with.",
    "last_year": "Shopify did not answer for the same days last year.",
    "ads": "Meta ad impressions could not be read",
    "search": "Google search impressions could not be read",
}
CLARITY_VOTES_NOTE = (
    "Clarity has {days} of the {need} days of its own figures it needs to vote, so until it does a "
    "page is a drop point only when Shopify and GA4 both say it is worse."
)


def _drop_missing(
    brand: str, errors: dict[str, str], seen_why: dict[str, str | None]
) -> dict[str, str]:
    """What the page could not show and why, for its Updates drawer; each one is logged."""
    out: dict[str, str] = {}
    for period in ("usual", "last_year"):
        failed = [errors[k] for k in (f"pages_{period}", f"store_{period}") if k in errors]
        if failed:
            log.info("CRO drop points: %s %s not read: %s", brand, period, failed[0])
            out[period] = DROP_MISSING[period]
    for source, why in seen_why.items():
        if why:
            out[source] = f"{DROP_MISSING[source]}: {why}"
    return out


@dataclass(frozen=True)
class PageBehaviour:
    """The stored GA4 and Clarity rows of the pages shown, from the start of the usual days to the
    end of the range, and why one of them could not be read (None: it was read)."""

    ga4: list[dict[str, Any]]
    clarity: list[dict[str, Any]]
    ga4_why: str | None = None
    clarity_why: str | None = None


def _page_behaviour(run: _DropRun, paths: list[str], device: str) -> PageBehaviour:
    """GA4's rows for the device and Clarity's rows for every device, read for the pages shown."""
    if not paths:
        return PageBehaviour([], [])
    try:
        c = cro_client()
        if not is_new_db(c):
            return PageBehaviour(
                [], [], "GA4 page figures need the new database.", "Clarity needs the new database."
            )
        store_id = data.store_row(run.store, c)["id"]
    except SupabaseError as e:
        log.warning("CRO drop points: stored behaviour for %s not read: %s", run.store, e.message)
        why = f"could not be read: {e.message[:200]}"
        return PageBehaviour([], [], f"GA4 page figures {why}", f"Clarity figures {why}")
    asks = [
        drop_funnel.Ga4Ask(store_id, paths, window, device)
        for window in _behaviour_windows(run.cur, run.w.usual)
    ]
    (ga4, ga4_why), (clarity, clarity_why) = _together(
        lambda: _stored_rows(c, drop_funnel.read_ga4, asks, "GA4 page figures"),
        lambda: _stored_rows(c, drop_funnel.read_clarity, asks, "Clarity figures"),
    )
    return PageBehaviour(ga4, clarity, ga4_why, clarity_why)


def _behaviour_windows(cur: Days, usual: Days) -> list[Days]:
    """The days to read stored behaviour for: one stretch when the two periods are close, otherwise
    each apart, so a comparison with last year does not read the year between. A read takes a day
    either side, so periods within 3 days of each other stay one (no row is read twice) (pure)."""
    if cur[0] - usual[1] > timedelta(days=3):
        return [usual, cur]
    return [(min(usual[0], cur[0]), max(usual[1], cur[1]))]


def _stored_rows(
    c: Any,
    read: Callable[[Any, drop_funnel.Ga4Ask], list[dict[str, Any]]],
    asks: list[drop_funnel.Ga4Ask],
    label: str,
) -> tuple[list[dict[str, Any]], str | None]:
    """One source's stored rows, or ([], why) when the database cannot give them (logged)."""
    try:
        return [row for ask in asks for row in read(c, ask)], None
    except SupabaseError as e:
        log.warning("CRO drop points: %s for %s not read: %s", label, asks[0].store_id, e.message)
        return [], f"{label} could not be read: {e.message[:200]}"


def _average_order(run: _DropRun) -> tuple[drop_cards.AverageOrder | None, str | None]:
    """The store's orders and what they came to over the 28 days before the range, from the order
    copy (no Shopify report): the average order the money at stake is worked out with. The same days
    whatever the range is compared with: a year-old average is not today's, and the copy would have
    to be read a year back. None when there were no orders then (not an error) or the copy could not
    be read (with the reason)."""
    first, last = drop_funnel.windows(run.cur).usual
    window = days_window(first, last, run.tz)
    try:
        orders = data.snapshot_since(run.store, window.start).orders
    except Exception as e:  # noqa: BLE001 - only the money figure is lost
        log.warning("CRO drop points: order copy for %s not read: %s", run.store, e)
        return None, "The money at stake could not be worked out: the order copy could not be read."
    stats = metrics.order_stats(orders, window)
    if not stats["orders"]:
        return None, None
    return drop_cards.AverageOrder(round(stats["revenue"] * 100), int(stats["orders"])), None


def _page_speed(run: _DropRun, path: str) -> tuple[str | None, str | None]:
    """The page's mobile speed ('poor', 'good' or None) from one Shopify report, and why it is
    missing when Shopify could not answer."""
    try:
        return site_health_mod.page_speed(run.store, path, run.cur), None
    except AnalyticsError as e:
        log.info(
            "CRO drop points: page speed of %s for %s not read: %s", path, run.store, e.message
        )
        return None, f"The page's mobile speed could not be read: {e.message[:200]}"


def _judge_pages(
    run: _DropRun,
    shown: list[dict[str, Any]],
    behaviour: PageBehaviour,
    average: drop_cards.AverageOrder | None,
    device: str,
    speed: str | None = None,
) -> dict[str, dict[str, Any]]:
    """The Why of each page shown (drop_cards.judge), by path."""
    devices = (drop_cards.ALL, *drop_cards.DEVICES)
    counts = {
        d: (
            drop_funnel.page_counts(run.rows.get("pages_now"), d) or {},
            drop_funnel.page_counts(run.rows.get("pages_usual"), d),
        )
        for d in devices
    }
    ga4, clarity = _by_path(behaviour.ga4), _by_path(behaviour.clarity)
    out = {}
    for row in shown:
        path = row["path"]
        shopify = {
            d: (now.get(path), None if usual is None else usual.get(path) or drop_cards.NO_COUNTS)
            for d, (now, usual) in counts.items()
        }
        page = drop_cards.PageInputs(
            device=device,
            shopify=shopify,
            ga4=ga4.get(path, []),
            clarity=clarity.get(path, []),
            steps={s["key"]: s["state"] for s in row["steps"]},
            top_ad_visits=_top_ad_visits(run, path, device),
            orders_lost=row["orders_lost"],
            speed=speed,
        )
        out[path] = drop_cards.judge(page, run.cur, run.w.usual, average)
    return out


def _by_path(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        out.setdefault(str(r["page_path"]), []).append(r)
    return out


def _top_ad_visits(run: _DropRun, path: str, device: str) -> int | None:
    """Landing-page views of the page's biggest single ad (all devices only: ad figures are not
    split by device); None when the ads could not be read."""
    ads = run.src.ads["now"]
    if device != drop_cards.ALL or ads is None:
        return None
    return max((int(a.get("lpv") or 0) for a in (ads.get(path) or {}).get("ads", [])), default=0)


def _unread(
    behaviour: PageBehaviour, money_why: str | None, speed_why: str | None
) -> dict[str, str]:
    """What the Why could not use and why, for the Updates drawer."""
    named = {
        "ga4": behaviour.ga4_why,
        "clarity": behaviour.clarity_why,
        "money": money_why,
        "speed": speed_why,
    }
    return {k: v for k, v in named.items() if v}


def _clarity_votes_note(
    whys: dict[str, dict[str, Any]], behaviour: PageBehaviour
) -> dict[str, str]:
    """Says why Clarity cannot vote yet: it needs enough days of its own figures in the usual days
    (drop_points.min_history). Nothing when it can vote or when no page is shown."""
    if not whys or behaviour.clarity_why:  # not read is not the same as no days: say that instead
        return {}
    best = max((w["votes"]["clarity"] for w in whys.values()), key=lambda c: int(c["days"]))
    if best["days"] >= best["need"]:
        return {}
    return {"clarity_votes": CLARITY_VOTES_NOTE.format(days=best["days"], need=best["need"])}


def _store_rates(
    land: dict[str, Any] | None, report: dict[str, Any] | None
) -> tuple[float | None, float | None]:
    """(store conversion rate in %, average order) for a window: conversion weighted over the
    devices, as recommendations.impact_items works it out."""
    cvr, _ = recommendations.weighted_cvr((land or {}).get("by_device") or [])
    cvr = round(cvr, 2) if cvr else None
    orders = int(sum(d["orders"] for d in report.values())) if report else 0
    aov = (
        round(sum(d["gross"] - d["discounts"] for d in report.values()) / orders, 2)
        if report and orders
        else None
    )
    return cvr, aov


# ------------------------------------------------------------------------------------------
# recommendations
REC_KEEP_SECONDS = 900.0  # the answer is kept 15 minutes; every CRO write and every sync forgets it


def recommendation_list(brand: str) -> dict[str, Any]:
    """The recommendations (_build_recommendations), kept for REC_KEEP_SECONDS. Building them reads
    about 13 sources (Shopify, GA4, Supabase, Ads) and took up to 21 s on the hosted server
    (2 Dec 2026), and the Overview, the Recommendations tab, the brief and the AI advice all ask
    for them. They read complete days only; a status change, any other CRO write and every sync
    clear the kept answer at once (data.forget_reads). Callers only read the answer. While
    CRO_TEAM_TASKS is on, each card also carries its team task (`_with_tasks`), read apart from the
    kept answer so giving a card to someone never rebuilds the plan."""
    store, tz, now = _ctx(brand)
    base = data.recent(
        ("recommendations", store), lambda: _build_recommendations(brand), REC_KEEP_SECONDS
    )
    return _with_tasks(brand, base, _today(tz, now)) if team_tasks_on() else base


def decisions_part(brand: str) -> dict[str, Any]:
    """The Action plan's Decisions (decisions.py); {"on": False} while CRO_DECISIONS is off. Kept
    REC_KEEP_SECONDS like the plan beside it; an answer with a source missing is not kept. The
    gaps the team marked as fixed are read apart (store_gaps.split_fixed); if that fails, every gap
    shows as open and it is named in `not_checked`."""
    store, tz, now = _ctx(brand)
    if not decisions_on():
        return {"on": False}
    today = _today(tz, now)

    def load() -> dict[str, Any]:
        out = decisions.decisions(store, tz, today, _together)
        if not out["complete"]:
            raise _PartAnswerError(out)
        return out

    try:
        out = data.recent(("decisions", store, today.isoformat()), load, REC_KEEP_SECONDS)
    except _PartAnswerError as e:
        out = e.answer
    try:
        statuses = data.recent(("rec_status", store), lambda: data.rec_statuses(store))
    except SupabaseError as e:
        log.warning("CRO decisions: what is fixed for %s not read: %s", store, e)
        out = {**out, "not_checked": [*out["not_checked"], "what the team marked as fixed"]}
        statuses = {}
    kept = set_aside.rows(store)
    statuses = set_aside.with_returned(statuses, kept, today)
    statuses = set_aside.with_new_problems(statuses, kept, out["decisions"])
    return store_gaps.split_fixed(out, statuses, tz)


def action_history(brand: str) -> dict[str, Any]:
    """The Action plan's History: what the team marked fixed or ignored, with the reason, the note,
    who and the store's day (set_aside.py). When the statuses cannot be read every kept line
    shows."""
    store, tz, now = _ctx(brand)
    statuses: dict[str, dict[str, Any]] | None
    try:
        statuses = data.recent(("rec_status", store), lambda: data.rec_statuses(store))
    except SupabaseError as e:
        log.warning("CRO history: the statuses of %s were not read: %s", store, e)
        statuses = None
    rows = set_aside.history(set_aside.rows(store), statuses, tz, _today(tz, now))
    return {"brand": brand, "rows": rows}


def _build_recommendations(brand: str) -> dict[str, Any]:
    """Recommendations the current figures support, ranked by estimated impact, with the team's
    status. The impact-ranked checks read the last 28 complete days (landing pages, devices, traffic
    sources, payments) against the 28 before; the order-based checks read the order copy. Sources
    that cannot be read are listed in `skipped`."""
    store, tz, now = _ctx(brand)
    today = _today(tz, now)
    snap = data.snapshot(store)
    skipped: list[str] = []
    cvr = fun = None
    last = today - timedelta(days=1)
    cur: Days = (last - timedelta(days=REC_DAYS - 1), last)
    base: Days = (cur[0] - timedelta(days=REC_DAYS), cur[0] - timedelta(days=1))
    compare_label = f"{base[0]:%d %b} - {base[1]:%d %b}"

    def read(name: str, fn: Callable[[], Any]) -> Any:
        try:
            return fn()
        except AnalyticsError as e:
            skipped.append(f"{name} ({e.state})")
            return None

    def statuses_read() -> tuple[dict[str, dict[str, Any]], dict[str, Any] | None]:
        try:
            saved = data.recent(("rec_status", store), lambda: data.rec_statuses(store))
            return set_aside.with_returned(saved, set_aside.rows(store), today), None
        except SupabaseError as e:
            return {}, {
                "state": e.state,
                "message": "Statuses cannot be saved yet: run db/central/114_cro_tracking.sql in "
                "Supabase."
                if e.state == "schema_missing"
                else e.message,
            }

    def threshold_read() -> float | None:
        try:
            return free_shipping_amount(store)[0]
        except SupabaseError:
            return None

    # Every read at once: Shopify's figures and the small Supabase reads (they used to run one after
    # another, about 0.4 s each). The deep checks (2026-11-23) add the funnel per device, page speed
    # and site search, discount codes, and the Products tab's report (leaky products, products
    # bought together, refunds per product).
    (
        rows,
        land,
        pay,
        report,
        ins,
        state,
        rules,
        (statuses, status_error),
        dev_funnel,
        site,
        codes,
        threshold,
        (ad_spend, ad_why),
        tap_items,
    ) = _together(
        lambda: read("conversion rate and funnel", lambda: conversion.daily(store, today, 7)),
        lambda: read("landing pages", lambda: landing.landing_pages(store, cur, base)),
        lambda: read("payments", lambda: payments.payments(store, cur, base)),
        lambda: read("sales report", lambda: conversion.sales_daily(store, cur[0], cur[1])),
        lambda: products_mod.insights(store, tz, cur, snap),
        lambda: _order_data(store),
        lambda: _rules(store),
        statuses_read,
        lambda: read("funnel by device", lambda: conversion.funnel_by_device(store, *cur)),
        lambda: read(
            "page speed and site search", lambda: site_health_mod.site_health(store, cur, base)
        ),
        lambda: read("discount codes", lambda: products_mod.discount_codes(store, cur, base)),
        threshold_read,
        lambda: _ad_spend(brand, cur),
        lambda: tap_checks.plan_items(store, today),
    )
    groups = ins.get("groups")
    leaky = {
        "fix_first": groups["fix_first"] if groups else [],
        "days": ins["views"].get("days") or 0,
        "state": ins["views"]["state"],
        "message": ins["views"]["message"],
    }
    if rows is not None:
        cvr = conversion.cvr_comparison(rows, today)
        fun = rows[-1] if rows else None
    orders = int(sum(d["orders"] for d in report.values())) if report else 0
    aov = (
        round(sum(d["gross"] - d["discounts"] for d in report.values()) / orders, 2)
        if report and orders
        else None
    )
    extra, store_cvr, visits = recommendations.impact_items(
        landing=land, payments=pay, aov=aov, compare_label=compare_label, funnel=dev_funnel
    )
    extra += recommendations.leaky_items(leaky)
    if ad_spend is not None and land is not None and store_cvr:
        extra = ads_landing.merge(
            extra,
            ads_landing.items(
                ads_landing.join(
                    ad_spend["ads"],
                    land["pages"],
                    store_cvr,
                    aov,
                    recommendations.order_values(land["pages"], aov) if aov else None,
                ),
                store_cvr,
            ),
        )
    elif ad_spend is None:
        skipped.append(f"ads x landing pages ({ad_why})")
    extra += recommendations.deep_items(
        funnel=dev_funnel,
        order_values=metrics.order_values(snap, days_window(cur[0], cur[1], tz), threshold)
        if state["first_load_complete"]
        else None,
        search=(site or {}).get("search"),
        site=site,
        codes=codes,
        bought=ins.get("bought_together"),
        refunds=ins.get("refunds"),
        aov=aov,
        season_over=lambda words: decisions.season_over(words, today),
    )
    extra += recommendations.tap_check_items(tap_items)
    # The D2C playbook (2026-11-30): ideas from leading D2C brands for the team to try on the
    # store; Flowmerce only lists and measures them.
    extra += playbook.items(
        brand=brand,
        aov=aov,
        cvr=store_cvr,
        values=[o.subtotal for o in metrics.live(snap.orders, days_window(cur[0], cur[1], tz))]
        if state["first_load_complete"]
        else None,
    )
    if leaky["state"] != "ready":
        skipped.append(f"leaky products ({leaky['message']})")
    if not state["first_load_complete"]:
        # Partial orders would look like stalled or declining sales: order-based checks wait.
        skipped.append("order-based checks (the first order load has not finished)")
        recs = recommendations.build(
            product_alarms=[],
            cvr=cvr,
            funnel=fun,
            today_revenue=None,
            declines=[],
            health=None,
            extra=extra,
        )
    else:
        gap_status = []
        for r in rules:
            if r["kind"] == "no_product_orders" and r.get("is_active"):
                fig = alarms.gap_figures(r, snap, now)
                fig.pop("_last_placed", None)
                gap_status.append(
                    {
                        **fig,
                        "status": "alarm_active" if fig["status"] == "triggered" else fig["status"],
                    }
                )
        pacing = metrics.order_kpis(snap, plan("today", "last_week", tz, now))["revenue"]
        recs = recommendations.build(
            product_alarms=gap_status,
            cvr=cvr,
            funnel=fun,
            today_revenue=pacing,
            declines=metrics.declining_products(snap, tz, now),
            health=metrics.order_health(snap, now, 30),
            extra=extra,
        )
    recs = priority.finish(recs, lambda words: decisions.season_over(words, today))
    for r in recs:
        saved = statuses.get(r["key"]) or {}
        r["status"] = saved.get("status") or "open"
        r["status_updated_at"] = saved.get("updated_at")
        r["owner"] = saved.get("owner")
        r["due_date"] = saved.get("due_date")
        r["overdue"] = overdue(r, today)
    return {
        "brand": brand,
        "window": {
            "from": cur[0].isoformat(),
            "to": cur[1].isoformat(),
            "base_from": base[0].isoformat(),
            "base_to": base[1].isoformat(),
        },
        "store_conversion_rate": store_cvr,
        "sessions": visits,
        "aov": aov,
        "orders": orders,
        "recommendations": recs,
        "statuses_available": status_error is None,
        "status_error": status_error,
        "owners_available": status_error is None and not data.owner_columns_missing,
        "skipped": skipped,
        "order_data": state,
    }


def set_rec_status(brand: str, body: dict[str, Any], by: str) -> dict[str, Any]:
    """Save the team's status for one recommendation key. Marking one done with a `track` object
    (its metric, page, title, problem and days to check) also starts following its result: see
    `_track_done`. Done and ignored also keep the card's title, the reason and the note for the
    History (set_aside.py); one of Claude's actions (key `claude:...`) is kept only there."""
    store, tz, now = _ctx(brand)
    key = str(body.get("key") or "").strip()
    status = str(body.get("status") or "")
    reason = str(body.get("reason") or "")
    note = str(body.get("note") or "").strip()
    if not 1 <= len(key) <= 300:
        raise InputError("Give the recommendation's key.")
    if status not in recommendations.STATUSES:
        raise InputError(f"status must be one of: {', '.join(recommendations.STATUSES)}.")
    if wrong := set_aside.problem(key, status, reason, note):
        raise InputError(wrong)
    today = _today(tz, now)
    if not key.startswith(set_aside.CLAUDE_PREFIX):
        data.set_rec_status(store, key, status, by)
    out: dict[str, Any] = {"key": key, "status": status, "tracking": None, "history": None}
    if status in ("done", "ignored"):
        title = str(body.get("title") or "").strip()
        row = set_aside.save(
            store, key, status, title=title, reason=reason, note=note, by=by, today=today
        )
        out["history"] = set_aside.view(row, tz)
    else:
        set_aside.forget(store, key)
    data.forget_reads(store)  # again: a read during the save may have kept the old status
    track = body.get("track")
    if status == "done" and isinstance(track, dict):
        out["tracking"] = _track_done(store, today, key, track, by)
    return out


def set_rec_owner(brand: str, body: dict[str, Any], by: str) -> dict[str, Any]:
    """Save who does one recommendation (a team or role name, or empty) and by when (YYYY-MM-DD,
    or empty)."""
    store, _, _ = _ctx(brand)
    key = str(body.get("key") or "").strip()
    if not 1 <= len(key) <= 300:
        raise InputError("Give the recommendation's key.")
    owner = str(body.get("owner") or "").strip() or None
    if owner and len(owner) > 200:
        raise InputError("Keep the owner to 200 characters (a team or role, like 'Design team').")
    due = str(body.get("due_date") or "").strip()[:10] or None
    if due:
        try:
            date.fromisoformat(due)
        except ValueError:
            raise InputError("The due date must be YYYY-MM-DD.") from None
    data.set_rec_owner(store, key, owner, due, by)
    return {"key": key, "owner": owner, "due_date": due}


def overdue(r: dict[str, Any], today: date) -> bool:
    """An open or in-progress recommendation whose due date has passed (pure)."""
    due = str(r.get("due_date") or "")[:10]
    return bool(due) and r.get("status") in ("open", "in_progress") and due < today.isoformat()


TRACK_DAYS = (7, 60)  # a fix's result is followed for this many days at least / at most


def track_fields(key: str, track: dict[str, Any], today: date) -> dict[str, Any]:
    """The experiment that follows a fix marked done (pure): it starts today (the day the change
    went live), runs for the recommendation's own "check after" days, and is compared with the same
    number of days before it, on the recommendation's own metric and landing page. Raises
    ValueError when the fields cannot be used."""
    try:
        days = int(track.get("days") or 14)
    except TypeError, ValueError:
        days = 14
    days = max(TRACK_DAYS[0], min(TRACK_DAYS[1], days))
    metric = str(track.get("metric") or "")
    if metric not in experiments.METRICS:
        metric = "conversion_rate"
    page = str(track.get("page_path") or "").strip()
    title = str(track.get("title") or "").strip() or key
    problem = str(track.get("hypothesis") or "").strip() or title
    return experiments.clean(
        {
            "name": f"Fix: {title}"[:200],
            "hypothesis": f"Marked done on {today:%d %b %Y}. {problem}"[:2000],
            "metric": metric,
            "page_path": page if page.startswith("/") and len(page) <= 500 else None,
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=days - 1)).isoformat(),
            "rec_key": key,
        }
    )


def _track_done(
    store: str, today: date, key: str, track: dict[str, Any], by: str
) -> dict[str, Any]:
    """Follow the result of a recommendation the team marked done, so the page can later say
    whether the fix worked ("Did it work?") instead of only "check after 14 days". It is logged as
    an experiment (cro.experiments, linked by rec_key), whose before/after result and confidence
    are already worked out from Shopify. Nothing is added when an experiment already follows this
    recommendation. A failure here never undoes the saved status: it is returned instead.
    A tap-speed card (tap_checks.py) starts no check: it is judged on Site health's tap trend."""
    if tap_checks.is_tap_key(key):
        return {"state": "tap_trend"}
    try:
        if any(str(r.get("rec_key") or "") == key[:300] for r in data.experiments(store)):
            return {"state": "already_tracked"}
        fields = track_fields(key, track, today)
        row = data.add_experiment({**fields, "store": store, "created_by": by[:200]})
        return {"state": "tracking", "experiment_id": row.get("id"), "until": fields["end_date"]}
    except ValueError as e:
        return {"state": "error", "message": str(e)}
    except SupabaseError as e:
        return {"state": "error", "message": e.message}


# ------------------------------------------------------------------------------------------
# team tasks (cro/tasks.py has the rules and the feature's error strategy; task_data.py the tables)
TASKS_MISSING = (
    "Team tasks cannot be saved yet: run new-database-sql/team_tasks.sql in Supabase once."
)


def _tasks_on() -> None:
    if not team_tasks_on():
        raise InputError("Team tasks are switched off (CRO_TEAM_TASKS).")


def _tasks_read(store: str, today: date) -> tuple[list[dict[str, Any]], str | None]:
    """The store's tasks for the board and the cards, or ([], why) when they cannot be read: the
    Action plan then works as before (quiet fallback, said in the log and on the page)."""
    since = (today - timedelta(days=tasks.DONE_SHOWN_DAYS)).isoformat()
    try:
        return task_data.tasks(store, since), None
    except SupabaseError as e:
        log.warning("CRO: team tasks for %s cannot be read (%s): %s", store, e.state, e.message)
        return [], TASKS_MISSING if e.state == "schema_missing" else e.message


def _task_view(row: dict[str, Any], brand: str, today: date) -> dict[str, Any]:
    """A task as the pages show it: its brand, whether it is late and the role's name."""
    return {
        **row,
        "brand": brand,
        "overdue": tasks.overdue(row, today),
        "role_label": tasks.ROLES.get(str(row.get("role")), "Other"),
    }


def _with_tasks(brand: str, base: dict[str, Any], today: date) -> dict[str, Any]:
    """The kept recommendations answer with each card's task and the team list for the Assign
    box, as a new answer (the kept one is shared and never changed)."""
    store = store_for(brand)
    rows, error = _tasks_read(store, today)
    by_key = {str(t["source_key"]): _task_view(t, brand, today) for t in rows}
    return {
        **base,
        "recommendations": [{**r, "task": by_key.get(r["key"])} for r in base["recommendations"]],
        "tasks_available": error is None,
        "tasks_error": error,
        "people": _people_read(store) if error is None else [],
    }


def _people_read(store: str) -> list[dict[str, Any]]:
    """The team list, or [] when it cannot be read (said in the log; Assign then offers no
    names)."""
    try:
        return task_data.people(store)
    except SupabaseError as e:
        log.warning("CRO: the team list cannot be read (%s): %s", e.state, e.message)
        return []


def team_board(brand: str) -> dict[str, Any]:
    """The Team tasks page in one answer: the tasks of one brand or, for 'all', of both (each
    marked with its brand and late in its own store's time zone), and the team list."""
    _tasks_on()
    brands = list(BRAND_STORE) if brand == "all" else [brand]
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    today: dict[str, str] = {}
    for b in brands:
        store, tz, now = _ctx(b)
        day = _today(tz, now)
        today[b] = day.isoformat()
        got, error = _tasks_read(store, day)
        rows += [_task_view(t, b, day) for t in got]
        if error:
            errors.append(error)
    people: list[dict[str, Any]] = []
    if not errors:
        try:
            people = task_data.people(_ctx(brands[0])[0])
        except SupabaseError as e:
            log.warning("CRO: the team list cannot be read (%s): %s", e.state, e.message)
            errors.append(TASKS_MISSING if e.state == "schema_missing" else e.message)
    return {
        "brand": brand,
        "tasks": tasks.board_order(rows),
        "people": people,
        "roles": [{"key": k, "label": v} for k, v in tasks.ROLES.items()],
        "statuses": [{"key": k, "label": v} for k, v in tasks.STATUSES.items()],
        "today": today,
        "available": not errors,
        "error": errors[0] if errors else None,
    }


class _NotKeptError(Exception):
    """Raised inside data.recent so nothing is kept: the plan is not built for a Done press."""


def _kept_card(brand: str, key: str) -> dict[str, Any] | None:
    """The card from the Action plan this server already keeps, or None: never builds the plan,
    which can take 21 s (reviewer, 10 Dec 2026). The task's own copy is enough for the check."""

    def not_kept() -> dict[str, Any]:
        raise _NotKeptError

    try:
        base = data.recent(("recommendations", store_for(brand)), not_kept, REC_KEEP_SECONDS)
    except _NotKeptError:
        return None
    return next((r for r in base["recommendations"] if r["key"] == key), None)


def _card(brand: str, key: str) -> dict[str, Any] | None:
    """The card with this key on the brand's current Action plan (the kept answer), or None."""
    base = data.recent(
        ("recommendations", store_for(brand)),
        lambda: _build_recommendations(brand),
        REC_KEEP_SECONDS,
    )
    return next((r for r in base["recommendations"] if r["key"] == key), None)


def _task_key(body: dict[str, Any]) -> str:
    key = str(body.get("key") or "").strip()
    if not 1 <= len(key) <= 300:
        raise InputError("Give the Action plan card's key.")
    return key


def assign_task(brand: str, body: dict[str, Any], by: str) -> dict[str, Any]:
    """Give an Action plan card to someone (role, person, due date). The first time, the task
    keeps a copy of the card; after that only who and when change. Assigning twice gives one
    task."""
    _tasks_on()
    store, tz, now = _ctx(brand)
    key = _task_key(body)
    rec = _card(brand, key)
    title = str(rec["title"]) if rec else key
    try:
        fields = tasks.assignment(body, title)
    except ValueError as e:
        raise InputError(str(e)) from None
    if rec is None and task_data.task(store, key) is None:
        raise InputError(
            f"'{key}' is no longer on the Action plan: open the plan again and assign from its "
            "card."
        )
    copy = tasks.task_copy(rec) if rec else {"title": title[: tasks.TITLE_MAX]}
    row, created = task_data.assign(store, key, copy, fields, by)
    return {**_task_view(row, brand, _today(tz, now)), "created": created}


def set_task_status(
    brand: str, key: str, body: dict[str, Any], by: str, now: datetime | None = None
) -> dict[str, Any]:
    """Move a task to To do, Doing or Done. The card's own status follows (Open, In progress,
    Done). Done is dated on the store's own day at `now`; it writes the Change log line and starts
    the before/after check once. A side step that fails keeps the Done and comes
    back as a warning naming the card; pressing Done again retries it."""
    _tasks_on()
    store, tz, clock = _ctx(brand)
    moment = now or clock
    today = tasks.business_day(moment, tz)
    try:
        status = tasks.status(body.get("status"), key)
    except ValueError as e:
        raise InputError(str(e)) from None
    if status != "done":
        row = task_data.set_status(store, key, status, by)
        if row is None:
            raise InputError(f"No team task for '{key}': assign the card first.")
        out = _task_view(row, brand, today)
        return {**out, "warnings": _card_status(store, key, status, by, str(out["title"]), today)}
    rec = _kept_card(brand, key)  # before the card's status changes, which forgets the plan
    done, flipped = task_data.mark_done(store, key, today.isoformat(), by)
    if done is None:
        raise InputError(f"No team task for '{key}': assign the card first.")
    day = date.fromisoformat(str(done["done_on"]))  # the first Done day, also on a retry
    warnings = _card_status(store, key, "done", by, str(done["title"]), today) if flipped else []
    warnings += _write_change_line(brand, store, day, done, (moment, by))
    warnings += _start_check(store, day, done, rec, moment, by)
    return {**_task_view(done, brand, today), "warnings": warnings}


def _card_status(store: str, key: str, status: str, by: str, title: str, today: date) -> list[str]:
    """Set the card's own status to follow its task, and the History with it; a warning naming the
    card when it fails. To do and Doing leave an ignored card ignored, with its note."""
    try:
        if status != "done" and set_aside.is_ignored(store, key, today):
            return []
        data.set_rec_status(store, key, tasks.CARD_STATUS[status], by)
        if status == "done":
            set_aside.save(store, key, "done", title=title, reason="", note="", by=by, today=today)
        else:
            set_aside.forget(store, key)
        return []
    except SupabaseError as e:
        log.warning("CRO: card status of %s for %s not saved: %s", key, store, e.message)
        return [f"The task for '{title}' is saved, but the card's status is not: {e.message}"]
    except sqlite3.Error as e:
        log.warning("CRO: the History line of %s for %s not saved: %s", key, store, e)
        return [f"The task for '{title}' is saved, but History will not say who did it."]


def _write_change_line(
    brand: str, store: str, day: date, task: dict[str, Any], pressed: tuple[datetime, str]
) -> list[str]:
    """The Done task's Change log line, written once by the request that claims it. A line an
    earlier request wrote but could not link is found again, never written twice. `pressed` is
    when and by whom Done was pressed."""
    moment, by = pressed
    if tasks.is_finished(task.get("change_log_id")):
        return []
    key = str(task["source_key"])
    try:
        claimed = task_data.claim(store, key, "change_log_id", moment)
    except SupabaseError as e:
        log.warning("CRO: Change log claim for %s failed: %s", key, e.message)
        return [_no_change_line(task)]
    if claimed is None:
        return [_busy(task, "Change log line")]  # another press is writing it now
    try:
        entry_id = _logged_line(store, day, task) or _add_change_line(brand, day, task, by)
    except (SupabaseError, InputError) as e:
        log.warning("CRO: Change log line for %s not written: %s", key, e)
        _give_back(store, key, "change_log_id", claimed)
        return [_no_change_line(task)]
    try:
        task_data.finish(store, key, "change_log_id", claimed, entry_id)
    except SupabaseError as e:
        # The line is written: keep the claim, so it goes stale and the next Done finds the line.
        log.warning("CRO: Change log line %s not linked to %s: %s", entry_id, key, e.message)
    return []


def _logged_line(store: str, day: date, task: dict[str, Any]) -> str | None:
    """The id of this task's Change log line on its Done day, when one is already written."""
    line = tasks.change_line(task)
    for entry in data.change_log(store, day.isoformat()):
        same_day = str(entry.get("entry_date"))[:10] == day.isoformat()
        if same_day and str(entry.get("change") or "").strip() == line.strip():
            return str(entry.get("id"))
    return None


def _add_change_line(brand: str, day: date, task: dict[str, Any], by: str) -> str:
    entry = add_change(
        brand,
        {
            "entry_date": day.isoformat(),
            "change": tasks.change_line(task),
            "area": tasks.change_area(str(task.get("role"))),
            "owner": task.get("person") or tasks.ROLES.get(str(task.get("role"))),
        },
        by,
    )
    return str(entry.get("id"))


def _busy(task: dict[str, Any], step: str) -> str:
    title = task.get("title")
    return (
        f"'{title}' is Done; its {step} is being saved by another press: look again in a few "
        "minutes."
    )


def _no_change_line(task: dict[str, Any]) -> str:
    title = task.get("title")
    return f"'{title}' is Done, but its Change log line is not written: press Done again."


def _give_back(store: str, key: str, step: task_data.SideStep, claimed: str) -> None:
    try:
        task_data.finish(store, key, step, claimed, None)
    except SupabaseError as e:
        # Left as it is, the claim goes stale and the next Done press takes it over.
        log.warning("CRO: %s claim for %s not given back: %s", step, key, e.message)


def _start_check(
    store: str,
    day: date,
    task: dict[str, Any],
    rec: dict[str, Any] | None,
    moment: datetime,
    by: str,
) -> list[str]:
    """The card's before/after check from the Done day, started once by the request that claims
    it (never a second one for the same card: _track_done finds one already started)."""
    key = str(task["source_key"])
    if tasks.is_finished(task.get("experiment_id")) or tap_checks.is_tap_key(key):
        return []  # a tap-speed card is judged on Site health's tap trend, not a check
    try:
        claimed = task_data.claim(store, key, "experiment_id", moment)
    except SupabaseError as e:
        log.warning("CRO: check claim for %s failed: %s", key, e.message)
        return [_no_check(task, e.message)]
    if claimed is None:
        return [_busy(task, "before/after check")]  # another press is starting it now
    tracking = _track_done(store, day, key, tasks.track_of(task, rec), by)
    exp_id = tracking.get("experiment_id") or _tracked_id(store, key, tracking)
    if not exp_id:
        _give_back(store, key, "experiment_id", claimed)
        return [_no_check(task, str(tracking.get("message") or "no check was started"))]
    try:
        task_data.finish(store, key, "experiment_id", claimed, str(exp_id))
    except SupabaseError as e:
        log.warning("CRO: check id for %s not kept on the task: %s", key, e.message)
    return []


def _tracked_id(store: str, key: str, tracking: dict[str, Any]) -> str | None:
    """The id of the check already following this card (started by an earlier press, or from the
    card itself), so the task links to it instead of starting another."""
    if tracking.get("state") != "already_tracked":
        return None
    known = [r for r in data.experiments(store) if str(r.get("rec_key") or "") == key[:300]]
    return str(known[0]["id"]) if known and known[0].get("id") else None


def _no_check(task: dict[str, Any], why: str) -> str:
    title = task.get("title")
    return f"'{title}' is Done, but its before/after check did not start: {why}. Press Done again."


def set_team(brand: str, body: dict[str, Any], by: str) -> dict[str, Any]:
    """Save the team list the Assign box offers (first names and roles)."""
    _tasks_on()
    store, _, _ = _ctx(brand)
    try:
        team = tasks.team(body)
    except ValueError as e:
        raise InputError(str(e)) from None
    return {"people": task_data.set_people(store, team, by)}


# ------------------------------------------------------------------------------------------
# experiments
def _with_result(row: dict[str, Any], today: date) -> dict[str, Any]:
    out = {
        **row,
        "metric_label": experiments.METRICS[row["metric"]]["label"],
        "better": experiments.METRICS[row["metric"]]["better"],
    }
    try:
        out["result"] = experiments.result(row, today)
    except AnalyticsError as e:
        out["result"] = {"state": "error", "verdict": "error", "error": e.message}
    return out


def experiment_list(brand: str) -> dict[str, Any]:
    """Every experiment of the store with its result, the tile counts and the change log of the
    days the experiments cover."""
    store, tz, now = _ctx(brand)
    today = _today(tz, now)
    rows = data.recent(("experiments", store), lambda: data.experiments(store))
    items = list(_pool.map(lambda r: _with_result(r, today), rows))
    since = min((str(r["start_date"])[:10] for r in rows), default=today.isoformat())
    first = (date.fromisoformat(since) - timedelta(days=60)).isoformat()
    log = _change_log_since(store, today, first)
    aov = None
    if any(i.get("metric") == "conversion_rate" for i in items):
        try:
            last = today - timedelta(days=1)
            aov = experiments.order_value(store, last - timedelta(days=REC_DAYS - 1), last)[0]
        except AnalyticsError:
            aov = None
    return {
        "brand": brand,
        "experiments": items,
        "summary": {**experiments.summary(items), "won_value": experiments.won_value(items, aov)},
        "metrics": [{"key": k, **v} for k, v in experiments.METRICS.items()],
        "change_log": log,
    }


def save_experiment(
    brand: str, body: dict[str, Any], by: str, exp_id: data.RowId | None = None
) -> dict[str, Any]:
    """Create an experiment, or change one of this store's."""
    store, tz, now = _ctx(brand)
    try:
        fields = experiments.clean(body)
    except ValueError as e:
        raise InputError(str(e)) from None
    if exp_id is None:
        row = data.add_experiment({**fields, "store": store, "created_by": by[:200]})
    else:
        if data.experiment(store, exp_id) is None:
            raise InputError("No such experiment for this store.")
        data.update_experiment(store, exp_id, fields)
        row = data.experiment(store, exp_id) or {**fields, "id": exp_id, "store": store}
    return _with_result(row, _today(tz, now))


def delete_experiment(brand: str, exp_id: data.RowId) -> bool:
    """Remove one of this store's experiments."""
    store, _, _ = _ctx(brand)
    return data.delete_experiment(store, exp_id)


# ------------------------------------------------------------------------------------------ alarms
def alarm_list(brand: str) -> dict[str, Any]:
    """Every alarm rule with its open alert and when it last fired."""
    store, _, _ = _ctx(brand)
    recent, all_rules, enabled = _together(
        lambda: _alerts(store, 200), lambda: _rules(store), lambda: _alarms_enabled(store)
    )
    rules = []
    for r in all_rules:
        mine = [a for a in recent if a["rule_id"] == r["id"]]
        rules.append(
            {
                **r,
                "open_alert": next((a for a in mine if a.get("resolved_at") is None), None),
                "last_triggered_at": mine[0]["triggered_at"] if mine else None,
            }
        )
    return {"brand": brand, "alarms_enabled": enabled, "rules": rules}


def _threshold(kind: str, value: Any) -> float:
    try:
        t = float(value)
    except TypeError, ValueError:
        raise InputError("The threshold must be a number.") from None
    if t <= 0 or (kind == "cvr_drop" and t > 100) or t > 10_000:
        raise InputError(
            "The threshold must be above 0 (and at most 100 for a conversion-rate drop)."
        )
    return round(t, 2)


def _keyword(value: Any) -> str:
    k = str(value or "").strip()
    if not 1 <= len(k) <= 100:
        raise InputError("Give a product keyword of 1 to 100 characters.")
    return k


def _title(value: Any) -> str:
    t = str(value or "").strip()
    if not 1 <= len(t) <= 200:
        raise InputError("Give a title of 1 to 200 characters.")
    return t


def create_rule(brand: str, body: dict[str, Any], by: str) -> dict[str, Any]:
    """Add a rule (for example a product keyword alarm for CPC)."""
    store, _, _ = _ctx(brand)
    kind = body.get("kind")
    if kind not in KINDS:
        raise InputError("kind must be cvr_drop or no_product_orders.")
    row = {
        "store": store,
        "kind": kind,
        "title": _title(body.get("title")),
        "threshold": _threshold(kind, body.get("threshold")),
        "product_keyword": _keyword(body.get("product_keyword"))
        if kind == "no_product_orders"
        else None,
        "is_active": bool(body.get("is_active", True)),
        "updated_by": by[:200],
    }
    return data.create_rule(row)


def update_rule(
    brand: str, rule_id: data.RowId, body: dict[str, Any], by: str
) -> dict[str, Any] | None:
    """Change a rule's title, threshold, keyword or on/off switch. None when the rule is not this
    store's.
    """
    store, _, _ = _ctx(brand)
    rule = data.alarm_rule(store, rule_id)
    if rule is None:
        return None
    values: dict[str, Any] = {}
    if "is_active" in body:
        if not isinstance(body["is_active"], bool):
            raise InputError("is_active must be true or false.")
        values["is_active"] = body["is_active"]
    if "threshold" in body:
        values["threshold"] = _threshold(rule["kind"], body["threshold"])
    if "title" in body:
        values["title"] = _title(body["title"])
    if "product_keyword" in body:
        if rule["kind"] != "no_product_orders":
            raise InputError("Only a product alarm has a keyword.")
        values["product_keyword"] = _keyword(body["product_keyword"])
    if not values:
        raise InputError("Nothing to change.")
    data.update_rule(store, rule_id, {**values, "updated_by": by[:200]})
    return data.alarm_rule(store, rule_id)


def alert_list(brand: str, limit: int) -> dict[str, Any]:
    """The store's recent alerts with their rule title."""
    store, _, _ = _ctx(brand)
    rules, recent = _together(lambda: _rules(store), lambda: _alerts(store, limit))
    titles = {r["id"]: r["title"] for r in rules}
    return {"brand": brand, "alerts": [{**a, "rule": titles.get(a["rule_id"])} for a in recent]}


def settings(brand: str) -> dict[str, Any]:
    """Per-store CRO settings and where the data comes from."""
    store, tz, _ = _ctx(brand)
    enabled, state, first_day, free_ship = _together(
        lambda: _alarms_enabled(store),
        lambda: _sync_state(store),
        lambda: data.first_order_day(store),
        lambda: free_shipping_amount(store)[0],
    )
    return {
        "brand": brand,
        "store": store,
        "timezone": str(tz),
        "alarms_enabled": enabled,
        "shopify_configured": shopify.configured(store),
        "sync": state,
        "order_data": {**order_data_state(state), "available_from": first_day},
        "free_shipping_threshold": free_ship,
        "email_alerts": False,
    }


@_kept
def customers(brand: str, rq: RangeQuery) -> dict[str, Any]:
    """New vs returning customers (Shopify) for the range's complete days, with the comparison."""
    store, tz, now, p = _plan(brand, rq)
    cur, base = _windows(p, _today(tz, now))
    nr: dict[str, Any] | None = None
    nr_error = None
    try:
        nr = customers_mod.new_vs_returning(store, cur, base)
    except AnalyticsError as e:
        nr_error = {"state": e.state, "message": e.message}
    return {
        "brand": brand,
        **_range_info(p),
        **_window_info(cur, base),
        "new_vs_returning": nr,
        "new_vs_returning_error": nr_error,
        "order_data": _order_data(store),
    }


def set_settings(brand: str, body: dict[str, Any], by: str) -> dict[str, Any]:
    """Switch alarms on or off, and/or save the free-shipping amount (null clears it)."""
    store, _, _ = _ctx(brand)
    if "alarms_enabled" not in body and "free_shipping_threshold" not in body:
        raise InputError("Send alarms_enabled and/or free_shipping_threshold.")
    if "alarms_enabled" in body:
        if not isinstance(body["alarms_enabled"], bool):
            raise InputError("alarms_enabled must be true or false.")
        data.set_alarms_enabled(store, body["alarms_enabled"], by)
    if "free_shipping_threshold" in body:
        raw = body["free_shipping_threshold"]
        amount: float | None = None
        if raw not in (None, ""):
            try:
                amount = round(float(raw), 2)
            except TypeError, ValueError:
                raise InputError("The free-shipping amount must be a number.") from None
            if not 0 < amount < 100_000:
                raise InputError("The free-shipping amount must be above 0 and below 100,000.")
        data.set_free_shipping(store, amount, by)
    return settings(brand)


# ------------------------------------------------------------------------------------------ change
# log
CHANGE_LOG_DAYS = 400  # one cached read serves every page's window (60, 63, 90 and 365 days)


def _change_log_since(store: str, today: date, since: str) -> list[dict[str, Any]]:
    """The store's change-log entries on or after `since`, cut from one wide cached read (the pages
    ask for different windows; each used to be its own Supabase read of about 0.4 s)."""
    wide = min(since, (today - timedelta(days=CHANGE_LOG_DAYS)).isoformat())
    rows = data.recent(("change_log", store, wide), lambda: data.change_log(store, wide))
    return [e for e in rows if str(e.get("entry_date") or "")[:10] >= since]


def change_log(brand: str, days: int) -> dict[str, Any]:
    """Change-log entries of the last `days` days."""
    store, tz, now = _ctx(brand)
    today = _today(tz, now)
    since = (today - timedelta(days=days)).isoformat()
    return {"brand": brand, "areas": list(AREAS), "entries": _change_log_since(store, today, since)}


def add_change(brand: str, body: dict[str, Any], by: str) -> dict[str, Any]:
    """Record a store change. With a `page` (CRO > Page clicks, "We changed this page") the line
    starts with that page in square brackets (page_changes.tagged), and Page clicks follows it."""
    store, tz, now = _ctx(brand)
    try:
        day = date.fromisoformat(str(body.get("entry_date") or _today(tz, now).isoformat()))
    except ValueError:
        raise InputError("entry_date must be a date like 2026-11-19.") from None
    change = str(body.get("change") or "").strip()
    if not 1 <= len(change) <= 1000:
        raise InputError("Describe the change in 1 to 1000 characters.")
    if body.get("page"):  # a change to one page (Page clicks): the page leads the line
        try:
            change = page_changes.tagged(str(body["page"]), change)
        except ValueError as e:
            raise InputError(str(e)) from None
        if len(change) > 1000:  # the database allows 1000 with the page
            raise InputError("Describe the change more briefly: 1000 characters with the page.")
    area = body.get("area") if body.get("area") in AREAS else "other"
    owner = str(body.get("owner") or "").strip()[:200] or None
    return data.add_change(
        {
            "store": store,
            "entry_date": day.isoformat(),
            "change": change,
            "area": area,
            "owner": owner,
            "created_by": by[:200],
        }
    )


def delete_change(brand: str, entry_id: data.RowId) -> bool:
    """Remove a change-log entry of this store."""
    store, _, _ = _ctx(brand)
    return data.delete_change(store, entry_id)


# ------------------------------------------------------------------------------------------ warm
# Shopify allows each store 1,000 report (ShopifyQL) points a minute; a query costs 2-22 (measured
# 2026-11-21: a 28-day funnel 18, landing pages 22, hourly visits 10). A full warm-up round with
# nothing cached costs about as much as that, so after each read that went to Shopify the round
# waits WARM_PAUSE seconds and pages opened meanwhile keep most of the budget. Cached reads do not
# wait.
WARM_PAUSE = 2.0
WARM_CACHED = 0.3  # a read faster than this came from the cache
# Report points the warm-up leaves for pages opened meanwhile: Drop points asks 6 reports of about
# 34 points at once (measured 8 Dec 2026), with room to spare.
WARM_RESERVE = 400


def warm_views(brand: str, pause: float = WARM_PAUSE) -> dict[str, Any]:
    """Read what the CRO pages show by default, so the first visit (and the first after a sync or a
    restart) answers from the cache: every tab for the default range (yesterday against the 4-week
    same-weekday average) and the Overview's other cards. One read at a time, so the background job
    never sends Shopify a burst; settled days stay cached for 6 hours (conversion.FINAL_TTL), so
    after the first round only today's and yesterday's figures are read again. Never raises: a read
    that fails is counted and the page will try again itself."""
    store, tz, now = _ctx(brand)
    today = _today(tz, now)
    y = today - timedelta(days=1)

    def iso(d: date) -> str:
        return d.isoformat()

    day = RangeQuery(frm=iso(y), to=iso(y), compare="4week_avg")
    last28 = RangeQuery(frm=iso(y - timedelta(days=27)), to=iso(y), compare="previous")
    strip = RangeQuery(frm=iso(today - timedelta(days=13)), to=iso(today), compare="none")
    month = RangeQuery(frm=iso(today.replace(day=1)), to=iso(today), compare="previous")
    week2 = RangeQuery(frm=iso(y - timedelta(days=13)), to=iso(y), compare="previous")
    speed = RangeQuery(
        frm=iso(today - timedelta(days=8)), to=iso(today - timedelta(days=2)), compare="previous"
    )
    reads: list[tuple[str, Callable[[], Any]]] = [
        # the Overview, in the order it matters
        ("overview", lambda: overview(brand, day)),
        ("conversion", lambda: conversion_trend(brand, day)),
        ("conversion 28", lambda: conversion_trend(brand, last28)),
        ("sales trend 28", lambda: sales_trend(brand, last28)),
        ("strip sales", lambda: sales_trend(brand, strip)),
        ("strip conversion", lambda: conversion_trend(brand, strip)),
        ("month", lambda: overview(brand, month)),
        ("traffic changes", lambda: traffic_changes(brand, day)),
        ("trends", lambda: overview_trends(brand, last28)),
        ("heatmap", lambda: buy_heatmap(brand, 28)),
        ("sales breakdown", lambda: sales_breakdown(brand, day)),
        ("site health 7", lambda: site_health(brand, speed)),
        ("recommendations", lambda: recommendation_list(brand)),
        # the other tabs on the default range
        ("segments device", lambda: segments(brand, "device", day)),
        ("segments channel", lambda: segments(brand, "channel", day)),
        ("geo", lambda: geo(brand, day)),
        ("landing pages", lambda: landing_pages(brand, day)),
        ("landing grids", lambda: landing_grids(brand, day)),
        ("site health", lambda: site_health(brand, day)),
        ("checkout trend", lambda: conversion_trend(brand, week2)),
        ("checkout extras", lambda: checkout_extras(brand, day)),
        ("products", lambda: product_insights(brand, day)),
        ("discount codes", lambda: discount_codes(brand, day)),
        ("customers", lambda: customers(brand, day)),
    ]
    started = time.monotonic()
    failed: list[str] = []
    fetched = 0
    for name, read in reads:
        _leave_room_for_pages(store, brand)
        t0 = time.monotonic()
        try:
            read()
        except Exception as e:  # noqa: BLE001 - a warm-up read must never stop the job
            failed.append(name)
            log.info("CRO warm-up %s for %s: %s", name, brand, getattr(e, "message", e))
        if time.monotonic() - t0 > WARM_CACHED:
            fetched += 1
            time.sleep(pause)
    return {
        "reads": len(reads),
        "from_shopify": fetched,
        "failed": failed,
        "seconds": round(time.monotonic() - started, 1),
    }


def _leave_room_for_pages(store: str, brand: str) -> None:
    """Wait, when Shopify's last report answer left less than WARM_RESERVE points, until its minute
    resets, so a page opened meanwhile is not refused (owner, 8 Dec 2026)."""
    wait = shopify.report_room_wait(store, WARM_RESERVE, datetime.now(UTC))
    if wait > 0:
        log.info("CRO warm-up for %s waits %.0f s for Shopify's report allowance", brand, wait)
        time.sleep(wait)

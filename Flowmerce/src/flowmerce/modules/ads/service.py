"""The Ads page's answers, built from schema `ads` (Meta and Google figures), cro.orders (store
sales) and the rules in metrics.py. Each public function answers one /api/ads route with the shape
the screens read (the preview copy's sample data, frontend/src/demo/modules/ads.js, returns the
same shapes).

Platforms: "All" adds Meta and Google spend (never their claimed sales: the total is the store's
own); MER, cost per order and the spend call always use the spend of every connected platform.
A brand whose Google Ads account is not set (or not read yet) is shown with Meta only, and asking
for Google alone answers GoogleNotConnectedError with the reason.
"""

from __future__ import annotations

import functools
import hashlib
import logging
import threading
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..creative.insights import hook_of
from ..shipping.config import flowmerce_fills
from ..shipping.supabase import SupabaseError
from . import ad_rules, check_fixes, claims_guard, data, metrics, setup_checks, store_fit
from . import audiences as aud
from . import diagnosis as dx
from . import today as today_rules
from .config import (
    BRAND_STORE,
    STORE_TIMEZONE,
    ad_rules_on,
    check_brand,
    check_fix_on,
    claims_guard_on,
    google_account,
    meta_account,
    sheet_test_rule_on,
)
from .google_ads import CHANNEL_TYPE
from .metrics import Totals, block, div, pct, ratio
from .sync import account_today

log = logging.getLogger(__name__)
# Checks whose problems on one ad are told apart by their words (one per code or claim named).
WORDED_CHECKS = frozenset({"offer", "claim"})

MAX_RANGE_DAYS = 366
TREND_MIN_DAYS = 14
TREND_MAX_DAYS = 60
TYPE_LABEL = {
    "cbo": "CBO",
    "abo": "ABO",
    "catalog": "Catalog",
    "retargeting": "Retargeting",
    "pmax": "Performance Max",
    "search": "Search",
    "display": "Display",
    "shopping": "Shopping",
    "video": "Video",
    "demand_gen": "Demand Gen",
    "app": "App",
    "smart": "Smart",
    "local": "Local",
    "other": "Other",
}
GOOGLE_STATUS = {"ENABLED": "ACTIVE", "PAUSED": "PAUSED", "REMOVED": "REMOVED"}
READ_ONLY = (
    "Flowmerce does not change anything in Meta or Google. Make the change in the ad account, then "
    "mark "
    "it done here."
)
GLOSSARY = [
    (
        "MER",
        "Store sales divided by all ad spend (Meta and Google together). The store-level answer to "
        '"are the '
        'ads paying?".',
    ),
    (
        "ROAS",
        "Sales an ad platform claims, divided by what was spent on that platform. Two platforms "
        "can both claim "
        "the same order.",
    ),
    ("CPA", "Spend divided by purchases: the cost of one order."),
    ("AOV", "Store sales divided by orders (bulk orders left out)."),
    ("CTR", "Of the people who saw the ad, the share who clicked through to the website."),
    (
        "Hook rate",
        "Of the times a video was shown, the share watched for at least 3 seconds. Low means the "
        "first "
        "frame does not stop the scroll.",
    ),
    (
        "25% to 95%",
        "Of the viewers at one point of a video, the share who reach the next. A sharp fall shows "
        "where "
        "the video loses people.",
    ),
    (
        "Add-to-cart rate",
        "Of the people whose page loaded, the share who added to cart. Low with a good CTR points "
        "at the page or the offer, not the ad.",
    ),
    (
        "CBO / ABO",
        "CBO: one budget for the campaign, shared by its ads (used for scaling). ABO: a budget per "
        "ad set "
        "(used for testing).",
    ),
    (
        "Scaling gate",
        "Red, amber or green from the 3-day and 7-day MER without bulk orders. It says whether "
        "total "
        "spend may go up.",
    ),
    (
        "Bulk order",
        'One unusually large order. Left out of the "excl. bulk" figures so a single order does '
        "not "
        "hide a weak day.",
    ),
    (
        "Store sales",
        "Orders as placed (before later refunds), cancelled and test orders left out, by the "
        "store's "
        "own day.",
    ),
]


# Database reads that do not depend on each other go out at the same time: each round trip costs
# 0.3 to 0.9 s, so six of them one after another made the Overview take 4 s (measured 2026-11-24).
_READS = ThreadPoolExecutor(max_workers=8, thread_name_prefix="ads-read")


def _together(*reads: Callable[[], Any]) -> list[Any]:
    """Run independent reads at the same time; their answers in order (the first error is
    raised).

    A read no worker has started yet is taken back and run by the thread that waits for it, so a
    read on the pool that waits on other reads (Company, Actions, Campaigns, Creatives) never waits
    on one queued behind it. Waiting with `f.result()` alone could freeze every Ads page: with four
    people opening Company at once, all 8 workers waited on reads none of them could start (shown
    with the tests' fake data, 11 Dec 2026)."""
    futures = [_READS.submit(r) for r in reads]
    return [r() if f.cancel() else f.result() for f, r in zip(futures, reads, strict=True)]


def _kept[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    """Keep the function's answer for the same arguments (data.answer: ANSWER_SECONDS, cleared by
    every write and every Meta read)."""

    @functools.wraps(fn)
    def run(*args: P.args, **kwargs: P.kwargs) -> R:
        key = (fn.__name__, args, tuple(sorted(kwargs.items())))
        return data.answer(key, lambda: fn(*args, **kwargs))

    return run


class InputError(ValueError):
    """A request the page can correct (bad dates, unknown brand or setting)."""


class NotReadyError(Exception):
    """Ads cannot answer yet: `code` is not_configured (no Meta keys) or not_synced (first read not
    finished)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class GoogleNotConnectedError(Exception):
    """Google figures were asked for, but the brand's Google Ads account is not set or not read
    yet."""

    def __init__(self, message: str = "") -> None:
        self.message = message or "Google Ads is not connected for this brand. Choose Meta or All."
        super().__init__(self.message)


@dataclass(frozen=True)
class Ctx:
    """One request's brand, platform, days and rules."""

    brand: str
    platform: str
    key: str
    account: dict[str, Any]
    today: date
    frm: date
    to: date
    cmp: str  # one of COMPARES
    rules: dict[str, float]
    cfrom: date | None = None  # the first day of a custom comparison
    g_key: str | None = None  # the brand's Google Ads account, when it is set and has been read
    g_account: dict[str, Any] | None = None

    @property
    def meta_on(self) -> bool:
        """Whether Meta's figures are in the chosen platforms."""
        return self.platform in ("all", "meta")

    @property
    def google_on(self) -> bool:
        """Whether Google's figures are in the chosen platforms (and can be read)."""
        return self.g_key is not None and self.platform in ("all", "google")

    @property
    def days(self) -> int:
        """Days in the chosen range."""
        return (self.to - self.frm).days + 1

    @property
    def compare(self) -> bool:
        """Whether figures are compared with anything."""
        return self.cmp != "none"

    @property
    def prev_from(self) -> date:
        """First day of the comparison period (as long as the chosen days)."""
        if self.cmp == "previous_year":
            return _year_back(self.frm)
        if self.cmp == "previous_year_dow":
            return self.frm - timedelta(days=364)
        if self.cmp == "custom" and self.cfrom is not None:
            return self.cfrom
        return self.frm - timedelta(days=self.days)

    @property
    def prev_to(self) -> date:
        """Last day of the comparison period."""
        return self.prev_from + timedelta(days=self.days - 1)

    @property
    def done_to(self) -> date:
        """The range's last finished day: today is still running, so the headline figures compare
        the days before it with as many days of the comparison (owner, 18 Dec 2026)."""
        return min(self.to, self.today - timedelta(days=1))

    @property
    def done_days(self) -> int:
        """Finished days in the range (0 for today alone)."""
        return max(0, (self.done_to - self.frm).days + 1)

    @property
    def done_prev_to(self) -> date:
        """Last day of the comparison period, as long as the finished days."""
        return self.prev_from + timedelta(days=self.done_days - 1)

    @property
    def compare_label(self) -> str:
        """The comparison in words, for the page."""
        if self.cmp == "previous_year":
            return "same dates last year"
        if self.cmp == "previous_year_dow":
            return "last year, same weekdays"
        if self.cmp == "custom":
            return f"{self.prev_from:%d %b %Y} – {self.prev_to:%d %b %Y}"
        return "the day before" if self.days == 1 else f"previous {self.days} days"


# The comparisons the page offers (Shopify's, as on the CRO page). Older CRO links may say last_week
# or 4week_avg:
# Ads reads them as the previous period.
COMPARES = ("previous", "previous_year", "previous_year_dow", "custom", "none")


def _year_back(d: date) -> date:
    """The same date a year earlier (29 February becomes the 28th)."""
    return (
        d.replace(year=d.year - 1, day=28)
        if (d.month, d.day) == (2, 29)
        else d.replace(year=d.year - 1)
    )


def _day(v: str | None) -> date | None:
    if not v:
        return None
    try:
        return date.fromisoformat(v[:10])
    except ValueError:
        raise InputError(f"Not a date: {v[:10]!r}. Use YYYY-MM-DD.") from None


def _account(brand: str) -> tuple[str, dict[str, Any]]:
    try:
        check_brand(brand)
    except ValueError as e:
        raise InputError(str(e)) from None
    acc = meta_account(brand)
    if acc is None:
        raise NotReadyError(
            "not_configured",
            f"The {brand} Meta ad account is not set in the server's .env "
            f"({brand.upper()}_META_AD_ACCOUNT_ID and {brand.upper()}_META_ACCESS_TOKEN).",
        )
    row = data.account(acc.key)
    if row is None or row.get("first_day") is None:
        why = (
            f" The last attempt said: {row['last_error']}" if row and row.get("last_error") else ""
        )
        raise NotReadyError(
            "not_synced",
            "The first read of the Meta ad account has not finished yet. It runs in the "
            f"background a minute after the server starts and takes a few minutes.{why}",
        )
    return acc.key, row


def _google(brand: str) -> tuple[str | None, dict[str, Any] | None, str]:
    """The brand's Google Ads account key and row when it can be shown, else (None, None, why)."""
    acc = google_account(brand)
    if acc is None:
        return (
            None,
            None,
            "No Google Ads account is set for this brand yet "
            f"({brand.upper()}_GOOGLE_ADS_CUSTOMER_ID in the server's .env), so there are no "
            "Google figures. Choose Meta or All.",
        )
    row = data.account(acc.key)
    if row is None or row.get("first_day") is None:
        why = (
            f" The last attempt said: {row['last_error']}" if row and row.get("last_error") else ""
        )
        return (
            None,
            None,
            "The first read of the Google Ads account has not finished yet; it runs with the "
            f"hourly Meta read.{why} Choose Meta or All for now.",
        )
    return acc.key, row, ""


def context(
    brand: str,
    platform: str = "all",
    frm: str | None = None,
    to: str | None = None,
    compare: str | None = None,
    cfrom: str | None = None,
) -> Ctx:
    """Resolve a request: the account's days up to today (today is still running), the last 7
    complete days by default, and the comparison (the previous period when none is given)."""
    platform = platform if platform in ("all", "meta", "google") else "all"
    try:
        check_brand(brand)  # before any read that uses it
    except ValueError as e:
        raise InputError(str(e)) from None
    (key, row), saved_rules, (g_key, g_row, g_why) = _together(
        lambda: _account(brand), lambda: data.rules(brand), lambda: _google(brand)
    )
    if platform == "google" and g_key is None:
        raise GoogleNotConnectedError(g_why)
    today = account_today(str(row.get("timezone") or "UTC"))
    end = min(_day(to) or today - timedelta(days=1), today)
    start = min(_day(frm) or end - timedelta(days=6), end)
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise InputError(f"Pick at most {MAX_RANGE_DAYS} days.")
    cmp = compare if compare in COMPARES else "previous"
    first = _day(cfrom) if cmp == "custom" else None
    if cmp == "custom" and first is None:
        cmp = "previous"  # a custom comparison without its first day: the previous period
    if first is not None and first + timedelta(days=(end - start).days) >= start:
        # The comparison runs as many days as the chosen ones: it must end before they start, or
        # shared days make every change look close to nothing (tester review, 18 Dec 2026).
        raise InputError(
            "The comparison must end before the chosen days start: pick an earlier first day."
        )
    return Ctx(
        brand,
        platform,
        key,
        row,
        today,
        start,
        end,
        cmp,
        metrics.rules_for(brand, saved_rules),
        first,
        g_key,
        g_row,
    )


def _done_sides(
    c: Ctx, days: dict[str, Any], store: Any, every: dict[str, Any]
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """(the range's finished days, the comparison over as many days) for the headline changes, or
    None for the first when the range has no running today, and (None, None) when nothing is
    compared or the range is today alone."""
    if not c.compare or not c.done_days:
        return None, None
    prev = _side(days, store, c.prev_from, c.done_prev_to, every)
    if c.done_to >= c.to:
        return None, prev
    return _side(days, store, c.frm, c.done_to, every), prev


def _headline_compare(c: Ctx, cmp: dict[str, Any] | None) -> dict[str, Any] | None:
    """The comparison as the headline changes use it: with today still running, its days end
    as many days after the start as the range's finished days (owner, 18 Dec 2026)."""
    if cmp is None or c.done_to >= c.to:
        return cmp
    if not c.done_days:
        today_note = "Today is still running: its changes show once it is over."
        return {**cmp, "note": " ".join(filter(None, [cmp.get("note"), today_note]))}
    return {**cmp, "to": c.done_prev_to.isoformat(), "label": f"{c.compare_label}, today left out"}


def _info(c: Ctx) -> dict[str, Any]:
    cmp = None
    if c.compare:
        cmp = {
            "key": c.cmp,
            "from": c.prev_from.isoformat(),
            "to": c.prev_to.isoformat(),
            "label": c.compare_label,
        }
        first = c.account.get("first_day")
        if first and c.prev_from.isoformat() < str(first):
            cmp["note"] = (
                f"Meta figures are loaded from {date.fromisoformat(str(first)):%d %b %Y}, so the "
                "comparison has no ad figures before that day."
            )
    return {
        "brand": c.brand,
        "platform": c.platform,
        "from": c.frm.isoformat(),
        "to": c.to.isoformat(),
        "days": c.days,
        "compare": cmp,
        "data_from": data_from(c),
    }


def data_from(c: Ctx) -> str | None:
    """The first day the shown ad figures are complete from: the later first day of the accounts
    shown (Meta, and Google when it is shown). Before it the pages have no ad figures, which is not
    the same as no spend (Home, 8 Dec 2026)."""
    days = [str(c.account["first_day"])] if c.meta_on and c.account.get("first_day") else []
    if c.google_on and c.g_account and c.g_account.get("first_day"):
        days.append(str(c.g_account["first_day"]))
    return max(days) if days else None


def _rate_now(c: Ctx) -> float:
    return data.fx_rate(str(c.account.get("currency") or "USD"), c.today)


# ------------------------------------------------------------------ settings
@_kept
def settings(brand: str) -> dict[str, Any]:
    """Which accounts the page reads, their currency, when each was last read, and the account's
    today."""
    key, row = _account(brand)
    today = account_today(str(row.get("timezone") or "UTC"))
    currency = str(row.get("currency") or "USD")
    expires = row.get("token_expires_at")
    days_left, expired = None, False
    if expires:
        left = datetime.fromisoformat(str(expires)) - datetime.now(UTC)
        # 0 days left can still mean a few hours: only a past moment is "expired" (tester review,
        # 18 Dec 2026).
        days_left, expired = max(0, left.days), left.total_seconds() <= 0
    meta = {
        "platform": "meta",
        "name": row.get("name") or key,
        "currency": currency,
        "timezone": row.get("timezone"),
        "status": row.get("last_status") or "ok",
        "last_read_at": row.get("last_run_at"),
        "last_error": row.get("last_error"),
        "token_days_left": days_left,
        "token_expired": expired,
        "converted_at": data.fx_rate(currency, today) if currency != "USD" else None,
    }
    accounts = [meta]
    g_key, g_row, g_why = _google(brand)
    if g_key and g_row:
        g_currency = str(g_row.get("currency") or "USD")
        accounts.append(
            {
                "platform": "google",
                "name": g_row.get("name") or g_key,
                "currency": g_currency,
                "timezone": g_row.get("timezone"),
                "status": g_row.get("last_status") or "ok",
                "last_read_at": g_row.get("last_run_at"),
                "last_error": g_row.get("last_error"),
                "token_days_left": None,
                "token_expired": False,
                "converted_at": data.fx_rate(g_currency, today) if g_currency != "USD" else None,
            }
        )
    return {
        "brand": brand,
        "reporting_currency": "USD",
        "today": today.isoformat(),
        "data_from": row.get("first_day"),
        "accounts": accounts,
        "product_lines": [{"key": k, "label": label} for k, label, _ in metrics.PRODUCT_LINES],
        "google": {"connected": g_key is not None, "note": g_why or None},
    }


# ------------------------------------------------------------------ shared reads
def _store(c: Ctx, since: date, until: date) -> dict[str, dict[str, Any]]:
    """Store days by ISO date."""
    rows = data.store_days(
        BRAND_STORE[c.brand], STORE_TIMEZONE[c.brand], since, until, c.rules["bulk_order_min"]
    )
    return {str(r["day"]): r for r in rows}


def _meta_days(c: Ctx, since: date, until: date) -> dict[str, dict[str, Any]]:
    return {str(r["day"]): r for r in data.account_days(c.key, since, until)}


def _google_days(c: Ctx, since: date, until: date) -> dict[str, dict[str, Any]]:
    """Google's per day totals (US dollars), or nothing when the brand has no Google account."""
    if c.g_key is None:
        return {}
    return {str(r["day"]): r for r in data.g_days(c.g_key, since, until)}


AD_FIELDS = ("spend", "value", "purchases", "impressions", "clicks")


def _merge(*parts: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per day sums of several platforms' days (spend, claimed value, purchases, impressions,
    clicks). Claimed value is only ever summed per platform for a ROAS, never shown as a total."""
    out: dict[str, dict[str, Any]] = {}
    for part in parts:
        for day, r in part.items():
            t = out.setdefault(day, dict.fromkeys(AD_FIELDS, 0.0))
            for f in AD_FIELDS:
                t[f] += float(r.get(f) or 0)
    return out


def _chosen(c: Ctx, meta: dict[str, Any], google: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The days of the platforms the page asked for."""
    return _merge(*([meta] if c.meta_on else []), *([google] if c.google_on else []))


def _sum(rows: dict[str, dict[str, Any]], since: date, until: date, field: str) -> float:
    total = 0.0
    d = since
    while d <= until:
        total += float((rows.get(d.isoformat()) or {}).get(field) or 0)
        d += timedelta(days=1)
    return total


def _side(
    chosen: dict[str, dict[str, Any]],
    store: dict[str, dict[str, Any]],
    since: date,
    until: date,
    total: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Figures for since..until: spend, claimed value and purchases of the chosen platforms; MER,
    cost per order and total_spend from the spend of every connected platform (`total`, defaults to
    the chosen ones)."""
    spend = _sum(chosen, since, until, "spend")
    value = _sum(chosen, since, until, "value")
    purchases = _sum(chosen, since, until, "purchases")
    every = _sum(total if total is not None else chosen, since, until, "spend")
    sales = _sum(store, since, until, "sales")
    bulk = _sum(store, since, until, "bulk_amount")
    orders = _sum(store, since, until, "orders")
    bulk_orders = _sum(store, since, until, "bulk_orders")
    return {
        "spend": spend,
        "total_spend": every,
        "value": value,
        "purchases": purchases,
        "roas": div(value, spend),
        "cpa": div(spend, purchases),
        "sales": sales,
        "sales_ex_bulk": sales - bulk,
        "orders": orders,
        "mer": div(sales, every),
        "mer_ex_bulk": div(sales - bulk, every),
        "aov": div(sales - bulk, orders - bulk_orders),
        "cost_per_order": div(every, orders),
        "bulk_orders": bulk_orders,
        "bulk_amount": bulk,
    }


def _trend_rows(
    c: Ctx,
    meta: dict[str, Any],
    google: dict[str, Any],
    store: dict[str, Any],
    start: date,
    end: date,
) -> list[dict[str, Any]]:
    """One row a day from `start` to `end`: every platform's spend, store sales, MER and the day's
    colour on the strip."""
    trend: list[dict[str, Any]] = []
    d = start
    while d <= end:
        m = meta.get(d.isoformat()) or {}
        gd = google.get(d.isoformat()) or {}
        s = store.get(d.isoformat()) or {}
        m_spend = float(m.get("spend") or 0)
        g_spend = float(gd.get("spend") or 0)
        spend = m_spend + g_spend
        sales = float(s.get("sales") or 0)
        ex = sales - float(s.get("bulk_amount") or 0)
        day_mer = div(ex, spend)
        trend.append(
            {
                "date": d.isoformat(),
                "meta_spend": round(m_spend, 2),
                "google_spend": round(g_spend, 2) if c.g_key else None,
                "spend": round(spend, 2),
                "sales": round(sales, 2),
                "sales_ex_bulk": round(ex, 2),
                "mer": ratio(sales, spend),
                "mer_ex_bulk": None if day_mer is None else round(day_mer, 2),
                "meta_roas": ratio(float(m.get("value") or 0), m_spend),
                "google_roas": ratio(float(gd.get("value") or 0), g_spend) if c.g_key else None,
                "purchases": float(m.get("purchases") or 0) + float(gd.get("purchases") or 0),
                "orders": int(s.get("orders") or 0),
                "colour": metrics.day_colour(day_mer, c.rules),
                "in_range": c.frm <= d <= c.to,
            }
        )
        d += timedelta(days=1)
    return trend


# ------------------------------------------------------------------ overview
@_kept
def days(brand: str, platform: str, frm: str | None, to: str | None) -> dict[str, Any]:
    """The Overview strip's days by week or month (owner, 7 Dec 2026): one row a day from `frm` to
    `to` (up to 366 days), as in the overview's trend, with the gate lines that colour them."""
    c = context(brand, platform, frm, to, "none", None)
    meta, google, store = _together(
        lambda: _meta_days(c, c.frm, c.to),
        lambda: _google_days(c, c.frm, c.to),
        lambda: _store(c, c.frm, c.to),
    )
    return {
        **_info(c),
        "trend": _trend_rows(c, meta, google, store, c.frm, c.to),
        "gate_lines": {"green": c.rules["gate_green_3d"], "red": c.rules["gate_red"]},
    }


@_kept
def overview(
    brand: str,
    platform: str,
    frm: str | None,
    to: str | None,
    compare: str | None,
    cfrom: str | None = None,
) -> dict[str, Any]:
    """Store sales against ad spend for the range, the scaling gate, the goal, the day strip and the
    platforms."""
    c = context(brand, platform, frm, to, compare, cfrom)
    trend_from = max(
        min(c.frm, c.to - timedelta(days=TREND_MIN_DAYS - 1)),
        c.to - timedelta(days=TREND_MAX_DAYS - 1),
    )
    since = min(c.prev_from, trend_from, c.to - timedelta(days=6))
    meta, google, store, latest, g_latest, rate = _together(
        lambda: _meta_days(c, since, c.to),
        lambda: _google_days(c, since, c.to),
        lambda: _store(c, since, c.to),
        lambda: data.latest_day(c.key),
        lambda: data.g_latest_day(c.g_key) if c.g_key else None,
        lambda: _rate_now(c),
    )
    every = _merge(meta, google)
    chosen = _chosen(c, meta, google)
    cur = _side(chosen, store, c.frm, c.to, every)
    done, prev = _done_sides(c, chosen, store, every)
    keys = [
        "spend",
        "total_spend",
        "sales",
        "sales_ex_bulk",
        "mer",
        "mer_ex_bulk",
        "orders",
        "aov",
        "cost_per_order",
    ]
    if c.platform != "all":
        keys += ["roas", "value", "purchases", "cpa"]
    out_metrics = {
        k: block(cur[k], prev[k] if prev else None, done[k] if done else None) for k in keys
    }

    def mer(n: int) -> float | None:
        s = _side(every, store, c.to - timedelta(days=n - 1), c.to)
        v = s["mer_ex_bulk"]
        return float(v) if v is not None else None

    # The spend call needs every platform's spend for the last days: a platform not read up to the
    # range's end would make MER look better than it is.
    saved = [latest] + ([g_latest] if c.g_key else [])
    complete = all(x is not None and x >= c.to for x in saved)
    week = _side(every, store, c.to - timedelta(days=6), c.to)
    g = metrics.gate(mer(3), mer(7), week["total_spend"] / 7, c.rules, complete)
    trend = _trend_rows(c, meta, google, store, trend_from, c.to)
    goal = c.rules["goal_daily_sales"]
    avg_sales = week["sales_ex_bulk"] / 7

    def platform_row(name: str, days: dict[str, Any], account: str | None) -> dict[str, Any]:
        now_ = _side(days, store, c.frm, c.to, every)
        done_, before = _done_sides(c, days, store, every)
        like = done_ or now_
        return {
            "platform": name,
            "account": account,
            "spend": round(now_["spend"], 2),
            "purchases": now_["purchases"],
            "value": round(now_["value"], 2),
            "roas": ratio(now_["value"], now_["spend"]),
            "cpa": ratio(now_["spend"], now_["purchases"]),
            "prev_roas": ratio(before["value"], before["spend"]) if before else None,
            "prev_spend": round(before["spend"], 2) if before else None,
            "prev_purchases": before["purchases"] if before else None,
            "prev_cpa": ratio(before["spend"], before["purchases"]) if before else None,
            # The figures the prev_ ones are compared with: today left out while it runs.
            "compared": {
                "spend": round(like["spend"], 2),
                "purchases": like["purchases"],
                "roas": ratio(like["value"], like["spend"]),
                "cpa": ratio(like["spend"], like["purchases"]),
            },
            "share_of_spend": round(now_["spend"] / now_["total_spend"] * 100, 1)
            if now_["total_spend"]
            else None,
            **delivery(days),
        }

    def delivery(days: dict[str, Any]) -> dict[str, Any]:
        """Impressions and clicks in the range, and what they cost (the comparison table's
        delivery columns, owner 17 Dec 2026)."""
        spend = _sum(days, c.frm, c.to, "spend")
        imp = _sum(days, c.frm, c.to, "impressions")
        clicks = _sum(days, c.frm, c.to, "clicks")
        return {
            "impressions": int(imp),
            "clicks": int(clicks),
            "ctr": pct(clicks, imp),
            "cpm": ratio(spend * 1000, imp),
            "cpc": ratio(spend, clicks),
        }

    platforms = [platform_row("meta", meta, c.account.get("name"))]
    if c.g_key:
        platforms.append(platform_row("google", google, (c.g_account or {}).get("name")))
    else:
        platforms.append(
            {
                "platform": "google",
                "account": "Not connected yet",
                **dict.fromkeys(
                    (
                        "spend",
                        "purchases",
                        "value",
                        "roas",
                        "cpa",
                        "prev_roas",
                        "prev_spend",
                        "prev_purchases",
                        "prev_cpa",
                        "impressions",
                        "clicks",
                        "ctr",
                        "cpm",
                        "cpc",
                    ),
                    None,
                ),
                "share_of_spend": None,
            }
        )
    currency = str(c.account.get("currency") or "USD")
    notes = [
        "Platform sales are what Meta and Google each claim. They are never added together: the "
        "total is the store's own sales.",
        "MER, cost per order and the spend call use the spend of every connected platform "
        + (
            "(Meta and Google)."
            if c.g_key
            else "(Meta only: Google Ads is not connected for this brand yet)."
        ),
        "Store sales are orders as placed (before later refunds), by the store's own day; ad "
        "figures are by each ad account's day.",
    ]
    if latest is not None and latest < c.to:
        notes.insert(
            0,
            f"Meta figures are saved up to {latest:%d %b} so far; the days after it are read in "
            "the next round, so spend and MER for those days are not complete yet.",
        )
    if c.g_key and g_latest is not None and g_latest < c.to:
        notes.insert(
            0,
            f"Google figures are saved up to {g_latest:%d %b} so far; the days after it are read "
            "in the next round.",
        )
    if currency != "USD":
        notes.append(
            f"Meta is billed in {currency} and shown in dollars at the rate set on the Rules tab "
            f"(now {currency} {rate:g} = $1)."
        )
    info = _info(c)
    return {
        **info,
        "compare": _headline_compare(c, info["compare"]),
        "metrics": out_metrics,
        "gate": g,
        # False while a platform is not saved up to the range's last day: its spend is missing, so
        # MER reads too high (Today's store line and Not spending cards rely on it).
        "complete": complete,
        "platforms": platforms,
        # The table's total row: every connected platform's delivery (the store gives sales).
        "ad_total": delivery(every),
        "platform_lines": metrics.platform_lines(platforms),
        "trend": trend,
        "meta_saved_to": latest.isoformat() if latest else None,
        "google_saved_to": g_latest.isoformat() if g_latest else None,
        "goal": {
            "daily_sales_goal": goal,
            "avg_sales_7d": round(avg_sales),
            "avg_spend_7d": round(week["total_spend"] / 7),
            "mer_7d": g["mer_7d"],
            "pct_of_goal": round(avg_sales / goal * 100) if goal else 0,
            "gap": max(0, round(goal - avg_sales)),
            "spend_needed": round(goal / g["mer_7d"]) if g["mer_7d"] else None,
        },
        "bulk": {
            "min_order": c.rules["bulk_order_min"],
            "orders": int(cur["bulk_orders"]),
            "amount": round(cur["bulk_amount"], 2),
        },
        "targets": {
            "roas": c.rules["target_roas"],
            "mer": c.rules["target_mer"],
            "mer_floor": c.rules["mer_floor"],
        },
        "gate_lines": {"green": c.rules["gate_green_3d"], "red": c.rules["gate_red"]},
        "notes": notes,
    }


# ------------------------------------------------------------------ per ad and per campaign
def _windows(c: Ctx) -> dict[str, dict[str, dict[str, Any]]]:
    """{ad id: {window: Totals, 'raw_<window>': the video sums}} for cur, prev, d3, d7 and d14."""
    out: dict[str, dict[str, Any]] = defaultdict(dict)
    for r in data.ad_windows(c.key, c.frm, c.to, c.prev_from, c.prev_to):
        out[str(r["ad_id"])][str(r["w"])] = r
    return out


def _totals(r: dict[str, Any] | None, video: bool) -> Totals:
    if not r:
        return Totals()
    imp = int(r.get("impressions") or 0)
    return Totals(
        spend=float(r.get("spend") or 0),
        purchases=float(r.get("purchases") or 0),
        value=float(r.get("value") or 0),
        impressions=imp,
        vimp=imp if video else 0,
        clicks=int(r.get("clicks") or 0),
        lpv=int(r.get("lpv") or 0),
        atc=int(r.get("atc") or 0),
        v3=int(r.get("v3") or 0),
        ic=int(r.get("ic") or 0),
    )


def _days_since(ts: Any, now: datetime) -> float | None:
    """Days (with fractions) from a saved moment to `now`, or None without a readable one."""
    if not ts:
        return None
    try:
        return (now - datetime.fromisoformat(str(ts))).total_seconds() / 86400
    except (ValueError, TypeError):  # unreadable, or a moment written without its time zone
        log.info("Unreadable moment %r: its age is left unknown.", ts)
        return None


def _local_day(ts: Any, c: Ctx) -> date | None:
    if not ts:
        return None
    try:
        return account_today(
            str(c.account.get("timezone") or "UTC"), datetime.fromisoformat(str(ts))
        )
    except ValueError:
        return None


def _ads(c: Ctx) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, dict[str, Any]]]:
    """Every ad worth showing (active, or with spend in the windows) as the page's ad rows, plus the
    structure and the raw windows."""
    st, win, rate = _together(
        lambda: data.structure(c.key), lambda: _windows(c), lambda: _rate_now(c)
    )
    camps = {x["id"]: x for x in st["campaigns"]}
    sets = {x["id"]: x for x in st["ad_sets"]}
    judge = metrics.verdict_by_sheet if sheet_test_rule_on() else metrics.verdict
    specific = specific_rules(c.brand)
    rows = []
    now = datetime.now(UTC)
    for a in st["ads"]:
        w = win.get(a["id"], {})
        if a.get("status") != "ACTIVE" and not w:
            continue
        camp = camps.get(a["campaign_id"]) or {"id": a["campaign_id"], "name": "(unknown campaign)"}
        ctype = _campaign_kind(camp, rate)
        video = a.get("format") == "video"
        cur, prev, d3, d7, d14 = (
            _totals(w.get(k), video) for k in ("cur", "prev", "d3", "d7", "d14")
        )
        if a.get("lt_spend") is not None:
            life = Totals(
                spend=float(a["lt_spend"]) / rate,
                purchases=float(a.get("lt_purchases") or 0),
                value=float(a.get("lt_value") or 0) / rate,
            )
        else:
            life = Totals(spend=d14.spend, purchases=d14.purchases, value=d14.value)
        if life.spend < d14.spend:  # lifetime is refreshed nightly: never below the last 14 days
            life = Totals(spend=d14.spend, purchases=d14.purchases, value=d14.value)
        line = metrics.product_line(str(camp.get("name") or ""))
        where = {"id": a["id"], "ad_set_id": a["ad_set_id"], "campaign_id": camp["id"]}
        mine, used = ad_rules.numbers_for_ad(c.rules, specific, {**where, "product_line": line})
        verdict, reason = metrics.proven_winner_kept(
            judge(d3, d7, life, ctype == "abo", mine), d7, d14, life, mine
        )
        if used:  # say why the verdict differs from the brand rules
            reason += " Own rule: " + ", ".join(f"\u201c{u['name']}\u201d" for u in used) + "."
        launched = _local_day(a.get("created_time"), c)
        raw = w.get("cur") or {}
        p25, p50, p75, p95 = (int(raw.get(k) or 0) for k in ("p25", "p50", "p75", "p95"))
        plays = int(raw.get("plays") or 0)
        with_video = metrics.has_video(a.get("format"), p25)
        name = str(a.get("name") or "")
        parts = [p.strip() for p in name.split("|")]
        rows.append(
            {
                "id": a["id"],
                "code": metrics.ad_code(name),
                "name": name,
                "hook": parts[1] if len(parts) > 1 else "",
                "format": "video" if video else "image",
                "status": a.get("status"),
                "post_id": a.get("post_id"),
                "campaign_id": camp["id"],
                "campaign": camp.get("name"),
                "campaign_type": ctype,
                "product_line": line,
                "ad_set": (sets.get(a["ad_set_id"]) or {}).get("name", ""),
                "ad_set_id": a["ad_set_id"],
                "launched": launched.isoformat() if launched else None,
                "days_live": max(0, (c.to - launched).days + 1) if launched else None,
                # Real age, for the 72-hour rules (owner, 18 Dec 2026); days_live counts to c.to.
                "age_days": _days_since(a.get("created_time"), now),
                "is_new": bool(launched and (c.to - launched).days < 7),
                "verdict": verdict,
                "reason": reason,
                # The rules for specific ads that changed this ad's numbers (ADS_AD_RULES).
                "own_rules": used,
                "weakest": metrics.weakest(
                    video, d14 if d14.impressions > cur.impressions else cur
                ),
                "spend": round(cur.spend, 2),
                "purchases": cur.purchases,
                "value": round(cur.value, 2),
                "roas": ratio(cur.value, cur.spend),
                "cpa": ratio(cur.spend, cur.purchases),
                "prev_roas": ratio(prev.value, prev.spend),
                "roas_3d": ratio(d3.value, d3.spend),
                "roas_7d": ratio(d7.value, d7.spend),
                "roas_14d": ratio(d14.value, d14.spend),
                "spend_7d": round(d7.spend, 2),
                # Ads > Today's "not spending" check (owner, 11 Dec 2026).
                "spend_3d": round(d3.spend, 2),
                "purchases_7d": d7.purchases,
                "lifetime": {
                    "spend": round(life.spend, 2),
                    "purchases": life.purchases,
                    "roas": ratio(life.value, life.spend),
                },
                "impressions": cur.impressions,
                "ctr": pct(cur.clicks, cur.impressions),
                "cpm": ratio(cur.spend * 1000, cur.impressions),
                "lpv": cur.lpv,
                "atc": cur.atc,
                "atc_rate": pct(cur.atc, cur.lpv),
                "purchase_rate": pct(cur.purchases, cur.atc),
                "video": {
                    "hook_rate": pct(cur.v3, cur.vimp),
                    "hook_25": pct(p25, cur.vimp),
                    "to_50": pct(p50, p25),
                    "to_75": pct(p75, p50),
                    "to_95": pct(p95, p75),
                    "avg_watch_s": round(float(raw.get("watch_s") or 0) / plays) if plays else None,
                    "length_s": float(a["video_length_s"])
                    if a.get("video_length_s") is not None
                    else None,
                    # The media buyer's sheet (owner, 10 Dec 2026): shares of all impressions.
                    "sheet_hook_rate": metrics.hook_rate(p25, cur.impressions),
                    "hold_rate": _hold_rate(raw),
                }
                if with_video
                else None,
                "prev_spend": round(prev.spend, 2),
                "opening": hook_of(a.get("primary_text"))[0],
                "_ctype": ctype,
                "_text": f"{a.get('primary_text') or ''}\n{a.get('headline') or ''}",
                "_primary": str(a.get("primary_text") or ""),
                "_headline": str(a.get("headline") or ""),
                "_life": life,
                "_rules": mine,
                "_d3": d3,
                "_d7": d7,
                "_cur": cur,
                "_prev": prev,
            }
        )
    return rows, st, win


def _hold_rate(raw: dict[str, Any]) -> float | None:
    """ThruPlays ÷ the impressions of the days that carry them (none before 10 Dec 2026, or before
    new-database-sql/ads_thruplays.sql is run)."""
    if raw.get("thruplays") is None:
        return None
    return metrics.hold_rate(float(raw["thruplays"]), float(raw.get("tp_impressions") or 0))


@_kept
def every_ad_lifetime(brand: str) -> dict[str, Any]:
    """Every Meta ad the account has, paused and archived ones included, with its lifetime totals
    in US dollars, its landing page and the ad account's id, for the Creative briefs: they judge a
    creative by all its copies added up (owner, 10 Dec 2026, work-lists decision 6)."""
    c = _recent(brand)
    st, links, rate = _together(
        lambda: data.structure(c.key), lambda: data.ad_links(c.key), lambda: _rate_now(c)
    )
    camps = {x["id"]: x for x in st["campaigns"]}
    sets = {x["id"]: x for x in st["ad_sets"]}
    ads = []
    for a in st["ads"]:
        camp = camps.get(a["campaign_id"]) or {}
        daily = camp.get("daily_budget")
        budget = float(daily) / rate if daily is not None else None
        spend = float(a.get("lt_spend") or 0) / rate
        value = float(a.get("lt_value") or 0) / rate
        name = str(a.get("name") or "")
        ads.append(
            {
                "id": str(a["id"]),
                "code": metrics.ad_code(name),
                "name": name,
                "status": a.get("status"),
                "format": a.get("format"),
                "campaign": camp.get("name"),
                "campaign_type": metrics.campaign_type(
                    str(camp.get("name") or ""),
                    camp.get("objective"),
                    budget,
                    lifetime=metrics.has_lifetime_budget(camp),
                ),
                "product_line": metrics.product_line(str(camp.get("name") or "")),
                "ad_set": (sets.get(a["ad_set_id"]) or {}).get("name", ""),
                "ad_set_id": a["ad_set_id"],
                "lifetime": {
                    "spend": round(spend, 2),
                    "purchases": float(a.get("lt_purchases") or 0),
                    "value": round(value, 2),
                    "roas": ratio(value, spend),
                },
            }
        )
    acc = meta_account(brand)
    return {
        "ads": ads,
        "links": links,
        "account_id": acc.account_id.removeprefix("act_") if acc else None,
    }


def ad_spend_with_links(brand: str, frm: str, to: str) -> dict[str, Any]:
    """Every Meta ad with spend in frm..to (store-local days, YYYY-MM-DD) and the page it links to,
    for CRO's "Ads x landing pages" (2026-11-30): spend, Meta purchases and value, landing page
    views, impressions (CRO's drop points, 8 Dec 2026) and the link. Ads without a saved link are
    counted in `unlinked_spend`."""
    c = context(brand, "meta", frm, to)
    (rows, _st, _w), links = _together(lambda: _ads(c), lambda: data.ad_links(c.key))
    out, unlinked = [], 0.0
    for a in rows:
        if not a["spend"]:
            continue
        link = links.get(str(a["id"]))
        if not link:
            unlinked += a["spend"]
            continue
        out.append(
            {
                "id": a["id"],
                "name": a["name"],
                "campaign": a["campaign"],
                "spend": a["spend"],
                "purchases": a["purchases"],
                "value": a["value"],
                "lpv": a["lpv"],
                "impressions": a["impressions"],
                "link_url": link,
            }
        )
    return {
        "from": c.frm.isoformat(),
        "to": c.to.isoformat(),
        "ads": out,
        "unlinked_spend": round(unlinked, 2),
    }


def _public(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if not k.startswith("_")}


@_kept
def creatives(
    brand: str,
    frm: str | None,
    to: str | None,
    compare: str | None = None,
    cfrom: str | None = None,
) -> dict[str, Any]:
    """Every Meta ad with its verdict, figures and video drop-off; the winners bench; the account
    average."""
    c = context(brand, "meta", frm, to, compare, cfrom)
    (rows, _st, _w), acct = _together(
        lambda: _ads(c), lambda: data.account_days(c.key, c.frm, c.to)
    )
    rows.sort(key=lambda a: -a["spend"])
    counts: dict[str, int] = defaultdict(int)
    for a in rows:
        counts[a["verdict"]] += 1
    r = c.rules
    bench = [a for a in rows if metrics.proven(a["_life"], a["_rules"])]
    bench.sort(key=lambda a: -(a["lifetime"]["roas"] or 0))

    def tot(f: str) -> float:
        return sum(float(x.get(f) or 0) for x in acct)

    return {
        **_info(c),
        "ads": [_public(a) for a in rows],
        "counts": dict(counts),
        "winners": [a["id"] for a in bench[:10]],
        "targets": {
            "roas": r["target_roas"],
            "test_spend": r["test_spend"],
            "proven_spend": r["proven_spend"],
        },
        "account": {
            "roas": ratio(tot("value"), tot("spend")),
            "ctr": pct(tot("clicks"), tot("impressions")),
            "atc_rate": pct(tot("atc"), tot("lpv")),
            "hook_rate": pct(tot("v3"), tot("vimp")),
            "cpa": ratio(tot("spend"), tot("purchases")),
        },
    }


def _campaign_rows(c: Ctx, rows: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    st = data.structure(c.key)
    if rows is None:
        rows, st, _w = _ads(c)
    rate = _rate_now(c)
    specific = specific_rules(c.brand)
    by_camp: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for a in rows:
        by_camp[a["campaign_id"]].append(a)
    out = []
    for camp in st["campaigns"]:
        mine = by_camp.get(camp["id"], [])
        if camp.get("status") != "ACTIVE" and not any(a["spend"] or a["spend_7d"] for a in mine):
            continue
        budget = (
            float(camp["daily_budget"]) / rate if camp.get("daily_budget") is not None else None
        )
        ctype = metrics.campaign_type(
            str(camp.get("name") or ""),
            camp.get("objective"),
            budget,
            lifetime=metrics.has_lifetime_budget(camp),
        )
        line = metrics.product_line(str(camp.get("name") or ""))
        r_camp, used = ad_rules.numbers_for_campaign(c.rules, specific, str(camp["id"]), line)

        def win(attr: str, items: list[dict[str, Any]]) -> tuple[float, float]:
            return (sum(a[attr].spend for a in items), sum(a[attr].value for a in items))

        sp7, v7 = win("_d7", mine)
        sp3, v3 = win("_d3", mine)
        # By the ad set's id, not its name: two copies named alike ("Broad US") stay two rows
        # (tester review, 18 Dec 2026).
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for a in mine:
            groups[str(a["ad_set_id"])].append(a)
        health = None
        if ctype == "cbo":
            delivering = [a for a in mine if a["_d3"].spend > 0]
            top = max(mine, key=lambda a: a["spend_7d"], default=None)
            changed_days = _days_since(camp.get("budget_changed_at"), datetime.now(UTC))
            health = {
                "delivering_ads": len(delivering),
                "min_ads": int(r_camp["cbo_min_ads"]),
                "max_ads": int(r_camp["cbo_max_ads"]),
                "own_rules": used,
                "changed_days": changed_days,
                "top_ad": top["code"] if top else None,
                "top_ad_share": round(top["spend_7d"] / sp7 * 100) if top and sp7 else None,
                "call": metrics.budget_call(
                    budget or 0, div(v7, sp7) or 0, div(v3, sp3) or 0, changed_days, r_camp
                ),
            }
        out.append(
            {
                **_figures_of(mine, c.compare),
                "id": camp["id"],
                "platform": "meta",
                "name": camp.get("name"),
                "type": ctype,
                "type_label": TYPE_LABEL[ctype],
                "product_line": metrics.product_line(str(camp.get("name") or "")),
                "status": camp.get("status"),
                "is_brand": False,
                "daily_budget": None if ctype == "abo" or budget is None else round(budget, 2),
                "roas_3d": ratio(v3, sp3),
                "roas_7d": ratio(v7, sp7),
                "frequency": None,
                "groups": sorted(
                    (
                        {
                            **_figures_of(g, c.compare),
                            "id": set_id,
                            "name": g[0]["ad_set"],
                            "kind": "ad_set",
                            "ads": len(g),
                            "active_ads": sum(1 for a in g if a["status"] == "ACTIVE"),
                            "roas_3d": _roas_in(g, "_d3"),
                        }
                        for set_id, g in groups.items()
                    ),
                    key=lambda g: -float(g["spend"] or 0),
                ),
                "ads": len(mine),
                "active_ads": sum(1 for a in mine if a["status"] == "ACTIVE"),
                "health": health,
            }
        )
    out.sort(key=lambda x: -float(x["spend"] or 0))
    return out


def _figures_of(ads: list[dict[str, Any]], compare: bool) -> dict[str, Any]:
    """A campaign's or ad set's figures from its ads' rows, with the comparison days' figures
    under "prev" when a comparison is chosen (team feedback, 12 Dec 2026)."""
    now = metrics.row_figures(metrics.add_up(a["_cur"] for a in ads))
    before = metrics.row_figures(metrics.add_up(a["_prev"] for a in ads)) if compare else None
    return {**now, "prev": before}


def _roas_in(ads: list[dict[str, Any]], window: str) -> float | None:
    """The ROAS of several ads over one of their windows ("_d3", "_d7")."""
    t = metrics.add_up(a[window] for a in ads)
    return ratio(t.value, t.spend)


@_kept
def campaigns(
    brand: str,
    platform: str,
    frm: str | None,
    to: str | None,
    compare: str | None = None,
    cfrom: str | None = None,
) -> dict[str, Any]:
    """Every campaign that is active or spent: Meta's with CBO health and their ad sets, Google's
    with their ad groups or asset groups."""
    c = context(brand, platform, frm, to, compare, cfrom)
    meta_rows, google_rows = _together(
        lambda: _campaign_rows(c) if c.meta_on else [],
        lambda: _google_campaign_rows(c) if c.google_on else [],
    )
    rows = sorted(meta_rows + google_rows, key=lambda x: -float(x["spend"] or 0))
    return {**_info(c), "targets": {"roas": c.rules["target_roas"]}, "campaigns": rows}


def _by_item(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(r["item"]): r for r in rows}


def _google_campaign_rows(c: Ctx) -> list[dict[str, Any]]:
    """Google campaigns with their figures for the range, the comparison, the last 3 and 7 days, and
    their ad groups or asset groups."""
    if c.g_key is None:
        return []
    key = c.g_key
    currency = str((c.g_account or {}).get("currency") or "USD")
    camps, cur, prev, d3, d7, groups, prev_groups, rate = _together(
        lambda: data.g_campaigns(key),
        lambda: _by_item(data.g_sum(key, "campaign", c.frm, c.to)),
        lambda: _by_item(data.g_sum(key, "campaign", c.prev_from, c.prev_to)) if c.compare else {},
        lambda: _by_item(data.g_sum(key, "campaign", c.to - timedelta(days=2), c.to)),
        lambda: _by_item(data.g_sum(key, "campaign", c.to - timedelta(days=6), c.to)),
        lambda: data.g_sum(key, "group", c.frm, c.to),
        lambda: _by_item(data.g_sum(key, "group", c.prev_from, c.prev_to)) if c.compare else {},
        lambda: data.fx_rate(currency, c.today),
    )
    by_camp: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for g in groups:
        by_camp[str(g["campaign_id"])].append(g)

    def f(r: dict[str, Any] | None, field: str) -> float:
        return float((r or {}).get(field) or 0)

    out = []
    for camp in camps:
        cid = str(camp["id"])
        now_, before = cur.get(cid), prev.get(cid)
        status = GOOGLE_STATUS.get(str(camp.get("status") or ""), str(camp.get("status") or ""))
        if status != "ACTIVE" and not f(now_, "spend") and not f(d7.get(cid), "spend"):
            continue
        name = str(camp.get("name") or "")
        ctype = CHANNEL_TYPE.get(str(camp.get("channel") or ""), "other")
        budget = camp.get("daily_budget")
        out.append(
            {
                **_google_figures(now_, (before or {}) if c.compare else None),
                "id": cid,
                "platform": "google",
                "name": name,
                "type": ctype,
                "type_label": TYPE_LABEL.get(ctype, "Other"),
                "product_line": metrics.product_line(name),
                "status": status,
                "is_brand": "brand" in name.lower(),
                "daily_budget": round(float(budget) / rate, 2) if budget is not None else None,
                "roas_3d": ratio(f(d3.get(cid), "value"), f(d3.get(cid), "spend")),
                "roas_7d": ratio(f(d7.get(cid), "value"), f(d7.get(cid), "spend")),
                "frequency": None,
                "groups": sorted(
                    (
                        {
                            **_google_figures(
                                g, (prev_groups.get(str(g["item"])) or {}) if c.compare else None
                            ),
                            "name": str(g.get("label") or g["item"]),
                            "kind": str(g.get("extra") or "ad_group"),
                            "ads": None,
                            "active_ads": None,
                        }
                        for g in by_camp.get(cid, [])
                        if f(g, "spend") or f(g, "purchases")
                    ),
                    key=lambda g: -float(g["spend"] or 0),
                ),
                "ads": None,
                "active_ads": None,
                "health": None,
            }
        )
    return out


def _google_totals(r: dict[str, Any] | None) -> metrics.Totals:
    """A Google campaign's or group's row (already in US dollars) as totals: Google gives no
    landing-page views, add to cart or checkouts."""
    r = r or {}
    return metrics.Totals(
        spend=float(r.get("spend") or 0),
        purchases=float(r.get("purchases") or 0),
        value=float(r.get("value") or 0),
        impressions=int(r.get("impressions") or 0),
        clicks=int(r.get("clicks") or 0),
    )


def _google_figures(now: dict[str, Any] | None, before: dict[str, Any] | None) -> dict[str, Any]:
    """A Google campaign's or group's figures, with the comparison days' under "prev" (None when no
    comparison is chosen; a row with nothing in those days compares with zeros)."""
    figures = metrics.figures_without_funnel(_google_totals(now))
    prev = metrics.figures_without_funnel(_google_totals(before)) if before is not None else None
    return {**figures, "prev": prev}


# ------------------------------------------------------------------ funnel
FUNNEL_META = list(metrics.FUNNEL_STEPS)  # the Daily sheet's funnel (metrics.py)


FUNNEL_GOOGLE = [("impressions", "Impressions"), ("clicks", "Clicks"), ("purchases", "Purchases")]


def _steps(
    cur: dict[str, float],
    prev: dict[str, float] | None,
    steps: list[tuple[str, str]] = FUNNEL_META,
) -> list[dict[str, Any]]:
    out = []
    for i, (key, label) in enumerate(steps):
        before = steps[i - 1][0] if i else None
        out.append(
            {
                "key": key,
                "label": label,
                "value": cur[key],
                "previous": prev[key] if prev else None,
                "change_pct": round((cur[key] / prev[key] - 1) * 100, 1)
                if prev and prev[key]
                else None,
                "rate": pct(cur[key], cur[before]) if before else None,
                "previous_rate": pct(prev[key], prev[before]) if before and prev else None,
            }
        )
    return out


@_kept
def funnel(
    brand: str,
    platform: str,
    frm: str | None,
    to: str | None,
    compare: str | None,
    cfrom: str | None = None,
) -> dict[str, Any]:
    """Meta's funnel from impression to purchase, and the store's orders and AOV, against the
    comparison."""
    c = context(brand, platform, frm, to, compare, cfrom)
    meta, google, store = _together(
        lambda: _meta_days(c, c.prev_from, c.to),
        lambda: _google_days(c, c.prev_from, c.to),
        lambda: _store(c, c.prev_from, c.to),
    )

    def span(
        days: dict[str, Any], steps: list[tuple[str, str]], since: date, until: date
    ) -> dict[str, float]:
        return {k: _sum(days, since, until, k) for k, _ in steps}

    every = _merge(meta, google)
    s = _side(every, store, c.frm, c.to)
    b = _side(every, store, c.prev_from, c.prev_to) if c.compare else None
    meta_part = None
    if c.meta_on:
        meta_part = {
            "steps": _steps(
                span(meta, FUNNEL_META, c.frm, c.to),
                span(meta, FUNNEL_META, c.prev_from, c.prev_to) if c.compare else None,
            )
        }
    google_part = None
    if c.google_on:
        google_part = {
            "steps": _steps(
                span(google, FUNNEL_GOOGLE, c.frm, c.to),
                span(google, FUNNEL_GOOGLE, c.prev_from, c.prev_to) if c.compare else None,
                FUNNEL_GOOGLE,
            ),
            "note": "Google reports clicks and purchases only; it has no page-view or cart steps.",
        }
    return {
        **_info(c),
        "meta": meta_part,
        "google": google_part,
        "store": {
            "sessions": block(None, None),
            "orders": block(s["orders"], b["orders"] if b else None),
            "conversion_rate": block(None, None),
            "aov": block(s["aov"], b["aov"] if b else None),
        },
        "notes": [
            "Store sessions and conversion rate are on the Conversion (CRO) page; they are not "
            "repeated here yet.",
            *(
                []
                if c.g_key
                else ["Google Ads is not connected for this brand, so its funnel is not shown."]
            ),
        ],
    }


# ------------------------------------------------------------------ funnel of one group
GROUP_FUNNEL_DAYS = (7, 30)  # the work lists judge on 7 days, the briefs on 30
MOST_GROUP_ADS = 300
OUTBOUND_NOTE = (
    "Clicks here are outbound clicks: link clicks per ad come once "
    "new-database-sql/ads_thruplays.sql is run."
)


@_kept
def group_funnel(
    brand: str, days: int, ad_set: str | None = None, ads: tuple[str, ...] = ()
) -> dict[str, Any]:
    """The funnel of one ad set, or of a group of ads (a creative with its versions, or a product's
    ads as Creative tags them), over the last `days` complete days: each step with the share kept
    and lost and what one person reaching it cost (owner, 10 Dec 2026). Read only when a row of a
    work list is opened (light pages)."""
    if days not in GROUP_FUNNEL_DAYS:
        raise InputError(f"days must be one of {', '.join(map(str, GROUP_FUNNEL_DAYS))}.")
    if not ad_set and not ads:
        raise InputError("Say which ad set or which ads.")
    if len(ads) > MOST_GROUP_ADS:
        raise InputError(f"At most {MOST_GROUP_ADS} ads in one funnel.")
    base = context(brand, "meta")
    c = replace(base, frm=base.to - timedelta(days=days - 1))
    st, win = _together(lambda: data.structure(c.key), lambda: _windows(c))
    ids = set(ads) or {str(a["id"]) for a in st["ads"] if str(a.get("ad_set_id")) == ad_set}
    rows = [win[i]["cur"] for i in ids if "cur" in win.get(i, {})]
    sums = {k: sum(float(r.get(k) or 0) for r in rows) for k, _ in metrics.FUNNEL_STEPS}
    outbound = bool(rows) and "link_clicks" not in rows[0]
    if outbound:
        sums["link_clicks"] = sum(float(r.get("clicks") or 0) for r in rows)
    spend = round(sum(float(r.get("spend") or 0) for r in rows), 2)
    return {
        "brand": brand,
        "from": c.frm.isoformat(),
        "to": c.to.isoformat(),
        "days": days,
        "ads": len(ids),
        "spend": spend,
        "steps": metrics.funnel_drops(sums, spend),
        "note": OUTBOUND_NOTE if outbound else None,
    }


# ------------------------------------------------------------------ ABO to CBO gap
def _scaling(camps: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The scaling campaign of each product line: its CBO that spent the most in the range."""
    out: dict[str, dict[str, Any]] = {}
    for x in camps:
        line = x["product_line"]
        if (
            x["type"] == "cbo"
            and line != "all"
            and (line not in out or x["spend"] > out[line]["spend"])
        ):
            out[line] = x
    return out


def _gap_verdict(
    ready: bool, already: bool, has_target: bool, verdict: str, life: Totals, r: dict[str, float]
) -> str:
    if not has_target:
        return "watch" if ready else "stop" if verdict == "stop" else "early"
    if already:
        return "already"
    if ready:
        return "add"
    if verdict == "stop":
        return "stop"
    return "watch" if life.roas > r["move_cbo_roas"] and life.purchases >= 1 else "early"


NO_SCALING_NOTE = {
    True: "This campaign's name names no product, so there is no scaling campaign for its winners.",
    False: "This product has no scaling campaign: proven ads stay in testing.",
}


def _gap_pairs(
    c: Ctx, rows: list[dict[str, Any]], camps: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """The live test ads of each ABO campaign against its product's scaling campaign (owner, 12 Dec
    2026: only ads still running in testing are judged)."""
    by_id = {x["id"]: x for x in camps}
    cbo_posts: dict[str, set[str]] = defaultdict(set)
    for a in rows:
        if a["_ctype"] == "cbo" and a["post_id"]:
            cbo_posts[a["product_line"]].add(a["post_id"])
    scale = _scaling(camps)
    tests: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for a in rows:
        if a["_ctype"] == "abo" and a["status"] == "ACTIVE" and a["lifetime"]["spend"] > 0:
            tests[a["campaign_id"]].append(a)
    order = {"add": 0, "watch": 1, "already": 2, "stop": 3, "early": 4}
    pairs = []
    for cid, ads in tests.items():
        line = ads[0]["product_line"]
        target = scale.get(line)
        out = [_gap_row(c, a, target, cbo_posts[line]) for a in ads]
        out.sort(key=lambda r: (order[r["verdict"]], -(r["roas"] or 0)))
        pairs.append(
            {
                "test_campaign": (by_id.get(cid) or {}).get("name") or ads[0]["campaign"],
                "scale_campaign": target["name"] if target else None,
                "scale_campaign_id": target["id"] if target else None,
                "product_line": line,
                "missing": sum(1 for r in out if r["verdict"] == "add"),
                "rows": out,
                "note": None if target else NO_SCALING_NOTE[line == "all"],
            }
        )
    pairs.sort(key=lambda p: -p["missing"])
    return pairs


def _gap_row(
    c: Ctx, a: dict[str, Any], target: dict[str, Any] | None, cbo_posts: set[str]
) -> dict[str, Any]:
    life = a["_life"]
    ready = metrics.ready_for_cbo(life, a["_rules"])
    already = bool(a["post_id"] and a["post_id"] in cbo_posts)
    v = _gap_verdict(ready, already, target is not None, a["verdict"], life, a["_rules"])
    if v == "already" and target:
        why = f"Already running in {target['name']}."
    elif ready:
        why = (
            f"Lifetime ROAS {life.roas:.2f} with {int(life.purchases)} purchases on "
            f"${round(life.spend):,}."
        )
    else:
        why = a["reason"]
    return {
        "id": a["id"],
        "code": a["code"],
        "name": a["name"],
        "status": a["status"],
        "post_id": a["post_id"],
        "verdict": v,
        "why": why,
        "spend": a["lifetime"]["spend"],
        "purchases": a["lifetime"]["purchases"],
        "roas": a["lifetime"]["roas"],
        "cpa": ratio(life.spend, life.purchases),
        "ctr": a["ctr"],
        "roas_7d": a["roas_7d"],
    }


def _is_delivering(a: dict[str, Any]) -> bool:
    """Running now and spent in the last 3 days: an ad paused today no longer counts towards a
    scaling campaign's most ads and is never named to pause (reviewer, 12 Dec 2026)."""
    return bool(a["status"] == "ACTIVE" and a["_d3"].spend > 0)


def _move_steps(m: dict[str, Any]) -> list[str]:
    """The pause and budget lines of one scaling campaign's changes, in the order to make them."""
    out = []
    if m["pause"]:
        names = ", ".join(str(a["name"]) for a in m["pause"])
        out.append(f"First pause {names}: the campaign may deliver {m['max_ads']} ads at most.")
    if b := m["budget"]:
        out.append(
            f"Then raise its daily budget by at most {b['pct']:g}%: "
            f"${b['now']:,.0f} to ${b['to']:,.0f}."
        )
    elif m.get("budget_held"):
        out.append(BUDGET_HELD)
    return out


BUDGET_HELD = "Leave its budget for now: it changed in the last 72 hours."


def _cbo_moves(
    c: Ctx, rows: list[dict[str, Any]], camps: list[dict[str, Any]], pairs: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """The changes each scaling campaign needs (owner, 12 Dec 2026): the winners to add from their
    existing post, its weakest ads to pause first when it would pass its most delivering ads, and
    one budget step. A campaign already past its most ads gets its pauses even with nothing to
    add."""
    adds: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in pairs:
        for r in p["rows"]:
            if r["verdict"] == "add":
                adds[p["scale_campaign_id"]].append({**r, "test_campaign": p["test_campaign"]})
    out = []
    for target in _scaling(camps).values():
        delivering = [
            {
                "id": a["id"],
                "name": a["name"],
                "roas_7d": a["roas_7d"],
                "spend_7d": a["spend_7d"],
                "age_days": a["age_days"],
            }
            for a in rows
            if _is_delivering(a) and a["campaign_id"] == target["id"]
        ]
        mine = adds.get(target["id"], [])
        r_camp, _used = ad_rules.numbers_for_campaign(
            c.rules, specific_rules(c.brand), str(target["id"]), str(target["product_line"])
        )
        move = metrics.cbo_move(mine, delivering, target["daily_budget"], r_camp)
        if move["budget"] and metrics.changed_lately((target["health"] or {}).get("changed_days")):
            # The Campaigns call holds a budget for 72 hours after a change; so does the move
            # (owner, 18 Dec 2026).
            move = {**move, "budget": None, "budget_held": True}
        if move["add"] or move["pause"]:
            out.append({"campaign": target["name"], "product_line": target["product_line"], **move})
    out.sort(key=lambda m: (-len(m["add"]), -len(m["pause"])))
    return out


def _recent(brand: str) -> Ctx:
    """The last 7 complete days (for the gap and the suggestions)."""
    return context(brand, "meta", None, None, None)


@_kept
def audiences(brand: str) -> dict[str, Any]:
    """Ads > Audiences (team feedback, 12 Dec 2026, point 5): for each product line, who buys it
    (Meta's saved 30-day age, gender and placement split, in dollars), where its buyers live (US
    states from Shopify's sales report) and winners of a related line to remake for it. Read-only.

    Errors: the Meta part waits quietly (with a note) until ads_audience.sql is run and the first
    daily read is saved; Shopify that cannot be read leaves the states out with a note (logged);
    any other database problem fails loudly, as on every Ads page."""
    c = _recent(brand)
    rows, _st, _w = _ads(c)
    saved, notes = _audience_read(c)
    frm, to = _audience_window(c, saved)
    states, states_note = _buyer_states(brand, frm, to)
    who = aud.by_line(saved)
    lines = []
    for key, label, _words in metrics.PRODUCT_LINES:
        views = [aud.split_view(s, who[key][s], c.rules) for s in aud.SPLIT_LABEL if who[key][s]]
        remake = aud.remakes(key, rows, c.rules)
        if key == "all" or not (views or states.get(key) or remake["winners"]):
            continue
        look_at = aud.to_look_at(views)
        lines.append(
            {
                "key": key,
                "label": label,
                "who": views,
                "look_at": look_at,
                "highlights": aud.highlights(views, look_at, states.get(key, [])),
                "states": states.get(key, []),
                "remake": remake,
            }
        )
    unnamed = metrics.add_up(who["all"]["age_gender"].values())
    return {
        "window": {"from": frm.isoformat(), "to": to.isoformat()},
        # Spend in campaigns whose name names no product (reviewer, 12 Dec 2026): in no line, so
        # the page says how much it is.
        "no_line_spend": round(unnamed.spend, 2),
        # Every campaign together (team feedback point 6, 12 Dec 2026).
        "account": aud.whole_account(saved, c.rules),
        "lines": lines,
        "notes": [*notes, *([states_note] if states_note else [])],
        "rule": {
            "spend_x": c.rules["segment_spend_x"],
            "weak_pct": c.rules["segment_weak_pct"],
        },
    }


def audience_cards_input(c: Ctx) -> dict[str, Any]:
    """For Ads > Today (point 6): the whole account's flagged device, placement and age rows and
    the days they cover. Empty until ads_audience.sql is run and read (logged); other database
    problems are raised for Today to show as a note."""
    saved, _notes = _audience_read(c)
    if not saved:
        return {"flags": [], "window": None}
    frm, to = _audience_window(c, saved)
    flags = aud.card_flags(aud.whole_account(saved, c.rules))
    return {"flags": flags, "window": {"from": frm.isoformat(), "to": to.isoformat()}}


def _audience_read(c: Ctx) -> tuple[list[dict[str, Any]], list[str]]:
    """The newest saved Meta audience read in dollars, or a note saying why there is none yet."""
    try:
        saved = data.audience_rows(c.key)
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        log.info("Ads %s: no ads_audience table yet (new-database-sql/ads_audience.sql).", c.brand)
        return [], ["Meta's age, gender and placement figures wait for ads_audience.sql to be run."]
    if not saved:
        return [], ["Meta's age, gender and placement figures arrive with the next daily Ads read."]
    rate = _rate_now(c)
    money = ("spend", "purchase_value")
    return [{**r, **{k: float(r[k] or 0) / rate for k in money}} for r in saved], []


def _audience_window(c: Ctx, saved: list[dict[str, Any]]) -> tuple[date, date]:
    """The days the saved Meta read covers (the ad account's days; Shopify counts the same dates in
    the store's own time zone, so the ends may differ by a few hours). Before the first read: the
    AUDIENCE_DAYS that read will cover."""
    if saved:
        return date.fromisoformat(str(saved[0]["window_from"])), date.fromisoformat(
            str(saved[0]["window_to"])
        )
    to = c.today - timedelta(days=dx.SETTLE_DAYS)
    return to - timedelta(days=aud.AUDIENCE_DAYS - 1), to


# brand -> (from, to, states, note): one Shopify report a day per brand (a few kB); errors are not
# kept.
_states_kept: dict[str, tuple[date, date, dict[str, list[dict[str, Any]]], str | None]] = {}
# Rows one Shopify report may return (state x product over 30 days: Ridhi had about 2,600 on 12 Dec
# 2026). Reaching it means rows were dropped, which is logged and told on the page.
SHOPIFY_ROWS = 5000
_states_lock = threading.Lock()


def _buyer_states(
    brand: str, frm: date, to: date
) -> tuple[dict[str, list[dict[str, Any]]], str | None]:
    """US states by product line from Shopify's sales report for frm..to (items sold and sales, no
    customer detail). Kept until the days change; Shopify that cannot be read gives no states and a
    note (logged)."""
    with _states_lock:
        hit = _states_kept.get(brand)
    if hit and hit[:2] == (frm, to):
        return hit[2], hit[3]
    from ..cro import shopify as cro_shopify
    from ..cro.config import store_for

    query = (
        "FROM sales SHOW net_items_sold, net_sales WHERE shipping_country = 'United States' "
        "GROUP BY shipping_region, product_type, product_title "
        f"SINCE {frm.isoformat()} UNTIL {to.isoformat()} LIMIT {SHOPIFY_ROWS}"
    )
    try:
        found = cro_shopify.shopifyql(cro_shopify.report_gql_for(store_for(brand)), query)
    except cro_shopify.AnalyticsError as e:
        log.warning("Ads %s: buyer states not read from Shopify: %s", brand, e)
        return {}, "Shopify's sales report could not be read, so buyer states are not shown."
    states = aud.states_by_line(found)
    note = None
    if len(found) >= SHOPIFY_ROWS:
        log.warning("Ads %s: Shopify's state report reached %d rows.", brand, SHOPIFY_ROWS)
        note = f"Shopify's sales report stopped at {SHOPIFY_ROWS:,} rows: state counts may be low."
    with _states_lock:
        _states_kept[brand] = (frm, to, states, note)
    return states, note


@_kept
def gap(brand: str) -> dict[str, Any]:
    """Ads > ABO to CBO: live test ads ready to move to their product's scaling campaign, and the
    changes each scaling campaign needs (team feedback, 12 Dec 2026). Read-only: the team makes the
    changes in Ads Manager."""
    c = _recent(brand)
    rows, _st, _w = _ads(c)
    camps = _campaign_rows(c, rows)
    pairs = _gap_pairs(c, rows, camps)
    return {
        "brand": brand,
        "as_of": c.to.isoformat(),
        "pairs": pairs,
        "moves": _cbo_moves(c, rows, camps, pairs),
        "missing": sum(p["missing"] for p in pairs),
        "rule": {
            "roas": c.rules["move_cbo_roas"],
            "purchases": c.rules["move_cbo_purchases"],
            "max_ads": c.rules["cbo_max_ads"],
        },
        "note": "Ads are matched by their post, not by their code, because a code can be reused "
        "for a different "
        "product.",
    }


# ------------------------------------------------------------------ where new versions are tested
@_kept
def launch_map(brand: str) -> dict[str, Any]:
    """Where a new version of a winning ad is tested, and the ROAS it must reach (Creative's version
    briefs; the media buyer's sheet, 9 Dec 2026): each live testing (ABO) campaign of the last 7
    days, the most spent first, with the scaling (CBO) campaign its winners move to, which is the
    product's CBO that spent the most."""
    c = _recent(brand)
    rows, _st, _w = _ads(c)
    return {"win_roas": c.rules["win_roas"], "launch": _launch_rows(_campaign_rows(c, rows))}


def _launch_rows(camps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    scaling = _scaling(camps)
    out = []
    for x in sorted(camps, key=lambda x: -x["spend"]):
        if x["type"] != "abo" or (x["status"] != "ACTIVE" and not x["spend"]):
            continue
        target = scaling.get(x["product_line"])
        out.append(
            {
                "product_line": x["product_line"],
                "line_label": metrics.LINE_LABEL.get(x["product_line"], x["product_line"]),
                "test_campaign_id": x["id"],
                "test_campaign": x["name"],
                "spend_7d": x["spend"],
                "scale_campaign_id": target["id"] if target else None,
                "scale_campaign": target["name"] if target else None,
            }
        )
    return out


# ------------------------------------------------------------------ suggestions
def x2(v: float | None) -> str:
    """A ratio for a sentence: 1.87, or n/a."""
    return "n/a" if v is None else f"{v:.2f}"


def _action_cards(c: Ctx, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rules' suggestions (stop, refresh, budget, iterate, old sale text, needs a fair test)
    from ad rows already read: Ads > Today (today_service.py) passes its own rows, read once, and
    ranks the cards."""
    camps = _campaign_rows(c, rows)
    out: list[dict[str, Any]] = []

    def push(a: dict[str, Any]) -> None:
        out.append(
            {
                "platform": "meta",
                "confidence": "Medium",
                "daily_impact": 0,
                **a,
            }
        )

    for x in camps:
        call = (x.get("health") or {}).get("call")
        if call and call["key"] != "hold" and x["daily_budget"]:
            push(
                {
                    # The direction is part of the name: Done on a raise must not hide a later cut
                    # of the same campaign for a week (tester review, 18 Dec 2026).
                    "id": f"budget:{x['id']}:{call['key']}",
                    "group": "budget",
                    "title": x["name"],
                    "where": "Campaign budget",
                    "current": f"${round(x['daily_budget']):,}/day",
                    "proposed": f"${call['new_budget']:,}/day",
                    "evidence": call["why"],
                    "confidence": "High",
                    "daily_impact": call["new_budget"] - round(x["daily_budget"]),
                }
            )
    stops = [
        a
        for a in rows
        if a["verdict"] == "stop" and a["status"] == "ACTIVE" and a["_ctype"] != "catalog"
    ]
    for a in sorted(stops, key=lambda a: -a["spend_7d"])[:6]:
        push(
            {
                "id": f"stop:{a['id']}",
                "group": "stop",
                "title": a["name"],
                "where": f"{a['campaign']} › {a['ad_set']}",
                "current": "Active",
                "proposed": "Paused",
                "evidence": a["reason"],
                "confidence": "High" if a["lifetime"]["purchases"] == 0 else "Medium",
                "daily_impact": -round(a["spend_7d"] / 7) if a["_ctype"] == "abo" else 0,
            }
        )
    for m in _cbo_moves(c, rows, camps, _gap_pairs(c, rows, camps)):
        for r in m["add"][:2]:
            push(
                {
                    "id": f"add:{r['id']}",
                    "group": "refresh",
                    "title": f"Add {r['code']} to {m['campaign']}",
                    "where": f"{m['campaign']} (new ad from post {r['post_id']})"
                    if r.get("post_id")
                    else f"{m['campaign']} (a new ad: Meta gave no post for the test ad)",
                    "current": f"Only in {r['test_campaign']}",
                    "proposed": "Running in the scaling campaign; keep the test ad running",
                    "evidence": " ".join([r["why"], *_move_steps(m)]),
                    "tab": "gap",
                }
            )
    iterate = [
        a
        for a in rows
        if a["verdict"] == "iterate"
        and a["status"] == "ACTIVE"
        and a["weakest"]["key"] not in ("none", "early")
    ]
    for a in sorted(iterate, key=lambda a: -a["spend_7d"])[:3]:
        push(
            {
                "id": f"iterate:{a['id']}",
                "group": "iterate",
                "title": a["name"],
                "where": f"{a['campaign']} › {a['ad_set']}",
                "current": f"7-day ROAS {x2(a['roas_7d'])}",
                "proposed": f"New version that fixes the {a['weakest']['label'].lower()}",
                "evidence": f"{a['reason']} Weakest step: {a['weakest']['label']}.",
            }
        )
    for card in [*_old_offer_cards(c, rows), *_fair_test_cards(c, rows)]:
        push(card)
    order = {"offer": 0, "stop": 1, "test": 2, "refresh": 3, "budget": 4, "iterate": 5}
    out.sort(key=lambda a: order[a["group"]])
    return [{"n": i + 1, **a} for i, a in enumerate(out)]


# The most "Needs a fair test" cards shown at once, newest ads first: those are the versions the
# team just made. On 9 Dec 2026 Ridhi had 48 starved test ads, most of them forgotten for months.
MOST_FAIR_TEST_CARDS = 10


def _old_offer_cards(c: Ctx, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Live ads whose words name a sale that is over or a discount the live offer does not give
    (owner, 9 Dec 2026; against the live offer on Ads > Rules since 12 Dec 2026, Ads > Checks).
    Catalogue ads are left out: their words come from the product feed. Judged on the ad account's
    today, so Black Friday words are flagged from the Saturday. Codes are judged on Ads > Checks
    only: Today never waits for Shopify."""
    live = _checked_ads(rows)
    if live and not any(a["_text"].strip() for a in live):
        # No words were saved (the old database, or the sync has not read them): no card can say
        # "clean", so the log says why the group is empty.
        log.info(
            "Ads %s: no ad text saved for %d live ads; old sale text not checked", c.key, len(live)
        )
    offer = _live_offer_text(c.brand) if live else None
    cards = []
    for a in live:
        found = setup_checks.offer_problems(
            a["_text"], offer, None, c.today, a["_rules"]["max_offer_pct"]
        )
        reasons = [p["problem"] for p in found if p["severity"] == "fix"]
        if reasons:
            cards.append(
                {
                    "id": f"offer:{a['id']}",
                    "group": "offer",
                    "title": a["name"],
                    "where": f"{a['campaign']} › {a['ad_set']}",
                    "current": "Old sale text",
                    "proposed": "Text with the live offer",
                    "evidence": " ".join(reasons),
                    "confidence": "High",
                }
            )
    return cards


def _fair_test_cards(c: Ctx, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Live ads in testing (ABO) campaigns that have run a few days without their test spend, so
    nobody knows yet whether they work (owner, 9 Dec 2026). Scaling campaigns are left out: there
    Meta itself chooses which ads get the money."""
    starved = [
        a
        for a in rows
        if a["_ctype"] == "abo"
        and metrics.is_starved(
            a["status"], a["days_live"], a["_life"].spend, a["_rules"]["test_spend"]
        )
    ]
    starved.sort(key=lambda a: a["days_live"] or 0)
    return [_fair_test_card(a) for a in starved[:MOST_FAIR_TEST_CARDS]]


def _fair_test_card(a: dict[str, Any]) -> dict[str, Any]:
    test = a["_rules"]["test_spend"]  # the ad's own, when a rule for specific ads sets it
    return {
        "id": f"test:{a['id']}",
        "group": "test",
        "title": a["name"],
        "where": f"{a['campaign']} › {a['ad_set']}",
        "current": f"${round(a['_life'].spend):,} of ${round(test):,} after {a['days_live']} days",
        "proposed": f"New ad set: ${round(test):,} over {metrics.FAIR_TEST_DAYS} days",
        "evidence": "A new version is judged only after its test spend; it has not had it.",
        # The new ad set's own daily budget, as the card proposes it, for the few test days.
        "daily_impact": round(test / metrics.FAIR_TEST_DAYS),
    }


# ------------------------------------------------------------------ rules
@_kept
def rules(brand: str) -> dict[str, Any]:
    """Every threshold for the brand, the rupee rate when Meta bills in another currency, the
    defaults, the glossary and the live offer (None when it cannot be read just now)."""
    c = _recent(brand)
    currency = str(c.account.get("currency") or "USD")
    values: dict[str, Any] = dict(c.rules)
    defaults: dict[str, Any] = metrics.rules_for(brand, {})
    if currency != "USD":
        values["fx_rate"], values["fx_from"] = _together(
            lambda: data.fx_rate(currency, c.today), lambda: data.fx_since(currency)
        )
        defaults["fx_rate"] = 88.0
    return {
        "brand": brand,
        "rules": values,
        "defaults": defaults,
        "meta_currency": currency,
        "glossary": [{"term": t, "meaning": m} for t, m in GLOSSARY],
        "offer": _live_offer_quietly(brand),
        "claims": claims_list(brand) if claims_guard_on() else None,
        "ad_rules": ad_rules_card(brand) if ad_rules_on() else None,
    }


# A new rupee rate must stay within this factor of today's: anything further is a typing slip.
FX_JUMP = 2.0


def save_rules(brand: str, changes: Any, by: str) -> dict[str, Any]:
    """Validate and store changed thresholds; a new rupee rate applies from today on (earlier days
    keep theirs)."""
    if not isinstance(changes, dict) or not changes:
        raise InputError("Send the settings to change as {name: number}.")
    c = _recent(brand)
    try:
        ok = metrics.check_rule_changes(changes, c.rules)
    except ValueError as e:
        raise InputError(str(e)) from None
    currency = str(c.account.get("currency") or "USD")
    fx = ok.pop("fx_rate", None)
    if fx is not None:
        if currency == "USD":
            raise InputError(
                "This brand's Meta account is billed in dollars: there is no rate to set."
            )
        now = data.fx_rate(currency, c.today)
        if now and not now / FX_JUMP <= fx <= now * FX_JUMP:
            # A slip of a digit (8.8 for 88) would turn every rupee figure from today on 10x wrong
            # (tester review, 18 Dec 2026).
            raise InputError(
                f"A rate of {fx:g} rupees for one US dollar is far from today's {now:g}: check it."
            )
        data.set_fx_rate(currency, c.today, fx, by)
    if ok:
        data.save_rules(brand, {**data.rules_as_saved(brand), **ok}, by)
    data.forget(c.key)
    return rules(brand)


# The live offer (owner, 10 Dec 2026; on Ads > Rules since 11 Dec 2026): Creative's version briefs
# write it into every new version, so an ad never repeats a sale that is over. Errors: reading it
# falls back quietly to None (logged) so Rules still shows; a save fails loudly, and a missing table
# names the file to run.
OFFER_MAX = 200


def save_live_offer(brand: str, changes: Any, by: str) -> dict[str, Any]:
    """Save the brand's live offer ({live_offer: text}; empty clears it)."""
    text = _checked_offer(changes)
    try:
        saved = data.set_offer_facts(brand, {"live_offer": text}, by)
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        raise NotReadyError(
            "schema_missing",
            "The live offer cannot be saved yet: run new-database-sql/ads_work_items.sql in "
            "Supabase first.",
        ) from e
    return _offer(saved)


def _checked_offer(changes: Any) -> str | None:
    if not isinstance(changes, dict) or set(changes) != {"live_offer"}:
        raise InputError("Send the live offer as {live_offer: text}.")
    text = str(changes["live_offer"] or "").strip()
    if len(text) > OFFER_MAX:
        raise InputError(f"The live offer is longer than {OFFER_MAX} characters.")
    return text or None


def _live_offer_quietly(brand: str) -> dict[str, Any] | None:
    try:
        return _offer(data.offer_facts(brand))
    except SupabaseError as e:
        log.warning("Ads %s: live offer not read (%s)", brand, e.state)
        return None


@_kept
def _live_offer_text(brand: str) -> str | None:
    """The live offer's words, read once for Today's offer cards and the checks together (kept
    like every answer; saving the offer clears it)."""
    return (_live_offer_quietly(brand) or {}).get("live_offer")


def _offer(row: dict[str, Any]) -> dict[str, Any]:
    return {k: row.get(k) for k in ("live_offer", "updated_by", "updated_at")}


# ------------------------------------------------------------------ the claims guard
# The claims each brand's ads may make (owner, 17 Dec 2026; docs/plans/ads-claims-guard.md), ticked
# on Ads > Rules. Errors: reading falls back quietly to "nothing confirmed" (logged), which is the
# strictest answer, so a read that fails never lets a claim through; a save fails loudly, and a
# missing column names the file to run. Each save leaves a line in the audit log (api.py).
def confirmed_claims(brand: str) -> frozenset[str]:
    """The claims confirmed for the brand; empty while the guard is off or the list cannot be
    read."""
    if not claims_guard_on():
        return frozenset()
    marks, _state = _claim_marks_quietly(brand)
    return claims_guard.confirmed_keys((marks or {}).get("claims"))


@_kept
def _claim_marks_kept(brand: str) -> dict[str, Any]:
    """The stored marks, kept like every answer; a failed read raises, so it is never kept."""
    return data.claim_marks(brand)


def _claim_marks_quietly(brand: str) -> tuple[dict[str, Any] | None, str]:
    """The stored marks and how reading them went: ready, missing (ads_claims.sql not run) or
    unreachable (logged)."""
    try:
        return _claim_marks_kept(brand), "ready"
    except SupabaseError as e:
        log.warning(
            "Ads %s: confirmed claims not read (%s); none counts as confirmed", brand, e.state
        )
        return None, "missing" if e.state == "schema_missing" else "unreachable"


def claims_list(brand: str) -> dict[str, Any]:
    """Rules' claims card: every claim with whether it is confirmed for the brand, and whether the
    list can be saved yet (`ready` False before ads_claims.sql is run, `state` "missing", or when it
    cannot be read just now, `state` "unreachable")."""
    marks, state = _claim_marks_quietly(brand)
    ok = claims_guard.confirmed_keys((marks or {}).get("claims"))
    return {
        "ready": marks is not None,
        "state": state,
        "always_allowed": list(claims_guard.ALWAYS_ALLOWED),
        "items": [
            {
                "key": c.key,
                "label": c.label,
                "confirmed": c.key in ok,
                "confirmable": c.confirmable,
                "why_locked": c.why_locked or None,
            }
            for c in claims_guard.CLAIMS
        ],
        "updated_by": (marks or {}).get("updated_by"),
        "updated_at": (marks or {}).get("updated_at"),
    }


def save_claims(brand: str, changes: Any, by: str) -> dict[str, Any]:
    """Confirm or un-confirm claims ({claim key: true/false}); the others keep their mark."""
    if not claims_guard_on():
        raise NotReadyError(
            "claims_guard_off", "The claims guard is switched off (ADS_CLAIMS_GUARD)."
        )
    wanted = _checked_claims(changes)
    try:
        # Read fresh, never the kept copy: the local app and the Droplet share this row, and a
        # copy up to 5 minutes old would undo a tick saved on the other (reviewer, 17 Dec 2026).
        marks = data.claim_marks(brand)
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        raise NotReadyError(
            "schema_missing",
            "The claims cannot be saved yet: run new-database-sql/ads_claims.sql in Supabase "
            "first, then reload the page.",
        ) from e
    now = {**dict.fromkeys(claims_guard.confirmed_keys(marks["claims"]), True)}
    for key, on in wanted.items():
        now.pop(key, None)
        if on:
            now[key] = True
    data.set_offer_facts(brand, {"claims": now}, by)
    return claims_list(brand)


def _checked_claims(changes: Any) -> dict[str, bool]:
    if not isinstance(changes, dict) or not changes:
        raise InputError("Send the claims to change as {claim: true or false}.")
    out: dict[str, bool] = {}
    for key, on in changes.items():
        claim = claims_guard.BY_KEY.get(key)
        if claim is None:
            raise InputError(f"Unknown claim {key!r}: reload the page.")
        if not claim.confirmable:
            raise InputError(f"{claim.label} cannot be confirmed here. {claim.why_locked}")
        if not isinstance(on, bool):
            raise InputError(f"Send true or false for {claim.label}.")
        out[key] = on
    return out


# ------------------------------------------------------------------ rules for specific ads
# Owner, 17 Dec 2026 (docs/plans/ads-ad-rules.md), behind ADS_AD_RULES. The rules themselves are in
# ad_rules.py. Errors: a save or a delete that fails says why on the page (before ads_ad_rules.sql
# is run it names the file); the rules that cannot be read fall back quietly to none, so every ad
# is judged by the brand rules as before, and the log says why.
RULES_OFF = "Rules for specific ads are switched off (ADS_AD_RULES)."


def specific_rules(brand: str) -> list[dict[str, Any]]:
    """The brand's readable rules for specific ads; none while ADS_AD_RULES is off or the rules
    cannot be read (logged)."""
    if not ad_rules_on():
        return []
    rules, _state = _specific_rules_quietly(brand)
    return rules


def _specific_rules_quietly(brand: str) -> tuple[list[dict[str, Any]], str]:
    """(rules, how reading went: ready, missing or unreachable)."""
    try:
        return data.answer(("ad_rules", brand), lambda: _specific_rules_read(brand)), "ready"
    except SupabaseError as e:
        log.warning(
            "Ads %s: rules for specific ads not read (%s); brand rules used", brand, e.state
        )
        return [], "missing" if e.state == "schema_missing" else "unreachable"


def _specific_rules_read(brand: str) -> list[dict[str, Any]]:
    out = []
    for row in data.ad_rules(brand):
        rule = ad_rules.readable(row)
        if rule is None:
            log.warning(
                "Ads %s: rule %s skipped, this version cannot read it", brand, row.get("id")
            )
            continue
        out.append(rule)
    return out


def ad_rules_card(brand: str) -> dict[str, Any]:
    """Rules' "Rules for specific ads" card: the rules (switched off ones too), whether they can be
    saved, and the choices the form offers."""
    rules, state = _specific_rules_quietly(brand)
    return {
        "ready": state == "ready",
        "state": state,
        "rules": rules,
        "scopes": [{"key": k, "label": ad_rules.SCOPE_LABEL[k]} for k in reversed(ad_rules.SCOPES)],
        "ad_numbers": list(ad_rules.AD_NUMBERS),
        "campaign_numbers": list(ad_rules.CAMPAIGN_NUMBERS),
        "measures": [
            {"key": k, "label": label, "windows": list(w)}
            for k, (label, w) in ad_rules.MEASURES.items()
        ],
        "windows": [{"key": k, "label": v} for k, v in ad_rules.WINDOWS.items()],
        "actions": [{"key": k, "label": v[0]} for k, v in ad_rules.ACTIONS.items()],
        "lines": [{"key": k, "label": v} for k, v in metrics.LINE_LABEL.items()],
    }


def ad_rule_choices(brand: str) -> dict[str, Any]:
    """The campaigns, ad sets and ads a rule can be for (live ones and those with recent spend),
    loaded only when the form opens."""
    if not ad_rules_on():
        raise NotReadyError("ad_rules_off", RULES_OFF)
    c = _recent(brand)
    rows, _st, _w = _ads(c)
    camps: dict[str, str] = {}
    sets: dict[str, str] = {}
    for a in rows:
        camps[str(a["campaign_id"])] = str(a["campaign"] or a["campaign_id"])
        sets[str(a["ad_set_id"])] = f"{a['ad_set']} · {a['campaign'] or ''}"
    return {
        "campaign": _choices(camps),
        "ad_set": _choices(sets),
        "ad": _choices({str(a["id"]): f"{a['name']} · {a['ad_set']}" for a in rows}),
    }


def _choices(named: dict[str, str]) -> list[dict[str, str]]:
    return [{"id": k, "label": v} for k, v in sorted(named.items(), key=lambda kv: kv[1].lower())]


def save_ad_rule(brand: str, rule_id: str | None, raw: Any, by: str) -> dict[str, Any]:
    """Add a rule (rule_id None) or change one; InputError for a rule that cannot be saved. The
    other rules are read fresh, never from a kept copy, so a clash saved elsewhere is seen."""
    rule = _ready_rule(brand, rule_id, raw)
    saved = data.save_ad_rule(brand, rule_id, rule, by)
    if saved is None:
        raise InputError("This rule was deleted meanwhile: reload the page.")
    return {"rule": ad_rules.readable(saved)}


def _ready_rule(brand: str, rule_id: str | None, raw: Any) -> dict[str, Any]:
    # The clash check reads the other rules fresh, then the save is a separate write: two people
    # saving clashing rules in the same second could both get through. Accepted for a small team
    # (17 Dec 2026); the next save of either rule is refused and names the other.
    if not ad_rules_on():
        raise NotReadyError("ad_rules_off", RULES_OFF)
    others = [r for r in _stored_rules(brand) if r["id"] != rule_id]
    try:
        return ad_rules.checked(raw, _recent(brand).rules, others)
    except ValueError as e:
        raise InputError(str(e)) from None


def _stored_rules(brand: str) -> list[dict[str, Any]]:
    try:
        rows = data.ad_rules(brand)
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        raise NotReadyError(
            "schema_missing",
            "Rules for specific ads cannot be saved yet: run new-database-sql/ads_ad_rules.sql in "
            "Supabase first, then reload the page.",
        ) from e
    return [r for r in map(ad_rules.readable, rows) if r is not None]


def delete_ad_rule(brand: str, rule_id: str) -> dict[str, Any]:
    """Delete a rule; returns it for the audit line. InputError when it is not there any more."""
    if not ad_rules_on():
        raise NotReadyError("ad_rules_off", RULES_OFF)
    gone = data.delete_ad_rule(brand, rule_id)
    if gone is None:
        raise InputError("This rule was already deleted: reload the page.")
    return {"rule": ad_rules.readable(gone)}


# ------------------------------------------------------------------ Ads > Checks
# Every live Meta ad and every new ABO ad set checked for set-up mistakes (team feedback, 12 Dec
# 2026; the rules are in setup_checks.py). Read-only, nothing is saved: a fixed ad leaves the list
# on the next read. Errors: the ads not read fail as every Ads page does (the page explains it);
# the store's products, collections, live offer or Shopify's live codes not read fall back quietly
# (that check is skipped, the page says so in a note, the log says why). With ADS_CHECK_FIX on, a
# problem marked fixed waits under Clear until a later Meta read (check_fixes.py); marks that
# cannot be read fall back quietly to showing every problem (note and log).
@_kept
def checks(brand: str) -> dict[str, Any]:
    """Ads > Checks for one brand: the problems, worst and costliest first, and the live ads that
    passed every check."""
    c = _recent(brand)
    (rows, st, _w), inputs, codes = _together(
        lambda: _ads(c), lambda: setup_inputs(c), lambda: _live_codes_quietly(brand)
    )
    inputs = with_planned(c, rows, st, {**inputs, "codes": codes[0]})
    found = setup_problems(c, rows, st, inputs)
    planned = inputs["planned"]
    wrong = {p["ad_id"] for p in found if p.get("ad_id")}
    clear = [
        {"id": a["id"], "name": a["name"], "where": _where(a), "spend_7d": a["spend_7d"]}
        for a in _checked_ads(rows)
        if a["id"] not in wrong
    ]
    shown, marked, marks_note = _with_fix_marks(c, setup_checks.ranked(found))
    return {
        "brand": brand,
        "as_of": c.to.isoformat(),
        "problems": shown,
        "marked": marked,
        "fix": {
            "on": check_fix_on(),
            "reread": check_fix_on() and reads_meta_here(brand),
            "reread_checks": sorted(check_fixes.REREAD_CHECKS),
        },
        "clear": sorted(clear, key=lambda a: -a["spend_7d"]),
        "checked_ads": len(_checked_ads(rows)),
        "claims_checked": inputs.get("claims") is not None,
        "planned_ads": len(planned),
        "notes": [
            n
            for n in (
                *inputs["notes"],
                _unlinked_note(rows, inputs),
                _media_note([*_checked_ads(rows), *planned], inputs["media"]),
                codes[1],
                marks_note,
            )
            if n
        ],
        "rule": {
            "new_ad_set_max_budget": setup_checks.NEW_AD_SET_MAX_BUDGET,
            "new_days": setup_checks.NEW_DAYS,
            "scale_set_min_ads": int(c.rules["scale_set_min_ads"]),
            "fresh_ad_days": int(c.rules["fresh_ad_days"]),
            "page_load_min_pct": c.rules["page_load_min_pct"],
            "page_load_min_clicks": int(c.rules["page_load_min_clicks"]),
        },
    }


def _with_fix_marks(
    c: Ctx, problems: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None]:
    """(problems to show, problems marked fixed and waiting for Meta, note). With ADS_CHECK_FIX off
    every problem shows, as before the switch."""
    if not check_fix_on():
        return problems, [], None
    try:
        marks = data.action_marks(c.brand)
    except SupabaseError as e:  # the list still shows, without the marks
        log.warning("Ads %s: the Checks marks were not read: %s", c.key, e.state)
        return problems, [], "The team's \"fixed\" marks could not be read, so every problem shows."
    read_from = check_fixes.moment(c.account.get("last_read_from"))
    shown, waiting = check_fixes.sort_marked(problems, marks, read_from)
    return shown, waiting, None


def reads_meta_here(brand: str) -> bool:
    """Whether this copy of Flowmerce reads the brand's Meta account (the Droplet: NEW_DB_FLOWMERCE
    _FILLS lists "ads"). Only that copy may read one ad again, so one copy writes the ads."""
    return flowmerce_fills("ads") and meta_account(brand) is not None


def setup_inputs(c: Ctx) -> dict[str, Any]:
    """What the checks compare ads with, besides Shopify's codes: each ad's link, the store's
    products and collections (as Creative saved them), the live offer, the confirmed claims, the
    exchange rate and each ad's pictures (`media`: None until ads_media.sql is run or when it
    cannot be read). A source that cannot be read is empty and named in `notes`."""
    from ..creative import products as store_products

    def quietly(what: str, empty: Any, read: Callable[[], Any]) -> tuple[Any, str | None]:
        try:
            return read(), None
        except SupabaseError as e:  # one check is skipped, the others still run
            log.warning("Ads %s: %s not read for the checks: %s", c.key, what, e.state)
            return empty, f"{what[0].upper()}{what[1:]} could not be read, so {CHECK_SKIPPED[what]}"

    links, products, collections, rate, media = _together(
        lambda: quietly("the ads' links", {}, lambda: data.ad_links(c.key)),
        lambda: quietly("the store's products", {}, lambda: store_products.by_handle(c.brand)),
        lambda: quietly("the store's collections", {}, lambda: store_products.collections(c.brand)),
        lambda: _rate_now(c),
        lambda: _ad_media_quietly(c),
    )
    notes = [links[1], products[1], collections[1]]
    if not products[1] and not products[0]:
        notes.append(
            "The store's products have not been read yet (Creative › Products), so the pages ads "
            "open are not checked."
        )
    return {
        "links": links[0],
        "products": products[0],
        "collections": collections[0],
        "live_offer": _live_offer_text(c.brand),
        # The claims confirmed for the brand; None while the claims guard is off (not checked).
        "claims": confirmed_claims(c.brand) if claims_guard_on() else None,
        # The switched-on rules for specific ads whose conditions make Checks and Today cards.
        "ad_rules": specific_rules(c.brand),
        "rate": rate,
        "media": media,
        "notes": [n for n in notes if n],
    }


def _ad_media_quietly(c: Ctx) -> dict[str, list[dict[str, Any]]] | None:
    """Each ad's pictures with their sizes; None (the vertical check waits, and the page says so)
    before ads_media.sql is run or when the database cannot be read."""
    try:
        return data.ad_media(c.key)
    except SupabaseError as e:
        if e.state != "schema_missing":
            log.warning("Ads %s: the ads' pictures not read for the checks: %s", c.key, e.state)
        return None


def _media_note(ads: list[dict[str, Any]], media: dict[str, Any] | None) -> str | None:
    """Why some ads are not checked for a vertical version: their pictures are not read yet, or
    Meta gave no size for one of them."""
    if media is None or not media:
        return (
            "Checking for a vertical (9:16) version starts once the ads' pictures are read "
            "(new-database-sql/ads_media.sql, then the next Ads sync)."
        )
    unread = sum(1 for a in ads if str(a["id"]) not in media)
    unsized = sum(1 for a in ads if any(_unsized(m) for m in media.get(str(a["id"]), [])))
    parts = [
        f"{_count_ads(unread)} whose pictures are not read yet (read with the next Ads sync)"
        if unread
        else "",
        f"{_count_ads(unsized)} with a picture Meta gave no size for" if unsized else "",
    ]
    said = " and ".join(p for p in parts if p)
    return f"Not checked for a vertical version: {said}." if said else None


def _unsized(m: dict[str, Any]) -> bool:
    return m.get("kind") in ("image", "video") and not (m.get("width") and m.get("height"))


def _count_ads(n: int) -> str:
    return "1 ad" if n == 1 else f"{n} ads"


CHECK_SKIPPED = {
    "the ads' links": "the pages ads open are not checked.",
    "the store's products": "the pages ads open are not checked.",
    "the store's collections": "ads that open a collection are checked by its name only.",
}


def _live_codes_quietly(brand: str) -> tuple[set[str] | None, str | None]:
    """The store's live discount codes (Shopify, kept an hour by CRO's reader); None, with a note,
    when Shopify cannot be read, so codes are not judged."""
    from ..cro import shopify as cro_shopify
    from ..cro.config import store_for

    try:
        found = cro_shopify.live_discounts(store_for(brand))
    except Exception as e:  # noqa: BLE001 - the other checks still run
        log.warning("Ads %s: live discount codes not read for the checks: %s", brand, e)
        return None, "Shopify's live discount codes could not be read, so codes are not checked."
    return {str(d["code"]).upper() for d in found if d.get("code")}, None


def setup_problems(
    c: Ctx, rows: list[dict[str, Any]], st: dict[str, Any], inputs: dict[str, Any]
) -> list[dict[str, Any]]:
    """Every problem the checks find (unranked): each live and planned ad's own, then the budgets
    of new ad sets, the scaling campaigns' and ad sets' ads, and each product line's newest ad.
    `inputs` is with_planned's answer: setup_inputs' plus `codes` (None: codes not judged) and
    `planned`."""
    ads = [*_checked_ads(rows), *inputs["planned"]]
    out = [p for a in ads for p in _ad_problems(c, a, inputs)]
    return [
        *out,
        *_budget_problems(c, st, rows, inputs),
        *_scaling_problems(c, rows),
        *_fresh_problems(c, st, rows, inputs["rate"]),
    ]


def _ad_problems(c: Ctx, a: dict[str, Any], inputs: dict[str, Any]) -> list[dict[str, Any]]:
    """One ad's problems: the page it opens, its offer and codes, its claims (guard on), a
    vertical version and, once it is live, how many of its clicks reach the page."""
    mine = a.get("_rules") or c.rules  # a planned ad has no figures, so the brand's numbers
    found = []
    if inputs["links"] and inputs["products"]:
        page = setup_checks.page_of(
            inputs["links"].get(str(a["id"])), inputs["products"], inputs["collections"]
        )
        kind = setup_checks.ad_kind(a["ad_set"], str(a["campaign"] or ""))
        if p := setup_checks.page_problem(kind, page):
            found.append({"check": "page", **p, "link": inputs["links"].get(str(a["id"]))})
    for p in setup_checks.offer_problems(
        a["_text"], inputs["live_offer"], inputs["codes"], c.today, mine["max_offer_pct"]
    ):
        found.append({"check": "offer", **p})
    if inputs.get("claims") is not None:  # the claims guard is on (ADS_CLAIMS_GUARD)
        for p in setup_checks.claim_problems(a["_text"], inputs["claims"], inputs["live_offer"]):
            found.append({"check": "claim", **p})
    media = (inputs["media"] or {}).get(str(a["id"]), [])
    if p := setup_checks.vertical_problem(media):
        found.append({"check": "vertical", **p})
    d7 = a.get("_d7")
    if d7 and (p := setup_checks.page_load_problem(d7.clicks, d7.lpv, mine)):
        found.append({"check": "page_load", **p})
    for hit in ad_rules.condition_hits(inputs.get("ad_rules") or (), a):  # ADS_AD_RULES
        found.append(
            {
                "check": "rule",
                "key": hit["rule_id"],
                **{k: hit[k] for k in ("severity", "problem", "fix")},
            }
        )
    return [
        {
            "id": f"{p['check']}:{a['id']}:{key}",
            "level": "ad",
            "ad_id": a["id"],
            "name": a["name"],
            "where": _where(a),
            "spend_7d": a["spend_7d"],
            "planned": bool(a.get("planned")),
            **{k: v for k, v in p.items() if k != "key"},
        }
        for p, key in zip(found, _problem_keys(found), strict=True)
    ]


def _problem_keys(found: list[dict[str, Any]]) -> list[str]:
    """The last part of each problem's id, kept steady while other problems of the ad come and go
    (a "fixed" mark and Today's card hang on the id; reviewer, 17 Dec 2026). An offer or claim
    problem is named by its own words (several can sit on one ad, each about one code or claim);
    any other is counted within its own check (one landing page, one vertical version, one page
    loads problem per ad). A problem that carries its own `key` keeps it: a rule problem is named by
    its rule and an offer problem by its discount or code, so switching another rule off or editing
    the live offer does not move a mark to a different problem (tester review, 18 Dec 2026)."""
    seen: dict[str, int] = defaultdict(int)
    keys = []
    for p in found:
        if p.get("key"):
            keys.append(str(p["key"]))
            continue
        if p["check"] in WORDED_CHECKS:
            keys.append(hashlib.sha1(p["problem"].encode(), usedforsecurity=False).hexdigest()[:8])
            continue
        keys.append(str(seen[p["check"]]))
        seen[p["check"]] += 1
    return keys


def _has_spent(a: dict[str, Any]) -> bool:
    """Whether an ad row shows any spend: lifetime, the last 7 days or the page's period."""
    return any(x > 0 for x in (a["lifetime"]["spend"], a["spend_7d"], a["spend"], a["prev_spend"]))


def with_planned(
    c: Ctx, rows: list[dict[str, Any]], st: dict[str, Any], inputs: dict[str, Any]
) -> dict[str, Any]:
    """The checks' inputs with the planned ads (`planned`), worked out once per read."""
    return {**inputs, "planned": _planned_ads(c, st, rows, inputs["rate"])}


def _planned_ads(
    c: Ctx, st: dict[str, Any], rows: list[dict[str, Any]], rate: float
) -> list[dict[str, Any]]:
    """Ads built in Meta but not spending yet (setup_checks.is_planned), outside catalogue
    campaigns, in the shape of the page's ad rows that the checks read. An ad with spend in the
    saved daily figures is never planned: its lifetime total is refreshed only on a full sync, so
    an ad paused today after spending still shows none (reviewer, 12 Dec 2026)."""
    camps = {x["id"]: x for x in st["campaigns"]}
    sets = {x["id"]: x for x in st["ad_sets"]}
    spent = {a["id"] for a in rows if _has_spent(a)}
    out = []
    for a in st["ads"]:
        made = _local_day(a.get("created_time"), c)
        if a["id"] in spent or not setup_checks.is_planned(a, made, c.today):
            continue
        camp = camps.get(a["campaign_id"]) or {"id": a["campaign_id"], "name": "(unknown campaign)"}
        ctype = _campaign_kind(camp, rate)
        if ctype == "catalog":
            continue
        out.append(
            {
                "id": a["id"],
                "name": str(a.get("name") or ""),
                "status": a.get("status"),
                "format": "video" if a.get("format") == "video" else "image",
                "campaign_id": camp["id"],
                "campaign": camp.get("name"),
                "ad_set_id": a["ad_set_id"],
                "ad_set": (sets.get(a["ad_set_id"]) or {}).get("name", ""),
                "spend_7d": 0.0,
                "planned": True,
                "_ctype": ctype,
                "_text": f"{a.get('primary_text') or ''}\n{a.get('headline') or ''}",
            }
        )
    return out


def _scaling_problems(c: Ctx, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Live CBO scaling campaigns running only videos or only stills, and their live ad sets
    holding fewer live ads than the rules' scale_set_min_ads."""
    live = [a for a in _checked_ads(rows) if a["_ctype"] == "cbo"]
    out = []
    for camp_id, ads in _grouped(live, "campaign_id").items():
        if p := setup_checks.mix_problem([a["format"] for a in ads]):
            where = {"name": str(ads[0]["campaign"] or ""), "where": "Campaign"}
            out.append(_with_spend(ads, {"id": f"mix:{camp_id}", "check": "mix", **where, **p}))
    least = int(c.rules["scale_set_min_ads"])
    for set_id, ads in _grouped(live, "ad_set_id").items():
        if p := setup_checks.few_ads_problem(len(ads), least):
            where = {"name": str(ads[0]["ad_set"]), "where": str(ads[0]["campaign"] or "")}
            pid = {"id": f"few_ads:{set_id}", "check": "few_ads", "level": "ad_set"}
            out.append(_with_spend(ads, {**pid, **where, **p}))
    return out


def _fresh_problems(
    c: Ctx, st: dict[str, Any], rows: list[dict[str, Any]], rate: float
) -> list[dict[str, Any]]:
    """Product lines with spend in the last 7 days whose newest ad (outside catalogue campaigns,
    live or not) was made fresh_ad_days ago or more."""
    camps = {x["id"]: x for x in st["campaigns"]}
    newest: dict[str, date] = {}
    for a in st["ads"]:
        camp = camps.get(a["campaign_id"]) or {}
        made = _local_day(a.get("created_time"), c)
        if made is None or _campaign_kind(camp, rate) == "catalog":
            continue
        line = metrics.product_line(str(camp.get("name") or ""))
        newest[line] = max(made, newest.get(line, made))
    spending = [a for a in _checked_ads(rows) if a["spend_7d"] > 0 and a["product_line"] != "all"]
    out = []
    for line, ads in _grouped(spending, "product_line").items():
        days = int(c.rules["fresh_ad_days"])
        p = setup_checks.stale_line_problem(newest.get(line), c.today, days)
        if p:
            where = {"name": metrics.LINE_LABEL.get(line, line), "where": "Product line"}
            pid = {"id": f"fresh:{line}", "check": "fresh", "level": "line"}
            out.append(_with_spend(ads, {**pid, **where, **p}))
    return out


def _grouped(ads: list[dict[str, Any]], key: str) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for a in ads:
        out[str(a[key])].append(a)
    return out


def _with_spend(ads: list[dict[str, Any]], problem: dict[str, Any]) -> dict[str, Any]:
    """A campaign's, ad set's or product line's problem with its ads' spend in the last 7 days
    (level "campaign" unless the problem names one)."""
    return {"level": "campaign", **problem, "spend_7d": round(sum(a["spend_7d"] for a in ads), 2)}


def _unlinked_note(rows: list[dict[str, Any]], inputs: dict[str, Any]) -> str | None:
    """How many checked ads have no saved link, so the page they open is not checked."""
    if not inputs["links"] or not inputs["products"]:
        return None  # setup_inputs already says pages are not checked
    n = sum(1 for a in _checked_ads(rows) if str(a["id"]) not in inputs["links"])
    if not n:
        return None
    return (
        f"{n} live ad{'' if n == 1 else 's'} {'has' if n == 1 else 'have'} no saved link (usually "
        "ads made from an existing post), so the page they open is not checked."
    )


def _campaign_kind(camp: dict[str, Any], rate: float) -> str:
    """A saved campaign's kind (metrics.campaign_type), its budget turned into US dollars."""
    budget = camp.get("daily_budget")
    return metrics.campaign_type(
        str(camp.get("name") or ""),
        camp.get("objective"),
        float(budget) / rate if budget is not None else None,
        lifetime=metrics.has_lifetime_budget(camp),
    )


def _checked_ads(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The ads the checks read: live, and not catalogue ads (their links and words come from the
    product feed)."""
    return [a for a in rows if a["status"] == "ACTIVE" and a["_ctype"] != "catalog"]


def _where(a: dict[str, Any]) -> str:
    return f"{a['campaign']} › {a['ad_set']}"


def _budget_problems(
    c: Ctx, st: dict[str, Any], rows: list[dict[str, Any]], inputs: dict[str, Any]
) -> list[dict[str, Any]]:
    """Live ad sets of ABO campaigns, and ad sets holding planned ads, made in the last NEW_DAYS
    days (their oldest ad's day), set above the new ad set budget; each with its ads' spend in the
    last 7 days."""
    camps = {x["id"]: x for x in st["campaigns"]}
    rate = inputs["rate"]
    planned = {a["ad_set_id"] for a in inputs["planned"]}
    oldest: dict[str, date] = {}
    for a in st["ads"]:
        day = _local_day(a.get("created_time"), c)
        if day and (a["ad_set_id"] not in oldest or day < oldest[a["ad_set_id"]]):
            oldest[a["ad_set_id"]] = day
    spent: dict[str, float] = defaultdict(float)
    for a in rows:
        spent[str(a["ad_set_id"])] += a["spend_7d"]
    out = []
    for s in st["ad_sets"]:
        camp = camps.get(s["campaign_id"]) or {}
        live = s.get("status") == "ACTIVE" and camp.get("status") == "ACTIVE"
        if not live and s["id"] not in planned:
            continue
        ctype = _campaign_kind(camp, rate)
        budget = float(s["daily_budget"]) / rate if s.get("daily_budget") is not None else None
        p = setup_checks.budget_problem(ctype, budget, oldest.get(s["id"]), c.to)
        if p:
            out.append(
                {
                    "id": f"budget:{s['id']}",
                    "check": "budget",
                    "level": "ad_set",
                    "name": s["name"],
                    "where": str(camp.get("name") or ""),
                    "spend_7d": round(spent[s["id"]], 2),
                    "planned": not live,
                    **p,
                }
            )
    return out


def rupees_per_dollar(on: date) -> float | None:
    """Rupees for one US dollar on a day, for Creative's "$ (₹)" figures. None when no rate is set
    or it cannot be read: the page then shows dollars only, so no rupee figure is made up."""
    return data.per_dollar("INR", on)


TERMS_SHOWN = 300  # rows per list; the rest have the least spend


@_kept
def search_terms(
    brand: str,
    frm: str | None = None,
    to: str | None = None,
    compare: str | None = None,
    cfrom: str | None = None,
) -> dict[str, Any]:
    """Google's keywords, search terms and products for the range, and how much of Google's claimed
    sales came from people searching for the brand by name."""
    c = context(brand, "google", frm, to, compare, cfrom)
    if c.g_key is None:
        raise GoogleNotConnectedError
    key = c.g_key
    camps, terms, keywords, products, totals = _together(
        lambda: data.g_campaigns(key),
        lambda: data.g_sum(key, "term", c.frm, c.to),
        lambda: data.g_sum(key, "keyword", c.frm, c.to),
        lambda: data.g_sum(key, "product", c.frm, c.to),
        lambda: data.g_sum(key, "campaign", c.frm, c.to),
    )
    brand_ids = {str(x["id"]) for x in camps if "brand" in str(x.get("name") or "").lower()}

    def merged(rows: list[dict[str, Any]], group: Any) -> list[dict[str, Any]]:
        out: dict[Any, dict[str, Any]] = {}
        for r in rows:
            k = group(r)
            t = out.setdefault(
                k,
                {
                    "id": "|".join(map(str, k)) if isinstance(k, tuple) else str(k),
                    "is_brand": False,
                    **dict.fromkeys(("spend", "value", "purchases", "impressions", "clicks"), 0.0),
                },
            )
            for f in ("spend", "value", "purchases", "impressions", "clicks"):
                t[f] += float(r.get(f) or 0)
            t["is_brand"] = t["is_brand"] or str(r.get("campaign_id")) in brand_ids
            t["_label"], t["_extra"] = str(r.get("label") or r["item"]), str(r.get("extra") or "")
        rows_out = []
        for t in out.values():
            if not t["spend"] and not t["purchases"]:
                continue
            rows_out.append(
                {
                    **{k: v for k, v in t.items() if not k.startswith("_")},
                    "spend": round(t["spend"], 2),
                    "value": round(t["value"], 2),
                    "impressions": int(t["impressions"]),
                    "clicks": int(t["clicks"]),
                    "roas": ratio(t["value"], t["spend"]),
                    "cpa": ratio(t["spend"], t["purchases"]),
                    "_label": t["_label"],
                    "_extra": t["_extra"],
                }
            )
        rows_out.sort(key=lambda r: -float(r["spend"]))
        return rows_out[:TERMS_SHOWN]

    def tidy(
        rows: list[dict[str, Any]], name: str, extra: str | None = None
    ) -> list[dict[str, Any]]:
        return [
            {
                **{k: v for k, v in r.items() if not k.startswith("_")},
                name: r["_label"],
                **({extra: r["_extra"]} if extra else {}),
            }
            for r in rows
        ]

    def tot(rows: list[dict[str, Any]], f: str, only: set[str] | None = None) -> float:
        return sum(float(r.get(f) or 0) for r in rows if only is None or str(r["item"]) in only)

    return {
        **_info(c),
        "keywords": tidy(
            merged(
                keywords, lambda r: (str(r.get("label") or "").lower(), str(r.get("extra") or ""))
            ),
            "text",
            "match_type",
        ),
        "terms": tidy(merged(terms, lambda r: str(r.get("label") or r["item"]).lower()), "term"),
        "products": tidy(merged(products, lambda r: str(r["item"])), "title"),
        "brand_share": {
            "spend": round(tot(totals, "spend", brand_ids), 2),
            "value": round(tot(totals, "value", brand_ids), 2),
            "total_value": round(tot(totals, "value"), 2),
            "total_spend": round(tot(totals, "spend"), 2),
        },
        "notes": [
            "Purchases are Google's main purchase action only (secondary purchase tags and click "
            "actions are left out). Search terms come from Search campaigns; Performance Max does "
            "not report them per term.",
        ],
    }


# ------------------------------------------------------------------ both brands (the company view)
BRAND_LABEL = {"ridhi": "Ridhi Block Print", "cpc": "Cotton Print Club"}


@_kept
def company_days(frm: str | None, to: str | None) -> dict[str, Any]:
    """The company view's strip by week or month (owner, 7 Dec 2026): both brands' ad spend and
    store sales added up a day, from `frm` to `to` (up to 366 days), with the company MER. As in
    `company`, only spend, store sales and orders are added; a brand not ready is left out."""
    from .config import BRANDS

    def one(brand: str) -> dict[str, Any] | None:
        try:
            return days(brand, "all", frm, to)
        except NotReadyError:
            return None

    parts = [p for p in _together(*(lambda b=b: one(b) for b in BRANDS)) if p is not None]
    if not parts:
        raise NotReadyError("not_configured", "No brand's ad account is ready yet.")
    added: dict[str, dict[str, Any]] = {}
    for p in parts:
        for r in p["trend"]:
            t = added.setdefault(
                r["date"], {"date": r["date"], "spend": 0.0, "sales_ex_bulk": 0.0, "orders": 0}
            )
            t["spend"] += float(r["spend"] or 0)
            t["sales_ex_bulk"] += float(r["sales_ex_bulk"] or 0)
            t["orders"] += int(r["orders"] or 0)
    trend = []
    for d in sorted(added):
        t = added[d]
        m = div(t["sales_ex_bulk"], t["spend"])
        trend.append(
            {
                **t,
                "spend": round(t["spend"], 2),
                "sales_ex_bulk": round(t["sales_ex_bulk"], 2),
                "mer_ex_bulk": None if m is None else round(m, 2),
            }
        )
    return {"from": parts[0]["from"], "to": parts[0]["to"], "trend": trend}


@_kept
def company(
    frm: str | None,
    to: str | None,
    compare: str | None,
    cfrom: str | None = None,
) -> dict[str, Any]:
    """Both brands together for directors: company ad spend (Meta + Google, both brands), the
    stores' sales, company MER and cost per order, each brand's own answer beside them (its spend
    call, MER, platforms and goal), and the days. Brands are added only where adding is honest:
    spend, store sales and orders. Platform-claimed sales and ROAS stay per brand."""
    from .config import BRANDS

    def one(brand: str) -> dict[str, Any]:
        try:
            return {
                "brand": brand,
                "ready": True,
                "o": overview(brand, "all", frm, to, compare, cfrom),
            }
        except NotReadyError as e:
            return {"brand": brand, "ready": False, "message": e.message}

    parts = _together(*(lambda b=b: one(b) for b in BRANDS))
    ready = [p for p in parts if p["ready"]]
    if not ready:
        raise NotReadyError(
            "not_configured",
            " ".join(p["message"] for p in parts) or "No brand's ad account is ready yet.",
        )
    first = ready[0]["o"]

    def total(key: str, side: str) -> float | None:
        # A brand with no comparison (its range is today alone, in its own time zone) adds nothing
        # to the figures compared, so the change sets like against like (reviewer, 18 Dec 2026).
        blocks = [p["o"]["metrics"][key] for p in ready]
        if side == "compared_value":
            blocks = [b for b in blocks if b["baseline_value"] is not None]
        vals = [b[side] for b in blocks]
        if not vals:
            return None
        if all(v is None for v in vals):
            return None
        return sum(float(v or 0) for v in vals)

    def both(key: str) -> tuple[float | None, float | None, float | None]:
        return total(key, "value"), total(key, "baseline_value"), total(key, "compared_value")

    spend, spend_b, spend_c = both("total_spend")
    sales, sales_b, sales_c = both("sales")
    ex, ex_b, ex_c = both("sales_ex_bulk")
    orders, orders_b, orders_c = both("orders")
    out_metrics = {
        "spend": block(spend, spend_b, spend_c),
        "sales": block(sales, sales_b, sales_c),
        "sales_ex_bulk": block(ex, ex_b, ex_c),
        "orders": block(orders, orders_b, orders_c),
        "mer_ex_bulk": block(
            div(ex or 0, spend or 0),
            div(ex_b or 0, spend_b or 0) if spend_b else None,
            div(ex_c or 0, spend_c or 0),
        ),
        "cost_per_order": block(
            div(spend or 0, orders or 0),
            div(spend_b or 0, orders_b or 0) if orders_b else None,
            div(spend_c or 0, orders_c or 0),
        ),
    }
    days: dict[str, dict[str, Any]] = {}
    for p in ready:
        b = p["brand"]
        for r in p["o"]["trend"]:
            t = days.setdefault(r["date"], {"date": r["date"], "spend": 0.0, "sales_ex_bulk": 0.0})
            t["spend"] += float(r["spend"] or 0)
            t["sales_ex_bulk"] += float(r["sales_ex_bulk"] or 0)
            t[f"{b}_spend"] = r["spend"]
            t[f"{b}_sales_ex_bulk"] = r["sales_ex_bulk"]
            t[f"{b}_mer_ex_bulk"] = r["mer_ex_bulk"]
    trend = []
    for d in sorted(days):
        t = days[d]
        m = div(t["sales_ex_bulk"], t["spend"])
        trend.append(
            {
                **t,
                "spend": round(t["spend"], 2),
                "sales_ex_bulk": round(t["sales_ex_bulk"], 2),
                "mer_ex_bulk": None if m is None else round(m, 2),
            }
        )
    brands = []
    for p in parts:
        if not p["ready"]:
            brands.append(
                {
                    "brand": p["brand"],
                    "label": BRAND_LABEL[p["brand"]],
                    "ready": False,
                    "message": p["message"],
                }
            )
            continue
        o = p["o"]
        m = o["metrics"]
        brands.append(
            {
                "brand": p["brand"],
                "label": BRAND_LABEL[p["brand"]],
                "ready": True,
                "gate": o["gate"],
                "targets": o["targets"],
                "gate_lines": o["gate_lines"],
                "metrics": {
                    k: m[k] for k in ("total_spend", "sales_ex_bulk", "mer_ex_bulk", "orders")
                },
                "share_of_spend": pct(float(m["total_spend"]["value"] or 0), spend or 0),
                "platforms": o["platforms"],
                "goal": o["goal"],
                "meta_saved_to": o["meta_saved_to"],
                "google_saved_to": o["google_saved_to"],
                "data_from": o["data_from"],
            }
        )
    # Each platform's spend over the brands that use it (Home's Meta / Google split, 2026-11-27).
    # Spend can be added; what a platform claims as sales, and so its ROAS, stays per brand.
    by_platform: dict[str, float] = {}
    for p in ready:
        for row in p["o"]["platforms"]:
            if row.get("spend") is not None:
                name = str(row["platform"])
                by_platform[name] = by_platform.get(name, 0.0) + float(row["spend"])
    platforms = [
        {"platform": name, "spend": round(v, 2), "share_of_spend": pct(v, spend or 0)}
        for name, v in by_platform.items()
    ]
    return {
        "from": first["from"],
        "to": first["to"],
        "days": first["days"],
        "compare": first["compare"],
        # Both brands' figures are complete only from the later brand's first day.
        "data_from": max((p["o"]["data_from"] for p in ready if p["o"]["data_from"]), default=None),
        "metrics": out_metrics,
        "brands": brands,
        "platforms": platforms,
        "trend": trend,
        "notes": [
            "Both brands together: ad spend is Meta and Google for both brands; store sales are "
            "both stores' own orders (bulk orders left out of ROAS). Platform-claimed sales are "
            "never added together.",
            "Each brand keeps its own spend call, rules and goal: open a brand to act on it.",
        ],
    }


# ------------------------------------------------------------------ diagnosis (ads-root-cause.md)
DX_BASELINE_DAYS = 28  # the normal each window is judged against: the 28 days before it
DX_SETTLE_DAYS = dx.SETTLE_DAYS  # Meta's 7-day click window: the last days are still filling
DX_SHOWN = 80  # findings sent to the page (act first, then the largest money)
DX_STATUS = ("open", "done", "skipped")
DX_WINDOWS = (7, 14, 28)  # the page's "settled days" choices


def _dx_ctx(brand: str, frm: str | None, to: str | None, days: int = 7) -> Ctx:
    """The request's days; without an end day, the `days` days ending DX_SETTLE_DAYS ago, so
    purchases Meta still has to attribute do not read as a leak."""
    if days not in DX_WINDOWS:
        raise InputError(f"days must be one of {', '.join(map(str, DX_WINDOWS))}.")
    c = context(brand, "meta", frm, to, "none")
    if to:
        return c
    end = c.today - timedelta(days=DX_SETTLE_DAYS)
    start = min(_day(frm) or end - timedelta(days=days - 1), end)
    return replace(c, frm=start, to=end)


def _dx_ad(row: dict[str, Any] | None, video: bool) -> dx.Funnel:
    """An ad window as a funnel: its saved clicks are outbound clicks (Entity.outbound)."""
    f = dx.Funnel.of(row, video)
    return replace(f, link_clicks=float((row or {}).get("clicks") or 0))


def _dx_days(rows: list[dict[str, Any]], since: date, until: date) -> dx.Funnel:
    lo, hi = since.isoformat(), until.isoformat()
    return dx.total(dx.Funnel.of(r) for r in rows if lo <= str(r["day"])[:10] <= hi)


def _dx_store(store: dict[str, dict[str, Any]], since: date, until: date) -> dx.StoreSide:
    """Store orders and sales without bulk orders (rule H2)."""
    orders = _sum(store, since, until, "orders") - _sum(store, since, until, "bulk_orders")
    sales = _sum(store, since, until, "sales") - _sum(store, since, until, "bulk_amount")
    return dx.StoreSide(orders, sales, (until - since).days + 1)


def _windows_between(c: Ctx, b_from: date, b_to: date) -> dict[str, dict[str, Any]]:
    """{ad id: {window: row}} with `prev` as the baseline days."""
    out: dict[str, dict[str, Any]] = defaultdict(dict)
    for r in data.ad_windows(c.key, c.frm, c.to, b_from, b_to):
        out[str(r["ad_id"])][str(r["w"])] = r
    return out


def _dx_snapshots(c: Ctx) -> list[dict[str, Any]] | None:
    """The 7-day snapshots ending on the window's last day and a week before (None when the
    ads_snapshot table is not there yet)."""
    try:
        return data.snapshots(c.key, [c.to, c.to - timedelta(days=7)])
    except SupabaseError as e:
        if e.state == "schema_missing":
            return None
        raise


def _dx_findings(c: Ctx) -> dict[str, Any]:
    """Every finding for the window, ranked, with the account's health strip and ROAS split. One
    read of each source, all at the same time."""
    b_to = c.frm - timedelta(days=1)
    b_from = c.frm - timedelta(days=DX_BASELINE_DAYS)
    win, st, days, store, marks, snaps, rate = _together(
        lambda: _windows_between(c, b_from, b_to),
        lambda: data.structure(c.key),
        lambda: data.account_days(c.key, b_from, c.to),
        lambda: _store(c, b_from, c.to),
        lambda: data.action_marks(c.brand),
        lambda: _dx_snapshots(c),
        lambda: _rate_now(c),
    )
    camps = {x["id"]: x for x in st["campaigns"]}
    ads_by_id = {x["id"]: x for x in st["ads"]}
    target = c.rules["target_roas"]

    # The 7-day snapshot (phase 3): {(level, id): Delivery} for the window's last 7 days and the
    # week before.
    now_end, base_end = c.to.isoformat(), (c.to - timedelta(days=7)).isoformat()
    snap: dict[tuple[str, str], dx.Delivery] = {}
    snap_base: dict[tuple[str, str], dx.Delivery] = {}
    for r in snaps or []:
        d = dx.Delivery.of(r, rate)
        if d is None:
            continue
        lvl = "account" if r["level"] == "account" else str(r["level"])
        sk = (lvl, "account" if lvl == "account" else str(r["external_id"]))
        end = str(r["window_to"])[:10]
        if end == now_end:
            snap[sk] = d
        elif end == base_end:
            snap_base[sk] = d

    def delivery(level: str, ext: str) -> dict[str, Any]:
        return {"delivery": snap.get((level, ext)), "delivery_base": snap_base.get((level, ext))}

    # The account: true link clicks and video impressions from the account's days.
    acct_cur, acct_base = _dx_days(days, c.frm, c.to), _dx_days(days, b_from, b_to)
    account = dx.Entity(
        "account", "Whole account", "account", acct_cur, acct_base, **delivery("account", "account")
    )

    # Ads with spend in the window, then their campaigns and product lines.
    ads: list[dx.Entity] = []
    info: dict[str, dict[str, Any]] = {"account": {}}
    recent: list[dx.Funnel] = []
    before: list[dx.Funnel] = []
    for ad_id, w in win.items():
        a = ads_by_id.get(ad_id) or {"id": ad_id, "name": ad_id, "campaign_id": ""}
        video = a.get("format") == "video"
        cur = _dx_ad(w.get("cur"), video)
        if cur.spend <= 0:
            continue
        camp = camps.get(a.get("campaign_id")) or {"id": a.get("campaign_id") or "", "name": ""}
        line = metrics.product_line(str(camp.get("name") or ""))
        launched = _local_day(a.get("created_time"), c)
        ads.append(
            dx.Entity(
                ad_id,
                str(a.get("name") or ad_id),
                "ad",
                cur,
                _dx_ad(w.get("prev"), video),
                None,  # its product line, filled in below
                is_video=video,
                days_live=max(0, (c.to - launched).days + 1) if launched else None,
                product_line=line,
                outbound=True,
                **delivery("ad", ad_id),
            )
        )
        info[ad_id] = {
            "campaign": camp.get("name") or None,
            "campaign_id": camp.get("id") or None,
            "product_line": line,
            "format": "video" if video else "image",
            "status": a.get("status"),
        }
        d3, d14 = _dx_ad(w.get("d3"), video), _dx_ad(w.get("d14"), video)
        recent.append(d3)
        before.append(d14 - d3)

    all_ads = dx.total(a.cur for a in ads)
    lines: dict[str, list[dx.Entity]] = defaultdict(list)
    by_camp: dict[str, list[dx.Entity]] = defaultdict(list)
    for a in ads:
        lines[a.product_line or "all"].append(a)
        by_camp[str(info[a.id]["campaign_id"] or "")].append(a)
    line_cur = {k: dx.total(x.cur for x in v) for k, v in lines.items()}
    ads = [replace(a, peer=line_cur[a.product_line or "all"]) for a in ads]

    entities: list[dx.Entity] = [account, *ads]
    if len(lines) > 1:  # one line only: it is the account
        for k in lines:
            entities.append(
                dx.Entity(
                    f"line:{k}",
                    metrics.LINE_LABEL.get(k, k),
                    "line",
                    line_cur[k],
                    None,
                    all_ads,
                    outbound=True,
                )
            )
            info[f"line:{k}"] = {"product_line": k}
    findings: list[dx.Finding] = []
    for cid, members in by_camp.items():
        camp = camps.get(cid) or {"id": cid, "name": "(unknown campaign)"}
        budget = camp.get("daily_budget")
        ctype = metrics.campaign_type(
            str(camp.get("name") or ""),
            camp.get("objective"),
            None if budget is None else float(budget),
            lifetime=metrics.has_lifetime_budget(camp),
        )
        e = dx.Entity(
            f"campaign:{cid}",
            str(camp.get("name") or cid),
            "campaign",
            dx.total(m.cur for m in members),
            dx.total(m.own or dx.Funnel() for m in members),
            all_ads,
            campaign_type=ctype,
            outbound=True,
        )
        entities.append(e)
        info[e.id] = {"campaign": e.name, "campaign_id": cid, "campaign_type": ctype}
        hit = dx.cbo_concentration(e, members)
        if hit:
            findings.append(hit)

    # Ad sets (phase 3): saturation per ad set, and learning-limited ones for the account.
    learning: list[tuple[str, dx.Delivery]] = []
    for s_row in st["ad_sets"]:
        sid = str(s_row["id"])
        d = snap.get(("ad_set", sid))
        if d is None:
            continue
        name = str(s_row.get("name") or sid)
        camp = camps.get(s_row.get("campaign_id")) or {}
        if d.learning:
            learning.append((name, d))
        if d.spend < c.rules["test_spend"]:
            continue
        budget = camp.get("daily_budget")
        ctype = metrics.campaign_type(
            str(camp.get("name") or ""),
            camp.get("objective"),
            None if budget is None else float(budget),
            lifetime=metrics.has_lifetime_budget(camp),
        )
        e = dx.Entity(
            f"ad_set:{sid}",
            name,
            "ad_set",
            dx.Funnel(),
            campaign_type=ctype,
            outbound=True,
            **delivery("ad_set", sid),
        )
        hit = dx.saturation(e)
        if hit:
            findings.append(hit)
            info[e.id] = {"campaign": camp.get("name") or None, "campaign_id": camp.get("id")}
    stuck = dx.learning_limited(account, learning)
    if stuck:
        findings.append(stuck)

    for e in entities:
        findings += dx.diagnose(e, target)
    site = dx.sitewide_drop(recent, before)
    if site:
        findings.append(site)
    findings += dx.tracking_check(
        acct_cur, acct_base, _dx_store(store, c.frm, c.to), _dx_store(store, b_from, b_to)
    )

    ranked = []
    for f in dx.rank(dx.drop_repeats(findings)):
        fid = f"dx:{f.code}:{f.entity_id}"[:200]
        ranked.append(
            {
                "id": fid,
                **f.as_dict(),
                "where": info.get(f.entity_id, {}),
                "status": _dx_status(marks.get(fid), c),
                "early": dx.is_early(f.step, c.to, c.today),
            }
        )
    first = c.account.get("first_day")
    a_now, a_base = snap.get(("account", "account")), snap_base.get(("account", "account"))
    counts: dict[str, int] = defaultdict(int)
    for _n, d in learning:
        counts[str(d.learning)] += 1
    return {
        "delivery": None
        if a_now is None
        else {
            "from": (c.to - timedelta(days=6)).isoformat(),
            "to": now_end,
            "frequency": a_now.frequency,
            "frequency_base": a_base.frequency if a_base else None,
            "reach": int(a_now.reach),
            "ad_sets": len(learning),
            "learning_limited": counts.get("FAIL", 0),
            "learning": counts.get("LEARNING", 0),
            "learned": counts.get("SUCCESS", 0),
        },
        "snapshot_table": snaps is not None,
        "baseline": {"from": b_from.isoformat(), "to": b_to.isoformat(), "days": DX_BASELINE_DAYS},
        "thin_baseline": bool(first and str(first) > b_from.isoformat()),
        "health": [dx.judged_dict(j) for j in dx.health(acct_cur, acct_base)],
        "why": dx.why_roas_moved(acct_cur, acct_base),
        "account": {
            "spend": round(acct_cur.spend, 2),
            "value": round(acct_cur.value, 2),
            "roas": None if acct_cur.roas is None else round(acct_cur.roas, 2),
            "target_roas": target,
        },
        "findings": ranked,
    }


@_kept
def diagnosis(
    brand: str, frm: str | None = None, to: str | None = None, days: int = 7
) -> dict[str, Any]:
    """Why the brand's Meta ads lose money: the journey's health against the 28 days before, what
    moved ROAS, and every leak with its cause, actions, owner and money at stake (Meta only)."""
    c = _dx_ctx(brand, frm, to, days)
    out = _dx_findings(c)
    every = out.pop("findings")
    open_ = [f for f in every if f["status"] == "open"]
    act = [f for f in open_ if f["severity"] == "act"]
    notes = [
        "Each step is judged against the same ad, campaign or account's own 28 days before the "
        "window; new ads against their product line, then a reference line. Red needs a drop of "
        "10% or more that is statistically real; amber is worse but not proven yet.",
        "Money at stake: the revenue the window would have had with only that step back at its "
        "normal. Findings overlap (an ad's leak is also in its campaign and the account), so they "
        "are not added up.",
        "Ads and campaigns use Meta's outbound clicks (the only clicks saved per ad), so their "
        "click-to-page-view step is judged on the whole account only.",
    ]
    if c.to > c.today - timedelta(days=DX_SETTLE_DAYS):
        notes.append(
            "The last days are still filling: Meta adds purchases up to 7 days after the click, so "
            "the cart, checkout and purchase steps can look weaker than they will be."
        )
    else:
        notes.append(
            f"The window ends {(c.today - c.to).days} days before today, so Meta has had time to "
            "attribute the purchases."
        )
    if not out.pop("snapshot_table"):
        notes.append(
            "Reach, frequency, ThruPlays, Meta's rankings and ad set learning status (audience "
            "saturation, learning-limited ad sets, video hold) wait for "
            "new-database-sql/ads_snapshot.sql to be run in Supabase."
        )
    elif out["delivery"] is None:
        notes.append(
            "Reach, frequency, ThruPlays, rankings and learning status are read once a day for the "
            f"7 days ending {DX_SETTLE_DAYS} days ago, so they are not in this window yet."
        )
    else:
        notes.append(
            "Frequency, ThruPlays, rankings and learning status are for the window's last 7 days "
            f"({out['delivery']['from']} to {out['delivery']['to']}), against the 7 days before."
        )
    if out["thin_baseline"]:
        notes.append(
            "Meta figures start inside the 28-day baseline, so the normal is built on fewer days."
        )
    return {
        **_info(c),
        **out,
        "counts": {"act": len(act), "watch": len(open_) - len(act), "total": len(every)},
        "top_money": max((f["money_at_stake"] or 0 for f in act), default=0),
        "findings": every[:DX_SHOWN],
        "notes": notes,
        "read_only": READ_ONLY,
    }


def _dx_status(mark: dict[str, Any] | None, c: Ctx) -> str:
    """'done', 'skipped' or 'open' for a finding's saved mark. A Done or Skip holds for
    today.MARK_HOLDS_DAYS days, as on Ads > Today; after that a leak still found is open again, so
    the same ad leaking a month later is not filed under Done (tester review, 18 Dec 2026)."""
    if not mark or mark.get("status") not in ("done", "skipped"):
        return "open"
    # Today's own rule, so the hold is written once (today.mark_state); Skip is Today's "dismissed".
    state = today_rules.mark_state(
        {"status": mark["status"], "marked_on": _local_day(mark.get("updated_at"), c)}, c.today
    )
    return "open" if state == "open" else str(mark["status"])


def mark_diagnosis(
    brand: str,
    finding_id: str,
    status: str,
    by: str,
    frm: str | None = None,
    to: str | None = None,
    days: int = 7,
) -> dict[str, Any]:
    """Mark a finding done, skipped or open again (in the Actions history). LookupError when it is
    not among the window's findings any more."""
    if status not in DX_STATUS:
        raise InputError("status must be 'open', 'done' or 'skipped'.")
    found = next(
        (
            f
            for f in _dx_findings(_dx_ctx(brand, frm, to, days))["findings"]
            if f["id"] == finding_id
        ),
        None,
    )
    if found is None:
        raise LookupError("That finding no longer applies.")
    title = f"{found['title']}: {found['entity']['name']}"
    action = {"id": finding_id, "title": title, "group": "diagnosis"}
    data.set_action_status(brand, action, status, by)
    return {**found, "status": status}


DX_STORE_READS = ("checkout", "codes", "products", "health", "landing")


@_kept
def diagnosis_store(brand: str, days: int = 7) -> dict[str, Any]:
    """The Diagnosis advice fitted to this store: its payments, order values, discount codes,
    products, page speed and ad landing pages for the same days (the CRO reports, read at the same
    time), and how the Meta account is already set up. A report that cannot be read is listed in
    `missing`; the rest still fits."""
    from ..cro import service as cro  # CRO imports Ads lazily too: no cycle at load time

    c = _dx_ctx(brand, None, None, days)
    rq = cro.RangeQuery(frm=c.frm.isoformat(), to=c.to.isoformat(), compare="previous")
    reads: dict[str, Callable[[], Any]] = {
        "checkout": lambda: cro.checkout_extras(brand, rq),
        "codes": lambda: cro.discount_codes(brand, rq),
        "products": lambda: cro.product_insights(brand, rq),
        "health": lambda: cro.site_health(brand, rq),
        "landing": lambda: cro.landing_pages(brand, rq),
    }

    def safe(fn: Callable[[], Any]) -> Any:
        try:
            return fn()
        except Exception:  # noqa: BLE001 - one missing report must not hide the others
            # A quiet fallback still says why (tester review, 18 Dec 2026).
            log.warning("Ads Diagnosis: a store report could not be read", exc_info=True)
            return None

    got = dict(
        zip(
            DX_STORE_READS,
            _together(*(lambda f=reads[k]: safe(f) for k in DX_STORE_READS)),
            strict=True,
        )
    )
    st = data.structure(c.key)
    out = store_fit.fit(
        **got,
        account=store_fit.setup(st),
        rules=c.rules,
    )
    return {
        "brand": c.brand,
        "from": c.frm.isoformat(),
        "to": c.to.isoformat(),
        **out,
        "missing": [k for k in DX_STORE_READS if got[k] is None],
    }

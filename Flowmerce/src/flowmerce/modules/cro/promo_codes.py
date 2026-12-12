"""Promo code health on the Sales tab's Discount codes card: is each code working and being used?
Managers' request 10 Dec 2026, built behind CRO_CODE_HEALTH (off by default).

What it adds to the card, for each code the card lists (the 15 with most orders):
    revenue        = the code's net sales (Shopify's sales report), $ and % of all net sales
    trend          = orders and revenue against the same code in the comparison period;
                     a code with no orders then is "new"
and two lists of codes to check:
    stopped        = used in at least MIN_STOPPED_ORDERS orders in the comparison period, none now
    live, not used = a campaign code that is active in Shopify, live for at least one whole day
                     before the last chosen day (store time), with no orders in the days.
A campaign code is a discount with exactly one code and no one-use limit: the stores also hold
hundreds of one-use codes made for one shopper each (welcome emails), which are left out and only
counted.

Money is summed in cents and turned back into dollars once, at the edge.

Errors: the per-code figures come from the same sales report the card already reads, so they
fail loudly with it. The live-code list is a separate read; when it fails the card still shows
everything else and says the check could not run, and the reason goes to the log. Nothing is
saved anywhere. A failed list is tried again at most every 10 minutes (shopify.live_discounts).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from . import shopify
from .traffic import num, rate

log = logging.getLogger(__name__)

MIN_STOPPED_ORDERS = 2  # a code used once before and not now is chance, not a stopped code
LIST_LIMIT = 15  # rows shown per list (owner rule: long lists 15 rows)

Rows = list[dict[str, Any]]


@dataclass(frozen=True)
class CodeReport:
    """What the card's sales report answered, and which codes the card lists."""

    codes: Rows  # rows by discount_code for the chosen days
    total: Rows  # the one total row for the chosen days
    last_day: date  # the last chosen day, in the store's time zone
    shown: tuple[str, ...] = ()  # the codes the card's table lists
    base_codes: Rows | None = None  # the same for the comparison period; None without one
    base_total: Rows | None = None
    base_failed: bool = False  # a comparison period was chosen but Shopify did not answer


@dataclass(frozen=True)
class LiveCode:
    """A campaign code that is active in Shopify."""

    code: str  # upper case, as the sales report's codes are compared (code_key)
    title: str
    live_since: str  # YYYY-MM-DD in the store's time zone; empty when Shopify gives no start
    lifetime_uses: int


@dataclass(frozen=True)
class LiveCodes:
    """The store's active campaign codes, or why they could not be read."""

    codes: list[LiveCode] = field(default_factory=list)
    one_use_left_out: int = 0
    error: str | None = None


@dataclass(frozen=True)
class _Tally:
    orders: int
    net_cents: int


def health(report: CodeReport, live: LiveCodes) -> dict[str, Any]:
    """The code health block (pure)."""
    now = _by_code(report.codes)
    before = _by_code(report.base_codes) if report.base_codes is not None else None
    total_cents = _cents(report.total[0].get("net_sales")) if report.total else 0
    codes = {c: _code_extra(now[c], before, c, total_cents) for c in report.shown if c in now}
    stopped = _stopped(now, before)
    unused = _unused_live(now, live, report.last_day)
    return {
        "codes": codes,
        "total_net_sales": total_cents / 100,
        "has_comparison": before is not None,
        "comparison_failed": report.base_failed,
        "stopped": stopped[:LIST_LIMIT],
        "stopped_count": len(stopped),
        "min_stopped_orders": MIN_STOPPED_ORDERS,
        "unused_live": unused[:LIST_LIMIT],
        "unused_live_count": len(unused),
        "one_use_left_out": live.one_use_left_out,
        "live_check": {"state": "error", "message": live.error}
        if live.error
        else {"state": "ready"},
    }


def code_key(raw: Any) -> str:
    """A discount code as the card compares it: trimmed and upper case, so "save10" and "SAVE10"
    are one code. Empty for an order without a code."""
    return str(raw or "").strip().upper()


def read_live(store: str, tz: ZoneInfo, read: Callable[[str], Rows] | None = None) -> LiveCodes:
    """The store's active campaign codes (quiet fallback: an unreadable list becomes an error
    message for the card, and the reason is logged)."""
    try:
        raw = (read or shopify.live_discounts)(store)
    except Exception as e:  # noqa: BLE001 - the card still shows every other figure
        log.warning("CRO: live discount codes for %s could not be read: %s", store, e)
        return LiveCodes(error=f"Shopify's list of live codes could not be read: {str(e)[:200]}")
    return campaign_codes(raw, tz)


def campaign_codes(raw: Rows, tz: ZoneInfo) -> LiveCodes:
    """Keep the discounts that are one shared code without a one-use limit (pure)."""
    keep: list[LiveCode] = []
    one_use = 0
    for d in raw:
        if d.get("usage_limit") == 1:
            one_use += 1
            continue
        if d.get("codes_count") != 1 or not d.get("code"):
            continue  # a batch of generated codes: the report lists each code by itself
        keep.append(
            LiveCode(
                code=code_key(d["code"]),
                title=str(d.get("title") or ""),
                live_since=_store_day(d.get("starts_at"), tz),
                lifetime_uses=int(d.get("uses") or 0),
            )
        )
    return LiveCodes(codes=keep, one_use_left_out=one_use)


# ------------------------------------------------------------------------------------ helpers
def _cents(value: Any) -> int:
    return round(num(value) * 100)


def _store_day(moment: Any, tz: ZoneInfo) -> str:
    """Shopify's start moment (UTC) as the store's own day; empty when missing or unreadable."""
    try:
        at = datetime.fromisoformat(str(moment).replace("Z", "+00:00"))
    except ValueError:
        return ""
    return at.astimezone(tz).date().isoformat() if at.tzinfo else ""


def _by_code(rows: Rows) -> dict[str, _Tally]:
    """Orders and net sales (whole cents) per code."""
    out: dict[str, _Tally] = {}
    for r in rows:
        code = code_key(r.get("discount_code"))
        if not code:
            continue
        t = out.get(code, _Tally(0, 0))
        out[code] = _Tally(
            t.orders + int(num(r.get("orders"))), t.net_cents + _cents(r.get("net_sales"))
        )
    return out


def _change(now: int, before: int) -> float | None:
    return round((now - before) / before * 100, 1) if before else None


def _code_extra(
    t: _Tally, before: dict[str, _Tally] | None, code: str, total_cents: int
) -> dict[str, Any]:
    prev = before.get(code) if before is not None else None
    return {
        "revenue": t.net_cents / 100,
        "revenue_share": rate(t.net_cents, total_cents, 1) if total_cents > 0 else None,
        "previous_orders": prev.orders if prev else (0 if before is not None else None),
        "orders_change_pct": _change(t.orders, prev.orders) if prev else None,
        "revenue_change_pct": _change(t.net_cents, prev.net_cents) if prev else None,
        "is_new": before is not None and not (prev and prev.orders),
    }


def _used(now: dict[str, _Tally], code: str) -> bool:
    t = now.get(code)
    return bool(t and t.orders)


def _stopped(now: dict[str, _Tally], before: dict[str, _Tally] | None) -> list[dict[str, Any]]:
    if before is None:
        return []
    gone = [
        {"code": c, "previous_orders": t.orders, "previous_revenue": t.net_cents / 100}
        for c, t in before.items()
        if t.orders >= MIN_STOPPED_ORDERS and not _used(now, c)
    ]
    return sorted(gone, key=lambda r: (-r["previous_orders"], r["code"]))


def _live_a_whole_day(c: LiveCode, last_day: date) -> bool:
    """Live for at least one whole day before the last chosen day: a code started on the last
    day had too little time to be used. No start date counts as live all along."""
    return c.live_since < last_day.isoformat()


def _unused_live(now: dict[str, _Tally], live: LiveCodes, last_day: date) -> list[dict[str, Any]]:
    unused = [
        {
            "code": c.code,
            "title": c.title,
            "live_since": c.live_since or None,
            "lifetime_uses": c.lifetime_uses,
        }
        for c in live.codes
        if _live_a_whole_day(c, last_day) and not _used(now, c.code)
    ]
    return sorted(unused, key=lambda r: (-r["lifetime_uses"], r["code"]))

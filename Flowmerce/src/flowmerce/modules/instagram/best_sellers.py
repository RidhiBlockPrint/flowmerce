"""A brand's best-sellers, for a post that shows real figures (owner, 18 Dec 2026: "Build both";
docs/plans/instagram-calendar.md, section 9.3 item 6; first for Ridhi's 30 Dec "best-sellers of
2026" story).

The post's Products box opens a list of the brand's products by units sold over a period (this year,
the last 90 days or the last 30 days), counted on the store's own days; the team adds the ones the
post shows. The database counts (new-database-sql/instagram_series_best_sellers.sql,
ig_best_sellers): test, cancelled, fully refunded and re-shipped orders do not count. No money is
shown, so the list needs no money rule; no customer or order number is read.

Errors: a bad brand or period is refused (InputError). The function not set up yet comes back inside
the answer (available false, naming the SQL file), logged, so the post itself keeps working.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import data, workflow
from .config import BRANDS, instagram_client
from .service import InputError

log = logging.getLogger(__name__)

FUNCTION: Final = "ig_best_sellers"
SQL_FILE: Final = "new-database-sql/instagram_series_best_sellers.sql"
SHOWN: Final = 10
# The periods offered, with their labels; each ends today ("year" = since 1 January), store days.
PERIODS: Final = {"year": "This year", "90": "Last 90 days", "30": "Last 30 days"}


def best_sellers_page(brand: str, period: str, now: datetime) -> dict[str, Any]:
    """The brand's best-sellers over the period, by units sold, with the days counted."""
    if brand not in BRANDS:
        raise InputError("Choose Ridhi or Cotton Print Club in the top bar to see best-sellers.")
    if period not in PERIODS:
        raise InputError("Choose a period: this year, the last 90 days or the last 30 days.")
    store = data.store(brand)
    first, last = period_days(period, workflow.store_moment(now, store["timezone"]).date())
    answer = {
        "brand": brand,
        "period": period,
        "first": first.isoformat(),
        "last": last.isoformat(),
    }
    try:
        rows = _read(store["id"], first, last)
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        log.warning("Instagram best-sellers: %s is not set up yet (%s)", FUNCTION, e.message)
        return {**answer, "available": False, "products": [], "why": f"Run {SQL_FILE}."}
    return {**answer, "available": True, "products": [_product(r) for r in rows]}


def period_days(period: str, store_today: date) -> tuple[date, date]:
    """The first and last store day of a period ending today."""
    if period == "year":
        return store_today.replace(month=1, day=1), store_today
    return store_today - timedelta(days=int(period) - 1), store_today


def _read(store_id: str, first: date, last: date) -> list[dict[str, Any]]:
    args = {
        "p_store": store_id,
        "p_first": first.isoformat(),
        "p_last": last.isoformat(),
        "p_limit": SHOWN,
    }
    return list(instagram_client().rpc(FUNCTION, args) or [])


def _product(row: dict[str, Any]) -> dict[str, Any]:
    """One list row; `id` is the store's product handle (what a post's Products holds), empty for a
    product no longer in the store, which can be shown but not added."""
    return {
        "id": row.get("handle") or "",
        "title": str(row.get("title") or ""),
        "units": int(row.get("units") or 0),
        "orders": int(row.get("orders") or 0),
    }

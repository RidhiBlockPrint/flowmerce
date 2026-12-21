"""Instagram > Sales: the page's one answer, its "Where they landed" part (owner, 18 Dec 2026;
plan: docs/plans/instagram-sales-and-creator-finder.md, phase A) and its "Sales from our own links"
part (owner, 21 Dec 2026; docs/plans/instagram-look.md, phase D). The rules are in sales.py and
sales_links.py.

Each brand is counted on its own store's days (Ridhi New York, CPC Phoenix): the chosen period ends
on the store's today, against the same number of days before it. All adds the brands, money only
when they share a currency.

Errors (one strategy for the page):
- Loud: nothing; this page saves nothing and moves no money or stock.
- Quiet: the views missing (instagram_sales.sql or instagram_sales_links.sql not run) or a read
  failing gives {"available": false, "why": ...}, which the page shows as a Notice (the links card
  as a line in itself); the rest of Instagram works.
  The creator-code line alone failing shows "could not be read" beside the other figures.
- Log only: the reason for each quiet fallback, and grouped rows whose amount cannot be read (store
  id and count, never a customer).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import collabs, creator_frame, data, sales, sales_data, sales_links, service, workflow
from . import creator_data as cdata
from .config import creator_work_on
from .side_by_side import together

log = logging.getLogger(__name__)

MISSING_VIEWS: Final = (
    "The Instagram sales views are not in the database yet: run "
    "new-database-sql/instagram_sales.sql in Supabase, then reload."
)
MISSING_LINKS_VIEW: Final = (
    "The view for sales from our own links is not in the database yet: run "
    "new-database-sql/instagram_sales_links.sql in Supabase, then reload."
)
NOT_READ: Final = "The Instagram sales could not be read just now. Reload in a minute."


def sales_page(brand: str, period: Any, now: datetime) -> dict[str, Any]:
    """The Sales page: four figures, the split, creator codes and 13 weeks, per brand and added."""
    days = sales.period_days(period)
    stores = service._stores(brand)
    todays = {s["id"]: workflow.team_today(now, s["timezone"]) for s in stores}
    first_read = min(sales.read_from(t, days) for t in todays.values())
    rows, codes = together(
        lambda: _visits_or_why(stores, first_read, max(todays.values())),
        lambda: _creator_codes(stores, todays, days),
    )
    if isinstance(rows, str):
        return {"available": False, "why": rows, "period": days, "periods": list(sales.PERIODS)}
    counted, unreadable = sales.counted_rows(rows)
    if unreadable:
        log.warning(
            "Instagram sales: %d grouped rows left out, amount unreadable (store, day): %s",
            len(unreadable),
            unreadable[:5],
        )
    per_brand = {
        service._brand_of(s["id"]): _brand_figures(s, counted, todays[s["id"]], days, codes)
        for s in stores
    }
    return {
        "available": True,
        "period": days,
        "periods": list(sales.PERIODS),
        "brands": per_brand,
        "total": _total(list(per_brand.values())),
        "weeks": sales.weeks(counted, todays),
        "creator_codes": codes["state"],
        "shop_named": bool(sales.SHOP_CHANNELS),
    }


def landing_pages(brand: str, period: Any, now: datetime) -> dict[str, Any]:
    """Where they landed: the top store pages Instagram visitors first opened in the period."""
    p = _store_days(brand, period, now)
    try:
        rows = sales_data.pages(p.store_ids, p.first, p.last)
    except SupabaseError as e:
        return {"available": False, "why": _why(e, "landing pages")}
    pages = sales.top_pages(_in_own_period(rows, p))
    return {"available": True, "period": p.days, **_in_one_currency(p.stores, {"pages": pages})}


def link_sales(brand: str, period: Any, now: datetime) -> dict[str, Any]:
    """Sales from our own links: orders and net sales by post format, and the top links, in the
    period, each store on its own days; money only when the brands share a currency."""
    p = _store_days(brand, period, now)
    try:
        rows = sales_data.links(p.store_ids, p.first, p.last)
    except SupabaseError as e:
        why = _why(e, "sales from our own links", missing=MISSING_LINKS_VIEW)
        return {"available": False, "why": why}
    counted, unreadable = sales_links.counted_links(_in_own_period(rows, p))
    if unreadable:
        log.warning(
            "Instagram sales from links: %d grouped rows left out, amount unreadable "
            "(store, day): %s",
            len(unreadable),
            unreadable[:5],
        )
    formats = sales_links.by_format(counted)
    parts = {"formats": formats, "links": sales_links.top_links(counted)}
    return {
        "available": True,
        "period": p.days,
        "orders": sum(f["orders"] for f in formats),
        **_in_one_currency(p.stores, parts),
    }


# ------------------------------------------------------------------- the parts read when opened
@dataclass(frozen=True)
class StoreDays:
    """The chosen period on each store's own days (Ridhi New York, CPC Phoenix): the stores and
    their todays, side by side."""

    days: int
    stores: list[dict[str, Any]]
    todays: list[date]

    @property
    def store_ids(self) -> list[str]:
        return [s["id"] for s in self.stores]

    @property
    def first(self) -> date:
        """The earliest first day of any store's period: the read starts here."""
        return min(sales.period(t, self.days)[0] for t in self.todays)

    @property
    def last(self) -> date:
        """The latest store's today: the read ends here."""
        return max(self.todays)


def _store_days(brand: str, period: Any, now: datetime) -> StoreDays:
    days = sales.period_days(period)
    stores = service._stores(brand)
    return StoreDays(days, stores, [workflow.team_today(now, s["timezone"]) for s in stores])


def _in_one_currency(stores: list[dict[str, Any]], parts: dict[str, Any]) -> dict[str, Any]:
    """The parts with the brands' one currency; when the brands' currencies differ, the currency is
    None and every money figure is emptied, as money is never added across currencies."""
    currencies = {str(s.get("currency") or "").strip() for s in stores}
    if len(currencies) == 1:
        return {**parts, "currency": next(iter(currencies))}
    return {**sales.without_money(parts), "currency": None}


# ------------------------------------------------------------------------------------------ brands
def _brand_figures(
    store: dict[str, Any],
    counted: list[dict[str, Any]],
    today: date,
    days: int,
    codes: dict[str, Any],
) -> dict[str, Any]:
    first, last = sales.period(today, days)
    now_fig = sales.figures(counted, store["id"], first, last)
    before = sales.figures(counted, store["id"], *sales.period_before(today, days))
    return {
        "first": first.isoformat(),
        "last": last.isoformat(),
        "currency": str(store.get("currency") or "").strip(),
        "now": now_fig,
        "before": before,
        "change": sales.change(now_fig["orders"], before["orders"]),
        "creator_codes": codes["brands"].get(store["id"]),
    }


def _total(brands: list[dict[str, Any]]) -> dict[str, Any]:
    """All: the brands added; money only when they share a currency (each brand shows its own)."""
    currencies = {b["currency"] for b in brands}
    one = len(currencies) == 1
    now_fig, before = (sales.added([b[k] for b in brands]) for k in ("now", "before"))
    if not one:
        now_fig, before = sales.money_left_out(now_fig), sales.money_left_out(before)
    codes = [b["creator_codes"] for b in brands if b["creator_codes"] is not None]
    codes_fig = {k: sum(c[k] for c in codes) for k in ("orders", "net_cents")} if codes else None
    if codes_fig is not None and not one:
        codes_fig["net_cents"] = None
    return {
        "currency": next(iter(currencies)) if one else None,
        "now": now_fig,
        "before": before,
        "change": sales.change(now_fig["orders"], before["orders"]),
        "creator_codes": codes_fig,
    }


# ------------------------------------------------------------------------------------------- reads
def _visits_or_why(
    stores: list[dict[str, Any]], first: date, last: date
) -> list[dict[str, Any]] | str:
    """The counting view's rows; on a failed read, the sentence the page shows instead."""
    try:
        return sales_data.visits([s["id"] for s in stores], first, last)
    except SupabaseError as e:
        return _why(e, "sales")


def _why(e: SupabaseError, what: str, missing: str = MISSING_VIEWS) -> str:
    """The sentence the page shows for a failed read: `missing` names the SQL file to run when the
    view is not in the database, otherwise reload."""
    log.warning("Instagram sales: the %s could not be read (%s): %s", what, e.state, e.message)
    return missing if e.state == "schema_missing" else NOT_READ


def _in_own_period(rows: list[dict[str, Any]], p: StoreDays) -> list[dict[str, Any]]:
    """The rows that lie in their own store's period (the stores' todays may differ by a day)."""
    bounds = {s["id"]: sales.period(t, p.days) for s, t in zip(p.stores, p.todays, strict=True)}
    return [r for r in rows if _within(str(r["day"])[:10], bounds.get(str(r["store_id"])))]


def _within(day: str, bounds: tuple[date, date] | None) -> bool:
    return bounds is not None and bounds[0].isoformat() <= day <= bounds[1].isoformat()


# ----------------------------------------------------------------------------------- creator codes
def _creator_codes(
    stores: list[dict[str, Any]], todays: dict[str, date], days: int
) -> dict[str, Any]:
    """Each store's creator-code orders placed in the period ({state, brands: {store id: figures}}).
    state is 'off' while INSTAGRAM_CREATOR_WORK is off, 'unavailable' when a read failed."""
    if not creator_work_on():
        return {"state": "off", "brands": {}}
    try:
        return {"state": "ok", "brands": _code_figures(stores, todays, days)}
    except SupabaseError as e:
        log.warning("Instagram sales: creator codes not read (%s): %s", e.state, e.message)
        return {"state": "unavailable", "brands": {}}


def _code_figures(
    stores: list[dict[str, Any]], todays: dict[str, date], days: int
) -> dict[str, dict[str, int]]:
    # A round can count in the period only if its gift went out at most one window before it; the
    # longest window the team may set is MAX_TIMING_DAYS, so the rounds are read without waiting
    # for the settings.
    first = min(sales.period(t, days)[0] for t in todays.values())
    oldest = first - timedelta(days=collabs.MAX_TIMING_DAYS)
    stored, rounds = together(
        lambda: data.settings(stores[0]["workspace_id"]),
        lambda: cdata.collabs_gifted([s["id"] for s in stores], oldest, max(todays.values())),
    )
    windows = collabs.code_windows(rounds, creator_frame.timings_of(stored)["code_window_days"])
    figures = together(*(_store_codes(s, rounds, windows, todays[s["id"]], days) for s in stores))
    return {s["id"]: f for s, f in zip(stores, figures, strict=True)}


def _store_codes(
    store: dict[str, Any],
    rounds: list[dict[str, Any]],
    windows: dict[str, tuple[date, date]],
    today: date,
    days: int,
) -> Callable[[], dict[str, int]]:
    """The read and count of one store's code orders, to run beside the other store's."""
    first, last = sales.period(today, days)
    mine = [r for r in rounds if r["store_id"] == store["id"] and str(r["id"]) in windows]
    codes = sorted({str(r["discount_code"]) for r in mine})

    def count() -> dict[str, int]:
        sold = cdata.code_sales(store["id"], codes, first, last)
        return sales.code_figures(windows, mine, sold, first, last)

    return count

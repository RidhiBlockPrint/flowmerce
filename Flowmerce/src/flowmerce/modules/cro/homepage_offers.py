"""CRO Offers calendar, phase 1 (owner, 12 Dec 2026; docs/plans/cro-offers-calendar.md): the offers
each homepage shows, read from the sections the weekly homepage read already stores.

* `offers(sections)` (pure) reads the words of one homepage: the biggest "% off" and "up to %",
  "$ off", the free-shipping threshold, codes, a deadline, event words (Black Friday, Gift
  guide) and whether "sale" is shown. A discount shown on product cards (a grid of products
  with prices) is kept apart (`product_pct`), so one sale product does not read as a store-wide
  sale.
* The offers are saved with each read in cro_homepage_read.offers (homepage_ideas.read_week);
  rows read before that are filled from their own stored sections by `fill_missing`, a few at a
  time, so a repeat run changes nothing.
* `calendar(brand)` answers GET /api/cro/homepage-offers: the last WEEKS weeks, one row per site
  (ours first, then the watched brands), reading only site, week, status and offers. It makes no
  outside call and is asked for only when the calendar card is opened.

We only see what a shopper sees on the homepage: an offer shown only in the cart, by email or in
a pop-up is not read.

Error strategy: nothing fails loudly (no save, money or stock depends on it). The calendar answer
never raises: a database failure or the offers column not yet added
(new-database-sql/cro_offers.sql) gives an empty calendar with a note for Updates.
`fill_missing` raises SupabaseError to the weekly read, which logs it and tries again later.
"""

from __future__ import annotations

import logging
import math
import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..seo.config import config
from ..shipping.supabase import SupabaseClient, SupabaseError
from . import clarity, data, homepage_read
from .config import cro_client, is_new_db, store_for

log = logging.getLogger(__name__)

READ_TABLE = "cro_homepage_read"
VERSION = 1  # bumped when the reader changes, so older rows can be read again
WEEKS = 12  # weeks the calendar shows
FILL_ROWS = 100  # rows filled per weekly-read run: the whole 12-week calendar at once
MISSING_COLUMN = ("42703", "PGRST204")  # Postgres / PostgREST: the column does not exist
MAX_PCT = 90  # a bigger "% off" is not a discount ("100% cotton" never matches anyway)

PCT_OFF = re.compile(r"(?<![\d.])(\d{1,2})\s?%\s?off\b", re.I)
PCT_UP_TO = re.compile(r"\b(?:up\s?to|save)\s*(?:\d{1,2}\s?%?\s?[-–]\s?)?(\d{1,2})\s?%", re.I)
AMOUNT = r"\$(\d{1,3}(?:,\d{3})+|\d{1,5})(\.\d{2})?"  # $1,200 / $49.99 / $100
DOLLARS_OFF = re.compile(rf"{AMOUNT}\s?off\b|\bsave\s+{AMOUNT}(?![\d,.])", re.I)
_FREE = r"\bfree\s+(?:[\w-]+\s+){0,2}?shipping\b"
FREE_SHIP = re.compile(_FREE, re.I)
SHIP_OVER = re.compile(
    rf"{_FREE}[^|·$]{{0,40}}?\b(?:over|above|of|on|from|spend(?:ing)?)\s+{AMOUNT}"
    rf"|{_FREE}[^|·$]{{0,40}}?{AMOUNT}\s?\+"
    rf"|\b(?:spend|orders?\s+(?:over|above|of))\s+{AMOUNT}[^|·$]{{0,30}}?{_FREE}",
    re.I,
)
SHIP_ALL = re.compile(
    rf"{_FREE}[^.|·]{{0,25}}?\b(?:all|every)\s+orders?\b|\bfree\s+shipping\s+sitewide\b", re.I
)
CODE = re.compile(r"\b(?i:(use|with|enter|apply)\s+)?(?i:code)[:\s]+([A-Z0-9]{4,15})\b")
NOT_CODES = frozenset({"NEEDED", "REQUIRED", "APPLIED", "NECESSARY", "AUTOMATICALLY"})
DEADLINE = re.compile(
    r"\border\s+by\s+\d{1,2}/\d{1,2}\b|\bends?\s+(?:soon|today|tonight|tomorrow|sunday|monday)\b"
    r"|\blast\s+(?:day|chance)\b|\bfinal\s+hours?\b|\b\d{1,2}\s+(?:days?|hours?)\s+left\b",
    re.I,
)
EVENTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Black Friday", re.compile(r"\bblack\s+friday\b", re.I)),
    ("Cyber Monday", re.compile(r"\bcyber\s+(?:monday|week)\b", re.I)),
    ("Gift guide", re.compile(r"\bgift\s+guide\b", re.I)),
    ("Christmas", re.compile(r"\b(?:christmas|xmas)\b", re.I)),
    ("Holiday", re.compile(r"\bholiday\b", re.I)),
    ("New Year", re.compile(r"\bnew\s+year\b", re.I)),
    ("Valentine's Day", re.compile(r"\bvalentine", re.I)),
    ("Mother's Day", re.compile(r"\bmother'?s\s+day\b", re.I)),
    ("Memorial Day", re.compile(r"\bmemorial\s+day\b", re.I)),
    ("Father's Day", re.compile(r"\bfather'?s\s+day\b", re.I)),
    ("July 4th", re.compile(r"\b(?:july\s+4(?:th)?|4th\s+of\s+july|fourth\s+of\s+july)\b", re.I)),
    ("Labor Day", re.compile(r"\blabou?r\s+day\b", re.I)),
    ("Thanksgiving", re.compile(r"\bthanksgiving\b", re.I)),
    ("End of season", re.compile(r"\bend\s+of\s+season\b", re.I)),
    ("Buy one, get one", re.compile(r"\b(?:bogo|buy\s+(?:one|1)\s*,?\s*get\s+(?:one|1))\b", re.I)),
)
SALE = re.compile(r"\bsale\b", re.I)
# Sections that list products (their "% off" belongs to one product, not the whole store).
PRODUCT_KIND = re.compile(
    r"product|best[-_]?sell|best[-_]?pick|new[-_]?arrival|featured[-_]?collection|carousel"
    r"|recently[-_]?viewed|collection[-_]?tabs|shop[-_]?the[-_]?look",
    re.I,
)
PRODUCT_PRICES = 3  # a section showing this many prices is a product grid


# ----------------------------------------------------------------------------- reading offers
def _words(section: dict[str, Any]) -> str:
    parts = [str(section.get("text") or "")]
    parts += [str(h) for h in section.get("headings") or []]
    parts += [str(b) for b in section.get("buttons") or []]
    return " | ".join(p for p in parts if p)


def _is_products(section: dict[str, Any]) -> bool:
    return bool(PRODUCT_KIND.search(str(section.get("kind") or ""))) or (
        len(section.get("prices") or []) >= PRODUCT_PRICES and section.get("role") != "top_bar"
    )


def _has_digit(text: str) -> bool:
    return any(ch.isdigit() for ch in text)


def _dollars(m: re.Match[str]) -> int:
    """The first AMOUNT in a match, in whole dollars rounded up ($49.99 -> 50)."""
    groups = [g for g in m.groups() if g is not None]
    whole, cents = groups[0], next((g for g in groups[1:] if g.startswith(".")), "")
    return math.ceil(float(whole.replace(",", "") + cents))


def _max(values: list[int]) -> int | None:
    return max(values) if values else None


def offers(sections: list[dict[str, Any]]) -> dict[str, Any]:
    """The offers one homepage shows (pure). `pct` is the biggest store-wide "% off" or "up to %",
    `pct_up_to` whether that figure is an "up to"; `free_ship_over` is the threshold in dollars
    (0 = all orders, None = not shown or no amount); `where` names the section the biggest
    store-wide discount came from."""
    pct: list[tuple[int, bool, str]] = []  # (percent, up to?, where)
    product_pct: list[int] = []
    dollars: list[int] = []
    codes: list[str] = []
    deadline: str | None = None
    events: list[str] = []
    free_ship = False
    ship_over: list[int] = []
    ship_all = False
    sale = False
    for s in sections:
        words = _words(s)
        if not words:
            continue
        where = "top_bar" if s.get("role") == "top_bar" else str(s.get("kind") or "")[:80]
        up_to = list(PCT_UP_TO.finditer(words))
        at = {m.start(1) for m in up_to}  # "up to 40% off" is an "up to", not a "40% off"
        found = [(int(m.group(1)), False) for m in PCT_OFF.finditer(words) if m.start(1) not in at]
        found += [(int(m.group(1)), True) for m in up_to]
        found = [(p, up) for p, up in found if 0 < p <= MAX_PCT]
        if _is_products(s):  # one product's badge or name ("Christmas Tree Skirt") is no offer
            product_pct += [p for p, _ in found]
            continue
        pct += [(p, up, where) for p, up in found]
        dollars += [_dollars(m) for m in DOLLARS_OFF.finditer(words)]
        codes += [
            c
            for verb, c in CODE.findall(words)
            if c not in NOT_CODES and any(ch.isalpha() for ch in c) and (verb or _has_digit(c))
        ]
        if deadline is None and (m := DEADLINE.search(words)):
            deadline = " ".join(m.group(0).split()).capitalize()
        events += [name for name, rx in EVENTS if rx.search(words)]
        free_ship = free_ship or bool(FREE_SHIP.search(words))
        ship_all = ship_all or bool(SHIP_ALL.search(words))
        ship_over += [_dollars(m) for m in SHIP_OVER.finditer(words)]
        sale = sale or bool(SALE.search(words))
    best = max(pct, key=lambda x: (x[0], not x[1])) if pct else None
    return {
        "v": VERSION,
        "pct": best[0] if best else None,
        "pct_up_to": best[1] if best else False,
        "where": best[2] if best else None,
        "product_pct": _max(product_pct),
        "dollars_off": _max(dollars),
        "free_ship": free_ship,
        # "free shipping on all orders over $250" is a threshold, not all orders
        "free_ship_over": min(ship_over) if ship_over else (0 if ship_all else None),
        "codes": list(dict.fromkeys(codes))[:3],
        "deadline": deadline,
        "events": list(dict.fromkeys(events))[:4],
        "sale": sale,
    }


def has_offer(o: dict[str, Any] | None) -> bool:
    """Whether a stored offers object shows anything at all (pure)."""
    if not o:
        return False
    return bool(
        o.get("pct")
        or o.get("dollars_off")
        or o.get("free_ship")
        or o.get("codes")
        or o.get("events")
        or o.get("sale")
        or o.get("product_pct")
    )


# ----------------------------------------------------------------------------- the calendar
def weeks(this_week: date, n: int = WEEKS) -> list[str]:
    """The `n` Mondays up to and including `this_week`, oldest first (pure)."""
    return [(this_week - timedelta(weeks=i)).isoformat() for i in range(n - 1, -1, -1)]


def compare(sites: list[dict[str, Any]], week: str) -> dict[str, Any] | None:
    """Ours against the watched brands in one week (pure): our biggest store-wide discount and
    free-shipping threshold, and the lowest and highest of theirs. None when we were not read."""
    ours = next((s for s in sites if s["is_ours"]), None)
    own = (ours or {}).get("cells", {}).get(week) or {}
    if own.get("status") != "read":
        return None
    theirs = [
        (s["cells"].get(week) or {})["offers"]
        for s in sites
        if not s["is_ours"] and (s["cells"].get(week) or {}).get("offers")
    ]
    pcts = [o["pct"] for o in theirs if o.get("pct")]
    ships = [o["free_ship_over"] for o in theirs if o.get("free_ship_over") is not None]
    mine = own.get("offers") or {}
    return {
        "week": week,
        "ours_pct": mine.get("pct"),
        "ours_free_ship": _free_ship(mine),
        "ours_free_ship_over": mine.get("free_ship_over"),
        "theirs_read": len(theirs),
        "theirs_pct": [min(pcts), max(pcts)] if pcts else None,
        "theirs_with_pct": len(pcts),
        "theirs_with_free_ship": sum(1 for o in theirs if _free_ship(o)),
        "theirs_free_ship_over": [min(ships), max(ships)] if ships else None,
    }


def _free_ship(o: dict[str, Any]) -> bool:
    """The homepage offers free shipping, with or without a minimum order shown."""
    return bool(o.get("free_ship")) or o.get("free_ship_over") is not None


def build(
    listed: list[str], ours: str, rows: list[dict[str, Any]], week_list: list[str]
) -> dict[str, Any]:
    """The calendar from stored rows (pure): one row per listed site with a cell per week that was
    read; the comparison is for the newest week we and a watched brand were read in (ours alone
    may be read early in a week, with "Check again now")."""
    cells: dict[str, dict[str, Any]] = {s: {} for s in listed}
    for r in rows:
        site, week = str(r.get("site")), str(r.get("week_start"))
        if site in cells and week in week_list:
            got = r.get("offers")
            cells[site][week] = {
                "status": r.get("status"),
                "offers": got if r.get("status") == "read" and isinstance(got, dict) else None,
            }
    sites = [{"site": s, "is_ours": s == ours, "cells": cells[s]} for s in listed]
    has = {s: {w for w, cell in cells[s].items() if cell["offers"]} for s in listed}
    newest = next(
        (
            w
            for w in reversed(week_list)
            if w in has.get(ours, set()) and any(w in has[s] for s in listed if s != ours)
        ),
        None,
    )
    return {
        "weeks": week_list,
        "sites": sites,
        "compare": compare(sites, newest) if newest else None,
    }


def calendar(brand: str, today: date | None = None) -> dict[str, Any]:
    """GET /api/cro/homepage-offers: the last WEEKS weeks of offers for our homepage and the watched
    brands. Never raises except when the app's settings database is not open."""
    watch = homepage_read.sites(brand)
    b = config.brands.get(brand)
    ours = clarity.web_address(b).removeprefix("www.") if b else ""
    listed = ([ours] if ours else []) + [s for s in watch["sites"] if s != ours]
    out: dict[str, Any] = {"brand": brand, "weeks": [], "sites": [], "compare": None, "notes": {}}
    try:
        store = store_for(brand)
        c = cro_client()
        if not is_new_db(c):
            out["notes"]["offers"] = "The offers calendar needs the new database."
            return out
        local_today = today or datetime.now(UTC).astimezone(data.store_zone(store)).date()
        week_list = weeks(local_today - timedelta(days=local_today.weekday()))
        rows = c.select(
            READ_TABLE,
            [
                ("select", "site,week_start,status,offers"),
                ("store_id", f"eq.{data.store_row(store, c)['id']}"),
                ("week_start", f"gte.{week_list[0]}"),
                ("site", "in.(" + ",".join(f'"{s}"' for s in listed) + ")"),
                ("order", "week_start.desc,site.asc"),
            ],
            limit=(homepage_read.SITES_MAX + 1) * WEEKS,
        ).rows
    except SupabaseError as e:
        log.warning("CRO offers calendar for %s not read: %s", brand, e.message)
        if e.code in MISSING_COLUMN or e.state == "schema_missing":
            why = "run new-database-sql/cro_offers.sql in Supabase"
        else:
            why = e.message[:200]
        out["notes"]["offers"] = f"The offers calendar could not be read: {why}."
        return out
    except ValueError as e:
        out["notes"]["offers"] = f"The offers calendar could not be read: {e}."
        return out
    out.update(build(listed, ours, rows, week_list))
    if not rows:
        out["notes"]["offers"] = "No homepage has been read yet: the calendar fills week by week."
    return out


# ----------------------------------------------------------------------------- saving
def column_ready(c: SupabaseClient, store_id: str) -> bool:
    """Whether cro_homepage_read has the offers column yet (cro_offers.sql run). Raises other
    SupabaseErrors."""
    try:
        c.select(
            READ_TABLE,
            [("select", "offers"), ("store_id", f"eq.{store_id}")],
            limit=1,
        )
    except SupabaseError as e:
        if e.code in MISSING_COLUMN:
            return False
        raise
    return True


def fill_missing(c: SupabaseClient, store_id: str) -> int:
    """Fill `offers` for up to FILL_ROWS good reads that have none yet (rows read before the column
    existed), from their own stored sections. Returns how many were filled; a repeat run fills none.
    Raises SupabaseError."""
    rows = c.select(
        READ_TABLE,
        [
            ("select", "site,week_start,sections"),
            ("store_id", f"eq.{store_id}"),
            ("status", "eq.read"),
            ("offers", "is.null"),
            ("order", "week_start.desc"),
        ],
        limit=FILL_ROWS,
    ).rows
    for r in rows:
        c.update(
            READ_TABLE,
            [
                ("store_id", f"eq.{store_id}"),
                ("week_start", f"eq.{r['week_start']}"),
                ("site", f"eq.{r['site']}"),
            ],
            {"offers": offers(list(r.get("sections") or []))},
        )
    return len(rows)

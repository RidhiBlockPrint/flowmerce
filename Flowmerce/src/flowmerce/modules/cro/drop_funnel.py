"""CRO "Drop points" funnel (docs/plans/cro-drop-points.md section 5; built 8 Dec 2026 at the
owner's request, before the witness votes): where visitors drop between being seen and buying, for
the store and for each landing page, against our own usual and the same days last year.

The journey: Seen (Google search and Meta ad impressions) -> Visits -> Viewed a product -> Added to
cart -> Reached checkout -> Bought. Shopify gives Visits onwards per landing page and device (bots
left out, as in Shopify's own reports). Each step is a rate of the step before, so the thin cart
and checkout steps can be compared (the owner's choice of 7 Dec 2026: step cards and a page grid).

A visit that went further counts as having passed the earlier steps: a quick-add from a collection
counts as a product view, "Buy it now" as a cart. So a step never has more visits than the one
before it.

Comparisons:
* our usual: the USUAL_DAYS days before the range, or the days the person picked under "Compare
  to" (owner, 25 Dec 2026), which then take its place in every verdict, vote and money figure;
* last year: the same days LAST_YEAR earlier (364 days, so the weekdays line up).
A step is called worse or better than usual only when the difference is bigger than chance gives
(a two-proportion test at Z_LIMIT) and both periods have at least MIN_STEP_BASE visits at the step
before; otherwise it is "usual" or "too_little". Published industry figures sit beside three of
the store's cards (industry.py) and never change a verdict.

Seen: impressions count showings, not people. Google search impressions are stored for every page
by search_pages.py (switch CRO_GSC_PAGE_READ; off, the SEO module's blog pages only); Meta ad
impressions come through the ads' links. Neither is split by device. `seen_read` says per source
whether it answered for the range, so the card never shows "no impressions" for figures it did not
read or that are not stored (owner, 10 Dec 2026).

Error strategy (one for the feature):
* fails loudly: Shopify not answering for the range itself (the page shows the error);
* falls back quietly: the usual and last-year Shopify reads, ads, search and GA4 figures. That
  comparison or figure shows no figure, and the reason is listed under `missing` (the page's
  Updates drawer). The caller logs each one.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from ..shipping.supabase import SupabaseClient
from . import industry, shopify
from .behaviour import GA4_BLOCK, stored_day
from .conversion import FUNNEL_FIELDS, FUNNEL_STEPS, HUMAN
from .landing import min_sessions, norm_path
from .landing_detail import STEP_KEYS
from .traffic import num, rate, run_many, since

Days = tuple[date, date]
Counts = dict[str, int]

FLOW = ("visits", *STEP_KEYS)  # visits, viewed_product, added_to_cart, reached_checkout, ...
USUAL_DAYS = 28
LAST_YEAR = timedelta(days=364)
MIN_STEP_BASE = 30  # fewer visits at the step before swing too much to judge (as one day's pages)
SEEN_DIGITS = 2  # click rates of impressions are around 1%: shown to 2 decimals
Z_LIMIT = 1.96  # a difference chance would give less than 1 time in 20
GRID_ROWS = 15
ROW_LIMIT = 5000  # Shopify rows per read; Ridhi had about 2,100 page x device rows in 28 days
DEVICES = ("all", "mobile", "desktop", "tablet")
PERIODS = ("now", "usual", "last_year")
PAGE_QUERY = (
    f"FROM sessions SHOW {FUNNEL_FIELDS} {HUMAN}GROUP BY landing_page_path, landing_page_type, "
    "session_viewed_product, session_device_type "
)
STORE_QUERY = (
    f"FROM sessions SHOW {FUNNEL_FIELDS} {HUMAN}GROUP BY session_viewed_product, "
    "session_device_type "
)


@dataclass(frozen=True)
class Windows:
    """The range and its two comparisons, as store-local complete days."""

    now: Days
    usual: Days
    last_year: Days


def windows(cur: Days, base: Days | None = None) -> Windows:
    """The range, what it is compared with (`base`, the days picked under "Compare to"; without
    them our usual, the USUAL_DAYS days before it) and the same days LAST_YEAR earlier."""
    return Windows(
        now=cur,
        usual=base or (cur[0] - timedelta(days=USUAL_DAYS), cur[0] - timedelta(days=1)),
        last_year=(cur[0] - LAST_YEAR, cur[1] - LAST_YEAR),
    )


def span(w: Days) -> dict[str, str]:
    """A window as {from, to}."""
    return {"from": w[0].isoformat(), "to": w[1].isoformat()}


def days_in(w: Days) -> int:
    """How many days a window has."""
    return (w[1] - w[0]).days + 1


# ----------------------------------------------------------------------------- Shopify
def read_shopify(
    store: str, w: Windows, gql: shopify.Gql | None = None
) -> tuple[dict[str, list[dict[str, Any]] | None], dict[str, str]]:
    """Shopify's funnel rows per landing page and device, and for the whole store, for the range
    and both comparisons (6 reads at once). Returns (rows by name, error message by name)."""
    queries: dict[str, str] = {}
    for period in PERIODS:
        when = since(getattr(w, period))
        queries[f"pages_{period}"] = f"{PAGE_QUERY}{when} ORDER BY sessions DESC LIMIT {ROW_LIMIT}"
        queries[f"store_{period}"] = f"{STORE_QUERY}{when} ORDER BY sessions DESC LIMIT 100"
    return run_many(store, queries, gql)


def page_counts(rows: list[dict[str, Any]] | None, device: str) -> dict[str, dict[str, Any]] | None:
    """{path: {page_type, visits, viewed_product, added_to_cart, ...}} for one device ('all' adds
    every device up). None when Shopify did not answer (pure)."""
    if rows is None:
        return None
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        if r.get("landing_page_path") is None or not _on_device(r, device):
            continue  # a totals row, or another device
        page_type = str(r.get("landing_page_type") or "").strip() or "Other"
        page = out.setdefault(
            norm_path(r["landing_page_path"]), {"page_type": page_type, **_blank()}
        )
        _add(page, r)
    return out


def store_counts(rows: list[dict[str, Any]] | None, device: str) -> Counts | None:
    """The whole store's funnel counts for one device. None when Shopify did not answer (pure)."""
    if rows is None:
        return None
    total = _blank()
    for r in rows:
        if r.get("session_device_type") is not None and _on_device(r, device):
            _add(total, r)
    return total


def _blank() -> Counts:
    return dict.fromkeys(FLOW, 0)


def _on_device(r: dict[str, Any], device: str) -> bool:
    return device == "all" or str(r.get("session_device_type") or "").strip().lower() == device


def _add(acc: dict[str, Any], r: dict[str, Any]) -> None:
    """Add one Shopify row; a visit that went further counts at every step before (module doc)."""
    visits = int(num(r.get("sessions")))
    later = [int(num(r.get(field))) for _, field in FUNNEL_STEPS[1:]]  # cart, checkout, bought
    reached = [max(later[i:]) for i in range(len(later))]
    viewed = visits if _viewed(r) else reached[0]
    acc["visits"] += visits
    acc["viewed_product"] += min(viewed, visits)
    for (step, _), n in zip(FUNNEL_STEPS[1:], reached, strict=True):
        acc[step] += min(n, visits)


def _viewed(r: dict[str, Any]) -> bool:
    v = r.get("session_viewed_product")
    return v is True or str(v).strip().lower() in ("true", "1", "yes")


# ----------------------------------------------------------------------------- judging a step
def verdict(now: tuple[int, int], usual: tuple[int, int]) -> str:
    """'worse', 'better' or 'usual' for a step's rate now (passed, at the step before) against our
    usual, or 'too_little' when either period has under MIN_STEP_BASE at the step before (pure)."""
    (n1, b1), (n0, b0) = now, usual
    if b1 < MIN_STEP_BASE or b0 < MIN_STEP_BASE:
        return "too_little"
    n1, n0 = min(n1, b1), min(n0, b0)
    pooled = (n1 + n0) / (b1 + b0)
    spread = math.sqrt(pooled * (1 - pooled) * (1 / b1 + 1 / b0))
    if spread == 0:
        return "usual"
    z = (n1 / b1 - n0 / b0) / spread
    if z <= -Z_LIMIT:
        return "worse"
    return "better" if z >= Z_LIMIT else "usual"


@dataclass(frozen=True)
class Trio:
    """One funnel's counts now, usually and last year (None: that comparison could not be read)."""

    now: Counts
    usual: Counts | None
    last_year: Counts | None


def step_card(step: tuple[str, str], t: Trio, digits: int = 1) -> dict[str, Any]:
    """One step (before, key): its rate of the step before now, usually and last year, whether
    that is worse than usual, and how many it lost (or gained) against the usual rate (pure)."""
    before, key = step
    now, usual = t.now, t.usual
    base = now[before]
    state = verdict((now[key], base), (usual[key], usual[before])) if usual else "no_usual"
    lost = None
    if usual and state in ("worse", "better"):
        lost = round(usual[key] / usual[before] * base - now[key])
    return {
        "key": key,
        "count": now[key],
        "before": base,
        "rate": rate(now[key], base, digits),
        "usual_rate": _judged_rate(usual, step, digits),
        "last_year_rate": _judged_rate(t.last_year, step, digits),
        "state": state,
        "lost": lost,
    }


def _judged_rate(c: Counts | None, step: tuple[str, str], digits: int) -> float | None:
    """A comparison's rate, only when it has enough visits at the step before to mean anything."""
    before, key = step
    if not c or c[before] < MIN_STEP_BASE:
        return None
    return rate(c[key], c[before], digits)


def funnel(t: Trio, w: Windows) -> dict[str, Any]:
    """Visits per day and one card per step after Visits, with the step furthest below its usual
    marked as `worst` (pure)."""
    steps = [step_card(pair, t) for pair in zip(FLOW, FLOW[1:], strict=False)]
    return {"visits": visits_card(t, w), "steps": steps, "worst": worst_step(steps)}


def visits_card(t: Trio, w: Windows) -> dict[str, Any]:
    """Visits in the range and per day, against the usual and last year's visits per day (pure)."""
    return {
        "count": t.now["visits"],
        "per_day": _per_day(t.now, w.now),
        "usual_per_day": _per_day(t.usual, w.usual),
        "last_year_per_day": _per_day(t.last_year, w.last_year),
    }


def _per_day(c: Counts | None, w: Days) -> float | None:
    return round(c["visits"] / days_in(w), 1) if c and c["visits"] else None


def worst_step(steps: list[dict[str, Any]]) -> str | None:
    """The step that is worse than usual and furthest below it (rate now / usual rate)."""
    worse = [s for s in steps if s["state"] == "worse" and s["usual_rate"]]
    if not worse:
        return None
    return str(min(worse, key=lambda s: (s["rate"] or 0) / s["usual_rate"])["key"])


# ----------------------------------------------------------------------------- seen
def seen_card(
    search: dict[str, dict[str, int] | None], ads: dict[str, dict[str, int] | None]
) -> dict[str, Any]:
    """The Seen step: Google search (clicks of impressions) and Meta ads (landing page views of
    impressions), each now, usually and last year. A source without impressions now is None."""
    return {"search": _seen_line(search, "clicks"), "ads": _seen_line(ads, "lpv")}


def _seen_line(periods: dict[str, dict[str, int] | None], went: str) -> dict[str, Any] | None:
    now, usual, last_year = (periods.get(p) for p in PERIODS)
    if not now or not now.get("impressions"):
        return None
    t = Trio(
        now=_seen_counts(now, went),
        usual=_seen_counts(usual, went) if usual else None,
        last_year=_seen_counts(last_year, went) if last_year else None,
    )
    return step_card(("impressions", went), t, SEEN_DIGITS)


def _seen_counts(c: dict[str, int], went: str) -> Counts:
    return {"impressions": int(c.get("impressions") or 0), went: int(c.get(went) or 0)}


SEEN_READ = "read"  # the source answered for the range (it may still have no showings)
SEEN_NONE_STORED = "none_stored"  # it answered with no figures at all for the range
SEEN_NOT_READ = "not_read"  # it could not be read; the reason is under `missing`


def seen_read(by_period: dict[str, dict[str, dict[str, Any]] | None]) -> str:
    """Whether one Seen source answered for the range itself, so the card can tell "not read" and
    "nothing stored for these days" apart from "no showings" (pure)."""
    now = by_period.get("now")
    if now is None:
        return SEEN_NOT_READ
    return SEEN_READ if now else SEEN_NONE_STORED


def add_up(
    by_page: dict[str, dict[str, Any]] | None, keys: tuple[str, ...]
) -> dict[str, int] | None:
    """One period's per-page figures added up for the store (pure)."""
    if by_page is None:
        return None
    return {k: sum(int(p.get(k) or 0) for p in by_page.values()) for k in keys}


# ----------------------------------------------------------------------------- the answer
@dataclass(frozen=True)
class Sources:
    """What one answer is built from, per period ('now', 'usual', 'last_year')."""

    pages: dict[str, dict[str, dict[str, Any]] | None]  # period -> page_counts
    store: dict[str, Counts | None]  # period -> store_counts
    search: dict[str, dict[str, dict[str, Any]] | None]  # period -> {path: clicks, impressions}
    ads: dict[str, dict[str, dict[str, Any]] | None]  # period -> {path: impressions, lpv}


def build(src: Sources, w: Windows, device: str) -> dict[str, Any]:
    """The store's funnel and every landing page with enough visits, worst first (pure). Seen, and
    whether each of its sources was read, is only given for all devices: impressions are not split
    by device."""
    least = min_sessions(days_in(w.now))
    now_pages = src.pages["now"] or {}
    rows = [page_row(path, src, w, device) for path, c in now_pages.items() if c["visits"] >= least]
    rows.sort(key=worst_first)
    store_now = src.store["now"] or _blank()
    store = funnel(Trio(store_now, src.store["usual"], src.store["last_year"]), w)
    store["industry"] = industry.lines(store_now, device)
    if device == "all":
        store["seen"] = seen_card(
            {p: add_up(src.search[p], ("clicks", "impressions")) for p in PERIODS},
            {p: add_up(src.ads[p], ("lpv", "impressions")) for p in PERIODS},
        )
    out: dict[str, Any] = {
        "device": device,
        "periods": {p: span(getattr(w, p)) for p in PERIODS},
        "min_visits": least,
        "store": store,
        "pages": rows,
        "left_out": len(now_pages) - len(rows),
        "industry_source": industry.SOURCE,
    }
    if device == "all":
        out["seen_read"] = {"search": seen_read(src.search), "ads": seen_read(src.ads)}
    return out


def worst_first(row: dict[str, Any]) -> tuple[bool, int, int]:
    """Sort key: the most orders lost against the page's usual first, pages without a usual last,
    then the busiest."""
    lost = row["orders_lost"]
    return (lost is None, -(lost or 0), -row["visits"]["count"])


def page_row(path: str, src: Sources, w: Windows, device: str) -> dict[str, Any]:
    """One landing page's funnel, its orders lost against its own usual, and its Seen step."""
    now = src.pages["now"][path] if src.pages["now"] else _blank()
    usual, last_year = (_page_or_blank(src.pages[p], path) for p in ("usual", "last_year"))
    row: dict[str, Any] = {
        "path": path,
        "page_type": now.get("page_type", "Other"),
        **funnel(Trio(now, usual, last_year), w),
        "orders_lost": orders_lost(now, usual, min_sessions(days_in(w.now))),
    }
    if device == "all":
        row["seen"] = seen_card(_one_page(src.search, path), _one_page(src.ads, path))
    return row


def _one_page(
    by_period: dict[str, dict[str, dict[str, Any]] | None], path: str
) -> dict[str, dict[str, int] | None]:
    """One page's Seen figures per period; a period that could not be read stays None."""
    return {
        p: (by_period[p] or {}).get(path) if by_period[p] is not None else None for p in PERIODS
    }


def _page_or_blank(pages: dict[str, dict[str, Any]] | None, path: str) -> Counts | None:
    """A page's counts in a comparison; zero counts when the page had no visits then, None when
    the comparison could not be read."""
    if pages is None:
        return None
    return pages.get(path) or _blank()


def orders_lost(now: Counts, usual: Counts | None, least: int) -> int | None:
    """Orders the page would have had at its usual purchase rate minus the orders it had (negative:
    more than usual). None when the usual period had fewer than `least` visits (pure)."""
    if not usual or usual["visits"] < least:
        return None
    return round(
        usual["completed_checkout"] / usual["visits"] * now["visits"] - now["completed_checkout"]
    )


# ----------------------------------------------------------------------------- GA4 per page
GA4_READ_PAGES = 20  # pages of 1,000 rows: 15 pages x 366 days fits
# A unique order for one source and channel (cro_behaviour_daily's key), oldest first.
STORED_ORDER = "window_start.asc,page_url.asc,device.asc"


@dataclass(frozen=True)
class Ga4Ask:
    """Which stored GA4 rows one page of the grid needs."""

    store_id: str
    paths: list[str]
    window: Days
    device: str


def read_ga4(c: SupabaseClient, ask: Ga4Ask) -> list[dict[str, Any]]:
    """The stored GA4 page rows (cro_behaviour_daily, source 'ga4', whole-page channel) of the asked
    pages and device around the window; ga4_figures keeps the window's own days."""
    return _read_stored(c, ask, "ga4", [("device", f"eq.{ask.device}")])


def read_clarity(c: SupabaseClient, ask: Ga4Ask) -> list[dict[str, Any]]:
    """The stored Clarity page rows (source 'clarity', whole-page channel) of the asked pages around
    the window, for every device: the Why card compares devices. `ask.device` is not used."""
    return _read_stored(c, ask, "clarity", [])


def _read_stored(
    c: SupabaseClient, ask: Ga4Ask, source: str, only: list[tuple[str, str]]
) -> list[dict[str, Any]]:
    """The stored rows of one source for the asked pages, a day either side of the window (a
    source's days sit in its own time zone), 1,000 rows at a time. The order is unique (the
    table's key less the columns filtered on), so no row is read twice or skipped between pages."""
    paths = [p for p in ask.paths if '"' not in p]
    if not paths:
        return []
    params = [
        ("select", "window_start,page_path,device,metrics"),
        ("store_id", f"eq.{ask.store_id}"),
        ("source", f"eq.{source}"),
        ("channel", "eq.all"),
        *only,
        ("page_path", "in.(" + ",".join(f'"{p}"' for p in paths) + ")"),
        ("window_start", f"gte.{ask.window[0] - timedelta(days=1)}"),
        ("window_start", f"lt.{ask.window[1] + timedelta(days=2)}"),
        ("order", STORED_ORDER),
    ]
    rows: list[dict[str, Any]] = []
    for n in range(GA4_READ_PAGES):
        got = c.select("cro_behaviour_daily", params, offset=n * 1000, limit=1000).rows
        rows.extend(got)
        if len(got) < 1000:
            break
    return rows


def ga4_figures(rows: list[dict[str, Any]], w: Days) -> dict[str, dict[str, Any]]:
    """GA4's behaviour per page over the range, from cro_behaviour_daily rows (source 'ga4'):
    engaged visits %, people who scrolled 90% %, seconds engaged per visit and the days GA4 has
    (pure). A row's day is the middle of its 24-hour window, so any GA4 time zone works."""
    acc: dict[str, dict[str, Any]] = {}
    for r in rows:
        day = stored_day(r)
        if not w[0] <= day <= w[1]:
            continue
        m = (r.get("metrics") or {}).get(GA4_BLOCK) or {}
        page = acc.setdefault(str(r["page_path"]), {"days": set(), **dict.fromkeys(_GA4_SUMS, 0.0)})
        page["days"].add(day)
        for k in _GA4_SUMS:
            page[k] += float(m.get(k) or 0)
    return {path: _ga4_page(p, days_in(w)) for path, p in acc.items()}


_GA4_SUMS = ("sessions", "engagedSessions", "userEngagementDuration", "totalUsers", "scrolledUsers")


def _ga4_page(p: dict[str, Any], of_days: int) -> dict[str, Any]:
    visits = p["sessions"]
    return {
        "visits": round(visits),
        "engaged_pct": rate(p["engagedSessions"], visits, 1),
        "scrolled_pct": rate(p["scrolledUsers"], p["totalUsers"], 1),
        "seconds_per_visit": round(p["userEngagementDuration"] / visits) if visits else None,
        "days": len(p["days"]),
        "of_days": of_days,
    }

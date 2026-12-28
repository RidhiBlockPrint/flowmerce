"""CRO Visitor journey and checkout time (owner, managers' meeting of 10 Dec 2026; owner's "haan"
of 11 Dec 2026 to option A; docs/plans/cro-journey.md parts 3 and 4).

The path landing page -> product -> cart -> checkout -> order, for the whole store, per device and
per landing page, over the last WINDOW_DAYS complete days. Two sources, each for what it counts
well (both checked against each other on 11 Dec 2026, 7 days):
* GA4 gives the only "viewed a product" step: of the people who started a visit, how many then
  viewed a product (runFunnelReport, a closed funnel session_start -> view_item). Counted in
  people (GA4's active users), visitors in the United States only (owner, 11 Dec 2026): GA4
  keeps bot visits Shopify leaves out (Cotton Print Club, 19 Nov-9 Dec 2026: about 20,000
  computer visits of 2-4 seconds from Singapore, Brazil and other countries), and both stores
  sell to the US. With the filter CPC's GA4 computer visitors (8,390) match Shopify's (7,894).
* Shopify gives visits, added to cart, reached checkout and completed checkout (its own sessions
  report, bots left out). GA4 missed about half of Shopify's checkouts in that check (Ridhi 353
  begin_checkout against 644 visits that reached checkout), so GA4 is not used past the product.
* Checkout time: Shopify gives the average time from the start of a visit to its first checkout
  and to its first purchase. Their difference is shown as an ESTIMATE of the minutes spent in
  checkout: the two averages are over different visits (those that reached checkout, those that
  bought). Clarity cannot see Shopify's checkout on a store that is not Shopify Plus (neither is),
  and GA4's API gives no time between steps.

Read once per store's local day in the CRO round (2 GA4 calls of about 2 tokens each out of GA4's
200,000 a day, and 3 ShopifyQL reports), stored in flowmerce.cro_journey, never read when the page
opens. Switch CRO_JOURNEY_READ, off by default.

Any dates (owner, 25 Dec 2026: the calendar and "Compare to" on this page). A period the daily read
stored is shown from the table; any other is read from Shopify when a person asks for it (the same 3
reports, kept by conversion.run), and its GA4 step apart (`product_step`), because GA4's funnel can
take half a minute (29 s once, 25 Dec 2026) and must not hold the rest back. GA4's answers are kept
GA4_KEEP_SECONDS, GA4_KEPT at most; nothing of a picked period is stored. There Shopify not
answering fails loudly (the page shows the error and a Try again), GA4 quietly with a note.

Error strategy: nothing in the daily read fails loudly. Shopify not answering fails the read, which
behaviour.DailyRead tries again an hour later (logged). GA4's funnel failing (it is v1alpha and
may change) is logged and the journey is stored without the product step; the screen says so in
Updates. A failed read of the stored rows is logged and the days are read live.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..seo.config import BrandConfig, config
from ..seo.integrations import google
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseClient, SupabaseError
from . import behaviour, data
from .config import STORE_BRAND, cro_client, cro_config, is_new_db
from .conversion import HUMAN, run
from .kept import Kept
from .landing import norm_path
from .traffic import Window, num, since

log = logging.getLogger(__name__)

TABLE = "cro_journey"
CONFLICT = "store_id,period_to,source,split,split_value"
WINDOW_DAYS = 28  # complete days ending yesterday (store's own time)
LANDING_PAGES = 15  # GA4's funnel breakdown gives at most 15 values
COMPARED_PAGES = 100  # landing pages read for the days compared with, so ours are found there
GA4_KEEP_SECONDS = 6 * 3600.0
GA4_KEPT = 12  # picked periods' GA4 steps kept (each about 2 KB)
KEEP_DAYS = 90  # stored reads kept
ALL, DEVICE, LANDING = "all", "device", "landing_page"
DEVICES = ("mobile", "desktop", "tablet")  # the order shown; GA4 and Shopify use the same names
SHOPIFY_FIELDS = (
    "sessions, sessions_with_cart_additions, sessions_that_reached_checkout, "
    "sessions_that_completed_checkout, time_to_first_cart, time_to_first_checkout, "
    "time_to_first_purchase"
)
# Shopify's field -> ours; the times are averages in seconds from the start of the visit.
SHOPIFY_COUNTS = {
    "sessions": "visits",
    "sessions_with_cart_additions": "cart",
    "sessions_that_reached_checkout": "checkout",
    "sessions_that_completed_checkout": "ordered",
}
SHOPIFY_TIMES = {  # time field -> the count it is an average over
    "time_to_first_cart": ("to_cart_s", "cart"),
    "time_to_first_checkout": ("to_checkout_s", "checkout"),
    "time_to_first_purchase": ("to_purchase_s", "ordered"),
}
GA4_STEPS = {1: "visit", 2: "product"}  # funnel step number -> our key
GA4_COUNTRY = "United States"  # GA4's product step counts US visitors only (see above)
GA4_TOTAL = "RESERVED_TOTAL"


# ----------------------------------------------------------------------------- pure
def window(today: date) -> Window:
    """The WINDOW_DAYS complete days before the store's `today` (pure)."""
    return (today - timedelta(days=WINDOW_DAYS), today - timedelta(days=1))


def funnel_body(w: Window, breakdown: str, pages: list[str] | None = None) -> dict[str, Any]:
    """GA4's closed funnel session_start -> view_item over `w`, split by `breakdown` (pure). GA4
    picks each step's top values on its own, so a landing page in step 1's list can be missing
    from step 2's (seen 11 Dec 2026); with `pages` (Shopify's busiest landing pages) both steps
    are asked about exactly those pages. Only visitors in GA4_COUNTRY are counted."""

    def step(name: str, event: str) -> dict[str, Any]:
        return {"name": name, "filterExpression": {"funnelEventFilter": {"eventName": event}}}

    filters: list[dict[str, Any]] = [
        {"filter": {"fieldName": "country", "stringFilter": {"value": GA4_COUNTRY}}}
    ]
    if pages:
        filters.append(
            {
                "filter": {
                    "fieldName": "landingPage",
                    "inListFilter": {"values": pages, "caseSensitive": False},
                }
            }
        )
    return {
        "dimensionFilter": {"andGroup": {"expressions": filters}},
        "dateRanges": [{"startDate": w[0].isoformat(), "endDate": w[1].isoformat()}],
        "funnel": {
            "isOpenFunnel": False,
            "steps": [step("Visit", "session_start"), step("Product", "view_item")],
        },
        "funnelBreakdown": {"breakdownDimension": {"name": breakdown}, "limit": LANDING_PAGES},
        "funnelVisualizationType": "STANDARD_FUNNEL",
    }


def ga4_counts(answer: dict[str, Any], paths: bool = False) -> dict[str, dict[str, int | None]]:
    """GA4's funnel table as {breakdown value: {visit, product}} in people; the total is under ''
    (pure). Landing pages (`paths`) are normalised like Shopify's. A step GA4 left out of its
    answer is None (not known), never 0."""
    out: dict[str, dict[str, int | None]] = {}
    for row in (answer.get("funnelTable") or {}).get("rows") or []:
        dims = [d.get("value", "") for d in row.get("dimensionValues") or []]
        mets = [m.get("value") for m in row.get("metricValues") or []]
        if len(dims) < 2 or not mets:
            continue
        try:
            step = GA4_STEPS.get(int(str(dims[0]).split(".")[0]))
        except ValueError:
            continue
        if step is None:
            continue
        value = "" if dims[1] == GA4_TOTAL else (norm_path(dims[1]) if paths else dims[1])
        counts = out.setdefault(value, dict.fromkeys(GA4_STEPS.values()))
        counts[step] = (counts[step] or 0) + int(num(mets[0]))
    return out


def shopify_queries(w: Window, pages: int = LANDING_PAGES) -> dict[str, tuple[str, str | None]]:
    """The three ShopifyQL reports (whole store, per device, the `pages` busiest landing pages) and
    each one's split column (pure)."""
    base = f"FROM sessions SHOW {SHOPIFY_FIELDS} {HUMAN}"
    return {
        ALL: (f"{base}{since(w)}", None),
        DEVICE: (f"{base}GROUP BY session_device_type {since(w)}", "session_device_type"),
        LANDING: (
            f"{base}GROUP BY landing_page_path {since(w)} ORDER BY sessions DESC LIMIT {pages}",
            "landing_page_path",
        ),
    }


def shopify_counts(rows: list[dict[str, Any]], key: str | None) -> dict[str, dict[str, Any]]:
    """Shopify's rows as {split value: {visits, cart, checkout, ordered, to_cart_s, to_checkout_s,
    to_purchase_s}}; the whole store is under '' (pure). A time is None when no visit reached its
    step (Shopify then has no average). In a split report a row with no split value is Shopify's
    totals row and is skipped, as everywhere in CRO; devices are lower case like GA4's."""
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        raw = r.get(key) if key is not None else ""
        if raw is None:
            continue  # a totals row
        value = norm_path(raw) if key == "landing_page_path" else str(raw).strip().lower()
        m: dict[str, Any] = {
            ours: int(num(r.get(theirs))) for theirs, ours in SHOPIFY_COUNTS.items()
        }
        for theirs, (ours, over) in SHOPIFY_TIMES.items():
            got = r.get(theirs)
            m[ours] = round(num(got), 1) if m[over] > 0 and got not in (None, "") else None
        out[value] = _merged(out[value], m) if value in out else m
    return out


def _merged(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Two spellings of one landing page as one: counts added, each average time weighted by the
    visits it averages over (pure)."""
    out = {k: a[k] + b[k] for k in SHOPIFY_COUNTS.values()}
    for ours, over in SHOPIFY_TIMES.values():
        parts = [(m[ours], m[over]) for m in (a, b) if m[ours] is not None and m[over] > 0]
        weight = sum(n for _, n in parts)
        out[ours] = round(sum(t * n for t, n in parts) / weight, 1) if weight else None
    return out


def checkout_minutes(m: dict[str, Any] | None) -> float | None:
    """The ESTIMATED minutes in checkout: Shopify's average time to the first purchase minus its
    average time to the first checkout; None without both or when the difference is negative
    (pure)."""
    if not m or m.get("to_purchase_s") is None or m.get("to_checkout_s") is None:
        return None
    gap = float(m["to_purchase_s"]) - float(m["to_checkout_s"])
    return round(gap / 60, 1) if gap >= 0 else None


def share(went: Any, of: Any) -> float | None:
    """went / of to 4 places; None without a base (pure)."""
    return round(went / of, 4) if went is not None and of else None


def line(name: str, ga4: dict[str, Any] | None, shop: dict[str, Any] | None) -> dict[str, Any]:
    """One row of the journey: GA4's people and product share, Shopify's visits, step shares and
    times, and the checkout-time estimate (pure)."""
    s = shop or {}
    visits = s.get("visits")
    return {
        "name": name,
        "people": (ga4 or {}).get("visit"),
        "product_rate": share((ga4 or {}).get("product"), (ga4 or {}).get("visit")),
        "visits": visits,
        "cart": s.get("cart"),
        "checkout": s.get("checkout"),
        "ordered": s.get("ordered"),
        "cart_rate": share(s.get("cart"), visits),
        "checkout_rate": share(s.get("checkout"), visits),
        "order_rate": share(s.get("ordered"), visits),
        "to_cart_min": _minutes(s.get("to_cart_s")),
        "to_checkout_min": _minutes(s.get("to_checkout_s")),
        "to_purchase_min": _minutes(s.get("to_purchase_s")),
        "checkout_min": checkout_minutes(s),
    }


def _minutes(seconds: float | None) -> float | None:
    return round(seconds / 60, 1) if seconds is not None else None


def shape(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The journey screen from the stored rows of the newest read: the whole store, each device
    (phones first) and Shopify's busiest landing pages, GA4's figures joined where it has the page
    (pure). None without rows."""
    if not rows:
        return None
    newest = max(str(r["period_to"]) for r in rows)
    rows = [r for r in rows if str(r["period_to"]) == newest]
    period = (str(rows[0]["period_from"]), newest)
    got = {(r["source"], r["split"], r["split_value"]): r["metrics"] or {} for r in rows}
    return _view(got, period, max(str(r.get("read_at") or "") for r in rows) or None)


def _view(
    got: dict[tuple[str, str, str], dict[str, Any]], period: tuple[str, str], read_at: str | None
) -> dict[str, Any]:
    """The screen from {(source, split, split value): metrics} (pure)."""

    def pick(source: str, split: str, value: str) -> Any:
        return got.get((source, split, value))

    landing = sorted(
        (v for (src, split, v) in got if src == "shopify" and split == LANDING),
        key=lambda v: (-int(got[("shopify", LANDING, v)].get("visits") or 0), v),
    )
    return {
        "period": {"from": period[0], "to": period[1]},
        "read_at": read_at,
        "ga4": any(src == "ga4" for (src, _s, _v) in got),
        "all": line("", pick("ga4", ALL, ""), pick("shopify", ALL, "")),
        "devices": [
            line(d, pick("ga4", DEVICE, d), pick("shopify", DEVICE, d))
            for d in DEVICES
            if pick("shopify", DEVICE, d) or pick("ga4", DEVICE, d)
        ],
        "landing_pages": [
            line(v, pick("ga4", LANDING, v), pick("shopify", LANDING, v)) for v in landing
        ],
    }


# ----------------------------------------------------------------------------- the read
def read_journey(store: str, local_now: datetime, conn: behaviour.Connections) -> dict[str, Any]:
    """Read and store the journey for the WINDOW_DAYS days before the store's today (`conn.db`
    set). Shopify must answer (raises shopify.AnalyticsError or SupabaseError); GA4's funnel is
    left out quietly, logged, when it fails."""
    c = conn.db or cro_client()
    brand = config.brands[STORE_BRAND[store]]
    owner = behaviour.owner_ids(store, c)
    w = window(local_now.date())
    shop = {
        split: shopify_counts(run(store, q), key) for split, (q, key) in shopify_queries(w).items()
    }
    hooks = google.Hooks(conn.google_transport, conn.sleep)
    ga4, ga4_state = read_ga4(brand, w, list(shop[LANDING]), hooks)
    read_at = local_now.astimezone(UTC).isoformat()
    rows = [
        {
            **owner,
            "period_from": w[0].isoformat(),
            "period_to": w[1].isoformat(),
            "read_at": read_at,
            "source": source,
            "split": split,
            "split_value": value[:2000],
            "metrics": metrics,
        }
        for source, parts in (("shopify", shop), ("ga4", ga4))
        for split, values in parts.items()
        for value, metrics in values.items()
    ]
    c.upsert(TABLE, rows, CONFLICT)
    store_id = ("store_id", f"eq.{owner['store_id']}")
    # A second read of the same days (after a restart) replaces the first: rows it no longer has
    # (a page that left the busiest 15, a GA4 step now missing) are removed, so a repeat is safe.
    c.delete_returning(
        TABLE,
        [
            store_id,
            ("period_to", f"eq.{w[1].isoformat()}"),
            ("read_at", f"lt.{read_at}"),
            ("select", "period_to"),
        ],
    )
    c.delete_returning(
        TABLE,
        [
            store_id,
            ("period_to", f"lt.{(w[1] - timedelta(days=KEEP_DAYS)).isoformat()}"),
            ("select", "period_to"),
        ],
    )
    return {"state": "ok", "ga4": ga4_state, "rows": len(rows)}


def read_ga4(
    brand: BrandConfig,
    w: Window,
    pages: list[str],
    hooks: google.Hooks,
    retry_states: tuple[str, ...] = google.RETRY_STATES,
) -> tuple[dict[str, dict[str, dict[str, int | None]]], str]:
    """GA4's product step per device and for Shopify's busiest landing pages (`pages`) ({} and the
    reason when it cannot be read; never raises)."""
    if not google.ga4_configured(brand):
        return {}, "not_configured"
    try:
        by_device = ga4_counts(
            google.ga4_run_funnel_report(
                brand, funnel_body(w, "deviceCategory"), hooks, retry_states
            )
        )
        by_page = ga4_counts(
            google.ga4_run_funnel_report(
                brand, funnel_body(w, "landingPage", pages), hooks, retry_states
            ),
            paths=True,
        )
    except (google.GoogleApiError, HttpError, RuntimeError) as e:
        # Google's sign-in failing (HttpError, RuntimeError) is a GA4 failure too: Shopify's part
        # is still stored.
        log.warning(
            "CRO visitor journey: GA4's funnel for %s not read (stored without the product "
            "step): %s",
            brand.id,
            getattr(e, "message", str(e)),
        )
        return {}, str(getattr(e, "state", "error"))
    total = by_device.pop("", None)
    by_page.pop("", None)
    return {ALL: {"": total} if total else {}, DEVICE: by_device, LANDING: by_page}, "ok"


JOURNEY = behaviour.DailyRead(
    "Visitor journey",
    {},
    lambda: cro_config().journey_read,
    lambda b: bool(b.shop_domain),
    read_journey,
)


def read_journey_if_due(
    store: str, local_now: datetime, conn: behaviour.Connections | None = None
) -> dict[str, Any]:
    """The store's journey once per store's local day (in the CRO round). Never raises."""
    return JOURNEY.run(store, local_now, conn)


# ----------------------------------------------------------------------------- the screen
def stored(store: str, c: SupabaseClient, w: Window | None = None) -> list[dict[str, Any]]:
    """The store's most recent stored rows in one read (a read is about 40 rows; shape() keeps the
    newest), or with `w` the ones of exactly those days. Raises SupabaseError."""
    days = (
        [("period_from", f"eq.{w[0].isoformat()}"), ("period_to", f"eq.{w[1].isoformat()}")]
        if w
        else []
    )
    return c.select(
        TABLE,
        [
            ("select", "period_from,period_to,source,split,split_value,metrics,read_at"),
            ("store_id", f"eq.{data.store_row(store, c)['id']}"),
            *days,
            ("order", "period_to.desc"),
        ],
        limit=200,
    ).rows


def _stored_view(store: str, w: Window) -> dict[str, Any] | None:
    """The journey the daily read stored for exactly these days, whole (GA4's step too); None when
    there is none or the table cannot be read (logged): the days are then read live."""
    try:
        c = cro_client()
        view = shape(stored(store, c, w)) if is_new_db(c) else None
    except SupabaseError as e:
        log.warning("CRO visitor journey: stored rows for %s not read: %s", store, e.message)
        return None
    return view if view and view["ga4"] else None


def for_dates(store: str, w: Window, compared: bool = False) -> dict[str, Any]:
    """The journey of any days: as stored when the daily read has exactly these days, otherwise
    Shopify's part read now, with GA4's step left to product_step (`journey.ga4` false). `compared`
    marks the days compared with: more landing pages are read, so the shown ones are found among
    them. Raises AnalyticsError when Shopify does not answer."""
    if not compared and (view := _stored_view(store, w)):
        return {"journey": view}
    reports = shopify_queries(w, COMPARED_PAGES if compared else LANDING_PAGES)
    with ThreadPoolExecutor(max_workers=len(reports), thread_name_prefix="cro-journey") as pool:
        rows = {split: pool.submit(run, store, query) for split, (query, _key) in reports.items()}
        got = {
            ("shopify", split, value): metrics
            for split, (_query, key) in reports.items()
            for value, metrics in shopify_counts(rows[split].result(), key).items()
        }
    return {"journey": _view(got, (w[0].isoformat(), w[1].isoformat()), None)}


_product: Kept[dict[str, Any]] = Kept(GA4_KEPT)


def product_step(store: str, w: Window, shown: Window) -> dict[str, Any]:
    """GA4's product step for the days `w`: {state, all, devices, landing_pages}, each line {people,
    product_rate}. The landing pages are the busiest of the days `shown`, so the same pages are
    asked about in both periods. `state` is "ok" or why it is missing. Raises AnalyticsError when
    Shopify's page list cannot be read."""
    if w == shown and (view := _stored_view(store, w)):
        return {
            "state": "ok",
            "all": _people(view["all"]),
            "devices": {r["name"]: _people(r) for r in view["devices"]},
            "landing_pages": {r["name"]: _people(r) for r in view["landing_pages"]},
        }
    query, key = shopify_queries(shown)[LANDING]
    pages = list(shopify_counts(run(store, query), key))

    def read() -> dict[str, Any]:
        # A person is waiting: only a broken connection is asked again. Three tries of a minute each
        # would outlast the page's own 180-second limit.
        got, state = read_ga4(
            config.brands[STORE_BRAND[store]], w, pages, google.Hooks(), ("connection_failed",)
        )
        lines = {
            split: {v: _people(line(v, m, None)) for v, m in got.get(split, {}).items()}
            for split in (ALL, DEVICE, LANDING)
        }
        return {
            "state": state,
            "all": lines[ALL].get(""),
            "devices": lines[DEVICE],
            "landing_pages": lines[LANDING],
        }

    return _product.get(
        (store, w, shown), read, lambda a: GA4_KEEP_SECONDS if a["state"] == "ok" else 0.0
    )


def _people(r: dict[str, Any]) -> dict[str, Any]:
    return {"people": r["people"], "product_rate": r["product_rate"]}

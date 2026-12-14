"""Search Console and GA4 reporting, kept apart on purpose: Search Console counts Google search clicks
per URL; GA4 counts sessions that landed on a URL from any channel. They are never merged.

Which rows a report may read depends only on the mode (report_sources):
  normal mode (default)       live API rows, otherwise explicitly imported rows. Demo fixtures are never read,
                              even for a brand with no real data: missing data stays missing and says why.
  demo mode (DEMO_MODE=true)  demo fixtures only. Real rows are not read, so one report never mixes the two.
Every response says which source it used and, when there is nothing to show, why: not set up, never synced,
syncing, sync failed, synced with no rows for the range (or, in demo mode, demo data not loaded).
Missing data is None ("—"), never 0."""
from __future__ import annotations

from ..config import config
from ..db import Row, all_rows, get
from ..integrations.status import status_of
from ..util import add_days, days_between, page_path
from . import blog_orders

LABEL = {"api": "Live API", "excel": "Manual import (Excel)", "demo": "Demo fixture — not real data"}
# Why a range has no rows, from the integration's own status.
EMPTY_STATE = {"pending_setup": "not_set_up", "syncing": "syncing", "error": "sync_failed", "connected": "no_rows"}


def report_sources() -> tuple[str, ...]:
    """The row sources reports may read, in order of preference. Normal and demo sources are never combined."""
    return ("demo",) if config.demo_mode else ("api", "excel")


def _pick_source(table: str, brand_id: str, frm: str, to: str) -> dict:
    key = "gsc" if table.startswith("gsc") else "ga4"
    integ = None if config.demo_mode else status_of(key, brand_id)
    for kind in report_sources():
        r = get(f"SELECT MIN(date) mn, MAX(date) mx, MAX(imported_at) ts FROM {table} WHERE brand_id = ? AND source = ? AND date BETWEEN ? AND ?",
                brand_id, kind, frm, to)
        if r and r["mn"]:
            # "partial": the source has rows, but not up to the end of the range (provider delay, or not synced lately).
            return {"kind": kind, "label": LABEL[kind], "state": "partial" if r["mx"] < to else "ok",
                    "syncedAt": (integ or {}).get("last_success_at") if kind == "api" and integ else r["ts"],
                    "coverage": {"from": r["mn"], "to": r["mx"]}}
    if config.demo_mode:
        return {"kind": None, "label": "No demo data", "state": "demo_not_loaded", "lastError": None, "syncedAt": None,
                "coverage": {"from": None, "to": None}}
    state = EMPTY_STATE.get((integ or {}).get("status") or "", "not_synced")
    return {"kind": None, "label": "No data", "state": state, "lastError": (integ or {}).get("last_error") if state == "sync_failed" else None,
            "syncedAt": (integ or {}).get("last_success_at"), "coverage": {"from": None, "to": None}}


def _article_index(brand_id: str) -> dict[str, dict]:
    return {page_path(a["live_url"]): {"id": a["id"], "title": a["title"]}
            for a in all_rows("SELECT id, title, live_url FROM articles WHERE brand_id = ? AND live_url IS NOT NULL", brand_id)}


def _prev(frm: str, to: str) -> dict:
    n = days_between(frm, to) + 1
    return {"from": add_days(frm, -n), "to": add_days(frm, -1)}


def _gsc_totals(brand_id: str, src: str, frm: str, to: str) -> dict:
    r = get("SELECT SUM(clicks) c, SUM(impressions) i, SUM(position * impressions) pw FROM gsc_page_daily WHERE brand_id = ? AND source = ? AND date BETWEEN ? AND ?",
            brand_id, src, frm, to) or {}
    c, i = r.get("c") or 0, r.get("i") or 0
    return {"clicks": c, "impressions": i, "ctr": c / i if i else None, "position": (r.get("pw") or 0) / i if i else None}


def search_pages(brand_id: str, frm: str, to: str) -> dict[str, dict[str, int]]:
    """Google search clicks and impressions per page URL for frm..to, from the stored Search Console rows (blog
    pages only: SEO reads Search Console for /blogs/ URLs). Empty when there are no rows. For CRO's drop points
    funnel (8 Dec 2026)."""
    source = _pick_source("gsc_page_daily", brand_id, frm, to)
    if not source["kind"]:
        return {}
    rows = all_rows("""SELECT page, SUM(clicks) clicks, SUM(impressions) impressions FROM gsc_page_daily
                       WHERE brand_id = ? AND source = ? AND date BETWEEN ? AND ? GROUP BY page""", brand_id, source["kind"], frm, to)
    return {r["page"]: {"clicks": int(r["clicks"] or 0), "impressions": int(r["impressions"] or 0)} for r in rows}


def gsc_report(brand_id: str, frm: str, to: str) -> dict:
    source = _pick_source("gsc_page_daily", brand_id, frm, to)
    if not source["kind"]:
        return {"brand": brand_id, "source": source, "totals": None, "previous": None, "series": [], "pages": [], "queries": None, "declining": [], "opportunities": []}
    src, prev = source["kind"], _prev(frm, to)
    series = all_rows("""SELECT date, SUM(clicks) clicks, SUM(impressions) impressions, SUM(position*impressions)/NULLIF(SUM(impressions),0) position
                         FROM gsc_page_daily WHERE brand_id = ? AND source = ? AND date BETWEEN ? AND ? GROUP BY date ORDER BY date""", brand_id, src, frm, to)
    idx = _article_index(brand_id)

    def page_rows(f: str, t: str) -> list[Row]:
        return all_rows("""SELECT page, SUM(clicks) clicks, SUM(impressions) impressions, SUM(position*impressions)/NULLIF(SUM(impressions),0) position
                           FROM gsc_page_daily WHERE brand_id = ? AND source = ? AND date BETWEEN ? AND ? GROUP BY page""", brand_id, src, f, t)

    before = {p["page"]: p for p in page_rows(prev["from"], prev["to"])}
    pages = sorted(({**p, "ctr": p["clicks"] / p["impressions"] if p["impressions"] else None,
                     "prevClicks": (before.get(p["page"]) or {}).get("clicks", 0), "article": idx.get(p["page"])}
                    for p in page_rows(frm, to)), key=lambda p: (-p["clicks"], -p["impressions"]))
    declining = sorted(({**p, "change": p["clicks"] - p["prevClicks"]} for p in pages if p["prevClicks"] >= 5 and p["clicks"] < p["prevClicks"] * 0.75),
                       key=lambda p: p["change"])[:10]
    qp = get("""SELECT start_date, end_date FROM gsc_query_period WHERE brand_id = ? AND source = ?
                GROUP BY start_date, end_date ORDER BY end_date DESC LIMIT 1""", brand_id, src)
    queries, opportunities = None, []
    if qp:
        rows = all_rows("""SELECT query, SUM(clicks) clicks, SUM(impressions) impressions, SUM(position*impressions)/NULLIF(SUM(impressions),0) position
                           FROM gsc_query_period WHERE brand_id = ? AND source = ? AND start_date = ? AND end_date = ? GROUP BY query
                           ORDER BY clicks DESC, impressions DESC LIMIT 50""", brand_id, src, qp["start_date"], qp["end_date"])
        queries = {"period": {"from": qp["start_date"], "to": qp["end_date"]},
                   "rows": [{**q, "ctr": q["clicks"] / q["impressions"] if q["impressions"] else None} for q in rows]}
        # "Striking distance": already on page 1–2 with real impressions; a better title, section or
        # internal links can move the page up.
        opportunities = [{**o, "ctr": o["clicks"] / o["impressions"] if o["impressions"] else None, "article": idx.get(o["page"])}
                         for o in all_rows("""SELECT query, page, clicks, impressions, position FROM gsc_query_period
                                              WHERE brand_id = ? AND source = ? AND start_date = ? AND end_date = ? AND position BETWEEN 4 AND 20 AND impressions >= 20
                                              ORDER BY impressions DESC LIMIT 12""", brand_id, src, qp["start_date"], qp["end_date"])]
    return {"brand": brand_id, "source": source, "totals": _gsc_totals(brand_id, src, frm, to), "previous": _gsc_totals(brand_id, src, prev["from"], prev["to"]),
            "previousRange": prev, "series": series, "pages": pages[:100], "queries": queries, "declining": declining, "opportunities": opportunities}


def _ga4_totals(brand_id: str, src: str, frm: str, to: str) -> dict:
    r = get("""SELECT SUM(sessions) s, SUM(engaged_sessions) e, SUM(avg_engagement_seconds*sessions) d, SUM(key_events) k
               FROM ga4_page_daily WHERE brand_id = ? AND source = ? AND date BETWEEN ? AND ?""", brand_id, src, frm, to) or {}
    sessions = r.get("s") or 0
    return {"sessions": sessions, "engagedSessions": r.get("e") or 0,
            "engagementRate": (r.get("e") or 0) / sessions if sessions else None,
            "avgEngagementSeconds": (r.get("d") or 0) / sessions if sessions else None, "keyEvents": r.get("k") or 0}


def ga4_report(brand_id: str, frm: str, to: str) -> dict:
    source = _pick_source("ga4_page_daily", brand_id, frm, to)
    if not source["kind"]:
        return {"brand": brand_id, "source": source, "totals": None, "previous": None, "series": [], "pages": []}
    src, prev, idx = source["kind"], _prev(frm, to), _article_index(brand_id)
    series = all_rows("""SELECT date, SUM(sessions) sessions, SUM(engaged_sessions) engaged, SUM(key_events) key_events FROM ga4_page_daily
                         WHERE brand_id = ? AND source = ? AND date BETWEEN ? AND ? GROUP BY date ORDER BY date""", brand_id, src, frm, to)
    pages = [{**p, "engagementRate": p["engaged"] / p["sessions"] if p["sessions"] else None, "article": idx.get(p["page_path"])}
             for p in all_rows("""SELECT page_path, SUM(sessions) sessions, SUM(engaged_sessions) engaged,
                                         SUM(avg_engagement_seconds*sessions)/NULLIF(SUM(sessions),0) avg_seconds, SUM(key_events) key_events
                                  FROM ga4_page_daily WHERE brand_id = ? AND source = ? AND date BETWEEN ? AND ? GROUP BY page_path ORDER BY sessions DESC LIMIT 100""",
                               brand_id, src, frm, to)]
    return {"brand": brand_id, "source": source, "totals": _ga4_totals(brand_id, src, frm, to), "previous": _ga4_totals(brand_id, src, prev["from"], prev["to"]),
            "previousRange": prev, "series": series, "pages": pages}


def _could_have_traffic(r: Row, to: str) -> bool:
    """A missing row means a real 0 only for an article that was live during the range. For a hidden draft, or one first
    published after the range, there is nothing to measure, so its metrics are None, not 0."""
    return bool(r["shopify_published"]) and (not r["published_at"] or str(r["published_at"])[:10] <= to)


def article_performance(brand_id: str, frm: str, to: str) -> dict:
    """One row per article, with its blog orders over the same days (see article_rows)."""
    return article_rows(brand_id, frm, to, blog_orders.by_article(brand_id, frm, to))


def article_rows(brand_id: str, frm: str, to: str, sold: dict[str, dict] | None, articles: list[Row] | None = None) -> dict:
    """One row per article; `sold` is orders and cents per blog path (None before blog orders were first read). Columns from a source with no data stay None ("—"), never 0. A 0 is shown only when the
    source has data for the range and the article was live but received no clicks or sessions. `articles` are the brand's
    live articles when the caller has already read them (the scorecard, services/scorecard.py), so they are read once."""
    g = _pick_source("gsc_page_daily", brand_id, frm, to)
    a = _pick_source("ga4_page_daily", brand_id, frm, to)
    gsc = {r["page"]: r for r in all_rows("""SELECT page, SUM(clicks) clicks, SUM(impressions) impressions, SUM(position*impressions)/NULLIF(SUM(impressions),0) position
                                             FROM gsc_page_daily WHERE brand_id = ? AND source = ? AND date BETWEEN ? AND ? GROUP BY page""",
                                          brand_id, g["kind"], frm, to)} if g["kind"] else {}
    ga = {r["page_path"]: r for r in all_rows("""SELECT page_path, SUM(sessions) sessions, SUM(engaged_sessions) engaged, SUM(key_events) key_events
                                                 FROM ga4_page_daily WHERE brand_id = ? AND source = ? AND date BETWEEN ? AND ? GROUP BY page_path""",
                                              brand_id, a["kind"], frm, to)} if a["kind"] else {}
    rows = []
    if articles is None:
        articles = all_rows("SELECT id, title, status, live_url, published_at, shopify_published FROM articles WHERE brand_id = ? AND live_url IS NOT NULL ORDER BY published_at DESC", brand_id)
    for r in articles:
        p = page_path(r["live_url"])
        sc, an = gsc.get(p), ga.get(p)
        so = sold.get(p, {"orders": 0, "cents": 0}) if sold is not None else None
        zero_ok = _could_have_traffic(r, to)
        g_on = bool(g["kind"]) and (sc is not None or zero_ok)
        a_on = bool(a["kind"]) and (an is not None or zero_ok)
        rows.append({
            "id": r["id"], "title": r["title"], "status": r["status"], "url": r["live_url"], "published_at": r["published_at"], "live": bool(r["shopify_published"]),
            "clicks": (sc or {}).get("clicks", 0) if g_on else None,
            "impressions": (sc or {}).get("impressions", 0) if g_on else None,
            "ctr": sc["clicks"] / sc["impressions"] if g_on and sc and sc["impressions"] else None,
            "position": sc["position"] if g_on and sc else None,
            "sessions": (an or {}).get("sessions", 0) if a_on else None,
            "engagementRate": an["engaged"] / an["sessions"] if a_on and an and an["sessions"] else None,
            "keyEvents": (an or {}).get("key_events", 0) if a_on else None,
            "orders": so["orders"] if so is not None else None,
            "revenueCents": so["cents"] if so is not None else None,
        })
    return {"brand": brand_id, "sources": {"gsc": g, "ga4": a}, "rows": rows, "ordersMeasured": sold is not None}


def article_queries(brand_id: str, url: str) -> dict | None:
    p = page_path(url)
    sources = report_sources()
    qp = get(f"""SELECT source, start_date, end_date FROM gsc_query_period WHERE brand_id = ? AND page = ? AND source IN ({','.join('?' for _ in sources)})
                 ORDER BY CASE source WHEN 'api' THEN 0 WHEN 'excel' THEN 1 ELSE 2 END, end_date DESC LIMIT 1""", brand_id, p, *sources)
    if not qp:
        return None
    return {"source": qp["source"], "period": {"from": qp["start_date"], "to": qp["end_date"]},
            "rows": all_rows("""SELECT query, clicks, impressions, position FROM gsc_query_period WHERE brand_id = ? AND page = ? AND source = ? AND start_date = ? AND end_date = ?
                                ORDER BY clicks DESC, impressions DESC LIMIT 25""", brand_id, p, qp["source"], qp["start_date"], qp["end_date"])}


# ---------------- the SEO & Blog Overview's results band (owner, 7 Dec 2026) ----------------

RESULTS_DAYS = 30
SEARCH_LAG_DAYS = 3        # Search Console settles about 3 days after the day it describes
TOP_ARTICLES = 5
RESULT_KEYS = ("clicks", "clicksBefore", "impressions", "sessions", "sessionsBefore", "live")
RATE_KEYS = (("orders", "sessions", "conversion"), ("ordersBefore", "sessionsBefore", "conversionBefore"))


def blog_results(brand_ids: list[str], today: str, sold: dict[str, dict[str, dict]]) -> dict:
    """The Overview's results band: Google clicks, times shown, blog visitors and the blog conversion rate for the last
    30 days of data against the 30 before, live articles, and the top articles. Per brand and added together (on All the Overview shows the
    total with each brand's share). A brand with no data for a figure is None there and left out of the total.
    `sold` is the revenue card's orders per brand and blog path (blog_orders.revenue "byArticle"), so the top
    articles add up to that card and the orders are not read again."""
    to = add_days(today, -SEARCH_LAG_DAYS)
    frm = add_days(to, -(RESULTS_DAYS - 1))
    per = {b: _with_conversion({**_traffic(b, frm, to), "live": _live_articles(b),
                                **(blog_orders.orders_in_windows(b, _prev(frm, to)["from"], frm, to) or {"orders": None, "ordersBefore": None})})
           for b in brand_ids}
    return {"window": {"from": frm, "to": to}, "previousWindow": _prev(frm, to), "brands": per,
            "totals": {**{k: _sum_known([p[k] for p in per.values()]) for k in RESULT_KEYS}, **_total_conversion(list(per.values()))},
            "top": top_articles(brand_ids, frm, to, sold)}


def _traffic(brand_id: str, frm: str, to: str) -> dict:
    """Clicks, times shown and visitors for the window and the 30 days before, one query per source."""
    before_from = _prev(frm, to)["from"]
    g = _pick_source("gsc_page_daily", brand_id, before_from, to)["kind"]
    a = _pick_source("ga4_page_daily", brand_id, before_from, to)["kind"]
    sc = get("""SELECT SUM(CASE WHEN date >= ? THEN clicks END) clicks, SUM(CASE WHEN date >= ? THEN impressions END) impressions,
                       SUM(CASE WHEN date < ? THEN clicks END) before FROM gsc_page_daily
                WHERE brand_id = ? AND source = ? AND date BETWEEN ? AND ?""", frm, frm, frm, brand_id, g, before_from, to) if g else None
    an = get("""SELECT SUM(CASE WHEN date >= ? THEN sessions END) sessions, SUM(CASE WHEN date < ? THEN sessions END) before
                FROM ga4_page_daily WHERE brand_id = ? AND source = ? AND date BETWEEN ? AND ?""", frm, frm, brand_id, a, before_from, to) if a else None
    return {"clicks": (sc["clicks"] or 0) if sc else None, "clicksBefore": (sc["before"] or 0) if sc else None,
            "impressions": (sc["impressions"] or 0) if sc else None,
            "sessions": (an["sessions"] or 0) if an else None, "sessionsBefore": (an["before"] or 0) if an else None}


def conversion_rate(orders: int | None, sessions: int | None) -> float | None:
    """Blog conversion rate (owner, 7 Dec 2026): orders from shoppers who read a blog article, divided by the visits
    that began on a blog page, over the same days. None when either is not measured or there were no visits."""
    if orders is None or not sessions:
        return None
    return orders / sessions


def _with_conversion(brand: dict) -> dict:
    return {**brand, **{rate: conversion_rate(brand[o], brand[s]) for o, s, rate in RATE_KEYS}}


def _total_conversion(brands: list[dict]) -> dict:
    """Both brands' rate together: orders over visits of only the brands where both are measured, so a brand without
    order data does not lower the rate. Also the orders added together, for the card's line of context."""
    out: dict = {}
    for o, s, rate in RATE_KEYS:
        both = [b for b in brands if b[o] is not None and b[s] is not None]
        out[o] = sum(b[o] for b in both) if both else None
        out[rate] = conversion_rate(out[o], sum(b[s] for b in both)) if both else None
    return out


def _live_articles(brand_id: str) -> int:
    return int(get("SELECT COUNT(*) n FROM articles WHERE brand_id = ? AND shopify_published = 1", brand_id)["n"])  # type: ignore[index]


def _sum_known(values: list) -> int | None:
    known = [v for v in values if v is not None]
    return sum(known) if known else None


def top_articles(brand_ids: list[str], frm: str, to: str, sold: dict[str, dict[str, dict]]) -> list[dict]:
    """The best live articles across the brands: most blog revenue first, then Google clicks, then visitors. Clicks and
    visitors cover the results window; orders and revenue come from `sold` (None for a brand not yet measured)."""
    rows = [{"id": r["id"], "title": r["title"], "brand": b, "clicks": r["clicks"], "sessions": r["sessions"],
             "orders": r["orders"], "revenueCents": r["revenueCents"]}
            for b in brand_ids for r in article_rows(b, frm, to, sold.get(b))["rows"] if r["live"]]
    rows.sort(key=lambda r: (r["revenueCents"] or 0, r["clicks"] or 0, r["sessions"] or 0), reverse=True)
    return rows[:TOP_ARTICLES]

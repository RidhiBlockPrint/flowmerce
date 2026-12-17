"""CRO Site health: Google's lab test per page (PageSpeed Insights) and Google's report of real
Chrome visitors per website (Chrome UX Report), read once a day and stored (owner, 10 Dec 2026;
docs/plans/cro-site-health.md).

* Lab tests: the homepage and the store's CRO_LAB_TEST_PAGES busiest landing pages by visits over
  the last 7 complete days (one ShopifyQL query), each on mobile and desktop, one test at a time.
  Kept per test: Google's performance score, the lab timings and the top FIXES fixes with Google's
  estimated time saving. A page Google cannot finish within its time limit is stored as
  'did_not_finish' and the next page is tested. The tests run in their own thread (scheduler.py),
  never inside the CRO round: one test can take 3 minutes and the round also syncs orders.
* Visitor report: the store's website on phones and desktops, the last 28 days as Google publishes
  them. The reader takes any website, so competitors can be read the same way later.
* Both are off unless switched on (CRO_LAB_TEST_READ, CRO_CRUX_READ) and GOOGLE_SPEED_API_KEY is
  set. Rows go to flowmerce.cro_page_speed (new-database-sql/cro_page_speed.sql), kept 400 days.
  Nothing is read from Google when a page opens: the Site health tab shows the stored rows.
* Cost on the server (measured 10 Dec 2026 on CPC's homepage): one lab answer is about 1.1 MB of
  JSON, read and dropped one at a time; reading it peaks at 3.1 MB and took 19 ms locally. The
  default 22 tests a store take 25 s to 3 minutes each, almost all of it waiting on Google; the
  visitor report is two small calls per store a day.

Error strategy: nothing fails loudly (no screen waits on these reads). Falls back quietly: a switch
off or no key (the round says "off" / "not_configured" and the tab says so in Updates); a page
Google cannot test (stored as did_not_finish or failed with Google's message; the tab shows it);
a failed read of the stored rows (service.py lists it in Updates). A refused key or Google's quota
stops the run and is logged; behaviour.DailyRead tries again the store's next day after a refused
key and an hour later after anything else, starting again from the homepage (tests saved before
stay saved and are overwritten).
"""

from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from ..seo.config import BrandConfig, config
from ..seo.integrations import google
from ..shipping.supabase import SupabaseClient, SupabaseError
from . import behaviour, clarity, data, site_health, tap_facts
from .config import STORE_BRAND, cro_client, cro_config, is_new_db, speed_key, tap_checks_on
from .conversion import HUMAN, run
from .landing import norm_path
from .traffic import num, since

log = logging.getLogger(__name__)

TABLE = "cro_page_speed"
CONFLICT = "site,source,day,page_path,device"
LAB, FIELD = "lab", "field"
DEVICES = {"mobile": "PHONE", "desktop": "DESKTOP"}  # our device -> the visitor report's name
FIXES = 3  # fixes kept per test
TOP_PAGES_DAYS = 7  # the busiest landing pages over this many complete days
TOP_PAGES_ROWS = 50
STORED_DAYS = 10  # the tab reads rows this recent; Google's visitor report lags 2-3 days
LAB_SCORE = (90, 50)  # Google's score bands: 90-100 good, 50-89 needs work, 0-49 poor
# Lighthouse audit -> our key. 'server-response-time' is the lab's time to the first byte.
LAB_METRICS = {
    "largest-contentful-paint": "lcp",
    "first-contentful-paint": "fcp",
    "total-blocking-time": "tbt",
    "cumulative-layout-shift": "cls",
    "speed-index": "si",
    "server-response-time": "ttfb",
}
FIELD_METRICS = {
    "largest_contentful_paint": "lcp",
    "interaction_to_next_paint": "inp",
    "cumulative_layout_shift": "cls",
    "first_contentful_paint": "fcp",
    "experimental_time_to_first_byte": "ttfb",
}
FIX_GROUPS = ("insights", "diagnostics")  # Lighthouse 13's places for fixes (checked 10 Dec 2026)
PASSED = 0.9  # an audit scoring this or more passes and is not a fix
TIME_SAVINGS = ("LCP", "FCP", "TBT")  # Google's estimated savings in ms (they overlap: not added)


# ----------------------------------------------------------------------------- pure rules
def score_rating(score: int | None) -> str | None:
    """'good' (90-100), 'needs_improvement' (50-89) or 'poor' (0-49) for a lab score; None without
    one (pure)."""
    if score is None:
        return None
    good, poor = LAB_SCORE
    return "good" if score >= good else ("needs_improvement" if score >= poor else "poor")


def half_up(x: float) -> int:
    """Whole number, a half rounded up (Python's round() rounds 2500.5 down to 2500, under a limit
    it is over) (pure)."""
    return math.floor(x + 0.5)


def lab_result(answer: dict[str, Any]) -> dict[str, Any]:
    """Google's score (0-100), the lab timings and the top fixes from one PageSpeed answer
    (pure)."""
    lh = answer.get("lighthouseResult") or {}
    perf = (lh.get("categories") or {}).get("performance") or {}
    raw = perf.get("score")
    # rounded half up, as Google shows it
    score = half_up(float(raw) * 100) if isinstance(raw, int | float) else None
    audits = lh.get("audits") or {}
    metrics: dict[str, float] = {}
    for audit, key in LAB_METRICS.items():
        value = (audits.get(audit) or {}).get("numericValue")
        if isinstance(value, int | float):
            metrics[key] = round(float(value), 3) if key == "cls" else float(half_up(value))
    error = (lh.get("runtimeError") or {}).get("message")
    return {
        "score": score,
        "metrics": metrics,
        "fixes": top_fixes(perf, audits),
        "error": str(error)[:300] if error else None,
    }


def top_fixes(perf: dict[str, Any], audits: dict[str, Any], n: int = FIXES) -> list[dict[str, Any]]:
    """The failing insights and diagnostics of the performance category, biggest estimated time
    saving first (Google's largest LCP, FCP or TBT estimate, in ms), then the lowest score; at
    most n. An audit without a score (informative, not applicable) is not a fix (pure)."""
    out: list[dict[str, Any]] = []
    for ref in perf.get("auditRefs") or []:
        if ref.get("group") not in FIX_GROUPS:
            continue
        audit = audits.get(ref.get("id")) or {}
        score = audit.get("score")
        if not isinstance(score, int | float) or score >= PASSED:
            continue
        savings: dict[str, float] = {}
        for k, v in (audit.get("metricSavings") or {}).items():
            if isinstance(v, int | float) and v > 0:
                savings[k] = round(float(v), 3) if k == "CLS" else float(round(v))
        out.append(
            {
                "id": str(ref["id"]),
                "title": str(audit.get("title") or ref["id"])[:200],
                "score": round(float(score), 2),
                "savings": savings,
            }
        )
    out.sort(key=lambda f: (-max(f["savings"].get(k, 0) for k in TIME_SAVINGS), f["score"]))
    return out[:n]


def field_result(answer: dict[str, Any] | None) -> dict[str, Any]:
    """Per measure the 75th percentile, Google's rating and the shares of good and poor visits, and
    the 28 days covered, from one Chrome UX Report answer; 'no_data' without one (pure)."""
    record = (answer or {}).get("record")
    if not record:
        return {"status": "no_data", "period": None, "metrics": {}}
    metrics: dict[str, Any] = {}
    for name, key in FIELD_METRICS.items():
        m = (record.get("metrics") or {}).get(name) or {}
        p75 = (m.get("percentiles") or {}).get("p75")
        if p75 is None:
            continue
        value = round(num(p75), 3) if key == "cls" else float(half_up(num(p75)))
        bins = [num(b.get("density")) for b in m.get("histogram") or []]
        three = len(bins) == 3  # good, needs work, poor
        metrics[key] = {
            "p75": value,
            "rating": site_health.rating(key, value),
            "good_share": round(bins[0] * 100, 1) if three else None,
            "poor_share": round(bins[2] * 100, 1) if three else None,
        }
    period = record.get("collectionPeriod") or {}
    return {
        "status": "ok",
        "period": {"from": _ymd(period.get("firstDate")), "to": _ymd(period.get("lastDate"))},
        "metrics": metrics,
    }


def _ymd(d: dict[str, Any] | None) -> str | None:
    """Google's {year, month, day} as YYYY-MM-DD; None when missing."""
    try:
        return date(int(d["year"]), int(d["month"]), int(d["day"])).isoformat() if d else None
    except KeyError, TypeError, ValueError:
        return None


def pages_to_test(rows: list[dict[str, Any]], n: int) -> list[str]:
    """The homepage, then the n busiest landing pages in Shopify's order (busiest first), each
    once (pure)."""
    out = ["/"]
    for r in rows:
        path = norm_path(r.get("landing_page_path"))
        if not str(r.get("landing_page_path") or "").startswith("/") or path in out:
            continue
        out.append(path)
        if len(out) > n:
            break
    return out


def top_pages_query(today: date) -> str:
    """The store's landing pages by visits (bots left out) over the last TOP_PAGES_DAYS complete
    days."""
    days = (today - timedelta(days=TOP_PAGES_DAYS), today - timedelta(days=1))
    return (
        f"FROM sessions SHOW sessions {HUMAN}GROUP BY landing_page_path {since(days)} "
        f"ORDER BY sessions DESC LIMIT {TOP_PAGES_ROWS}"
    )


def site_of(brand: BrandConfig) -> str:
    """The store's website as Google wants it: 'https://<host>'; empty when it has none."""
    host = clarity.web_address(brand)
    return f"https://{host}" if host else ""


def shape_stored(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The tab's view of the stored rows (newest first): the lab tests of the newest test day only
    (an older day's pages would look current), pages in the order they were tested (busiest
    first); and per device the visitor report read last (a 'no data' row is dated the day of the
    read, an answer Google's last day, so the day alone cannot tell which is newer) (pure)."""
    pages: dict[str, dict[str, Any]] = {}
    field: dict[str, Any] = {}
    by_read = sorted(
        (r for r in rows if r["source"] == FIELD),
        key=lambda r: str(r.get("read_at") or ""),
        reverse=True,
    )
    for r in by_read:
        field.setdefault(r["device"], {"day": r["day"], "status": r["status"], **r["metrics"]})
    lab = [r for r in rows if r["source"] == LAB]
    newest = max((r["day"] for r in lab), default=None)
    for r in lab:
        if r["day"] != newest:
            continue
        page = pages.setdefault(
            r["page_path"], {"path": r["page_path"], "rank": None, "devices": {}}
        )
        if r["device"] in page["devices"]:
            continue
        m = dict(r["metrics"] or {})
        rank = m.pop("rank", None)
        page["rank"] = rank if page["rank"] is None else page["rank"]
        page["devices"][r["device"]] = {
            "day": r["day"],
            "status": r["status"],
            "score": r["score"],
            "rating": score_rating(r["score"]),
            "metrics": m,
            "ratings": {
                k: site_health.rating(k, v) for k, v in m.items() if k in site_health.LIMITS
            },
            "fixes": r["fixes"] or [],
            "message": r["message"],
        }
    ordered = sorted(pages.values(), key=lambda p: (p["rank"] is None, p["rank"] or 0, p["path"]))
    return {
        "lab": {"tested_on": newest, "pages": ordered} if ordered else None,
        "field": field or None,
    }


# ----------------------------------------------------------------------------- the reads
def _row(owner: dict[str, str], site: str, source: str, day: date, **rest: Any) -> dict[str, Any]:
    """One stored row; every row carries the same keys (one upsert)."""
    return {
        **owner,
        "site": site,
        "source": source,
        "day": day.isoformat(),
        "page_path": "",
        "device": "mobile",
        "status": "ok",
        "score": None,
        "metrics": {},
        "fixes": [],
        "message": None,
        **rest,
    }


def lab_test(url: str, strategy: str, name: str, hooks: google.Hooks) -> dict[str, Any]:
    """One lab test as the stored row's status, score, metrics, fixes and message, plus `tools`:
    what slows taps on a phone page (tap_facts.lab_summary; None on desktop or without an
    answer). A time-out is 'did_not_finish'; another failure for this page, or an answer without a
    score (Lighthouse's runtimeError), 'failed' with Google's message (the next page is still
    tested); a refused key or the quota raises GoogleApiError, which stops the run."""
    try:
        answer = google.pagespeed_run(url, strategy, speed_key(), name, hooks)
    except google.GoogleApiError as e:
        if e.state in ("refused", "quota"):
            raise
        status = "did_not_finish" if e.state == "timeout" else "failed"
        log.warning("PageSpeed lab test of %s: %s", name, e.message)
        return _not_tested(status, e.message)
    got = lab_result(answer)
    error = got.pop("error")
    if got["score"] is None:
        message = f"Google gave no score for {name}: {error or 'no reason given'}."
        log.warning("PageSpeed lab test of %s: %s", name, message)
        return _not_tested("failed", message)
    tools = _tool_summary(answer, url, name) if strategy == "mobile" and tap_checks_on() else None
    return {**got, "status": "ok", "message": None, "tools": tools}


def _tool_summary(answer: dict[str, Any], url: str, name: str) -> dict[str, Any] | None:
    """CRO tap checks: what slows taps on this phone page (tap_facts.lab_summary). An answer it
    cannot read is logged and skipped, so it never stops the day's lab tests."""
    split = urlsplit(url)
    try:
        return tap_facts.lab_summary(answer, split.path or "/", split.hostname or "")
    except (ValueError, TypeError, KeyError, AttributeError) as e:
        log.warning("Tap checks: the lab answer for %s could not be summarised: %s", name, e)
        return None


def _not_tested(status: str, message: str) -> dict[str, Any]:
    """A lab test without results: its status and why."""
    return {
        "status": status,
        "score": None,
        "metrics": {},
        "fixes": [],
        "message": message,
        "tools": None,
    }


def read_lab(store: str, local_now: datetime, conn: behaviour.Connections) -> dict[str, Any]:
    """Test the homepage and the busiest landing pages on mobile and desktop, one at a time, each
    saved as it comes (`conn.db` set, the key set). Raises GoogleApiError (refused, quota),
    SupabaseError or shopify.AnalyticsError; tests saved before stay saved."""
    c = conn.db or cro_client()
    brand = config.brands[STORE_BRAND[store]]
    site = site_of(brand)
    owner = behaviour.owner_ids(store, c)
    today = local_now.date()
    paths = pages_to_test(run(store, top_pages_query(today)), cro_config().lab_pages)
    hooks = google.Hooks(conn.google_transport, conn.sleep)
    out: dict[str, Any] = {
        "state": "ok",
        "pages": len(paths),
        "ok": 0,
        "did_not_finish": 0,
        "failed": 0,
    }
    phone_tools: list[dict[str, Any]] = []  # CRO tap checks: what slows taps, per phone page
    for rank, path in enumerate(paths):
        for device in DEVICES:
            got = lab_test(f"{site}{path}", device, f"{brand.id} {path} ({device})", hooks)
            tools = got.pop("tools")
            if tools:
                phone_tools.append(tools)
            metrics = {"rank": rank, **got.pop("metrics")}
            c.upsert(
                TABLE,
                [
                    _row(
                        owner,
                        site,
                        LAB,
                        today,
                        page_path=path,
                        device=device,
                        metrics=metrics,
                        **got,
                    )
                ],
                CONFLICT,
            )
            out[got["status"]] += 1
    if tap_checks_on():
        tap_facts.save_lab(owner, today, phone_tools, c)
    remove_old_rows(owner["store_id"], today, c)
    return out


def read_field(store: str, local_now: datetime, conn: behaviour.Connections) -> dict[str, Any]:
    """Google's visitor report for the store's website on phones and desktops, saved under the last
    day it covers (`conn.db` set, the key set). Raises GoogleApiError or SupabaseError."""
    c = conn.db or cro_client()
    brand = config.brands[STORE_BRAND[store]]
    site = site_of(brand)
    owner = behaviour.owner_ids(store, c)
    hooks = google.Hooks(conn.google_transport, conn.sleep)
    rows = []
    for device, form in DEVICES.items():
        got = field_result(
            google.crux_record(site, form, speed_key(), f"{brand.id} ({device})", hooks)
        )
        last = (got["period"] or {}).get("to")
        day = date.fromisoformat(last) if last else local_now.date()
        metrics = {"period": got["period"], **got["metrics"]}
        rows.append(
            _row(owner, site, FIELD, day, device=device, status=got["status"], metrics=metrics)
        )
    c.upsert(TABLE, rows, CONFLICT)
    remove_old_rows(owner["store_id"], local_now.date(), c)
    return {"state": "ok", "devices": {r["device"]: r["status"] for r in rows}}


def remove_old_rows(store_id: str, today: date, c: SupabaseClient) -> None:
    """Delete the store's rows older than behaviour.KEEP_DAYS days (both sources)."""
    c.delete_returning(
        TABLE,
        [
            ("store_id", f"eq.{store_id}"),
            ("day", f"lt.{(today - timedelta(days=behaviour.KEEP_DAYS)).isoformat()}"),
            ("select", "day"),
        ],
    )


def _set_up(b: BrandConfig) -> bool:
    return bool(speed_key()) and bool(clarity.web_address(b))


# Kept in memory: after a restart a read runs again, which overwrites the same rows.
LAB_TESTS = behaviour.DailyRead(
    "PageSpeed lab tests", {}, lambda: cro_config().lab_test_read, _set_up, read_lab
)
VISITOR_REPORT = behaviour.DailyRead(
    "Chrome UX Report", {}, lambda: cro_config().crux_read, _set_up, read_field
)


def read_field_if_due(
    store: str, local_now: datetime, conn: behaviour.Connections | None = None
) -> dict[str, Any]:
    """The store's visitor report once per store's local day (two small calls: run in the CRO
    round). Never raises."""
    return VISITOR_REPORT.run(store, local_now, conn)


def read_lab_if_due(
    store: str, local_now: datetime, conn: behaviour.Connections | None = None
) -> dict[str, Any]:
    """The store's lab tests once per store's local day (long: run in their own thread). Never
    raises."""
    return LAB_TESTS.run(store, local_now, conn)


def notes(view: dict[str, Any], lab_on: bool, field_on: bool, has_key: bool) -> dict[str, str]:
    """Why the tab shows no lab tests ('lab') or no visitor report ('field'), for its Updates
    drawer; nothing for one that is shown (pure)."""
    out: dict[str, str] = {}
    for part, on, name, switch in (
        ("lab", lab_on, "Google's lab tests", "CRO_LAB_TEST_READ"),
        ("field", field_on, "Google's visitor report", "CRO_CRUX_READ"),
    ):
        if view.get(part):
            continue
        if not on:
            out[part] = f"{name} are switched off ({switch} in .env)."
        elif not has_key:
            out[part] = f"{name} need GOOGLE_SPEED_API_KEY in .env."
        else:
            out[part] = (
                f"{name}: nothing stored from the last {STORED_DAYS} days yet. They are read once "
                "a day; the reason for a failed read is in the server log."
            )
    return out


def for_tab(store: str, today: date) -> dict[str, Any]:
    """The Site health tab's stored lab tests and visitor report, with `speed_notes` saying why one
    is missing: 'lab' or 'field' for one part (switched off, no key, nothing stored), 'google' for
    both (old database, failed read). Never raises."""
    cfg = cro_config()
    empty: dict[str, Any] = {"lab": None, "field": None}
    try:
        c = cro_client()
        if not is_new_db(c):
            why = "Google's lab tests and visitor report need the new database."
            return {"speed": empty, "speed_notes": {"google": why}}
        view = stored(store, today, c)
    except SupabaseError as e:
        log.warning("CRO Site health: stored speed rows for %s not read: %s", store, e.message)
        why = (
            "run new-database-sql/cro_page_speed.sql in Supabase"
            if e.state == "schema_missing"
            else e.message[:200]
        )
        return {
            "speed": empty,
            "speed_notes": {
                "google": f"Google's lab tests and visitor report could not be read: {why}."
            },
        }
    return {
        "speed": view,
        "speed_notes": notes(view, cfg.lab_test_read, cfg.crux_read, bool(speed_key())),
    }


def stored(store: str, today: date, c: SupabaseClient | None = None) -> dict[str, Any]:
    """The Site health tab's lab tests and visitor report from the last STORED_DAYS days, in one
    database read. Raises SupabaseError."""
    c = c or cro_client()
    rows = c.select(
        TABLE,
        [
            ("select", "source,day,page_path,device,status,score,metrics,fixes,message,read_at"),
            ("store_id", f"eq.{data.store_row(store, c)['id']}"),
            ("day", f"gte.{(today - timedelta(days=STORED_DAYS)).isoformat()}"),
            ("order", "day.desc"),
        ],
        limit=1000,
    ).rows
    return shape_stored(rows)

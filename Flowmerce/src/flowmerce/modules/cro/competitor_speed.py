"""Speed comparison for CRO > Competitors (owner, 10 Dec 2026; docs/plans/competitors.md): once a
week, Google's Chrome UX Report (CrUX) History API for our two stores and every competitor ticked
"compare speed".

* What: per website (origin) and device (phone, desktop), the 75th percentile of LCP, INP and CLS of
  real Chrome visits, one 28-day window per week (Google returns about 25 weeks per call). Rows in
  flowmerce.competitor_speed_weekly, upserted on (origin, device, period_end): reading twice keeps
  one copy, and the first read fills about six months of history at once.
* When: Google adds a week on Mondays around 04:00 UTC. A website and device is asked again once
  its last check is older than the newest Monday UPDATE_HOUR (UTC). Checks are stored
  (flowmerce.competitor_speed_check), so a restart asks Google nothing again.
* Fair: our stores are measured exactly like competitors. Site health's Shopify figures count every
  browser and CrUX only Chrome, so the two pages can differ for our stores.
* Cost: free. Two calls a website a week; MAX_CALLS_PER_ROUND keeps a round far under Google's 150
  calls a minute. Memory: a few hundred small rows.

Error strategy: nothing here fails loudly. Switched off, no key or the old database is quiet
("off", "not_configured", "old_database"). A website Google has no figures for is stored as
'no_data' and the page says so. A refused key or Google's quota stops the round (refused: until the
next UTC day, quota and database failures: an hour), with a warning in the log; any other failure
for one website is stored as 'error' with its message and the round goes on. `read_if_due` never
raises. The page's reader (`speed_view`) raises SupabaseError for the route to explain.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Final

from ..seo.config import config
from ..seo.integrations import google
from ..shipping.supabase import SupabaseClient, SupabaseError
from . import competitors, data
from .config import competitors_on, cro_client, is_new_db, speed_key
from .site_health import rating

log = logging.getLogger(__name__)

WEEKS: Final = "competitor_speed_weekly"
CHECKS: Final = "competitor_speed_check"
DEVICES: Final[dict[str, str]] = {"phone": "PHONE", "desktop": "DESKTOP"}  # ours -> CrUX's
# ours -> CrUX's metric name
METRICS: Final[dict[str, str]] = {
    "lcp": "largest_contentful_paint",
    "inp": "interaction_to_next_paint",
    "cls": "cumulative_layout_shift",
}
COLUMNS: Final[dict[str, str]] = {"lcp": "lcp_p75_ms", "inp": "inp_p75_ms", "cls": "cls_p75"}
UPDATE_HOUR: Final = 5  # UTC, an hour after Google's Monday update
MAX_CALLS_PER_ROUND: Final = 60
SHOWN_WEEKS: Final = 26  # the trend on the page: about six months
NEWEST_WEEKS: Final = 3  # the newest weekly figure is at most this old (Google updates weekly)
KEEP_DAYS: Final = 400  # older weekly rows are removed by the read
STOP_STATES: Final = ("refused", "quota")
RETRY_AFTER: Final = timedelta(hours=1)

Together = Callable[..., list[Any]]  # runs independent reads, results in order


def one_by_one(*calls: Callable[[], Any]) -> list[Any]:
    """Run the reads one after another (the default; a page passes its own runner)."""
    return [call() for call in calls]


_GOOGLE: Final = google.Hooks()  # the real network; tests pass their own
_wait: dict[str, datetime] = {}  # "until" -> when the next round may ask Google again


# ------------------------------------------------------------------------------------- the read
def read_if_due(
    now: datetime, c: SupabaseClient | None = None, hooks: google.Hooks = _GOOGLE
) -> dict[str, Any]:
    """Ask CrUX for every website and device whose figures are older than Google's latest weekly
    update. `now` is timezone-aware. Never raises; returns {"state": ...} for the CRO round."""
    if not competitors_on():
        return {"state": "off"}
    key = speed_key()
    if not key:
        return {"state": "not_configured"}
    c = c or cro_client()
    if not is_new_db(c):
        return {"state": "old_database"}
    until = _wait.get("until")
    if until is not None and now < until:
        return {"state": "waiting", "until": until.isoformat()}
    _wait.pop("until", None)
    try:
        return _read_round(now, key, c, hooks)
    except SupabaseError as e:
        return _failed(now + RETRY_AFTER, f"Database: {e.message}")
    except Exception as e:  # noqa: BLE001 - the CRO round must go on
        log.exception("Competitor speed read crashed")
        return _failed(now + RETRY_AFTER, str(e))


def _read_round(now: datetime, key: str, c: SupabaseClient, hooks: google.Hooks) -> dict[str, Any]:
    """One round: the due websites and devices, each asked once and saved before the next."""
    origins = website_origins(c)
    due = due_targets(origins, _checks(origins, c), now)[:MAX_CALLS_PER_ROUND]
    counts = {"asked": 0, "saved_weeks": 0, "no_data": 0, "errors": 0}
    for origin, device in due:
        status, rows, message = _ask(key, origin, device, hooks)
        if status in STOP_STATES:
            return _stopped(status, message, now, counts)
        c.upsert(WEEKS, rows, "origin,device,period_end")
        c.upsert(CHECKS, [_check(origin, device, status, message, now)], "origin,device")
        counts["asked"] += 1
        counts["saved_weeks"] += len(rows)
        counts["no_data"] += status == "no_data"
        counts["errors"] += status == "error"
    if due:  # old weeks are cleared once a week, with the new ones, not on every CRO round
        _remove_old(now, c)
    return {"state": "ok" if due else "not_due", **counts}


def _ask(
    key: str, origin: str, device: str, hooks: google.Hooks
) -> tuple[str, list[dict[str, Any]], str]:
    """One website and device: ('ok', weekly rows, ''), ('no_data' | 'error', [], why), or a stop
    state ('refused' | 'quota') with Google's message."""
    try:
        answer = google.crux_history(key, origin, DEVICES[device], hooks)
    except google.GoogleApiError as e:
        if e.state in STOP_STATES:
            return e.state, [], e.message
        if e.state == "not_found":
            return "no_data", [], "Google publishes no figures: too few Chrome visits."
        return "error", [], e.message[:300]
    return "ok", weekly_rows(origin, device, answer), ""


def _stopped(state: str, message: str, now: datetime, counts: dict[str, int]) -> dict[str, Any]:
    """A refused key waits for the next UTC day; the quota an hour."""
    tomorrow = datetime.combine(now.astimezone(UTC).date() + timedelta(days=1), time(0), UTC)
    return {**_failed(tomorrow if state == "refused" else now + RETRY_AFTER, message), **counts}


def _failed(until: datetime, message: str) -> dict[str, Any]:
    _wait["until"] = until
    log.warning("Competitor speed read stopped until %s: %s", until.isoformat(), message)
    return {"state": "failed", "error": message[:300], "until": until.isoformat()}


def _check(origin: str, device: str, status: str, message: str, now: datetime) -> dict[str, Any]:
    return {
        "origin": origin,
        "device": device,
        "checked_at": now.astimezone(UTC).isoformat(),
        "status": status,
        "message": message[:300],
    }


def _remove_old(now: datetime, c: SupabaseClient) -> None:
    cut = (now.astimezone(UTC).date() - timedelta(days=KEEP_DAYS)).isoformat()
    c.delete_returning(WEEKS, [("period_end", f"lt.{cut}"), ("select", "origin")])


# ------------------------------------------------------------------------------------- rules
def latest_update(now: datetime) -> datetime:
    """Google's newest weekly CrUX update as Flowmerce counts it: the last Monday UPDATE_HOUR UTC
    at or before `now`."""
    utc = now.astimezone(UTC)
    monday = utc.date() - timedelta(days=utc.weekday())
    at = datetime.combine(monday, time(UPDATE_HOUR), UTC)
    return at if at <= utc else at - timedelta(days=7)


def is_due(checked_at: datetime | None, now: datetime) -> bool:
    """A website and device is asked again once its last check is older than Google's update."""
    return checked_at is None or checked_at < latest_update(now)


def due_targets(
    origins: list[str], checks: dict[tuple[str, str], dict[str, Any]], now: datetime
) -> list[tuple[str, str]]:
    """(origin, device) pairs to ask now, never asked first."""
    out = [
        (o, d)
        for o in origins
        for d in DEVICES
        if is_due(_when(checks.get((o, d), {}).get("checked_at")), now)
    ]
    return sorted(out, key=lambda t: (t in checks, t))


def weekly_rows(origin: str, device: str, answer: dict[str, Any]) -> list[dict[str, Any]]:
    """CrUX's history answer as weekly rows; weeks without any figure are left out (pure)."""
    record = answer.get("record") or {}
    periods = record.get("collectionPeriods") or []
    metrics = record.get("metrics") or {}
    series = {
        m: ((metrics.get(name) or {}).get("percentilesTimeseries") or {}).get("p75s") or []
        for m, name in METRICS.items()
    }
    rows = []
    for i, period in enumerate(periods):
        values = {COLUMNS[m]: _p75(m, s[i] if i < len(s) else None) for m, s in series.items()}
        if all(v is None for v in values.values()):
            continue
        rows.append(
            {
                "origin": origin,
                "device": device,
                "period_start": _day(period.get("firstDate")).isoformat(),
                "period_end": _day(period.get("lastDate")).isoformat(),
                **values,
            }
        )
    return rows


def _p75(metric: str, raw: Any) -> float | int | None:
    """CrUX gives LCP and INP as whole milliseconds and CLS as text ("0.05"); missing is None."""
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except TypeError, ValueError:
        return None
    return round(value, 3) if metric == "cls" else int(round(value))


def _day(raw: Any) -> date:
    d = raw or {}
    return date(int(d["year"]), int(d["month"]), int(d["day"]))


def _when(raw: Any) -> datetime | None:
    return datetime.fromisoformat(str(raw)) if raw else None


# ------------------------------------------------------------------------------------- websites
def our_sites(brand: str) -> list[dict[str, Any]]:
    """Our store(s) for `brand` ('ridhi', 'cpc' or 'all'), each with its website."""
    ids = list(config.brands) if brand == "all" else [brand]
    out = []
    for bid in ids:
        b = config.brands.get(bid)
        if b is None:
            continue
        origin = competitors.origin_of(b.storefront_domain or "", b.name)
        out.append({"key": bid, "name": b.name, "website": origin, "ours": True})
    return out


def website_origins(c: SupabaseClient) -> list[str]:
    """Every website the weekly read asks for: ours, then the competitors ticked "compare speed"."""
    rows = competitors.compared_on_speed(competitors.competitor_list(c))
    sites = [s["website"] for s in our_sites("all")] + [r.get("website") for r in rows]
    return list(dict.fromkeys(o for o in sites if o))


def _checks(origins: list[str], c: SupabaseClient) -> dict[tuple[str, str], dict[str, Any]]:
    if not origins:
        return {}
    rows = c.select(CHECKS, [("select", "*"), ("origin", _in(origins))], limit=1000).rows
    return {(r["origin"], r["device"]): r for r in rows}


def _in(values: list[str]) -> str:
    """A PostgREST in.() filter; web addresses carry ':' and '/', so each is quoted."""
    return "in.(" + ",".join(f'"{v}"' for v in values) + ")"


# ------------------------------------------------------------------------------------- the page
def speed_view(brand: str, now: datetime, c: SupabaseClient | None = None) -> dict[str, Any]:
    """CRO > Competitors in one answer: our store(s) and the competitors compared on speed for
    `brand` ('ridhi', 'cpc' or 'all'), each with its latest week per device, its phone LCP trend
    and why a figure is missing. Raises SupabaseError."""
    c = c or cro_client()
    listed = [r for r in competitors.competitor_list(c) if r.get("active")]
    compared = competitors.compared_on_speed(competitors.for_brand(listed, brand))
    sites = our_sites(brand) + [
        {
            "key": r["id"],
            "name": r["name"],
            "website": r.get("website"),
            "ours": False,
            "kind": r.get("kind"),
            "competes_with": r.get("competes_with"),
        }
        for r in compared
    ]
    origins = [s["website"] for s in sites if s["website"]]
    weeks = _weeks(origins, now, c)
    checks = _checks(origins, c)
    return {
        "brand": brand,
        "sites": [_site_view(s, weeks, checks) for s in sites],
        "listed": len(listed),
        "key_set": bool(speed_key()),
        "last_checked": max((str(r["checked_at"]) for r in checks.values()), default=None),
    }


def newest_figures(
    brand: str,
    now: datetime,
    c: SupabaseClient | None = None,
    together: Together = one_by_one,
) -> list[dict[str, Any]]:
    """Each competitor compared on speed for `brand`, in list order: its name, the last day its
    newest week covers (`to`) and, for "phone" and "desktop", LCP, INP and CLS (75th percentile),
    None where Google has none. One without a website is left out; a week older than NEWEST_WEEKS
    is not used. For Site health (the benchmark card and the tap checks): two small reads, the list
    and the last weeks of every website, so neither waits for the other. Raises SupabaseError."""
    c = c or cro_client()
    since = (now.astimezone(UTC).date() - timedelta(weeks=NEWEST_WEEKS)).isoformat()
    params = [
        ("select", "origin,device,period_end,lcp_p75_ms,inp_p75_ms,cls_p75"),
        ("period_end", f"gte.{since}"),
        ("order", "period_end.desc"),  # newest first: a cut read drops only the oldest weeks
    ]
    listed, weeks = together(
        lambda: competitors.competitor_list(c),
        lambda: c.select(WEEKS, params, limit=1000).rows,
    )
    newest: dict[tuple[str, str], dict[str, Any]] = {}
    for r in weeks:
        newest.setdefault((r["origin"], r["device"]), r)
    out = []
    for r in competitors.compared_on_speed(competitors.for_brand(listed, brand)):
        if not r.get("website"):
            continue
        rows = {d: newest.get((r["website"], d)) or {} for d in DEVICES}
        ends = [row["period_end"] for row in rows.values() if row]
        out.append(
            {
                "name": r["name"],
                "to": max(ends, default=None),
                **{
                    d: {m: _number(row.get(col)) for m, col in COLUMNS.items()}
                    for d, row in rows.items()
                },
            }
        )
    return out


def kept_figures(
    brand: str, now: datetime, together: Together = one_by_one
) -> list[dict[str, Any]]:
    """`newest_figures`, read once for everything on a page that needs it and kept a few minutes
    (data.recent), so a change to the competitor list shows soon. Raises SupabaseError."""
    return data.recent(
        ("speed_rivals", brand), lambda: newest_figures(brand, now, together=together)
    )


def _number(raw: Any) -> float | None:
    """A stored figure as a number (CLS comes as text); None when Google has none."""
    return None if raw is None else float(raw)


def _weeks(
    origins: list[str], now: datetime, c: SupabaseClient
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    if not origins:
        return {}
    since = (now.astimezone(UTC).date() - timedelta(weeks=SHOWN_WEEKS)).isoformat()
    params = [
        ("select", "origin,device,period_start,period_end,lcp_p75_ms,inp_p75_ms,cls_p75"),
        ("origin", _in(origins)),
        ("period_end", f"gte.{since}"),
        ("order", "period_end.asc"),
    ]
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in c.select(WEEKS, params, limit=5000).rows:
        out.setdefault((r["origin"], r["device"]), []).append(r)
    return out


def _site_view(
    site: dict[str, Any],
    weeks: dict[tuple[str, str], list[dict[str, Any]]],
    checks: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    origin = site["website"]
    devices = {
        d: _device_view(weeks.get((origin, d), []), checks.get((origin, d))) for d in DEVICES
    }
    trend = [
        {"period_end": w["period_end"], "lcp_ms": w["lcp_p75_ms"]}
        for w in weeks.get((origin, "phone"), [])
        if w.get("lcp_p75_ms") is not None
    ]
    return {**site, "status": site_status(origin, devices), "devices": devices, "trend": trend}


def _device_view(rows: list[dict[str, Any]], check: dict[str, Any] | None) -> dict[str, Any]:
    latest = rows[-1] if rows else None
    out: dict[str, Any] = {
        "status": (check or {}).get("status") or "not_read_yet",
        "message": (check or {}).get("message") or "",
        "period_end": latest["period_end"] if latest else None,
    }
    for m, col in COLUMNS.items():
        value = float(latest[col]) if latest and latest.get(col) is not None else None
        out[m] = {"p75": value, "rating": rating(m, value)}
    return out


def site_status(origin: str | None, devices: dict[str, dict[str, Any]]) -> str:
    """Why a row has figures or not: 'no_website', 'ok' (some figures), or the phone check's state
    ('not_read_yet', 'no_data', 'error')."""
    if not origin:
        return "no_website"
    if any(v.get("period_end") for v in devices.values()):
        return "ok"
    return str(devices["phone"]["status"])

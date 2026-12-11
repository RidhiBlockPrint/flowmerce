"""Microsoft Clarity Data Export: the only place Flowmerce calls Clarity (owner, 7 Dec 2026;
phase 1 of docs/plans/cro-drop-points.md). Read-only.

Facts from Microsoft's documentation (learn.microsoft.com/en-us/clarity/setup-and-installation/
clarity-data-export-api, checked 2026-12-07): GET `project-live-insights` with the project's
Bearer token; at most 10 requests a day per project; `numOfDays` 1-3 counted back from the moment
of the call (we always ask for 1); up to 3 dimensions; at most 1,000 rows and no paging. The answer
is a list of {"metricName": ..., "information": [{...figures..., <dimension name>: <value>}]}.
Only the "Traffic" fields are documented (`totalSessionCount`, ...); the others were seen in the
first real read (7 Dec 2026). `rows()` merges each page's URL variants into one row by named rules.

Error strategy: a refused token (401/403) or Clarity's daily limit (429) fails at once with a
`ClarityError` whose `state` the caller logs and reports; a network failure or a 5xx is asked
again after a growing pause, but never more often than `calls_left`, because every attempt may
count against Clarity's 10 a day. The token never appears in a message.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from ..seo.config import BrandConfig, config
from .landing import norm_path

INSIGHTS_URL = "https://www.clarity.ms/export-data/api/v1/project-live-insights"
CLARITY_DAILY_LIMIT = 10  # Clarity's own limit per project per day
MAX_ROWS = 1000  # Clarity returns at most this many rows per metric and cannot page
RETRY_PAUSES = (5.0, 20.0)  # seconds before the 2nd and 3rd attempt (network failure or 5xx only)
TIMEOUT_SECONDS = 60.0
# Pages (all their URL variants together) with fewer Clarity sessions in the 24 hours are not kept.
MIN_PAGE_SESSIONS = 5
MAX_URL_LENGTH = (
    2000  # the table's limit (new-database-sql/cro_behaviour_daily.sql); longer: skipped
)
ALL = "all"  # the device or channel of a row that was not split by it
UNKNOWN = "unknown"  # split by it, but Clarity left the value empty (never mixed up with ALL)
BRAND_PREFIX = {"ridhi": "RIDHI", "cpc": "CPC"}  # the same .env prefixes as <BRAND>_GA4_PROPERTY_ID
# Dimension keys in an answer row (any case), kept out of the metric figures.
DIMENSION_KEYS = {"url", "device", "channel"}

# How each figure is merged when the URL variants of one page (ad tags, ?variant=) become one row
# (owner, 7 Dec 2026). Field names as in the first real read of 7 Dec 2026.
SUMMED = frozenset(
    {
        "sessionsCount",  # click metrics: sessions on the URL
        "pagesViews",
        "subTotal",  # click metrics: how many times it happened
        "totalSessionCount",  # Traffic (bots not included)
        "totalBotSessionCount",
        "distinctUserCount",  # a person who saw two variants counts twice: a slight overcount
    }
)
# Shares of the row's own sessionsCount: weighted by it, so the result is the page's true share.
SHARE_OF_SESSIONS = frozenset({"sessionsWithMetricPercentage", "sessionsWithoutMetricPercentage"})
# Averages per visit: weighted by the variant's visits (`_visits`). Whether Clarity's totalTime and
# activeTime are averages per session or totals is not documented (to confirm against the Clarity
# dashboard); they are treated as averages.
VISIT_AVERAGES = frozenset(
    {"averageScrollDepth", "pagesPerSessionPercentage", "totalTime", "activeTime"}
)
MERGE_NOTE = "Flowmerce"  # metrics key for Flowmerce's own note: how many URL variants were merged


class ClarityError(Exception):
    """A Clarity request that failed. `state`: token_refused, daily_limit, server_error,
    connection_failed or error."""

    def __init__(self, state: str, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.state = state
        self.message = message
        self.status = status


@dataclass(frozen=True)
class ClarityProject:
    """One store's Clarity project: its brand, the Data Export token, the store's own hosts and its
    web address (`home`), which each page's stored URL is built on."""

    brand: str
    token: str
    hosts: frozenset[str] = frozenset()
    home: str = ""


@dataclass(frozen=True)
class Insights:
    """One read: what Clarity answered, the attempts it took, whether a metric hit the row limit."""

    body: list[dict[str, Any]]
    attempts: int
    cut_off: bool


def project_for(brand: str) -> ClarityProject | None:
    """The brand's Clarity project from <BRAND>_CLARITY_TOKEN, or None when no token is set. Its
    hosts are the store's web address (with and without www) and its own myshopify address; its
    `home` is the web address, or the myshopify address when the store has none."""
    prefix = BRAND_PREFIX.get(brand)
    token = (os.environ.get(f"{prefix}_CLARITY_TOKEN") or "").strip() if prefix else ""
    if not token:
        return None
    b = config.brands[brand]
    return ClarityProject(brand, token, store_hosts(b), web_address(b))


def store_hosts(b: BrandConfig) -> frozenset[str]:
    """The store's own hosts: its web address with and without www, and its myshopify address
    (Clarity and Search Console pages on any other host are not the store's)."""
    web = (b.storefront_domain or "").lower()
    shop = (b.shop_domain or "").lower()
    return frozenset(d for d in (web, f"www.{web}" if web else "", shop) if d)


def web_address(b: BrandConfig) -> str:
    """The host each stored page is built on (`https://<host><path>`), for Clarity and GA4 alike:
    the store's web address, or its myshopify address when it has none."""
    return (b.storefront_domain or b.shop_domain or "").lower()


def read_insights(
    project: ClarityProject,
    dimensions: tuple[str, ...],
    *,
    calls_left: int,
    on_call: Callable[[str], None],
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> Insights:
    """The last 24 hours of `project`, split by `dimensions` (URL first). Makes at most `calls_left`
    attempts and reports each one's outcome to `on_call` (ok, or the failure state) so the caller
    can
    count them. Raises ClarityError when no attempt succeeded."""
    if calls_left < 1:
        raise ClarityError(
            "daily_limit", "No Clarity calls left for the last 24 hours (Flowmerce's cap)."
        )
    params = {"numOfDays": "1"} | {f"dimension{i + 1}": d for i, d in enumerate(dimensions)}
    last = ClarityError("error", "Clarity was not asked.")
    with httpx.Client(
        timeout=httpx.Timeout(TIMEOUT_SECONDS, connect=15.0), transport=transport
    ) as http:
        for attempt in range(1, min(calls_left, len(RETRY_PAUSES) + 1) + 1):
            if attempt > 1:
                sleep(RETRY_PAUSES[attempt - 2])
            try:
                body = _ask(http, project, params)
            except ClarityError as e:
                on_call(e.state)
                if e.state not in ("server_error", "connection_failed"):
                    raise
                last = e
                continue
            on_call("ok")
            return Insights(body, attempt, is_cut_off(body))
    raise last


def _ask(
    http: httpx.Client, project: ClarityProject, params: dict[str, str]
) -> list[dict[str, Any]]:
    """One GET; the answer as a list of metric blocks, or a ClarityError naming the brand."""
    headers = {"Authorization": f"Bearer {project.token}", "Content-Type": "application/json"}
    try:
        r = http.get(INSIGHTS_URL, params=params, headers=headers)
    except httpx.HTTPError as e:
        raise ClarityError(
            "connection_failed",
            f"Could not reach Clarity for {project.brand} ({type(e).__name__}).",
        ) from None
    if r.status_code in (401, 403):
        raise ClarityError(
            "token_refused",
            f"Clarity refused the {project.brand} token (HTTP {r.status_code}). Make a new one in "
            f"Clarity > Settings > Data Export and put it in "
            f"{BRAND_PREFIX[project.brand]}_CLARITY_TOKEN.",
            r.status_code,
        )
    if r.status_code == 429:
        raise ClarityError(
            "daily_limit", f"Clarity's daily limit for {project.brand} is used up (HTTP 429).", 429
        )
    if r.status_code >= 500:
        raise ClarityError(
            "server_error",
            f"Clarity failed for {project.brand} (HTTP {r.status_code}).",
            r.status_code,
        )
    if r.status_code >= 400:
        raise ClarityError(
            "error",
            f"Clarity refused the request for {project.brand} (HTTP {r.status_code}).",
            r.status_code,
        )
    try:
        body = r.json()
    except ValueError:
        raise ClarityError("error", f"Clarity answered {project.brand} without JSON.") from None
    if not isinstance(body, list):
        raise ClarityError("error", f"Clarity answered {project.brand} with an unexpected shape.")
    return body


def is_cut_off(body: list[dict[str, Any]]) -> bool:
    """Whether any metric came back with the full 1,000 rows: then rows were probably left out."""
    return any(len(block.get("information") or []) >= MAX_ROWS for block in body)


def rows(
    body: list[dict[str, Any]], project: ClarityProject, min_sessions: int = MIN_PAGE_SESSIONS
) -> list[dict[str, Any]]:
    """Clarity's metric blocks as one row per page (and device or channel, when asked):
    {page_url, page_path, device, channel, metrics: {metricName: {figure: value}}}.

    A page's URL variants (ad tags, ?variant=, www or not) are merged into one row by the rules in
    SUMMED, SHARE_OF_SESSIONS and VISIT_AVERAGES; `page_url` is the page on the store's own web
    address, and metrics[MERGE_NOTE] says how many variants were merged. Figures with no merge rule
    are left out (`unknown_fields` names them). Left out (`left_out` counts them): rows without a
    URL, URLs longer than MAX_URL_LENGTH, and URLs on another host than the store's own (for example
    Shopify theme previews, which are the team, not shoppers). Also left out: pages with fewer than
    `min_sessions` Traffic sessions. A page without a Traffic figure is kept."""
    pages: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for v in _url_rows(body, project.hosts):
        pages.setdefault((v["page_path"], v["device"], v["channel"]), []).append(v)
    merged = [_page_row(project.home, variants) for variants in pages.values()]
    return [r for r in merged if (s := _sessions(r)) is None or s >= min_sessions]


def unknown_fields(body: list[dict[str, Any]]) -> list[str]:
    """Figure names in the answer that have no merge rule (Clarity added a field): left out of the
    stored rows until a rule is written for them."""
    known = SUMMED | SHARE_OF_SESSIONS | VISIT_AVERAGES
    names = {
        k
        for block in body
        for info in block.get("information") or []
        for k in info
        if k.lower() not in DIMENSION_KEYS and k not in known
    }
    return sorted(names)


def left_out(body: list[dict[str, Any]], hosts: frozenset[str]) -> dict[str, int]:
    """How many distinct URLs `rows` leaves out, and why: too long, or not on the store's hosts."""
    urls = {_url(info) for block in body for info in block.get("information") or []}
    urls.discard("")
    return {
        "long_urls": sum(1 for u in urls if len(u) > MAX_URL_LENGTH),
        "other_hosts": sum(1 for u in urls if len(u) <= MAX_URL_LENGTH and not on_store(u, hosts)),
    }


def _page_row(home: str, variants: list[dict[str, Any]]) -> dict[str, Any]:
    """One page's URL variants (same path, device and channel) merged into one row."""
    first = variants[0]
    names = sorted({name for v in variants for name in v["metrics"]})
    metrics = {
        name: _merge_figures(
            [(v["metrics"][name], _visits(v)) for v in variants if name in v["metrics"]]
        )
        for name in names
    }
    metrics[MERGE_NOTE] = {"urlVariants": len(variants)}
    path = first["page_path"]
    return {
        "page_url": f"https://{home}{path}" if home else path,
        "page_path": path,
        "device": first["device"],
        "channel": first["channel"],
        "metrics": metrics,
    }


def _merge_figures(pairs: list[tuple[dict[str, Any], float]]) -> dict[str, float | None]:
    """One metric's figures from several URL variants, each paired with that variant's visits. A
    figure with a rule but no usable value in any variant is kept as None (null), never as 0."""
    fields = {f for figures, _ in pairs for f in figures}
    out: dict[str, float | None] = {}
    for f in fields & SUMMED:
        out[f] = _sum([_num(figures.get(f)) for figures, _ in pairs])
    for f in fields & SHARE_OF_SESSIONS:
        out[f] = _weighted(
            [
                (_num(figures.get(f)), _num(figures.get("sessionsCount")) or 0.0)
                for figures, _ in pairs
            ]
        )
    for f in fields & VISIT_AVERAGES:
        out[f] = _weighted([(_num(figures.get(f)), visits) for figures, visits in pairs])
    return dict(sorted(out.items()))


def _visits(variant: dict[str, Any]) -> float:
    """A URL variant's visits, the weight for its averages: its Traffic sessions; failing that the
    sessions a click metric saw on it; failing that 1 (equal weight)."""
    traffic = _sessions(variant)
    if traffic is not None:
        return traffic  # 0 visits: the variant's averages don't count
    seen = [_num(m.get("sessionsCount")) or 0.0 for m in variant["metrics"].values()]
    return max([s for s in seen if s > 0], default=1.0)


def _weighted(pairs: list[tuple[float | None, float]]) -> float | None:
    """The weighted average of (value, weight) pairs, rounded to 2 decimals; None without data."""
    usable = [(v, w) for v, w in pairs if v is not None and w > 0]
    total = sum(w for _, w in usable)
    if not total:
        return None
    return round(sum(v * w for v, w in usable) / total, 2)


def _sum(values: list[float | None]) -> float | None:
    """Counts added up, as Clarity sends them (a whole number when it is one); None when no variant
    has a number."""
    numbers = [v for v in values if v is not None]
    if not numbers:
        return None
    total = sum(numbers)
    return int(total) if total.is_integer() else round(total, 2)


def _num(raw: Any) -> float | None:
    """A figure as a number (strings are accepted); None when it isn't one."""
    try:
        return float(raw) if raw is not None else None
    except TypeError, ValueError:
        return None


def _url_rows(body: list[dict[str, Any]], hosts: frozenset[str]) -> list[dict[str, Any]]:
    """One row per (URL, device, channel) with each metric's figures, before a page's URL
    variants are joined."""
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    for block in body:
        name = str(block.get("metricName") or "").strip()
        for info in block.get("information") or []:
            url = _url(info)
            if not name or not url or len(url) > MAX_URL_LENGTH or not on_store(url, hosts):
                continue
            key = (url, _split_value(info, "Device"), _split_value(info, "Channel"))
            row = merged.setdefault(
                key,
                {
                    "page_url": url,
                    "page_path": norm_path(url),
                    "device": key[1],
                    "channel": key[2],
                    "metrics": {},
                },
            )
            row["metrics"][name] = {
                k: v for k, v in info.items() if k.lower() not in DIMENSION_KEYS
            }
    return list(merged.values())


def _field(info: dict[str, Any], dimension: str) -> tuple[bool, Any]:
    """(present, value) of a dimension in a row, whatever its case: Clarity is asked for "URL" but
    answers "Url" (seen in the first real read, 7 Dec 2026)."""
    for k, v in info.items():
        if k.lower() == dimension.lower():
            return True, v
    return False, None


def _url(info: dict[str, Any]) -> str:
    return str(_field(info, "URL")[1] or "").strip()


def on_store(url: str, hosts: frozenset[str]) -> bool:
    """Whether the URL is on one of the store's own hosts (a bare path counts as the store's)."""
    if "://" not in url:
        return True
    return (urlparse(url).hostname or "").lower() in hosts


def _split_value(info: dict[str, Any], dimension: str) -> str:
    """A row's device or channel: ALL when the read was not split by it, UNKNOWN when it was but
    Clarity left the value empty."""
    present, value = _field(info, dimension)
    if not present:
        return ALL
    return str(value or "").strip() or UNKNOWN


def _sessions(row: dict[str, Any]) -> float | None:
    """The row's Clarity sessions (Traffic totalSessionCount, bots not included); None when Clarity
    sent no Traffic."""
    return _num((row["metrics"].get("Traffic") or {}).get("totalSessionCount"))

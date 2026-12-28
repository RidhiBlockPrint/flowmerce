"""Google Search Console and GA4 Data API through one service account.

Setup: create a service account, download its JSON key outside the web root (or into secrets/, which
is git-ignored), set GOOGLE_SERVICE_ACCOUNT_FILE, then add the service-account email as a user on each
Search Console property and as a Viewer on each GA4 property. Tokens are cached in memory only.

Also PageSpeed Insights and the Chrome UX Report (CRO Site health, 2026-12-10), which take a plain API key
(GOOGLE_SPEED_API_KEY, sent in a header) instead of the service account."""
from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

import httpx

from ..config import BrandConfig, config, has_google_credentials
from ..util import HttpError, page_path

SCOPE_GSC = "https://www.googleapis.com/auth/webmasters.readonly"
SCOPE_GA4 = "https://www.googleapis.com/auth/analytics.readonly"

_creds: dict[str, object] = {}
_lock = threading.Lock()


def service_account_email() -> str | None:
    try:
        return json.loads(Path(config.google_service_account_file).read_text())["client_email"]
    except Exception:
        return None


def _token(scope: str) -> str:
    if not has_google_credentials():
        raise HttpError(412, "Google service account is not configured.", "pending_setup")
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account
    with _lock:
        cred = _creds.get(scope)
        if cred is None:
            cred = service_account.Credentials.from_service_account_file(config.google_service_account_file, scopes=[scope])
            _creds[scope] = cred
        if not cred.valid:  # type: ignore[attr-defined]
            try:
                cred.refresh(Request())  # type: ignore[attr-defined]
            except Exception as e:
                raise RuntimeError(f"Google token exchange failed: {e}") from e
        return cred.token  # type: ignore[attr-defined]


def _post(url: str, scope: str, body: dict) -> dict:
    res = httpx.post(url, json=body, headers={"Authorization": f"Bearer {_token(scope)}"}, timeout=60)
    data = res.json() if res.content else {}
    if res.status_code >= 300:
        msg = (data.get("error") or {}).get("message") or res.reason_phrase
        if res.status_code == 403:
            raise RuntimeError(f"Google refused access (403): {msg}. Add the service account to this property.")
        raise RuntimeError(f"Google API {res.status_code}: {msg}")
    return data


class GoogleApiError(RuntimeError):
    """A Google API request that failed. `state`: refused (401/403), not_found (404), quota (429), server_error (5xx),
    timeout (no answer within the call's time limit), connection_failed or error (other 4xx, or an answer that is not
    JSON)."""

    def __init__(self, state: str, message: str) -> None:
        super().__init__(message)
        self.state = state
        self.message = message


GA4_RETRY_PAUSES = (5.0, 20.0)  # seconds before the 2nd and 3rd attempt (network failure or 5xx only)
GA4_TIMEOUT_SECONDS = 60.0


@dataclass(frozen=True)
class Hooks:
    """How a call reaches Google and waits between attempts; tests pass a fake transport and sleep."""

    transport: httpx.BaseTransport | None = None
    sleep: Callable[[float], None] = time.sleep


RETRY_STATES = ("server_error", "connection_failed", "timeout")  # asked again after a pause


@dataclass(frozen=True)
class GoogleCall:
    """One request to a Google API: `api` names it in messages ("GA4", "Search Console"), `brand_id`
    names what it was for (a brand, or a brand and page). An `api_key` call sends the key in the
    X-Goog-Api-Key header, never in the address (which httpx logs); otherwise a service-account
    token for `scope` is sent."""

    api: str
    scope: str
    url: str
    brand_id: str
    body: dict | None
    method: str = "POST"
    params: dict[str, str] | None = None
    api_key: str | None = field(default=None, repr=False)  # never printed with the call
    timeout: float = GA4_TIMEOUT_SECONDS
    retry_states: tuple[str, ...] = RETRY_STATES


def ga4_run_report(b: BrandConfig, body: dict, hooks: Hooks = Hooks()) -> dict:
    """One GA4 runReport for the brand's property, with a time limit and up to 3 attempts for a network failure or a 5xx
    (CRO drop points, owner 7 Dec 2026; the older reports above keep `_post`). A refusal (401/403) or GA4's quota (429)
    is not asked again. Raises GoogleApiError naming the brand."""
    url = f"https://analyticsdata.googleapis.com/v1beta/properties/{quote(b.ga4_property_id, safe='')}:runReport"
    return _ask_with_retries(GoogleCall("GA4", SCOPE_GA4, url, b.id, body), hooks)


def ga4_run_funnel_report(
    b: BrandConfig, body: dict, hooks: Hooks = Hooks(), retry_states: tuple[str, ...] = RETRY_STATES
) -> dict:
    """One GA4 runFunnelReport for the brand's property (CRO visitor journey, owner 11 Dec 2026), with the same time
    limit and attempts as ga4_run_report. Google offers it only as v1alpha ("may change before beta"), so this is the
    one place that names it; cro/journey.py falls back quietly when it fails. Raises GoogleApiError naming the brand."""
    url = f"https://analyticsdata.googleapis.com/v1alpha/properties/{quote(b.ga4_property_id, safe='')}:runFunnelReport"
    return _ask_with_retries(GoogleCall("GA4 funnel", SCOPE_GA4, url, b.id, body, retry_states=retry_states), hooks)


def gsc_search_analytics(b: BrandConfig, body: dict, hooks: Hooks = Hooks()) -> dict:
    """One Search Console searchAnalytics query for the brand's property, for any page (gsc_query below reads blog
    pages only), with the same time limit and attempts as ga4_run_report (CRO drop points, owner 8 Dec 2026). Raises
    GoogleApiError naming the brand."""
    url = f"https://searchconsole.googleapis.com/webmasters/v3/sites/{quote(b.gsc_property, safe='')}/searchAnalytics/query"
    return _ask_with_retries(GoogleCall("Search Console", SCOPE_GSC, url, b.id, body), hooks)


PAGESPEED_URL = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
CRUX_URL = "https://chromeuxreport.googleapis.com/v1/records:queryRecord"
CRUX_HISTORY_URL = "https://chromeuxreport.googleapis.com/v1/records:queryHistoryRecord"
# A Shopify home page took 25 s to test; Ridhi's did not finish within 180 s, twice (10 Dec 2026).
PAGESPEED_TIMEOUT_SECONDS = 180.0
CRUX_TIMEOUT_SECONDS = 30.0


def pagespeed_run(url: str, strategy: str, key: str, name: str, hooks: Hooks = Hooks()) -> dict:
    """One PageSpeed Insights lab test (performance only) of `url` on 'mobile' or 'desktop' (CRO Site health, owner
    10 Dec 2026). A network failure or a 5xx is asked again with growing pauses; a time-out is not: the page itself
    is too slow to test, and asking again would wait another 3 minutes. Raises GoogleApiError naming `name`."""
    call = GoogleCall(
        "PageSpeed", "", PAGESPEED_URL, name, None, method="GET",
        params={"url": url, "strategy": strategy, "category": "performance"}, api_key=key,
        timeout=PAGESPEED_TIMEOUT_SECONDS, retry_states=("server_error", "connection_failed"),
    )
    return _ask_with_retries(call, hooks)


def crux_record(origin: str, form_factor: str, key: str, name: str, hooks: Hooks = Hooks()) -> dict | None:
    """Google's Chrome UX Report for a website (`origin`, e.g. https://example.com) on 'PHONE' or 'DESKTOP': its real
    Chrome visits over the last 28 days. Works for any website, so competitors can be read the same way. None when
    Google has too few visits to report (404). Raises GoogleApiError naming `name`."""
    call = GoogleCall(
        "Chrome UX Report", "", CRUX_URL, name, {"origin": origin, "formFactor": form_factor}, api_key=key,
        timeout=CRUX_TIMEOUT_SECONDS, retry_states=("server_error", "connection_failed"),  # a slow answer is not asked again: it runs in the CRO round
    )
    try:
        return _ask_with_retries(call, hooks)
    except GoogleApiError as e:
        if e.state == "not_found":
            return None
        raise


def crux_history(api_key: str, origin: str, form_factor: str, hooks: Hooks = Hooks()) -> dict:
    """Chrome UX Report history for a whole website (`origin`, e.g. https://www.example.com) on one device (PHONE or
    DESKTOP): Google's weekly 28-day windows of real Chrome visits (CRO Competitors, owner 10 Dec 2026). Free, same key
    as crux_record. A website with too few Chrome visitors answers 404 (GoogleApiError state 'not_found'); the caller
    decides what that means. Raises GoogleApiError naming the website."""
    body = {"origin": origin, "formFactor": form_factor,
            "metrics": ["largest_contentful_paint", "interaction_to_next_paint", "cumulative_layout_shift"]}
    call = GoogleCall(
        "Chrome UX Report", "", CRUX_HISTORY_URL, origin, body, api_key=api_key,
        timeout=CRUX_TIMEOUT_SECONDS, retry_states=("server_error", "connection_failed"),
    )
    return _ask_with_retries(call, hooks)


def _ask_with_retries(call: GoogleCall, hooks: Hooks) -> dict:
    """Up to 3 attempts, only after a failure in `call.retry_states` (by default a network failure, a time-out or a
    5xx); the answer, or the last GoogleApiError."""
    last = GoogleApiError("error", f"{call.api} was not asked for {call.brand_id}.")
    with httpx.Client(timeout=httpx.Timeout(call.timeout, connect=15.0), transport=hooks.transport) as http:
        for attempt, pause in enumerate((0.0, *GA4_RETRY_PAUSES)):
            if attempt:
                hooks.sleep(pause)
            try:
                return _ask(http, call)
            except GoogleApiError as e:
                if e.state not in call.retry_states:
                    raise
                last = e
    raise last


def _ask(http: httpx.Client, call: GoogleCall) -> dict:
    """One request; the answer, or a GoogleApiError naming the brand (and page)."""
    headers = {"X-Goog-Api-Key": call.api_key} if call.api_key else {"Authorization": f"Bearer {_token(call.scope)}"}
    try:
        res = http.request(call.method, call.url, json=call.body, params=call.params, headers=headers)
    except httpx.ReadTimeout:  # Google took the request but gave no answer in time (a connect time-out is a network failure)
        raise GoogleApiError("timeout", f"{call.api} did not answer within {call.timeout:.0f} s for {call.brand_id}.") from None
    except httpx.HTTPError as e:
        raise GoogleApiError("connection_failed", f"Could not reach {call.api} for {call.brand_id} ({type(e).__name__}).") from None
    try:
        data = res.json() if res.content else {}
    except ValueError:
        data = None
    if res.status_code < 300 and isinstance(data, dict):
        return data
    msg = ((data.get("error") or {}).get("message") if isinstance(data, dict) else None) or res.reason_phrase
    states = {401: "refused", 403: "refused", 404: "not_found", 429: "quota"}
    state = states.get(res.status_code) or ("server_error" if res.status_code >= 500 else "error")
    raise GoogleApiError(state, f"{call.api} answered {res.status_code} for {call.brand_id}: {str(msg)[:200]}")


def gsc_configured(b: BrandConfig) -> bool:
    return has_google_credentials() and bool(b.gsc_property)


def ga4_configured(b: BrandConfig) -> bool:
    return has_google_credentials() and bool(b.ga4_property_id)


def check_access(b: BrandConfig, kind: str, start: str, end: str) -> dict:
    """Connection test in separate steps: auth = the service account obtained a token for this API's scope;
    api = a real report request for this brand's property succeeded; rows = how many rows it returned
    (0 rows with api=True means access works but there is no data for the range, which is not the same as a failure)."""
    out: dict = {"auth": False, "api": False, "rows": None}
    configured = gsc_configured(b) if kind == "gsc" else ga4_configured(b)
    if not configured:
        out["error"] = "Not set up for this brand."
        return out
    try:
        _token(SCOPE_GSC if kind == "gsc" else SCOPE_GA4)
        out["auth"] = True
        rows = gsc_query(b, start, end, ["date"]) if kind == "gsc" else ga4_report(b, start, end)
        out["api"] = True
        out["rows"] = len(rows)
    except Exception as e:  # noqa: BLE001 — the message is the result of the test
        out["error"] = getattr(e, "message", None) or str(e)
    return out


def gsc_query(b: BrandConfig, start: str, end: str, dimensions: list[str], row_limit: int = 25000) -> list[dict]:
    """Search Analytics for blog URLs only (page contains /blogs/). Paginates with startRow."""
    url = f"https://searchconsole.googleapis.com/webmasters/v3/sites/{quote(b.gsc_property, safe='')}/searchAnalytics/query"
    rows: list[dict] = []
    start_row = 0
    while start_row < 200000:
        data = _post(url, SCOPE_GSC, {
            "startDate": start, "endDate": end, "dimensions": dimensions, "rowLimit": row_limit, "startRow": start_row,
            "dataState": "final",
            "dimensionFilterGroups": [{"filters": [{"dimension": "page", "operator": "contains", "expression": "/blogs/"}]}],
        })
        batch = data.get("rows") or []
        rows.extend(batch)
        if len(batch) < row_limit:
            break
        start_row += row_limit
    return rows


def ga4_report(b: BrandConfig, start: str, end: str) -> list[dict]:
    """GA4 landing-page report for blog URLs. keyEvents is GA4's current name for conversions."""
    url = f"https://analyticsdata.googleapis.com/v1beta/properties/{quote(b.ga4_property_id, safe='')}:runReport"
    out: list[dict] = []
    limit, offset = 50000, 0
    while offset < 500000:
        data = _post(url, SCOPE_GA4, {
            "dateRanges": [{"startDate": start, "endDate": end}],
            "dimensions": [{"name": "date"}, {"name": "landingPage"}],
            "metrics": [{"name": n} for n in ("sessions", "engagedSessions", "engagementRate", "userEngagementDuration", "keyEvents")],
            "dimensionFilter": {"filter": {"fieldName": "landingPage", "stringFilter": {"matchType": "CONTAINS", "value": "/blogs/"}}},
            "limit": limit, "offset": offset,
        })
        rows = data.get("rows") or []
        for r in rows:
            d = r["dimensionValues"][0]["value"]
            m = [float(v["value"]) for v in r["metricValues"]]
            out.append({"date": f"{d[:4]}-{d[4:6]}-{d[6:8]}", "path": page_path(r["dimensionValues"][1]["value"]),
                        "sessions": m[0], "engaged": m[1], "duration": m[3], "key_events": m[4]})
        if len(rows) < limit:
            break
        offset += limit
    return out

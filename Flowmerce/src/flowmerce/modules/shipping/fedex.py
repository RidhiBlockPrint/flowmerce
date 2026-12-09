"""FedEx's own tracking on the Shipping board (FedEx Track API, developer.fedex.com).

Shopify hears from FedEx late or not at all: on 27 Nov 2026 only 627 of the 2,097 FedEx parcels on
the board had any carrier scan, and every "delivered" was Shopify's word. So Flowmerce asks FedEx:

* every FEDEX_CHECK_MINUTES (default 60) it asks FedEx about every OPEN FedEx parcel on the board
  (not delivered by any evidence, inside the board's 120-day window), 30 numbers per request
  (FedEx's limit). A parcel FedEx calls delivered is not asked about again. "Check FedEx now" on
  the Shipping page runs the same check at once;
* FedEx's answers are kept in Supabase (ops.fedex_tracking, db/central/118), one row per tracking
  number, and every check is logged in ops.sync_runs (source 'fedex', kind 'poll'); the database
  refuses two checks at once;
* the board lays FedEx's answer over the Shopify rows before its rules run (overlay): for a FedEx
  parcel FedEx's word wins over Shopify's, except that nothing ever undoes a delivery.

Acknowledgement: FedEx has RECEIVED a parcel once it reports a pickup or tender time, or any scan
after "label created" (`ack` = received). Until then the parcel is "label created, not received by
FedEx" (`ack` = label_only). A number FedEx does not know is `ack` = not_found. The board decides
what to do about each (board._enrich).

Privacy: only statuses, times, city / state / country and FedEx's own event wording are kept. Never
the name of whoever signed for it (deliveryDetails.receivedByName), an address or a signature.

Secrets: FEDEX_API_KEY and FEDEX_SECRET_KEY stay in the server's .env. The sign-in token lives only
in memory and is never logged or stored.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from .config import (
    DATABASE_TEAM_FILLS,
    FedExConfig,
    fedex_config,
    flowmerce_fills,
    is_new_db,
    shipping_config,
)
from .supabase import SupabaseClient, SupabaseError, client

log = logging.getLogger(__name__)

BATCH = 30  # FedEx accepts at most 30 tracking numbers per request
SAVE_BATCH = 200
KEEP_DAYS = 150  # answers read back for the board: its 120-day window plus a margin
MAX_EVENTS = 30  # scans kept per number, newest first (the order drawer shows them)
START_DELAY_SECONDS = 90  # let the server start and the board load before the first check
RETRY_PAUSE_SECONDS = 3  # before asking once more about numbers FedEx could not answer
TRIGGER_JOB = "job:fedex_check"
TABLE = "fedex_tracking"
NOT_CONFIGURED = (
    "FedEx is not set up. Add FEDEX_API_KEY and FEDEX_SECRET_KEY (a FedEx Developer "
    "project with the Track API) to the server's .env, then restart Flowmerce."
)
TABLE_MISSING = (
    "The table ops.fedex_tracking is missing. Run db/central/118_fedex_tracking.sql "
    "in the Supabase SQL editor, then check again."
)

# FedEx status codes (latestStatusDetail.derivedCode / code, scanEvents[].eventType)
LABEL_CODES = frozenset({"OC", "IN", "OX"})  # label created / shipment information sent
CANCELLED = "CA"
DELIVERED_CODES = frozenset({"DL"})
OUT_CODES = frozenset({"OD", "HL", "HP"})  # out for delivery, or waiting at FedEx for pickup
EXCEPTION_CODES = frozenset({"DE", "SE", "CD", "DY", "DD", "PD", CANCELLED})
RETURNED_CODES = frozenset({"RS"})
# The words the board shows on an exception pill (board._enrich lower-cases raw_status for it)
RAW = {
    "DE": "DELIVERY_EXCEPTION",
    "SE": "SHIPMENT_EXCEPTION",
    "CD": "CLEARANCE_DELAY",
    "DY": "DELAYED",
    "DD": "DELIVERY_DELAY",
    "PD": "PICKUP_DELAY",
    "RS": "RETURNED_TO_SENDER",
    CANCELLED: "SHIPMENT_CANCELLED",
}

COLUMNS = (
    "tracking_number",
    "found",
    "status",
    "code",
    "status_text",
    "service",
    "label_at",
    "received_at",
    "received_place",
    "delivered_at",
    "eta",
    "last_event_at",
    "last_event_text",
    "last_event_city",
    "last_event_state",
    "last_event_country",
    "exception_text",
    "events",
    "checked_at",
)
LOAD_COLUMNS = ",".join(c for c in COLUMNS if c != "events")  # the board never needs the scans
EVENT_KEYS = ("at", "code", "text", "city", "state", "country")


class FedExError(Exception):
    """FedEx could not be asked, or refused. `state` is a plain word the page can show:
    not_configured, auth_failed, forbidden, rate_limited, connection_failed or error. The message
    never holds a key or a token."""

    def __init__(self, state: str, message: str) -> None:
        super().__init__(message)
        self.state = state
        self.message = message


# ------------------------------------------------------------------------------ small helpers
def norm(number: Any) -> str:
    """A tracking number as FedEx and the board compare it: letters and digits only, upper case."""
    return re.sub(r"[^A-Z0-9]", "", str(number or "").upper())


def is_fedex(carrier_name: Any) -> bool:
    """Whether a carrier name as Shopify writes it is FedEx ("FedEx", "FEDEX", "Fed Ex", ...)."""
    return "fedex" in re.sub(r"[^a-z]", "", str(carrier_name or "").lower())


def _obj(v: Any) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _list(v: Any) -> list[dict[str, Any]]:
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _text(v: Any, limit: int = 300) -> str | None:
    s = str(v).strip() if v is not None else ""
    return s[:limit] if s else None


def _when(v: Any) -> str | None:
    """A FedEx time ("2026-11-24T10:15:00-06:00") as ISO UTC, or None."""
    if not v or not isinstance(v, str):
        return None
    try:
        d = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    d = d.replace(tzinfo=UTC) if d.tzinfo is None else d.astimezone(UTC)
    return d.isoformat().replace("+00:00", "Z")


def _day(v: Any) -> str | None:
    """The calendar date FedEx gives (its own local date), as YYYY-MM-DD."""
    s = str(v or "")[:10]
    return s if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) else None


def status_for(code: str) -> str:
    """FedEx's status code -> the board's tracking status."""
    c = code.upper()
    if c in DELIVERED_CODES:
        return "delivered"
    if c in OUT_CODES:
        return "out_for_delivery"
    if c in EXCEPTION_CODES:
        return "exception"
    if c in RETURNED_CODES:
        return "returned"
    if c in LABEL_CODES or not c:
        return "info_received"
    return "in_transit"


def place_text(city: Any, state: Any, country: Any = None) -> str:
    """The place as "Jaipur, RJ, IN", from the parts that are known."""
    return ", ".join(str(x) for x in (city, state, country) if x)


# ------------------------------------------------------------------------------ FedEx's answer
def _event(e: dict[str, Any]) -> dict[str, Any] | None:
    at = _when(e.get("date"))
    if not at:
        return None
    code = str(e.get("eventType") or e.get("derivedStatusCode") or "").upper()[:4]
    label = code in LABEL_CODES or str(e.get("derivedStatusCode") or "").upper() in LABEL_CODES
    loc = _obj(e.get("scanLocation"))
    city = _text(loc.get("city"), 80)
    return {
        "at": at,
        "code": code,
        "label": label,
        "text": (_text(e.get("eventDescription") or e.get("derivedStatus"), 200) or "FedEx update"),
        "exception": _text(e.get("exceptionDescription"), 200),
        "city": city.title() if city else None,
        "state": _text(loc.get("stateOrProvinceCode"), 40),
        "country": _text(loc.get("countryCode"), 4),
    }


def _pick(results: list[dict[str, Any]]) -> dict[str, Any]:
    """FedEx can return several shipments for one number (it re-uses numbers after some years):
    the one with the newest scan. A result with an error is used only when there is no other."""
    good = [r for r in results if not r.get("error")]
    if not good:
        return results[0] if results else {}

    def newest(r: dict[str, Any]) -> str:
        return max((_when(e.get("date")) or "" for e in _list(r.get("scanEvents"))), default="")

    return max(good, key=newest)


def parse(complete: dict[str, Any], now: datetime) -> dict[str, Any] | None:
    """One entry of FedEx's completeTrackResults -> one ops.fedex_tracking row (every column set).
    None when FedEx could not answer for that number this time: the saved answer is kept then."""
    number = norm(complete.get("trackingNumber"))
    if not number:
        return None
    checked = now.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    row: dict[str, Any] = dict.fromkeys(COLUMNS)
    row.update(tracking_number=number, found=True, status="pending", events=[], checked_at=checked)
    res = _pick(_list(complete.get("trackResults")))
    err = _obj(res.get("error"))
    if err or not res:
        code = str(err.get("code") or "").upper()
        if "NOTFOUND" in code or "INVALID" in code:
            row.update(
                found=False,
                code="NOTFOUND",
                status_text="FedEx does not know this tracking number.",
            )
            return row
        return None  # a passing FedEx problem for this one number
    latest = _obj(res.get("latestStatusDetail"))
    events = sorted(
        (x for x in (_event(e) for e in _list(res.get("scanEvents"))) if x),
        key=lambda x: str(x["at"]),
        reverse=True,
    )
    physical = [e for e in events if not e["label"] and e["code"] != CANCELLED]  # FedEx had it
    times = {
        str(d.get("type") or "").upper(): d.get("dateTime") for d in _list(res.get("dateAndTimes"))
    }
    # FedEx's detailed code (DE delivery exception, AF at a FedEx facility, OD, DL ...) first: the
    # summary derivedCode (DU "Delivery updated", OW "On the way", DF ...) hides exceptions.
    code = str(
        latest.get("code") or latest.get("derivedCode") or (events[0]["code"] if events else "")
    ).upper()[:4]
    status = status_for(code)
    if status == "info_received" and physical:  # an odd latest status, but FedEx scanned it
        status = "in_transit"
    first = physical[-1] if physical else {}
    last = physical[0] if physical else {}
    received = (
        _when(times.get("ACTUAL_PICKUP")) or _when(times.get("ACTUAL_TENDER")) or first.get("at")
    )
    delivered = None
    if status == "delivered":
        delivered = (
            _when(times.get("ACTUAL_DELIVERY"))
            or next((e["at"] for e in events if e["code"] in DELIVERED_CODES), None)
            or last.get("at")
            or checked
        )
        received = received or delivered
    # Where FedEx received it: its first scan, unless that scan is already the delivery end (FedEx
    # sometimes sends only the last scans); then FedEx's own origin site (never a person's address).
    site = _obj(_obj(res.get("originLocation")).get("locationContactAndAddress"))
    origin = _obj(site.get("address"))
    origin_city = _text(origin.get("city"), 80)
    if not received:
        received_place = ""  # FedEx has not received it: no place either
    elif first and first.get("code") not in DELIVERED_CODES | OUT_CODES:
        received_place = place_text(first.get("city"), first.get("state"), first.get("country"))
    else:
        received_place = place_text(
            origin_city.title() if origin_city else None,
            _text(origin.get("stateOrProvinceCode"), 40),
            _text(origin.get("countryCode"), 4),
        )
    # The expected date: FedEx's estimate, else the date FedEx committed to (the real server often
    # sends an empty estimate window but a COMMITMENT time and a standard transit window).
    win = _obj(_obj(res.get("estimatedDeliveryTimeWindow")).get("window"))
    std = _obj(_obj(res.get("standardTransitTimeWindow")).get("window"))
    eta = (
        _day(times.get("ESTIMATED_DELIVERY"))
        or _day(win.get("ends"))
        or _day(win.get("begins"))
        or _day(times.get("COMMITMENT"))
        or _day(std.get("ends"))
    )
    trouble = None
    if status in ("exception", "returned"):
        ancillary = next(iter(_list(latest.get("ancillaryDetails"))), {})
        trouble = (
            _text(ancillary.get("reasonDescription"), 200)
            or next((e["exception"] for e in events if e["exception"]), None)
            or _text(latest.get("description"), 200)
        )
    row.update(
        code=code or None,
        status=status,
        status_text=_text(latest.get("statusByLocale") or latest.get("description"), 200),
        service=_text(_obj(res.get("serviceDetail")).get("description"), 120),
        label_at=next((e["at"] for e in reversed(events) if e["label"]), None),
        received_at=received,
        received_place=received_place or None,
        delivered_at=delivered,
        eta=None if delivered else eta,
        last_event_at=last.get("at"),
        last_event_text=last.get("text"),
        last_event_city=last.get("city"),
        last_event_state=last.get("state"),
        last_event_country=last.get("country"),
        exception_text=trouble,
        events=[{k: e[k] for k in EVENT_KEYS} for e in events[:MAX_EVENTS]],
    )
    return row


def ack(fx: dict[str, Any]) -> str:
    """Whether FedEx has acknowledged (received) the parcel: received, label_only, cancelled or
    not_found."""
    if not fx.get("found"):
        return "not_found"
    if fx.get("received_at") or fx.get("delivered_at"):
        return "received"
    return "cancelled" if fx.get("code") == CANCELLED else "label_only"


def summary(fx: dict[str, Any]) -> dict[str, Any]:
    """What the browser gets about FedEx's answer for one parcel."""
    return {
        "found": bool(fx.get("found")),
        "ack": ack(fx),
        "status": fx.get("status"),
        "code": fx.get("code"),
        "text": fx.get("status_text"),
        "service": fx.get("service"),
        "labelAt": fx.get("label_at"),
        "receivedAt": fx.get("received_at"),
        "receivedPlace": fx.get("received_place"),
        "deliveredAt": fx.get("delivered_at"),
        "eta": fx.get("eta"),
        "lastAt": fx.get("last_event_at"),
        "lastText": fx.get("last_event_text"),
        "place": place_text(
            fx.get("last_event_city"), fx.get("last_event_state"), fx.get("last_event_country")
        ),
        "exception": fx.get("exception_text"),
        "checkedAt": fx.get("checked_at"),
    }


# ------------------------------------------------------------------------------ the FedEx API
class FedExClient:
    """Signs in to FedEx (OAuth client credentials; the token is reused until shortly before it
    expires) and asks for tracking. Network errors, 5xx and 429 are retried twice; a 401 on a
    tracking request signs in again once."""

    def __init__(self, cfg: FedExConfig, transport: httpx.BaseTransport | None = None) -> None:
        self.cfg = cfg
        self._transport = transport
        self._http_client: httpx.Client | None = None
        self._token: str | None = None
        self._token_until = 0.0
        self._lock = threading.Lock()

    def _http(self) -> httpx.Client:
        if not self.cfg.configured:
            raise FedExError("not_configured", NOT_CONFIGURED)
        if self._http_client is None:
            self._http_client = httpx.Client(
                base_url=self.cfg.base_url, timeout=self.cfg.timeout, transport=self._transport
            )
        return self._http_client

    def close(self) -> None:
        if self._http_client is not None:
            self._http_client.close()
            self._http_client = None

    def _post(self, path: str, **kw: Any) -> httpx.Response:
        attempts = 3
        for attempt in range(attempts):
            last = attempt + 1 == attempts
            try:
                r = self._http().post(path, **kw)
            except httpx.HTTPError as e:
                if not last:
                    time.sleep(1.0 * (attempt + 1))
                    continue
                raise FedExError(
                    "connection_failed", f"Could not reach FedEx ({type(e).__name__})."
                ) from None
            if r.status_code in (429, 500, 502, 503, 504) and not last:
                time.sleep(1.0 * (attempt + 1))
                continue
            return r
        raise FedExError("connection_failed", "Could not reach FedEx.")  # the loop always returns

    @staticmethod
    def _problem(r: httpx.Response) -> str:
        """FedEx's own error message (never holds our key)."""
        try:
            body = r.json()
        except ValueError:
            return ""
        first = next(iter(_list(_obj(body).get("errors"))), {})
        return str(first.get("message") or first.get("code") or "")[:200]

    def token(self, force: bool = False) -> str:
        """A FedEx access token, signing in when there is none or it is about to expire."""
        with self._lock:
            if not force and self._token and time.time() < self._token_until:
                return self._token
            r = self._post(
                "/oauth/token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.cfg.api_key,
                    "client_secret": self.cfg.secret,
                },
            )
            refused = r.status_code in (400, 401, 403)
            if refused and "sandbox" in self._problem(r).lower():
                raise FedExError(
                    "auth_failed",
                    "These are FedEx TEST (sandbox) keys, which only "
                    "return FedEx's sample parcels. Flowmerce needs the PRODUCTION "
                    "API key and secret of the FedEx Developer project (Track API).",
                )
            if r.status_code in (400, 401, 403):
                raise FedExError(
                    "auth_failed",
                    "FedEx refused the API key and secret. Check "
                    "FEDEX_API_KEY and FEDEX_SECRET_KEY: they must be the production "
                    "keys of a FedEx Developer project.",
                )
            if r.status_code >= 400:
                raise FedExError(
                    "error", f"FedEx sign-in failed ({r.status_code}). {self._problem(r)}".strip()
                )
            try:
                body = _obj(r.json())
                tok = str(body["access_token"])
                expires = int(body.get("expires_in") or 3600)
            except ValueError, KeyError, TypeError:
                raise FedExError("error", "FedEx sign-in answered without a token.") from None
            self._token, self._token_until = tok, time.time() + max(60, expires - 120)
            return tok

    def _track_batch(self, numbers: list[str]) -> list[dict[str, Any]]:
        body = {
            "includeDetailedScans": True,
            "trackingInfo": [{"trackingNumberInfo": {"trackingNumber": n}} for n in numbers],
        }

        def ask(fresh_token: bool) -> httpx.Response:
            return self._post(
                "/track/v1/trackingnumbers",
                json=body,
                headers={
                    "Authorization": f"Bearer {self.token(force=fresh_token)}",
                    "X-locale": "en_US",
                },
            )

        r = ask(False)
        if r.status_code == 401:  # the token expired early: sign in again once
            r = ask(True)
        if r.status_code == 401:
            raise FedExError(
                "auth_failed",
                "FedEx refused the sign-in token. Check FEDEX_API_KEY and FEDEX_SECRET_KEY.",
            )
        if r.status_code == 403:
            raise FedExError(
                "forbidden",
                "FedEx refused the tracking request. Turn on the Track "
                "API for this project at developer.fedex.com.",
            )
        if r.status_code == 429:
            raise FedExError(
                "rate_limited",
                "FedEx says there were too many requests. The next check tries again.",
            )
        if r.status_code >= 400:
            raise FedExError(
                "error", f"FedEx tracking failed ({r.status_code}). {self._problem(r)}".strip()
            )
        try:
            body_out = _obj(r.json())
        except ValueError:
            raise FedExError(
                "error", "FedEx answered with something that is not tracking data."
            ) from None
        return _list(_obj(body_out.get("output")).get("completeTrackResults"))

    def track(self, numbers: Iterable[str]) -> list[dict[str, Any]]:
        """FedEx's completeTrackResults for every number, BATCH numbers per request."""
        todo = list(dict.fromkeys(n for n in (norm(x) for x in numbers) if n))
        out: list[dict[str, Any]] = []
        for i in range(0, len(todo), BATCH):
            out += self._track_batch(todo[i : i + BATCH])
        return out


_api: FedExClient | None = None


def api() -> FedExClient:
    """One FedEx client per process, so the sign-in token is reused."""
    global _api
    if _api is None:
        _api = FedExClient(fedex_config())
    return _api


def set_api(c: FedExClient | None) -> None:
    """Tests swap in a client with a fake transport."""
    global _api
    if _api is not None and _api is not c:
        _api.close()
    _api = c


# ------------------------------------------------------------------------------ Supabase
def filled_elsewhere(c: SupabaseClient | None = None) -> bool:
    """New database, unless NEW_DB_FLOWMERCE_FILLS lists "fedex": Flowmerce does not ask FedEx there. Owner, 5 Dec
    2026: on the new database nothing filled flowmerce.fedex_tracking, so Flowmerce fills it (as DHL since 4 Dec)."""
    return is_new_db(c or client()) and not flowmerce_fills("fedex")


def load(c: SupabaseClient | None = None, table: str = TABLE) -> dict[str, dict[str, Any]] | None:
    """FedEx's saved answers by tracking number (checked in the last KEEP_DAYS days, without the
    scans), or None when they cannot be read (118 not run yet, or Supabase unreachable): the board
    then works without them."""
    db = c or client()
    since = (datetime.now(UTC) - timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
    out: dict[str, dict[str, Any]] = {}
    last: str | None = None
    try:
        while True:  # keyset paging: Supabase caps a page at 1000 rows
            p = [
                ("select", LOAD_COLUMNS),
                ("order", "tracking_number.asc"),
                ("checked_at", f"gte.{since}"),
            ]
            if last is not None:
                p.append(("tracking_number", f"gt.{last}"))
            page = db.select(table, p, limit=1000).rows
            for r in page:
                out[norm(r.get("tracking_number"))] = r
            if len(page) < 1000:
                return out
            last = str(page[-1]["tracking_number"])
    except SupabaseError as e:
        if e.state != "schema_missing":
            log.warning("%s answers could not be read from Supabase (%s)", table, e.state)
        return None


def events(
    numbers: Iterable[str], c: SupabaseClient | None = None
) -> dict[str, list[dict[str, Any]]]:
    """FedEx's scans for these numbers, oldest first, shaped like the order drawer's tracking
    history. Empty when they cannot be read."""
    todo = sorted({n for n in (norm(x) for x in numbers) if n})
    if not todo:
        return {}
    try:
        rows = (
            (c or client())
            .select(
                TABLE,
                [
                    ("select", "tracking_number,events"),
                    ("tracking_number", f"in.({','.join(todo)})"),
                ],
                limit=1000,
            )
            .rows
        )
    except SupabaseError:
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        evs = sorted((e for e in _list(r.get("events")) if e.get("at")), key=lambda e: str(e["at"]))
        out[norm(r.get("tracking_number"))] = [
            {
                "at": e["at"],
                "status": (
                    "delivered"
                    if e.get("code") in DELIVERED_CODES
                    else "info_received"
                    if e.get("code") in LABEL_CODES
                    else "in_transit"
                ),
                "description": f"FedEx: {e.get('text') or 'update'}",
                "location": place_text(e.get("city"), e.get("state"), e.get("country")),
            }
            for e in evs
        ]
    return out


def _begin(
    c: SupabaseClient, triggered_by: str, source: str = "fedex", cursor: str = "track_api"
) -> Any:
    """Start a logged check (ops.sync_runs). None when another check is running. A check left
    "running" by a server that stopped mid-way would block every later one, so one older than 30
    minutes is closed first. The run's id is a number in ops, a uuid (text) in the new database.

    New database (SHIPPING_SCHEMA=flowmerce): its run log has no "one running check" rule, so the
    database never refuses a second check; the stale ones are closed and a running one is looked for
    here instead."""
    new = {"source": source, "kind": "poll", "triggered_by": triggered_by[:120], "cursor": cursor}
    if is_new_db(c):
        _close_stale(c, source)
        running = c.select(
            "sync_runs",
            [
                ("select", "id"),
                ("source", f"eq.{source}"),
                ("kind", "eq.poll"),
                ("status", "eq.running"),
            ],
            limit=1,
        ).rows
        return None if running else c.insert_returning("sync_runs", new)["id"]
    try:
        return int(c.insert_returning("sync_runs", new)["id"])
    except SupabaseError as e:
        if e.state != "conflict":
            raise
    _close_stale(c, source)
    try:
        return int(c.insert_returning("sync_runs", new)["id"])
    except SupabaseError as e:
        if e.state == "conflict":
            return None
        raise


def _close_stale(c: SupabaseClient, source: str = "fedex") -> None:
    """Close a check left "running" for 30 minutes (its server stopped or the check crashed)."""
    now = datetime.now(UTC)
    stale = (now - timedelta(minutes=30)).isoformat(timespec="seconds")
    c.update(
        "sync_runs",
        [
            ("source", f"eq.{source}"),
            ("kind", "eq.poll"),
            ("status", "eq.running"),
            ("started_at", f"lt.{stale}"),
        ],
        {
            "status": "failed",
            "finished_at": now.isoformat(timespec="seconds"),
            "error": "Interrupted (server stopped).",
        },
    )


def _finish(
    c: SupabaseClient,
    run_id: Any,
    status: str,
    read: int = 0,
    written: int = 0,
    failed: int = 0,
    error: str | None = None,
) -> None:
    c.update(
        "sync_runs",
        [("id", f"eq.{run_id}")],
        {
            "status": status,
            "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "rows_read": read,
            "rows_written": written,
            "rows_failed": failed,
            "error": error[:500] if error else None,
        },
    )


def _answers(numbers: list[str], now: datetime) -> dict[str, dict[str, Any]]:
    """FedEx's usable answers by tracking number. Inside a batch FedEx sometimes fails a single
    number with its own one-off error (INTERNAL.SERVER.ERROR, a different number each time, seen
    on 2026-11-30): those numbers are asked once more after RETRY_PAUSE_SECONDS. If that second
    request fails as a whole, the first answers are still kept; the next check asks again."""
    rows: dict[str, dict[str, Any]] = {}

    def keep(answers: list[dict[str, Any]]) -> None:
        for answer in answers:
            r = parse(answer, now)
            if r:
                rows[r["tracking_number"]] = r

    keep(api().track(numbers))
    again = [n for n in dict.fromkeys(norm(x) for x in numbers) if n and n not in rows]
    if again:
        time.sleep(RETRY_PAUSE_SECONDS)
        try:
            keep(api().track(again))
        except FedExError as e:
            log.warning("FedEx retry for %s numbers failed (%s)", len(again), e.state)
    return rows


def check(triggered_by: str, skip_if_checked_within: float | None = None) -> dict[str, Any]:
    """Ask FedEx about every open FedEx parcel on the board and save the answers.

    Returns {state, asked, saved, received, labelOnly, notFound, error}; state is ok, failed,
    already_running, skipped or not_configured. A FedEx problem is returned, never raised; a
    Supabase problem with the run log itself (or reading the board) raises SupabaseError.

    `skip_if_checked_within` (seconds, the hourly job only): the hosted and the local app share
    one schedule through ops.sync_runs, but both can wake together. Building the board takes up
    to ~35 s on the hosted app, so the last check is looked up again right before starting, and
    if any app started one that recently this one is skipped (seen twice at 09:20 on 30 Nov).
    "Check FedEx now" never passes it, so a person's check always runs."""
    from . import board  # noqa: I001 - board imports this module, so it is imported when a check runs

    result: dict[str, Any] = {
        "state": "ok",
        "asked": 0,
        "saved": 0,
        "received": 0,
        "labelOnly": 0,
        "notFound": 0,
        "error": None,
    }
    if filled_elsewhere():  # new database without "fedex" in NEW_DB_FLOWMERCE_FILLS
        return {**result, "state": "off", "error": DATABASE_TEAM_FILLS}
    if not fedex_config().configured:
        return {**result, "state": "not_configured", "error": NOT_CONFIGURED}
    numbers = board.fedex_numbers(board.dataset("all"))
    if skip_if_checked_within is not None:
        last = _last_attempt()
        if last and (datetime.now(UTC) - last).total_seconds() < skip_if_checked_within:
            return {**result, "state": "skipped"}
    c = client()
    run_id = _begin(c, triggered_by)
    if run_id is None:
        return {**result, "state": "already_running", "error": "A FedEx check is already running."}
    try:
        out = list(_answers(numbers, datetime.now(UTC)).values())
        for i in range(0, len(out), SAVE_BATCH):
            c.upsert(TABLE, out[i : i + SAVE_BATCH], "tracking_number")
        acks = [ack(r) for r in out]
        result.update(
            asked=len(numbers),
            saved=len(out),
            received=acks.count("received"),
            labelOnly=acks.count("label_only") + acks.count("cancelled"),
            notFound=acks.count("not_found"),
        )
        _finish(c, run_id, "ok", len(numbers), len(out), len(numbers) - len(out))
        log.info("FedEx check: asked %s, saved %s", len(numbers), len(out))
        return result
    except FedExError as e:
        _finish(c, run_id, "failed", len(numbers), error=e.message)
        return {**result, "state": "failed", "asked": len(numbers), "error": e.message}
    except SupabaseError as e:
        msg = TABLE_MISSING if e.state == "schema_missing" else e.message
        _finish(c, run_id, "failed", len(numbers), error=msg)
        return {**result, "state": "failed", "asked": len(numbers), "error": msg}
    except Exception as e:  # never leave the run "running": that would block every later check
        _finish(c, run_id, "failed", len(numbers), error=f"Crashed: {type(e).__name__}")
        raise


def state(feeds: list[dict[str, Any]], known: dict[str, dict[str, Any]] | None) -> dict[str, Any]:
    """FedEx on the Shipping page's data-source card: set up or not, the last check and its
    result, the next one."""
    cfg = fedex_config()
    try:
        off = filled_elsewhere()
    except Exception:  # noqa: BLE001 - Supabase not configured
        off = False
    if off:  # new database without "fedex" in NEW_DB_FLOWMERCE_FILLS: Flowmerce asks FedEx nothing
        return {
            "configured": cfg.configured,
            "loaded": known is not None,
            "byDatabaseTeam": True,
            "everyMinutes": 0,
            "sandbox": "sandbox" in cfg.base_url,
            "lastOkAt": None,
            "lastAttemptAt": None,
            "lastStatus": None,
            "nextAt": None,
            "problem": None,
        }
    run = next((f for f in feeds if f.get("source") == "fedex" and f.get("kind") == "poll"), {})
    last_attempt = run.get("last_attempt_at")
    nxt = None
    if cfg.configured and cfg.check_minutes and last_attempt:
        try:
            t = datetime.fromisoformat(str(last_attempt).replace("Z", "+00:00"))
            t += timedelta(minutes=cfg.check_minutes)
            nxt = t.astimezone(UTC).isoformat().replace("+00:00", "Z")
        except ValueError:
            nxt = None
    failed = run.get("last_status") == "failed"
    problem = None
    if failed:
        problem = str(run.get("last_error") or "")[:300] or "The last check failed."
    return {
        "configured": cfg.configured,
        "loaded": known is not None,
        "byDatabaseTeam": False,
        "everyMinutes": cfg.check_minutes,
        "sandbox": "sandbox" in cfg.base_url,
        "lastOkAt": run.get("last_ok_at"),
        "lastAttemptAt": last_attempt,
        "lastStatus": run.get("last_status"),
        "nextAt": nxt,
        "problem": problem,
    }


# ------------------------------------------------------------------------------ the board overlay
def overlay(
    rows: list[dict[str, Any]], known: dict[str, dict[str, Any]] | None
) -> list[dict[str, Any]]:
    """The board rows with FedEx's word on FedEx parcels. A new list; input rows are not changed."""
    if not known:
        return rows
    out: list[dict[str, Any]] = []
    for r in rows:
        parcel = r.get("row_kind") in ("tracking", "shipment") and is_fedex(r.get("carrier_name"))
        fx = known.get(norm(r.get("tracking_number"))) if parcel else None
        if fx is None:
            out.append(r)
            continue
        r2 = dict(r)
        apply_answer(r2, fx)
        out.append(r2)
    return out


def apply_answer(r: dict[str, Any], fx: dict[str, Any]) -> None:
    """FedEx's answer on one FedEx parcel. FedEx is the truth for its own parcels: its status, its
    newest physical scan (none while FedEx only has the label, so the clock then runs from
    dispatch), its delivery time and its date. Two things never change: a parcel already delivered
    by any evidence stays delivered, and a number FedEx does not know keeps Shopify's data (the
    board flags it as invalid tracking)."""
    r["fedex"] = summary(fx)
    if not fx.get("found") or (r.get("status") or "").lower() == "delivered":
        return
    code = str(fx.get("code") or "")
    r["status"] = fx.get("status") or "pending"
    r["raw_status"] = RAW.get(code, f"FEDEX_{code}" if code else "FEDEX")
    r["source"] = "fedex"
    r["last_scan_at"] = fx.get("last_event_at")
    r["last_scan_text"] = (
        fx.get("last_event_text") or fx.get("status_text") or r.get("last_scan_text")
    )
    r["last_scan_place"] = place_text(fx.get("last_event_city"), fx.get("last_event_state")) or None
    r["last_check_ok_at"] = fx.get("checked_at")
    if fx.get("status") == "delivered":
        r["delivered_at"] = fx.get("delivered_at")
    if fx.get("eta"):
        r["eta"] = fx["eta"]


# ------------------------------------------------------------------------------ the hourly check
_stop = threading.Event()
_thread: threading.Thread | None = None


def _last_attempt(source: str = "fedex") -> datetime | None:
    try:
        rows = (
            client()
            .select(
                "sync_runs",
                [
                    ("select", "started_at"),
                    ("source", f"eq.{source}"),
                    ("kind", "eq.poll"),
                    ("order", "started_at.desc"),
                ],
                limit=1,
            )
            .rows
        )
    except SupabaseError:
        return None
    t = rows[0].get("started_at") if rows else None
    return datetime.fromisoformat(str(t).replace("Z", "+00:00")) if t else None


def _loop() -> None:
    if _stop.wait(START_DELAY_SECONDS):
        return
    while not _stop.is_set():
        every = fedex_config().check_minutes * 60
        last = _last_attempt()
        wait = (last.timestamp() + every - time.time()) if last else 0.0
        if wait > 0:
            if _stop.wait(min(wait, 600)):  # wake every 10 minutes at most (sleep, clock)
                return
            continue
        try:
            res = check(TRIGGER_JOB, skip_if_checked_within=every / 2)
            if res["state"] in ("ok", "skipped"):  # skipped: the other app has just saved answers
                from . import board

                board.apply_fedex(load())
                if res["state"] == "skipped":
                    log.info("FedEx check skipped: the other app has just checked")
            else:
                log.warning("FedEx check %s: %s", res["state"], res["error"])
        except Exception:  # never let the thread die; the next check is one interval later
            log.exception("FedEx check crashed")
        if _stop.wait(max(60, min(every, 600))):
            return


def start() -> bool:
    """Start the background check (one thread per process). Off without FedEx keys, without
    Supabase, or with FEDEX_CHECK_MINUTES=0."""
    global _thread
    cfg = fedex_config()
    if (
        not cfg.configured
        or cfg.check_minutes <= 0
        or not shipping_config().configured
        or (_thread and _thread.is_alive())
    ):
        return False
    if filled_elsewhere():
        log.info("FedEx check not started: %s", DATABASE_TEAM_FILLS)
        return False
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="fedex-check", daemon=True)
    _thread.start()
    log.info("FedEx: checking open FedEx parcels every %s minutes", cfg.check_minutes)
    return True


def stop() -> None:
    _stop.set()

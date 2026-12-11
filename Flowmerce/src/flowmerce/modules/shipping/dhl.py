"""DHL's own tracking on the Shipping board (DHL Shipment Tracking - Unified API, developer.dhl.com).

Shopify passes almost no DHL updates, so until 4 Dec 2026 a silent DHL number was simply counted as delivered (owner,
2 Dec). Now Flowmerce asks DHL itself (owner, 4 Dec: Flowmerce fills DHL tracking on the new database):

* every DHL_CHECK_MINUTES (default 120) it asks DHL about the OPEN DHL parcels on the board (not delivered by any
  evidence, inside the board's 120-day window), one number per request, DHL_PAUSE_SECONDS apart. A parcel DHL calls
  delivered leaves the board and is not asked about again. "Check DHL now" on the Shipping page runs the same check;
* DHL's free key allows 250 calls a day, so all checks together ask at most DHL_DAILY_CALLS (default 200) numbers per
  UTC day, the longest-unchecked first; the rest wait for the next day;
* answers are kept in flowmerce.dhl_tracking (new-database-sql/dhl_tracking.sql), the same columns as fedex_tracking,
  and every check is logged in sync_runs (source 'dhl', kind 'poll');
* on the new database the check runs only when NEW_DB_FLOWMERCE_FILLS lists "dhl" (one writer per table);
* the board lays DHL's answer over the Shopify rows (overlay), as for FedEx: DHL's word wins for its own parcels,
  except that nothing ever undoes a delivery.

Privacy: only statuses, times, city / country and DHL's own event wording are kept. Never proof of delivery, who
signed, an address or a postcode.

Secrets: DHL_API_KEY stays in the server's .env and is never logged.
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

from . import fedex
from .config import DHL_URL, DhlConfig, dhl_config, flowmerce_fills, is_new_db, shipping_config
from .fedex import _list, _obj, _text, _when, norm, place_text
from .supabase import SupabaseClient, SupabaseError, client

log = logging.getLogger(__name__)

SOURCE = "dhl"
TABLE = "dhl_tracking"
TRIGGER_JOB = "job:dhl_check"
START_DELAY_SECONDS = 120
MAX_EVENTS = 30
SAVE_BATCH = 200
NOT_CONFIGURED = ("DHL is not set up. Add DHL_API_KEY (an app on developer.dhl.com with the Shipment Tracking - "
                  "Unified API) to the server's .env, then restart Flowmerce.")
NOT_FILLED = ('On the new database Flowmerce checks DHL only when NEW_DB_FLOWMERCE_FILLS lists "dhl" '
              "(e.g. NEW_DB_FLOWMERCE_FILLS=ads,dhl). Add it after running new-database-sql/dhl_tracking.sql.")
TABLE_MISSING = ("The table dhl_tracking is missing. Run new-database-sql/dhl_tracking.sql in the Supabase SQL editor, "
                 "then check again.")

DELIVERED = "delivered"
OUT_RE = re.compile(r"out\s+for\s+delivery|with\s+(?:the\s+)?delivery\s+courier|on\s+(?:its|the)\s+way\s+to\s+you|"
                    r"available\s+for\s+(?:pick\s*up|collection)", re.I)
RETURN_RE = re.compile(r"return(?:ed|ing)?\s+to\s+(?:the\s+)?(?:shipper|sender|origin)", re.I)
LABEL_RE = re.compile(r"shipment\s+information\s+received|label\s+created|electronically\s+notified|"
                      r"data\s+received|pre-?transit", re.I)
# The words the board shows on an exception pill (board._enrich lower-cases raw_status for it)
RAW = {"failure": "DHL_EXCEPTION", "returned": "RETURNED_TO_SENDER"}


class DhlError(Exception):
    """DHL could not be asked, or refused. `state`: not_configured, auth_failed, rate_limited, connection_failed or
    error. The message never holds the key."""

    def __init__(self, state: str, message: str) -> None:
        super().__init__(message)
        self.state = state
        self.message = message


def is_dhl(carrier_name: Any) -> bool:
    """Whether a carrier name as Shopify writes it is DHL ("DHL Express", "DHL eCommerce", ...)."""
    return "dhl" in re.sub(r"[^a-z]", "", str(carrier_name or "").lower())


# ------------------------------------------------------------------------------ DHL's answer
def _place(loc: Any) -> tuple[str | None, str | None]:
    """(city, country) of a DHL location. DHL Express writes the city as "NEW DELHI - INDIA": the city part only."""
    addr = _obj(_obj(loc).get("address"))
    city = _text(addr.get("addressLocality"), 80)
    if city:
        city = city.split(" - ")[0].strip().title() or None
    return city, _text(addr.get("countryCode"), 4)


def _event(e: dict[str, Any]) -> dict[str, Any] | None:
    at = _when(e.get("timestamp"))
    if not at:
        return None
    code = str(e.get("statusCode") or "").lower()[:20]
    text = _text(e.get("description") or e.get("status"), 200) or "DHL update"
    city, country = _place(e.get("location"))
    return {"at": at, "code": code, "text": text, "city": city, "state": None, "country": country,
            "label": code == "pre-transit" or bool(LABEL_RE.search(text)),
            "remark": _text(e.get("remark"), 200)}


def status_for(code: str, text: str, scanned: bool) -> str:
    """DHL's status code and wording -> the board's tracking status."""
    if code == DELIVERED:
        return "delivered"
    if code == "failure":
        return "returned" if RETURN_RE.search(text) else "exception"
    if RETURN_RE.search(text):
        return "returned"
    if OUT_RE.search(text):
        return "out_for_delivery"
    if code == "transit" or scanned:
        return "in_transit"
    return "info_received"


def parse(number: str, body: dict[str, Any] | None, now: datetime) -> dict[str, Any]:
    """DHL's answer for one number -> one dhl_tracking row (every column set). body None: DHL does not know it."""
    checked = now.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    row: dict[str, Any] = dict.fromkeys(fedex.COLUMNS)
    row.update(tracking_number=norm(number), found=True, status="pending", events=[], checked_at=checked)
    ships = _list(_obj(body).get("shipments"))
    if not ships:
        row.update(found=False, code="NOTFOUND", status_text="DHL does not know this tracking number.")
        return row

    def newest(s: dict[str, Any]) -> str:   # DHL may return the same number under several services
        return max((_when(e.get("timestamp")) or "" for e in _list(s.get("events"))),
                   default=_when(_obj(s.get("status")).get("timestamp")) or "")
    s = max(ships, key=newest)
    latest = _obj(s.get("status"))
    events = sorted((x for x in (_event(e) for e in _list(s.get("events"))) if x),
                    key=lambda x: str(x["at"]), reverse=True)
    if not events and _when(latest.get("timestamp")):   # some answers carry only the current status
        events = [x for x in [_event(latest)] if x]
    physical = [e for e in events if not e["label"]]
    code = str(latest.get("statusCode") or (events[0]["code"] if events else "")).lower()[:20]
    text = str(latest.get("description") or latest.get("status") or "")
    status = status_for(code, text, bool(physical))
    first = physical[-1] if physical else {}
    last = physical[0] if physical else {}
    delivered = None
    if status == "delivered":
        pod = _obj(_obj(s.get("details")).get("proofOfDelivery"))
        delivered = (_when(pod.get("timestamp")) or next((e["at"] for e in events if e["code"] == DELIVERED), None)
                     or _when(latest.get("timestamp")) or last.get("at") or checked)
    received = first.get("at") or delivered
    eta = str(s.get("estimatedTimeOfDelivery") or
              _obj(s.get("estimatedDeliveryTimeFrame")).get("estimatedThrough") or "")[:10]
    trouble = None
    if status in ("exception", "returned"):
        trouble = _text(latest.get("remark") or latest.get("description"), 200) or next(
            (e["remark"] or e["text"] for e in events if e["code"] == "failure"), None)
    row.update(
        code=code or None, status=status, status_text=_text(text, 200), service=_text(s.get("service"), 120),
        label_at=next((e["at"] for e in reversed(events) if e["label"]), None),
        received_at=received,
        received_place=place_text(first.get("city"), None, first.get("country")) or None,
        delivered_at=delivered, eta=None if delivered or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", eta) else eta,
        last_event_at=last.get("at"), last_event_text=last.get("text"),
        last_event_city=last.get("city"), last_event_state=None, last_event_country=last.get("country"),
        exception_text=trouble,
        events=[{k: e[k] for k in fedex.EVENT_KEYS} for e in events[:MAX_EVENTS]],
    )
    return row


# ------------------------------------------------------------------------------ the DHL API
class DhlClient:
    """Asks DHL about one number at a time. Network errors and 5xx are retried once; a 429 stops the check."""

    def __init__(self, cfg: DhlConfig, transport: httpx.BaseTransport | None = None) -> None:
        self.cfg = cfg
        self._transport = transport
        self._http_client: httpx.Client | None = None

    def _http(self) -> httpx.Client:
        if not self.cfg.configured:
            raise DhlError("not_configured", NOT_CONFIGURED)
        if self._http_client is None:
            self._http_client = httpx.Client(base_url=DHL_URL, timeout=self.cfg.timeout, transport=self._transport,
                                             headers={"DHL-API-Key": self.cfg.api_key, "Accept": "application/json"})
        return self._http_client

    def close(self) -> None:
        if self._http_client is not None:
            self._http_client.close()
            self._http_client = None

    def track(self, number: str) -> dict[str, Any] | None:
        """DHL's answer for one number; None when DHL does not know it (404)."""
        for attempt in range(2):
            try:
                r = self._http().get("/track/shipments", params={"trackingNumber": number})
            except httpx.HTTPError as e:
                if attempt == 0:
                    time.sleep(2)
                    continue
                raise DhlError("connection_failed", f"Could not reach DHL ({type(e).__name__}).") from None
            if r.status_code >= 500 and attempt == 0:
                time.sleep(2)
                continue
            break
        if r.status_code == 404:
            return None
        if r.status_code in (401, 403):
            raise DhlError("auth_failed", "DHL refused the API key. On developer.dhl.com the app must have the "
                           "Shipment Tracking - Unified API and be approved; then copy its API Key into DHL_API_KEY.")
        if r.status_code == 429:
            raise DhlError("rate_limited", "DHL says the daily or per-second call limit is used up. The next check "
                           "tries again.")
        if r.status_code >= 400:
            raise DhlError("error", f"DHL tracking failed ({r.status_code}).")
        try:
            return _obj(r.json())
        except ValueError:
            raise DhlError("error", "DHL answered with something that is not tracking data.") from None


_api: DhlClient | None = None


def api() -> DhlClient:
    global _api
    if _api is None:
        _api = DhlClient(dhl_config())
    return _api


def set_api(c: DhlClient | None) -> None:
    """Tests swap in a client with a fake transport."""
    global _api
    if _api is not None and _api is not c:
        _api.close()
    _api = c


# ------------------------------------------------------------------------------ Supabase
def load(c: SupabaseClient | None = None) -> dict[str, dict[str, Any]] | None:
    """DHL's saved answers by tracking number, or None when they cannot be read (table not created yet)."""
    return fedex.load(c, TABLE)


def events(numbers: Iterable[str], c: SupabaseClient | None = None) -> dict[str, list[dict[str, Any]]]:
    """DHL's scans for these numbers, oldest first, shaped like the order drawer's tracking history."""
    todo = sorted({n for n in (norm(x) for x in numbers) if n})
    if not todo:
        return {}
    try:
        rows = (c or client()).select(TABLE, [("select", "tracking_number,events"),
                                             ("tracking_number", f"in.({','.join(todo)})")], limit=1000).rows
    except SupabaseError:
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        evs = sorted((e for e in _list(r.get("events")) if e.get("at")), key=lambda e: str(e["at"]))
        out[norm(r.get("tracking_number"))] = [
            {"at": e["at"],
             "status": ("delivered" if e.get("code") == DELIVERED else
                        "info_received" if e.get("code") == "pre-transit" else "in_transit"),
             "description": f"DHL: {e.get('text') or 'update'}",
             "location": place_text(e.get("city"), e.get("state"), e.get("country"))}
            for e in evs]
    return out


def filled_elsewhere(c: SupabaseClient | None = None) -> bool:
    """New database, unless NEW_DB_FLOWMERCE_FILLS lists "dhl": Flowmerce does not write DHL tracking there."""
    return is_new_db(c or client()) and not flowmerce_fills(SOURCE)


def calls_today(c: SupabaseClient) -> int:
    """Numbers already asked of DHL today (UTC), by every check of every app: they share DHL's daily limit."""
    start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).isoformat(timespec="seconds")
    try:
        rows = c.select("sync_runs", [("select", "rows_read"), ("source", f"eq.{SOURCE}"),
                                      ("started_at", f"gte.{start}")], limit=500).rows
    except SupabaseError:
        return 0
    return sum(int(r.get("rows_read") or 0) for r in rows)


def pick(numbers: list[str], known: dict[str, dict[str, Any]] | None, room: int) -> list[str]:
    """At most `room` numbers, never-asked first, then the longest unchecked."""
    k = known or {}
    return sorted(numbers, key=lambda n: (n in k, str((k.get(n) or {}).get("checked_at") or "")))[:max(0, room)]


def check(triggered_by: str, skip_if_checked_within: float | None = None) -> dict[str, Any]:
    """Ask DHL about the open DHL parcels on the board (within today's call allowance) and save the answers.

    Returns {state, asked, saved, received, labelOnly, notFound, waiting, error}; state is ok, failed,
    already_running, skipped, off or not_configured. A DHL problem is returned, never raised."""
    from . import board  # noqa: I001 - board imports this module
    cfg = dhl_config()
    result: dict[str, Any] = {"state": "ok", "asked": 0, "saved": 0, "received": 0, "labelOnly": 0, "notFound": 0,
                              "waiting": 0, "error": None}
    if not cfg.configured:
        return {**result, "state": "not_configured", "error": NOT_CONFIGURED}
    c = client()
    if filled_elsewhere(c):
        return {**result, "state": "off", "error": NOT_FILLED}
    ds = board.dataset("all")
    numbers = board.dhl_numbers(ds)
    if skip_if_checked_within is not None:
        last = fedex._last_attempt(SOURCE)
        if last and (datetime.now(UTC) - last).total_seconds() < skip_if_checked_within:
            return {**result, "state": "skipped"}
    todo = pick(numbers, ds.snap.dhl, cfg.daily_calls - calls_today(c))
    result["waiting"] = len(numbers) - len(todo)
    if numbers and not todo:
        return {**result, "state": "skipped", "error": f"Today's DHL allowance ({cfg.daily_calls} numbers) is used up; "
                                                       f"{len(numbers)} parcels wait for tomorrow."}
    run_id = fedex._begin(c, triggered_by, SOURCE, "track_unified")
    if run_id is None:
        return {**result, "state": "already_running", "error": "A DHL check is already running."}
    out: list[dict[str, Any]] = []
    asked = 0
    stop_error: DhlError | None = None
    try:
        for i, n in enumerate(todo):
            if i:
                time.sleep(cfg.pause)
            asked += 1
            try:
                out.append(parse(n, api().track(n), datetime.now(UTC)))
            except DhlError as e:
                if e.state in ("auth_failed", "rate_limited", "not_configured"):
                    stop_error = e
                    break
                log.warning("DHL could not answer for one number (%s)", e.state)
        for i in range(0, len(out), SAVE_BATCH):
            c.upsert(TABLE, out[i:i + SAVE_BATCH], "tracking_number")
        acks = [fedex.ack(r) for r in out]
        result.update(asked=asked, saved=len(out), received=acks.count("received"),
                      labelOnly=acks.count("label_only"), notFound=acks.count("not_found"))
        if stop_error and not out:
            _finish(c, run_id, "failed", asked, 0, stop_error.message)
            return {**result, "state": "failed", "error": stop_error.message}
        _finish(c, run_id, "ok", asked, len(out), stop_error.message if stop_error else None)
        if stop_error:
            result["error"] = stop_error.message
        log.info("DHL check: asked %s, saved %s, %s waiting", asked, len(out), result["waiting"])
        return result
    except SupabaseError as e:
        msg = TABLE_MISSING if e.state == "schema_missing" else e.message
        _finish(c, run_id, "failed", asked, 0, msg)
        return {**result, "state": "failed", "asked": asked, "error": msg}
    except Exception as e:  # never leave the run "running"
        _finish(c, run_id, "failed", asked, 0, f"Crashed: {type(e).__name__}")
        raise


def _finish(c: SupabaseClient, run_id: Any, status: str, read: int, written: int, error: str | None) -> None:
    fedex._finish(c, run_id, status, read, written, max(0, read - written), error)


def state(feeds: list[dict[str, Any]], known: dict[str, dict[str, Any]] | None) -> dict[str, Any]:
    """DHL on the Shipping page's data-source card."""
    cfg = dhl_config()
    try:
        off = filled_elsewhere()
    except Exception:  # noqa: BLE001 - Supabase not configured
        off = False
    run = next((f for f in feeds if f.get("source") == SOURCE and f.get("kind") == "poll"), {})
    last_attempt = run.get("last_attempt_at")
    nxt = None
    if cfg.configured and cfg.check_minutes and last_attempt and not off:
        t = fedex._when(last_attempt)
        if t:
            d = datetime.fromisoformat(t.replace("Z", "+00:00")) + timedelta(minutes=cfg.check_minutes)
            nxt = d.isoformat().replace("+00:00", "Z")
    problem = (str(run.get("last_error") or "")[:300] or "The last check failed.") \
        if run.get("last_status") == "failed" else None
    return {"configured": cfg.configured, "loaded": known is not None, "off": off, "offReason": NOT_FILLED if off else None,
            "everyMinutes": cfg.check_minutes, "dailyCalls": cfg.daily_calls,
            "lastOkAt": run.get("last_ok_at"), "lastAttemptAt": last_attempt, "lastStatus": run.get("last_status"),
            "nextAt": nxt, "problem": problem}


# ------------------------------------------------------------------------------ the board overlay
def overlay(rows: list[dict[str, Any]], known: dict[str, dict[str, Any]] | None) -> list[dict[str, Any]]:
    """The board rows with DHL's word on DHL parcels. A new list; input rows are not changed."""
    if not known:
        return rows
    out: list[dict[str, Any]] = []
    for r in rows:
        parcel = r.get("row_kind") in ("tracking", "shipment") and is_dhl(r.get("carrier_name"))
        ans = known.get(norm(r.get("tracking_number"))) if parcel else None
        if ans is None:
            out.append(r)
            continue
        r2 = dict(r)
        apply_answer(r2, ans)
        out.append(r2)
    return out


def apply_answer(r: dict[str, Any], ans: dict[str, Any]) -> None:
    """DHL's answer on one DHL parcel (the same rules as fedex.apply_answer): a parcel already delivered by any
    evidence stays delivered, and a number DHL does not know keeps Shopify's data."""
    r["dhl"] = fedex.summary(ans)
    if not ans.get("found") or (r.get("status") or "").lower() == "delivered":
        return
    code = str(ans.get("code") or "")
    r["status"] = ans.get("status") or "pending"
    r["raw_status"] = RAW.get("returned" if ans.get("status") == "returned" else code, f"DHL_{code.upper()}" if code else "DHL")
    r["source"] = SOURCE
    r["last_scan_at"] = ans.get("last_event_at")
    r["last_scan_text"] = ans.get("last_event_text") or ans.get("status_text") or r.get("last_scan_text")
    r["last_scan_place"] = place_text(ans.get("last_event_city"), None, ans.get("last_event_country")) or None
    r["last_check_ok_at"] = ans.get("checked_at")
    if ans.get("status") == "delivered":
        r["delivered_at"] = ans.get("delivered_at")
    if ans.get("eta"):
        r["eta"] = ans["eta"]


# ------------------------------------------------------------------------------ the background check
_stop = threading.Event()
_thread: threading.Thread | None = None


def _loop() -> None:
    if _stop.wait(START_DELAY_SECONDS):
        return
    while not _stop.is_set():
        every = dhl_config().check_minutes * 60
        last = fedex._last_attempt(SOURCE)
        wait = (last.timestamp() + every - time.time()) if last else 0.0
        if wait > 0:
            if _stop.wait(min(wait, 600)):
                return
            continue
        try:
            res = check(TRIGGER_JOB, skip_if_checked_within=every / 2)
            if res["state"] in ("ok", "skipped"):
                from . import board
                board.apply_dhl(load())
            else:
                log.warning("DHL check %s: %s", res["state"], res["error"])
        except Exception:  # never let the thread die
            log.exception("DHL check crashed")
        if _stop.wait(max(600, min(every, 3600))):
            return


def start() -> bool:
    """Start the background check (one thread per process). Off without DHL_API_KEY, without Supabase, with
    DHL_CHECK_MINUTES=0, or on the new database unless NEW_DB_FLOWMERCE_FILLS lists "dhl"."""
    global _thread
    cfg = dhl_config()
    if (not cfg.configured or cfg.check_minutes <= 0 or not shipping_config().configured
            or (_thread and _thread.is_alive())):
        return False
    if filled_elsewhere():
        log.info("DHL check not started: %s", NOT_FILLED)
        return False
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="dhl-check", daemon=True)
    _thread.start()
    log.info("DHL: checking open DHL parcels every %s minutes (at most %s a day)", cfg.check_minutes, cfg.daily_calls)
    return True


def stop() -> None:
    _stop.set()

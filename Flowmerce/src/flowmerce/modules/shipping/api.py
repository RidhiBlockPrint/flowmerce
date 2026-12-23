"""Shipping routes, mounted under /api/shipping. Every route checks the same `view` permission as the rest of
Flowmerce; writes (refresh, team mark) are recorded in the shared audit log.

Supabase problems become HTTP 503 with a `code` (not_configured, schema_missing, permission_denied,
connection_failed) so the page can explain what to do. /summary never fails: it reports the state instead,
so a Shipping outage cannot break Home.

Gifts to creators (owner, 22 Dec 2026) are read apart from customers' orders (instagram/gift_shipping.py) and only
while INSTAGRAM_GIFT_AMAZON is on: /gifts fails loudly, and /find keeps the customers' orders it found and answers
`gifts: null` when the gifts cannot be read, with the reason in the log."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Body, Request, Response

from ..instagram import gift_shipping
from ..instagram.config import gift_amazon_on
from ..seo.audit import audit
from ..seo.auth import require_perm
from ..seo.permissions import can
from ..seo.util import HttpError
from . import board, dhl, fedex, mcf_send, mcf_sync, order_stock, production, service
from .config import is_new_db, mcf_page_on, mcf_send_on, order_journey_on, production_page_on
from .supabase import SupabaseError, client

_BODY: Any = Body(default={})
shipping = APIRouter(prefix="/api/shipping")

_STATUS_FOR = {
    "not_configured": 503,
    "schema_missing": 503,
    "permission_denied": 503,
    "connection_failed": 503,
    "bad_request": 400,
    "not_found": 404,
    "error": 502,
}


def _fail(e: SupabaseError) -> HttpError:
    return HttpError(_STATUS_FOR.get(e.state, 502), e.message, e.state)


# ------------------------------------------------------------------------------- the Shipping page (board.py)
# Every read answers 200 with a `source` block. When Supabase can not be read, source.state says why
# (not_configured, connection_failed, permission_denied, schema_mismatch) and the data fields are absent: never zero.
_SOURCE_STATE = {
    "not_configured": "not_configured",
    "schema_missing": "schema_mismatch",
    "permission_denied": "permission_denied",
    "connection_failed": "connection_failed",
}


def _unavailable(brand: str, e: SupabaseError) -> dict[str, Any]:
    state = _SOURCE_STATE.get(e.state, "connection_failed")
    reason = e.message
    if e.state == "schema_missing":
        reason = (
            "The view ops.flow_board is missing or out of date. Run supabase/107_flow_board.sql in the Supabase "
            "SQL editor, then reload this page."
        )
    return {
        "brand": brand,
        "scope": brand,
        "source": {"state": state, "reason": reason, "asOf": None, "parts": {}},
        "notConfigured": [],
    }


def _dataset(brand: str, refresh: bool = False) -> board.Dataset:
    return board.dataset(brand, refresh=refresh)


def _int(v: str, default: int, low: int = 0, high: int = 10_000) -> int:
    try:
        return max(low, min(high, int(v)))
    except TypeError, ValueError:
        return default


@shipping.get("/summary")
def summary(request: Request, brand: str = "all") -> dict[str, Any]:
    require_perm(request, "view")
    try:
        ds = _dataset(brand)
    except SupabaseError as e:
        return _unavailable(brand, e)
    return board.envelope(ds, **board.summary(ds))


@shipping.get("/shipments")
def shipments(
    request: Request,
    brand: str = "all",
    q: str = "",
    carrier: str = "",
    cat: str = "",
    status: str = "",
    days: str = "",
    sort: str = "priority",
    page: str = "0",
    size: str = "25",
    channel: str = "",
) -> dict[str, Any]:
    require_perm(request, "view")
    try:
        ds = _dataset(brand)
    except SupabaseError as e:
        return {**_unavailable(brand, e), "total": None, "rows": None}
    return board.envelope(
        ds,
        **board.list_rows(
            ds,
            page=_int(page, 0),
            size=_int(size, 25, 1, 200),
            q=q[:100],
            carrier=carrier[:80],
            cat=cat[:20],
            status=status[:40],
            days=_int(days, 0, 0, 3650),
            sort=sort,
            channel=channel[:20],
        ),
    )


@shipping.get("/shipments/{order}")
def shipment(request: Request, order: str, brand: str = "all") -> dict[str, Any]:
    require_perm(request, "view")
    try:
        ds = _dataset(brand)
        d = board.order_detail(ds, order[:60])
        # not dispatched yet: the same panel (owner, 12 Dec 2026)
        if d is None and order_journey_on():
            d = board.unsent_detail(ds, order[:60])
    except SupabaseError as e:
        raise _fail(e) from None
    if d is None:
        raise HttpError(404, "No shipment found for that order.", "not_found")
    return board.envelope(ds, **_with_story(ds, d))


def _with_story(ds: board.Dataset, d: dict[str, Any]) -> dict[str, Any]:
    """The order panel with the order's whole journey while the order desk is on (owner, 12 Dec 2026), and its items'
    stock only while the order is accepted but not in production yet (production.not_started) and the team has not
    closed it. Both the panel's read and its saves answer with them, so a save never drops them from the screen."""
    if not order_journey_on():
        return d
    steps = _production_steps()
    story = production.with_parcels(_order_story(ds, d, steps), d.get("packages") or [])
    if not _wants_stock(story, d):
        return {**d, "journey": story}
    if steps is None:  # every waiting order would look not started
        logging.getLogger(__name__).warning(
            "shipping: no Stock card for order %s: the ERP production steps could not be read",
            d["order"],
        )
        return {**d, "journey": story}
    store = board.BRAND_STORE.get(d.get("brand") or "", "")
    return {**d, "journey": story, "stock": _read_order_stock(store, d["order"])}


def _wants_stock(story: dict[str, Any] | None, d: dict[str, Any]) -> bool:
    """Whether the order panel shows the Stock card: a waiting order not started in production, not closed by the team
    (Cancelled, Refunded, Moved). Other orders send no stock read. Without the ERP's steps (_with_story) every order
    would look not started, so then no order shows it."""
    closed = ((d.get("annotation") or {}).get("production") or {}).get("closes")
    return story is not None and production.not_started(story) and not closed


def _order_story(
    ds: board.Dataset, d: dict[str, Any], steps: dict[tuple[str, str], dict[str, Any]] | None
) -> dict[str, Any] | None:
    """The order's whole journey for its panel, from the order's own brand's rows and the ERP's `steps`."""
    stores = board.brand_stores(d.get("brand") or ds.brand)
    parts = [
        r
        for r in production.board_rows(ds.snap, stores)
        if (r.get("order_name") or str(r.get("order_id") or "")) == d["order"]
    ]
    sent = production.sent_by_board(ds.snap.stock_orders)
    return production.order_story(parts, ds.now, sent, steps)


ORDER_STOCK_MAX_LINES = 200  # more items than any real order has; the read stays one small page


def _read_order_stock(store: str, order: str) -> dict[str, Any] | None:
    """The stock card of one order (order_stock.stock_card) from the view flowmerce.order_stock, one request. A quiet
    fallback: None when the view cannot be read (not created yet, or Supabase down), and the reason goes to the log."""
    if not store:
        return None
    params = [
        ("select", order_stock.COLUMNS),
        ("store", f"eq.{store}"),
        ("order_name", f"eq.{order}"),
    ]
    try:
        rows = client().select("order_stock", params, limit=ORDER_STOCK_MAX_LINES).rows
    except SupabaseError as e:
        logging.getLogger(__name__).warning(
            "shipping: stock of order %s %s not read (%s): %s", store, order, e.state, e.message
        )
        return None
    return order_stock.stock_card(rows)


@shipping.get("/find")
def find(request: Request, q: str = "", brand: str = "all") -> dict[str, Any]:
    """The Overview's order search (owner, 12 Dec 2026): orders whose number or tracking number holds the text, with
    where each is now. Off with SHIPPING_ORDER_JOURNEY."""
    require_perm(request, "view")
    if not order_journey_on():
        return {"brand": brand, "scope": brand, "enabled": False, "orders": []}
    try:
        ds = _dataset(brand)
    except SupabaseError as e:
        return {**_unavailable(brand, e), "enabled": True, "orders": None}
    return board.envelope(
        ds, enabled=True, orders=board.find_orders(ds, q[:60]), gifts=_found_gifts(brand, q[:60])
    )


def _found_gifts(brand: str, q: str) -> list[dict[str, Any]] | None:
    """The gifts to creators the order search finds, apart from customers' orders; None when they cannot be read."""
    if not gift_amazon_on() or sum(c.isalnum() for c in q) < board.FIND_MIN_CHARS:
        return []
    try:
        return gift_shipping.find_gifts(brand, q, board.FIND_LIMIT)
    except SupabaseError as e:
        logging.getLogger(__name__).warning("shipping: gifts not searched (%s)", e.state)
        return None


@shipping.get("/gifts")
def gift_items(
    request: Request, brand: str = "all", q: str = "", page: str = "0"
) -> dict[str, Any]:
    """Shipments > Gift items (owner, 22 Dec 2026): the gifts to creators Amazon is sending, never mixed with
    customers' orders. Answers enabled=false while INSTAGRAM_GIFT_AMAZON is off."""
    require_perm(request, "view")
    if not gift_amazon_on():
        return {"enabled": False, "gifts": [], "total": 0}
    board.brand_stores(brand)  # refuses an unknown brand
    try:
        return {"enabled": True, **gift_shipping.gift_items_page(brand, q[:100], _int(page, 0))}
    except SupabaseError as e:
        raise _fail(e) from None


@shipping.post("/shipments/{order}/note")
def order_note(
    request: Request, order: str, brand: str = "all", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    user = require_perm(request, "view")
    action = body["action"] if isinstance(body.get("action"), str) else ""
    text = body["text"] if isinstance(body.get("text"), str) else ""
    try:
        ds = _dataset(brand)
    except SupabaseError as e:
        raise _fail(e) from None
    ref = body["ref"] if isinstance(body.get("ref"), str) else ""
    _refuse_while_desk_off(ds, order[:60], action)
    d = board.annotate(
        ds, order[:60], action, text, str(user.get("name") or user.get("email") or "team"), ref
    )
    audit(
        user,
        f"shipping.order_{action}",
        "order",
        order[:60],
        d.get("brand") or "",
        summary=f"Shipping: {action}{' ' + text.strip().lower()[:12] if action == 'outcome' else ''} on order {order[:60]}",
        details={"has_text": bool(text.strip())},
    )
    return board.envelope(ds, **_with_story(ds, d))


def _refuse_while_desk_off(ds: board.Dataset, order: str, action: str) -> None:
    """With SHIPPING_ORDER_JOURNEY off the save route answers as before 12 Dec 2026: no production actions, and only
    orders the board tracks can be noted."""
    if order_journey_on():
        return
    if board.order_detail(ds, order) is None:
        raise HttpError(404, "No shipment found for that order.", "not_found")
    if action in ("production", "clear_production"):
        raise HttpError(400, "Unknown action.", "bad_request")


@shipping.get("/analytics")
def analytics(request: Request, brand: str = "all", period: str = "30") -> dict[str, Any]:
    require_perm(request, "view")
    try:
        ds = _dataset(brand)
    except SupabaseError as e:
        return {**_unavailable(brand, e), "kpis": None}
    return board.envelope(ds, **board.analytics(ds, 90 if period == "90" else 30))


@shipping.get("/checks")
def checks(request: Request, brand: str = "all") -> dict[str, Any]:
    require_perm(request, "view")
    try:
        ds = _dataset(brand)
    except SupabaseError as e:
        return {**_unavailable(brand, e), "exceptions": None, "reshipped": None}
    return board.envelope(ds, **board.checks(ds))


@shipping.get("/overview")
def overview(request: Request, brand: str = "all") -> dict[str, Any]:
    """The Overview tab's three reads in one request: /summary, /checks and /analytics (30 days), each exactly as
    its own route answers it. The orders are read once for all three, and the page waits for one answer, not three
    (the hosted server is small, so separate requests queue behind each other)."""
    require_perm(request, "view")
    try:
        ds = _dataset(brand)
    except SupabaseError as e:
        down = _unavailable(brand, e)
        return {
            "summary": down,
            "checks": {**down, "exceptions": None, "reshipped": None},
            "analytics": {**down, "kpis": None},
        }
    return {
        "summary": board.envelope(ds, **board.summary(ds)),
        "checks": board.envelope(ds, **board.checks(ds)),
        "analytics": board.envelope(ds, **board.analytics(ds, 30)),
    }


@shipping.get("/production")
def production_orders(request: Request, brand: str = "all") -> dict[str, Any]:
    """The In production page (owner, 7 Dec 2026): orders not dispatched yet, by days waiting, each with its journey
    and its production step. One request: the board already loaded for the other Shipping pages, plus one read of
    the ERP's production steps. Answers enabled=false while SHIPPING_PRODUCTION_PAGE is off."""
    require_perm(request, "view")
    if not production_page_on():
        return {"brand": brand, "scope": brand, "enabled": False}
    try:
        ds = _dataset(brand)
    except SupabaseError as e:
        return {**_unavailable(brand, e), "enabled": True, "orders": None}
    rows = production.board_rows(ds.snap, board.brand_stores(brand))
    sent = production.sent_by_board(ds.snap.stock_orders)
    steps = _production_steps()
    desk = order_journey_on()  # the team's actions and stage filters (owner, 12 Dec 2026)
    listed = production.production_board(rows, ds.now, sent, steps, ds.marks if desk else None)
    return board.envelope(ds, enabled=True, desk=desk, **listed)


# The ERP's production steps are kept for a few minutes (owner, 7 Dec 2026): the view is worked out by the database on
# every read (about 1,900 rows on 7 Dec), which took the page from 0.2-0.5 s to up to 1 s. One copy for both brands,
# under 1 MB; a failed read is not kept, so the next request tries again. Steps change a few times a day, so five
# minutes late is fine.
STEPS_KEEP_SECONDS = 300
_steps_kept: dict[str, Any] = {"at": None, "steps": None}
_steps_lock = threading.Lock()


def _production_steps(
    clock: Callable[[], float] = time.monotonic,
) -> dict[tuple[str, str], dict[str, Any]] | None:
    """The ERP's production step of every order (both brands), read at most once every STEPS_KEEP_SECONDS; None when
    the ERP view cannot be read."""
    with _steps_lock:
        at = _steps_kept["at"]
        if at is not None and clock() - at < STEPS_KEEP_SECONDS:
            return _steps_kept["steps"]  # type: ignore[no-any-return]
        steps = _read_production_steps()
        if steps is not None:
            _steps_kept.update(at=clock(), steps=steps)
        return steps


def forget_production_steps() -> None:
    """Drop the kept steps, so the next request reads the ERP again."""
    with _steps_lock:
        _steps_kept.update(at=None, steps=None)


def _read_production_steps() -> dict[tuple[str, str], dict[str, Any]] | None:
    """Every order's step from the ERP view flowmerce.order_production_stage. A quiet fallback: when the view cannot
    be read the page shows its orders without steps, and the reason goes to the log."""
    params = [
        ("select", production.STEP_COLUMNS),
        ("order", "store.asc,order_id.asc,erp_order_no.asc"),
    ]
    rows: list[dict[str, Any]] = []
    try:
        while True:  # Supabase answers at most 1000 rows a page
            page = (
                client().select("order_production_stage", params, offset=len(rows), limit=1000).rows
            )
            rows += page
            if len(page) < 1000:
                return production.steps_by_order(rows)
    except SupabaseError as e:
        logging.getLogger(__name__).warning(
            "shipping: production steps not read (%s): %s", e.state, e.message
        )
        return None


@shipping.get("/export/{kind}")
def export_kind(
    request: Request,
    kind: str,
    brand: str = "all",
    q: str = "",
    carrier: str = "",
    cat: str = "",
    status: str = "",
    days: str = "",
    sort: str = "priority",
    channel: str = "",
) -> Response:
    user = require_perm(request, "view")
    try:
        ds = _dataset(brand)
    except SupabaseError as e:
        raise _fail(e) from None
    if kind == "shipments":
        rows = board.select_rows(
            ds,
            q=q[:100],
            carrier=carrier[:80],
            cat=cat[:20],
            status=status[:40],
            days=_int(days, 0, 0, 3650),
            sort=sort,
            channel=channel[:20],
        )
        body, n, name = board.csv_shipments(rows), len(rows), "shipments.csv"
    elif kind == "escalation":
        (body, n), name = board.csv_escalation(ds), "escalation-list.csv"
    elif kind == "health":
        (body, n), name = board.csv_health(ds), "shipping-health.csv"
    else:
        raise HttpError(404, "Unknown export.", "not_found")
    audit(
        user,
        "shipping.export",
        "shipping",
        kind,
        "" if brand == "all" else brand,
        summary=f"{n} rows",
    )
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )


@shipping.get("/import/sample")
def import_sample(request: Request, brand: str = "all") -> dict[str, Any]:
    require_perm(request, "view")
    try:
        ds = _dataset(brand)
    except SupabaseError as e:
        raise _fail(e) from None
    return {"text": board.sample_sheet(ds), "carriers": board.import_carriers(ds)}


@shipping.post("/import/preview")
def import_preview(
    request: Request, brand: str = "all", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    require_perm(request, "view")
    text = body.get("text")
    if not isinstance(text, str):
        raise HttpError(400, "Send the sheet as text.", "bad_request")
    try:
        ds = _dataset(brand)
    except SupabaseError as e:
        raise _fail(e) from None
    return board.envelope(ds, **board.preview_import(ds, text))


@shipping.get("/parcel/{tracking_id}")
def parcel(request: Request, tracking_id: str) -> dict[str, Any]:
    """One parcel by its tracking id (the earlier detail view)."""
    require_perm(request, "view")
    try:
        d = service.shipment_detail(tracking_id)
    except SupabaseError as e:
        raise _fail(e) from None
    if d is None:
        raise HttpError(404, "Shipment not found.", "not_found")
    return d


@shipping.post("/shipments/{tracking_id}/mark")
def mark(request: Request, tracking_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    user = require_perm(request, "view")
    mark_ = body.get("mark") if isinstance(body.get("mark"), str) else None
    note = body.get("note") if isinstance(body.get("note"), str) else None
    try:
        res = service.set_mark(tracking_id, mark_, note, user["email"])
        board.apply_mark(tracking_id, mark_)
    except SupabaseError as e:
        raise _fail(e) from None
    audit(
        user,
        "shipping.team_mark",
        "tracking_number",
        tracking_id,
        summary=f"Team mark {mark_ or ('(note)' if (note or '').strip() else 'cleared')}",
        details={"mark": mark_, "has_note": bool(note)},
    )
    return res


@shipping.get("/diagnostics")
def diagnostics(
    request: Request, brand: str = "all", problem: str = "", page: str = "1", size: str = "25"
) -> dict[str, Any]:
    require_perm(request, "view")
    try:
        return service.diagnostics(brand, problem, page, size)
    except SupabaseError as e:
        raise _fail(e) from None


@shipping.get("/carriers")
def carriers(request: Request, brand: str = "all") -> dict[str, Any]:
    require_perm(request, "view")
    try:
        return service.carriers(brand)
    except SupabaseError as e:
        raise _fail(e) from None


@shipping.post("/refresh")
def refresh(request: Request) -> dict[str, Any]:
    user = require_perm(request, "view")
    try:
        res = service.refresh(user["email"])
        forget_production_steps()  # and the ERP's production steps are read again
        try:
            board.snapshot(force=True)  # the person pressing Refresh sees the new figures at once
        except SupabaseError:
            board.forget()
    except SupabaseError as e:
        audit(user, "shipping.refresh_failed", "sync_run", summary=e.message[:200])
        raise _fail(e) from None
    shared = (res.get("result") or {}).get(
        "mode"
    ) == "sync_jobs"  # new database: the shared Shopify sync was asked
    audit(
        user,
        "shipping.refresh",
        "sync_run",
        str((res.get("result") or {}).get("run_id", "")),
        summary="Asked the shared Shopify sync to run now"
        if shared
        else "Refreshed shipping data from the Shopify orders in Supabase",
        details=res.get("result"),
    )
    return res


# ------------------------------------------------------------------------------- Send to Amazon (MCF), mcf_send.py
# The page and its reads are behind SHIPPING_MCF_PAGE; the Send (a real order, Amazon charges its fee) is also behind
# SHIPPING_MCF_SEND and the admin-only "shipping:mcf_send" permission, with confirm: true in the body.
def _mcf_client() -> Any:
    if not mcf_page_on():
        raise HttpError(404, "Send to Amazon is switched off (SHIPPING_MCF_PAGE).", "switched_off")
    c = client()
    if not is_new_db(c):
        raise HttpError(409, "Send to Amazon needs the new database (SHIPPING_SCHEMA=flowmerce).", "old_database")
    return c


def _text(body: dict[str, Any], key: str) -> str:
    v = body.get(key)
    return v if isinstance(v, str) else ""


def _mcf_target(body: dict[str, Any]) -> tuple[str, str]:
    store, order = _text(body, "store"), _text(body, "order")
    if store not in board.STORE_BRAND or not order.strip():
        raise HttpError(400, "Choose a store and an order.", "bad_request")
    return store, order.strip()[:40]


@shipping.get("/mcf")
def mcf_list(request: Request, brand: str = "all") -> dict[str, Any]:
    """Open Shopify orders with what Amazon's stock can ship, and every recent MCF order with its tracking flag."""
    user = require_perm(request, "view")
    if not mcf_page_on():
        return {"enabled": False}
    try:
        c = _mcf_client()
        src = mcf_send.read_sources(c, brand, datetime.now(UTC))
    except SupabaseError as e:
        raise _fail(e) from None
    out = mcf_send.build_list(src, datetime.now(UTC), mcf_send.accounts(), mcf_send.recent_sends())
    return {**out, "enabled": True, "brand": brand, "sendOn": mcf_send_on(),
            "canSend": mcf_send_on() and can(user["role"], "shipping:mcf_send")}


@shipping.post("/mcf/preview")
def mcf_preview(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Amazon's fee and arrival dates for each speed. Creates nothing at Amazon and changes nothing in Shopify."""
    require_perm(request, "view")
    store, order = _mcf_target(body)
    try:
        return mcf_send.preview(_mcf_client(), store, order)
    except SupabaseError as e:
        raise _fail(e) from None


@shipping.post("/mcf/send")
def mcf_create(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Creates the MCF order at Amazon. Admin only, switch on, typed confirm."""
    user = require_perm(request, "shipping:mcf_send")
    if not mcf_send_on():
        raise HttpError(403, "Sending to Amazon is switched off (SHIPPING_MCF_SEND).", "switched_off")
    if body.get("confirm") is not True:
        raise HttpError(400, "Confirm the send first.", "confirm_needed")
    store, order = _mcf_target(body)
    speed, comment = _text(body, "speed"), _text(body, "comment")
    try:
        res = mcf_send.send(_mcf_client(), store, order, speed, comment, allow_part=body.get("allowPart") is True)
    except HttpError as e:
        audit(user, "shipping.mcf_send_failed", "order", order, board.STORE_BRAND.get(store, ""),
              summary=f"MCF send of {order} refused: {mcf_send.reason_to_store(e)}")
        raise
    except SupabaseError as e:
        raise _fail(e) from None
    audit(user, "shipping.mcf_send" if res["state"] == "sent" else "shipping.mcf_send_repeat", "order", order,
          board.STORE_BRAND.get(store, ""),
          summary=f"MCF {res['state'].replace('_', ' ')}: {order} as {res['mcfId']} ({res.get('speed') or '-'})",
          details={"mcf_id": res["mcfId"], "speed": res.get("speed"), "items": res.get("items"), "of": res.get("of")})
    return res


@shipping.get("/mcf/track")
def mcf_track(request: Request, store: str = "", id: str = "") -> dict[str, Any]:  # noqa: A002 - the query name
    """Amazon's live status and scans for one MCF order."""
    require_perm(request, "view")
    _mcf_client()
    return mcf_send.track(store, id)


@shipping.post("/amazon-mcf/sync")
def amazon_mcf_sync(request: Request) -> dict[str, Any]:
    """Copy the Amazon MCF tracking sheet into Supabase now (the same copy that runs daily at 09:00 IST)."""
    user = require_perm(request, "view")
    try:
        res = mcf_sync.sync(user["email"])
    except SupabaseError as e:
        audit(user, "shipping.amazon_mcf_sync_failed", "sync_run", summary=e.message[:200])
        raise _fail(e) from None
    if res["state"] == "ok":
        try:
            board.snapshot(force=True)
        except SupabaseError:
            board.forget()
    audit(
        user,
        "shipping.amazon_mcf_sync" if res["state"] == "ok" else "shipping.amazon_mcf_sync_failed",
        "sync_run",
        summary=f"Copied {res['rows']} rows from the MCF sheet"
        if res["state"] == "ok"
        else (res.get("error") or "")[:200],
    )
    return res


@shipping.post("/fedex/check")
def fedex_check(request: Request) -> dict[str, Any]:
    """Ask FedEx now about every open FedEx parcel (the same check that runs every hour)."""
    user = require_perm(request, "view")
    try:
        res = fedex.check(user["email"])
    except SupabaseError as e:
        audit(user, "shipping.fedex_check_failed", "sync_run", summary=e.message[:200])
        raise _fail(e) from None
    if res["state"] == "ok":
        board.apply_fedex(fedex.load())
    ok = res["state"] == "ok"
    audit(
        user,
        "shipping.fedex_check" if ok else "shipping.fedex_check_failed",
        "sync_run",
        summary=(
            f"Asked FedEx about {res['asked']} parcels, saved {res['saved']} answers"
            if ok
            else (res.get("error") or res["state"])[:200]
        ),
    )
    return res


@shipping.post("/dhl/check")
def dhl_check(request: Request) -> dict[str, Any]:
    """Ask DHL now about the open DHL parcels (the same check that runs every 2 hours; it shares DHL's daily limit)."""
    user = require_perm(request, "view")
    try:
        res = dhl.check(user["email"])
    except SupabaseError as e:
        audit(user, "shipping.dhl_check_failed", "sync_run", summary=e.message[:200])
        raise _fail(e) from None
    if res["state"] == "ok":
        board.apply_dhl(dhl.load())
    ok = res["state"] == "ok"
    audit(
        user,
        "shipping.dhl_check" if ok else "shipping.dhl_check_failed",
        "sync_run",
        summary=(
            f"Asked DHL about {res['asked']} parcels, saved {res['saved']} answers"
            if ok
            else (res.get("error") or res["state"])[:200]
        ),
    )
    return res


@shipping.get("/export.csv")
def export(
    request: Request,
    brand: str = "all",
    q: str = "",
    status: str = "",
    band: str = "",
    carrier: str = "",
    view: str = "open",
    flag: str = "",
) -> Response:
    user = require_perm(request, "view")
    try:
        body = service.export_csv(brand, q, status, band, carrier, view, flag)
    except SupabaseError as e:
        raise _fail(e) from None
    audit(
        user,
        "shipping.export",
        "shipment_list",
        summary="Exported shipments CSV",
        details={"view": view, "flag": flag, "band": band, "status": status},
    )
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="flowmerce-shipments.csv"'},
    )

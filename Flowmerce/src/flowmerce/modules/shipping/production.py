"""In production: orders placed but not dispatched yet, grouped by how long they have waited (owner, 7 Dec 2026).

A page beside the shipping sections. It reads the board snapshot the Shipping page already loads (no extra database
read), with Amazon's own MCF data laid over it exactly as the board does, and never changes which section a dispatched
parcel is in.

Rules (owner, 7 Dec 2026):
  * Listed: an order with nothing dispatched (also when Amazon cancelled or cannot ship its request); an order with a
    request at Amazon (MCF) that Amazon has not shipped yet (stage "With Amazon"); an order Shopify shows partly
    fulfilled, tagged "Partially shipped". The partly shipped order's sent parcel stays in the shipping sections as
    well: the owner's chosen exception to one place per order.
  * Left out: cancelled orders; refunded and partly refunded orders (partly refunded counts as refunded, owner 5 Dec);
    orders the board counts as sent from Amazon instead (out-of-stock note, Amazon MCF location: owner 2 Dec); a partly
    fulfilled order whose other part Amazon has shipped (split order, 5 Dec). A part sent by hand from Shop location
    says nothing about the rest of the order, so such an order stays listed.
  * Days waiting: whole calendar days in India time (owner's choice, 7 Dec 2026, for both brands) between the day the order was placed and today (placed today is
    day 0). Groups: 0-4, 5-8, 9-12, 13+ days. The database lists orders with nothing sent for 60 days only; partly
    shipped orders are listed at any age.

Production step (phase 2, owner 7 Dec 2026): where the order is in making, from the ERP view
flowmerce.order_production_stage (new-database-sql/shipping_production_stage.sql): the step of its slowest line
(planned, fabric ready, cutting, stitching, QC, press, ready) and the board's "Need from printer" / "OOS" flags. An
order the ERP has no lines for shows no step.

Errors: nothing here writes or fails loudly. When the snapshot cannot be read, the route reports the source state as
every Shipping read does. An order without a placed date is left out and counted in `undated`, never shown as day 0.
When the ERP view cannot be read, the route passes no steps: the page shows the orders without them and says so.

Order desk (owner, 12 Dec 2026), only with SHIPPING_ORDER_JOURNEY on: stage filters (FILTERS), "Received, not started"
(not in the ERP yet, or only planned), Ready 2+ days not sent (READY_LATE_DAYS, India calendar days), the team's
Cancelled / Refunded / Moved / On hold (board.PRODUCTION_OUTCOMES: the first three move the order to `closed`, On hold
keeps it listed) and the order's whole journey (order_story). Errors for the desk:
  * Loud: saving a team action (unknown action 400, Moved or On hold without a reason 400, unknown order 404, one order
    number on both brands 409); the screen shows the message and keeps what was typed.
  * Quiet: ERP steps not read, as above (the step filters and "Not started" then count nothing, rather than claim every
    order; the reason is logged where the steps are read, api._read_production_steps). Search: when the snapshot cannot be
    read, /find answers `orders: None` and the screen says the search is unavailable.
  * Log only: nothing extra; Shopify is never written.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from . import amazon_mcf
from .board import (
    IST,
    STORE_BRAND,
    Snapshot,
    iso,
    link_aftn,
    order_facts,
    production_outcome,
    shopify_url,
    ts,
)

UNSENT_WINDOW_DAYS = (
    60  # flow_board lists orders with nothing sent for 60 days after they were placed
)
# (key, label, first day, last day); None: no upper end
GROUPS: tuple[tuple[str, str, int, int | None], ...] = (
    ("0_4", "0-4 days", 0, 4),
    ("5_8", "5-8 days", 5, 8),
    ("9_12", "9-12 days", 9, 12),
    ("13_plus", "13+ days", 13, None),
)
STAGES = {"not_sent": "Not dispatched", "with_amazon": "With Amazon"}
REFUNDED = ("REFUNDED", "PARTIALLY_REFUNDED")
SENT_KINDS = ("tracking", "shipment")
PARCEL_KEYS = ("dispatched", "scan", "delivered")  # the journey lines one parcel adds
# why the board counts an order as sent from Amazon instead (board._stock_orders): out-of-stock note, Amazon MCF
# location. "shop" (a part handed over from Shop location) is not here: the rest of the order may still be in making.
SENT_BY_BOARD = ("note", "amazon")
AMAZON_SHIPPED = re.compile(r"shipped|complete", re.I)  # the words flow_board reads as shipped
AMAZON_WAITING = re.compile(
    r"received|planning|processing|pending|hold", re.I
)  # Amazon has the request, not shipped
AMAZON_CLOSED = re.compile(r"cancel|invalid|unfulfillable", re.I)  # a request Amazon will not ship
# the ERP's production steps, in order (flowmerce.order_production_stage.stage)
STEPS = {
    "no_step": "Nothing recorded yet",
    "planned": "Planned",
    "fabric_ready": "Fabric ready",
    "cutting": "Cutting",
    "stitching": "Stitching",
    "qc": "QC",
    "press": "Press",
    "ready": "Ready, handed to shop",
}
STEP_COLUMNS = "store,order_id,erp_order_no,stage,stage_rank,stage_at,lines,lines_ready,waiting_for_printer,out_of_stock"
READY_LATE_DAYS = 2  # ready in the ERP this many calendar days and still not dispatched: flagged (owner, 12 Dec 2026)
# the page's stage filters (owner, 12 Dec 2026), in the order they are shown. "not_started": received but not in
# production yet, i.e. the ERP has no items for it or has only planned it.
FILTERS = (
    ("not_started", "Not started"),
    ("fabric_ready", "Fabric ready"),
    ("cutting", "Cutting"),
    ("stitching", "Stitching"),
    ("qc", "QC"),
    ("press", "Press"),
    ("ready", "Ready"),
    ("ready_late", f"Ready {READY_LATE_DAYS}+ days, not sent"),
    ("with_amazon", "With Amazon"),
    ("printer", "Waiting for printer"),
    ("out_of_stock", "Out of stock"),
    ("on_hold", "On hold"),
)


def board_rows(snap: Snapshot, stores: tuple[str, ...]) -> list[dict[str, Any]]:
    """The snapshot rows of these stores with Amazon's own MCF data laid over them: Amazon's word replaces the team's MCF
    note (shipped, cancelled, unfulfillable). Unlike board.build it does not merge an Amazon hand-off into one parcel
    or lay the FedEx / DHL reads over the rows, so the order panel's journey takes its parcel lines from the panel's own
    parcels instead (with_parcels)."""
    scoped = [r for r in snap.rows if r.get("store") in stores]
    return amazon_mcf.overlay(scoped, link_aftn(snap.mcf, scoped, order_facts(snap.stock_orders)))


def sent_by_board(stock_orders: dict[int, str] | None) -> set[int]:
    """Order ids the board counts as sent from Amazon instead (owner, 2 Dec 2026)."""
    return {
        oid
        for oid, why in (stock_orders or {}).items()
        if (why or "").split("|")[0] in SENT_BY_BOARD
    }


def steps_by_order(rows: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    """The ERP view's rows by (store, Shopify order id), the same key the board's orders have. One Shopify order can
    have more than one ERP row (two ERP order numbers): it is at the slowest one's step, with every row's items and
    flags."""
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for r in rows:
        if r.get("order_id") is None:
            continue
        key = (r.get("store") or "", str(r["order_id"]))
        out[key] = _merged(out[key], r) if key in out else r
    return out


def _merged(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Two ERP rows of one order as one: the slowest step (at the same step, the one there longest), all items,
    either flag."""
    slow = min(a, b, key=lambda r: (int(r.get("stage_rank") or 0), r.get("stage_at") or "~"))
    return {
        **slow,
        "lines": int(a.get("lines") or 0) + int(b.get("lines") or 0),
        "lines_ready": int(a.get("lines_ready") or 0) + int(b.get("lines_ready") or 0),
        "waiting_for_printer": bool(a.get("waiting_for_printer") or b.get("waiting_for_printer")),
        "out_of_stock": bool(a.get("out_of_stock") or b.get("out_of_stock")),
    }


def production_board(
    rows: list[dict[str, Any]],
    now: datetime,
    sent: set[int] | None = None,
    steps: dict[tuple[str, str], dict[str, Any]] | None = None,
    marks: dict[tuple[str, int], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Every order waiting to be dispatched, longest waiting first, with the number of orders in each group and each
    stage filter. `rows` are board_rows(); `sent` the order ids the board counts as sent (sent_by_board); `steps` the
    ERP's production steps (steps_by_order), None when they could not be read; `marks` the team's order marks. An
    order the team marked Cancelled, Refunded or Moved leaves the list for `closed` (owner, 12 Dec 2026)."""
    listed: list[dict[str, Any]] = []
    closed: list[dict[str, Any]] = []
    undated = 0
    for parts in _orders(rows).values():
        stage = _stage(parts, sent or set())
        if stage is None:
            continue
        placed = ts(parts[0].get("placed_at"))
        if placed is None:
            undated += 1
            continue
        row = _order_row(parts, placed, days_waiting(placed, now), stage)
        row = with_step(row, (steps or {}).get(_key(parts[0])))
        team = production_outcome(_mark(marks, parts[0]))
        row = {**row, "team": team, "filters": filters_of(row, team, now, steps is not None)}
        (closed if team and team["closes"] else listed).append(row)
    listed.sort(key=lambda r: (-r["days"], r["brand"], r["order"]))
    closed.sort(key=lambda r: r["team"]["at"] or "", reverse=True)
    return {
        "filters": [
            {"key": k, "label": label, "count": sum(k in r["filters"] for r in listed)}
            for k, label in FILTERS
        ],
        "closed": closed,
        "groups": [
            {"key": key, "label": label, "count": sum(r["group"] == key for r in listed)}
            for key, label, _, _ in GROUPS
        ],
        "orders": listed,
        "total": len(listed),
        "undated": undated,
        "windowDays": UNSENT_WINDOW_DAYS,
        "stepsShown": steps is not None,
    }


def _mark(marks: dict[tuple[str, int], dict[str, Any]] | None, r: dict[str, Any]) -> dict[str, Any]:
    """The team's marks row of the order of this row; empty when there is none or it has no Shopify order id."""
    oid = str(r.get("order_id") or "")
    return (marks or {}).get((r.get("store") or "", int(oid)), {}) if oid.isdigit() else {}


def filters_of(
    row: dict[str, Any], team: dict[str, Any] | None, now: datetime, steps_read: bool
) -> list[str]:
    """The stage filters (FILTERS) an order is in. Without the ERP's steps no step filter applies: "not started" would
    otherwise claim every order."""
    out = (
        [row["step"]]
        if row.get("step") in STEPS and row["step"] not in ("no_step", "planned")
        else []
    )
    if steps_read and not_started(row):
        out.append("not_started")
    if (
        row.get("step") == "ready"
        and (at := ts(row.get("stepAt")))
        and days_waiting(at, now) >= READY_LATE_DAYS
    ):
        out.append("ready_late")
    if row["stage"] == "with_amazon":
        out.append("with_amazon")
    if row.get("printer"):
        out.append("printer")
    if row.get("outOfStock"):
        out.append("out_of_stock")
    if team and team["key"] == "on_hold":
        out.append("on_hold")
    return out


def not_started(row: dict[str, Any]) -> bool:
    """Whether a waiting order is accepted but not in production yet: still to be sent from India (not with Amazon) and
    the ERP has no step for it, or only "planned" (owner, 12 Dec 2026)."""
    return row.get("stage") == "not_sent" and row.get("step") in (None, "no_step", "planned")


def days_waiting(placed: datetime, now: datetime) -> int:
    """Whole calendar days in India time from the day the order was placed to today."""
    return max(0, (now.astimezone(IST).date() - placed.astimezone(IST).date()).days)


def group_of(days: int) -> str:
    """The age group a number of days waiting falls in."""
    for key, _, first, last in GROUPS:
        if days >= first and (last is None or days <= last):
            return key
    return GROUPS[-1][0]


def _orders(rows: list[dict[str, Any]]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """The board's rows by order. Ridhi and CPC share order numbers, so the store is part of the key."""
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in rows:
        key = str(r.get("order_id") or r.get("order_name") or "")
        if key:
            out.setdefault((r.get("store") or "", key), []).append(r)
    return out


def _stage(parts: list[dict[str, Any]], sent: set[int]) -> str | None:
    """ "not_sent" or "with_amazon" for an order still waiting to be dispatched; None when it is not waiting."""
    first = parts[0]
    if first.get("cancelled_at") or (first.get("financial_status") or "").upper() in REFUNDED:
        return None
    if str(first.get("order_id") or "").isdigit() and int(first["order_id"]) in sent:
        return None
    if any(r.get("row_kind") == "order" for r in parts):
        return "not_sent"
    parcel_sent = any(r.get("row_kind") in SENT_KINDS for r in parts)
    if parcel_sent and not _partly_sent(parts):
        return None  # Shopify shows the whole order fulfilled
    amazon = _amazon_state(parts)
    if amazon == "waiting":
        return "with_amazon"
    return "not_sent" if parcel_sent and amazon == "" else None


def _amazon_state(parts: list[dict[str, Any]]) -> str:
    """The order's request at Amazon (MCF): "waiting" (Amazon has not shipped it), "done" (shipped), "" (none, or
    cancelled). Amazon's own rows when there are any, else the team's MCF note on the sent parcels (split orders)."""
    amazon = [r for r in parts if r.get("row_kind") == "amazon"]
    if amazon:
        return "waiting" if not all(_amazon_sent(r) for r in amazon) else "done"
    notes = [r["amazon_status"] for r in _requests(parts) if r.get("row_kind") in SENT_KINDS]
    notes = [n for n in notes if not AMAZON_CLOSED.search(n)]
    if any(AMAZON_WAITING.search(n) for n in notes):
        return "waiting"
    return "done" if any(AMAZON_SHIPPED.search(n) for n in notes) else ""


def _requests(parts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows that speak of a request at Amazon. A sent parcel that carries Amazon's own tracking number is Amazon's
    parcel itself (its words, like "Package delivered", are about that parcel), not a request still at Amazon
    (7 Dec 2026, live: 88 partly sent orders were wrongly "With Amazon")."""
    return [
        r
        for r in parts
        if r.get("amazon_status")
        and (r.get("row_kind") in ("amazon", "order") or not r.get("amazon_tracking"))
    ]


def _amazon_sent(r: dict[str, Any]) -> bool:
    """An Amazon parcel that left Amazon: a ship date, a tracking number, any carrier status, or Amazon's word that it
    shipped. Amazon's data often has a tracking number and "Package delivered" but no ship date (7 Dec 2026, live)."""
    return bool(
        r.get("shipped_at")
        or r.get("tracking_number")
        or (r.get("status") or "pending") != "pending"
        or AMAZON_SHIPPED.search(r.get("amazon_status") or "")
    )


def _partly_sent(parts: list[dict[str, Any]]) -> bool:
    """A parcel went, and Shopify says the order is only partly fulfilled (PARTIALLY_FULFILLED, or "partial")."""
    return any(
        r.get("row_kind") in SENT_KINDS and "PARTIAL" in (r.get("fulfillment_status") or "").upper()
        for r in parts
    )


def _order_row(
    parts: list[dict[str, Any]], placed: datetime, days: int, stage: str
) -> dict[str, Any]:
    first = next((r for r in parts if r.get("row_kind") == "order"), parts[0])
    return {
        "order": first.get("order_name") or str(first.get("order_id")),
        "brand": STORE_BRAND.get(first.get("store") or "", first.get("store")),
        "placedAt": iso(placed),
        "days": days,
        "group": group_of(days),
        "stage": stage,
        "stageLabel": STAGES[stage],
        "partial": _partly_sent(parts),
        # the word of a request still waiting at Amazon first: an order can have a delivered and a pending package
        "amazonStatus": next(
            (r["amazon_status"] for r in sorted(_requests(parts), key=_amazon_sent)), ""
        ),
        "noteDone": bool(first.get("note_done")),
        "total": first.get("total"),
        "currency": first.get("currency") or "",
        "shopifyUrl": shopify_url(first),
        "journey": journey(parts, placed, stage),
    }


def _key(r: dict[str, Any]) -> tuple[str, str]:
    return (r.get("store") or "", str(r.get("order_id") or ""))


def with_step(row: dict[str, Any], step: dict[str, Any] | None) -> dict[str, Any]:
    """The order row with its ERP production step and flags, and the step in its journey when the ERP gives its
    time ("nothing recorded yet" has none); a new row."""
    if not step or step.get("stage") not in STEPS:
        return {
            **row,
            "step": None,
            "stepLabel": "",
            "stepAt": None,
            "printer": False,
            "outOfStock": False,
        }
    label, at = STEPS[step["stage"]], iso(ts(step.get("stage_at")))
    out = {
        **row,
        "step": step["stage"],
        "stepLabel": label,
        "stepAt": at,
        "printer": bool(step.get("waiting_for_printer")),
        "outOfStock": bool(step.get("out_of_stock")),
    }
    if not at:
        return out
    lines, ready = int(step.get("lines") or 0), int(step.get("lines_ready") or 0)
    event = {
        "key": "step",
        "label": f"In production: {label}",
        "at": at,
        "detail": f"{ready} of {lines} item{'' if lines == 1 else 's'} ready",
    }
    done = [s for s in row["journey"] if s["key"] != "waiting"]
    waiting = [s for s in row["journey"] if s["key"] == "waiting"]
    return {**out, "journey": [*sorted([*done, event], key=lambda s: s["at"] or ""), *waiting]}


def order_story(
    parts: list[dict[str, Any]],
    now: datetime,
    sent: set[int] | None = None,
    steps: dict[tuple[str, str], dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """One order's whole journey for its order panel, wherever it is (owner, 12 Dec 2026): placed, its ERP production
    step while it is still waiting to be dispatched, sent to Amazon, each parcel's dispatch, latest scan and delivery, and what it waits for while it is not
    dispatched. `parts` are the order's board_rows(); None when they have no placed date."""
    placed = ts(parts[0].get("placed_at")) if parts else None
    if placed is None:
        return None
    stage = _stage(parts, sent or set())
    row = {"stage": stage, "journey": journey(parts, placed, stage)}
    # a dispatched order is followed by its carrier, not production (owner, 12 Dec 2026): its ERP step is left out
    return with_step(row, (steps or {}).get(_key(parts[0])) if stage else None)


def journey(
    parts: list[dict[str, Any]], placed: datetime, stage: str | None
) -> list[dict[str, Any]]:
    """The order's steps so far, oldest first, ending with what it is waiting for when it is still waiting (`stage`
    set): placed, sent to Amazon (once per order), and for each parcel already sent its dispatch, latest carrier scan
    and delivery."""
    steps: list[dict[str, Any]] = [
        {"key": "placed", "label": "Order placed", "at": iso(placed), "detail": ""}
    ]
    if amazon := _sent_to_amazon(parts):
        steps.append(amazon)
    for r in parts:
        if r.get("row_kind") in SENT_KINDS or r.get("row_kind") == "amazon":
            steps += _parcel_steps(_row_facts(r))
    steps.sort(key=lambda s: s["at"] or "")
    if stage is None:
        return steps
    waiting = (
        "Waiting for Amazon to ship it" if stage == "with_amazon" else "Waiting to be dispatched"
    )
    return [*steps, {"key": "waiting", "label": waiting, "at": None, "detail": ""}]


def _sent_to_amazon(parts: list[dict[str, Any]]) -> dict[str, Any] | None:
    """When the order first went to Amazon (MCF), with Amazon's latest word; None when it never did."""
    requests = [r for r in parts if r.get("row_kind") == "amazon"] or _requests(parts)
    asked = [t for r in requests if (t := ts(r.get("amazon_requested_at") or r.get("amazon_at")))]
    if not asked:
        return None
    word = (
        next((r["amazon_status"] for r in requests if r.get("amazon_status")), "")
        or "No answer from Amazon yet"
    )
    return {"key": "amazon", "label": "Sent to Amazon", "at": iso(min(asked)), "detail": word}


def with_parcels(
    story: dict[str, Any] | None, packages: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """The journey with its parcel lines taken from the order panel's parcels (owner, 12 Dec 2026). They are the parcels
    the board settled on: an Amazon order handed to FedEx or UPS is one parcel with that carrier's number, scans and
    delivery (amazon_mcf._one_tracking), never Amazon's old number beside it. A sent parcel the panel does not list
    (dispatched before the tracking window, board.TRACK_DAYS / AMAZON_TRACK_DAYS, and never confirmed) keeps its lines
    from the raw rows, so an old box never drops out of the story (reviewer, 12 Dec 2026)."""
    if story is None or not packages:
        return story
    listed = _listed_numbers(packages)
    kept = [
        s
        for s in story["journey"]
        if s["key"] != "waiting"
        and (s["key"] not in PARCEL_KEYS or _number(s.get("tracking")) not in listed)
    ]
    waiting = [s for s in story["journey"] if s["key"] == "waiting"]
    lines = [line for p in packages for line in _parcel_steps(_package_facts(p))]
    return {**story, "journey": [*sorted([*kept, *lines], key=lambda s: s["at"] or ""), *waiting]}


def _listed_numbers(packages: list[dict[str, Any]]) -> set[str]:
    """The tracking numbers the panel's parcels stand for: their own, and Amazon's number a hand-off took over. "" when a
    listed parcel has no number, so a raw parcel without one is not shown twice."""
    return {
        _number(p.get(k))
        for p in packages
        for k in ("tracking", "amazonTracking")
        if k == "tracking" or p.get(k)
    }


def _number(tracking: Any) -> str:
    """A tracking number as the board compares them: no spaces, upper case."""
    return str(tracking or "").replace(" ", "").upper()


def _row_facts(r: dict[str, Any]) -> dict[str, Any]:
    """A raw board row's parcel facts for _parcel_steps."""
    return {
        "carrier": r.get("carrier_name"),
        "tracking": r.get("tracking_number"),
        "dispatched": r.get("shipped_at"),
        "scan_at": r.get("last_scan_at"),
        "scan": ", ".join(x for x in (r.get("last_scan_text"), r.get("last_scan_place")) if x),
        "delivered": r.get("delivered_at"),
    }


def _package_facts(p: dict[str, Any]) -> dict[str, Any]:
    """An order panel parcel's facts for _parcel_steps. Its latest scan is the newest of the scans the panel lists for it
    and the parcel's own last scan: a carrier's stored list can stop before the delivery the parcel already knows of
    (# RBP8268, 12 Dec 2026), and a hand-off's own last scan can be Amazon's older word (#8268)."""
    own = {
        "at": p.get("lastScanAt"),
        "description": p.get("lastScan"),
        "location": p.get("location"),
    }
    scans = [(at, e) for e in [*(p.get("events") or []), own] if (at := ts(e.get("at")))]
    newest: dict[str, Any] = max(scans, key=lambda x: x[0], default=(None, {}))[1]
    return {
        "carrier": p.get("carrier"),
        "tracking": p.get("tracking"),
        "dispatched": p.get("dispatchedAt"),
        "scan_at": newest.get("at"),
        "scan": ", ".join(x for x in (newest.get("description"), newest.get("location")) if x),
        "delivered": p.get("deliveredAt"),
    }


def _parcel_steps(f: dict[str, Any]) -> list[dict[str, Any]]:
    """One sent parcel's steps from its facts (_row_facts, _package_facts): dispatched, its latest carrier scan,
    delivered."""
    parcel = " ".join(x for x in (f["carrier"], f["tracking"]) if x) or "No tracking number"
    number = f["tracking"] or ""  # which parcel the line is about (with_parcels)
    out: list[dict[str, Any]] = []
    if shipped := ts(f["dispatched"]):
        out.append(
            {
                "key": "dispatched",
                "label": "Parcel dispatched",
                "at": iso(shipped),
                "detail": parcel,
                "tracking": number,
            }
        )
    if scan := ts(f["scan_at"]):
        out.append(
            {
                "key": "scan",
                "label": "Latest carrier scan",
                "at": iso(scan),
                "detail": f["scan"] or parcel,
                "tracking": number,
            }
        )
    if delivered := ts(f["delivered"]):
        out.append(
            {
                "key": "delivered",
                "label": "Parcel delivered",
                "at": iso(delivered),
                "detail": parcel,
                "tracking": number,
            }
        )
    return out

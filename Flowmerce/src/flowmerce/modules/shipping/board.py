"""The Shipping page: one cached snapshot of ops.flow_board, turned into every figure the page shows.

Rules (agreed with operations on 23 Nov 2026):
  * Only DISPATCHED parcels are tracked, and only those dispatched in the last TRACK_DAYS (120) days: an open parcel
    sent longer ago is not listed (agreed 23 Nov: older history would flood Critical). For a parcel Amazon (MCF) sent
    the window is AMAZON_TRACK_DAYS (45): Amazon's tracking is not available after that (owner, 2 Dec). Orders not sent yet (Shopify unfulfilled, or with Amazon but not shipped)
    are not shown anywhere, and neither are cancelled or refunded orders (nor cancelled Amazon MCF orders).
    Exception, only with SHIPPING_ORDER_JOURNEY on (owner, 12 Dec 2026): the order search (find_orders) finds any order
    the snapshot holds, and its panel opens for orders the board does not track (unsent_detail).
  * Delivered by ANY evidence (Shopify, the carrier, FedEx's own tracking (fedex.py), Amazon's MCF
    data or its word on the order, a last scan saying
    "Delivered", a team mark or outcome, another parcel of the order, a shared tracking number): the whole order is
    delivered and leaves every list; it only counts in the delivery figures. Exception, only with
    SHIPPING_ORDER_JOURNEY on (owner, 12 Dec 2026): Shipments > Delivered lists the last DELIVERED_SHOWN_DAYS of them. So is an order the team sent from Amazon
    because it was out of stock: its Shopify note says out of stock, or it was fulfilled by hand from the Amazon MCF
    location (owner, 2 Dec; _stock_orders). And a Ridhi order the team fulfilled by hand from "Shop location" with no
    real carrier tracking (carrier "Other" or no number, # 5942), or whose carrier scans have not moved for 30+ days;
    other Shop location parcels with a real number stay tracked. And any order with an AFTN number (Amazon shipping /
    MCF, mostly TikTok orders): no carrier page tracks it; the parcel shows "TikTok (Amazon shipping)" or "Amazon
    shipping" by the order's channel. And a DHL parcel with no status or scan at all after the grace days (it would be
    Invalid tracking): there is no DHL connection, so it can never be checked.
  * The clock: days since the last carrier scan, or since dispatch while there is no scan yet. A scan resets it.
    On track 0-3, Yellow 4-5, Orange 6-8, Critical 9+.
  * Every active order is in exactly ONE section, the first that applies to any of its parcels:
    Tracking missing (dispatched without a tracking number) > Invalid tracking (a number that never got any carrier
    status or scan, NO_SCAN_GRACE_DAYS after dispatch; for FedEx also a number FedEx does not
    know, or one FedEx has only the label for and never received) > Critical > Orange > Yellow (by age, with or
    without a known problem) > Needs checks (0-3 days: the carrier reports a problem, waiting for customer pickup,
    Amazon has not shipped it, Amazon shipped but Shopify shows it unfulfilled, a tracking number used on two parcels) >
    On track. All of the order's active parcels are listed in that section.
    From day 4 age goes before a known problem (owner, 28 Dec 2026 for Critical: orders 11-25 days old sat in Needs
    checks and were missing from its count; 29 Dec for Orange and Yellow). A late order keeps its problem: it shows on
    its row and in the hand checks.
  * Outside the active sections: Reshipped (an old parcel that was sent again) and Resolved (lost, returned, refunded
    or couldn't deliver, by the team or the carrier's own words; and delivered when the team marks it so, on the order
    or a parcel: owner, 2 Dec — it goes to Resolved at once instead of vanishing).
  * Shopify's "delivered" is shown as delivered but is not carrier-confirmed (see rules.status_view).
  * Missing data is reported as unavailable with a reason, never as zero.

Brands: ridhi = store RBP, cpc = store CPC. "all" shows both, each row labelled; nothing is added across brands
except where the page says "all brands".

Privacy: the snapshot holds city and state only (never street, name, e-mail, phone) and a yes/no for "the order
note says DONE" (never the note text).
"""

from __future__ import annotations

import csv
import io
import logging
import re
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone
from functools import wraps
from typing import Any

from ..seo.db import all_rows, get, run
from ..seo.db import now as db_now
from ..seo.integrations.google import service_account_email
from ..seo.util import HttpError
from . import amazon_mcf, dhl, fedex, mcf_sync
from .config import is_new_db, mcf_one_tracking_on, order_journey_on
from .supabase import SupabaseError, client

UTC = UTC
IST = timezone(
    timedelta(hours=5, minutes=30)
)  # India has no daylight saving: a fixed offset is exact
DAY = 86400

THRESH = {"yellow": 4, "orange": 6, "red": 9}
NO_SCAN_GRACE_DAYS = (
    3  # a carrier's first scan normally reaches Shopify within 1-2 days of dispatch
)
CHECKED_HOLD_DAYS = (
    5  # a team "checked, the number is correct" mark keeps a parcel out of Invalid tracking
)
# this long; with still no carrier word after it, the parcel is listed again
DELIVERED_KEEP_DAYS = (
    100  # delivered parcels kept in the snapshot (delivery performance looks back 90 days)
)
TRACK_DAYS = 120  # open parcels dispatched longer ago than this are not tracked here
AMAZON_TRACK_DAYS = (
    45  # Amazon (MCF) parcels: Amazon's tracking is not available after this (owner, 2 Dec)
)
AMAZON_FULFIL_DAYS = (
    2  # Amazon shipped it but Shopify still shows it unfulfilled: a hand check only after this
)
# many days, as marking it fulfilled in Shopify takes the team a day or two (owner, 5 Dec)
AMAZON_ANSWER_DAYS = (
    3  # an Amazon (MCF) request not shipped this many days after Amazon got it: a hand check
)
CACHE_SECONDS = (
    20 * 60
)  # the data changes only when a refresh runs (every 15 min); each refresh reloads it
BUILT_SECONDS = (
    5 * 60
)  # a built board (every figure of the page) is reused this long for the same snapshot
STALE_HOURS = 2  # the refresh runs every 15 minutes; 2 hours without success is stale

BRAND_STORE = {"ridhi": "RBP", "cpc": "CPC"}
STORE_BRAND = {v: k for k, v in BRAND_STORE.items()}

# The active sections, first wins: an order is listed in the first one that applies to any of its parcels
SECTIONS = ("tracking_missing", "invalid", "red", "orange", "yellow", "checks", "on_track")
RANK = {k: i for i, k in enumerate(SECTIONS)}
LABELS = {
    "on_track": "On track 0-3 days",
    "yellow": "Yellow 4-5 days",
    "orange": "Orange 6-8 days",
    "red": "Critical 9+ days",
    "tracking_missing": "Tracking missing",
    "invalid": "Invalid tracking",
    "checks": "Needs checks",
    "delivered": "Delivered",
}
ACTIONS = {
    "on_track": "Continue monitoring.",
    "yellow": "Review if the carrier or the promised delivery date shows a problem.",
    "orange": "Prioritise for investigation.",
    "red": "Add to the urgent escalation list.",
    "tracking_missing": "Add the tracking number in Shopify.",
    "invalid": "The carrier has never reported anything on this number: check it on the carrier page, correct it in "
    "Shopify if it is wrong, then record a team mark.",
    "delivered": "None. Delivered.",
}
# every active section; the age charts list them all, so their bars add up to the active shipments
AGING_KEYS = SECTIONS
AGING_LABELS = {
    "red": "Critical 9+",
    "orange": "Orange 6-8",
    "yellow": "Yellow 4-5",
    "on_track": "On track",
    "tracking_missing": "Tracking missing",
    "invalid": "Invalid tracking",
    "checks": "Needs checks",
}
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
TEAM_STATES = ("delivered", "lost", "failed", "in_transit", "checked")
OUTCOMES = {
    "delivered": "Delivered",
    "lost": "Lost",
    "returned": "Returned",
    "refunded": "Refunded",
    "failed": "Couldn't deliver",
    "reshipped": "Reshipped",
    "claim_filed": "Claim filed",
}
# what the team can set on a whole order. reshipped / claim_filed (owner's audit, 4 Dec 2026) carry a reference: the new
# parcel's tracking number, or the carrier's claim number
TEAM_OUTCOMES = ("delivered", "lost", "returned", "refunded", "reshipped", "claim_filed")
REF_OUTCOMES = {"reshipped": "new tracking", "claim_filed": "claim"}
# what the team records on an order not dispatched yet (owner, 12 Dec 2026), kept in Flowmerce only: Shopify is never
# changed. The first three take the order off the In production list; On hold keeps it there with its reason.
PRODUCTION_OUTCOMES = {
    "cancelled": "Cancelled",
    "refunded": "Refunded",
    "moved": "Moved to another process",
    "on_hold": "On hold",
}
PRODUCTION_CLOSES = ("cancelled", "refunded", "moved")
# Shipments > Delivered lists orders delivered in the last 60 days (owner, 12 Dec 2026)
DELIVERED_SHOWN_DAYS = 60
LOST_RE = re.compile(r"\bdispos(?:e|al|ed)\b|\bdestroy(?:ed)?\b|\blost\b", re.I)
RETURN_RE = re.compile(
    r"return(?:ed|ing)?\s+to\s+(?:the\s+)?(?:sender|shipper|seller|origin|amazon)|\brts\b", re.I
)
RETURN_RAW = {"RETURNED", "RETURNING", "RETURNED_TO_SENDER", "RETURN_TO_SENDER", "UNDELIVERABLE"}
# The hand checks: every order in the Tracking missing, Invalid tracking or Needs checks section, and every order
# in another section with a known problem (a late order, or a customs or carrier hold of any age), one row each
EXC_TYPES: dict[str, dict[str, Any]] = {
    "missing_tracking": {
        "label": "Tracking missing",
        "severity": "high",
        "section": "tracking_missing",
    },
    "invalid_tracking": {"label": "Invalid tracking", "severity": "high", "section": "invalid"},
    "fedex_not_found": {
        "label": "FedEx doesn't know the number",
        "severity": "high",
        "section": "invalid",
    },
    "fedex_not_received": {
        "label": "Not received by FedEx",
        "severity": "high",
        "section": "invalid",
    },
    "dhl_not_found": {
        "label": "DHL doesn't know the number",
        "severity": "high",
        "section": "invalid",
    },
    "dhl_not_received": {"label": "Not received by DHL", "severity": "high", "section": "invalid"},
    "amazon_not_in_shopify": {
        "label": "Shipped by Amazon, unfulfilled in Shopify",
        "severity": "medium",
        "section": "checks",
    },
    "amazon_tracking_missing": {
        "label": "Amazon parcel not on the Shopify order",
        "severity": "medium",
        "section": "checks",
    },
    "duplicate_tracking": {
        "label": "Duplicate tracking number",
        "severity": "medium",
        "section": "checks",
    },
    # owner, 4 Dec 2026: the carrier's own problem word (on hold, consignee information needed, delivery exception,
    # delayed) moves the order to the hand checks at once instead of waiting for the scan to age (from day 4 its age decides)
    "fedex_problem": {"label": "FedEx reports a problem", "severity": "high", "section": "checks"},
    "dhl_problem": {"label": "DHL reports a problem", "severity": "high", "section": "checks"},
    "ups_problem": {"label": "UPS reports a problem", "severity": "high", "section": "checks"},
    "usps_problem": {"label": "USPS reports a problem", "severity": "high", "section": "checks"},
    "amazon_problem": {
        "label": "Amazon reports a problem",
        "severity": "high",
        "section": "checks",
    },
    "carrier_problem": {
        "label": "Carrier reports a problem",
        "severity": "high",
        "section": "checks",
    },
    # owner, 4 Dec 2026: two kinds of order the page used to leave out
    "fulfilment_cancelled": {
        "label": "Fulfilment cancelled, parcel still moving",
        "severity": "high",
        "section": "checks",
    },
    "amazon_not_shipped": {
        "label": "Amazon has not shipped it",
        "severity": "high",
        "section": "checks",
    },
    # no section: shown in the hand checks and Today's triage, but the order keeps its own section (an order is in one
    # section only; these do not decide which)
    "customs_hold": {"label": "Customs paperwork needed", "severity": "high", "section": None},
    "carrier_hold": {"label": "Carrier is holding it", "severity": "high", "section": None},
    # at a post office / pickup point for the customer to collect: someone has to tell them (owner, 5 Dec 2026)
    "carrier_pickup": {
        "label": "Waiting for customer pickup",
        "severity": "high",
        "section": "checks",
    },
    "aftn_no_amazon": {
        "label": "Amazon has no tracking for it",
        "severity": "high",
        "section": "invalid",
    },
}
# the number problems have a section and an Analytics tip of their own; these are fixed in Shopify, the rest elsewhere
NUMBER_SECTIONS = ("tracking_missing", "invalid")
SHOPIFY_FIXES = {"amazon_not_in_shopify", "amazon_tracking_missing", "duplicate_tracking"}
# AFTN (Amazon shipping, mostly TikTok Shop) parcels dispatched from this day on wait for Amazon's record instead of
# counting as delivered at once (owner, 4 Dec 2026); older ones keep the 2 Dec rule. After AFTN_WAIT_DAYS with no
# Amazon record the order is a hand check.
AFTN_WATCH_FROM = datetime(2026, 12, 1, tzinfo=UTC)
AFTN_WAIT_DAYS = 14
# the carrier holds the parcel until someone sends papers or pays (FedEx "Manufacturer name and address or MID
# required", "Package available for clearance", DHL "Further consignee information needed"; FedEx India's export hold
# "Improper or missing paperwork, contact Customer Service", 72 Ridhi parcels in New Delhi on 5-8 Dec 2026)
CUSTOMS_RE = re.compile(
    r"\bMID\b|manufacturer|clearance|customs|paperwork|\bbroker|import\s+(?:dut|tax)|duties|"
    r"consignee\s+information|commercial\s+invoice",
    re.I,
)
# a carrier exception that gives no reason (FedEx's own answer for the New Delhi paperwork hold, 9 Dec 2026)
GENERIC_EXCEPTION_RE = re.compile(r"\s*(?:shipment\s+)?exception\s*\.?\s*$", re.I)
# the carrier holds the parcel for something other than customs: a wrong or short address, a refused or missed
# delivery, or simply "on hold" (DHL #7583, 17 Nov 2026: "Bad Address", then "Shipment is on hold")
HOLD_RE = re.compile(
    r"\bbad\s+address|address\s+(?:problem|issue|incorrect|incomplete|insufficient|unknown|correction)|"
    r"(?:incorrect|incomplete|wrong|invalid)\s+address|\bon\s+hold\b|held\s+(?:at|for|inventory)|"
    r"recipient\s+(?:not\s+available|unavailable|moved)|refused|unable\s+to\s+(?:locate|deliver)",
    re.I,
)
HOLD_OK_RE = re.compile(
    r"customer'?s?\s+request|requested\s+by\s+(?:the\s+)?(?:customer|recipient)", re.I
)  # their choice
# passed customs, or a routine customs step that needs nothing from us: no hold. FedEx's "Package available for
# clearance" is every international parcel reaching US customs (6 Ridhi parcels on 5 Dec 2026), not a paperwork request
CUSTOMS_DONE_RE = re.compile(
    r"\bcleared\b|\breleased?\b|clearance\s+(?:is\s+)?complete|available\s+for\s+clearance|"
    r"clearance\s+in\s+progress",
    re.I,
)
SORTS = ("priority", "order", "oldest")
HAND_CHECKS = ("tracking_missing", "invalid", "checks")
COLUMNS = (
    "row_kind,row_id,tracking_id,shipment_id,store,order_id,order_name,placed_at,kind,carrier_name,tracking_number,track_url,"
    "status,raw_status,source,shipped_at,last_scan_at,last_scan_place,last_scan_text,delivered_at,eta,"
    "last_check_ok_at,team_mark,team_mark_at,open_exceptions,total,currency,financial_status,"
    "fulfillment_status,cancelled_at,ship_city,ship_state,note_done"
)
AMAZON_COLUMNS = "amazon_status,amazon_at,amazon_ref,amazon_tracking,amazon_checked_at"  # from 108_flow_board_amazon.sql
IMPORT_MAX_ROWS = 1000
IMPORT_MAX_BYTES = 512_000


# ------------------------------------------------------------------------------------------------ small helpers
def ts(v: Any) -> datetime | None:
    if not v or not isinstance(v, str):
        return None
    try:
        d = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.replace(tzinfo=UTC) if d.tzinfo is None else d.astimezone(UTC)


def day_end(v: Any) -> datetime | None:
    """A promised delivery DATE counts until the end of that day."""
    if not v or not isinstance(v, str):
        return None
    try:
        d = date.fromisoformat(v[:10])
    except ValueError:
        return None
    return datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=UTC)


def iso(d: datetime | None) -> str | None:
    return d.astimezone(UTC).isoformat().replace("+00:00", "Z") if d else None


def whole_days(since: datetime | None, now: datetime) -> int | None:
    return None if since is None else max(0, int((now - since).total_seconds() // DAY))


def unconfirmed_carrier(name: str) -> bool:
    c = name.strip().lower()
    return c in ("", "unknown", "unknown carrier") or "amazon" in c


def band(days: int) -> str:
    t = THRESH
    return (
        "red"
        if days >= t["red"]
        else "orange"
        if days >= t["orange"]
        else "yellow"
        if days >= t["yellow"]
        else "on_track"
    )


def flow_category(
    dispatched: datetime | None, last_scan: datetime | None, now: datetime, delivered: bool
) -> tuple[str, int | None, str]:
    """(category, days on the clock, stage). The clock runs from the last carrier scan, or from dispatch while there is
    no scan yet: a scan resets it."""
    if delivered:
        return "delivered", None, "delivered"
    if dispatched is None:
        return "", None, "pre_dispatch"  # not sent yet: not tracked on this page
    since = max(dispatched, last_scan) if last_scan else dispatched
    d = whole_days(since, now) or 0
    return band(d), d, "dispatched"


def brand_stores(brand: str | None) -> tuple[str, ...]:
    if not brand or brand == "all":
        return tuple(BRAND_STORE.values())
    if brand not in BRAND_STORE:
        raise HttpError(400, "Unknown brand.", "bad_request")
    return (BRAND_STORE[brand],)


# ------------------------------------------------------------------------------------------------ snapshot
@dataclass
class Snapshot:
    rows: list[dict[str, Any]]
    feeds: list[dict[str, Any]]
    loaded_at: datetime
    amazon: bool = True  # False until 108_flow_board_amazon.sql has been run
    items: dict[str, set[str]] | None = None  # shipment id -> Shopify line-item ids in that parcel
    replacements: list[dict[str, Any]] | None = (
        None  # orders that say "replacement for #NNNN" (references only)
    )
    reship_notes: set[int] | None = None  # order ids whose own note says reshipped / resent
    mcf: list[dict[str, Any]] | None = None  # Amazon MCF packages (109); None when not set up
    numbers: dict[str, set[str]] | None = (
        None  # shipment id -> EVERY tracking number on that fulfilment
    )
    fedex: dict[str, dict[str, Any]] | None = None  # FedEx's answers by number (118); None: off
    # delivered parcels older than DELIVERED_KEEP_DAYS of orders that still have an open parcel:
    # evidence only (they close the order's other parcels), never listed or counted
    old_delivered: list[dict[str, Any]] | None = None
    # order id -> "note" (its note says out of stock), "amazon" (fulfilled by hand from the Amazon MCF location) or
    # "shop" (fulfilled by hand from Shop location with no real carrier tracking): counts as delivered (owner, 2 Dec);
    # "shop_tracked" (Shop location with real tracking): delivered only when its scans stopped 30+ days ago.
    # None: Shopify could not be read
    stock_orders: dict[int, str] | None = None
    dhl: dict[str, dict[str, Any]] | None = (
        None  # DHL's answers by number (dhl_tracking.sql); None: off
    )


_lock = threading.Lock()
_cache: tuple[float, Snapshot] | None = None
_reloading = threading.Event()


def _board_rows() -> tuple[list[dict[str, Any]], bool]:
    try:
        return _read_board(f"{COLUMNS},{AMAZON_COLUMNS}"), True
    except SupabaseError as e:
        if e.state != "schema_missing" and "amazon" not in (e.message or ""):
            raise
        return _read_board(COLUMNS), False  # 108 not run yet: everything else still works


def _feeds() -> list[dict[str, Any]]:
    try:
        return client().select("feed_freshness", [("select", "*")]).rows
    except SupabaseError:
        return []


def _load() -> Snapshot:
    """The five reads are independent, so they run at the same time (about 10 s instead of 20 s one
    after another)."""
    with ThreadPoolExecutor(max_workers=5, thread_name_prefix="board-load") as pool:
        board_f, feeds_f = pool.submit(_board_rows), pool.submit(_feeds)
        signals_f, mcf_f = pool.submit(_reship_signals), pool.submit(amazon_mcf.load)
        fedex_f, dhl_f = pool.submit(fedex.load), pool.submit(dhl.load)
        rows, amazon = board_f.result()
        old_f, stock_f = pool.submit(_old_delivered, rows, amazon), pool.submit(_stock_orders, rows)
        items, replacements, notes, numbers = signals_f.result()
        return Snapshot(
            rows,
            feeds_f.result(),
            datetime.now(UTC),
            amazon,
            items,
            replacements,
            notes,
            mcf_f.result(),
            numbers,
            fedex_f.result(),
            old_delivered=old_f.result(),
            stock_orders=stock_f.result(),
            dhl=dhl_f.result(),
        )


OUT_OF_STOCK_RE = re.compile(
    r"out[\s-]*of[\s-]*stock|\boos\b|\bno\s+stock\b|\bnot\s+in\s+stock\b", re.I
)
STOCK_QUERY = """query($ids: [ID!]!) { nodes(ids: $ids) { ... on Order { id note sourceName closed tags
  fulfillments { service { handle } location { name } trackingInfo { company number }
    events(first: 1, sortKey: HAPPENED_AT, reverse: true) { nodes { happenedAt message status city province country } }
  } } } }"""
# A fulfilled order whose note still says the item is not ready (owner's audit, 4 Dec 2026: 89 orders). Out of stock is
# not here: the 2 Dec rule already counts those as sent from Amazon. Only the matched words are kept, never the note.
NOT_READY = (
    (re.compile(r"\bstit?ch", re.I), "in stitching"),
    (re.compile(r"\bready\s+to\s+ship", re.I), "ready to ship"),
    (re.compile(r"\bin\s+production\b", re.I), "in production"),
    (re.compile(r"\bnot\s+(?:yet\s+)?(?:shipped|dispatched|sent)\b", re.I), "not shipped"),
    (re.compile(r"\bpending\b", re.I), "pending"),
)
TIKTOK_ID_RE = re.compile(r"^TikTokOrderID:\s*(\d{10,})$", re.I)


def scan_tags(fulfillments: list[dict[str, Any]] | None) -> list[str]:
    """Each fulfilment's newest carrier scan as Shopify has it, one tag per tracking number:
    "scan:<NUMBER>\t<when>\t<carrier's words>\t<place>\t<status>". The database can be missing scans Shopify has (the shared sync kept
    only the first 20 per parcel, 4 Dec 2026: CPC #7583 held for a bad address, stored as in transit in the UK), so
    the health check compares the two."""
    out: list[str] = []
    for f in fulfillments or []:
        ev = ((f.get("events") or {}).get("nodes") or [None])[0] or {}
        if not ev.get("happenedAt"):
            continue

        def clean(v: Any, size: int) -> str:
            return re.sub(r"[|\t\s]+", " ", str(v or "")).strip()[:size]

        words = clean(ev.get("message"), 120)
        place = clean(
            ", ".join(x for x in (ev.get("city"), ev.get("province"), ev.get("country")) if x), 80
        )
        for t in f.get("trackingInfo") or []:
            number = re.sub(r"[|\t\s]+", "", t.get("number") or "").upper()
            if number:
                out.append(
                    f"scan:{number}\t{ev['happenedAt']}\t{words}\t{place}\t{clean(ev.get('status'), 30)}"
                )
    return out


def order_tags(note: str | None, closed: bool | None, tags: list[str] | None) -> list[str]:
    """The extra facts read with the out-of-stock check, as tags: "archived" (closed in Shopify), "not_ready:<words>"
    (the note says the item is not ready) and "tiktok_id:<TikTok order id>" (links an AFTN parcel to Amazon's MCF
    order, whose id is the TikTok order id)."""
    out = ["archived"] if closed else []
    text = note or ""
    if text and not OUT_OF_STOCK_RE.search(text):
        words = [w for rx, w in NOT_READY if rx.search(text)]
        if words:
            out.append("not_ready:" + ", ".join(words))
    out += [f"tiktok_id:{m.group(1)}" for t in tags or [] if (m := TIKTOK_ID_RE.match(t.strip()))][
        :1
    ]
    return out


STOCK_RECHECK_SECONDS = 60 * 60  # a note added later is seen within the hour
_stock_lock = threading.Lock()
_stock_seen: dict[
    int, tuple[str | None, float]
] = {}  # order id -> (answer, when asked); a few thousand small entries


def _stock_orders(rows: list[dict[str, Any]]) -> dict[int, str] | None:
    """Open orders the team sent from Amazon because the item was out of stock (owner, 2 Dec 2026): the order note says
    out of stock (any wording: "OUT OF STOCK", "1 PENDING OUT OF STOCK"), or the team fulfilled it by hand from the
    "Amazon MCF" location (# 6243). They count as delivered and never reach Critical. Read from Shopify (read only),
    50 orders a request, only for orders with an open parcel; the note text is dropped at once, only the yes is kept.
    None when Shopify cannot be read: the board works without it."""
    from ..seo.config import config
    from ..seo.integrations import shopify

    window = (
        datetime.now(UTC) - timedelta(days=TRACK_DAYS + 1)
    ).isoformat()  # whole days: 120.9 still shows
    wanted: dict[str, set[int]] = {}
    for (
        r
    ) in rows:  # only parcels this page can list: dispatched, open, not expired, inside TRACK_DAYS
        if (
            r.get("status") not in ("delivered", "expired")
            and r.get("row_kind") != "order"
            and (r.get("shipped_at") or "") >= window
            and str(r.get("order_id") or "").isdigit()
        ):
            wanted.setdefault(STORE_BRAND.get(r.get("store") or "", ""), set()).add(
                int(r["order_id"])
            )
    now = time.monotonic()
    with (
        _stock_lock
    ):  # an answer is reused for STOCK_RECHECK_SECONDS: a refresh asks Shopify only about the rest
        todo = {
            b: sorted(
                i for i in ids if now - _stock_seen.get(i, (None, -1e9))[1] > STOCK_RECHECK_SECONDS
            )
            for b, ids in wanted.items()
        }

    def ask(brand: str, ids: list[int]) -> dict[int, str | None]:
        b = config.brands.get(brand) if brand else None
        if b is None or not ids:
            return {}
        if not shopify.configured(b):
            raise RuntimeError(f"Shopify is not set up for {brand}")
        found: dict[int, str | None] = {}
        data = shopify._gql(b, STOCK_QUERY, {"ids": [f"gid://shopify/Order/{x}" for x in ids]})
        for n in data.get("nodes") or []:
            if not n:
                continue
            oid = int(n["id"].rsplit("/", 1)[1])
            fs = n.get("fulfillments") or []

            def by_hand_at(word: str, fs: list[dict[str, Any]] = fs) -> bool:
                return any(
                    word in ((f.get("location") or {}).get("name") or "").lower()
                    and (f.get("service") or {}).get("handle") == "manual"
                    for f in fs
                )

            # a number a real carrier carries; "Other" or no number at all is not tracking
            real = any(
                (t.get("company") or "").strip().lower() not in ("", "other")
                and (t.get("number") or "").strip()
                for f in fs
                for t in f.get("trackingInfo") or []
            )
            why = (
                "note"
                if OUT_OF_STOCK_RE.search(n.get("note") or "")
                else "amazon"
                if by_hand_at("amazon")
                else ("shop_tracked" if real else "shop")
                if by_hand_at("shop location")
                else ""
            )
            tiktok = (
                n.get("sourceName") or ""
            ).lower() == "tiktok"  # only names its AFTN parcels: no reason to close
            extra = order_tags(n.get("note"), n.get("closed"), n.get("tags")) + scan_tags(fs)
            found[oid] = "|".join(x for x in (why, "tiktok" if tiktok else "", *extra) if x) or None
        return found

    try:
        chunks = [
            (b, ids[i : i + 50]) for b, ids in todo.items() for i in range(0, len(ids), 50)
        ]  # 50 orders a request
        with ThreadPoolExecutor(max_workers=4, thread_name_prefix="board-stock") as pool:
            answers = [f.result() for f in [pool.submit(ask, b, ids) for b, ids in chunks]]
    except Exception as e:  # noqa: BLE001 - an extra: the board still works without it
        logging.getLogger(__name__).warning(
            "shipping: out-of-stock orders not read from Shopify: %s", e
        )
        return None
    with _stock_lock:
        for a in answers:
            _stock_seen.update({oid: (why, now) for oid, why in a.items()})
        return {
            oid: why
            for ids in wanted.values()
            for oid in ids
            if (why := (_stock_seen.get(oid) or (None, 0))[0])
        }


def _old_delivered(rows: list[dict[str, Any]], amazon: bool) -> list[dict[str, Any]]:
    """Delivered parcels that fall outside DELIVERED_KEEP_DAYS, but only for orders that still have
    an open parcel placed before that window: an order whose other parcel arrived in August is
    delivered, even if that delivery is too old to be listed (# 2761: FedEx label only, its other
    parcel delivered). Evidence only, never shown."""
    cutoff = (datetime.now(UTC) - timedelta(days=DELIVERED_KEEP_DAYS)).isoformat()
    names: dict[str, set[str]] = {}
    for r in rows:
        if (
            r.get("status") != "delivered"
            and r.get("row_kind") in ("tracking", "shipment")
            and (r.get("placed_at") or "9") < cutoff
            and r.get("order_name")
        ):
            names.setdefault(r.get("store") or "", set()).add(str(r["order_name"]))
    out: list[dict[str, Any]] = []
    columns = f"{COLUMNS},{AMAZON_COLUMNS}" if amazon else COLUMNS
    try:
        for store, wanted in names.items():
            listed = sorted(wanted)
            for i in range(0, len(listed), 60):
                quoted = ",".join('"' + n.replace('"', "") + '"' for n in listed[i : i + 60])
                out += (
                    client()
                    .select(
                        "flow_board",
                        [
                            ("select", columns),
                            ("store", f"eq.{store}"),
                            ("order_name", f"in.({quoted})"),
                            ("status", "eq.delivered"),
                        ],
                        limit=1000,
                    )
                    .rows
                )
    except SupabaseError:
        return []  # an extra: the board still works without it
    return out


REF_RE = re.compile(
    r"(?:replace?ment\s+(?:for|of)|reship(?:ped)?\s+(?:for|of)|instead\s+of)\s*(?:order\s*)?#?\s*(?:RBP\s*)?(\d{3,7})",
    re.I,
)
RESHIP_RE = re.compile(
    r"\b(re-?ship(?:ped|ment)?|re-?sen[dt]|sent\s+again|shipped\s+again)\b", re.I
)


def _reship_signals() -> tuple[
    dict[str, set[str]], list[dict[str, Any]], set[int], dict[str, set[str]]
]:
    """What tells us a parcel was sent again. Each part is optional: a failure leaves it empty, never breaks the page.
    Order notes are read only for orders whose note or tags mention replacement / reshipping; only the order number they
    refer to (and a yes/no) is kept, the text is dropped at once. Also every tracking number on each fulfilment: a
    board row shows one number, but a fulfilment can list several, and one of them may be a parcel that another
    order's row owns (#8446 lists TBA336415473219, whose tracking row belongs to #8426)."""
    if is_new_db(client()):
        return _n_reship_signals()
    items: dict[str, set[str]] = {}
    numbers: dict[str, set[str]] = {}
    try:
        c = client()
        last: str | None = None
        while True:
            p = [("select", "id,items,tracking"), ("order", "id.asc")]
            if last:
                p.append(("id", f"gt.{last}"))
            page = c.select("shipments", p, limit=1000).rows
            for x in page:
                items[x["id"]] = {
                    str(i.get("item_id"))
                    for i in (x.get("items") or [])
                    if isinstance(i, dict) and i.get("item_id")
                }
                nums = {
                    str(n).strip().upper()
                    for n in (x.get("tracking") or [])
                    if str(n or "").strip()
                }
                if nums:
                    numbers[x["id"]] = nums
            if len(page) < 1000:
                break
            last = page[-1]["id"]
    except SupabaseError:
        items, numbers = {}, {}
    replacements: list[dict[str, Any]] = []
    notes: set[int] = set()
    try:
        from .supabase import public_client

        rows = (
            public_client()
            .select(
                "orders",
                [
                    ("select", "id,name,store,placed_at,tags:raw->>tags,note:raw->>note"),
                    (
                        "or",
                        "(raw->>tags.ilike.*replace*,raw->>note.ilike.*replace*,raw->>note.ilike.*reship*,"
                        "raw->>note.ilike.*resen*,raw->>note.ilike.*re-ship*,raw->>note.ilike.*re-sen*,raw->>note.ilike.*again*)",
                    ),
                ],
                limit=1000,
            )
            .rows
        )
        for r in rows:
            text = f"{r.get('note') or ''} {r.get('tags') or ''}"
            refs = sorted({m for m in REF_RE.findall(text)})
            if refs:
                replacements.append(
                    {
                        "id": r["id"],
                        "name": r.get("name"),
                        "store": r.get("store"),
                        "placed_at": r.get("placed_at"),
                        "refs": refs,
                    }
                )
            elif RESHIP_RE.search(r.get("note") or ""):
                notes.add(int(r["id"]))
    except Exception:  # noqa: BLE001 - optional signal
        logging.getLogger(__name__).debug("shipping: replacement notes not read", exc_info=True)
    return items, replacements, notes, numbers


def _n_reship_signals() -> tuple[
    dict[str, set[str]], list[dict[str, Any]], set[int], dict[str, set[str]]
]:
    """`_reship_signals` on the new database (SHIPPING_SCHEMA=flowmerce), the same four parts from its own tables:
    a parcel's items and tracking numbers from shipment -> fulfillment (its tracking numbers, and the order lines in
    fulfillment_line); replacement orders and "reshipped" orders from shop_order.is_reship / reship_of_order_name,
    which the shared Shopify sync sets from the order, so no order note is read here at all. An order that names
    itself as the one it replaces counts as "the order says it was reshipped". Each part is optional, as before."""
    c = client()
    items: dict[str, set[str]] = {}
    numbers: dict[str, set[str]] = {}
    try:
        last: str | None = None
        while True:
            p = [
                ("select", "id,fulfillment(tracking_numbers,fulfillment_line(order_line_id))"),
                ("order", "id.asc"),
            ]
            if last:
                p.append(("id", f"gt.{last}"))
            page = c.select("shipment", p, limit=1000).rows
            for x in page:
                f = x.get("fulfillment") or {}
                lines = {
                    str(ln["order_line_id"])
                    for ln in (f.get("fulfillment_line") or [])
                    if ln.get("order_line_id")
                }
                if lines:
                    items[x["id"]] = lines
                nums = {
                    str(n).strip().upper()
                    for n in (f.get("tracking_numbers") or [])
                    if str(n or "").strip()
                }
                if nums:
                    numbers[x["id"]] = nums
            if len(page) < 1000:
                break
            last = page[-1]["id"]
    except SupabaseError:
        items, numbers = {}, {}
    replacements: list[dict[str, Any]] = []
    notes: set[int] = set()
    try:
        codes = {
            s["id"]: s["code"] for s in c.select("store", [("select", "id,code")], limit=50).rows
        }
        rows = c.select(
            "shop_order",
            [
                ("select", "external_id,name,store_id,src_created_at,reship_of_order_name"),
                ("is_reship", "is.true"),
                ("is_test", "is.false"),
            ],
            limit=1000,
        ).rows
        for r in rows:
            oid = _digits(str(r.get("external_id") or ""))
            ref = _digits(r.get("reship_of_order_name") or "")
            if ref and ref != _digits(r.get("name") or ""):
                replacements.append(
                    {
                        "id": int(oid) if oid else None,
                        "name": r.get("name"),
                        "store": codes.get(r.get("store_id")),
                        "placed_at": r.get("src_created_at"),
                        "refs": [ref],
                    }
                )
            elif oid:
                notes.add(int(oid))
    except SupabaseError:
        replacements, notes = [], set()
    return items, replacements, notes, numbers


def _read_board(columns: str) -> list[dict[str, Any]]:
    c = client()
    cutoff = (
        (datetime.now(UTC) - timedelta(days=DELIVERED_KEEP_DAYS)).date().isoformat()
    )  # a plain date: safe inside or=(...)
    rows: list[dict[str, Any]] = []
    last: str | None = None
    while True:  # keyset paging: Supabase caps a page at 1000 rows and offsets get slow
        p = [
            ("select", columns),
            ("order", "row_id.asc"),
            ("or", f"(status.is.null,status.neq.delivered,delivered_at.gt.{cutoff})"),
        ]
        if last is not None:
            p.append(("row_id", f"gt.{last}"))
        page = c.select("flow_board", p, limit=1000).rows
        rows += page
        if len(page) < 1000:
            break
        last = page[-1]["row_id"]
    return rows


def snapshot(force: bool = False) -> Snapshot:
    """The cached snapshot. Loading it reads the whole board (several seconds), so a page never waits for it when a
    saved copy exists: an old copy is served while a fresh one loads in the background. Only the very first read (or
    force=True, used right after a refresh) waits. A failed read raises SupabaseError and is never cached."""
    global _cache
    if not force:
        cached = _cache
        if cached:
            if time.time() - cached[0] >= CACHE_SECONDS:
                reload_in_background()
            return cached[1]
    with _lock:
        if not force and _cache:
            return _cache[1]
        snap = _load()
        _cache = (time.time(), snap)
        return snap


def loaded() -> bool:
    """True once a snapshot is cached, so reading the board will not wait for Supabase."""
    return _cache is not None


def reload_in_background() -> None:
    if _reloading.is_set():
        return
    _reloading.set()

    def work() -> None:
        try:
            snapshot(force=True)
            warm()
        except Exception:  # noqa: BLE001 - the saved copy stays in use; the next request tries again
            logging.getLogger(__name__).warning("shipping board reload failed", exc_info=True)
        finally:
            _reloading.clear()

    threading.Thread(target=work, name="shipping-board-reload", daemon=True).start()


# The built board per brand. Building it from the snapshot (every parcel enriched, Amazon laid over it, the reship
# and delivered rules) takes ~0.2 s on a laptop and ~2 s on the hosting's small CPU, and every request used to do
# it. Now one build serves every request for that brand until the snapshot is reloaded, a team mark or outcome
# changes it, or BUILT_SECONDS pass (ages count in whole days). Parallel requests wait for one build.
# Once a brand has a board, a page never waits for the next one: when it is older than BUILT_SECONDS or the snapshot
# was reloaded, the old board answers while a new one is built in the background (as the snapshot itself does).
# Only a brand's first board, Refresh now (forget) and a team mark or outcome (forget_built) make a page wait.
_built: dict[str, tuple[float, Snapshot, Dataset]] = {}
_built_lock = threading.Lock()
_brand_locks: dict[str, threading.Lock] = {}
_rebuilding: set[str] = set()
_built_gen = (
    0  # +1 on every forget_built(): a build that started before it must not be saved after it
)


def _brand_lock(key: str) -> threading.Lock:
    with _built_lock:
        return _brand_locks.setdefault(key, threading.Lock())


def _build_and_keep(key: str, snap: Snapshot) -> Dataset:
    gen = _built_gen
    ds = build(key, snap=snap)
    if gen == _built_gen:
        _built[key] = (time.time(), snap, ds)
    return ds


def _rebuild_in_background(key: str, snap: Snapshot) -> None:
    with _built_lock:
        if key in _rebuilding:
            return
        _rebuilding.add(key)

    def work() -> None:
        try:
            with _brand_lock(key):
                _build_and_keep(key, snap)
        except Exception:  # noqa: BLE001 - the old board stays in use; the next request tries again
            logging.getLogger(__name__).warning("shipping board rebuild failed", exc_info=True)
        finally:
            with _built_lock:
                _rebuilding.discard(key)

    threading.Thread(target=work, name=f"shipping-board-build-{key}", daemon=True).start()


def dataset(brand: str | None, refresh: bool = False) -> Dataset:
    key = brand or "all"
    snap = snapshot(force=refresh)
    hit = _built.get(key)
    if hit and (not refresh or hit[1] is snap):
        if hit[1] is not snap or time.time() - hit[0] >= BUILT_SECONDS:
            _rebuild_in_background(key, snap)
        return hit[2]
    with _brand_lock(key):
        hit = _built.get(key)
        if hit and hit[1] is snap:
            return hit[2]
        return _build_and_keep(key, snap)


def forget_built() -> None:
    """Drop every built board (a team mark, an outcome or a new snapshot changes what it shows)."""
    global _built_gen
    _built_gen += 1
    _built.clear()


def _memoized(fn: Any) -> Any:
    """Work a report out once per built board (keyed by its arguments) instead of on every request: the Overview,
    Checks and Analytics figures took 0.3-0.7 s each on the hosting's CPU, and one heavy request held up every other
    request behind it. The board is rebuilt when its data changes, and annotate() clears this when it edits the board
    in place. Callers must not change the dict they get back (every request shares it)."""

    @wraps(fn)
    def wrapper(ds: Dataset, *args: Any) -> Any:
        key = (fn.__name__, *args)
        hit = ds.memo.get(key)
        if hit is None:
            hit = ds.memo[key] = fn(ds, *args)
        return hit

    return wrapper


def warm() -> None:
    """Build the default (all brands) board in the background, so the next page does not wait for it."""
    try:
        dataset("all")
    except Exception:  # noqa: BLE001 - a page builds it itself if this fails
        logging.getLogger(__name__).warning("shipping board warm-up failed", exc_info=True)


def forget() -> None:
    global _cache
    with _lock:
        _cache = None
    forget_built()


def apply_mark(tracking_id: str, mark: str | None) -> None:
    """Show a team mark at once in the saved copy (the next refresh reloads it from Supabase anyway)."""
    cached = _cache
    if not cached:
        return
    at = datetime.now(UTC).isoformat()
    for r in cached[1].rows:
        if r.get("tracking_id") == tracking_id:
            r["team_mark"], r["team_mark_at"] = mark, at if mark else None
    forget_built()  # the snapshot changed in place: rebuild on the next request


def apply_fedex(known: dict[str, dict[str, Any]] | None) -> None:
    """Put FedEx's newest answers into the saved copy right after a FedEx check (no full reload
    needed). None (they could not be read) leaves the copy as it is."""
    cached = _cache
    if not cached or known is None:
        return
    cached[1].fedex = known
    forget_built()


def apply_dhl(known: dict[str, dict[str, Any]] | None) -> None:
    """Put DHL's newest answers into the saved copy right after a DHL check."""
    cached = _cache
    if not cached or known is None:
        return
    cached[1].dhl = known
    forget_built()


def dhl_numbers(ds: Dataset) -> list[str]:
    """Every tracking number DHL should be asked about: the open DHL parcels on the board, each once."""
    return sorted({fedex.norm(r["tracking_number"]) for r in _open_dhl(ds)} - {""})


def _open_dhl(ds: Dataset) -> list[dict[str, Any]]:
    """DHL parcels to ask DHL about: open ones (not delivered by any evidence, not resolved, not cancelled or refunded),
    and silent ones the board counts as delivered only because DHL has not answered yet (dhlSilent)."""
    return [
        r
        for r in ds.everything
        if not r["excluded"]
        and r["tracking_number"]
        and r["row_kind"] in ("tracking", "shipment")
        and dhl.is_dhl(r["carrier_name"])
        and (r.get("dhlSilent") or (r["cat"] != "delivered" and not r.get("resolved")))
    ]


def fedex_numbers(ds: Dataset) -> list[str]:
    """Every tracking number FedEx should be asked about: the FedEx parcels on the board that are
    not delivered by any evidence and not on a cancelled or refunded order (the board's 120-day
    window already applies), each once."""
    return sorted({fedex.norm(r["tracking_number"]) for r in _open_fedex(ds)} - {""})


def _open_fedex(ds: Dataset) -> list[dict[str, Any]]:
    return [
        r
        for r in ds.everything
        if r["cat"] != "delivered"
        and not r["excluded"]
        and r["tracking_number"]
        and r["row_kind"] in ("tracking", "shipment")
        and fedex.is_fedex(r["carrier_name"])
    ]


# ------------------------------------------------------------------------------------------------ enrichment
@dataclass
class Dataset:
    rows: list[dict[str, Any]]  # dispatched parcels: active (one section each) and delivered
    everything: list[dict[str, Any]]  # every dispatched parcel, before exclusions (order detail)
    now: datetime
    brand: str
    snap: Snapshot
    marks: dict[tuple[str, int], dict[str, Any]]
    reshipped: list[dict[str, Any]] = None  # type: ignore[assignment]  # old parcels the team sent again
    resolved: list[dict[str, Any]] = None  # type: ignore[assignment]  # lost / returned / refunded / couldn't deliver
    memo: dict[tuple[Any, ...], Any] = field(
        default_factory=dict, repr=False
    )  # figures already worked out (_memoized)

    @property
    def active(self) -> list[dict[str, Any]]:
        return [r for r in self.rows if r["cat"] != "delivered"]


DELIVERED_SCAN = re.compile(r"\bdelivered\b", re.I)
# words that make "delivered" mean something else: not yet, tried, to the sender, or a promise
NOT_DELIVERED_SCAN = re.compile(
    r"\b(not|un|never)[\s-]*deliver|undeliverable|out for delivery|attempt|will be|to be "
    r"delivered|scheduled|expected|estimated|could ?n.?t|unable|failed|delay|return|sender",
    re.I,
)


def says_delivered(text: str | None) -> bool:
    """A carrier's or Amazon's last word that says the parcel arrived, in any wording ("Delivered", "Package delivered
    near the front door", "Your package was delivered"), but not "not delivered", "delivery attempted", "out for
    delivery", "will be delivered" or "delivered to the sender". Owner's rule (30 Nov 2026): a parcel any source
    calls delivered is closed, whatever the carrier."""
    t = text or ""
    return bool(DELIVERED_SCAN.search(t)) and not NOT_DELIVERED_SCAN.search(t)


# scans that only say a label exists: the parcel has not moved
LABEL_ONLY_RE = re.compile(
    r"label\s+(?:printed|created|voided)|shipment\s+information\s+(?:sent|received)|"
    r"information\s+sent\s+to|awaiting\s+item|pre-?shipment|electronic(?:ally)?\s+notified",
    re.I,
)


def is_label_only(text: str | None) -> bool:
    """Whether a scan only says a label exists ("label created", "information sent"): the parcel has not moved."""
    return bool(LABEL_ONLY_RE.search(text or ""))


def moved_anyway(s: dict[str, Any]) -> bool:
    """A cancelled fulfilment or voided label whose carrier still scanned the parcel after it was handed over: a scan
    that is more than "label created" / "information sent"."""
    text = s.get("last_scan_text") or ""
    return bool(s.get("last_scan_at") and text and not is_label_only(text))


def _enrich(s: dict[str, Any], now: datetime) -> dict[str, Any] | None:
    """One dispatched parcel with its clock and the facts the sections are decided from. None for a row this page does
    not track: an order not sent yet, or tracking that closed without an outcome."""
    status = (s.get("status") or "").lower()
    # a cancelled fulfilment / voided label: nothing to act on, unless the carrier shows the parcel moving anyway
    # (owner, 4 Dec 2026: # RBP9965, #9208 cancelled in Shopify but in transit with FedEx)
    cancelled_moving = status == "expired" and moved_anyway(s)
    if status == "expired" and not cancelled_moving:
        return None
    carrier = s.get("carrier_name") or ""
    tracking = s.get("tracking_number") or ""
    created, shipped = ts(s.get("placed_at")), ts(s.get("shipped_at"))
    if s["row_kind"] == "order":
        shipped = None
    last_scan, delivered_at = ts(s.get("last_scan_at")), ts(s.get("delivered_at"))
    mark = (s.get("team_mark") or "").lower()
    manual = {"status": mark, "at": s.get("team_mark_at")} if mark in TEAM_STATES else None
    # delivered by the parcel's own evidence: its status or a last scan that says so. The team's "delivered" mark is not
    # evidence: like Lost, it moves the parcel to Resolved (owner, 2 Dec; _mark_resolved)
    scan_says = says_delivered(s.get("last_scan_text"))
    delivered = status == "delivered" or scan_says
    if delivered and not delivered_at and scan_says:
        delivered_at = last_scan
    cat, days, stage = flow_category(shipped, last_scan, now, delivered)
    # an Amazon (MCF) request Amazon has not shipped after AMAZON_ANSWER_DAYS: listed for a hand check (owner, 4 Dec);
    # the clock runs from when Amazon got the request
    waited = (
        whole_days(ts(s.get("amazon_requested_at")) or created, now) or 0
        if stage == "pre_dispatch" and s["row_kind"] == "amazon"
        else 0
    )
    amazon_unshipped = waited >= AMAZON_ANSWER_DAYS
    if amazon_unshipped:
        cat, days, stage = band(waited), waited, "requested"
    if stage == "pre_dispatch":
        return None  # not sent yet: not tracked on this page
    if not delivered and (whole_days(shipped, now) or 0) > TRACK_DAYS:
        return None  # sent more than TRACK_DAYS ago and never confirmed: out of this page's window
    if not delivered and (whole_days(shipped, now) or 0) > AMAZON_TRACK_DAYS and _sent_by_amazon(s):
        return (
            None  # owner, 2 Dec: Amazon's tracking ends after 45 days, so older Amazon parcels go
        )
    exc = (s.get("raw_status") or status).lower() if status in ("exception", "returned") else ""
    fin = (s.get("financial_status") or "").upper()
    missing = (
        s["row_kind"] in ("shipment", "tracking", "amazon")
        and not tracking
        and not amazon_unshipped
    )
    # a number no carrier has said anything about (no status, no scan) after the grace days: the number is wrong,
    # or was never handed to the carrier. Any status or scan at all means the number is real.
    invalid = (
        not delivered
        and not missing
        and status in ("", "pending")
        and last_scan is None
        and (whole_days(shipped, now) or 0) >= NO_SCAN_GRACE_DAYS
    )
    # FedEx's own answer (fedex.overlay): a number FedEx does not know, or one FedEx has only the
    # label for (it never received the parcel), with no carrier scan anywhere after the grace days
    # is invalid tracking too, whatever Shopify's status word says. A number FedEx does not know but
    # that has scans keeps them (FedEx clears old history), so it is not flagged.
    # The same for DHL's own answer (dhl.overlay).
    fx, who = (s["fedex"], "fedex") if s.get("fedex") else (s.get("dhl") or {}, "dhl")
    fedex_issue = ""
    if (
        fx
        and not delivered
        and not missing
        and last_scan is None
        and (whole_days(shipped, now) or 0) >= NO_SCAN_GRACE_DAYS
    ):
        fedex_issue = (
            f"{who}_not_found"
            if fx["ack"] == "not_found"
            else f"{who}_not_received"
            if fx["ack"] in ("label_only", "cancelled")
            else ""
        )
    invalid = invalid or bool(fedex_issue)
    # the team checked the number on the carrier page and it is correct, the carrier just has not scanned it yet: out of
    # Invalid tracking for CHECKED_HOLD_DAYS from the mark (owner, 5 Dec 2026), then back if the carrier is still silent
    checked_until = None
    if (
        invalid
        and mark == "checked"
        and (at := ts(s.get("team_mark_at")))
        and now < at + timedelta(days=CHECKED_HOLD_DAYS)
    ):
        invalid, fedex_issue, checked_until = False, "", at + timedelta(days=CHECKED_HOLD_DAYS)
    return {
        **s,
        "brand": STORE_BRAND.get(s.get("store") or "", s.get("store")),
        "order_number": s.get("order_name") or str(s.get("order_id")),
        "carrier_name": carrier,
        "tracking_number": tracking,
        "normalized_tracking_status": status,
        "created": created,
        "shipped": shipped,
        "lastScan": last_scan,
        "deliveredAt": delivered_at,
        "expected": day_end(s.get("eta")),
        "cat": cat,
        "band": cat,
        "agingCat": cat,
        "days": days,
        "stage": stage,
        "scanAge": whole_days(last_scan, now),
        "exc": exc,
        "manual": manual,
        "invalid": invalid,
        "fedexIssue": fedex_issue,
        "issues": [],
        "checkedUntil": checked_until,
        # a fulfilment row with a number shares another order's parcel (two orders sent in one box), so it has tracking
        "missingTracking": missing,
        "cancelledMoving": cancelled_moving and not delivered,
        "amazonUnshipped": waited if amazon_unshipped else 0,
        # refunded in Shopify, fully or partly (owner, 5 Dec 2026: # RBP9718, $10.16 of $52.99): no longer followed here
        "excluded": "cancelled"
        if s.get("cancelled_at")
        else "refunded"
        if fin in ("REFUNDED", "PARTIALLY_REFUNDED")
        else None,
        "partlyRefunded": fin == "PARTIALLY_REFUNDED",
        "key": f"{s['row_kind']}:{s['row_id']}",
    }


def _marks(stores: tuple[str, ...]) -> dict[tuple[str, int], dict[str, Any]]:
    ph = ",".join("?" for _ in stores)
    out: dict[tuple[str, int], dict[str, Any]] = {}
    try:
        # only "?" placeholders are joined into the text; the store names are passed as parameters
        for r in all_rows(f"SELECT * FROM shipping_order_marks WHERE store IN ({ph})", *stores):  # noqa: S608
            out[(r["store"], int(r["order_id"]))] = r
    except Exception:  # noqa: BLE001 - team marks are an extra; a missing table must not break the page
        logging.getLogger(__name__).debug("shipping: team marks not read", exc_info=True)
    return out


def carrier_outcome(r: dict[str, Any]) -> str | None:
    """'lost' / 'returned' when the carrier's own last word says so (a dispatched parcel only)."""
    if r["cat"] == "delivered" or r["stage"] != "dispatched":
        return None
    text = r.get("last_scan_text") or ""
    if LOST_RE.search(text):
        return "lost"
    if (
        r["normalized_tracking_status"] == "returned"
        or (r.get("raw_status") or "").upper() in RETURN_RAW
        or RETURN_RE.search(text)
    ):
        return "returned"
    return None


def _mark_resolved(
    everything: list[dict[str, Any]], marks: dict[tuple[str, int], dict[str, Any]]
) -> None:
    """The team's outcome for the whole order wins; then a team "lost" mark on a parcel; then the carrier's word."""
    for r in everything:
        if r["cat"] == "delivered":
            continue
        try:
            m = marks.get((r.get("store") or "", int(r.get("order_id") or 0)))
        except TypeError, ValueError:
            m = None
        if m and m.get("outcome") in TEAM_OUTCOMES:
            ref = (m.get("outcome_ref") or "").strip()
            what = REF_OUTCOMES.get(m["outcome"])
            r["resolved"] = {
                "outcome": m["outcome"],
                "label": OUTCOMES[m["outcome"]] + (f" ({what} {ref})" if what and ref else ""),
                "by": "team",
                "who": m.get("outcome_by"),
                "at": m.get("outcome_at"),
                "detail": "",
                "ref": ref or None,
            }
        elif (
            r["excluded"] == "refunded"
        ):  # refunded in Shopify: not open any more, shown under Resolved as Refunded
            r["resolved"] = {
                "outcome": "refunded",
                "by": "shopify",
                "who": None,
                "label": OUTCOMES["refunded"] + (" (partly)" if r.get("partlyRefunded") else ""),
                "at": None,
                "detail": "Partly refunded in Shopify."
                if r.get("partlyRefunded")
                else "Refunded in Shopify.",
            }
        elif r["manual"] and r["manual"]["status"] in ("delivered", "lost", "failed"):
            o = r["manual"]["status"]
            r["resolved"] = {
                "outcome": o,
                "label": OUTCOMES[o],
                "by": "team",
                "who": None,
                "at": r["manual"].get("at"),
                "detail": "Team mark on the parcel.",
            }
        else:
            o = carrier_outcome(r)
            if o:
                r["resolved"] = {
                    "outcome": o,
                    "label": OUTCOMES[o],
                    "by": "carrier",
                    "who": r.get("carrier_name") or None,
                    "at": iso(r["lastScan"]),
                    "detail": r.get("last_scan_text") or r.get("raw_status") or "",
                }


def _amazon_says_delivered(r: dict[str, Any]) -> bool:
    amazon = r.get("amazon_status") or ""
    return bool(AMAZON_DELIVERED.search(amazon) and not AMAZON_NOT_DELIVERED.search(amazon))


def _mark_order_delivered(
    everything: list[dict[str, Any]],
    numbers: dict[str, set[str]] | None = None,
    older: list[dict[str, Any]] | None = None,
) -> None:
    """An order that has arrived is not a problem: once ANY parcel of it is delivered (Shopify, the carrier, Amazon's
    MCF data, or a last scan that says "Delivered"), every other open parcel of that order is resolved as Delivered
    ("order delivered"). That covers a fulfilment with no tracking number on a delivered order (# RBP6462), a parcel
    whose replacement arrived (#5680), and an extra Amazon parcel sent before the delivery (#7254). A parcel still
    moving under its own number, and a tracked parcel sent after the delivery (owner, 9 Dec 2026), stay open as partly
    delivered instead. It leaves Critical, exceptions, Checks,
    Reshipped and Unfulfilled. A parcel whose own last scan says delivered counts as delivered too. Two orders sent in
    one box share one tracking number (CPC #6948 and #6949): once that number is delivered on either order, it is
    delivered on both. The same holds for any number on the parcel's Shopify fulfilment (`numbers`), not only the
    one its row shows. `older`: delivered parcels too old to be listed (Snapshot.old_delivered) count as evidence for
    their order and number, but are never listed or counted."""
    by: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in [*everything, *(older or [])]:
        if not r["excluded"]:
            by.setdefault((r.get("store") or "", _digits(r["order_number"])), []).append(r)
    shared = {
        ((r.get("store") or ""), r["tracking_number"].upper()): r
        for r in [*everything, *(older or [])]
        if r["cat"] == "delivered" and r["tracking_number"] and not r["excluded"]
    }
    numbers = numbers or {}
    for r in everything:
        if r["cat"] == "delivered" or r.get("resolved") or r["excluded"]:
            continue
        own = numbers.get(str(r.get("shipment_id") or ""), set()) | (
            {r["tracking_number"].upper()} if r["tracking_number"] else set()
        )
        x = next(
            (
                shared[k]
                for k in sorted(((r.get("store") or ""), n) for n in own)
                if k in shared and shared[k] is not r
            ),
            None,
        )
        # one Shopify fulfilment can list two boxes of the same order (two Amazon packages): a box still moving under its
        # own number is not delivered because the other one arrived; the order-level check below keeps it open as
        # partly delivered (# RBP9734, 5 Dec 2026)
        if (
            x is not None
            and _own_moving_parcel(r)
            and x["tracking_number"].upper() != r["tracking_number"].upper()
            and (x.get("store"), _digits(x["order_number"]))
            == (r.get("store"), _digits(r["order_number"]))
        ):
            x = None
        if x is not None:
            when = x.get("deliveredAt") or x.get("lastScan")
            parcel = f"{x['carrier_name'] or 'The carrier'} {x['tracking_number']}"
            on = f" on {when.date().isoformat()}" if when else ""
            same = (x.get("store"), _digits(x["order_number"])) == (
                r.get("store"),
                _digits(r["order_number"]),
            )
            r["resolved"] = {
                "outcome": "delivered",
                "label": "Delivered",
                "by": "order",
                "who": None,
                "at": iso(when),
                "detail": (
                    f"The order was delivered ({parcel}{on})."
                    if same
                    else f"Sent together with order {x['order_number']}: {parcel} was delivered{on}, and "
                    f"this order's Shopify fulfilment lists that number."
                ),
            }
    for parcels in by.values():
        done = [
            r
            for r in parcels
            if r["cat"] == "delivered" or (r.get("resolved") or {}).get("outcome") == "delivered"
        ]
        word = next((r for r in parcels if _amazon_says_delivered(r)), None)
        if (
            not done and word is not None
        ):  # Amazon's own word on the order ("Package delivered near the front door")
            for r in parcels:
                if r["cat"] != "delivered" and not r.get("resolved"):
                    r["resolved"] = {
                        "outcome": "delivered",
                        "label": "Delivered",
                        "by": "order",
                        "who": None,
                        "at": word.get("amazon_at"),
                        "detail": f'Amazon says "{(word.get("amazon_status") or "")[:80]}".',
                    }
            continue
        if not done:
            continue
        delivered_by = {
            (r["tracking_number"] or "").upper(): r for r in done if r["tracking_number"]
        }
        for r in parcels:
            if r["cat"] == "delivered" or r.get("resolved"):
                continue
            rs = r.get("reshipped") or {}
            new = delivered_by.get((rs.get("newTracking") or "").upper()) if rs else None
            # an Amazon (MCF) request still not shipped after AMAZON_ANSWER_DAYS is the order's missing part, not a
            # leftover: it stays open as a hand check (# CPC9143, 5 Dec 2026)
            if new is None and (
                _own_moving_parcel(r) or r.get("amazonUnshipped") or _sent_after_delivery(r, done)
            ):
                # a second parcel with its own carrier tracking still on its way (owner, 4 Dec 2026), or a tracked
                # parcel sent after the delivery even before its first scan (owner, 9 Dec 2026): the order is only
                # partly delivered, so this parcel stays open and tracked
                r["partial"] = {
                    "delivered": len({_parcel_id(x) for x in done}),
                    "of": len({_parcel_id(x) for x in parcels}),
                }
                continue
            via = [new] if new else [x for x in done if x is not r]
            times: list[datetime] = [
                t for t in (x.get("deliveredAt") or x.get("lastScan") for x in via) if t
            ]
            last = max(times, default=None)
            what = (
                ", ".join(
                    f"{x['carrier_name'] or 'Unknown'} {x['tracking_number']}".strip()
                    for x in via
                    if x["tracking_number"]
                )
                or "another parcel"
            )
            this = (
                "This parcel has no tracking number"
                if r["missingTracking"]
                else "This parcel is still open"
            )
            r["resolved"] = {
                "outcome": "delivered",
                "label": "Delivered",
                "by": "order",
                "who": None,
                "at": iso(last),
                "detail": (
                    f"The parcel that replaced it was delivered ({what})"
                    if new
                    else f"The order was delivered ({what})"
                )
                + (f", last on {last.date().isoformat()}" if last else "")
                + f". {this} in Shopify or Amazon.",
            }


def _sent_after_delivery(r: dict[str, Any], delivered: list[dict[str, Any]]) -> bool:
    """A parcel with its own tracking number dispatched after the order's delivered parcels had all arrived: a later
    shipment of the order (the India-made part), not a leftover the delivery closes, even before the carrier scans it
    (owner, 9 Dec 2026: # RBP9689, USPS delivered 2 Dec, the FedEx parcel sent 6 Dec had only its label). A later
    fulfilment with no tracking number still closes with the order (# RBP6462). A delivered sibling with no delivery
    time counts from its last scan; one with neither cannot be compared, so the parcel closes as before."""
    arrived = [
        t for t in (x.get("deliveredAt") or x.get("lastScan") for x in delivered if x is not r) if t
    ]
    return bool(
        r["tracking_number"] and r.get("shipped") and arrived and r["shipped"] > max(arrived)
    )


def _own_moving_parcel(r: dict[str, Any]) -> bool:
    """A parcel of its own: a tracking number the carrier has scanned, not a parcel with no number or one the carrier
    never saw. Such a parcel is not closed because a sibling parcel arrived. An Amazon package of an order Amazon sent
    (Shopify unfulfilled) counts too: an MCF order shipped in two boxes is two parcels (# CPC9268, 5 Dec 2026). An
    extra Amazon parcel the Shopify order does not list is not one: it closes with the delivered order (#7254), unless
    it was sent after the delivery (_sent_after_delivery)."""
    return bool(
        r["tracking_number"]
        and r.get("lastScan")
        and not r["missingTracking"]
        and not r["invalid"]
        and not (r["row_kind"] == "amazon" and r.get("amazon_extra"))
        and not r.get("reshipped")
    )


def _parcel_id(r: dict[str, Any]) -> str:
    return (r["tracking_number"] or r.get("row_id") or "").upper()


SHOP_STALE_DAYS = 30  # a Shop location parcel the carrier scanned but has not moved for this long counts as delivered


def _mark_sent_from_amazon(
    everything: list[dict[str, Any]], stock: dict[int, str] | None, now: datetime
) -> None:
    """Orders Snapshot.stock_orders says the team closed by hand are delivered: every open parcel of the order closes,
    so it is never in Critical or any other list (owner, 2 Dec 2026). A Shop location order with real carrier tracking
    ("shop_tracked") counts only once every open parcel has a carrier scan and the newest is SHOP_STALE_DAYS old."""

    def oid(r: dict[str, Any]) -> int:
        return int(r["order_id"]) if str(r.get("order_id") or "").isdigit() else 0

    def still_open(r: dict[str, Any]) -> bool:
        return r["cat"] != "delivered" and not r.get("resolved") and not r["excluded"]

    open_by: dict[int, list[dict[str, Any]]] = {}
    for r in everything:
        if still_open(r):
            open_by.setdefault(oid(r), []).append(r)
    stale = {
        o
        for o, ps in open_by.items()
        if all(p["lastScan"] for p in ps)
        and max(p["lastScan"] for p in ps) < now - timedelta(days=SHOP_STALE_DAYS)
    }
    tags = {o: set((w or "").split("|")) for o, w in (stock or {}).items()}
    # AFTN numbers are Amazon shipping (MCF) shipment ids no carrier page tracks (55 CPC parcels, 28 of them TikTok
    # orders): named by the order's channel, and the order counts as delivered (owner, 2 Dec 2026)
    # An AFTN parcel Amazon has a status for (link_aftn, 4 Dec 2026) follows Amazon's word instead: delivered, still in
    # transit or undeliverable. Only an order with an AFTN parcel Amazon says nothing about is counted as delivered.
    aftn: set[int] = set()
    for r in everything:
        if (r.get("tracking_number") or "").strip().upper().startswith("AFTN"):
            r["carrier_name"] = (
                "TikTok (Amazon shipping)"
                if "tiktok" in tags.get(oid(r), set())
                else "Amazon shipping"
            )
            if r.get("source") == "amazon":
                continue  # Amazon's record is linked: its status decides
            if r.get("shipped") and r["shipped"] >= AFTN_WATCH_FROM:
                r["aftnWaiting"] = True  # waits for Amazon's record (owner, 4 Dec 2026)
                r["invalid"] = False  # no carrier page tracks AFTN: a missing scan is expected
            else:
                aftn.add(oid(r))
    # a DHL number with no status or scan at all after the grace days (Invalid tracking) that DHL itself has not answered
    # on yet: Shopify passes no DHL updates, so it is counted as delivered (owner, 2 Dec 2026). Once DHL has answered
    # (dhl.py, owner 4 Dec 2026), DHL's word decides: a number DHL does not know is a hand check.
    dhl_silent = {
        oid(r)
        for r in everything
        if still_open(r)
        and r["invalid"]
        and not r.get("fedexIssue")
        and not r.get("reshipped")
        and not r.get("dhl")
        and "dhl" in (r.get("carrier_name") or "").lower()
    }
    for r in (
        everything
    ):  # still asked of DHL (dhl.py), though the board counts it as delivered meanwhile
        if oid(r) in dhl_silent and r["invalid"] and "dhl" in (r.get("carrier_name") or "").lower():
            r["dhlSilent"] = True
    for r in everything:
        got = tags.get(oid(r), set())
        why = (
            "aftn"
            if oid(r) in aftn
            else "dhl"
            if oid(r) in dhl_silent
            else "note"
            if "note" in got
            else "amazon"
            if "amazon" in got
            else "shop"
            if "shop" in got
            else "shop_stale"
            if "shop_tracked" in got and oid(r) in stale
            else None
        )
        if why and still_open(r):
            r["resolved"] = {
                "outcome": "delivered",
                "label": "Delivered",
                "by": "order",
                "who": None,
                "at": None,
                "detail": {
                    "aftn": "Sent with Amazon shipping (AFTN number), which no carrier page "
                    "tracks: counted as delivered.",
                    "dhl": "DHL never reported on this number and DHL has not been asked about "
                    "it yet: counted as delivered.",
                    "note": "The order note says out of stock: the team sent it from Amazon.",
                    "amazon": "The team fulfilled it from the Amazon MCF location in Shopify.",
                    "shop": "The team fulfilled it by hand from Shop location in Shopify, without "
                    "carrier tracking.",
                    "shop_stale": f"Fulfilled from Shop location; the carrier's tracking has not moved "
                    f"for {SHOP_STALE_DAYS}+ days.",
                }.get(why, ""),
            }


def build(brand: str | None, now: datetime | None = None, snap: Snapshot | None = None) -> Dataset:
    stores = brand_stores(brand)
    snap = snap or snapshot()
    now = now or datetime.now(UTC)
    scoped = [s for s in snap.rows if s.get("store") in stores]
    facts = order_facts(snap.stock_orders)
    mcf = link_aftn(snap.mcf, scoped, facts)
    source = with_shopify_scans(
        dhl.overlay(
            fedex.overlay(amazon_mcf.overlay(scoped, mcf, mcf_one_tracking_on()), snap.fedex),
            snap.dhl,
        ),
        facts,
    )
    everything = [e for e in (_enrich(s, now) for s in source) if e]
    for e in everything:
        f = facts.get(_oid(e), {})
        e["channel"] = "tiktok" if f.get("tiktok") or f.get("tiktok_id") else ""
        # the TikTok app archives every order it sends to Shopify: for those, archived says nothing (4 Dec 2026)
        e["archived"] = bool(f.get("archived")) and not e["channel"]
        e["noteNotReady"] = f.get("not_ready") or ""
        e["shopifyScan"] = (f.get("scans") or {}).get(
            (e.get("tracking_number") or "").strip().upper()
        )
    marks = _marks(stores)
    _mark_reshipped(everything, snap)
    _mark_resolved(everything, marks)
    older = [
        e
        for e in (_enrich(s, now) for s in (snap.old_delivered or []) if s.get("store") in stores)
        if e
    ]
    _mark_order_delivered(everything, snap.numbers, [e for e in older if e["cat"] == "delivered"])
    _mark_sent_from_amazon(everything, snap.stock_orders, now)
    for r in everything:  # delivered by any evidence: delivered, never "resolved". The team's own
        rs = (
            r.get("resolved") or {}
        )  # Delivered (order outcome or parcel mark) stays under Resolved (owner, 2 Dec)
        if rs.get("outcome") == "delivered" and rs.get("by") != "team":
            r["deliveredBy"] = r.pop("resolved")
            r["cat"] = "delivered"
    everything = _merge_split_parcels(everything)
    rows = [
        r
        for r in everything
        if not r["excluded"] and not r.get("reshipped") and not r.get("resolved")
    ]
    _assign_sections(rows, now)
    reshipped = [
        r
        for r in everything
        if not r["excluded"]
        and r.get("reshipped")
        and not r.get("resolved")
        and r["cat"] != "delivered"
    ]
    resolved = [r for r in everything if r["excluded"] != "cancelled" and r.get("resolved")]
    return Dataset(rows, everything, now, brand or "all", snap, marks, reshipped, resolved)


def _oid(r: dict[str, Any]) -> int:
    return int(r["order_id"]) if str(r.get("order_id") or "").isdigit() else 0


def with_shopify_scans(
    rows: list[dict[str, Any]], facts: dict[int, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Open parcels whose newest carrier scan in Shopify is newer than the one stored take Shopify's: its time, words
    and place. The shared Shopify sync keeps only a parcel's first 20 scans (4 Dec 2026), so without this the clock, the
    lists and the hold / lost checks would run on old news (CPC #7583 stored as in transit in the UK, really held in
    New Jersey for a bad address). The stored time is kept in stored_last_scan_at for the "scans missing" health
    check. Rows are copied, never changed in place: the snapshot is shared. A Shopify scan that only says a label
    exists ("Shipment information sent to FedEx") is not taken: the parcel has not moved, so it stays a number the
    carrier never received (9 Dec 2026: # RBP6838 and # RBP9689 were listed as "scans missing" instead)."""
    out: list[dict[str, Any]] = []
    for s in rows:
        sc = (facts.get(_oid(s), {}).get("scans") or {}).get(
            (s.get("tracking_number") or "").strip().upper()
        )
        stored = ts(s.get("last_scan_at"))
        if sc and is_label_only(sc[1]):
            sc = None
        if sc and s.get("status") != "delivered" and (stored is None or sc[0] > stored):
            s = {
                **s,
                "stored_last_scan_at": s.get("last_scan_at"),
                "last_scan_at": iso(sc[0]),
                "last_scan_text": sc[1] or s.get("last_scan_text"),
                "last_scan_place": sc[2] or s.get("last_scan_place"),
            }
        out.append(s)
    return out


def order_facts(stock: dict[int, str] | None) -> dict[int, dict[str, Any]]:
    """Snapshot.stock_orders' extra tags (order_tags, scan_tags) per order id: archived, not_ready, tiktok_id, and
    scans (tracking number -> (time, carrier's words, place, status) of Shopify's newest scan)."""
    out: dict[int, dict[str, Any]] = {}
    for oid, why in (stock or {}).items():
        f: dict[str, Any] = {}
        for t in (why or "").split("|"):
            if t == "archived":
                f["archived"] = True
            elif t.startswith("not_ready:"):
                f["not_ready"] = t.split(":", 1)[1]
            elif t.startswith("tiktok_id:"):
                f["tiktok_id"] = t.split(":", 1)[1]
            elif t == "tiktok":
                f["tiktok"] = True
            elif t.startswith("scan:"):
                number, at, words, place, status = (t[5:].split("\t") + ["", "", "", ""])[:5]
                if when := ts(at):
                    f.setdefault("scans", {})[number] = (when, words, place, status)
        if f:
            out[oid] = f
    return out


def link_aftn(
    packages: list[dict[str, Any]] | None,
    rows: list[dict[str, Any]],
    facts: dict[int, dict[str, Any]],
) -> list[dict[str, Any]] | None:
    """TikTok Shop parcels reach Shopify with only Amazon's AFTN number; Amazon's MCF order for them carries the TikTok
    order id (the Shopify tag TikTokOrderID). Link each AFTN number to that MCF order's package, so the board reads
    Amazon's real status instead of the 2 Dec "counted as delivered" fallback (owner's audit, 4 Dec 2026: 29 of 42 AFTN
    orders link this way). With several packages the one not delivered yet is used: the order has not fully arrived.
    A package already linked (the MCF sheet's AFTN column) is left alone. Returns new package dicts; input unchanged.

    An AFTN order with no TikTok id (website and other sales-app orders the team sent with Amazon shipping) is linked
    by brand + Shopify order number instead (owner, 12 Dec 2026: all 27 such orders matched this way). The brands
    share order numbers, so the brand must match, and the MCF order must be created within the order's window
    (_in_order_window), so an old order with the same number is never used. Without a match the parcel keeps the
    2 Dec fallback, as before."""
    if not packages:
        return packages
    by_sfo: dict[str, list[dict[str, Any]]] = {}
    by_order: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for p in packages:
        d = amazon_mcf._digits(p.get("sfo_id"))
        if len(d) >= 10:
            by_sfo.setdefault(d, []).append(p)
        number, store = amazon_mcf._digits(p.get("displayable_order_id")), amazon_mcf._store_of(p)
        if number and store:
            by_order.setdefault((store, number), []).append(p)
    linked = {p["aftn"] for p in packages if p.get("aftn")}
    pick: dict[int, str] = {}  # id(package) -> AFTN number
    for r in rows:
        n = (r.get("tracking_number") or "").strip().upper()
        if not n.startswith("AFTN") or n in linked:
            continue
        tid = facts.get(_oid(r), {}).get("tiktok_id")
        if tid:
            mine = by_sfo.get(tid, [])
        else:
            same_number = by_order.get((r.get("store") or "", amazon_mcf._digits(r.get("order_name"))), [])
            mine = [p for p in same_number if _in_order_window(r, p)]
        best = _package_to_follow([p for p in mine if p.get("tracking_number")])
        if best is not None:
            pick[id(best)] = n
    return [dict(p, aftn=pick[id(p)]) if id(p) in pick else p for p in packages]


# An MCF order belongs to a Shopify order with the same number only if Amazon received it from the day before the
# order (time zones) up to AFTN_ORDER_MATCH_DAYS after it. The longest real gap on 12 Dec 2026 was 49 days (an item
# Amazon sent late).
AFTN_ORDER_MATCH_DAYS = 60


def _in_order_window(row: dict[str, Any], package: dict[str, Any]) -> bool:
    """Whether Amazon received this MCF order within the Shopify order's window (missing dates: no)."""
    placed, received = amazon_mcf._day(row.get("placed_at")), amazon_mcf._day(package.get("received_at"))
    if placed is None or received is None:
        return False
    return -1 <= (received - placed).days <= AFTN_ORDER_MATCH_DAYS


def _package_to_follow(packages: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The package whose status the AFTN parcel follows: the oldest one not delivered yet (the order has not fully
    arrived), else the last one delivered. None when there is no package."""
    if not packages:
        return None
    open_ = [p for p in packages if (p.get("tracking_status") or "").upper() != "DELIVERED"]
    if open_:
        return min(open_, key=lambda p: p.get("last_event_at") or "")
    return max(packages, key=lambda p: p.get("delivered_at") or p.get("last_event_at") or "")


def _merge_split_parcels(everything: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One parcel per tracking number within an order. Shopify cannot fulfil one parcel from two locations, so an Amazon
    MCF box holding items from two locations arrives as two fulfilments with the same number (RBP9564, 2 Dec 2026). The
    copy that knows most is kept: delivered, then resolved, then one on the Shopify order over an Amazon-only record,
    then the latest scan, then the latest dispatch. The copies can be different row kinds (a shipment and a tracking row)."""

    def rank(r: dict[str, Any]) -> tuple[Any, ...]:
        return (
            r["cat"] == "delivered",
            bool(r.get("resolved")),
            r["row_kind"] != "amazon",
            r["lastScan"] or _EPOCH,
            r["shipped"] or _EPOCH,
        )

    best: dict[tuple[str, str, str], dict[str, Any]] = {}
    for r in everything:
        if r["row_kind"] == "order" or not r["tracking_number"]:
            continue
        k = (r.get("store") or "", _digits(r["order_number"]), r["tracking_number"].strip().upper())
        if k not in best or rank(r) > rank(best[k]):
            best[k] = r
    keep = {id(r) for r in best.values()}
    return [
        r
        for r in everything
        if r["row_kind"] == "order" or not r["tracking_number"] or id(r) in keep
    ]


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def customs_text(r: dict[str, Any]) -> str:
    """The carrier's words when it holds an open parcel for customs paperwork or payment; '' otherwise. While the
    carrier's own last word is only a bare "Shipment exception", Shopify's newest scan counts too: Shopify keeps why
    ("Improper or missing paperwork", 9 Dec 2026). A carrier word of its own ("Recipient not available") wins over
    Shopify's older words, so an address problem is never filed as customs."""
    if r["cat"] == "delivered":
        return ""
    fx = r.get("fedex") or r.get("dhl") or {}
    shopify_words = (
        (r.get("shopifyScan") or (None, ""))[1]
        if r.get("exc") and GENERIC_EXCEPTION_RE.match(r.get("last_scan_text") or "")
        else ""
    )
    for text in (
        fx.get("exception"),
        r.get("last_scan_text"),
        fx.get("lastText"),
        r.get("amazon_status"),
        shopify_words,
    ):
        if text and CUSTOMS_RE.search(text) and not CUSTOMS_DONE_RE.search(text):
            return str(text).strip()
    return ""


PICKUP_RE = re.compile(
    r"available\s+for\s+pick-?\s?up|ready\s+for\s+pick-?\s?up|held\s+for\s+(?:customer\s+)?pick-?\s?up",
    re.I,
)


def pickup_text(r: dict[str, Any]) -> str:
    """The carrier's words when an open parcel waits at a post office or pickup point for the customer to collect it
    (# RBP9854: Amazon's code says DELAYED, its words "Package available for pickup"); '' otherwise."""
    if r["cat"] == "delivered" or customs_text(r):
        return ""
    text = (
        r.get("last_scan_text") or ""
    )  # the newest word only: once it moves on, it is no longer waiting
    return text.strip() if PICKUP_RE.search(text) else ""


def hold_text(r: dict[str, Any]) -> str:
    """The carrier's words when it holds an open parcel for an address or delivery problem; '' otherwise. A customs hold
    is customs_text's, so it is not counted twice."""
    if r["cat"] == "delivered" or customs_text(r):
        return ""
    fx = r.get("fedex") or {}
    for text in (fx.get("exception"), r.get("last_scan_text"), fx.get("lastText")):
        if text and HOLD_RE.search(text) and not HOLD_OK_RE.search(text):
            return str(text).strip()
    return ""


def _assign_sections(rows: list[dict[str, Any]], now: datetime) -> None:
    """Each active parcel's own section, then every active parcel of an order moves to the order's first section, so
    an order is listed (and checked) once."""
    active = [r for r in rows if r["cat"] != "delivered"]
    dup = Counter(r["tracking_number"].upper() for r in active if r["tracking_number"])
    for r in active:
        issues: list[tuple[str, str]] = []
        if r["missingTracking"]:
            issues.append(
                (
                    "missing_tracking",
                    f"Dispatched {whole_days(r['shipped'], now) or 0} days ago with no tracking "
                    f"number. Add it in Shopify.",
                )
            )
        elif r["invalid"] and r.get("fedexIssue"):
            issues.append((r["fedexIssue"], _fedex_issue_text(r, now)))
        elif r["invalid"]:
            issues.append(
                (
                    "invalid_tracking",
                    f"{r['carrier_name'] or 'The carrier'} has reported nothing on "
                    f"{r['tracking_number']} since it was dispatched {whole_days(r['shipped'], now) or 0} days ago. "
                    f"Check the number.",
                )
            )
        if r.get("aftnWaiting") and (whole_days(r["shipped"], now) or 0) >= AFTN_WAIT_DAYS:
            issues.append(
                (
                    "aftn_no_amazon",
                    f"Sent with Amazon shipping ({r['tracking_number']}) "
                    f"{whole_days(r['shipped'], now)} days ago and Amazon still has no record of it, so it cannot "
                    f"be tracked. Look the order up in Amazon Seller Central or TikTok Seller Center.",
                )
            )
        # an Amazon (MCF) parcel the Shopify order does not list (amazon_extra) is a split order: part from India with
        # the carrier on the Shopify order, part from Amazon's US stock. Both are real parcels and both are tracked, so it
        # is not a hand check; it is listed as one more parcel of the order (owner, 5 Dec 2026: # RBP10045, # RBP8453)
        if (
            r["row_kind"] == "amazon"
            and not r.get("amazon_extra")
            and not r.get("amazonUnshipped")
            and (whole_days(r["shipped"], now) or 0) >= AMAZON_FULFIL_DAYS
        ):
            issues.append(
                (
                    "amazon_not_in_shopify",
                    f"Amazon shipped it {whole_days(r['shipped'], now) or 0} days ago"
                    f"{' (tracking ' + r['tracking_number'] + ')' if r['tracking_number'] else ''}; Shopify still shows "
                    f"the order unfulfilled. Mark it fulfilled in Shopify.",
                )
            )
        if r["tracking_number"] and dup[r["tracking_number"].upper()] > 1:
            issues.append(
                (
                    "duplicate_tracking",
                    f"Tracking number {r['tracking_number']} is used on "
                    f"{dup[r['tracking_number'].upper()]} parcels.",
                )
            )
        held = customs_text(r)
        pickup = pickup_text(r)
        # Amazon flags a parcel "delayed" the moment it may miss its date, often the day after it shipped; it is a hand
        # check only once the expected date has passed (owner, 5 Dec 2026: 8 parcels shipped 3-4 Dec, due 4-5 Dec)
        amazon_early = (
            r["exc"] == "delayed"
            and _carrier_word(r) == "amazon"
            and r.get("expected") is not None
            and now <= r["expected"]
        )
        if held:
            issues.append(
                (
                    "customs_hold",
                    f'{r["carrier_name"] or "The carrier"} is holding it: "{held[:140]}". Send '
                    f'what the carrier asks for (for FedEx "MID required": the manufacturer\'s name and address).',
                )
            )
        elif pickup:
            issues.append(
                (
                    "carrier_pickup",
                    f"{r['carrier_name'] or 'The carrier'} is holding it for the customer to collect: "
                    f'"{pickup[:140]}". Tell the customer where to pick it up before it goes back.',
                )
            )
        elif r["exc"] and not amazon_early:
            # any carrier's problem word, delays included (owner, 4 Dec 2026). The carrier's own answer (FedEx / DHL),
            # or its status in the tracking row (on the new database the database team fills FedEx's word straight
            # into the row)
            who = "fedex" if r.get("fedex") else "dhl" if r.get("dhl") else _carrier_word(r)
            c = PROBLEM_CARRIERS.get(who) or (r.get("carrier_name") or "").strip() or "The carrier"
            fx = (r.get(who) if who else None) or {}
            said = r.get("last_scan_text") or fx.get("exception") or fx.get("lastText") or r["exc"]
            what = (
                "a delay"
                if r["exc"] == "delayed"
                else "a failed delivery attempt"
                if r["exc"] == "delivery_attempted"
                else "a problem"
            )
            issues.append(
                (
                    f"{who}_problem" if who else "carrier_problem",
                    f'{c} reports {what} with {r["tracking_number"] or "the parcel"}: "{str(said)[:140]}". '
                    f"Check it with {'the carrier' if c == 'The carrier' else c} and do what it asks.",
                )
            )
        held = "" if pickup else hold_text(r)
        if held:
            issues.append(
                (
                    "carrier_hold",
                    f'{r["carrier_name"] or "The carrier"} is holding it: "{held[:140]}". Get the '
                    f"right address or details from the customer and give them to the carrier before it goes back.",
                )
            )
        if r.get("cancelledMoving"):
            issues.append(
                (
                    "fulfilment_cancelled",
                    f"The Shopify fulfilment with {r['carrier_name'] or 'the carrier'} "
                    f"{r['tracking_number']} was cancelled, but the carrier still shows the parcel moving (last: "
                    f'"{(r.get("last_scan_text") or "")[:100]}"'
                    f"{' on ' + r['lastScan'].date().isoformat() if r['lastScan'] else ''}). Check whether it was "
                    f"really sent; if so, fulfil the order again in Shopify with this number.",
                )
            )
        if r.get("amazonUnshipped"):
            issues.append(
                (
                    "amazon_not_shipped",
                    f"Amazon (MCF) got the request {r['amazonUnshipped']} days ago and has "
                    f'not shipped it (Amazon: "{r.get("amazon_status") or "no answer"}"). Check it in Amazon '
                    f"Seller Central{' (' + r['amazon_ref'] + ')' if r.get('amazon_ref') else ''}."
                    + (
                        f" The order also went out as {', '.join(r['amazon_extra'])}: if Amazon's part is not "
                        f"needed, cancel it in Seller Central."
                        if r.get("amazon_extra")
                        else ""
                    ),
                )
            )
        # the order note ("in stitching", "ready to ship") is a reminder the team writes for itself, not shipping data:
        # it is never a hand check (owner, 5 Dec 2026, which removed "Note says not ready")
        r["issues"] = issues
        own = min(
            (r["band"], *(EXC_TYPES[k]["section"] for k, _ in issues if EXC_TYPES[k]["section"])),
            key=RANK.__getitem__,
        )
        r["ownCat"] = r["cat"] = own
    by: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in active:
        by.setdefault((r.get("store") or "", _digits(r["order_number"])), []).append(r)
    for parcels in by.values():
        top = min((r["cat"] for r in parcels), key=RANK.__getitem__)
        for r in parcels:
            r["cat"] = top


# carriers whose own problem word sends the order straight to the hand checks (owner, 4 Dec 2026)
PROBLEM_CARRIERS = {
    "fedex": "FedEx",
    "dhl": "DHL",
    "ups": "UPS",
    "usps": "USPS",
    "amazon": "Amazon",
}


def _carrier_word(r: dict[str, Any]) -> str:
    """Which of PROBLEM_CARRIERS gave the parcel's status, '' for any other carrier. A status from Amazon's own feed
    (amazon_mcf: source "amazon") is Amazon's word even when Amazon handed the parcel to USPS or UPS; otherwise by
    carrier name. UPS and USPS are matched as words, so USPS is not UPS."""
    if r.get("source") == "amazon":
        return "amazon"
    name = (r.get("carrier_name") or "").lower()
    return (
        "fedex"
        if "fedex" in name
        else "dhl"
        if "dhl" in name
        else "amazon"
        if "amazon" in name
        else "usps"
        if re.search(r"\busps\b", name)
        else "ups"
        if re.search(r"\bups\b", name)
        else ""
    )


def _fedex_issue_text(r: dict[str, Any], now: datetime) -> str:
    """Why a FedEx or DHL parcel is in Invalid tracking, in the carrier's terms."""
    fx = r.get("fedex") or r.get("dhl") or {}
    c = "DHL" if r["fedexIssue"].startswith("dhl_") else "FedEx"
    sent = whole_days(r["shipped"], now) or 0
    asked = f" (asked {c} {fx['checkedAt'][:10]})" if fx.get("checkedAt") else ""
    n = r["tracking_number"]
    if r["fedexIssue"].endswith("_not_found"):
        return (
            f"{c} does not know tracking number {n}{asked}. It was dispatched {sent} days "
            f"ago. Check the number in Shopify."
        )
    if fx.get("ack") == "cancelled":
        return (
            f"{c} says shipment {n} was cancelled{asked}, {sent} days after dispatch. Check "
            f"which label was used."
        )
    label = f" since {fx['labelAt'][:10]}" if fx.get("labelAt") else ""
    return (
        f"{c} has only the label for {n}{label} and has not received the parcel{asked}, "
        f"{sent} days after dispatch. Check that it was handed to {c}."
    )


def _digits(name: str) -> str:
    return "".join(ch for ch in (name or "") if ch.isdigit())


def _mark_reshipped(rows: list[dict[str, Any]], snap: Snapshot) -> None:
    """Flag a parcel (or a not-dispatched order) that never arrived but was sent again, so it leaves the delay figures.
    Three signals, strongest first:
      1. a replacement order says "replacement for #NNNN" (same store): every undelivered parcel of #NNNN placed
         before the replacement;
      2. a later parcel of the same order carries the same Shopify items;
      3. the order's own note says reshipped / resent and a later parcel exists: the earlier undelivered ones;
      4. a second Amazon MCF order; 5. another carrier delivered the order (the open parcel of a different carrier)."""
    by_order: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in rows:
        by_order.setdefault((r.get("store") or "", _digits(r["order_number"])), []).append(r)

    def flag(r: dict[str, Any], how: str, detail: str, new: dict[str, Any] | None = None) -> None:
        if r["cat"] == "delivered" or r.get("reshipped"):
            return
        r["reshipped"] = {
            "how": how,
            "detail": detail,
            "newOrder": (new or {}).get("order"),
            "newTracking": (new or {}).get("tracking"),
            "newCarrier": (new or {}).get("carrier"),
            "newStatus": (new or {}).get("status"),
            "newAt": (new or {}).get("at"),
        }

    for rp in snap.replacements or []:
        placed = ts(rp.get("placed_at"))
        new_rows = by_order.get((rp.get("store") or "", _digits(rp.get("name") or "")), [])
        best = next(
            (x for x in sorted(new_rows, key=lambda x: RANK.get(x["cat"], 9), reverse=True)), None
        )
        for ref in rp["refs"]:
            for r in by_order.get((rp.get("store") or "", ref), []):
                if (
                    r["order_number"] == rp.get("name")
                    or (placed and r["created"] and r["created"] > placed)
                    or (placed and r.get("shipped") and r["shipped"] > placed)
                ):  # sent after the replacement: not replaced by it
                    continue
                flag(
                    r,
                    "replacement_order",
                    f"Replacement order {rp.get('name')} was placed"
                    f"{' on ' + placed.date().isoformat() if placed else ''}.",
                    {
                        "order": rp.get("name"),
                        "tracking": (best or {}).get("tracking_number"),
                        "carrier": (best or {}).get("carrier_name"),
                        "status": (best or {}).get("cat"),
                        "at": rp.get("placed_at"),
                    },
                )

    for r in rows:  # 4. a second Amazon MCF order was sent for the same Shopify order
        sup = r.get("_mcf_superseded")
        if sup:
            flag(
                r,
                "second_amazon_order",
                f"A second Amazon MCF order ({sup.get('ref')}) was sent"
                f"{' on ' + str(sup['at'])[:10] if sup.get('at') else ''}.",
                {
                    "order": sup.get("order"),
                    "tracking": sup.get("tracking"),
                    "carrier": sup.get("carrier"),
                    "status": None,
                    "at": sup.get("at"),
                },
            )

    items = snap.items or {}
    for parcels in by_order.values():
        sent = sorted(
            (
                r
                for r in parcels
                if r["row_kind"] in ("tracking", "shipment", "amazon") and r["shipped"]
            ),
            key=lambda r: r["shipped"],
        )
        for i, old in enumerate(sent):
            later = [
                n
                for n in sent[i + 1 :]
                if (n["shipped"] - old["shipped"]).total_seconds() >= DAY
                and n.get("shipment_id") != old.get("shipment_id")
            ]
            if not later or old["cat"] == "delivered":
                continue
            mine = items.get(old.get("shipment_id") or "", set())
            same = [
                n for n in later if mine and mine & items.get(n.get("shipment_id") or "", set())
            ]
            if same:
                n = same[-1]
                flag(
                    old,
                    "sent_again",
                    f"The same items were sent again on {n['shipped'].date().isoformat()}.",
                    {
                        "order": n["order_number"],
                        "tracking": n["tracking_number"],
                        "carrier": n["carrier_name"],
                        "status": n["cat"],
                        "at": iso(n["shipped"]),
                    },
                )
            elif int(old.get("order_id") or 0) in (snap.reship_notes or set()):
                n = later[-1]
                flag(
                    old,
                    "note_says_reshipped",
                    "The order note says it was reshipped, and a later parcel was sent.",
                    {
                        "order": n["order_number"],
                        "tracking": n["tracking_number"],
                        "carrier": n["carrier_name"],
                        "status": n["cat"],
                        "at": iso(n["shipped"]),
                    },
                )

    # 5. the order was delivered by another parcel (from Shopify, Amazon's MCF data or the carrier), so an open parcel
    #    that stopped moving is the attempt that was replaced. Only a parcel sent BEFORE that delivery and with no scan
    #    since: one sent later (an exchange, more items) or still moving (a split) stays on the board. The delivered
    #    parcel must be from a different carrier, or (same carrier) sent RESHIP_GAP_DAYS or more after the open one:
    #    parcels sent together are a split, and one of them missing is a real problem.
    def carrier(r: dict[str, Any]) -> str:
        c = (r.get("carrier_name") or "").strip().lower()
        return "" if c in ("", "unknown carrier", "other") else c

    gap = amazon_mcf.RESHIP_GAP_DAYS * DAY
    for parcels in by_order.values():
        delivered = [r for r in parcels if r["cat"] == "delivered" and r.get("deliveredAt")]
        for old in parcels:
            if old["cat"] == "delivered" or old["row_kind"] not in (
                "tracking",
                "shipment",
                "amazon",
            ):
                continue
            sent_at = old.get("shipped")
            if not sent_at:
                continue
            moved_at = old.get("lastScan") or sent_at
            other = [n for n in delivered if _replaces(old, n, sent_at, moved_at, gap, carrier)]
            if not other:
                continue
            n = max(other, key=lambda x: iso(x.get("deliveredAt") or x.get("shipped")) or "")
            when = n.get("deliveredAt")
            how = (
                "delivered_by_other_carrier"
                if carrier(n) != carrier(old)
                else "delivered_by_later_parcel"
            )
            resent = ""
            if how == "delivered_by_later_parcel" and n.get("tracking_number") and n.get("shipped"):
                resent = f" ({n['tracking_number']}, sent {n['shipped'].date().isoformat()})"
            on = f" on {when.date().isoformat()}" if when else ""
            flag(
                old,
                how,
                f"{n['carrier_name'] or 'Another parcel'} delivered this order{on}{resent}.",
                {
                    "order": n["order_number"],
                    "tracking": n["tracking_number"],
                    "carrier": n["carrier_name"],
                    "status": n["cat"],
                    "at": iso(when or n.get("shipped")),
                },
            )


def _replaces(
    old: dict[str, Any],
    n: dict[str, Any],
    sent_at: datetime,
    moved_at: datetime,
    gap: float,
    carrier: Any,
) -> bool:
    """Rule 5: delivered parcel `n` replaced the open parcel `old` (sent at `sent_at`, last moved at `moved_at`)."""
    if (
        n is old
        or (n["deliveredAt"] - sent_at).total_seconds() < 2 * DAY
        or moved_at > n["deliveredAt"]
    ):
        return False
    if carrier(n) and carrier(old) and carrier(n) != carrier(old):
        return True
    return bool(n.get("shipped")) and (n["shipped"] - sent_at).total_seconds() >= gap


def flagged(ds: Dataset, r: dict[str, Any]) -> bool:
    m = ds.marks.get((r.get("store") or "", int(r.get("order_id") or 0)))
    return bool(m and m.get("flagged"))


# ------------------------------------------------------------------------------------------------ envelope / source
def freshness(snap: Snapshot, now: datetime) -> dict[str, Any]:
    """From ops.feed_freshness: the merge run (source shopify, kind import) and each store's direct Shopify read."""
    merge = [f for f in snap.feeds if f.get("source") == "shopify" and f.get("kind") == "import"]
    polls = [f for f in snap.feeds if f.get("source") == "shopify" and f.get("kind") == "poll"]
    shared = [
        f for f in snap.feeds if f.get("source") == "shopify" and f.get("kind") == "shopify.orders"
    ]
    if shared:
        # New database: the shared Shopify sync (one row per store, flowmerce.sync_job) is what keeps the board up to
        # date; Flowmerce runs no Shopify read or merge of its own there. Its 'skipped' rounds are not failures.
        # Any 'poll' / 'import' rows there are leftovers from trials of Flowmerce's own read (27 Nov 2026: two failed
        # test runs), so they must not hide a sync that ran minutes ago. The old database never has this kind.
        merge = polls = shared
    last_ok = max((t for t in (ts(f.get("last_ok_at")) for f in merge) if t), default=None)
    out: dict[str, Any] = {
        "lastChecked": iso(last_ok),
        "staleAfterHours": STALE_HOURS,
        "state": "fresh",
        "message": "",
        "stores": [
            {
                "store": f.get("store"),
                "lastOkAt": f.get("last_ok_at"),
                "status": f.get("last_status"),
                "error": (f.get("last_error") or "")[:200],
            }
            for f in polls
        ],
    }
    if not snap.feeds:
        out.update(
            state="unknown",
            message="The refresh history could not be read, so freshness cannot be confirmed.",
        )
        return out
    failed = [f for f in [*merge, *polls] if f.get("last_status") == "failed"]
    age = (now - last_ok).total_seconds() / 3600 if last_ok else None
    if age is None:
        out.update(state="no_runs", message="No refresh has finished yet.")
    elif age > STALE_HOURS:
        out.update(
            state="stale",
            message=f"No successful refresh in the last {STALE_HOURS} hours. These figures may be out of date.",
        )
    elif failed:
        f = failed[0]
        who = f.get("store") or "the merge"
        out.update(
            state="failed",
            message=f"The last refresh for {who} failed: {(f.get('last_error') or 'no reason recorded')[:160]}. Showing the last saved data.",
        )
    return out


def amazon_state(snap: Snapshot) -> dict[str, Any]:
    """The Amazon MCF data in Supabase (how much, where from, when Amazon was last checked) and the daily copy of the
    MCF sheet (last copy, its result, why it failed, the next one)."""
    run = next(
        (f for f in snap.feeds if f.get("source") == "amazon" and f.get("kind") == "import"), None
    )
    h, m = mcf_sync.sync_time()
    by_team = is_new_db(
        client()
    )  # new database: the database team fills Amazon MCF data, Flowmerce copies nothing
    sync: dict[str, Any] = {
        "schedule": "Filled by the database team" if by_team else f"Daily at {h:02d}:{m:02d} IST",
        "byDatabaseTeam": by_team,
        "lastOkAt": (run or {}).get("last_ok_at"),
        "lastAttemptAt": (run or {}).get("last_attempt_at"),
        "lastStatus": (run or {}).get("last_status"),
        "lastError": None if by_team else ((run or {}).get("last_error") or "")[:300] or None,
        "nextAt": None
        if by_team
        else iso(mcf_sync.next_run(datetime.now(UTC), ts((run or {}).get("last_ok_at")))),
    }
    failed = sync["lastStatus"] == "failed" and not by_team
    out = {
        "sync": sync,
        "problem": sync["lastError"] if failed else None,
        "serviceAccount": service_account_email()
        if failed and "shar" in (sync["lastError"] or "").lower()
        else None,
    }
    if not snap.mcf:
        return {
            "loaded": False,
            "source": None,
            "orders": 0,
            "packages": 0,
            "delivered": 0,
            "lastLoaded": None,
            **out,
        }
    sources = {p.get("_source") for p in snap.mcf}
    return {
        "loaded": True,
        "source": "sheet"
        if sources == {"sheet"}
        else "amazon_api"
        if sources == {"amazon_api"}
        else "mixed",
        "orders": len({p.get("sfo_id") for p in snap.mcf}),
        "packages": sum(1 for p in snap.mcf if p.get("package_number")),
        "delivered": sum(
            1 for p in snap.mcf if (p.get("tracking_status") or "").upper() == "DELIVERED"
        ),
        "lastLoaded": max((p.get("fetched_at") or "" for p in snap.mcf), default=None) or None,
        **out,
    }


@_memoized
def fedex_state(ds: Dataset) -> dict[str, Any]:
    """FedEx tracking on the data-source card: the last check (fedex.state) and where the board's
    open FedEx parcels stand with FedEx: asked about, received by FedEx, label only, unknown to
    FedEx."""
    open_ = _open_fedex(ds)
    acks = Counter((r.get("fedex") or {}).get("ack") or "unchecked" for r in open_)
    return {
        **fedex.state(ds.snap.feeds, ds.snap.fedex),
        "open": len(open_),
        "checked": len(open_) - acks["unchecked"],
        "received": acks["received"],
        "labelOnly": acks["label_only"] + acks["cancelled"],
        "notFound": acks["not_found"],
    }


@_memoized
def dhl_state(ds: Dataset) -> dict[str, Any]:
    """DHL tracking on the data-source card: the last check (dhl.state) and where the open DHL parcels stand."""
    open_ = _open_dhl(ds)
    acks = Counter((r.get("dhl") or {}).get("ack") or "unchecked" for r in open_)
    return {
        **dhl.state(ds.snap.feeds, ds.snap.dhl),
        "open": len(open_),
        "checked": len(open_) - acks["unchecked"],
        "received": acks["received"],
        "labelOnly": acks["label_only"] + acks["cancelled"],
        "notFound": acks["not_found"],
    }


def envelope(ds: Dataset, **payload: Any) -> dict[str, Any]:
    return {
        "brand": ds.brand,
        "scope": ds.brand,
        "source": {
            "state": "ok",
            "reason": "",
            "asOf": iso(ds.snap.loaded_at),
            "parts": {},
            "freshness": freshness(ds.snap, ds.now),
            "amazonMcf": amazon_state(ds.snap),
            "fedex": fedex_state(ds),
            "dhl": dhl_state(ds),
        },
        "notConfigured": [],
        **payload,
    }


# ------------------------------------------------------------------------------------------------ reports
def value_at_risk(ds: Dataset) -> dict[str, Any]:
    orders: dict[str, tuple[float, str]] = {}
    for r in ds.rows:
        if r["cat"] == "red" and r.get("total") is not None and r["order_number"] not in orders:
            orders[r["order_number"]] = (float(r["total"]), r.get("currency") or "")
    if not orders:
        return {"available": True, "orders": 0, "total": None, "currency": ""}
    currencies = {c for _, c in orders.values() if c}
    mixed = len(currencies) > 1
    return {
        "available": True,
        "orders": len(orders),
        "total": None if mixed else round(sum(v for v, _ in orders.values()), 2),
        "currency": next(iter(currencies), "USD"),
        "note": "Orders are in more than one currency, so no total is shown." if mixed else "",
    }


AMAZON_DELIVERED = re.compile(r"\bdelivered\b", re.I)
AMAZON_NOT_DELIVERED = re.compile(
    r"\b(not|un)\s*deliver|undeliverable|out for delivery|attempt", re.I
)


def delivered_orders(ds: Dataset) -> set[tuple[str, str]]:
    """(store, order number digits) of every order that has arrived, by any source. Every parcel of such an order is
    already delivered on the board (build); this is the same fact as a set, for checks from outside."""
    return {
        (r.get("store") or "", _digits(r["order_number"]))
        for r in ds.everything
        if r["cat"] == "delivered"
    }


def needs_person(r: dict[str, Any]) -> bool:
    """A parcel with a problem someone must act on, whatever its section: what the hand-check list shows, so the "Hand
    checks" figures count it too (a late parcel waiting for pickup is in both, 28 Dec 2026)."""
    return bool(r.get("issues"))


def exception_rows(ds: Dataset) -> list[dict[str, Any]]:
    """Every issue of the active parcels: those in the hand-check sections, those of late orders (one waiting
    for pickup still needs its customer told), and customs and carrier holds, which leave a parcel in its age section."""
    out: list[dict[str, Any]] = []
    for r in ds.active:
        for kind, detail in r["issues"]:
            t = EXC_TYPES[kind]
            out.append(
                {
                    "order": r["order_number"],
                    "key": r["key"],
                    "type": kind,
                    "label": t["label"],
                    "severity": t["severity"],
                    "detail": detail,
                    "carrier": r["carrier_name"] or "Unknown",
                    "tracking": "" if r["missingTracking"] else r["tracking_number"],
                    "days": r["days"],
                    "brand": r["brand"],
                    "shopifyUrl": shopify_url(r),
                    "section": r["cat"],
                    "archived": bool(r.get("archived")),
                    "waitingAmazon": bool(r.get("aftnWaiting")),
                    "partial": r.get("partial"),
                }
            )
    sev = {"high": 0, "medium": 1}
    out.sort(key=lambda x: (RANK[x["section"]], sev[x["severity"]], -(x["days"] or 0), x["order"]))
    return out


def exception_orders(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per order: its issues (one tag each, most severe first) across all its parcels. Keeps the first
    issue's fields at the top level so a row still reads like a single issue."""
    by: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for x in issues:  # issues arrive sorted: section, severity, then age
        by.setdefault((x["brand"] or "", x["order"]), []).append(x)
    out = []
    for xs in by.values():
        first = xs[0]
        seen: set[tuple[str, str]] = set()
        tags = []
        for x in xs:  # the same issue twice (same type and text) is one tag
            if (x["type"], x["detail"]) not in seen:
                seen.add((x["type"], x["detail"]))
                tags.append(x)
        out.append(
            {
                **first,
                "types": list(dict.fromkeys(x["type"] for x in tags)),
                "carrier": " / ".join(dict.fromkeys(x["carrier"] for x in tags)),
                "tracking": ", ".join(dict.fromkeys(x["tracking"] for x in tags if x["tracking"])),
                "days": max((x["days"] for x in tags if x["days"] is not None), default=None),
                "severity": "high"
                if any(x["severity"] == "high" for x in tags)
                else first["severity"],
                "issues": [
                    {
                        k: x[k]
                        for k in (
                            "type",
                            "label",
                            "severity",
                            "detail",
                            "carrier",
                            "tracking",
                            "key",
                        )
                    }
                    for x in tags
                ],
            }
        )
    return out


HEALTH = (  # key, label, tone, what to do (owner's audit, 4 Dec 2026)
    (
        "lost_no_step",
        "Lost or returned, no next step recorded",
        "crit",
        "Record Reshipped, Refunded or Claim filed on the order.",
    ),
    (
        "critical",
        "Critical: no carrier update for 9+ days",
        "crit",
        "Chase the carrier; flag it for escalation.",
    ),
    (
        "never_received",
        "Carrier never received it / number unknown",
        "crit",
        "Check the number on the carrier page and fix it in Shopify.",
    ),
    ("customs", "Customs paperwork needed", "warn", "Send what the carrier asks for."),
    (
        "held",
        "Carrier is holding it (address or delivery problem)",
        "crit",
        "Get the right address or details from the customer and give them to the carrier.",
    ),
    (
        "carrier_problem",
        "The carrier reports a problem or delay (on hold, information needed, delayed)",
        "warn",
        "Check it with the carrier and do what the carrier asks.",
    ),
    (
        "fulfilment_cancelled",
        "Fulfilment cancelled in Shopify, but the carrier shows the parcel moving",
        "warn",
        "Check it was sent; if so, fulfil the order again in Shopify with that number.",
    ),
    (
        "amazon_not_shipped",
        f"Amazon (MCF) has not shipped the request after {AMAZON_ANSWER_DAYS}+ days",
        "warn",
        "Check the order in Amazon Seller Central.",
    ),
    (
        "missing_tracking",
        "Dispatched with no tracking number",
        "warn",
        "Add the number in Shopify.",
    ),
    (
        "amazon_vs_shopify",
        "Amazon shipped it, Shopify not updated",
        "warn",
        "Add Amazon's tracking or mark it fulfilled in Shopify.",
    ),
    (
        "archived_problem",
        "Archived in Shopify, but the parcel has a problem",
        "warn",
        "Shopify no longer lists it as open: follow it here.",
    ),
    ("duplicate", "Same tracking number on two orders", "info", "Correct the number in Shopify."),
    (
        "partly_delivered",
        "Partly delivered: one parcel arrived, another is still on its way",
        "info",
        "Follow the open parcel; the order is not counted as delivered until it arrives.",
    ),
    (
        "aftn_no_amazon",
        "TikTok / Amazon shipping parcel Amazon has no record of (14+ days)",
        "warn",
        "Look it up in Amazon Seller Central or TikTok Seller Center.",
    ),
    (
        "scans_missing",
        "Carrier scans missing: Shopify has a newer scan than Flowmerce",
        "warn",
        "Check the carrier page: a hold or address problem may be hidden. The shared Shopify sync is losing scans.",
    ),
    (
        "aftn_unchecked",
        "AFTN parcels counted as delivered without Amazon's word",
        "info",
        "No Amazon status for them yet: counted as delivered (owner, 2 Dec).",
    ),
)
_HEALTH_ISSUES = {
    "never_received": (
        "invalid_tracking",
        "fedex_not_found",
        "fedex_not_received",
        "dhl_not_found",
        "dhl_not_received",
    ),
    "customs": ("customs_hold",),
    "held": ("carrier_hold", "carrier_pickup"),
    "carrier_problem": (
        "fedex_problem",
        "dhl_problem",
        "ups_problem",
        "usps_problem",
        "amazon_problem",
        "carrier_problem",
    ),
    "missing_tracking": ("missing_tracking",),
    "fulfilment_cancelled": ("fulfilment_cancelled",),
    "amazon_not_shipped": ("amazon_not_shipped",),
    "amazon_vs_shopify": ("amazon_not_in_shopify", "amazon_tracking_missing"),
    "duplicate": ("duplicate_tracking",),
    "aftn_no_amazon": ("aftn_no_amazon",),
}


SCANS_MISSING_GAP = timedelta(
    hours=1
)  # Shopify's newest scan is this much newer than the last one stored here
SCANS_MISSING_AGE = timedelta(
    hours=3
)  # and at least this old, so a sync that is a run or two behind does not trip it


def scans_missing(r: dict[str, Any], now: datetime) -> bool:
    """An open parcel whose newest carrier scan in Shopify is newer than the last scan the database has: the scans in
    between never reached it (CPC #7583: stored up to 14 Nov in the UK, Shopify has DHL's 17 Nov bad-address hold)."""
    sc = r.get("shopifyScan")
    if not sc or is_label_only(sc[1]):  # only a label in Shopify: no scan was lost
        return False
    when = sc[0]
    stored = ts(r["stored_last_scan_at"]) if "stored_last_scan_at" in r else r.get("lastScan")
    return now - when > SCANS_MISSING_AGE and (stored is None or when - stored > SCANS_MISSING_GAP)


def health_rows(ds: Dataset) -> list[tuple[str, dict[str, Any]]]:
    """(health key, parcel) for every open problem the health check counts; one parcel can be in several.
    Owner's check of the list, 9 Dec 2026: a lost or returned parcel that was already sent again (the board's
    "reshipped" signals) has its next step, and "archived" judges the parcel itself, not the worst parcel of its
    order (a parcel moving normally was listed because another parcel of the order had a problem)."""
    out: list[tuple[str, dict[str, Any]]] = []
    for r in ds.resolved or []:
        rs = r.get("resolved") or {}
        if (
            rs.get("by") == "carrier"
            and rs.get("outcome") in ("lost", "returned")
            and not r.get("reshipped")
        ):
            out.append(("lost_no_step", r))
    for r in ds.active:
        types = {k for k, _ in r.get("issues") or []}
        if r["cat"] == "red":
            out.append(("critical", r))
        for key, kinds in _HEALTH_ISSUES.items():
            if types & set(kinds):
                out.append((key, r))
        own = r.get("ownCat") or r["cat"]
        if r.get("archived") and (types or own in ("red", "orange", *HAND_CHECKS)):
            out.append(("archived_problem", r))
        if r.get("partial"):
            out.append(("partly_delivered", r))
        if scans_missing(r, ds.now):
            out.append(("scans_missing", r))
    for r in ds.everything:
        why = r.get("deliveredBy") or r.get("resolved") or {}
        if (why.get("detail") or "").startswith("Sent with Amazon shipping (AFTN"):
            out.append(("aftn_unchecked", r))
    return out


def health(ds: Dataset) -> dict[str, Any]:
    """The shipping health check: open problems by kind, counted in orders, worked out from the current board (rebuilt
    with every refresh), so it is never older than the board itself."""
    orders: dict[str, set[tuple[str, str]]] = {}
    for key, r in health_rows(ds):
        orders.setdefault(key, set()).add((r["brand"] or "", r["order_number"]))
    items = [
        {"key": k, "label": label, "tone": tone, "hint": hint, "orders": len(orders.get(k, ()))}
        for k, label, tone, hint in HEALTH
    ]
    act = {k for k, _, tone, _ in HEALTH if tone != "info"}
    return {
        "items": items,
        "needAction": len({o for k in act for o in orders.get(k, ())}),
        "checkedAt": iso(ds.now),
    }


def csv_health(ds: Dataset) -> tuple[str, int]:
    label = {k: lbl for k, lbl, _, _ in HEALTH}
    rank = {k: i for i, (k, *_) in enumerate(HEALTH)}
    rows = sorted(
        health_rows(ds), key=lambda x: (rank[x[0]], x[1]["brand"] or "", -(x[1]["days"] or 0))
    )
    return to_csv(
        [
            "problem",
            "brand",
            "order_number",
            "carrier_name",
            "tracking_number",
            "days_since_last_update",
            "last_scan_at",
            "last_scan",
            "shopify_newest_scan_at",
            "shopify_newest_scan",
            "archived_in_shopify",
            "shopify_admin",
        ],
        [
            [
                label[k],
                r["brand"],
                r["order_number"],
                r["carrier_name"],
                r["tracking_number"],
                r["days"],
                r["lastScan"],
                r.get("last_scan_text"),
                (r.get("shopifyScan") or (None, ""))[0],
                (r.get("shopifyScan") or (None, ""))[1],
                "yes" if r.get("archived") else "",
                shopify_url(r),
            ]
            for k, r in rows
        ],
    ), len(rows)


@_memoized
def checks(ds: Dataset) -> dict[str, Any]:
    issues = exception_rows(ds)
    rows = exception_orders(issues)
    return {
        "reshipped": reshipped_report(ds),
        "health": health(ds),
        "counts": {
            s: len({(r["brand"], r["order_number"]) for r in ds.active if r["cat"] == s})
            for s in HAND_CHECKS
        },
        # total = orders (one row each); counts = orders with that type, so an order with two tags counts in both
        "exceptions": {
            "total": len(rows),
            "issues": len(issues),
            "counts": {k: sum(1 for r in rows if k in r["types"]) for k in EXC_TYPES},
            "types": [
                {"key": k, "label": v["label"], "severity": v["severity"]}
                for k, v in EXC_TYPES.items()
            ],
            "rows": rows,
        },
    }


def kpis(ds: Dataset) -> list[dict[str, Any]]:
    active = ds.active
    counts = Counter(r["cat"] for r in active)
    spec = (
        ("", "Total active shipments", "neutral"),
        ("on_track", "On track (0-3 days)", "good"),
        ("yellow", "Yellow 4-5 days", "warn"),
        ("orange", "Orange 6-8 days", "orange"),
        ("red", "Critical 9+ days", "bad"),
        ("tracking_missing", "Tracking missing", "bad"),
        ("invalid", "Invalid tracking", "info"),
        ("checks", "Needs checks", "warn"),
        ("reshipped", "Reshipped, old parcel still open", "info"),
    )
    values = {"": len(active), "reshipped": len(ds.reshipped or [])}
    return [
        {
            "key": k,
            "label": label,
            "value": values[k] if k in values else counts.get(k, 0),
            "tone": tone,
        }
        for k, label, tone in spec
    ]


RESHIP_HOW = {
    "replacement_order": "Replacement order",
    "sent_again": "Same items sent again",
    "note_says_reshipped": "Note says reshipped",
    "second_amazon_order": "Second Amazon order",
    "delivered_by_other_carrier": "Delivered by another carrier",
    "delivered_by_later_parcel": "Delivered by a later parcel",
}


def reshipped_report(ds: Dataset) -> dict[str, Any]:
    rows = []
    for r in sorted(ds.reshipped or [], key=lambda r: -(r["days"] or 0)):
        rs = r["reshipped"]
        rows.append(
            {
                "order": r["order_number"],
                "key": r["key"],
                "brand": r["brand"],
                "carrier": r["carrier_name"] or "—",
                "shopifyUrl": shopify_url(r),
                "tracking": "" if r["missingTracking"] else r["tracking_number"],
                "oldCat": r["band"],
                "oldStatus": r["normalized_tracking_status"] or "",
                "lastScan": r.get("last_scan_text") or "",
                "days": r["days"],
                "stage": r["stage"],
                "how": rs["how"],
                "howLabel": RESHIP_HOW.get(rs["how"], rs["how"]),
                "detail": rs["detail"],
                "newOrder": rs.get("newOrder"),
                "newTracking": rs.get("newTracking"),
                "newCarrier": rs.get("newCarrier"),
                "newStatus": rs.get("newStatus"),
                "newAt": rs.get("newAt"),
                "action": "Close the old fulfilment in Shopify (or cancel the Amazon MCF order) so it stops showing as open.",
            }
        )
    return {
        "total": len(rows),
        "rows": rows,
        "counts": {k: sum(1 for x in rows if x["how"] == k) for k in RESHIP_HOW},
        "rule": "A parcel that never arrived but was sent again: a replacement order names it, a later parcel of the same "
        "order carries the same items, the order note says it was reshipped, a second Amazon order was sent, "
        "or another parcel delivered the order. These are left out of every delay figure.",
    }


HOME_TOP = 4


def problem_label(r: dict[str, Any]) -> str:
    """Why Home lists a parcel: its known problem, else its section. The section alone misleads: a customs hold of one
    day is On track, and a fresh parcel can sit in Orange because of another parcel of its order (29 Dec 2026)."""
    issues = r.get("issues")
    return str(EXC_TYPES[issues[0][0]]["label"] if issues else LABELS.get(r["cat"], r["cat"]))


def home_figures(ds: Dataset, brands: list[str]) -> dict[str, Any]:
    """Shipping figures for the Home page, from the same board the Shipping page shows (so the two always agree):
    the selected brands together (`all`), each brand on its own (`byBrand`, never added across brands by mistake) and
    the problems (Critical, or on the hand-check list, whatever its age), longest on the clock first."""
    since = ds.now - timedelta(days=30)

    def problem(r: dict[str, Any]) -> bool:
        return r["cat"] == "red" or r["cat"] in HAND_CHECKS or needs_person(r)

    def figures(rows: list[dict[str, Any]]) -> dict[str, Any]:
        active = [r for r in rows if r["cat"] != "delivered"]
        return {
            "active": len(active),
            "inTransit": len(active),
            "delivered30d": sum(
                1
                for r in rows
                if r["cat"] == "delivered" and r["deliveredAt"] and r["deliveredAt"] >= since
            ),
            "problems": sum(1 for r in active if problem(r)),
            "critical": sum(1 for r in active if r["cat"] == "red"),
            "handChecks": sum(1 for r in active if r["cat"] in HAND_CHECKS),
        }

    rows = [r for r in ds.rows if r["brand"] in brands]
    top = sorted(
        (r for r in rows if r["cat"] != "delivered" and problem(r)),
        key=lambda r: (-(r["days"] or 0), r["key"]),
    )[:HOME_TOP]
    allv = {
        **figures(rows),
        "asOf": iso(ds.now),
        "top": [
            {
                "order": r["order_number"],
                "brand": r["brand"],
                "carrier": r["carrier_name"] or "Unknown",
                "days": r["days"],
                "place": r.get("last_scan_place") or "",
                "trackingId": r.get("tracking_id") or r["key"],
                "label": problem_label(r),
            }
            for r in top
        ],
    }
    return {
        "all": allv,
        "byBrand": {b: figures([r for r in rows if r["brand"] == b]) for b in brands},
    }


AWAITING_SCAN = ("", "pending", "info_received")


def journey(ds: Dataset) -> list[dict[str, Any]]:
    """Where every dispatched parcel is, left to right, for the Overview journey strip. The three parcel stages split
    the active parcels by their tracking status, so they add up to the active total. `flags` are the sections sitting
    in that stage; `cat`/`status` say which list to open."""
    sent = ds.active
    waiting = [r for r in sent if (r["normalized_tracking_status"] or "") in AWAITING_SCAN]
    out = [r for r in sent if r["normalized_tracking_status"] == "out_for_delivery"]
    moving = [
        r
        for r in sent
        if (r["normalized_tracking_status"] or "") not in (*AWAITING_SCAN, "out_for_delivery")
    ]

    def flag(label: str, n: int, tone: str, cat: str = "") -> list[dict[str, Any]]:
        return [{"label": label, "value": n, "tone": tone, "cat": cat}] if n else []

    def flags(lst: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return (
            flag(
                "tracking missing",
                sum(1 for r in lst if r["cat"] == "tracking_missing"),
                "crit",
                "tracking_missing",
            )
            + flag(
                "invalid tracking", sum(1 for r in lst if r["cat"] == "invalid"), "info", "invalid"
            )
            + flag("critical", sum(1 for r in lst if r["cat"] == "red"), "crit", "red")
        )

    return [
        {
            "key": "dispatched",
            "label": "Sent, no carrier scan yet",
            "value": len(waiting),
            "flags": flags(waiting),
        },
        {"key": "in_transit", "label": "In transit", "value": len(moving), "flags": flags(moving)},
        {
            "key": "out_for_delivery",
            "label": "Out for delivery",
            "value": len(out),
            "flags": flags(out),
        },
        # same rule as delivery_report(ds, 30), so it matches the Overview's "Delivered, last 30 days"
        {
            "key": "delivered",
            "label": "Delivered, last 30 days",
            "value": sum(
                1
                for r in ds.rows
                if r["cat"] == "delivered"
                and r["deliveredAt"]
                and r["shipped"]
                and r["deliveredAt"] >= ds.now - timedelta(days=30)
            ),
            "flags": [],
        },
    ]


@_memoized
def summary(ds: Dataset) -> dict[str, Any]:
    active = ds.active
    critical = sum(1 for r in active if r["cat"] == "red")
    c = checks(ds)
    dr = delivery_report(ds, 30)
    return {
        "journey": journey(ds),
        "delivery30": {
            "delivered": dr["delivered"],
            "onTimePct": dr["onTimePct"],
            "avgDays": dr["avgDays"],
            "withPromisedDate": dr["withPromisedDate"],
        },
        "kpis": kpis(ds),
        "activeTotal": len(active),
        "critical": critical,
        "delivered": sum(1 for r in ds.rows if r["cat"] == "delivered"),
        "stage": {
            "dispatched": len(active),
            "delivered": sum(1 for r in ds.rows if r["cat"] == "delivered"),
        },
        "banner": (
            f"CRITICAL: {critical} shipment(s) have had no carrier update for {THRESH['red']}+ days. Escalate today."
            if critical
            else ""
        ),
        "valueAtRisk": value_at_risk(ds),
        "checks": c["counts"],
        "exceptions": c["exceptions"]["total"],
        "thresholds": {**THRESH, "noScanGrace": NO_SCAN_GRACE_DAYS},
        "totals": {"shipments": len(ds.everything), "afterExclusions": len(ds.rows)},
        "deliveredWindowDays": DELIVERED_KEEP_DAYS,
    }


def carriers_report(ds: Dataset) -> dict[str, Any]:
    by: dict[str, dict[str, Any]] = {}
    for r in ds.active:
        c = by.setdefault(
            r["carrier_name"] or "Unknown",
            {"n": 0, "crit": 0, "hand": 0, "days": [], "cats": Counter()},
        )
        c["n"] += 1
        c["cats"][r["cat"]] += 1
        if r["days"] is not None:
            c["days"].append(r["days"])
        if r["cat"] == "red":
            c["crit"] += 1
        if needs_person(r):
            c["hand"] += 1
    scored = []
    for name, c in sorted(by.items(), key=lambda kv: -kv[1]["n"]):
        pct = round(c["crit"] / c["n"] * 100)
        scored.append(
            {
                "carrier": name,
                "active": c["n"],
                "critical": c["crit"],
                "criticalPct": pct,
                "handChecks": c["hand"],
                "avgDays": round(sum(c["days"]) / len(c["days"])) if c["days"] else None,
                "health": "bad" if pct > 50 else "warn" if pct > 20 else "ok",
                "healthLabel": "Needs action" if pct > 50 else "Watch" if pct > 20 else "Healthy",
                "cats": {k: c["cats"].get(k, 0) for k in AGING_KEYS},
            }
        )
    return {
        "scorecard": scored,
        "heatmap": scored[:8],
        "categories": [{"key": k, "label": AGING_LABELS[k]} for k in AGING_KEYS],
    }


def _week(d: datetime) -> str:
    x = d.astimezone(UTC).date()
    return (x - timedelta(days=x.weekday())).isoformat()


def delivery_report(ds: Dataset, period: int) -> dict[str, Any]:
    """Parcels delivered in the last `period` days, dispatch to delivery. On time = by the end of the promised day;
    parcels without a promised date are left out of the on-time share (counted in delivered and average days)."""
    since = ds.now - timedelta(days=period)
    done = [
        r
        for r in ds.rows
        if r["cat"] == "delivered"
        and r["deliveredAt"]
        and r["deliveredAt"] >= since
        and r["shipped"]
    ]

    def days(r: dict[str, Any]) -> float:
        return max(0.0, float((r["deliveredAt"] - r["shipped"]).total_seconds()) / DAY)

    def pct(lst: list[dict[str, Any]]) -> int | None:
        promised = [r for r in lst if r["expected"]]
        return (
            round(
                sum(1 for r in promised if r["deliveredAt"] <= r["expected"]) / len(promised) * 100
            )
            if promised
            else None
        )

    def avg(lst: list[dict[str, Any]]) -> float | None:
        return round(sum(days(r) for r in lst) / len(lst), 1) if lst else None

    def group(key: Any) -> list[dict[str, Any]]:
        m: dict[str, list[dict[str, Any]]] = {}
        for r in done:
            m.setdefault(key(r), []).append(r)
        return sorted(
            (
                {"name": k, "delivered": len(v), "onTimePct": pct(v), "avgDays": avg(v)}
                for k, v in m.items()
            ),
            key=lambda g: -g["delivered"],
        )

    buckets = (
        ("1-2 days", 0, 3),
        ("3-4 days", 3, 5),
        ("5-6 days", 5, 7),
        ("7-8 days", 7, 9),
        ("9+ days", 9, 10**9),
    )
    weeks: dict[str, list[dict[str, Any]]] = {}
    for r in done:
        weeks.setdefault(_week(r["deliveredAt"]), []).append(r)
    return {
        "period": period,
        "delivered": len(done),
        "onTimePct": pct(done),
        "avgDays": avg(done),
        "withPromisedDate": sum(1 for r in done if r["expected"]),
        "distribution": [
            {"key": lb, "label": lb, "value": sum(1 for r in done if lo <= days(r) < hi)}
            for lb, lo, hi in buckets
        ],
        "byCarrier": [
            {
                "carrier": g["name"],
                "delivered": g["delivered"],
                "onTimePct": g["onTimePct"],
                "avgDays": g["avgDays"],
            }
            for g in group(lambda r: r["carrier_name"] or "Unknown")
        ],
        "byRegion": [
            {
                "region": g["name"],
                "delivered": g["delivered"],
                "onTimePct": g["onTimePct"],
                "avgDays": g["avgDays"],
            }
            for g in group(lambda r: r.get("ship_state") or "Unknown")[:8]
        ],
        "trend": [
            {"week": w, "onTimePct": pct(v), "delivered": len(v)} for w, v in sorted(weeks.items())
        ],
    }


def known_problem_tips(active: list[dict[str, Any]]) -> list[str]:
    """The Analytics tips on known problems, counted by problem and not by section: from day 4 a parcel with a problem
    is in Yellow, Orange or Critical (29 Dec 2026), and it still needs someone."""
    kinds = [
        {k for k, _ in r.get("issues") or [] if EXC_TYPES[k]["section"] not in NUMBER_SECTIONS}
        for r in active
    ]
    shopify = sum(1 for k in kinds if k & SHOPIFY_FIXES)
    other = sum(1 for k in kinds if k - SHOPIFY_FIXES)
    tips = []
    if shopify:
        tips.append(
            f"{shopify} parcels need a fix in Shopify (Amazon shipments Shopify does not know about, or a "
            "tracking number used twice)."
        )
    if other:
        tips.append(
            f"{other} parcels have a carrier, Amazon, customs or pickup problem. Hand checks shows the next step for each."
        )
    return tips


@_memoized
def analytics(ds: Dataset, period: int) -> dict[str, Any]:
    active = ds.active
    crit = sum(1 for r in active if r["cat"] == "red")
    hand = sum(1 for r in active if needs_person(r))
    day_list = [r["days"] for r in active if r["days"] is not None]
    count = Counter(r["cat"] for r in active)
    weeks = Counter(_week(r["created"]) for r in active if r["created"])
    week_rows = sorted(weeks.items())[-12:]
    cr = carriers_report(ds)
    car = cr["scorecard"][:8]
    dispatch: Counter[str] = Counter()
    dispatch_crit: Counter[str] = Counter()
    for r in active:
        d = WEEKDAYS[r["shipped"].astimezone(IST).weekday()] if r["shipped"] else "No date"
        dispatch[d] += 1
        if r["cat"] == "red":
            dispatch_crit[d] += 1
    labels = [d for d in WEEKDAYS if dispatch[d]] + (["No date"] if dispatch["No date"] else [])
    tips: list[str] = []
    if crit:
        tips.append(
            f"{crit} active shipments have had no carrier update for {THRESH['red']}+ days. Escalate these first "
            "(filter: Critical)."
        )
    worst = max(car, key=lambda c: c["critical"], default=None)
    if worst and worst["critical"]:
        tips.append(
            f"{worst['carrier']} has the most critical shipments ({worst['critical']}). Check them with this carrier first."
        )
    if count["tracking_missing"]:
        tips.append(
            f"{count['tracking_missing']} parcels were dispatched without a tracking number. Add it in Shopify."
        )
    if count["invalid"]:
        tips.append(
            f"{count['invalid']} parcels have a tracking number no carrier has reported "
            "anything on (for FedEx: a number FedEx does not know, or a label FedEx never "
            "received the parcel for). Check the numbers."
        )
    tips += known_problem_tips(active)
    return {
        "kpis": {
            "active": len(active),
            "critical": crit,
            "criticalPct": round(crit / len(active) * 100) if active else 0,
            "onTrackPct": round(count["on_track"] / len(active) * 100) if active else 0,
            "avgDays": round(sum(day_list) / len(day_list)) if day_list else None,
            "handChecks": hand,
            "carriersInUse": len({r["carrier_name"] or "Unknown" for r in active}),
            "valueAtRisk": value_at_risk(ds),
        },
        "aging": [{"key": k, "label": AGING_LABELS[k], "value": count[k]} for k in AGING_KEYS],
        "weeks": [{"week": w, "value": n} for w, n in week_rows],
        "carriers": [
            {
                "carrier": c["carrier"],
                "critical": c["critical"],
                "other": c["active"] - c["critical"],
            }
            for c in car
        ],
        "stage": [
            {"label": "Dispatched (active)", "value": len(active)},
            {
                "label": f"Delivered (last {DELIVERED_KEEP_DAYS} days)",
                "value": sum(1 for r in ds.rows if r["cat"] == "delivered"),
            },
        ],
        "dispatchDay": [
            {"day": d, "critical": dispatch_crit[d], "other": dispatch[d] - dispatch_crit[d]}
            for d in labels
        ],
        "insights": tips,
        "carriersReport": cr,
        "delivery": delivery_report(ds, period),
    }


# ------------------------------------------------------------------------------------------------ list
def _sort_key(sort: str) -> Any:
    def order_digits(n: str) -> int:
        d = "".join(ch for ch in n if ch.isdigit())
        return int(d) if d else 0

    return {
        "priority": lambda r: (RANK.get(r["cat"], 9), -(r["days"] or 0)),
        "order": lambda r: (order_digits(r["order_number"]), r["order_number"]),
        "oldest": lambda r: (-(r["days"] if r["days"] is not None else -1),),
    }[sort if sort in SORTS else "priority"]


def select_rows(
    ds: Dataset,
    q: str = "",
    carrier: str = "",
    cat: str = "",
    status: str = "",
    days: int = 0,
    sort: str = "priority",
    channel: str = "",
) -> list[dict[str, Any]]:
    needle = q.strip().lower()
    cutoff = ds.now - timedelta(days=days) if days else None
    out = []
    # Shipments > Delivered exists only with the order desk on; off, "delivered" lists nothing, as before 12 Dec
    delivered_list = cat == "delivered" and order_journey_on()
    source = (
        (ds.reshipped or [])
        if cat == "reshipped"
        else (ds.resolved or [])
        if cat in ("resolved", "lost")
        else delivered_shown(ds)
        if delivered_list
        else ds.rows
    )
    for r in source:
        if r["cat"] == "delivered" and not delivered_list:
            continue
        if cutoff and (not r["created"] or r["created"] < cutoff):
            continue
        if cat in ("reshipped", "resolved"):
            pass  # the whole list, filtered only by the fields below
        elif cat == "lost":  # Resolved as Lost, by the team or the carrier's word (owner, 5 Dec)
            if (r.get("resolved") or {}).get("outcome") != "lost":
                continue
        elif cat == "flagged":
            if not flagged(ds, r):
                continue
        elif cat and r["cat"] != cat:
            continue
        if carrier and r["carrier_name"] != carrier:
            continue
        if channel and r.get("channel") != channel:
            continue
        if status and r["normalized_tracking_status"] != status:
            continue
        if (
            needle
            and needle not in r["order_number"].lower()
            and needle not in r["tracking_number"].lower()
        ):
            continue
        out.append(r)
    # newest delivery first, whatever the sort asks: it is a record, not a work list
    if delivered_list:
        return out
    out.sort(key=_sort_key(sort))
    return out


def delivered_shown(ds: Dataset) -> list[dict[str, Any]]:
    """Parcels delivered in the last DELIVERED_SHOWN_DAYS calendar days in India time, today included (by delivery
    date, else order date), newest first. Shown only in Shipments > Delivered and the order search, never in the
    active lists or figures (owner, 12 Dec 2026)."""
    since = ds.now.astimezone(IST).date() - timedelta(days=DELIVERED_SHOWN_DAYS)
    recent = [
        (when, r)
        for r in ds.everything
        if r["cat"] == "delivered"
        and not r["excluded"]
        and (when := r.get("deliveredAt") or r.get("created")) is not None
        and when.astimezone(IST).date() >= since
    ]
    return [r for _, r in sorted(recent, key=lambda x: x[0], reverse=True)]


def shopify_url(r: dict[str, Any]) -> str:
    """The order's page in Shopify admin (admin.shopify.com/store/<store>/orders/<id>), or "" when the store or the
    Shopify order id is unknown (an Amazon-only row, an imported row without an id)."""
    from ..seo.config import config
    from .shopify_source import STORE_BRAND

    try:
        oid = int(r.get("order_id") or 0)
    except TypeError, ValueError:
        return ""
    b = config.brands.get(STORE_BRAND.get(r.get("store") or "", ""))
    shop = (b.shop_domain if b else "") or ""
    handle = shop[: -len(".myshopify.com")] if shop.endswith(".myshopify.com") else ""
    if oid <= 0 or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", handle):
        return ""
    return f"https://admin.shopify.com/store/{handle}/orders/{oid}"


def _sent_by_amazon(r: dict[str, Any]) -> bool:
    """A parcel Amazon (MCF) sent: an Amazon row, Amazon as the carrier, or a parcel carrying Amazon's own tracking
    number. An unknown carrier counts only when Amazon has data for the order."""
    if (
        r.get("row_kind") == "amazon"
        or r.get("kind") == "mcf"
        or "amazon" in (r.get("carrier_name") or "").lower()
    ):
        return True
    return bool(r.get("amazon_ref") or r.get("amazon_tracking")) and _amazon_parcel(r)


def _amazon_parcel(r: dict[str, Any]) -> bool:
    """Whether the order's Amazon (MCF) word belongs to THIS parcel. The board carries the order's latest Amazon status
    on every parcel of the order, so a FedEx parcel the team sent itself (# RBP8183) would otherwise read "Shipped by
    Amazon" with the USPS parcel's number."""
    # same box, Shopify has another number (# RBP8023), or Amazon handed it to a delivery partner (12 Dec 2026)
    if r["row_kind"] == "amazon" or r.get("amazon_same_parcel") or r.get("amazon_hand_off"):
        return True
    amazon_no = (r.get("amazon_tracking") or "").strip().upper()
    own = (r.get("tracking_number") or "").strip().upper()
    if (
        own.startswith("AFTN") and amazon_no
    ):  # linked to its Amazon package by the TikTok order id, else brand + order number (link_aftn)
        return True
    if amazon_no and own:
        return amazon_no == own
    carrier = r.get("carrier_name") or ""
    return r.get("kind") == "mcf" or "amazon" in carrier.lower() or unconfirmed_carrier(carrier)


def public_row(
    ds: Dataset, r: dict[str, Any], packages: dict[tuple[str, str], int]
) -> dict[str, Any]:
    """What the browser receives for one parcel. No note text, no customer data beyond city and state."""
    amazon = _amazon_parcel(r)
    cat = (
        "delivered"
        if r["cat"] == "delivered"
        else "resolved"
        if r.get("resolved")
        else "reshipped"
        if r.get("reshipped")
        else r["cat"]
    )
    own = r.get("ownCat") or r["band"]
    label = (
        LABELS["delivered"]
        if cat == "delivered"
        else f"Resolved: {r['resolved']['label']}"
        if cat == "resolved"
        else "Reshipped (old parcel)"
        if cat == "reshipped"
        else LABELS.get(cat, cat)
    )
    if cat in SECTIONS and own != cat:  # listed with the rest of its order
        label += f" (this parcel: {LABELS.get(own, own)})"
    return {
        "key": r["key"],
        "order": r["order_number"],
        "tracking": r["tracking_number"],
        "carrier": r["carrier_name"],
        "cat": cat,
        "band": r["band"],
        "ownCat": own,
        "agingCat": r["band"],
        "label": label,
        "days": r["days"],
        "stage": r["stage"],
        "exception": r["exc"],
        "scanAge": r["scanAge"],
        "status": r["normalized_tracking_status"],
        "orderCreatedAt": iso(r["created"]),
        "dispatchedAt": iso(r["shipped"]),
        "lastScanAt": iso(r["lastScan"]),
        "deliveredAt": iso(r.get("deliveredAt")),
        "lastScan": r.get("last_scan_text") or "",
        "expectedAt": r.get("eta"),
        "trackUrl": r.get("track_url") or "",
        "shopifyUrl": shopify_url(r),
        "manual": r["manual"],
        "packages": packages.get(_order_key(r), 1),
        "missingTracking": r["missingTracking"],
        "invalid": r["invalid"],
        "checkedUntil": iso(r.get("checkedUntil")),
        "flagged": flagged(ds, r),
        "brand": r["brand"],
        "partial": r.get("partial") if cat not in ("delivered", "resolved") else None,
        "channel": r.get("channel") or "",
        "waitingAmazon": bool(r.get("aftnWaiting")) and cat not in ("delivered", "resolved"),
        "city": r.get("ship_city"),
        "state": r.get("ship_state"),
        "trackingId": r.get("tracking_id"),
        "kind": r.get("kind"),
        "rowKind": r["row_kind"],
        "amazonStatus": r.get("amazon_status") if amazon else None,
        "amazonAt": r.get("amazon_at") if amazon else None,
        "amazonRef": r.get("amazon_ref") if amazon else None,
        "amazonTracking": r.get("amazon_tracking") if amazon else None,
        "reshipped": r.get("reshipped"),
        "resolved": r.get("resolved"),
        "deliveredBy": r.get("deliveredBy"),
        "fedex": r.get("fedex"),
        "dhl": r.get("dhl"),
        # archived in Shopify while still open here: it is no longer in Shopify's open orders, Flowmerce keeps it
        "archived": bool(r.get("archived")) and cat not in ("delivered", "resolved"),
        "issues": [
            {"type": k, "label": EXC_TYPES[k]["label"], "detail": d}
            for k, d in r.get("issues") or []
        ],
    }


def _packages(rows: list[dict[str, Any]]) -> dict[tuple[str, str], int]:
    """How many parcels each order has, by brand and order number: the two brands share order numbers (owner, 5 Dec
    2026), so a number alone would add one brand's parcels to the other's order (reviewer, 11 Dec 2026)."""
    return dict(Counter(_order_key(r) for r in rows if r["row_kind"] != "order"))


def _order_key(r: dict[str, Any]) -> tuple[str, str]:
    """One order across both brands: its brand and its order number."""
    return (r.get("brand") or "", r["order_number"])


def list_rows(ds: Dataset, page: int = 0, size: int = 25, **filters: Any) -> dict[str, Any]:
    out = select_rows(ds, **filters)
    size = max(1, min(size, 200))
    pages = max(1, -(-len(out) // size))
    page = max(0, min(page, pages - 1))
    pk = _packages(ds.rows)
    return {
        "total": len(out),
        "page": page,
        "size": size,
        "pages": pages,
        "deliveredDays": DELIVERED_SHOWN_DAYS,  # the screen names the Delivered window from here, never its own copy
        "rows": [public_row(ds, r, pk) for r in out[page * size : (page + 1) * size]],
        "facets": {
            "carriers": sorted({r["carrier_name"] for r in ds.rows if r["carrier_name"]}),
            "statuses": sorted(
                {
                    r["normalized_tracking_status"]
                    for r in ds.rows
                    if r["normalized_tracking_status"]
                }
            ),
            "tiktok": sum(
                1 for r in ds.rows if r.get("channel") == "tiktok" and r["cat"] != "delivered"
            ),
        },
    }


# ------------------------------------------------------------------------------------------------ order detail
def _find(ds: Dataset, order: str) -> list[dict[str, Any]]:
    """The board's rows of one order, one brand's only (_one_brand): the screen opens an order with its own brand, so
    the guard only stops a link or call made without one."""
    return _one_brand(order, [r for r in ds.everything if r["order_number"] == order])


def _unsent(ds: Dataset, order: str) -> list[dict[str, Any]]:
    """The snapshot's own rows of an order the board does not track (not dispatched yet, waiting at Amazon, or older
    than the board's window), as the snapshot has them, so it can still be opened and noted (owner, 12 Dec 2026)."""
    stores = set(brand_stores(ds.brand))
    return _one_brand(
        order,
        [
            r
            for r in ds.snap.rows
            if r.get("store") in stores
            and (r.get("order_name") or str(r.get("order_id") or "")) == order
        ],
    )


def _one_brand(order: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows, when they are one brand's order. Ridhi and Cotton Print Club share order numbers, so on both brands
    together a number that both use is refused with what to do (reviewer, 11 Dec 2026)."""
    found = {r.get("brand") or STORE_BRAND.get(r.get("store") or "", "") for r in rows}
    if len(found) > 1:
        from ..seo.config import config  # the brands' display names, kept in one place

        # Ridhi first, then any other name as it came
        brands = [b for b in BRAND_STORE if b in found] + sorted(found - set(BRAND_STORE))
        names = " and ".join(b.name if (b := config.brands.get(k)) else k for k in brands)
        raise HttpError(
            409,
            f"Order {order} exists in both {names}. Pick one brand at the top, then open the order again.",
            "two_brands",
        )
    return rows


def _events(tracking_ids: list[str]) -> dict[str, list[dict[str, Any]]]:
    if not tracking_ids:
        return {}
    rows = (
        client()
        .select(
            "tracking_scans",
            [
                (
                    "select",
                    "tracking_id,scanned_at,status,raw_status,message,city,province,country",
                ),
                ("tracking_id", f"in.({','.join(tracking_ids)})"),
                ("order", "scanned_at.asc"),
            ],
            limit=1000,
        )
        .rows
    )
    out: dict[str, list[dict[str, Any]]] = {}
    for e in rows:
        place = ", ".join(x for x in (e.get("city"), e.get("province"), e.get("country")) if x)
        desc = (
            e.get("message")
            or (e.get("raw_status") or e.get("status") or "").replace("_", " ").capitalize()
        )
        out.setdefault(e["tracking_id"], []).append(
            {
                "at": e.get("scanned_at"),
                "status": e.get("status"),
                "description": desc or "Carrier update",
                "location": place,
            }
        )
    return out


SHOPIFY_EVENTS_QUERY = """query($id: ID!) { order(id: $id) { fulfillments { trackingInfo { number }
  events(first: 100, sortKey: HAPPENED_AT, reverse: true) { nodes { happenedAt status message city province country } } } } }"""


def _shopify_events(store: str, order_id: Any) -> dict[str, list[dict[str, Any]]]:
    """Every carrier scan Shopify has for one order's parcels, by tracking number, oldest first: the history shown when
    the database has none (the shared sync fills no scan rows, 4 Dec 2026). One read-only request, made only when an
    order is opened. {} when Shopify cannot be read: the panel still shows the last scan."""
    from ..seo.config import config
    from ..seo.integrations import shopify

    b = config.brands.get(STORE_BRAND.get(store or "", ""))
    if b is None or not str(order_id or "").isdigit() or not shopify.configured(b):
        return {}
    try:
        data = shopify._gql(b, SHOPIFY_EVENTS_QUERY, {"id": f"gid://shopify/Order/{order_id}"})
    except Exception as e:  # noqa: BLE001 - an extra: the panel works without it
        logging.getLogger(__name__).warning("shipping: scan history not read from Shopify: %s", e)
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    for f in (data.get("order") or {}).get("fulfillments") or []:
        events = [
            {
                "at": e.get("happenedAt"),
                "status": (e.get("status") or "").lower() or None,
                "description": e.get("message")
                or (e.get("status") or "").replace("_", " ").capitalize()
                or "Carrier update",
                "location": ", ".join(
                    x for x in (e.get("city"), e.get("province"), e.get("country")) if x
                ),
            }
            for e in reversed((f.get("events") or {}).get("nodes") or [])
            if e.get("happenedAt")
        ]
        for t in f.get("trackingInfo") or []:
            if (t.get("number") or "").strip() and events:
                out[t["number"].strip().upper()] = events
    return out


def _amazon_events(r: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for e in r.get("amazon_events") or []:
        place = ", ".join(x for x in (e.get("city"), e.get("state"), e.get("country")) if x)
        delivered = "deliver" in (e.get("text") or "").lower()
        out.append(
            {
                "at": e.get("at"),
                "status": "delivered" if delivered else "in_transit",
                "description": f"Amazon: {e.get('text') or e.get('code') or 'update'}",
                "location": place,
            }
        )
    return out


def annotation(store: str, order_id: int) -> dict[str, Any]:
    m = (
        get("SELECT * FROM shipping_order_marks WHERE store = ? AND order_id = ?", store, order_id)
        or {}
    )
    notes = all_rows(
        "SELECT at, by, text FROM shipping_order_notes WHERE store = ? AND order_id = ? ORDER BY id DESC LIMIT 50",
        store,
        order_id,
    )
    return {
        "reviewedAt": m.get("reviewed_at"),
        "reviewedBy": m.get("reviewed_by"),
        "flagged": bool(m.get("flagged")),
        "flaggedAt": m.get("flagged_at"),
        "notes": notes,
        "outcome": m.get("outcome") if m.get("outcome") in TEAM_OUTCOMES else None,
        "outcomeLabel": OUTCOMES.get(m.get("outcome") or ""),
        "outcomeAt": m.get("outcome_at"),
        "outcomeBy": m.get("outcome_by"),
        "outcomeRef": m.get("outcome_ref") or None,
        "production": production_outcome(m),
    }


def production_outcome(m: dict[str, Any]) -> dict[str, Any] | None:
    """What the team recorded on an order not dispatched yet (PRODUCTION_OUTCOMES), from its marks row; None if nothing."""
    key = m.get("production_outcome") or ""
    if key not in PRODUCTION_OUTCOMES:
        return None
    return {
        "key": key,
        "label": PRODUCTION_OUTCOMES[key],
        "closes": key in PRODUCTION_CLOSES,
        "at": m.get("production_outcome_at"),
        "by": m.get("production_outcome_by"),
        "ref": m.get("production_outcome_ref") or None,
    }


def order_detail(ds: Dataset, order: str) -> dict[str, Any] | None:
    pkgs = _find(ds, order)
    if not pkgs:
        return None
    first = pkgs[0]
    parcels = pkgs
    ev = _events([p["tracking_id"] for p in parcels if p.get("tracking_id")])
    fx_ev = fedex.events(
        p["tracking_number"] for p in parcels if (p.get("fedex") or {}).get("found")
    )
    fx_ev.update(
        dhl.events(p["tracking_number"] for p in parcels if (p.get("dhl") or {}).get("found"))
    )
    # no stored history for a parcel with a number: read it from Shopify (one request for the whole order)
    need = [
        p
        for p in parcels
        if p.get("tracking_number")
        and not ev.get(p.get("tracking_id") or "")
        and not ((p.get("fedex") or p.get("dhl")) and fx_ev.get(fedex.norm(p["tracking_number"])))
        and not p.get("amazon_events")
    ]
    sh_ev = _shopify_events(first["store"], first.get("order_id")) if need else {}
    # every row of the order, as before (_find keeps one brand's order only)
    counts = dict(Counter(_order_key(r) for r in parcels))

    def action(r: dict[str, Any]) -> str:
        if r["cat"] == "delivered":
            by = r.get("deliveredBy")
            return f"Delivered. {by['detail']}" if by and by.get("detail") else ACTIONS["delivered"]
        if r.get("resolved"):
            rs = r["resolved"]
            who = (
                f"the team{' (' + rs['who'] + ')' if rs.get('who') else ''}"
                if rs["by"] == "team"
                else f"the carrier ({rs.get('detail') or 'last update'})"
            )
            return f"Resolved as {rs['label'].lower()} by {who}, so it is out of Critical and the delay figures. Nothing more to do here."
        if r.get("reshipped"):
            return f"Sent again: {r['reshipped']['detail']} Close the old fulfilment in Shopify so it stops showing as open."
        if r.get("issues"):
            return " ".join(d for _, d in r["issues"])
        return ACTIONS.get(r["band"], "Review manually.")

    return {
        "order": order,
        "excluded": first["excluded"],
        "brand": first["brand"],
        "shopifyUrl": shopify_url(first),
        "destination": {
            "city": first.get("ship_city") or "—",
            "state": first.get("ship_state") or "—",
        }
        if first.get("ship_city") or first.get("ship_state")
        else None,
        "items": [],
        "packages": [
            {
                **public_row(ds, r, counts),
                "action": action(r),
                "location": r.get("last_scan_place") or "",
                "source": r.get("source") or "",
                "checkedAt": r.get("last_check_ok_at"),
                "scanDescription": r.get("last_scan_text") or "",
                "events": (
                    fx_ev.get(fedex.norm(r["tracking_number"]))
                    if r.get("fedex") or r.get("dhl")
                    else None
                )
                # Amazon named the partner (amazon_mcf._one_tracking): Amazon's scans are that number's, not the
                # old Amazon number's record behind tracking_id
                or (_amazon_events(r) if r.get("amazon_hand_off") == "amazon" else None)
                or ev.get(r.get("tracking_id") or "", [])
                or _amazon_events(r)
                or sh_ev.get((r.get("tracking_number") or "").strip().upper(), []),
                "promisedAt": r.get("eta"),
                "deliveredAt": iso(r["deliveredAt"]),
                "rowKind": r["row_kind"],
            }
            for r in parcels
        ],
        "check": {
            "fulfillment": (first.get("fulfillment_status") or "").upper(),
            "financial": (first.get("financial_status") or "").upper(),
            "cancelled": bool(first.get("cancelled_at")),
            "notesSayDone": bool(first.get("note_done")),
            "createdAt": iso(first["created"]),
            "total": float(first["total"]) if first.get("total") is not None else None,
            "currency": first.get("currency") or "",
            "amazon": first.get("amazon_status"),
            "amazonAt": first.get("amazon_at"),
            "amazonRef": first.get("amazon_ref"),
            "amazonKnown": ds.snap.amazon,
        },
        "checkAvailable": True,
        "annotation": annotation(first["store"], int(first["order_id"])),
    }


FIND_MIN_CHARS = 3  # the order search waits for this many letters or digits
# orders shown for one search (owner, 12 Dec 2026: 5, so Today's triage below stays in view)
FIND_LIMIT = 5


def find_orders(ds: Dataset, q: str) -> list[dict[str, Any]]:
    """Orders whose number or any tracking number holds the text, each with where it is now (owner, 12 Dec 2026: one
    search that finds an order in production, shipping, delivered or closed). The order whose number is the text comes
    first, then other order numbers holding it, then tracking numbers; newest first within each. It searches everything
    the snapshot holds for the brand, tracked or not; [] for fewer than FIND_MIN_CHARS characters."""
    needle = re.sub(r"[^a-z0-9]", "", q.lower())
    if len(needle) < FIND_MIN_CHARS:
        return []
    stores = set(brand_stores(ds.brand))
    hits: dict[tuple[str, str], tuple[int, dict[str, Any]]] = {}
    raw: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in ds.snap.rows:
        if r.get("store") not in stores:
            continue
        number = r.get("order_name") or str(r.get("order_id") or "")
        key = (r.get("store") or "", number)
        raw.setdefault(key, []).append(r)
        rank = _find_rank(needle, number, r.get("tracking_number") or "")
        if rank is not None and rank < hits.get(key, (9, r))[0]:
            hits[key] = (rank, r)
    tracked: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in ds.everything:
        tracked.setdefault((r.get("store") or "", r["order_number"]), []).append(r)
    found = [
        (
            rank,
            {
                "order": number,
                "brand": STORE_BRAND.get(store, store),
                "placedAt": iso(ts(r.get("placed_at"))),
                "where": where_now(
                    tracked.get((store, number), []), raw[(store, number)], _production_mark(ds, r)
                ),
            },
        )
        for (store, number), (rank, r) in hits.items()
    ]
    newest = sorted(found, key=lambda f: f[1]["placedAt"] or "", reverse=True)
    return [f for _, f in sorted(newest, key=lambda f: f[0])][:FIND_LIMIT]


def _find_rank(needle: str, number: str, tracking: str) -> int | None:
    """0: the order number is the text; 1: the order number holds it; 2: a tracking number holds it; None: no match.
    Each field on its own, never a match across the two."""
    plain = re.sub(r"[^a-z0-9]", "", number.lower())
    if plain == needle or re.sub(r"[^0-9]", "", plain) == needle:
        return 0
    if needle in plain:
        return 1
    return 2 if needle in re.sub(r"[^a-z0-9]", "", tracking.lower()) else None


def _production_mark(ds: Dataset, r: dict[str, Any]) -> dict[str, Any] | None:
    """What the team recorded on this order before dispatch (Cancelled, On hold...), from the board's marks."""
    oid = str(r.get("order_id") or "")
    if not oid.isdigit():
        return None
    return production_outcome(ds.marks.get((r.get("store") or "", int(oid)), {}))


def where_now(
    rows: list[dict[str, Any]], raw: list[dict[str, Any]], team: dict[str, Any] | None = None
) -> str:
    """Where an order is now, in a few words: from the board's rows of it, else from its snapshot rows (`raw`) and what
    the team recorded before dispatch (`team`, production_outcome). A parcel still open comes first: an order with one
    parcel delivered and another on its way stays open (owner, 4 Dec 2026), so it is never called "Delivered". Nor is
    an order Shopify shows only partly fulfilled: the rest is still to be dispatched (#7157, 12 Dec 2026)."""
    if still_open := _open_parcels(rows):
        worst = min(still_open, key=lambda r: SECTIONS.index(r["cat"]))
        part = worst.get("partial")
        delivered = f" · {part['delivered']} of {part['of']} parcels delivered" if part else ""
        return f"Shipping: {LABELS[worst['cat']]}{delivered}"
    if _rest_not_sent(raw) and not (team and team["closes"]):
        return PARTLY_SENT_LABEL
    if any(r["cat"] == "delivered" for r in rows):
        return "Delivered"
    if done := next((r["resolved"] for r in rows if r.get("resolved")), None):
        return f"Resolved: {done['label']}"
    if excluded := next((r["excluded"] for r in rows if r["excluded"]), None):
        return str(excluded).capitalize()
    if any(r.get("cancelled_at") for r in raw):
        return "Cancelled"
    if any(r.get("reshipped") for r in rows):
        return "Reshipped"
    if sent_before_window(raw):
        return UNTRACKED_LABEL
    if team:
        return (
            f"Closed before dispatch: {team['label']}"
            if team["closes"]
            else f"Not dispatched yet, {team['label'].lower()}"
        )
    return "Not dispatched yet"


def _open_parcels(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The order's parcels still in a shipping section: not reshipped, resolved, cancelled or refunded."""
    return [
        r
        for r in rows
        if r.get("cat") in SECTIONS
        and not r.get("reshipped")
        and not r.get("resolved")
        and not r["excluded"]
    ]


UNTRACKED_LABEL = "Dispatched, older than the tracking window"
PARTLY_SENT_LABEL = "Partly dispatched: the rest is not dispatched yet"


def _rest_not_sent(raw: list[dict[str, Any]]) -> bool:
    """Whether Shopify shows the order only partly fulfilled, not cancelled or refunded: part of it still waits to be
    dispatched, as on the In production page."""
    return any(
        "PARTIAL" in (r.get("fulfillment_status") or "").upper()
        and not r.get("cancelled_at")
        and "REFUNDED" not in (r.get("financial_status") or "").upper()
        for r in raw
    )


def sent_before_window(raw: list[dict[str, Any]]) -> bool:
    """The snapshot shows the order was dispatched (a parcel with a dispatch date, or Shopify fulfilled), though the
    board no longer follows it: sent more than TRACK_DAYS ago (Amazon: AMAZON_TRACK_DAYS). Never "not dispatched"."""
    return any(
        (r.get("row_kind") != "order" and r.get("shipped_at"))
        or (r.get("fulfillment_status") or "").upper() in ("FULFILLED", "PARTIALLY_FULFILLED")
        for r in raw
    )


def unsent_detail(ds: Dataset, order: str) -> dict[str, Any] | None:
    """The order panel of an order the board does not track (not dispatched yet, or out of its window): no parcels,
    the same order check and team actions (owner, 12 Dec 2026). None when the snapshot has no such order."""
    rows = _unsent(ds, order)
    if not rows:
        return None
    first = next((r for r in rows if r.get("row_kind") == "order"), rows[0])
    oid = str(first.get("order_id") or "")
    paid = (first.get("financial_status") or "").upper()
    return {
        "order": order,
        "excluded": "cancelled"
        if first.get("cancelled_at")
        else "refunded"
        if paid in ("REFUNDED", "PARTIALLY_REFUNDED")
        else None,
        "brand": STORE_BRAND.get(first.get("store") or "", ""),
        "shopifyUrl": shopify_url(first),
        "destination": None,
        "items": [],
        "packages": [],
        "sentUntracked": UNTRACKED_LABEL if sent_before_window(rows) else None,
        "check": {
            "fulfillment": (first.get("fulfillment_status") or "").upper(),
            "financial": paid,
            "cancelled": bool(first.get("cancelled_at")),
            "notesSayDone": bool(first.get("note_done")),
            "createdAt": iso(ts(first.get("placed_at"))),
            "total": float(first["total"]) if first.get("total") is not None else None,
            "currency": first.get("currency") or "",
            "amazon": first.get("amazon_status"),
            "amazonAt": first.get("amazon_at"),
            "amazonRef": first.get("amazon_ref"),
            "amazonKnown": ds.snap.amazon,
        },
        "checkAvailable": True,
        # an Amazon-only record has no Shopify order id, so nothing can be noted on it
        "annotation": annotation(first["store"], int(oid)) if oid.isdigit() else None,
    }


def _set_production_outcome(store: str, oid: int, key: str, ref: str, at: str, by: str) -> None:
    """Record what happened to an order not dispatched yet. Moved and On hold need to say where or why; the text is
    kept plain and short (it is shown back on the screen as text, never as HTML)."""
    key = (key or "").strip().lower()
    if key not in PRODUCTION_OUTCOMES:
        raise HttpError(
            400, f"Choose one of: {', '.join(PRODUCTION_OUTCOMES.values())}.", "bad_request"
        )
    why = re.sub(r"\s+", " ", ref or "").strip()[:120]
    if key in ("moved", "on_hold") and not why:
        need = "where the order went" if key == "moved" else "why the order is on hold"
        raise HttpError(400, f"Write {need} first.", "bad_request")
    run(
        "UPDATE shipping_order_marks SET production_outcome = ?, production_outcome_at = ?, "
        "production_outcome_by = ?, production_outcome_ref = ? WHERE store = ? AND order_id = ?",
        key,
        at,
        by,
        why or None,
        store,
        oid,
    )


def annotate(
    ds: Dataset, order: str, action: str, text: str, by: str, ref: str = ""
) -> dict[str, Any]:
    pkgs = _find(ds, order) or _unsent(ds, order)
    if not pkgs or not str(pkgs[0].get("order_id") or "").isdigit():
        raise HttpError(404, f"No order {order} found in Shopify for this brand.", "not_found")
    store, oid = pkgs[0]["store"], int(pkgs[0]["order_id"])
    at = db_now()
    run("INSERT OR IGNORE INTO shipping_order_marks (store, order_id) VALUES (?, ?)", store, oid)
    if action == "check":
        run(
            "UPDATE shipping_order_marks SET reviewed_at = ?, reviewed_by = ? WHERE store = ? AND order_id = ?",
            at,
            by,
            store,
            oid,
        )
    elif action == "uncheck":
        run(
            "UPDATE shipping_order_marks SET reviewed_at = NULL, reviewed_by = NULL WHERE store = ? AND order_id = ?",
            store,
            oid,
        )
    elif action == "flag":
        run(
            "UPDATE shipping_order_marks SET flagged = 1, flagged_at = ?, flagged_by = ? WHERE store = ? AND order_id = ?",
            at,
            by,
            store,
            oid,
        )
    elif action == "unflag":
        run(
            "UPDATE shipping_order_marks SET flagged = 0, flagged_at = NULL, flagged_by = NULL WHERE store = ? AND order_id = ?",
            store,
            oid,
        )
    elif action == "note":
        t = (text or "").strip()
        if not t:
            raise HttpError(400, "Write a note first.", "bad_request")
        run(
            "INSERT INTO shipping_order_notes (store, order_id, at, by, text) VALUES (?,?,?,?,?)",
            store,
            oid,
            at,
            by,
            t[:500],
        )
    elif action == "outcome":
        outcome = (text or "").strip().lower()
        if outcome not in TEAM_OUTCOMES:
            raise HttpError(
                400, f"Outcome must be one of: {', '.join(TEAM_OUTCOMES)}.", "bad_request"
            )
        clean = (
            re.sub(r"[^A-Za-z0-9 #/_.-]", "", ref or "").strip()[:60]
            if outcome in REF_OUTCOMES
            else ""
        )
        run(
            "UPDATE shipping_order_marks SET outcome = ?, outcome_at = ?, outcome_by = ?, outcome_ref = ? "
            "WHERE store = ? AND order_id = ?",
            outcome,
            at,
            by,
            clean or None,
            store,
            oid,
        )
    elif action == "production":
        _set_production_outcome(store, oid, text, ref, at, by)
    elif action == "clear_production":
        run(
            "UPDATE shipping_order_marks SET production_outcome = NULL, production_outcome_at = NULL, "
            "production_outcome_by = NULL, production_outcome_ref = NULL WHERE store = ? AND order_id = ?",
            store,
            oid,
        )
    elif action == "clear_outcome":
        run(
            "UPDATE shipping_order_marks SET outcome = NULL, outcome_at = NULL, outcome_by = NULL, outcome_ref = NULL "
            "WHERE store = ? AND order_id = ?",
            store,
            oid,
        )
    else:
        raise HttpError(400, "Unknown action.", "bad_request")
    if action in (
        "outcome",
        "clear_outcome",
    ):  # the outcome moves parcels between lists: rebuild them
        fresh = build(ds.brand, now=ds.now, snap=ds.snap)
        ds.rows, ds.everything, ds.marks, ds.reshipped, ds.resolved = (
            fresh.rows,
            fresh.everything,
            fresh.marks,
            fresh.reshipped,
            fresh.resolved,
        )
    else:
        ds.marks = _marks(brand_stores(ds.brand))
    ds.memo.clear()  # this board changed in place: its figures must be worked out again
    forget_built()  # other brands' boards still show the old mark: rebuild them
    detail = order_detail(ds, order) or unsent_detail(ds, order)
    if detail is None:  # found a moment ago, so only a concurrent reload can cause this
        raise HttpError(404, "No shipment found for that order.", "not_found")
    return detail


# ------------------------------------------------------------------------------------------------ CSV
def _cell(v: Any) -> str:
    if v is None:
        return ""
    text = iso(v) if isinstance(v, datetime) else str(v)
    return (
        "'" + (text or "") if (text or "")[:1] in ("=", "+", "-", "@", "\t", "\r") else (text or "")
    )


def to_csv(header: list[str], rows: list[list[Any]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\n")
    w.writerow(header)
    for r in rows:
        w.writerow([_cell(v) for v in r])
    return buf.getvalue()


def csv_shipments(rows: list[dict[str, Any]]) -> str:
    """The Shipments list as a file. `known_problem` is there because a late order's section is its age (29 Dec 2026)."""
    return to_csv(
        [
            "brand",
            "order_number",
            "carrier_name",
            "tracking_number",
            "section",
            "days_since_last_update",
            "tracking_status",
            "order_created_at",
            "dispatched_at",
            "last_scan_at",
            "last_scan",
            "promised_delivery",
            "tracking_url",
            "known_problem",
        ],
        [
            [
                r["brand"],
                r["order_number"],
                r["carrier_name"],
                r["tracking_number"],
                r["cat"],
                r["days"],
                r["normalized_tracking_status"],
                r["created"],
                r["shipped"],
                r["lastScan"],
                r.get("last_scan_text"),
                r.get("eta"),
                r.get("track_url"),
                "; ".join(EXC_TYPES[k]["label"] for k, _ in r.get("issues") or []),
            ]
            for r in rows
        ],
    )


def csv_escalation(ds: Dataset) -> tuple[str, int]:
    rows = sorted(
        (r for r in ds.active if r["cat"] == "red" or flagged(ds, r)),
        key=lambda r: -(r["days"] or 0),
    )
    return to_csv(
        [
            "brand",
            "order_number",
            "carrier_name",
            "tracking_number",
            "days_since_last_update",
            "reason",
            "last_scan_at",
            "last_scan_description",
            "tracking_url",
        ],
        [
            [
                r["brand"],
                r["order_number"],
                r["carrier_name"],
                r["tracking_number"],
                r["days"],
                "critical" if r["cat"] == "red" else "flagged by team",
                r["lastScan"],
                r.get("last_scan_text"),
                r.get("track_url"),
            ]
            for r in rows
        ],
    ), len(rows)


# ------------------------------------------------------------------------------------------------ import preview
def import_carriers(ds: Dataset) -> list[str]:
    return sorted(
        {
            r["carrier_name"]
            for r in ds.everything
            if r["carrier_name"] and r["carrier_name"] != "Unknown carrier"
        }
    )


def preview_import(ds: Dataset, text: str) -> dict[str, Any]:
    """Checks a sheet (order_number, tracking_number, carrier) against the active parcels and says what WOULD change.
    It writes nothing, anywhere."""
    if len(text.encode("utf-8", "ignore")) > IMPORT_MAX_BYTES:
        raise HttpError(413, "That sheet is too large to preview.", "too_large")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise HttpError(400, "The sheet is empty.", "bad_request")
    parsed = list(csv.reader(lines))
    header = [h.strip().lower().replace(" ", "_") for h in parsed[0]]
    try:
        io_, it, ic = (
            header.index("order_number"),
            header.index("tracking_number"),
            header.index("carrier"),
        )
    except ValueError:
        raise HttpError(
            400, "The first row must have: order_number, tracking_number, carrier.", "bad_request"
        ) from None
    body = parsed[1:]
    if len(body) > IMPORT_MAX_ROWS:
        raise HttpError(
            400, f"At most {IMPORT_MAX_ROWS} rows can be previewed at once.", "bad_request"
        )

    def cell(row: list[str], i: int) -> str:
        return row[i].strip() if i < len(row) else ""

    sheet: list[dict[str, Any]] = [
        {"line": n + 2, "order": cell(r, io_), "tracking": cell(r, it), "carrier": cell(r, ic)}
        for n, r in enumerate(body)
    ]
    by_order: dict[str, list[dict[str, Any]]] = {}
    for r in ds.active:
        if r["row_kind"] != "order":
            by_order.setdefault(r["order_number"], []).append(r)
    dup = Counter((s["order"], s["tracking"]) for s in sheet if s["order"])
    allowed = {c.lower(): c for c in import_carriers(ds)}
    out = []
    for s in sheet:
        outcome, why = _check_row(s, dup, allowed, by_order)
        out.append(
            {
                **s,
                "carrier": allowed.get(s["carrier"].lower(), s["carrier"]),
                "outcome": outcome,
                "message": why,
            }
        )
    counts = Counter(o["outcome"] for o in out)
    return {
        "previewOnly": True,
        "rows": out,
        "counts": {
            k: counts[k] for k in ("will_update", "skip_has_tracking", "ambiguous", "error")
        },
        "carriers": list(allowed.values()),
        "note": "Preview only. Nothing was changed in Shopify, Supabase or Flowmerce.",
    }


def _check_row(
    s: dict[str, Any],
    dup: Counter[tuple[str, str]],
    allowed: dict[str, str],
    by_order: dict[str, list[dict[str, Any]]],
) -> tuple[str, str]:
    if not s["order"]:
        return "error", "Order number is missing."
    if dup[(s["order"], s["tracking"])] > 1:
        return "error", "Duplicate row in this sheet."
    if not s["tracking"]:
        return "error", "Tracking number is missing."
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{5,39}", s["tracking"]):
        return (
            "error",
            "Tracking number looks wrong (letters, digits and dashes, 6 to 40 characters).",
        )
    if s["carrier"].lower() not in allowed:
        return "error", "Carrier must be one of: " + ", ".join(allowed.values()) + "."
    pkgs = by_order.get(s["order"])
    if not pkgs:
        return "error", "Order not found among active parcels."
    blank = [p for p in pkgs if p["missingTracking"]]
    if not blank:
        return "skip_has_tracking", "Every parcel of this order already has a tracking number."
    if len(blank) > 1:
        return (
            "ambiguous",
            f"{len(blank)} parcels of this order have no tracking number. Choose one.",
        )
    return (
        "will_update",
        "Would add this tracking number to the one parcel without one (preview only).",
    )


def sample_sheet(ds: Dataset) -> str:
    blank = [r for r in ds.active if r["row_kind"] == "shipment" and r["missingTracking"]][:3]
    has = next((r for r in ds.active if r["tracking_number"]), None)
    carrier = (import_carriers(ds) or ["USPS"])[0]
    lines = ["order_number,tracking_number,carrier"]
    lines += [
        f"{r['order_number']},EXAMPLE{1000001 + i},{r['carrier_name'] or carrier}"
        for i, r in enumerate(blank)
    ]
    if has:
        lines.append(f"{has['order_number']},EXAMPLE2000002,{has['carrier_name'] or carrier}")
    lines.append(f"#000000,EXAMPLE3000003,{carrier}")
    lines.append(f"{blank[0]['order_number'] if blank else '#000001'},12,{carrier}")
    return "\n".join(lines)

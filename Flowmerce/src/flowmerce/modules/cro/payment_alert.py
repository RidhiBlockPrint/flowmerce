"""CRO > Action plan > "What to do now", the two payment alerts (owner, 18 Dec 2026, "payment fail
alert"; docs/plans/cro-decisions.md, section 4). Read only; nothing is stored and nothing is sent.

1. No orders: so many orders usually come in the time since the last one that the checkout may be
   broken. From our own order copy, so it is known within about 15 minutes of a sync.
2. Failed payments: many payment tries failed on one day. From Shopify's payment report, which runs
   about 16 hours late (measured 18 Dec 2026), so it speaks of a day that is over.

The limits were tried on the stores' past days (18 Dec 2026). No orders: the quietest spell in 33
days missed 9.7 usual orders at Ridhi and 6.3 at Cotton Print Club, so 12 and 8 gave no false alert.
Failed payments: 4 days in 90 at Ridhi, 6 at Cotton Print Club.

Both cards say "check", never "payments are broken": a quiet day looks the same.

Errors: nothing fails loudly here. The two reads are apart, so when Shopify does not answer, the
no-orders alert still works. A failed read is named by decisions.read_facts (and logged). An order
copy that is late, or a payment report that has not caught up with our orders, is not judged and is
named by `not_judged`.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from . import conversion, data, traffic
from .alarms import STALE_AFTER
from .config import cro_client, is_new_db
from .payments import METRICS
from .store_gaps import URGENT, Card

HISTORY_DAYS = 28  # what is usual, from this many complete days
RECENT_DAYS = 7  # ... brought down when the last week was slower, as after a sale
MISSED = {"RBP": 12.0, "CPC": 8.0}  # usual orders that did not come, before the alert
MISSED_OTHER = 12.0
MIN_FAILED = 5  # failed tries in one day
FAILED_SHARE = 0.10  # and per shopper who tried to pay
COVERED = 0.8  # the report counts as complete once it holds this share of the day's orders
REPORT_DAYS = 2  # yesterday, else the day before; older than that is not news

HOUR = timedelta(hours=1)


@dataclass(frozen=True)
class Silence:
    """The time since the last order. `missed`: the orders that usually come in that time."""

    last: datetime  # store time
    until: datetime  # store time: the last good sync
    hours: float
    missed: float


@dataclass(frozen=True)
class OrderFlow:
    """`silence` None: the order copy is late, so nobody can say."""

    silence: Silence | None


@dataclass(frozen=True)
class PaymentDay:
    """One complete day of Shopify's payment report. `usual`: failed tries per shopper in the
    HISTORY_DAYS before it, None when nobody paid then."""

    day: date
    shoppers: int
    paid: int
    failed: int
    usual: float | None


@dataclass(frozen=True)
class PaymentReport:
    """`day` None: the report has not caught up with our orders yet."""

    day: PaymentDay | None


# ------------------------------------------------------------------------------ the rules (pure)
def usual_by_hour(placed: Iterable[datetime], today: date, tz: ZoneInfo) -> list[float]:
    """Orders that usually come in each hour of the store's day: the average of the last
    HISTORY_DAYS complete days, brought down when the last RECENT_DAYS were slower."""
    local = [t.astimezone(tz) for t in placed]
    first, recent = today - timedelta(days=HISTORY_DAYS), today - timedelta(days=RECENT_DAYS)
    past = [t for t in local if first <= t.date() < today]
    if not past:
        return [0.0] * 24
    a_day = len(past) / HISTORY_DAYS
    lately = sum(t.date() >= recent for t in past) / RECENT_DAYS
    pace = min(1.0, lately / a_day)
    by_hour = Counter(t.hour for t in past)
    return [by_hour[h] / HISTORY_DAYS * pace for h in range(24)]


def silence(placed: Iterable[datetime], last: datetime, until: datetime, tz: ZoneInfo) -> Silence:
    """How long no order came after `last`, up to `until` (the last good sync), and how many
    usually come in that time, by the orders in `placed`."""
    usual = usual_by_hour(placed, until.astimezone(tz).date(), tz)
    until = max(until, last)  # an order can arrive between two syncs
    missed, t = 0.0, last
    while t < until:
        end = min(until, t.replace(minute=0, second=0, microsecond=0) + HOUR)
        missed += usual[t.astimezone(tz).hour] * ((end - t) / HOUR)
        t = end
    return Silence(last.astimezone(tz), until.astimezone(tz), (until - last) / HOUR, missed)


def payment_day(
    rows: Iterable[dict[str, Any]], orders: Mapping[date, int], today: date
) -> PaymentDay | None:
    """The newest complete day the report has caught up with, compared with our own orders."""
    by_day = {
        date.fromisoformat(str(r["day"])[:10]): [int(traffic.num(r.get(m))) for m in METRICS]
        for r in rows
        if r.get("day")
    }
    for back in range(1, REPORT_DAYS + 1):
        day = today - timedelta(days=back)
        shoppers, paid, failed = by_day.get(day, [0, 0, 0])
        if not shoppers or paid < orders.get(day, 0) * COVERED:
            continue
        past = [day - timedelta(days=i + 1) for i in range(HISTORY_DAYS)]
        before = [by_day.get(d, [0, 0, 0]) for d in past]
        tried = sum(b[0] for b in before)
        return PaymentDay(
            day, shoppers, paid, failed, sum(b[2] for b in before) / tried if tried else None
        )
    return None


# ------------------------------------------------------------------------------------- the cards
def _hours(hours: float) -> str:
    n = max(1, round(hours))
    return f"{n} hour{'' if n == 1 else 's'}"


def _time(t: datetime) -> str:
    return f"{t.hour % 12 or 12}:{t:%M} {t:%p}"


def _clock(t: datetime) -> str:
    return f"{t.day} {t:%b} at {_time(t)}"


def _no_orders(store: str, flow: OrderFlow) -> list[Card]:
    s = flow.silence
    if s is None or s.missed < MISSED.get(store, MISSED_OTHER):
        return []
    return [
        Card(
            key="no_orders",
            title=f"Check the checkout now: no order for {_hours(s.hours)}",
            why=f"About {round(s.missed)} orders usually come in this time, but none has come "
            f"since {_clock(s.last)} (store time; last look {_time(s.until)}). The checkout or the "
            "payments may have stopped. A quiet day can look the same, so check first.",
            steps=[
                "Open the store in a private window on a phone, add a product and go to the "
                "payment step. The card fields must open. Stop before paying.",
                "In Shopify, open Settings > Payments. Look for a warning, or a way to pay that "
                "is switched off.",
                "Open shopifystatus.com: Shopify itself may have a problem.",
                "Was the theme or an app changed today? Ask the developer to undo it.",
                "Still broken? Write to Shopify support from the Shopify admin.",
            ],
            watch="This card goes away by itself within about half an hour of the next order.",
            order=URGENT,
        )
    ]


def _failed(report: PaymentReport) -> list[Card]:
    d = report.day
    if d is None or d.failed < MIN_FAILED or d.failed < d.shoppers * FAILED_SHARE:
        return []
    on = f"{d.day.day} {d.day:%b}"
    lost = max(0, d.shoppers - d.paid)
    usual = f" Usually it is about {d.usual * 100:.0f} in 100." if d.usual is not None else ""
    gave_up = (
        f" {lost} of them did not pay in the end."
        if lost > 1
        else " One of them did not pay in the end."
        if lost
        else " All of them paid in the end."
    )
    return [
        Card(
            key="payments_failed",
            title=f"Find out why payments failed on {on}",
            why=f"{d.failed} payment tries failed, and {d.shoppers} shoppers tried to pay: "
            f"{d.failed / d.shoppers * 100:.0f} for every 100.{usual}{gave_up}",
            steps=[
                "In Shopify, open Settings > Payments. Look for a warning, or a setting that was "
                "changed that day.",
                f"Open Orders > Abandoned checkouts and look at a few from {on}: the timeline can "
                "say why a payment failed.",
                "Many failed tries from one person or for tiny amounts can be somebody testing "
                "stolen cards. Tell Shopify support at once.",
                "If it happens again the next day, send Shopify support the numbers below.",
            ],
            watch="Shopify gives these numbers about a day late. This card goes away by itself "
            "when the next day is fine.",
            facts=[
                f"Shoppers who tried to pay on {on}: {d.shoppers}",
                f"Shoppers who paid: {d.paid}",
                f"Payment tries that failed: {d.failed}",
            ],
            order=URGENT,
        )
    ]


def cards(store: str, flow: OrderFlow | None, report: PaymentReport | None) -> list[Card]:
    """The payment alerts of one store, the one of this moment first (pure)."""
    return [*(_no_orders(store, flow) if flow else []), *(_failed(report) if report else [])]


def not_judged(flow: OrderFlow | None, report: PaymentReport | None) -> list[str]:
    """What was read but is too late to judge by (pure)."""
    out = []
    if flow and flow.silence is None:
        out.append("orders of the last hours (our order copy is late)")
    if report and report.day is None:
        out.append("failed payments (Shopify's report or our order copy is late)")
    return out


# ------------------------------------------------------------------------------------ the reading
def _synced(store: str) -> datetime | None:
    """When our order copy was last brought up to date; None when the last sync failed."""
    state = data.sync_state(store) or {}
    return data.parse_ts(state.get("last_run_at")) if state.get("last_status") == "ok" else None


def _last_order(store: str) -> datetime | None:
    """The newest order in the database. Asked for itself: the orders kept in memory can be older
    than the last sync, and the time between would look like silence."""
    c = cro_client()
    if not is_new_db(c):
        return None
    rows = c.select(
        "shop_order",
        [
            ("select", "src_created_at"),
            ("store_id", f"eq.{data.store_row(store, c)['id']}"),
            ("is_test", "is.false"),
            ("order", "src_created_at.desc.nullslast"),
        ],
        limit=1,
    ).rows
    return data.parse_ts(rows[0]["src_created_at"]) if rows else None


def read_orders(store: str, tz: ZoneInfo, now: datetime | None = None) -> OrderFlow:
    """The silence since the last order, up to the last good order sync."""
    now = now or datetime.now(UTC)
    synced = _synced(store)  # first: every order up to then is in the database we ask next
    if synced is None or now - synced > STALE_AFTER:
        return OrderFlow(None)
    last = _last_order(store)
    if last is None:
        return OrderFlow(None)
    placed = [o.placed_at for o in data.snapshot(store).orders]
    return OrderFlow(silence(placed, last, synced, tz))


def read_payments(store: str, tz: ZoneInfo, today: date) -> PaymentReport:
    """The newest complete day of Shopify's payment report (one small question to Shopify). Not
    judged until our order copy holds the whole of yesterday: the report is checked by it."""
    snap, synced = data.snapshot(store), _synced(store)
    if synced is None or min(synced, snap.loaded_at).astimezone(tz).date() < today:
        return PaymentReport(None)
    first = today - timedelta(days=HISTORY_DAYS + REPORT_DAYS)
    rows = conversion.run(
        store,
        f"FROM payment_attempts SHOW {', '.join(METRICS)} TIMESERIES day "
        f"SINCE {first.isoformat()} UNTIL {today.isoformat()}",
    )
    days = Counter(o.placed_at.astimezone(tz).date() for o in snap.orders)
    return PaymentReport(payment_day(rows, days, today))

"""CRO "Why payments fail" (owner, 17 Dec 2026: "batao kyu ho rahe hai payments failed"; part of
docs/plans/cro-checkout-why.md, read only).

Shopify's payment report counts failed attempts but gives no reason (21 column names tried on
17 Dec 2026, all refused). The only reasons Shopify keeps are the error codes on an order's failed
transactions: a shopper whose payment failed and who then paid on a later try. So this reads the
last 30 complete days (checkout_why.PAYMENT_DAYS) of orders with their transactions, and groups
the failed tries' codes into plain reasons. Shoppers who gave up after a failure are not in it,
and the card says so.

Reading 30 days takes about 24 s for Ridhi and 10 s for CPC (measured 17 Dec 2026), too slow for
every open, so a full answer is kept until the store's day ends (owner: "Din mein ek baar
padho"): a few numbers per store, in this module, because the shared page answers are forgotten
at every order sync (every 15 minutes on the server).

Shopify is asked through `shopify.gql_for`, which waits and asks again when Shopify says to slow
down (the order sync shares the store's allowance on the server); TIME_LIMIT is checked between
pages and each page has the helper's own time limit, so a read ends within about 90 s.

Error strategy: fails loudly: nothing (an extra section). Falls back quietly: Shopify not
answering, or the page / time limit reached: the section shows what was read and says so, the
reason goes to the log, and a partial answer is not kept. Only the log: nothing else. No customer
field is asked for, kept or logged: only each transaction's kind, status and code.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterable
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from . import shopify
from .checkout_why import payment_window, search_for, utc_window

log = logging.getLogger(__name__)

PAGE = 100
MAX_PAGES = 60  # 6,000 orders: Ridhi had 2,569 in 30 days (17 Dec 2026)
TIME_LIMIT = 60.0  # seconds for all pages together

FAILED_TRIES_QUERY = """
query CroFailedTries($q: String!, $after: String) {
  orders(first: PAGE, after: $after, query: $q) {
    pageInfo { hasNextPage endCursor }
    nodes { transactions(first: 10) { kind status errorCode } }
  }
}
""".replace("PAGE", str(PAGE))

# Shopify's OrderTransactionErrorCode values, grouped into what a manager can act on. A code not
# listed (Shopify adds new ones) counts as "other" and still shows its name behind the info mark.
REASONS: dict[str, tuple[str, ...]] = {
    "bank": (
        "CARD_DECLINED",
        "DO_NOT_HONOR",
        "INSUFFICIENT_FUNDS",
        "INVALID_PURCHASE_TYPE",
        "PICK_UP_CARD",
        "CALL_ISSUER",
    ),
    "fraud": ("FRAUD_SUSPECTED",),
    "details": (
        "INCORRECT_CVC",
        "INCORRECT_NUMBER",
        "INCORRECT_ZIP",
        "INCORRECT_ADDRESS",
        "INCORRECT_PIN",
        "INVALID_CVC",
        "INVALID_NUMBER",
        "INVALID_EXPIRY_DATE",
        "EXPIRED_CARD",
        "INVALID_PAYMENT_METHOD",
    ),
    "verification": ("AUTHENTICATION_FAILED",),
    "setup": (
        "CONFIG_ERROR",
        "TEST_MODE_LIVE_CARD",
        "UNSUPPORTED_FEATURE",
        "PAYMENT_METHOD_UNAVAILABLE",
        "INVALID_COUNTRY",
        "INVALID_AMOUNT",
    ),
}
_GROUP_OF = {code: group for group, codes in REASONS.items() for code in codes}


def reason_of(code: str | None) -> str:
    """The plain reason group for one of Shopify's error codes; "other" when unknown or none."""
    return _GROUP_OF.get(str(code or "").strip().upper(), "other")


def read_orders(
    gql: shopify.Gql,
    search: str,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[list[dict[str, Any]], str]:
    """Every order the search finds, with its transactions, page by page, and why the reading
    stopped early: "" when all were read, "pages", "time" or "failed" (a later page). Raises what
    the Shopify helper raises for the first page."""
    began = clock()
    out: list[dict[str, Any]] = []
    after: str | None = None
    for page in range(MAX_PAGES):
        if page and clock() - began > TIME_LIMIT:
            return out, "time"
        try:
            got = gql(FAILED_TRIES_QUERY, {"q": search, "after": after})["orders"]
            nodes = got.get("nodes") or []
            info = got.get("pageInfo") or {}
        except Exception as e:  # noqa: BLE001 - a later page: keep what was read, say why in the log
            if not page:
                raise
            log.warning("CRO payment failures: orders page %d not read: %s", page + 1, e)
            return out, "failed"
        out.extend(nodes)
        if not info.get("hasNextPage"):
            return out, ""
        after = info.get("endCursor")
    return out, "pages"


PAYING = ("SALE", "AUTHORIZATION")  # a payment try; refunds, captures and voids are not


def summary(orders: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Failed payment tries grouped by reason, biggest first, each with its codes (pure). A try is
    one failed or errored SALE or AUTHORIZATION transaction (a failed refund, capture or void is
    not a payment try), counted only on orders whose payment then went through (a successful SALE
    or AUTHORIZATION), so every try counted here belongs to a shopper who paid."""
    read = with_failure = 0
    codes: Counter[str] = Counter()
    for o in orders:
        read += 1
        paying = [t for t in (o.get("transactions") or []) if t.get("kind") in PAYING]
        if not any(t.get("status") == "SUCCESS" for t in paying):
            continue
        failed = [t for t in paying if t.get("status") in ("FAILURE", "ERROR")]
        if failed:
            with_failure += 1
        for t in failed:
            codes[str(t.get("errorCode") or "NONE_GIVEN")] += 1
    groups: dict[str, Counter[str]] = {}
    for code, n in codes.items():
        groups.setdefault(reason_of(code), Counter())[code] = n
    tries = sum(codes.values())
    ranked = sorted(groups.items(), key=lambda kv: (-sum(kv[1].values()), kv[0]))
    rows = [
        {
            "key": key,
            "tries": sum(c.values()),
            "share": round(sum(c.values()) / tries * 100, 1) if tries else None,
            "codes": [[code, n] for code, n in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))],
        }
        for key, c in ranked
    ]
    return {
        "orders_read": read,
        "orders_with_failed_try": with_failure,
        "tries": tries,
        "reasons": rows,
    }


def failure_reasons(store: str, today: date, tz: ZoneInfo) -> dict[str, Any]:
    """The last PAYMENT_DAYS complete days' failed tries for the store (today never read): the same
    days as the ways to pay above them (checkout_why.payment_window)."""
    first, last = payment_window(today)
    start, end = utc_window(first, last, tz)
    out: dict[str, Any] = {"from": first.isoformat(), "to": last.isoformat()}
    try:
        orders, stopped = read_orders(shopify.gql_for(store), search_for(start, end))
    except Exception as e:  # noqa: BLE001 - quiet fallback: the section says it could not read
        log.warning("CRO payment failures: orders for %s not read: %s", store, e)
        return {**out, "stopped": "failed", **summary([]), "missing": True}
    if stopped:
        log.warning("CRO payment failures: %s reading stopped early (%s)", store, stopped)
    return {**out, "stopped": stopped, **summary(orders), "missing": False}


# ---------------------------------------------------------------------------- kept for the day
_kept: dict[str, tuple[str, dict[str, Any]]] = {}  # store -> (store day, full answer)
_kept_lock = threading.Lock()
_reading: dict[str, threading.Lock] = {}


def kept_failure_reasons(
    store: str,
    today: date,
    tz: ZoneInfo,
    read: Callable[[str, date, ZoneInfo], dict[str, Any]] = failure_reasons,
) -> dict[str, Any]:
    """failure_reasons, read at most once per store day: a full answer is kept until the store's
    day changes; one cut short or not read is not kept, so the next open tries again. Two opens at
    the same time wait for one read."""
    day = today.isoformat()
    with _kept_lock:
        hit = _kept.get(store)
        if hit and hit[0] == day:
            return hit[1]
        lock = _reading.setdefault(store, threading.Lock())
    with lock:
        with _kept_lock:
            hit = _kept.get(store)
            if hit and hit[0] == day:
                return hit[1]
        out = read(store, today, tz)
        if not out["stopped"] and not out["missing"]:
            with _kept_lock:
                _kept[store] = (day, out)
        return out


def forget_kept() -> None:
    """Drop the kept answers (tests)."""
    with _kept_lock:
        _kept.clear()

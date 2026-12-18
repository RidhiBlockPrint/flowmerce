"""Shopify access for CRO: orders with money fields and line items, and ShopifyQL reports. (The
store's timezone and product list are read from the database: `data.store_zone`,
`data.product_catalog`.)

Uses the brand's existing Admin API client (`seo.integrations.shopify`), so the keys stay in
Flowmerce's .env and every module talks to Shopify through one app per store. Nothing about the
customer is requested.

Live discount codes (promo code health, 10 Dec 2026): read with the same app, which already has
read_discounts (checked 10 Dec 2026 on both stores), at most once an hour per store. Reading them
takes 3-4 s (Ridhi had 872 active discounts in 4 pages on 14 Dec 2026), so once the hour is up the
last list is still answered while a fresh one is read in the background (owner, 14 Dec 2026: Ads >
Checks waited 4.3 s on the first open each hour). Errors: a failed first read raises (the caller
says codes were not checked); a failed background read only goes to the log and the last list is
kept, for at most LIVE_KEEP_OLD_SECONDS after it was read.

Reports (ShopifyQL): Shopify allows each store 1,000 report points a clock minute (a Drop points
query costs about 34, measured 8 Dec 2026). Report reads ask once (report_gql_for): when the
allowance is used up the page is told at once when to try again, instead of waiting up to 20 s in
silence (seen 8 Dec 2026). Each answer notes what is left, so the background warm-up can wait and
leave room for pages (report_room_wait). Orders keep the shared helper's logged waits.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

from .config import STORE_BRAND

Gql = Callable[[str, dict[str, Any] | None], dict[str, Any]]
log = logging.getLogger(__name__)


class AnalyticsError(Exception):
    """ShopifyQL could not be read. `state` is what the page shows: not_configured,
    reports_access_missing,
    query_error or shopify_error."""

    def __init__(self, state: str, message: str) -> None:
        super().__init__(message)
        self.state = state
        self.message = message


ORDERS_QUERY = """
query CroOrders($q: String!, $after: String) {
  orders(first: 25, after: $after, query: $q, sortKey: UPDATED_AT) {
    pageInfo { hasNextPage endCursor }
    nodes {
      legacyResourceId name createdAt updatedAt cancelledAt test displayFinancialStatus
      currentTotalPriceSet { shopMoney { amount currencyCode } }
      currentSubtotalPriceSet { shopMoney { amount } }
      currentTotalDiscountsSet { shopMoney { amount } }
      currentShippingPriceSet { shopMoney { amount } }
      currentTotalTaxSet { shopMoney { amount } }
      totalRefundedSet { shopMoney { amount } }
      lineItems(first: 30) {
        nodes {
          title quantity
          originalUnitPriceSet { shopMoney { amount } }
          product { legacyResourceId productType tags }
        }
      }
    }
  }
}
"""

SHOPIFYQL_QUERY = """
query CroShopifyQL($q: String!) {
  shopifyqlQuery(query: $q) { tableData { columns { name } rows } parseErrors }
}
"""


def _brand(store: str) -> Any:
    from ..seo.config import config

    return config.brands.get(STORE_BRAND.get(store, ""))


def configured(store: str) -> bool:
    """True when this store has Shopify keys in .env."""
    from ..seo.integrations.shopify import configured as brand_configured

    b = _brand(store)
    return bool(b and brand_configured(b))


def gql_for(store: str) -> Gql:
    """A GraphQL caller bound to this store's app."""
    from ..seo.integrations.shopify import _gql

    b = _brand(store)

    def call(query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        result: dict[str, Any] = _gql(b, query, variables)
        return result

    return call


def report_gql_for(store: str) -> Gql:
    """A caller for ShopifyQL reports that asks once: SlowDown when the store's report allowance is
    used up (shopifyql says when to try again). Every answer notes what is left (note_allowance)."""
    from ..seo.integrations.shopify import SlowDown, ask_once

    b = _brand(store)

    def call(query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            body = ask_once(b, query, variables)
        except SlowDown as e:
            note_allowance(store, e.extensions)
            raise
        note_allowance(store, body.get("extensions") or {})
        result: dict[str, Any] = body["data"]
        return result

    return call


# ------------------------------------------------------------------------- report allowance
# store -> (points left, when Shopify's minute resets), from the store's last report answer
_allowance: dict[str, tuple[int, datetime]] = {}
_allowance_lock = threading.Lock()


MAX_ROOM_WAIT = 60.0  # Shopify's allowance is per clock minute: never wait longer than one


def note_allowance(store: str, extensions: dict[str, Any]) -> None:
    """Remember what Shopify's answer says is left of the store's report allowance. Within one
    minute the lowest figure wins (answers to reads sent together can arrive out of order). An
    answer without readable figures changes nothing and only goes to the log."""
    reset = _reset_at(extensions)
    left = _points_left(extensions)
    if left is None or reset is None:
        return
    with _allowance_lock:
        known = _allowance.get(store)
        if known is None or known[1] != reset or left < known[0]:
            _allowance[store] = (left, reset)


def report_room_wait(store: str, need: int, now: datetime) -> float:
    """Seconds to wait before using `need` report points: 0 when Shopify's last answer left at least
    that much or its minute has reset since; otherwise until it resets, at most MAX_ROOM_WAIT."""
    with _allowance_lock:
        known = _allowance.get(store)
    if known is None or known[0] >= need or known[1] <= now:
        return 0.0
    return min(MAX_ROOM_WAIT, (known[1] - now).total_seconds())


def busy_message(slow: Any, now: datetime) -> str:
    """What a page says when Shopify asks us to slow down (`slow`: the SlowDown it raised): the wait
    Shopify gave, otherwise until its minute resets, otherwise a minute."""
    reset = _reset_at(slow.extensions)
    if slow.retry_after is not None:
        when = f"in about {max(1, round(slow.retry_after))} seconds"
    elif reset and reset > now:
        when = f"in about {max(1, round((reset - now).total_seconds()))} seconds"
    else:
        when = "in a minute"
    return (
        "Shopify asked us to slow down for this store: its report allowance is 1,000 points a "
        f"minute, shared with the background refresh. Try again {when}."
    )


def _points_left(extensions: dict[str, Any]) -> int | None:
    raw = (extensions.get("shopifyqlCost") or {}).get("currentlyAvailable")
    try:
        return int(raw) if raw is not None else None
    except TypeError, ValueError:
        log.info("CRO: Shopify sent an unreadable report allowance figure: %r", raw)
        return None


def _reset_at(extensions: dict[str, Any]) -> datetime | None:
    """When Shopify's report minute resets; a time without a zone is read as UTC."""
    raw = (extensions.get("shopifyqlCost") or {}).get("windowResetAt")
    if not raw:
        return None
    try:
        at = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        log.info("CRO: Shopify sent an unreadable report reset time: %r", raw)
        return None
    return at if at.tzinfo else at.replace(tzinfo=UTC)


# ------------------------------------------------------------------------------------------ orders
def _money(node: dict[str, Any], key: str) -> float:
    try:
        return round(float(((node.get(key) or {}).get("shopMoney") or {}).get("amount") or 0), 2)
    except TypeError, ValueError:
        return 0.0


def _int_id(value: Any) -> int | None:
    try:
        return int(value)
    except TypeError, ValueError:
        return None


def order_row(store: str, node: dict[str, Any]) -> dict[str, Any] | None:
    """One Shopify order node -> the shape cro.save_orders() expects. None for a test order or a bad
    node.
    """
    oid = _int_id(node.get("legacyResourceId"))
    if node.get("test") or oid is None or not node.get("createdAt"):
        return None
    total_set = (node.get("currentTotalPriceSet") or {}).get("shopMoney") or {}
    lines = []
    for i, item in enumerate(((node.get("lineItems") or {}).get("nodes")) or [], start=1):
        product = item.get("product") or {}
        lines.append(
            {
                "line_no": i,
                "product_id": _int_id(product.get("legacyResourceId")),
                "title": str(item.get("title") or "")[:500],
                "product_type": str(product.get("productType") or "")[:255],
                "tags": ", ".join(str(t) for t in (product.get("tags") or []))[:2000],
                "quantity": max(0, int(item.get("quantity") or 0)),
                "unit_price": _money(item, "originalUnitPriceSet"),
            }
        )
    return {
        "id": oid,
        "store": store,
        "name": str(node.get("name") or "")[:100],
        "placed_at": node["createdAt"],
        "shop_updated_at": node.get("updatedAt") or node["createdAt"],
        "cancelled_at": node.get("cancelledAt"),
        "financial_status": node.get("displayFinancialStatus"),
        "currency": total_set.get("currencyCode") or "USD",
        "total": _money(node, "currentTotalPriceSet"),
        "subtotal": _money(node, "currentSubtotalPriceSet"),
        "discounts": _money(node, "currentTotalDiscountsSet"),
        "shipping": _money(node, "currentShippingPriceSet"),
        "tax": _money(node, "currentTotalTaxSet"),
        "refunded": _money(node, "totalRefundedSet"),
        "lines": lines,
    }


def iter_orders(gql: Gql, since: datetime) -> Iterator[dict[str, Any]]:
    """Every order updated since `since`, oldest change first, one page (25 orders) at a time."""
    search = f"updated_at:>='{since.strftime('%Y-%m-%dT%H:%M:%SZ')}'"
    after: str | None = None
    while True:
        data = gql(ORDERS_QUERY, {"q": search, "after": after})["orders"]
        yield from data.get("nodes") or []
        page = data.get("pageInfo") or {}
        if not page.get("hasNextPage"):
            return
        after = page.get("endCursor")


# ------------------------------------------------------------------------------------------
# ShopifyQL
def _rows(table: dict[str, Any]) -> list[dict[str, Any]]:
    """ShopifyQL rows as dicts. Rows arrive as objects keyed by column name, or as lists in column
    order.
    """
    names = [str(c.get("name")) for c in table.get("columns") or []]
    out: list[dict[str, Any]] = []
    for row in table.get("rows") or []:
        if isinstance(row, dict):
            out.append(row)
        elif isinstance(row, list):
            out.append(dict(zip(names, row, strict=False)))
    return out


def shopifyql(gql: Gql, query: str) -> list[dict[str, Any]]:
    """Run one ShopifyQL query. Raises AnalyticsError with a plain state when it cannot be
    answered.
    """
    from ..seo.integrations.shopify import SlowDown

    try:
        data = gql(SHOPIFYQL_QUERY, {"q": query})["shopifyqlQuery"]
    except SlowDown as e:
        log.warning("CRO: Shopify's report allowance is used up: %s", e)
        busy = busy_message(e, datetime.now(UTC))
        raise AnalyticsError("shopify_error", busy) from None
    except Exception as e:  # noqa: BLE001 - every Shopify failure becomes one explained state
        message = getattr(e, "message", None) or str(e)
        if "read_reports" in message or "shopifyqlQuery" in message:
            raise AnalyticsError(
                "reports_access_missing",
                "Shopify refused the analytics query. The store's app needs the read_reports "
                "scope and "
                "Level 2 protected customer data access (name, email, phone, address).",
            ) from None
        if getattr(e, "code", "") == "pending_setup":
            raise AnalyticsError("not_configured", message) from None
        raise AnalyticsError(
            "shopify_error", f"Shopify analytics could not be read: {message[:300]}"
        ) from None
    if data.get("parseErrors"):
        raise AnalyticsError(
            "query_error", f"Shopify rejected the analytics query: {data['parseErrors']}"
        )
    return _rows(data.get("tableData") or {})


# ------------------------------------------------------------------------------------------
# Live discount codes
# The same fields on each kind of code discount (Shopify has no shared interface for them).
LIVE_CODE_FIELDS = (
    "title startsAt endsAt usageLimit asyncUsageCount codesCount { count } "
    "codes(first: 1) { nodes { code } }"
)
_CODE_KINDS = (
    "DiscountCodeBasic",
    "DiscountCodeBxgy",
    "DiscountCodeFreeShipping",
    "DiscountCodeApp",
)
LIVE_CODES_QUERY = (
    "query CroLiveCodes($after: String) { codeDiscountNodes(first: 250, after: $after, "
    'query: "status:active") { pageInfo { hasNextPage endCursor } nodes { codeDiscount { '
    + " ".join(f"... on {kind} {{ {LIVE_CODE_FIELDS} }}" for kind in _CODE_KINDS)
    + " } } } }"
)
LIVE_CODES_PAGES = 12  # 3,000 active discounts at most (Ridhi had about 1,100 on 10 Dec 2026)
LIVE_CODES_SECONDS = 3600.0  # codes change rarely; one read an hour per store
LIVE_RETRY_SECONDS = 600.0  # after a failed read, try again at most every 10 minutes
LIVE_KEEP_OLD_SECONDS = 3 * 3600.0  # the oldest list answered while a fresh one is read
# Memory: at most 3,000 small records per store kept for 3 hours at most (under 1 MB for both
# stores); one short background read per store an hour, only when a page asks for the codes.

_live: dict[str, tuple[float, list[dict[str, Any]]]] = {}  # store -> (read at, list)
_live_failed: dict[str, tuple[float, str]] = {}  # store -> (try again after, why)
_live_refreshing: set[str] = set()
_live_lock = threading.Lock()
_clock: Callable[[], float] = time.monotonic  # tests pass in the time


def _run_behind(store: str, read: Callable[[], None]) -> None:
    """Run a background read of the store's codes (tests run it at once)."""
    threading.Thread(target=read, name=f"cro-live-codes-{store}", daemon=True).start()


def live_discount(node: dict[str, Any]) -> dict[str, Any]:
    """One active code discount as plain values: its first code, title, start, end (None: it runs
    until someone stops it), one-use limit, lifetime uses and how many codes it holds."""
    d = node.get("codeDiscount") or {}
    codes = (d.get("codes") or {}).get("nodes") or []
    return {
        "code": codes[0].get("code") if codes else None,
        "title": d.get("title"),
        "starts_at": d.get("startsAt"),
        "ends_at": d.get("endsAt"),
        "usage_limit": d.get("usageLimit"),
        "uses": d.get("asyncUsageCount") or 0,
        "codes_count": (d.get("codesCount") or {}).get("count"),
    }


def live_discounts(store: str, gql: Gql | None = None) -> list[dict[str, Any]]:
    """The store's active code discounts. A list younger than LIVE_CODES_SECONDS is answered as it
    is; an older one (up to LIVE_KEEP_OLD_SECONDS) is answered while a fresh one is read in the
    background. With no usable list the read waits for Shopify and raises what the Admin API
    raises; the caller decides the fallback. A failed read is remembered for LIVE_RETRY_SECONDS,
    so an outage does not make every card open wait for Shopify again."""
    with _live_lock:
        kept = _kept_live(store)
        if kept is not None:
            if _due_for_refresh(store):
                _start_refresh(store, gql)
            return kept
        failed = _live_failed.get(store)
        if failed and failed[0] > _clock():
            raise RuntimeError(f"{failed[1]} (tried again at most every 10 minutes)")
    try:
        out = _read_live_discounts(gql or gql_for(store), store)
    except Exception as e:
        _remember_failure(store, e)
        raise
    _remember_live(store, out)
    return out


def _kept_live(store: str) -> list[dict[str, Any]] | None:
    """The kept list if it is young enough to answer (call with _live_lock held)."""
    hit = _live.get(store)
    if hit and _clock() - hit[0] < LIVE_KEEP_OLD_SECONDS:
        return hit[1]
    return None


def _due_for_refresh(store: str) -> bool:
    """Whether the kept list is past its hour, no read is running and none failed lately (call
    with _live_lock held)."""
    if store in _live_refreshing or _clock() - _live[store][0] < LIVE_CODES_SECONDS:
        return False
    failed = _live_failed.get(store)
    return not (failed and failed[0] > _clock())


def _start_refresh(store: str, gql: Gql | None) -> None:
    """Start the background read; if the thread cannot start, log it and leave the store free to
    try again on a later open (call with _live_lock held)."""
    _live_refreshing.add(store)
    try:
        _run_behind(store, lambda: _refresh_live(store, gql or gql_for(store)))
    except RuntimeError as e:  # "can't start new thread": the kept list still answers
        _live_refreshing.discard(store)
        log.warning("CRO: %s live discounts not refreshed, no thread to read them: %s", store, e)


def _refresh_live(store: str, call: Gql) -> None:
    """Background read: keep the fresh list, or log why not and keep the last one."""
    try:
        _remember_live(store, _read_live_discounts(call, store))
    except Exception as e:  # noqa: BLE001 - a background thread: the last list stays, the log says why
        log.warning("CRO: %s live discounts not refreshed, the last list is kept: %s", store, e)
        _remember_failure(store, e)
    finally:
        with _live_lock:
            _live_refreshing.discard(store)


def _remember_live(store: str, found: list[dict[str, Any]]) -> None:
    with _live_lock:
        _live[store] = (_clock(), found)
        _live_failed.pop(store, None)


def _remember_failure(store: str, e: Exception) -> None:
    with _live_lock:
        _live_failed[store] = (_clock() + LIVE_RETRY_SECONDS, str(e)[:200])


def _read_live_discounts(call: Gql, store: str) -> list[dict[str, Any]]:
    """Every page of the store's active code discounts (at most LIVE_CODES_PAGES)."""
    out: list[dict[str, Any]] = []
    after = None
    for _ in range(LIVE_CODES_PAGES):
        page = call(LIVE_CODES_QUERY, {"after": after})["codeDiscountNodes"]
        out += [live_discount(n) for n in page.get("nodes") or []]
        if not (page.get("pageInfo") or {}).get("hasNextPage"):
            break
        after = page["pageInfo"]["endCursor"]
    else:
        log.info(
            "CRO: %s has more than %d pages of live discounts; the rest are left out",
            store,
            LIVE_CODES_PAGES,
        )
    return out


def ships_to(store: str, gql: Gql | None = None) -> list[str]:
    """The countries the store's checkout ships to, as two-letter codes (read only). Raises what
    the Admin API raises."""
    shop = (gql or gql_for(store))("query CroShipsTo { shop { shipsToCountries } }", {})["shop"]
    return [str(c) for c in shop.get("shipsToCountries") or []]


def forget_live_discounts() -> None:
    """Drop the kept lists (tests)."""
    with _live_lock:
        _live.clear()
        _live_failed.clear()
        _live_refreshing.clear()

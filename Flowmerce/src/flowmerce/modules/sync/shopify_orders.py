"""Reading orders from Shopify for the sync: one page at a time, with lines, parcels, tracking
numbers and carrier scans. READS ONLY: nothing here writes to Shopify.

Logging in, waiting and retrying are shared with the other sync jobs (`shopify_store.py`). The page
size starts at 25 orders and halves when Shopify says the query costs too much. Fields that need
extra Shopify access (the visit's UTMs, the ship-to city) are left out by themselves when refused,
so one missing permission never stops the job.
"""

from __future__ import annotations

import dataclasses
import logging
import re
import time
from collections.abc import Callable
from typing import Any

from .shopify_store import Ask, ShopifyReader, is_refused_login

log = logging.getLogger(__name__)

ADJUST_TRIES = 6  # a query is made smaller or simpler at most this many times
JOURNEY_REFUSED = re.compile(r"customerJourneySummary|journey", re.IGNORECASE)
ADDRESS_REFUSED = re.compile(
    r"shippingAddress|protected customer data|ACCESS_DENIED", re.IGNORECASE
)


def _money(field: str) -> str:
    both = "shopMoney { amount currencyCode } presentmentMoney { amount currencyCode }"
    return f"{field} {{ {both} }}"


def order_fields(journey: bool, address: bool) -> str:
    """The order fields we copy. No customer name, email, phone or street address is asked for."""
    money = " ".join(
        _money(f)
        for f in (
            "subtotalPriceSet",
            "totalDiscountsSet",
            "totalShippingPriceSet",
            "totalTaxSet",
            "totalPriceSet",
            "totalRefundedSet",
        )
    )
    ship_to = "shippingAddress { city provinceCode countryCodeV2 }" if address else ""
    visit = (
        "customerJourneySummary { firstVisit { landingPage referrerUrl "
        "utmParameters { source medium campaign content term } } }"
        if journey
        else ""
    )
    return f"""
    id name createdAt updatedAt processedAt cancelledAt cancelReason test
    displayFinancialStatus displayFulfillmentStatus tags sourceName note discountCodes
    currencyCode presentmentCurrencyCode {money}
    shippingLine {{ title }} {ship_to} {visit}
    lineItems(first: 50) {{ nodes {{
      id sku title variantTitle quantity currentQuantity unfulfilledQuantity
      originalUnitPriceSet {{ shopMoney {{ amount }} }}
      totalDiscountSet {{ shopMoney {{ amount }} }}
      product {{ id productType }} variant {{ id }} }} }}
    fulfillments(first: 10) {{
      id status displayStatus createdAt updatedAt inTransitAt estimatedDeliveryAt deliveredAt
      service {{ serviceName }}
      trackingInfo(first: 5) {{ company number url }}
      fulfillmentLineItems(first: 50) {{ nodes {{ quantity lineItem {{ id }} }} }}
      events(first: 20) {{ nodes {{ id status happenedAt message city province country }} }} }}"""


@dataclasses.dataclass
class OrderPage:
    orders: list[dict[str, Any]]
    has_next: bool
    end_cursor: str | None


class OrderReader(ShopifyReader):
    """Reads one store's orders page by page. Remembers what Shopify refused for the whole run."""

    def __init__(self, ask: Ask, sleep: Callable[[float], None] = time.sleep) -> None:
        super().__init__(ask, sleep)
        self.journey = True
        self.address = True

    def changed_since(self, since_iso: str, after: str | None) -> OrderPage:
        """Orders changed at or after `since_iso`, oldest change first."""
        for _ in range(ADJUST_TRIES):
            query = (
                "query($n: Int!, $after: String, $q: String!) { orders(first: $n, after: $after, "
                "query: $q, sortKey: UPDATED_AT) { pageInfo { hasNextPage endCursor } nodes { "
                + order_fields(self.journey, self.address)
                + " } } }"
            )
            variables = {"n": self.page_size, "after": after, "q": f"updated_at:>='{since_iso}'"}
            try:
                found = self.data(query, variables)["orders"]
            except RuntimeError as e:
                if self._adjusted(str(e)):
                    continue
                raise
            info = found.get("pageInfo") or {}
            return OrderPage(
                found.get("nodes") or [], bool(info.get("hasNextPage")), info.get("endCursor")
            )
        raise RuntimeError("Shopify: the orders query could not be made to work")

    def one(self, order_id: str) -> dict[str, Any] | None:
        """One order by its Shopify id (gid://shopify/Order/...); None when Shopify has no such
        order (deleted, or another store's)."""
        for _ in range(ADJUST_TRIES):
            query = (
                "query($id: ID!) { order(id: $id) { "
                + order_fields(self.journey, self.address)
                + " } }"
            )
            try:
                found: dict[str, Any] | None = self.data(query, {"id": order_id}).get("order")
            except RuntimeError as e:
                if self._adjusted(str(e)):
                    continue
                raise
            return found
        raise RuntimeError("Shopify: the order query could not be made to work")

    def _adjusted(self, message: str) -> bool:
        """Make the query smaller or simpler after a refusal; False when nothing is left to
        change."""
        if is_refused_login(message):
            return False
        if self.smaller_page(message):
            return True
        if self.journey and JOURNEY_REFUSED.search(message):
            self.journey = False
        elif self.address and ADDRESS_REFUSED.search(message):
            self.address = False
        else:
            return False
        log.info("Shopify orders query adjusted after: %s", message[:200])
        return True

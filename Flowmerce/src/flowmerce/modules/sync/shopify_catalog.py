"""Reading the catalog, stock, refunds and returns from Shopify for the sync. READS ONLY: nothing
here writes to Shopify. The same queries as the Firebase backend's shopify.ts.

Logging in, waiting and retrying are shared with the other sync jobs (`shopify_store.py`). Fields
that need extra Shopify access (stock levels, unit cost, return parcels) are left out by themselves
when refused, so one missing permission never stops the job. No customer data is asked for: no
refund notes, names or addresses.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .shopify_store import Ask, ShopifyReader, is_refused_login

log = logging.getLogger(__name__)

ADJUST_TRIES = 8  # a query is made smaller or simpler at most this many times
REFUNDS_PAGE_MOST = 25
LEVELS_REFUSED = re.compile(r"inventoryLevels|quantities|read_inventory|read_locations", re.I)
COST_REFUSED = re.compile(r"unitCost|read_inventory", re.I)
RETURN_PARCEL_REFUSED = re.compile(r"reverse|deliverable|tracking", re.I)

SHOP_QUERY = (
    "{ shop { id name myshopifyDomain primaryDomain { host } ianaTimezone currencyCode "
    "plan { displayName } } }"
)
LOCATIONS_QUERY = (
    # includeLegacy: Shopify lists a fulfilment service's location (Amazon Fulfillment) only when
    # asked; without it the stock held at Amazon was never saved (found 14 Dec 2026).
    "{ locations(first: 100, includeInactive: true, includeLegacy: true) { nodes { id name "
    "isActive address { countryCode } fulfillmentService { serviceName } } } }"
)
COLLECTIONS_QUERY = (
    "query($after: String) { collections(first: 100, after: $after) { "
    "pageInfo { hasNextPage endCursor } "
    "nodes { id handle title seo { title description } ruleSet { appliedDisjunctively } } } }"
)


@dataclass
class Page:
    nodes: list[dict[str, Any]]
    has_next: bool
    end_cursor: str | None


def _page(found: dict[str, Any] | None) -> Page:
    found = found or {}
    info = found.get("pageInfo") or {}
    return Page(found.get("nodes") or [], bool(info.get("hasNextPage")), info.get("endCursor"))


def product_fields(levels: bool, cost: bool) -> str:
    """A product with its variants, stock per location, pictures and collections."""
    unit_cost = "unitCost { amount currencyCode }" if cost else ""
    stock = (
        "inventoryLevels(first: 20) { nodes { location { id } "
        'quantities(names: ["available", "on_hand", "committed", "incoming"]) '
        "{ name quantity } } }"
        if levels
        else ""
    )
    return (
        "id handle title productType vendor tags status onlineStoreUrl createdAt updatedAt "
        "seo { title description } featuredMedia { preview { image { url } } } "
        "media(first: 20) { nodes { ... on MediaImage { id alt image { url } } } } "
        "collections(first: 40) { nodes { id } } "
        "variants(first: 100) { nodes { id sku barcode title price compareAtPrice "
        f"inventoryItem {{ id {unit_cost} measurement {{ weight {{ value unit }} }} "
        f"{stock} }} }} }}"
    )


def refund_fields(return_parcels: bool) -> str:
    """An order's refunds (with lines) and returns. The refund note is not asked for."""
    parcels = (
        "reverseFulfillmentOrders(first: 3) { nodes { reverseDeliveries(first: 3) { nodes { "
        "deliverable { ... on ReverseDeliveryShippingDeliverable { tracking { number carrierName } "
        "} } } } } }"
        if return_parcels
        else ""
    )
    return (
        "id updatedAt "
        "refunds { id createdAt totalRefundedSet { shopMoney { amount currencyCode } } "
        "refundLineItems(first: 50) { nodes { quantity restockType "
        "subtotalSet { shopMoney { amount } } lineItem { id } } } } "
        "returns(first: 10) { nodes { id status closedAt "
        "returnLineItems(first: 3) { nodes { ... on ReturnLineItem { returnReason } } } "
        f"{parcels} }} }}"
    )


class CatalogReader(ShopifyReader):
    """Reads one store's catalog and refunds. Remembers what Shopify refused for the whole run."""

    def __init__(self, ask: Ask, sleep: Callable[[float], None] = time.sleep) -> None:
        super().__init__(ask, sleep)
        self.levels = True
        self.cost = True
        self.return_parcels = True

    def shop(self) -> dict[str, Any]:
        return dict(self.data(SHOP_QUERY, {}).get("shop") or {})

    def locations(self) -> list[dict[str, Any]]:
        return list((self.data(LOCATIONS_QUERY, {}).get("locations") or {}).get("nodes") or [])

    def collections(self, after: str | None) -> Page:
        return _page(self.data(COLLECTIONS_QUERY, {"after": after}).get("collections"))

    def products(self, search: str | None, after: str | None) -> Page:
        """One page of products, oldest change first; `search` narrows it (None: all)."""
        for _ in range(ADJUST_TRIES):
            query = (
                "query($n: Int!, $after: String, $q: String) { products(first: $n, after: $after, "
                "query: $q, sortKey: UPDATED_AT) { pageInfo { hasNextPage endCursor } nodes { "
                + product_fields(self.levels, self.cost)
                + " } } }"
            )
            variables = {"n": self.page_size, "after": after, "q": search}
            try:
                return _page(self.data(query, variables).get("products"))
            except RuntimeError as e:
                if not self._products_adjusted(str(e)):
                    raise
        raise RuntimeError("Shopify: the products query could not be made to work")

    def refunded_orders(self, search: str, after: str | None) -> Page:
        """One page of orders with a refund or a return, oldest change first."""
        for _ in range(ADJUST_TRIES):
            query = (
                "query($n: Int!, $after: String, $q: String!) { orders(first: $n, after: $after, "
                "query: $q, sortKey: UPDATED_AT) { pageInfo { hasNextPage endCursor } nodes { "
                + refund_fields(self.return_parcels)
                + " } } }"
            )
            variables = {"n": min(self.page_size, REFUNDS_PAGE_MOST), "after": after, "q": search}
            try:
                return _page(self.data(query, variables).get("orders"))
            except RuntimeError as e:
                if not self._refunds_adjusted(str(e)):
                    raise
        raise RuntimeError("Shopify: the refunds query could not be made to work")

    def _products_adjusted(self, message: str) -> bool:
        if is_refused_login(message):
            return False
        if self.smaller_page(message):
            return True
        if self.levels and LEVELS_REFUSED.search(message):
            self.levels = False
        elif self.cost and COST_REFUSED.search(message):
            self.cost = False
        else:
            return False
        log.info("Shopify products query adjusted after: %s", message[:200])
        return True

    def _refunds_adjusted(self, message: str) -> bool:
        if is_refused_login(message):
            return False
        if self.smaller_page(message):
            return True
        if self.return_parcels and RETURN_PARCEL_REFUSED.search(message):
            self.return_parcels = False
            log.info("Shopify refunds query adjusted after: %s", message[:200])
            return True
        return False

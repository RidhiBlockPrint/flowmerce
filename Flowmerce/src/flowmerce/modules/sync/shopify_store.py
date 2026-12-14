"""Asking one store's Shopify for the sync jobs (orders, catalog, refunds). READS ONLY: nothing here
writes to Shopify.

Logs in with the store's own sync app (FLOWMERCE_RBP_CLIENT_ID / _SECRET, FLOWMERCE_CPC_CLIENT_ID /
_SECRET, the names the Firebase backend used); the request itself goes through the shared Shopify
helper (`seo.integrations.shopify.ask_once`).

Gentle on Shopify's limits, the same for every job:
* when Shopify says slow down, it waits and asks again (at most SLOW_DOWN_ASKS times);
* a Shopify server error (5xx) or a network failure is asked again HICCUP_TRIES times in all,
  waiting a little longer each time, as the Firebase backend did;
* after each answer it keeps half the store's request allowance free for everything else (the
  Flowmerce pages, Sellora, the ERP);
* a query Shopify finds too expensive is asked again with half as many rows per page.
"""

from __future__ import annotations

import dataclasses
import logging
import os
import re
import time
from collections.abc import Callable
from typing import Any

import httpx

from ..cro.config import STORE_BRAND
from ..seo.config import BrandConfig
from ..seo.config import config as seo_config
from ..seo.integrations.shopify import SlowDown, ask_once

log = logging.getLogger(__name__)

FIRST_PAGE_SIZE = 25
SLOW_DOWN_ASKS = 6
MAX_WAIT_SECONDS = 10.0
HICCUP_TRIES = 4  # a 5xx or network failure: asked at most this many times in all
HICCUP_WAIT_SECONDS = 2.0  # waits 2, 4, 6 s between those asks
SERVER_ERROR = re.compile(r"^Shopify 5\d\d")
REFUSED = re.compile(r"^Shopify 40[13]")
TOO_EXPENSIVE = re.compile(r"max.?cost|too complex|MAX_COST_EXCEEDED", re.IGNORECASE)

STORES = ("RBP", "CPC")  # Ridhi, then Cotton Print Club

Ask = Callable[
    [str, dict[str, Any]], dict[str, Any]
]  # (query, variables) -> Shopify's whole answer


def sync_app(store: str) -> BrandConfig | None:
    """The store's Shopify settings with the sync app's login; None when its keys are not set.

    The id differs from the brand's own, so its short-lived token is kept apart from the blog
    app's."""
    brand = seo_config.brands.get(STORE_BRAND.get(store, ""))
    client_id = os.environ.get(f"FLOWMERCE_{store}_CLIENT_ID", "").strip()
    secret = os.environ.get(f"FLOWMERCE_{store}_CLIENT_SECRET", "").strip()
    if not (brand and brand.shop_domain and client_id and secret):
        return None
    return dataclasses.replace(
        brand, id=f"sync-{store}", admin_token="", client_id=client_id, client_secret=secret
    )


def warn_missing_keys(job: str, store: str) -> None:
    """Logs which settings a store needs before the job can read it."""
    log.warning(
        "%s %s skipped: set FLOWMERCE_%s_CLIENT_ID and FLOWMERCE_%s_CLIENT_SECRET "
        "(the store's sync app)",
        job,
        store,
        store,
        store,
    )


def is_refused_login(message: str) -> bool:
    """Shopify refused the login itself (401/403), as opposed to one field of a query."""
    return bool(REFUSED.search(message))


def asker(app: BrandConfig) -> Ask:
    """Sends one request to this store with the shared Shopify helper."""
    return lambda query, variables: ask_once(app, query, variables)


class ShopifyReader:
    """Asks one store page by page; counts the calls and keeps the page size for the whole run."""

    def __init__(self, ask: Ask, sleep: Callable[[float], None] = time.sleep) -> None:
        self._ask = ask
        self._sleep = sleep
        self.page_size = FIRST_PAGE_SIZE
        self.calls = 0

    def smaller_page(self, message: str) -> bool:
        """Halve the page after Shopify said the query costs too much; False when it can't."""
        if not (TOO_EXPENSIVE.search(message) and self.page_size > 1):
            return False
        self.page_size = max(1, self.page_size // 2)
        log.info("Shopify page size now %d after: %s", self.page_size, message[:200])
        return True

    def data(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        """One answer's data, waiting when Shopify says slow down or has a hiccup; then keeps
        half the allowance free."""
        hiccups = 0
        for attempt in range(SLOW_DOWN_ASKS + HICCUP_TRIES):
            self.calls += 1
            try:
                answer = self._ask(query, variables)
            except SlowDown as e:
                if attempt >= SLOW_DOWN_ASKS:
                    break
                wait = e.retry_after if e.retry_after is not None else e.step * (attempt + 1)
                self._sleep(min(MAX_WAIT_SECONDS, wait))
                continue
            except (httpx.TransportError, RuntimeError) as e:
                hiccups += 1
                if not is_hiccup(e) or hiccups >= HICCUP_TRIES:
                    raise refused_with_reason(e) from e
                log.info(
                    "Shopify hiccup (%s); asking again in %.0f s",
                    str(e)[:120],
                    HICCUP_WAIT_SECONDS * hiccups,
                )
                self._sleep(HICCUP_WAIT_SECONDS * hiccups)
                continue
            self._sleep(leave_room_seconds(answer.get("extensions") or {}))
            data: dict[str, Any] = answer.get("data") or {}
            return data
        raise RuntimeError(f"Shopify: still asked to slow down after {SLOW_DOWN_ASKS} asks")


def is_hiccup(e: Exception) -> bool:
    """A failure worth asking again: no answer at all, or a Shopify server error (5xx)."""
    return isinstance(e, httpx.TransportError) or bool(SERVER_ERROR.search(str(e)))


def refused_with_reason(e: Exception) -> Exception:
    """A refused login names what the sync app needs (the shared helper names the blog app's
    permissions); any other error is passed on as it is."""
    if not REFUSED.search(str(e)):
        return e
    return RuntimeError(
        f"{str(e)[:200]}. Shopify refused the store's sync app. Check "
        "FLOWMERCE_<store>_CLIENT_ID / _SECRET and that the app is installed with read_orders, "
        "read_all_orders, read_products and read_inventory."
    )


def leave_room_seconds(extensions: dict[str, Any]) -> float:
    """Seconds to wait until half of the store's request allowance is free again; 0 when it is."""
    t = (extensions.get("cost") or {}).get("throttleStatus") or {}
    try:
        have, most = float(t["currentlyAvailable"]), float(t["maximumAvailable"])
        rate = max(float(t.get("restoreRate") or 1), 1.0)
    except KeyError, TypeError, ValueError:
        return 0.0
    short = most / 2 - have
    return 0.0 if short <= 0 else min(MAX_WAIT_SECONDS, float(-(-short // rate)))

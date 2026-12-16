"""Points each store's Shopify webhooks at Flowmerce, moved from the Firebase backend's setup.ts
(owner, 15 Dec 2026). THE ONE SYNC JOB THAT WRITES TO SHOPIFY: it changes only the store's webhook
subscriptions of the sync app (which address Shopify sends its messages to), nothing else.

Every SYNC_WEBHOOK_SETUP_MINUTES (default 30), for Ridhi then Cotton Print Club, with the store's
sync app (webhooks belong to the app that made them): list the app's webhooks; a topic already
pointing at SYNC_WEBHOOK_URL is left alone, one pointing elsewhere (Firebase's address) is moved, a
missing one is made. What Shopify answered is recorded in `flowmerce.webhook_subscription`
(`webhook_subscription_save`). Safe to run again and again.

Shopify's three privacy webhooks (customers/data_request, customers/redact, shop/redact) cannot be
made this way: their address is set once in the app's Dev Dashboard (Configuration, Compliance
webhooks).

Errors: nothing is shown to a person. A topic that fails is recorded as "failing" with Shopify's
reason in the log and tried again next round; the other topics still run. Off unless
NEW_DB_FLOWMERCE_FILLS lists "shopify.webhooks" AND SYNC_WEBHOOK_URL is set (the receiver's public
address, e.g. https://<host>/flowmerce/api/hooks/shopify).
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any

from ..shipping.config import flowmerce_fills, is_new_db, shipping_config
from ..shipping.supabase import client
from .job_runs import BackgroundJob, Database, minutes_setting
from .shopify_store import STORES, ShopifyReader, asker, sync_app, warn_missing_keys
from .webhooks import STREAM

log = logging.getLogger(__name__)

TOPICS = (
    "ORDERS_CREATE",
    "ORDERS_UPDATED",
    "ORDERS_CANCELLED",
    "ORDERS_PAID",
    "ORDERS_FULFILLED",
    "REFUNDS_CREATE",
    "FULFILLMENTS_CREATE",
    "FULFILLMENTS_UPDATE",
    "RETURNS_REQUEST",
    "RETURNS_APPROVE",
    "RETURNS_CLOSE",
    "APP_UNINSTALLED",
)
DEFAULT_MINUTES = 30
MOST_PAGES = 10
ERROR_CHARS = 300
URL_SETTING = "SYNC_WEBHOOK_URL"


@dataclass(frozen=True)
class Shape:
    """How this Shopify version spells a webhook's address: `uri` (newer) or `callbackUrl`."""

    listing: str
    create: str
    update: str
    address_field: str


URI = Shape(
    "query($after: String) { webhookSubscriptions(first: 100, after: $after) { "
    "pageInfo { hasNextPage endCursor } nodes { id topic uri } } }",
    "mutation($topic: WebhookSubscriptionTopic!, $url: String!) { webhookSubscriptionCreate("
    "topic: $topic, webhookSubscription: { uri: $url, format: JSON }) { "
    "webhookSubscription { id } userErrors { field message } } }",
    "mutation($id: ID!, $url: String!) { webhookSubscriptionUpdate(id: $id, "
    "webhookSubscription: { uri: $url }) { webhookSubscription { id } "
    "userErrors { field message } } }",
    "uri",
)
CALLBACK = Shape(
    "query($after: String) { webhookSubscriptions(first: 100, after: $after) { "
    "pageInfo { hasNextPage endCursor } nodes { id topic endpoint { __typename "
    "... on WebhookHttpEndpoint { callbackUrl } } } } }",
    "mutation($topic: WebhookSubscriptionTopic!, $url: URL!) { webhookSubscriptionCreate("
    "topic: $topic, webhookSubscription: { callbackUrl: $url, format: JSON }) { "
    "webhookSubscription { id } userErrors { field message } } }",
    "mutation($id: ID!, $url: URL!) { webhookSubscriptionUpdate(id: $id, "
    "webhookSubscription: { callbackUrl: $url }) { webhookSubscription { id } "
    "userErrors { field message } } }",
    "callbackUrl",
)


Sub = tuple[str, str]  # one webhook subscription: (its id, the address it sends to)


@dataclass
class SetupResult:
    """What one store's round did, topic by topic (Shopify's names, e.g. ORDERS_CREATE)."""

    store: str
    kept: list[str] = field(default_factory=list)
    made: list[str] = field(default_factory=list)
    moved: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)


def topic_header(topic: str) -> str:
    """ "ORDERS_CREATE" -> "orders/create", the name Shopify puts in X-Shopify-Topic."""
    return topic.lower().replace("_", "/", 1)


def ensure_webhooks(db: Database, shop: ShopifyReader, store: str, url: str) -> SetupResult:
    """Makes every topic in TOPICS point at `url`; one topic failing never stops the others."""
    res = SetupResult(store)
    shape, have = _listing(shop)
    for topic in TOPICS:
        current, others = chosen(have.get(topic, []), url)
        if others:
            log.warning(
                "Shopify webhook %s %s: %d more subscription(s) still send elsewhere: %s",
                store,
                topic,
                len(others),
                ", ".join(i for i, _ in others),
            )
        try:
            sub_id = _point(shop, shape, topic, current, url, res)
            _record(db, store, topic, sub_id, url, "active")
        except Exception as e:  # noqa: BLE001 - recorded as failing, tried again next round
            res.failed[topic] = str(e)[:ERROR_CHARS]
            log.warning("Shopify webhook %s %s not set: %s", store, topic, res.failed[topic])
            _record_failing(db, store, topic, url)
    return res


def chosen(subs: list[Sub], url: str) -> tuple[Sub | None, list[Sub]]:
    """The topic's subscription to keep or move (the one already at `url`, else the first), and
    any others, which are left alone: removing a subscription is not this job's to do."""
    if not subs:
        return None, []
    keep = next((s for s in subs if s[1] == url), subs[0])
    return keep, [s for s in subs if s is not keep]


def _record_failing(db: Database, store: str, topic: str, url: str) -> None:
    """Notes a failing topic; when even that fails (database down) the log says so and the
    other topics still run."""
    try:
        _record(db, store, topic, None, url, "failing")
    except Exception:  # noqa: BLE001 - the log line is all that can be kept
        log.exception("Shopify webhook %s %s: could not record it as failing", store, topic)


def _listing(shop: ShopifyReader) -> tuple[Shape, dict[str, list[Sub]]]:
    """The app's webhooks by topic, in whichever spelling this Shopify accepts."""
    try:
        return URI, _list_all(shop, URI)
    except RuntimeError as e:
        if not re.search(r"\buri\b", str(e), re.I):
            raise
    return CALLBACK, _list_all(shop, CALLBACK)


def _list_all(shop: ShopifyReader, shape: Shape) -> dict[str, list[Sub]]:
    have: dict[str, list[Sub]] = {}
    after: str | None = None
    for _ in range(MOST_PAGES):
        found = shop.data(shape.listing, {"after": after})["webhookSubscriptions"]
        for n in found.get("nodes") or []:
            have.setdefault(n["topic"], []).append((n["id"], address_of(n, shape)))
        info = found.get("pageInfo") or {}
        if not info.get("hasNextPage"):
            break
        after = info.get("endCursor")
    return have


def address_of(node: dict[str, Any], shape: Shape) -> str:
    """Where one listed webhook sends its messages, in this Shopify's spelling."""
    if shape is URI:
        return str(node.get("uri") or "")
    return str((node.get("endpoint") or {}).get("callbackUrl") or "")


def _point(
    shop: ShopifyReader,
    shape: Shape,
    topic: str,
    current: Sub | None,
    url: str,
    res: SetupResult,
) -> str:
    """Leaves, moves or makes one topic's webhook; returns its id."""
    if current and current[1] == url:
        res.kept.append(topic)
        return current[0]
    if current:
        answer = shop.data(shape.update, {"id": current[0], "url": url})[
            "webhookSubscriptionUpdate"
        ]
    else:
        answer = shop.data(shape.create, {"topic": topic, "url": url})["webhookSubscriptionCreate"]
    problems = answer.get("userErrors") or []
    if problems:
        raise RuntimeError("; ".join(str(p.get("message")) for p in problems))
    (res.moved if current else res.made).append(topic)
    return str(answer["webhookSubscription"]["id"])


def _record(
    db: Database, store: str, topic: str, sub_id: str | None, url: str, status: str
) -> None:
    db.rpc(
        "webhook_subscription_save",
        {
            "p_store": store,
            "p_topic": topic_header(topic),
            "p_external_id": sub_id,
            "p_url": url,
            "p_status": status,
        },
    )


# ---------------------------------------------------------------------------- one round
def receiver_url() -> str:
    """The receiver's public address (SYNC_WEBHOOK_URL); empty keeps the job off."""
    return os.environ.get(URL_SETTING, "").strip()


def run_round(db: Database | None = None) -> list[SetupResult]:
    """One round: each store with the sync app's keys; one store failing never stops the other."""
    url = receiver_url()
    if not url:
        return []
    db = db or client()
    out = []
    for store in STORES:
        app = sync_app(store)
        if app is None:
            warn_missing_keys("Shopify webhook setup", store)
            continue
        try:
            res = ensure_webhooks(db, ShopifyReader(asker(app)), store, url)
        except Exception:  # noqa: BLE001 - listing failed; the next store still runs
            log.exception("Shopify webhook setup %s: could not list the app's webhooks", store)
            continue
        log.info(
            "Shopify webhooks %s: %d kept, %d made, %d moved, %d failing",
            store,
            len(res.kept),
            len(res.made),
            len(res.moved),
            len(res.failed),
        )
        out.append(res)
    return out


def minutes() -> int:
    """SYNC_WEBHOOK_SETUP_MINUTES; 0 or less turns the job off."""
    return minutes_setting("SYNC_WEBHOOK_SETUP_MINUTES", DEFAULT_MINUTES)


def should_start() -> bool:
    """Only on the new database, with "shopify.webhooks" in NEW_DB_FLOWMERCE_FILLS, the receiver's
    address in SYNC_WEBHOOK_URL and a round length."""
    return (
        flowmerce_fills(STREAM)
        and bool(receiver_url())
        and minutes() > 0
        and shipping_config().configured
        and is_new_db(client())
    )


_job = BackgroundJob("sync-shopify-webhook-setup", lambda: run_round(), minutes)


def start() -> bool:
    """Start the background job (one thread per process); False when it is switched off."""
    if _job.running() or not should_start():
        return False
    _job.start()
    log.info("Shopify webhooks: pointing them at %s every %d minutes", receiver_url(), minutes())
    return True


def stop() -> None:
    """Stops the background job (tests and shutdown)."""
    _job.stop()

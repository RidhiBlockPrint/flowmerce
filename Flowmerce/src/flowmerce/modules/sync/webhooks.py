"""Shopify's instant messages (webhooks): an order, parcel, refund or return changed, so it is saved
within seconds instead of at the next 15-minute run. Moved from the Firebase backend's webhook.ts
(owner, 15 Dec 2026).

What happens to one message (POST /api/hooks/shopify, the only sync address reachable without
signing in, so it proves itself instead):
1. The signature (HMAC-SHA256 of the exact body, base64, `X-Shopify-Hmac-Sha256`) must match one of
   the store's keys: its sync app's client secret (webhooks the app made, `webhook_setup.py`) or
   its own webhook key from Shopify admin (SHOPIFY_WEBHOOK_SECRET_RBP / _CPC). The shop domain is
   tried first; a key both stores share decides only with the domain. No match: 401.
2. It is kept once in `flowmerce.raw_webhook_event` (`webhook_keep`, by X-Shopify-Webhook-Id; a
   resend is answered and skipped). Only the topic and the ids needed to find the order are kept:
   Shopify's message also carries the customer's name, email and address, which Flowmerce never
   stores (Firebase kept the whole message).
3. Shopify is answered 200 at once. Then, by topic, in one background worker:
   orders/*, refunds/create, fulfillments/*, returns/*: the order is read again from Shopify and
   saved with `ingest_shopify_orders`, exactly as the 15-minute job saves it;
   app/uninstalled: the store's connection is marked revoked (`store_app_uninstalled`);
   customers/data_request, customers/redact, shop/redact (Shopify's privacy messages): kept and
   closed; no customer personal data is stored, so there is nothing to send or erase.

Errors: nothing is shown to a person. A bad signature gets 401 and a log line naming the shop
domain; a body that is not JSON or has no id gets 400. If the message cannot be kept, Shopify gets
500 and sends it again later (up to 8 times in 4 hours). A failed re-read is written on the kept
message (`webhook_done` with the reason) and logged; the 15-minute orders job saves that order
anyway. Off unless NEW_DB_FLOWMERCE_FILLS lists "shopify.webhooks": until then the address answers
404 and nothing is kept.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from ..cro.config import STORE_BRAND
from ..seo.config import config as seo_config
from ..shipping.config import flowmerce_fills
from ..shipping.supabase import client
from .job_runs import Database
from .orders import save_one
from .shopify_orders import OrderReader
from .shopify_store import STORES, asker, sync_app

log = logging.getLogger(__name__)

STREAM = "shopify.webhooks"
PRIVACY_TOPICS = ("customers/data_request", "customers/redact", "shop/redact")
UNINSTALLED = "app/uninstalled"
ORDER_GID = "gid://shopify/Order/"
ERROR_CHARS = 500
# The largest message accepted. Shopify's biggest, an order with 50 lines, its parcels and refunds,
# stays well under this; the cap keeps a stranger's huge body out of the server's memory.
MAX_BODY_BYTES = 1024 * 1024
# The only parts of Shopify's message that are kept: enough to find the order again.
KEPT_FIELDS = ("id", "admin_graphql_api_id", "order_id", "name")


@dataclass(frozen=True)
class Signer:
    """One store as a webhook sender: its shop domain and every key a genuine message may carry."""

    store: str
    domain: str
    keys: tuple[str, ...]


@dataclass(frozen=True)
class Answer:
    """What Shopify is told, and the follow-up to do after answering (None: nothing)."""

    status: int
    body: dict[str, Any]
    follow_up: Callable[[], None] | None = field(default=None, compare=False)


# ---------------------------------------------------------------------------- the checks
def signature_ok(body: bytes, sent: str, key: str) -> bool:
    """The message was signed with this key (compared in constant time)."""
    if not sent or not key:
        return False
    want = base64.b64encode(hmac.new(key.encode(), body, hashlib.sha256).digest())
    # Bytes, not text: a header with characters outside ASCII is simply a mismatch.
    return hmac.compare_digest(want, sent.strip().encode("utf-8", "replace"))


def which_store(body: bytes, domain: str, sent: str, signers: list[Signer]) -> Signer | None:
    """The store that sent it: the one named by the shop domain when its key matches; otherwise
    the only store whose key matches (a key both stores share cannot tell them apart)."""

    def signed(s: Signer) -> bool:
        return any(signature_ok(body, sent, k) for k in s.keys)

    named = next((s for s in signers if s.domain == domain.lower()), None)
    if named and signed(named):
        return named
    matches = [s for s in signers if signed(s)]
    return matches[0] if len(matches) == 1 else None


def order_id_of(topic: str, payload: Any) -> str | None:
    """The order a message is about, for every topic Flowmerce subscribes to; None otherwise."""
    if not isinstance(payload, dict):
        return None
    if topic.startswith("orders/"):
        return payload.get("admin_graphql_api_id") or _gid(payload.get("id"))
    order = payload.get("order")
    if topic.startswith("returns/") and isinstance(order, dict):
        return order.get("admin_graphql_api_id") or _gid(order.get("id"))
    return _gid(payload.get("order_id"))


def _gid(v: Any) -> str | None:
    if v is None or v == "":
        return None
    s = str(v)
    return s if s.startswith("gid://") else f"{ORDER_GID}{s}"


def kept_part(topic: str, payload: Any) -> dict[str, Any]:
    """The part of the message that is stored: ids only, never the customer's details."""
    if not isinstance(payload, dict):
        return {}
    kept = {k: payload[k] for k in KEPT_FIELDS if k in payload}
    order_id = order_id_of(topic, payload)
    return kept | ({"order_gid": order_id} if order_id else {})


# ---------------------------------------------------------------------------- one message
def handle(
    db: Database,
    signers: list[Signer],
    body: bytes,
    headers: Mapping[str, str],
    resave: Callable[[str, str], int],
) -> Answer:
    """Checks and keeps one message; the answer's follow-up saves what it is about.

    `resave(store, order_id)` reads the order again from Shopify and saves it."""
    h = {k.lower(): v for k, v in headers.items()}
    domain = h.get("x-shopify-shop-domain", "").lower()
    topic = h.get("x-shopify-topic", "")
    webhook_id = h.get("x-shopify-webhook-id") or h.get("x-shopify-event-id") or ""
    signer = which_store(body, domain, h.get("x-shopify-hmac-sha256", ""), signers)
    if signer is None:
        log.warning("Shopify webhook refused: the signature does not match (shop %s)", domain)
        return Answer(401, {"error": "signature does not match"})
    try:
        payload = json.loads(body)
    except ValueError:
        return Answer(400, {"error": "not JSON"})
    if not webhook_id:
        return Answer(400, {"error": "no webhook id"})
    kept = (
        db.rpc(
            "webhook_keep",
            {
                "p_store": signer.store,
                "p_topic": topic,
                "p_webhook_id": webhook_id,
                "p_shop_domain": domain,
                "p_headers": {
                    "topic": topic,
                    "domain": domain,
                    "webhook_id": webhook_id,
                    "api_version": h.get("x-shopify-api-version", ""),
                },
                "p_payload": kept_part(topic, payload),
            },
        )
        or {}
    )
    if kept.get("duplicate") or kept.get("id") is None:
        return Answer(200, {"ok": True, "duplicate": True})
    event_id = int(kept["id"])
    follow_up = _follow_up(db, signer.store, topic, payload, event_id, resave)
    return Answer(200, {"ok": True, "store": signer.store}, follow_up)


def _follow_up(
    db: Database,
    store: str,
    topic: str,
    payload: Any,
    event_id: int,
    resave: Callable[[str, str], int],
) -> Callable[[], None]:
    """What to do after Shopify has its answer; every path closes the kept message."""
    order_id = order_id_of(topic, payload)

    def run() -> None:
        error: str | None = None
        try:
            if topic == UNINSTALLED:
                db.rpc("store_app_uninstalled", {"p_store": store})
            elif order_id and topic not in PRIVACY_TOPICS:
                resave(store, order_id)
        except Exception as e:  # noqa: BLE001 - kept on the message; the 15-minute job saves it
            error = str(e)[:ERROR_CHARS]
            log.warning("Shopify webhook %s %s for %s not saved: %s", store, topic, order_id, error)
        db.rpc("webhook_done", {"p_id": event_id, "p_error": error})

    return run


# ---------------------------------------------------------------------------- the wiring
def is_on() -> bool:
    """The address answers only when NEW_DB_FLOWMERCE_FILLS lists "shopify.webhooks"."""
    return flowmerce_fills(STREAM)


def signers() -> list[Signer]:
    """Both stores with every key their messages may be signed with; a store with no key is
    left out (its messages are refused)."""
    out = []
    for store in STORES:
        brand = seo_config.brands.get(STORE_BRAND.get(store, ""))
        domain = _host(brand.shop_domain if brand else "")
        keys = tuple(
            k
            for k in (
                os.environ.get(f"FLOWMERCE_{store}_CLIENT_SECRET", "").strip(),
                os.environ.get(f"SHOPIFY_WEBHOOK_SECRET_{store}", "").strip(),
            )
            if k
        )
        if domain and keys:
            out.append(Signer(store, domain, tuple(dict.fromkeys(keys))))
    return out


def _host(shop: str) -> str:
    """ "https://x.myshopify.com/" -> "x.myshopify.com"."""
    return shop.strip().lower().removeprefix("https://").removeprefix("http://").strip("/")


def resave_order(store: str, order_id: str) -> int:
    """Reads one order again with the store's sync app and saves it."""
    app = sync_app(store)
    if app is None:
        raise RuntimeError(
            f"cannot read {order_id}: set FLOWMERCE_{store}_CLIENT_ID and _CLIENT_SECRET"
        )
    return save_one(client(), OrderReader(asker(app)), store, order_id)


# One worker: messages are followed up one at a time, gentle on Shopify and on the server's memory
# (about 2,350 messages a day, checked in Firebase on 14 Dec 2026).
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="shopify-webhook")


def receive(body: bytes, headers: Mapping[str, str]) -> Answer:
    """One message from Shopify: checked and kept now, followed up in the background."""
    answer = handle(client(), signers(), body, headers, resave_order)
    if answer.follow_up is not None:
        _worker.submit(_safely, answer.follow_up)
    return answer


def _safely(work: Callable[[], None]) -> None:
    try:
        work()
    except Exception:  # noqa: BLE001 - the worker must keep running; the message stays open
        log.exception("Shopify webhook follow-up failed")

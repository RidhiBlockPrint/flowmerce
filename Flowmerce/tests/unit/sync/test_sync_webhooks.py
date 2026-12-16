"""Shopify's instant messages: only a genuine signature gets in, each message is kept once and
without customer details, and every follow-up closes the kept message. Made-up ids; no network."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from collections.abc import Callable
from typing import Any

import pytest

from flowmerce.modules.sync import webhooks
from flowmerce.modules.sync.orders import save_one
from flowmerce.modules.sync.shopify_orders import OrderReader
from flowmerce.modules.sync.webhooks import (
    Signer,
    handle,
    kept_part,
    order_id_of,
    signature_ok,
    which_store,
)

APP_KEY_RBP = "made-up-app-secret-rbp"
APP_KEY_CPC = "made-up-app-secret-cpc"
SHARED = "made-up-key-both-stores"
RBP = Signer("RBP", "ridhi-test.myshopify.com", (APP_KEY_RBP,))
CPC = Signer("CPC", "cpc-test.myshopify.com", (APP_KEY_CPC, "made-up-admin-key-cpc"))
SIGNERS = [RBP, CPC]

ORDER_MESSAGE = {
    "id": 7678091231393,
    "admin_graphql_api_id": "gid://shopify/Order/7678091231393",
    "name": "#RBP9361",
    "email": "someone@example.test",
    "customer": {"first_name": "Made", "last_name": "Up", "phone": "+10000000000"},
    "shipping_address": {"address1": "1 Test Street", "zip": "00000", "city": "Testville"},
    "note": "leave at the door",
}


def sign(body: bytes, key: str) -> str:
    return base64.b64encode(hmac.new(key.encode(), body, hashlib.sha256).digest()).decode()


def message(
    payload: Any = ORDER_MESSAGE,
    *,
    topic: str = "orders/updated",
    key: str = APP_KEY_RBP,
    domain: str = RBP.domain,
    webhook_id: str = "wh-1",
) -> tuple[bytes, dict[str, str]]:
    body = json.dumps(payload).encode()
    headers = {
        "X-Shopify-Topic": topic,
        "X-Shopify-Shop-Domain": domain,
        "X-Shopify-Hmac-Sha256": sign(body, key),
        "X-Shopify-Webhook-Id": webhook_id,
        "X-Shopify-API-Version": "2025-10",
    }
    return body, headers


class FakeDatabase:
    """Keeps each webhook id once, as webhook_keep does, and every call."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.seen: set[str] = set()

    def rpc(self, fn: str, args: dict[str, Any]) -> Any:
        self.calls.append((fn, args))
        if fn == "webhook_keep":
            if args["p_webhook_id"] in self.seen:
                return {"id": 1, "duplicate": True}  # the first copy's id
            self.seen.add(args["p_webhook_id"])
            return {"id": len(self.seen), "duplicate": False}
        return None

    def called(self, fn: str) -> list[dict[str, Any]]:
        return [a for f, a in self.calls if f == fn]


class Resaver:
    def __init__(self, error: Exception | None = None) -> None:
        self.asked: list[tuple[str, str]] = []
        self.error = error

    def __call__(self, store: str, order_id: str) -> int:
        self.asked.append((store, order_id))
        if self.error:
            raise self.error
        return 1


def receive(
    db: FakeDatabase, body: bytes, headers: dict[str, str], resave: Resaver | None = None
) -> webhooks.Answer:
    answer = handle(db, SIGNERS, body, headers, resave or Resaver())
    if answer.follow_up:
        answer.follow_up()
    return answer


# ------------------------------------------------------------------------------ signatures
def test_a_genuine_signature_matches_and_a_changed_body_does_not() -> None:
    body = b'{"id": 1}'
    assert signature_ok(body, sign(body, "k"), "k")
    assert not signature_ok(b'{"id": 2}', sign(body, "k"), "k")
    assert not signature_ok(body, sign(body, "other"), "k")
    assert not signature_ok(body, "", "k") and not signature_ok(body, sign(body, ""), "")


def test_a_signature_with_characters_outside_ascii_is_a_plain_mismatch() -> None:
    assert not signature_ok(b"{}", "\u00e9" * 44, "k")
    db = FakeDatabase()
    body, headers = message()
    headers["X-Shopify-Hmac-Sha256"] = "\u00ff" + headers["X-Shopify-Hmac-Sha256"][1:]
    assert receive(db, body, headers).status == 401 and db.calls == []


def test_the_store_named_by_the_domain_wins_when_its_key_matches() -> None:
    body = b"{}"
    assert which_store(body, CPC.domain.upper(), sign(body, APP_KEY_CPC), SIGNERS) is CPC
    # the shop's own admin key works too
    assert which_store(body, CPC.domain, sign(body, "made-up-admin-key-cpc"), SIGNERS) is CPC


def test_a_wrong_domain_falls_back_to_the_only_store_whose_key_matches() -> None:
    body = b"{}"
    assert which_store(body, "someone-else.myshopify.com", sign(body, APP_KEY_RBP), SIGNERS) is RBP


def test_a_key_both_stores_share_decides_only_with_the_domain() -> None:
    both = [Signer("RBP", RBP.domain, (SHARED,)), Signer("CPC", CPC.domain, (SHARED,))]
    body = b"{}"
    assert which_store(body, CPC.domain, sign(body, SHARED), both) is both[1]
    assert which_store(body, "x.myshopify.com", sign(body, SHARED), both) is None


# ------------------------------------------------------------------------------ which order
@pytest.mark.parametrize(
    ("topic", "payload", "order"),
    [
        (
            "orders/updated",
            {"admin_graphql_api_id": "gid://shopify/Order/5"},
            "gid://shopify/Order/5",
        ),
        ("orders/create", {"id": 5}, "gid://shopify/Order/5"),
        ("refunds/create", {"order_id": 6}, "gid://shopify/Order/6"),
        ("fulfillments/update", {"order_id": "7"}, "gid://shopify/Order/7"),
        (
            "returns/request",
            {"order": {"admin_graphql_api_id": "gid://shopify/Order/8"}},
            "gid://shopify/Order/8",
        ),
        ("returns/close", {"order": {"id": "gid://shopify/Order/9"}}, "gid://shopify/Order/9"),
        ("returns/approve", {"order": {"id": 10}}, "gid://shopify/Order/10"),
        ("app/uninstalled", {"id": 11, "domain": "x"}, None),
        ("orders/updated", [], None),
        ("orders/updated", {"id": ""}, None),
    ],
)
def test_the_order_a_message_is_about(topic: str, payload: Any, order: str | None) -> None:
    assert order_id_of(topic, payload) == order


def test_only_ids_are_kept_never_the_customers_details() -> None:
    kept = kept_part("orders/updated", ORDER_MESSAGE)
    assert kept == {
        "id": 7678091231393,
        "admin_graphql_api_id": "gid://shopify/Order/7678091231393",
        "name": "#RBP9361",
        "order_gid": "gid://shopify/Order/7678091231393",
    }
    text = json.dumps(kept)
    for word in ("email", "customer", "address", "zip", "phone", "note", "Testville", "Made"):
        assert word not in text


# ------------------------------------------------------------------------------ one message
def test_an_order_message_is_kept_then_the_order_is_saved_again() -> None:
    db, resave = FakeDatabase(), Resaver()
    answer = receive(db, *message(), resave)
    assert (answer.status, answer.body) == (200, {"ok": True, "store": "RBP"})
    kept = db.called("webhook_keep")[0]
    assert (kept["p_store"], kept["p_topic"], kept["p_webhook_id"]) == (
        "RBP",
        "orders/updated",
        "wh-1",
    )
    assert "email" not in json.dumps(kept["p_payload"])
    assert kept["p_headers"]["api_version"] == "2025-10"
    assert resave.asked == [("RBP", "gid://shopify/Order/7678091231393")]
    assert db.called("webhook_done") == [{"p_id": 1, "p_error": None}]


def test_shopify_is_answered_before_the_order_is_read() -> None:
    db, resave = FakeDatabase(), Resaver()
    answer = handle(db, SIGNERS, *message(), resave)
    assert answer.status == 200 and resave.asked == [] and answer.follow_up is not None


def test_a_resent_message_is_answered_and_skipped() -> None:
    db, resave = FakeDatabase(), Resaver()
    receive(db, *message(), resave)
    again = receive(db, *message(), resave)
    assert again.body == {"ok": True, "duplicate": True} and again.follow_up is None
    assert len(resave.asked) == 1


def test_a_bad_signature_is_refused_and_nothing_is_kept() -> None:
    db = FakeDatabase()
    answer = receive(db, *message(key="a-guessed-key"))
    assert answer.status == 401 and db.calls == []


def test_a_body_changed_after_signing_is_refused() -> None:
    db = FakeDatabase()
    body, headers = message()
    answer = receive(db, body.replace(b"9361", b"9362"), headers)
    assert answer.status == 401 and db.calls == []


@pytest.mark.parametrize("webhook_id", ["", None])
def test_a_message_without_an_id_is_refused(webhook_id: str | None) -> None:
    db = FakeDatabase()
    body, headers = message()
    headers.pop("X-Shopify-Webhook-Id")
    if webhook_id is not None:
        headers["X-Shopify-Webhook-Id"] = webhook_id
    assert receive(db, body, headers).status == 400 and db.calls == []


def test_the_event_id_header_is_used_when_there_is_no_webhook_id() -> None:
    db = FakeDatabase()
    body, headers = message()
    headers.pop("X-Shopify-Webhook-Id")
    headers["X-Shopify-Event-Id"] = "ev-9"
    assert receive(db, body, headers).status == 200
    assert db.called("webhook_keep")[0]["p_webhook_id"] == "ev-9"


def test_a_body_that_is_not_json_is_refused() -> None:
    db = FakeDatabase()
    body = b"not json"
    headers = message()[1] | {"X-Shopify-Hmac-Sha256": sign(body, APP_KEY_RBP)}
    assert receive(db, body, headers).status == 400 and db.calls == []


def test_a_failed_re_read_is_written_on_the_message_and_shopify_still_gets_200() -> None:
    db = FakeDatabase()
    answer = receive(db, *message(), Resaver(RuntimeError("Shopify 503: down")))
    assert answer.status == 200
    assert db.called("webhook_done") == [{"p_id": 1, "p_error": "Shopify 503: down"}]


def test_an_uninstalled_app_marks_the_store_revoked() -> None:
    db, resave = FakeDatabase(), Resaver()
    receive(db, *message({"id": 1, "domain": RBP.domain}, topic="app/uninstalled"), resave)
    assert db.called("store_app_uninstalled") == [{"p_store": "RBP"}]
    assert resave.asked == [] and db.called("webhook_done") == [{"p_id": 1, "p_error": None}]


@pytest.mark.parametrize("topic", ["customers/data_request", "customers/redact", "shop/redact"])
def test_privacy_messages_are_kept_and_closed_and_nothing_is_read(topic: str) -> None:
    db, resave = FakeDatabase(), Resaver()
    # even with an order number in it, a privacy message never triggers a Shopify read
    payload = {"shop_domain": RBP.domain, "order_id": 5, "customer": {"email": "x"}}
    assert receive(db, *message(payload, topic=topic), resave).status == 200
    assert resave.asked == [] and db.called("webhook_done") == [{"p_id": 1, "p_error": None}]
    assert "email" not in json.dumps(db.called("webhook_keep")[0]["p_payload"])


def test_a_topic_without_an_order_is_kept_and_closed() -> None:
    db, resave = FakeDatabase(), Resaver()
    receive(db, *message({"id": 3}, topic="products/update"), resave)
    assert resave.asked == [] and len(db.called("webhook_done")) == 1


def test_a_message_from_cpc_is_saved_for_cpc() -> None:
    db, resave = FakeDatabase(), Resaver()
    receive(db, *message(key=APP_KEY_CPC, domain=CPC.domain), resave)
    assert resave.asked[0][0] == "CPC"


# ------------------------------------------------------------------------------ the wiring
def test_the_keys_come_from_the_sync_app_and_the_stores_own_webhook_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FLOWMERCE_RBP_CLIENT_SECRET", "a")
    monkeypatch.setenv("SHOPIFY_WEBHOOK_SECRET_RBP", "b")
    monkeypatch.setenv("FLOWMERCE_CPC_CLIENT_SECRET", "")
    monkeypatch.setenv("SHOPIFY_WEBHOOK_SECRET_CPC", "")
    found = {s.store: s for s in webhooks.signers()}
    assert found["RBP"].keys == ("a", "b")
    assert "CPC" not in found  # no key: its messages are refused


@pytest.mark.parametrize(
    ("shop", "host"),
    [("https://X.myshopify.com/", "x.myshopify.com"), ("x.myshopify.com", "x.myshopify.com")],
)
def test_a_shop_address_becomes_its_domain(shop: str, host: str) -> None:
    assert webhooks._host(shop) == host


def test_off_unless_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "ads,shopify.orders")
    assert webhooks.is_on() is False
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "ads,shopify.webhooks")
    assert webhooks.is_on() is True


def test_re_reading_needs_the_sync_app(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(webhooks, "sync_app", lambda s: None)
    with pytest.raises(RuntimeError, match="FLOWMERCE_RBP_CLIENT_ID"):
        webhooks.resave_order("RBP", "gid://shopify/Order/1")


# ------------------------------------------------------------------------------ one order
def answer_with(
    order: dict[str, Any] | None,
) -> tuple[Callable[[str, dict[str, Any]], dict[str, Any]], list[tuple[str, dict[str, Any]]]]:
    asked: list[tuple[str, dict[str, Any]]] = []

    def ask(query: str, variables: dict[str, Any]) -> dict[str, Any]:
        asked.append((query, variables))
        return {"data": {"order": order}}

    return ask, asked


def test_one_order_is_read_by_its_id_and_saved_like_the_job_saves_it() -> None:
    order = {
        "id": "gid://shopify/Order/5",
        "name": "#RBP5",
        "updatedAt": "2026-12-15T06:00:00Z",
        "note": "private",
    }
    ask, asked = answer_with(order)

    class Db:
        args: dict[str, Any] = {}

        def rpc(self, fn: str, args: dict[str, Any]) -> Any:
            assert fn == "ingest_shopify_orders"
            Db.args = args
            return {"orders": 1}

    assert (
        save_one(Db(), OrderReader(ask, sleep=lambda s: None), "RBP", "gid://shopify/Order/5") == 1
    )
    assert asked[0][1] == {"id": "gid://shopify/Order/5"} and "order(id: $id)" in asked[0][0]
    assert Db.args["p_run"] is None and Db.args["p_store"] == "RBP"
    saved = Db.args["p_orders"][0]
    assert saved["external_id"] == "gid://shopify/Order/5" and "private" not in json.dumps(saved)


def test_an_order_shopify_no_longer_has_saves_nothing() -> None:
    ask, _ = answer_with(None)

    class Db:
        def rpc(self, fn: str, args: dict[str, Any]) -> Any:
            raise AssertionError("nothing should be saved")

    assert (
        save_one(Db(), OrderReader(ask, sleep=lambda s: None), "RBP", "gid://shopify/Order/5") == 0
    )

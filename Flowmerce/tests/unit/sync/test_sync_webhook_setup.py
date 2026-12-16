"""Pointing the stores' webhooks at Flowmerce: right ones are left alone, others moved or made, one
failing topic never stops the rest, and it runs only with both switches on. Fake Shopify; no
network, nothing is written to a store."""

from __future__ import annotations

from typing import Any

import pytest

from flowmerce.modules.sync import webhook_setup
from flowmerce.modules.sync.shopify_store import ShopifyReader
from flowmerce.modules.sync.webhook_setup import TOPICS, chosen, ensure_webhooks, topic_header

URL = "https://erp.example.test/flowmerce/api/hooks/shopify"
FIREBASE = "https://asia-south1-x.cloudfunctions.net/flowmerceShopifyWebhook"


class FakeShopify:
    """The app's webhooks in Shopify; answers listing, create and update like the Admin API."""

    def __init__(
        self,
        have: dict[str, str],
        *,
        refuse: set[str] | None = None,
        uri_unknown: bool = False,
    ) -> None:
        self.have = {
            t: (f"gid://shopify/WebhookSubscription/{i}", u)
            for i, (t, u) in enumerate(have.items())
        }
        self.refuse = refuse or set()
        self.uri_unknown = uri_unknown
        self.writes: list[tuple[str, dict[str, Any]]] = []
        self.extra: list[dict[str, Any]] = []  # more listed subscriptions, e.g. a second per topic

    def __call__(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        if self.uri_unknown and "uri" in query:
            raise RuntimeError("Shopify: Field 'uri' doesn't exist on type 'WebhookSubscription'")
        if query.startswith("query"):
            nodes = [
                {"id": i, "topic": t, "uri": u, "endpoint": {"callbackUrl": u}}
                for t, (i, u) in self.have.items()
            ]
            nodes += [n | {"endpoint": {"callbackUrl": n["uri"]}} for n in self.extra]
            return {"data": {"webhookSubscriptions": {"nodes": nodes, "pageInfo": {}}}}
        self.writes.append((query, variables))
        topic = variables.get("topic") or next(
            t for t, (i, _) in self.have.items() if i == variables.get("id")
        )
        key = "webhookSubscriptionUpdate" if "Update" in query else "webhookSubscriptionCreate"
        if topic in self.refuse:
            return {
                "data": {
                    key: {
                        "webhookSubscription": None,
                        "userErrors": [{"field": "uri", "message": "Address not allowed"}],
                    }
                }
            }
        return {
            "data": {key: {"webhookSubscription": {"id": f"gid://new/{topic}"}, "userErrors": []}}
        }


class FakeDatabase:
    def __init__(self) -> None:
        self.saved: list[dict[str, Any]] = []

    def rpc(self, fn: str, args: dict[str, Any]) -> Any:
        assert fn == "webhook_subscription_save"
        self.saved.append(args)


def setup(shop: FakeShopify) -> tuple[webhook_setup.SetupResult, FakeDatabase]:
    db = FakeDatabase()
    return ensure_webhooks(db, ShopifyReader(shop, sleep=lambda s: None), "RBP", URL), db


def test_a_store_with_no_webhooks_gets_all_twelve() -> None:
    shop = FakeShopify({})
    res, db = setup(shop)
    assert res.made == list(TOPICS) and not res.moved and not res.kept and not res.failed
    assert len(shop.writes) == 12 and all(v["url"] == URL for _, v in shop.writes)
    assert [s["p_topic"] for s in db.saved][:2] == ["orders/create", "orders/updated"]
    assert {s["p_status"] for s in db.saved} == {"active"}


def test_webhooks_pointing_at_firebase_are_moved_and_right_ones_left_alone() -> None:
    shop = FakeShopify({"ORDERS_CREATE": URL, "ORDERS_UPDATED": FIREBASE})
    res, _ = setup(shop)
    assert res.kept == ["ORDERS_CREATE"] and res.moved == ["ORDERS_UPDATED"]
    assert len(res.made) == 10
    assert not any(v.get("topic") == "ORDERS_CREATE" for _, v in shop.writes)


def test_running_again_changes_nothing() -> None:
    shop = FakeShopify({t: URL for t in TOPICS})
    res, db = setup(shop)
    assert res.kept == list(TOPICS) and shop.writes == []
    assert len(db.saved) == 12


def test_a_refused_topic_is_recorded_as_failing_and_the_rest_still_run() -> None:
    shop = FakeShopify({}, refuse={"RETURNS_REQUEST"})
    res, db = setup(shop)
    assert res.failed == {"RETURNS_REQUEST": "Address not allowed"}
    assert "RETURNS_REQUEST" not in res.made and len(res.made) == 11
    failing = [s for s in db.saved if s["p_status"] == "failing"]
    assert failing == [
        {
            "p_store": "RBP",
            "p_topic": "returns/request",
            "p_external_id": None,
            "p_url": URL,
            "p_status": "failing",
        }
    ]


def test_an_older_shopify_is_asked_with_callback_url() -> None:
    shop = FakeShopify({"ORDERS_CREATE": URL}, uri_unknown=True)
    res, _ = setup(shop)
    assert res.kept == ["ORDERS_CREATE"]
    assert all("callbackUrl" in q for q, _ in shop.writes)


def test_with_two_webhooks_on_one_topic_the_one_already_right_is_kept() -> None:
    url_sub, old_sub = ("gid://a", URL), ("gid://b", FIREBASE)
    assert chosen([old_sub, url_sub], URL) == (url_sub, [old_sub])
    assert chosen([old_sub, ("gid://c", FIREBASE)], URL) == (old_sub, [("gid://c", FIREBASE)])
    assert chosen([], URL) == (None, [])


def test_a_second_firebase_webhook_is_not_moved_onto_the_taken_address() -> None:
    shop = FakeShopify({"ORDERS_CREATE": URL})
    shop.extra = [{"id": "gid://old", "topic": "ORDERS_CREATE", "uri": FIREBASE}]
    res, _ = setup(shop)
    assert "ORDERS_CREATE" in res.kept and "ORDERS_CREATE" not in res.failed
    assert not any(v.get("id") == "gid://old" for _, v in shop.writes)


def test_the_database_down_while_recording_a_failure_does_not_stop_the_other_topics() -> None:
    class Down(FakeDatabase):
        def rpc(self, fn: str, args: dict[str, Any]) -> Any:
            if args["p_status"] == "failing":
                raise RuntimeError("database down")
            return super().rpc(fn, args)

    shop = FakeShopify({}, refuse={"ORDERS_CREATE"})
    res = ensure_webhooks(Down(), ShopifyReader(shop, sleep=lambda s: None), "RBP", URL)
    assert list(res.failed) == ["ORDERS_CREATE"] and len(res.made) == 11


def test_topic_headers_match_what_shopify_sends() -> None:
    assert topic_header("ORDERS_CREATE") == "orders/create"
    assert topic_header("APP_UNINSTALLED") == "app/uninstalled"
    assert topic_header("FULFILLMENTS_UPDATE") == "fulfillments/update"


def test_the_privacy_topics_are_not_made_here() -> None:
    assert not any(t.startswith(("CUSTOMERS_", "SHOP_")) for t in TOPICS)


@pytest.mark.parametrize(
    ("fills", "url", "starts"),
    [
        ("shopify.orders", URL, False),
        ("shopify.webhooks", "", False),
        ("shopify.webhooks", URL, True),
    ],
)
def test_it_writes_to_shopify_only_with_both_switches_on(
    monkeypatch: pytest.MonkeyPatch, fills: str, url: str, starts: bool
) -> None:
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", fills)
    monkeypatch.setenv("SYNC_WEBHOOK_URL", url)
    monkeypatch.setenv("SYNC_WEBHOOK_SETUP_MINUTES", "30")
    monkeypatch.setattr(
        webhook_setup, "shipping_config", lambda: type("C", (), {"configured": True})
    )
    monkeypatch.setattr(webhook_setup, "client", lambda: None)
    monkeypatch.setattr(webhook_setup, "is_new_db", lambda c: True)
    assert webhook_setup.should_start() is starts


def test_a_round_without_an_address_does_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SYNC_WEBHOOK_URL", "")
    assert webhook_setup.run_round(FakeDatabase()) == []


def test_a_round_skips_a_store_without_keys_and_goes_on_after_a_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SYNC_WEBHOOK_URL", URL)
    monkeypatch.setattr(webhook_setup, "sync_app", lambda s: None if s == "CPC" else object())
    monkeypatch.setattr(webhook_setup, "asker", lambda app: FakeShopify({}))
    res = webhook_setup.run_round(FakeDatabase())
    assert [r.store for r in res] == ["RBP"] and len(res[0].made) == 12

    def broken(app: object) -> FakeShopify:
        raise RuntimeError("Shopify 401: refused")

    monkeypatch.setattr(webhook_setup, "sync_app", lambda s: object())
    monkeypatch.setattr(webhook_setup, "asker", broken)
    assert webhook_setup.run_round(FakeDatabase()) == []

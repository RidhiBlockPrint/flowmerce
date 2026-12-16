"""POST /api/hooks/shopify through the real HTTP stack, as Shopify would call it: from another
computer, with no sign-in and no CSRF header. Only that exact method and path get through; it is
404 while switched off. The receiver itself is faked (no database, no Shopify)."""

from __future__ import annotations

from typing import Any

import pytest
from tests.fixtures.seo import remote_client

from flowmerce.modules.seo.app import create_app
from flowmerce.modules.sync import webhooks
from flowmerce.modules.sync.webhooks import Answer

PATH = "/api/hooks/shopify"


@pytest.fixture(scope="module")
def app() -> Any:
    return create_app()


@pytest.fixture
def received(monkeypatch: pytest.MonkeyPatch) -> list[tuple[bytes, dict[str, str]]]:
    got: list[tuple[bytes, dict[str, str]]] = []

    def fake(body: bytes, headers: dict[str, str]) -> Answer:
        got.append((body, headers))
        return Answer(200, {"ok": True, "store": "RBP"})

    monkeypatch.setattr(webhooks, "receive", fake)
    return got


def test_switched_off_it_answers_404_and_keeps_nothing(
    app: Any, received: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "shopify.orders")
    r = remote_client(app).post(PATH, content=b"{}")
    assert r.status_code == 404 and received == []


def test_switched_on_shopify_reaches_it_without_signing_in(
    app: Any, received: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "shopify.webhooks")
    body = b'{"id": 1,   "name": "#RBP1"}'  # odd spacing: the exact bytes must arrive
    r = remote_client(app).post(
        PATH,
        content=body,
        headers={"X-Shopify-Topic": "orders/updated", "Content-Type": "application/json"},
    )
    assert r.status_code == 200 and r.json() == {"ok": True, "store": "RBP"}
    assert received[0][0] == body
    assert received[0][1]["x-shopify-topic"] == "orders/updated"


def test_the_receivers_refusal_reaches_shopify(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "shopify.webhooks")
    monkeypatch.setattr(
        webhooks, "receive", lambda b, h: Answer(401, {"error": "signature does not match"})
    )
    assert remote_client(app).post(PATH, content=b"{}").status_code == 401


def test_a_message_that_cannot_be_kept_gets_500_so_shopify_sends_it_again(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "shopify.webhooks")

    def down(body: bytes, headers: dict[str, str]) -> Answer:
        raise RuntimeError("database down")

    monkeypatch.setattr(webhooks, "receive", down)
    assert remote_client(app).post(PATH, content=b"{}").status_code == 500


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", PATH),
        ("PUT", PATH),
        ("POST", PATH + "/"),
        ("POST", PATH + "/x"),
        ("POST", "/api/hooks/shop"),
    ],
)
def test_no_other_method_or_path_is_reachable_from_outside(
    app: Any, received: list[Any], monkeypatch: pytest.MonkeyPatch, method: str, path: str
) -> None:
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "shopify.webhooks")
    r = remote_client(app).request(method, path, content=b"{}")
    assert r.status_code == 403 and r.json()["code"] == "local_only" and received == []


def test_a_body_over_the_cap_is_refused_before_it_reaches_the_receiver(
    app: Any, received: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "shopify.webhooks")
    monkeypatch.setattr(webhooks, "MAX_BODY_BYTES", 100)
    r = remote_client(app).post(PATH, content=b"x" * 101)
    assert r.status_code == 413 and received == []
    assert remote_client(app).post(PATH, content=b"x" * 100).status_code == 200

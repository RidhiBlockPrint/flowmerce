"""Asking Amazon: the login keys, the kept token, the gap between calls, and which failures are
asked again. A fake Amazon (httpx.MockTransport); no network."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from flowmerce.modules.sync import amazon_sp
from flowmerce.modules.sync.amazon_sp import (
    GAP_SECONDS,
    LWA_URL,
    TRIES,
    AmazonError,
    AmazonLogin,
    SellingPartner,
    amazon_login,
)

LOGIN = AmazonLogin("amzn1.client.abc123", "secret-value", "Atzr|refresh-token-0001")
STOCK = "/fba/inventory/v1/summaries"


class FakeAmazon:
    """Answers the login with a token and each SP-API GET with the next prepared answer."""

    def __init__(self, *answers: httpx.Response | Exception) -> None:
        self.answers = list(answers)
        self.logins = 0
        self.gets: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if str(request.url) == LWA_URL:
            self.logins += 1
            return httpx.Response(200, json={"access_token": "tok-1", "expires_in": 3600})
        self.gets.append(request)
        answer = self.answers.pop(0) if self.answers else httpx.Response(200, json={})
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture(autouse=True)
def no_kept_tokens() -> None:
    amazon_sp._tokens.clear()


def amazon(fake: FakeAmazon, sleeps: list[float], clock: Callable[[], float] = lambda: 0.0):
    http = httpx.Client(transport=httpx.MockTransport(fake))
    return SellingPartner(LOGIN, http, sleep=sleeps.append, clock=clock)


# ---- keys
def test_a_store_needs_all_three_amazon_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AMAZON_RBP_CLIENT_ID", "id")
    monkeypatch.setenv("AMAZON_RBP_CLIENT_SECRET", "secret")
    monkeypatch.setenv("AMAZON_RBP_REFRESH_TOKEN", " ")
    assert amazon_login("RBP") is None
    monkeypatch.setenv("AMAZON_RBP_REFRESH_TOKEN", "refresh")
    assert amazon_login("RBP") == AmazonLogin("id", "secret", "refresh")
    assert amazon_login("CPC") is None  # the other store's keys are its own


# ---- answers
def test_a_get_sends_the_token_and_the_question() -> None:
    fake = FakeAmazon(httpx.Response(200, json={"payload": {"x": 1}}))
    sp = amazon(fake, [])
    assert sp.get("stock", STOCK, {"details": "true"}) == {"payload": {"x": 1}}
    sent = fake.gets[0]
    assert sent.headers["x-amz-access-token"] == "tok-1"
    assert sent.url.params["details"] == "true"
    assert sp.calls == 1


def test_the_token_is_kept_between_calls_and_runs() -> None:
    fake = FakeAmazon()
    amazon(fake, []).get("a", STOCK)
    amazon(fake, []).get("b", STOCK)
    assert fake.logins == 1


def test_calls_keep_a_gap_between_them() -> None:
    sleeps: list[float] = []
    sp = amazon(FakeAmazon(), sleeps, clock=lambda: 100.0)
    sp.get("a", STOCK)
    sp.get("b", STOCK)
    assert sleeps == [pytest.approx(GAP_SECONDS)]


# ---- failures
def test_too_many_calls_waits_amazons_retry_after_then_asks_again() -> None:
    fake = FakeAmazon(
        httpx.Response(429, headers={"Retry-After": "3"}), httpx.Response(200, json={"ok": 1})
    )
    sleeps: list[float] = []
    assert amazon(fake, sleeps).get("a", STOCK) == {"ok": 1}
    assert sleeps == [3.0]


def test_a_server_error_is_asked_again_waiting_longer_each_time() -> None:
    fake = FakeAmazon(httpx.Response(503), httpx.Response(500), httpx.Response(200, json={}))
    sleeps: list[float] = []
    amazon(fake, sleeps).get("a", STOCK)
    assert sleeps == [2.5, 5.0]


def test_no_answer_is_asked_again_and_then_named() -> None:
    fake = FakeAmazon(*[httpx.ConnectError("down")] * TRIES)
    with pytest.raises(AmazonError, match="no answer") as caught:
        amazon(fake, []).get("Amazon FBA stock", STOCK)
    assert len(fake.gets) == TRIES
    assert caught.value.status == 0


@pytest.mark.parametrize("status", [400, 404])
def test_nothing_at_amazon_is_not_asked_again_and_counts_as_gone(status: int) -> None:
    fake = FakeAmazon(
        httpx.Response(status, json={"errors": [{"code": "NotFound", "message": "none"}]})
    )
    with pytest.raises(AmazonError, match="NotFound - none") as caught:
        amazon(fake, []).get("Amazon MCF order", "/x")
    assert caught.value.gone()
    assert len(fake.gets) == 1


def test_a_refused_permission_is_not_gone() -> None:
    fake = FakeAmazon(httpx.Response(403, json={"errors": [{"code": "Unauthorized"}]}))
    with pytest.raises(AmazonError) as caught:
        amazon(fake, []).get("a", STOCK)
    assert not caught.value.gone()


def test_a_refused_login_names_the_client_but_never_the_secret() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400, json={"error": "invalid_grant", "error_description": "bad refresh token"}
        )

    sp = SellingPartner(LOGIN, httpx.Client(transport=httpx.MockTransport(refuse)))
    with pytest.raises(AmazonError) as caught:
        sp.get("a", STOCK)
    message = str(caught.value)
    assert "invalid_grant - bad refresh token" in message
    assert "abc123" in message
    assert LOGIN.client_secret not in message and LOGIN.refresh_token not in message


@pytest.mark.parametrize("retry_after", ["0", "-5", "soon"])
def test_a_retry_after_that_is_not_a_wait_falls_back_to_growing_waits(retry_after: str) -> None:
    fake = FakeAmazon(
        httpx.Response(429, headers={"Retry-After": retry_after}), httpx.Response(200, json={})
    )
    sleeps: list[float] = []
    amazon(fake, sleeps).get("a", STOCK)
    assert sleeps == [2.5]


def test_an_unreadable_answer_names_the_call() -> None:
    fake = FakeAmazon(httpx.Response(200, text="<html>not json</html>"))
    with pytest.raises(AmazonError, match="Amazon FBA stock: .*not readable"):
        amazon(fake, []).get("Amazon FBA stock", STOCK)


def test_an_empty_answer_is_an_empty_page() -> None:
    assert amazon(FakeAmazon(httpx.Response(200)), []).get("a", STOCK) == {}


# ---- the three gift writes, and nothing else (owner, 22 Dec 2026, L1)
GIFT = "RBP-GIFT-20261222-01"
ORDERS = amazon_sp.MCF_ORDERS


def order_body(number: str, shown: str | None = None) -> dict[str, str]:
    return {"sellerFulfillmentOrderId": number, "displayableOrderId": shown or number}


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", ORDERS, order_body("#7254")),
        ("POST", ORDERS, order_body(GIFT, "#7254")),
        ("POST", ORDERS, order_body(f"{GIFT}\n")),
        ("POST", ORDERS, order_body(f"X{GIFT}")),
        ("POST", ORDERS, {}),
        ("PUT", f"{ORDERS}/7254/cancel", {}),
        ("PUT", f"{ORDERS}/{GIFT}/../7254/cancel", {}),
        ("PUT", f"{ORDERS}/{GIFT}", {}),
        ("PUT", f"{ORDERS}/{GIFT}/return", {}),
        ("PUT", f"/other/{GIFT}/cancel", {}),
        ("DELETE", f"{ORDERS}/{GIFT}/cancel", {}),
        ("PATCH", "/listings/2021-08-01/items/x/IQ-Q", {}),
    ],
)
def test_every_other_write_is_refused_before_anything_is_sent(
    method: str, path: str, body: dict[str, str]
) -> None:
    fake = FakeAmazon()
    with pytest.raises(amazon_sp.WriteNotAllowedError):
        amazon(fake, [])._write("try", method, path, body, 1)
    assert fake.gets == [] and fake.logins == 0


def test_a_gift_is_placed_once_even_when_amazon_does_not_answer() -> None:
    fake = FakeAmazon(httpx.ReadTimeout("lost"), httpx.Response(200))
    with pytest.raises(AmazonError) as e:
        amazon(fake, []).create_gift_order(order_body(GIFT))
    assert e.value.status == 0 and len(fake.gets) == 1


def test_a_gift_quote_and_a_gift_cancel_are_allowed() -> None:
    fake = FakeAmazon()
    sp = amazon(fake, [])
    sp.quote({"items": []})
    sp.cancel_gift_order(GIFT)
    assert [(r.method, r.url.path) for r in fake.gets] == [
        ("POST", f"{ORDERS}/preview"),
        ("PUT", f"{ORDERS}/{GIFT}/cancel"),
    ]


def test_a_refusal_carries_amazons_code_and_only_a_plain_one() -> None:
    def said(code: object) -> httpx.Response:
        return httpx.Response(400, json={"errors": [{"code": code, "message": "m"}]})

    assert amazon_sp.amazon_code(said("InvalidInput")) == "InvalidInput"
    assert amazon_sp.amazon_code(said("1 Sample Street")) == ""
    assert amazon_sp.amazon_code(httpx.Response(500, text="oops")) == ""

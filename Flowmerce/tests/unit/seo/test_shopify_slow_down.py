"""How the shared Shopify helper behaves when Shopify asks us to slow down (owner, 8 Dec 2026: a
Cotton Print Club page waited 23 s in silence). Pinned before the change; no network."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.integrations import shopify

THROTTLED = {"errors": [{"message": "Throttled", "extensions": {"code": "THROTTLED"}}]}
ANSWER = {"data": {"shop": {"name": "Ridhi"}}}


class Reply:
    """A Shopify answer as httpx gives it: status, headers and a JSON body."""

    def __init__(self, status: int, body: Any, headers: dict[str, str] | None = None) -> None:
        self.status_code, self._body, self.headers = status, body, headers or {}
        self.text = str(body)

    def json(self) -> Any:
        return self._body


@pytest.fixture
def brand() -> Any:
    return dataclasses.replace(
        config.brands["ridhi"], shop_domain="ridhi.example", admin_token="shpat_test"
    )


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    slept: list[float] = []
    monkeypatch.setattr(shopify.time, "sleep", slept.append)
    return slept


def shopify_answering(monkeypatch: pytest.MonkeyPatch, *replies: Reply) -> list[dict[str, Any]]:
    """Shopify gives `replies` in turn (the last one again after that); the requests are kept."""
    sent: list[dict[str, Any]] = []
    queue = list(replies)

    def post(url: str, **kw: Any) -> Reply:
        sent.append(kw)
        return queue.pop(0) if len(queue) > 1 else queue[0]

    monkeypatch.setattr(shopify.httpx, "post", post)
    return sent


def test_an_answer_gives_its_data(
    brand: Any, monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    shopify_answering(monkeypatch, Reply(200, ANSWER))
    assert shopify._gql(brand, "{ shop { name } }") == ANSWER["data"]
    assert waits == []


def test_throttled_waits_2_4_6_8_seconds_then_gives_up(
    brand: Any, monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    sent = shopify_answering(monkeypatch, Reply(200, THROTTLED))
    with pytest.raises(RuntimeError, match="kept rate-limiting"):
        shopify._gql(brand, "{ shop { name } }")
    assert waits == [2, 4, 6, 8] and len(sent) == 4


def test_throttled_once_then_answered(
    brand: Any, monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    shopify_answering(monkeypatch, Reply(200, THROTTLED), Reply(200, ANSWER))
    assert shopify._gql(brand, "{ shop { name } }") == ANSWER["data"]
    assert waits == [2]


def test_429_waits_as_shopify_says_at_most_10_seconds(
    brand: Any, monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    shopify_answering(
        monkeypatch,
        Reply(429, {}, {"Retry-After": "3"}),
        Reply(429, {}, {"Retry-After": "600"}),
        Reply(200, ANSWER),
    )
    assert shopify._gql(brand, "{ shop { name } }") == ANSWER["data"]
    assert waits == [3.0, 10.0]


def test_429_without_a_header_waits_1_5_then_3_seconds(
    brand: Any, monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    shopify_answering(monkeypatch, Reply(429, {}), Reply(429, {}), Reply(200, ANSWER))
    shopify._gql(brand, "{ shop { name } }")
    assert waits == [1.5, 3.0]


def test_a_refused_token_fails_at_once(
    brand: Any, monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    shopify_answering(monkeypatch, Reply(403, {}))
    with pytest.raises(RuntimeError, match="Shopify 403"):
        shopify._gql(brand, "{ shop { name } }")
    assert waits == []


def test_other_errors_fail_at_once_with_shopifys_message(
    brand: Any, monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    shopify_answering(monkeypatch, Reply(200, {"errors": [{"message": "Field 'x' doesn't exist"}]}))
    with pytest.raises(RuntimeError, match="Field 'x' doesn't exist"):
        shopify._gql(brand, "{ x }")
    assert waits == []


# ------------------------------------------------------------------ added 8 Dec 2026
def test_every_wait_is_logged_with_the_brand(
    brand: Any,
    monkeypatch: pytest.MonkeyPatch,
    waits: list[float],
    caplog: pytest.LogCaptureFixture,
) -> None:
    shopify_answering(monkeypatch, Reply(200, THROTTLED), Reply(200, ANSWER))
    shopify._gql(brand, "{ shop { name } }")
    (line,) = [r.getMessage() for r in caplog.records]
    assert "Ridhi" in line and "throttled" in line and "2.0 s" in line


def test_giving_up_is_logged(
    brand: Any,
    monkeypatch: pytest.MonkeyPatch,
    waits: list[float],
    caplog: pytest.LogCaptureFixture,
) -> None:
    shopify_answering(monkeypatch, Reply(200, THROTTLED))
    with pytest.raises(RuntimeError):
        shopify._gql(brand, "{ shop { name } }")
    assert "gave up after 4 asks" in caplog.records[-1].getMessage()


def test_asking_once_never_waits_and_passes_on_shopifys_cost_figures(
    brand: Any, monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    cost = {"shopifyqlCost": {"currentlyAvailable": 12, "windowResetAt": "2026-12-08T10:25:00Z"}}
    sent = shopify_answering(monkeypatch, Reply(200, {**THROTTLED, "extensions": cost}))
    with pytest.raises(shopify.SlowDown) as e:
        shopify.ask_once(brand, "{ shop { name } }")
    assert e.value.extensions == cost and waits == [] and len(sent) == 1


def test_asking_once_gives_the_whole_answer(brand: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    body = {**ANSWER, "extensions": {"cost": {"actualQueryCost": 3}}}
    shopify_answering(monkeypatch, Reply(200, body))
    assert shopify.ask_once(brand, "{ shop { name } }") == body


def test_an_expired_short_lived_token_is_renewed_once(
    brand: Any, monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    renewed: list[bool] = []
    monkeypatch.setattr(
        shopify, "_access_token", lambda b, force=False: renewed.append(force) or "t"
    )
    sent = shopify_answering(monkeypatch, Reply(401, {}), Reply(200, ANSWER))
    short_lived = dataclasses.replace(brand, admin_token="", client_id="id", client_secret="sec")
    assert shopify.ask_once(short_lived, "{ shop { name } }") == ANSWER
    assert True in renewed and len(sent) == 2

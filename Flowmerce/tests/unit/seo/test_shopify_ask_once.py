"""ask_once: one Admin GraphQL request that never sleeps (CRO's report reads, 8 Dec 2026). No network: httpx.post is
replaced by a fake that answers in turn and records every call."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.integrations import shopify


class _Res:
    def __init__(self, status: int, data: Any = None, headers: dict[str, str] | None = None, text: str = "") -> None:
        self.status_code, self._d, self.headers, self.text = status, data, headers or {}, text

    def json(self) -> Any:
        return self._d


@pytest.fixture
def brand(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(shopify, "_tokens", {})
    monkeypatch.setattr(shopify.time, "sleep", lambda s: pytest.fail(f"ask_once must never sleep (asked {s} s)"))
    return dataclasses.replace(config.brands["cpc"], shop_domain="cpc.myshopify.com", admin_token="shpat_test")


def _answers(monkeypatch: pytest.MonkeyPatch, *responses: _Res) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    queue = list(responses)

    def post(url: str, **kw: Any) -> _Res:
        calls.append({"url": url, **kw})
        return queue.pop(0)

    monkeypatch.setattr(shopify.httpx, "post", post)
    return calls


COST = {"shopifyqlCost": {"currentlyAvailable": 120, "windowResetAt": "2026-12-08T10:25:00Z"}}


def test_the_whole_answer_comes_back_with_its_extensions(brand: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _answers(monkeypatch, _Res(200, {"data": {"ok": True}, "extensions": COST}))
    assert shopify.ask_once(brand, "{ q }", {"a": 1}) == {"data": {"ok": True}, "extensions": COST}
    assert len(calls) == 1 and calls[0]["json"] == {"query": "{ q }", "variables": {"a": 1}}


def test_a_429_is_a_slow_down_at_once_with_shopifys_wait(brand: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _answers(monkeypatch, _Res(429, headers={"Retry-After": "7"}))
    with pytest.raises(shopify.SlowDown) as e:
        shopify.ask_once(brand, "{ q }")
    assert e.value.retry_after == 7.0 and e.value.extensions == {} and len(calls) == 1


def test_a_429_without_a_readable_wait_says_none(brand: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    _answers(monkeypatch, _Res(429, headers={"Retry-After": "soon"}))
    with pytest.raises(shopify.SlowDown) as e:
        shopify.ask_once(brand, "{ q }")
    assert e.value.retry_after is None


def test_throttled_carries_the_report_allowance(brand: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    body = {"errors": [{"message": "Throttled", "extensions": {"code": "THROTTLED"}}], "extensions": COST}
    calls = _answers(monkeypatch, _Res(200, body))
    with pytest.raises(shopify.SlowDown) as e:
        shopify.ask_once(brand, "{ q }")
    assert e.value.extensions == COST and e.value.retry_after is None and len(calls) == 1


def test_other_errors_are_not_a_slow_down(brand: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    _answers(monkeypatch, _Res(200, {"errors": [{"message": "Field 'x' doesn't exist"}]}))
    with pytest.raises(RuntimeError, match="Field 'x'") as e:
        shopify.ask_once(brand, "{ q }")
    assert not isinstance(e.value, shopify.SlowDown)


def test_a_refused_token_is_explained(brand: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    _answers(monkeypatch, _Res(403))
    with pytest.raises(RuntimeError, match="403"):
        shopify.ask_once(brand, "{ q }")


def test_an_expired_short_lived_token_is_renewed_once(brand: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    creds = dataclasses.replace(brand, admin_token="", client_id="id", client_secret="sec")
    shopify._tokens[creds.id] = ("old", 1e12)
    renewed: list[bool] = []

    def token(b: Any, force: bool = False) -> str:
        renewed.append(force)
        return "new" if force else "old"

    monkeypatch.setattr(shopify, "_access_token", token)
    calls = _answers(monkeypatch, _Res(401), _Res(200, {"data": {"ok": 1}}))
    assert shopify.ask_once(creds, "{ q }")["data"] == {"ok": 1}
    assert renewed == [False, True]
    assert [c["headers"]["X-Shopify-Access-Token"] for c in calls] == ["old", "new"]


def test_a_static_token_is_never_renewed(brand: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _answers(monkeypatch, _Res(401))
    with pytest.raises(RuntimeError, match="401"):
        shopify.ask_once(brand, "{ q }")
    assert len(calls) == 1


def test_an_unset_store_is_explained_before_any_request(brand: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _answers(monkeypatch)
    with pytest.raises(shopify.HttpError):
        shopify.ask_once(dataclasses.replace(brand, admin_token="", client_id="", client_secret=""), "{ q }")
    assert calls == []

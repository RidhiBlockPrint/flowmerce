"""Reading reviews from Judge.me (owner, 22 Dec 2026). A stand-in; no network, no key."""

from __future__ import annotations

import logging
from typing import Any

import httpx
import pytest

from flowmerce.modules.seo.integrations import judgeme


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    monkeypatch.setenv("RIDHI_JUDGEME_TOKEN", "made-up")
    monkeypatch.setattr(judgeme.time, "sleep", lambda _s: None)
    return []


def answering(monkeypatch: pytest.MonkeyPatch, asked: list[Any], *answers: Any) -> None:
    left = list(answers)

    def get(url: str, params: dict[str, str], timeout: float) -> httpx.Response:
        asked.append((url, params, timeout))
        a = left.pop(0)
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, httpx.Response) else httpx.Response(a, json={})

    monkeypatch.setattr(judgeme.httpx, "get", get)


def test_one_page_is_asked_for_as_judgeme_wants_it(
    monkeypatch: pytest.MonkeyPatch, asked: list[Any]
) -> None:
    answering(monkeypatch, asked, httpx.Response(200, json={"reviews": [{"id": 1}, "odd"]}))
    assert judgeme.reviews("ridhi", "shop.myshopify.com", 4) == [{"id": 1}]
    url, params, timeout = asked[0]
    assert url == "https://api.judge.me/api/v1/reviews" and timeout == judgeme.TIMEOUT_SECONDS
    assert (params["shop_domain"], params["page"], params["per_page"]) == (
        "shop.myshopify.com",
        "4",
        "100",
    )


def test_a_busy_moment_is_tried_again_three_times(
    monkeypatch: pytest.MonkeyPatch, asked: list[Any]
) -> None:
    ok = httpx.Response(200, json={"reviews": []})
    answering(monkeypatch, asked, 429, httpx.ConnectError("no line"), ok)
    assert judgeme.reviews("ridhi", "s", 1) == []
    answering(monkeypatch, asked, 500, 503, 429, ok)
    with pytest.raises(judgeme.JudgeMeError, match="Try again"):
        judgeme.reviews("ridhi", "s", 1)
    assert len(asked) == 6


@pytest.mark.parametrize(("status", "said"), [(401, "refused the key"), (404, "error .404")])
def test_a_refusal_is_not_tried_again(
    monkeypatch: pytest.MonkeyPatch, asked: list[Any], status: int, said: str
) -> None:
    answering(monkeypatch, asked, status)
    with pytest.raises(judgeme.JudgeMeError, match=said):
        judgeme.reviews("ridhi", "s", 1)
    assert len(asked) == 1


def test_an_answer_without_reviews_is_said(
    monkeypatch: pytest.MonkeyPatch, asked: list[Any]
) -> None:
    answering(monkeypatch, asked, httpx.Response(200, text="<html>"))
    with pytest.raises(judgeme.JudgeMeError, match="no list of reviews"):
        judgeme.reviews("ridhi", "s", 1)


def test_the_key_is_in_no_message_and_no_log(
    monkeypatch: pytest.MonkeyPatch, asked: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    answering(monkeypatch, asked, *[httpx.ConnectError("https://judge.me?api_token=made-up")] * 3)
    with caplog.at_level(logging.INFO):
        with pytest.raises(judgeme.JudgeMeError) as said:
            judgeme.reviews("ridhi", "s", 1)
        logging.getLogger("httpx").info("GET https://api.judge.me/x?api_token=%s", "made-up")
        logging.getLogger("httpx").info("GET https://example.com")
    assert "made-up" not in str(said.value) + caplog.text
    assert "example.com" in caplog.text, "other requests are still logged"


def test_without_a_key_nothing_is_asked(monkeypatch: pytest.MonkeyPatch, asked: list[Any]) -> None:
    monkeypatch.setenv("CPC_JUDGEME_TOKEN", " ")
    answering(monkeypatch, asked)
    with pytest.raises(judgeme.JudgeMeError, match="CPC_JUDGEME_TOKEN"):
        judgeme.reviews("cpc", "s", 1)
    assert asked == [] and not judgeme.configured("cpc")

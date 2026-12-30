"""How Google Gemini is asked for words and how its answer is read (seo/integrations/gemini_text),
and the product photos sent with it (instagram/gemini_writer): a made-up connection, no network."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import pytest

from flowmerce.modules.instagram import gemini_writer
from flowmerce.modules.seo.integrations import gemini_text

JPG = b"\xff\xd8\xff" + b"0" * 20


@pytest.mark.parametrize(
    ("status", "body", "read"),
    [
        (200, JPG, True),
        (404, JPG, False),
        (200, b"<html>", False),
        (200, JPG + b"0" * 2_000_000, False),
    ],
)
def test_only_a_real_small_picture_is_sent(
    monkeypatch: pytest.MonkeyPatch, status: int, body: bytes, read: bool
) -> None:
    monkeypatch.setattr(httpx, "get", lambda url, **k: httpx.Response(status, content=body))
    assert (gemini_writer._photo("https://cdn.example/a.jpg") is not None) is read
    assert gemini_writer._photo("http://cdn.example/a.jpg") is None


# ------------------------------------------------------------------------------ Google's own answer
QUESTION = gemini_text.Question(
    "gemini-3.8-flash", "rules", [gemini_text.text("hi")], {"type": "object"}, 100
)
USED = {
    "total_input_tokens": 1_000_000,
    "total_output_tokens": 100_000,
    "total_thought_tokens": 100_000,
}


def told(words: str, status: str = "completed", usage: Any = USED) -> dict[str, Any]:
    output = {"type": "model_output", "content": [{"type": "text", "text": words}]}
    return {"status": status, "steps": [{"type": "thought"}, output], "usage": usage}


@pytest.fixture
def wire(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """The connection to Google: what was sent, and the answer to give."""
    seen: dict[str, Any] = {"status": 200, "answer": told('{"a": 1}'), "raise": None}

    @contextmanager
    def stream(method: str, url: str, **sent: Any) -> Iterator[httpx.Response]:
        seen.update(url=url, sent=sent)
        if seen["raise"]:
            raise seen["raise"]
        yield httpx.Response(seen["status"], content=json.dumps(seen["answer"]).encode())

    monkeypatch.setattr(gemini_text.config, "gemini_api_key", "k" * 20)
    monkeypatch.setattr(httpx, "stream", stream)
    yield seen


def test_the_form_comes_back_with_its_price_and_google_keeps_no_copy(wire: dict[str, Any]) -> None:
    form, usd = gemini_text.ask(QUESTION)
    assert form == {"a": 1} and usd == pytest.approx(1.50 + 0.2 * 7.50)
    body = wire["sent"]["json"]
    assert body["store"] is False and body["response_format"]["schema"] == {"type": "object"}


@pytest.mark.parametrize(
    ("change", "usd"),
    [
        ({"answer": told("{", "incomplete")}, 3.0),
        ({"answer": told("not a form")}, 3.0),
        ({"answer": told("[1]")}, 3.0),
        ({"answer": told("", "failed", None)}, None),
        ({"status": 429}, 0.0),
        ({"status": 500}, 0.0),
        ({"raise": httpx.ConnectError("no")}, 0.0),
        ({"raise": httpx.ReadTimeout("late")}, None),
    ],
)
def test_a_failure_says_what_it_may_have_cost(
    wire: dict[str, Any], change: dict[str, Any], usd: float | None
) -> None:
    wire.update(change)
    with pytest.raises(gemini_text.GeminiTextError) as failed:
        gemini_text.ask(QUESTION)
    assert failed.value.usd == (pytest.approx(usd) if usd is not None else None)

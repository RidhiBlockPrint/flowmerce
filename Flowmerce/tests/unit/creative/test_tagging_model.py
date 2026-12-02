"""Tagging runs on a small model (Claude Haiku 5.5 by default), without the refusal-fallback
parameter Haiku does not take; everything else keeps CLAUDE_MODEL. No network: a fake Anthropic
client records what would have been sent."""

from __future__ import annotations

import json
from typing import Any

import pytest

from flowmerce.modules.creative import tagging
from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.integrations import claude


class _Block:
    type = "text"

    def __init__(self, text: str) -> None:
        self.text = text


class _Message:
    def __init__(self, model: str) -> None:
        self.model = model
        self.stop_reason = "end_turn"
        self.content = [_Block(json.dumps({"ok": True}))]
        self.usage = None


class _Stream:
    def __init__(self, sent: list[dict[str, Any]], kwargs: dict[str, Any]) -> None:
        sent.append(kwargs)
        self.model = kwargs["model"]

    def __enter__(self) -> _Stream:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def get_final_message(self) -> _Message:
        return _Message(self.model)


class _Messages:
    def __init__(self, sent: list[dict[str, Any]]) -> None:
        self.sent = sent

    def stream(self, **kwargs: Any) -> _Stream:
        return _Stream(self.sent, kwargs)


class FakeAnthropic:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.messages = _Messages(self.sent)
        self.beta = type("Beta", (), {"messages": _Messages(self.sent)})()


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeAnthropic:
    client = FakeAnthropic()
    monkeypatch.setattr(claude, "_get_client", lambda: client)
    monkeypatch.setattr(type(config), "claude_fallbacks", True, raising=False)
    monkeypatch.setattr(config, "claude_fallbacks", True, raising=False)
    return client


def test_tagging_defaults_to_haiku() -> None:
    assert tagging.TAG_MODEL == "claude-haiku-5-5"


def test_haiku_calls_go_without_the_fallback_parameter(fake: FakeAnthropic) -> None:
    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}}
    data, model = claude._structured("sys", "hi", schema, "low", 4000, model="claude-haiku-5-5")
    assert data == {"ok": True} and model == "claude-haiku-5-5"
    sent = fake.sent[-1]
    assert sent["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in (sent.get("extra_body") or {}) and "betas" not in sent


def test_other_calls_keep_the_configured_model_and_fallbacks(fake: FakeAnthropic) -> None:
    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}}
    claude._structured("sys", "hi", schema, "medium", 4000)
    sent = fake.sent[-1]
    assert sent["model"] == config.claude_model
    assert sent["extra_body"].get("fallbacks") == "default"

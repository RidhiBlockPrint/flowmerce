"""How an ad's picture reaches Claude when tagging. No network: httpx.get is replaced."""

from __future__ import annotations

import base64
from typing import Any

import httpx
import pytest

from flowmerce.modules.creative import tagging

META = "https://scontent.xx.fbcdn.net/v/t.jpg?oe=1"


def answer(monkeypatch: pytest.MonkeyPatch, status: int, kind: str, body: bytes = b"jpg") -> None:
    def get(url: str, **_: Any) -> httpx.Response:
        return httpx.Response(status, content=body, headers={"content-type": kind})

    monkeypatch.setattr(httpx, "get", get)


def test_metas_picture_is_downloaded_and_sent_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    answer(monkeypatch, 200, "image/jpeg")
    block = tagging._image_block(META)
    assert block is not None and block["source"] == {
        "type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(b"jpg").decode(),
    }


def test_other_hosts_are_never_fetched(monkeypatch: pytest.MonkeyPatch) -> None:
    def get(url: str, **_: Any) -> httpx.Response:
        raise AssertionError(f"fetched {url}")

    monkeypatch.setattr(httpx, "get", get)
    for url in ("https://cdn.shopify.com/a.jpg", "https://evilfbcdn.net/a.jpg"):
        block = tagging._image_block(url)
        assert block is not None and block["source"] == {"type": "url", "url": url}
    assert tagging._image_block("http://scontent.xx.fbcdn.net/t.jpg") is None


def test_an_expired_or_odd_picture_is_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    answer(monkeypatch, 403, "text/plain")
    assert tagging._image_block(META) is None
    answer(monkeypatch, 200, "text/html")
    assert tagging._image_block(META) is None
    answer(monkeypatch, 200, "image/jpeg", b"x" * (tagging.MAX_IMAGE_BYTES + 1))
    assert tagging._image_block(META) is None

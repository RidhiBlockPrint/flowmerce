"""Instagram tests: each starts with the calmer post panel and the new look off.

The local .env is loaded into the environment, so an INSTAGRAM_STAGE_PANEL=on there would turn on
its two server rules (a new Story without Script, a note required on Send back) in every test, and
INSTAGRAM_NEW_LOOK=on would make the work lists read each post's steps; only the tests for those
set them.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _calmer_panel_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INSTAGRAM_STAGE_PANEL", raising=False)
    monkeypatch.delenv("INSTAGRAM_NEW_LOOK", raising=False)
    monkeypatch.delenv("INSTAGRAM_CONTENT_PAGE", raising=False)
    monkeypatch.delenv("INSTAGRAM_GIFT_ORDERS", raising=False)
    monkeypatch.delenv("INSTAGRAM_GIFT_AMAZON", raising=False)
    monkeypatch.delenv("INSTAGRAM_GIFT_SEND", raising=False)
    monkeypatch.delenv("INSTAGRAM_GIFT_RESULTS", raising=False)
    monkeypatch.delenv("GIFT_ADDRESS_KEY", raising=False)
    monkeypatch.delenv("INSTAGRAM_CONTENT_ENGINE", raising=False)
    monkeypatch.delenv("INSTAGRAM_EDIT_BRIEF", raising=False)
    monkeypatch.delenv("INSTAGRAM_GEMINI_SCRIPT", raising=False)
    monkeypatch.delenv("INSTAGRAM_GUIDES_DIR", raising=False)
    monkeypatch.delenv("INSTAGRAM_DAY_PLAN", raising=False)
    monkeypatch.delenv("INSTAGRAM_WORK_PAGE", raising=False)

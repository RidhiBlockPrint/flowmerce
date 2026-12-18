"""Instagram tests: each starts with the calmer post panel off.

The local .env is loaded into the environment, so an INSTAGRAM_STAGE_PANEL=on there would turn on
its two server rules (a new Story without Script, a note required on Send back) in every test; only
the tests for those rules set it.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _calmer_panel_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INSTAGRAM_STAGE_PANEL", raising=False)

"""Fixtures shared by the Ads tests: the in-memory fake of schema `ads`, the app, and an empty
answer cache before each test (all defined in test_sync_service.py)."""

import pytest
from tests.unit.ads.test_sync_service import _nothing_kept, app, fake  # noqa: F401


@pytest.fixture(autouse=True)
def _light_creatives_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """The light creative read stays off unless a test switches it on, whatever this computer's
    .env says (ADS_LIGHT_CREATIVES is on locally)."""
    monkeypatch.delenv("ADS_LIGHT_CREATIVES", raising=False)

"""Creative tests: each starts without kept Ads answers, and in the accounts' own currencies.

service._rows keeps the ad rows in ads.data's answer memory (5 minutes), so one test's fake rows
must not be served to the next test asking for the same brand and dates. The local .env is loaded
into the environment, so a CREATIVE_IN_DOLLARS=on there is cleared; only the dollar tests set it.
The same goes for CREATIVE_TAG_DETAILS (test_creative_groups.py) and the switches after it.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from flowmerce.modules.ads import data as ads_data


@pytest.fixture(autouse=True)
def _switches_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CREATIVE_IN_DOLLARS", raising=False)
    monkeypatch.delenv("CREATIVE_TAG_DETAILS", raising=False)
    for name in ("VIDEO_DETAILS", "FOOTAGE", "REVIEWS", "FADED", "FIX_ADS", "FRESH_IDEAS"):
        monkeypatch.delenv(f"CREATIVE_{name}", raising=False)


@pytest.fixture(autouse=True)
def _no_kept_ads_answers() -> Iterator[None]:
    ads_data._changed()
    yield
    ads_data._changed()

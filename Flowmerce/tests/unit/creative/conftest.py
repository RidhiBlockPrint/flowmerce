"""Creative tests: each starts without kept Ads answers.

service._rows keeps the ad rows in ads.data's answer memory (5 minutes), so one test's fake rows
must not be served to the next test asking for the same brand and dates.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from flowmerce.modules.ads import data as ads_data


@pytest.fixture(autouse=True)
def _no_kept_ads_answers() -> Iterator[None]:
    ads_data._changed()
    yield
    ads_data._changed()

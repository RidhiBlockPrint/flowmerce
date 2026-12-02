"""Reading the Ads teammate's tables: every row past Supabase's 1,000-row cap, the Meta account's
currency, and a name for ads the ad list no longer has. No network: a fake Supabase that caps each
request at 1,000 rows the way the real one does."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from flowmerce.modules.creative import service
from flowmerce.modules.shipping.supabase import Page

CAP = 1000


class CappedAds:
    """ads.accounts / ads.ads / ads.daily, returning at most 1,000 rows per request."""

    def __init__(
        self, accounts: list[dict[str, Any]], ads: list[dict[str, Any]], daily: list[dict[str, Any]]
    ) -> None:
        self.tables = {"accounts": accounts, "ads": ads, "daily": daily}
        self.requests = 0

    def select(
        self,
        table: str,
        params: Any = None,
        *,
        offset: int = 0,
        limit: int = 1000,
        count: bool = False,
    ) -> Page:
        self.requests += 1
        rows = self.tables[table]
        return Page(rows=[dict(r) for r in rows[offset : offset + min(limit, CAP)]], total=None)


def test_select_all_reads_past_the_1000_row_cap() -> None:
    fake = CappedAds([], [], [{"ad_id": str(i)} for i in range(2500)])
    rows = service.select_all(fake, "daily", [("select", "ad_id")], "ad_id.asc")
    assert len(rows) == 2500 and fake.requests == 3
    assert [r["ad_id"] for r in rows] == [str(i) for i in range(2500)]  # no overlap, no gap


def _live_rows(monkeypatch: pytest.MonkeyPatch, fake: CappedAds) -> Any:
    monkeypatch.setenv("CREATIVE_DEMO", "false")
    monkeypatch.delenv("DEMO_MODE", raising=False)
    from flowmerce.modules.ads import config as ads_config
    from flowmerce.modules.shipping import supabase

    monkeypatch.setattr(supabase, "SupabaseClient", CappedAds)  # the isinstance check in _rows
    monkeypatch.setattr(ads_config, "ads_client", lambda: fake)
    return service._rows("ridhi", date(2026, 11, 1), date(2026, 11, 30))


def test_rupees_stay_rupees_when_the_google_account_comes_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    accounts = [
        {"key": "google:ridhi", "platform": "google", "currency": "USD"},
        {"key": "meta:ridhi", "platform": "meta", "currency": "INR"},
    ]
    ads = [{"id": "a1", "account_key": "meta:ridhi", "name": "Quilt video", "format": "video"}]
    daily = [
        {"ad_id": "a1", "account_key": "meta:ridhi", "day": f"2026-11-{d:02d}", "spend": 10}
        for d in range(1, 31)
    ]
    rows, source, currency = _live_rows(monkeypatch, CappedAds(accounts, ads, daily))
    assert source == "live" and currency == "INR" and len(rows) == 30


def test_all_daily_rows_are_used_and_ads_no_longer_listed_are_left_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    accounts = [{"key": "meta:ridhi", "platform": "meta", "currency": "INR"}]
    ads = [
        {"id": f"a{i}", "account_key": "meta:ridhi", "name": f"Ad {i}", "format": "image"}
        for i in range(40)
    ]
    daily = [
        {"ad_id": f"a{i}", "account_key": "meta:ridhi", "day": f"2026-11-{d:02d}", "spend": 1}
        for i in range(40)
        for d in range(1, 31)
    ]  # 1,200 rows: past the cap
    daily += [{"ad_id": "gone", "account_key": "meta:ridhi", "day": "2026-11-05", "spend": 50}]
    rows, _source, _currency = _live_rows(monkeypatch, CappedAds(accounts, ads, daily))
    assert len(rows) == 1200  # every row of the 40 current ads, past the 1,000-row cap
    assert all(r["ad_id"] != "gone" for r in rows)  # archived / deleted in Meta: not shown

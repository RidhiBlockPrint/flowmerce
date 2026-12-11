"""scripts/ads_check_access.py: the read-only check of the Meta and Google Ads credentials.

No network: Meta and Google are httpx.MockTransport fakes, and every Ads value in .env is cleared.
"""

from __future__ import annotations

import importlib.util
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "ads_check_access.py"
spec = importlib.util.spec_from_file_location("ads_check_access", SCRIPT)
assert spec and spec.loader
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

ADS_ENV = (
    "RIDHI_META_AD_ACCOUNT_ID",
    "RIDHI_META_ACCESS_TOKEN",
    "CPC_META_AD_ACCOUNT_ID",
    "CPC_META_ACCESS_TOKEN",
    "GOOGLE_ADS_CLIENT_ID",
    "GOOGLE_ADS_CLIENT_SECRET",
    "GOOGLE_ADS_REFRESH_TOKEN",
    "GOOGLE_ADS_DEVELOPER_TOKEN",
    "GOOGLE_ADS_LOGIN_CUSTOMER_ID",
    "RIDHI_GOOGLE_ADS_CUSTOMER_ID",
    "CPC_GOOGLE_ADS_CUSTOMER_ID",
)
META_TOKEN = "EAAmadeUpTokenForTests"  # noqa: S105 - made up
# 8 Dec 2026, 02:00 UTC: still 7 Dec in New York (Ridhi) and in Phoenix (CPC).
EARLY_UTC = datetime(2026, 12, 8, 2, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def no_ads_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ADS_ENV:
        monkeypatch.delenv(key, raising=False)


def with_ridhi_meta(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RIDHI_META_AD_ACCOUNT_ID", "123")
    monkeypatch.setenv("RIDHI_META_ACCESS_TOKEN", META_TOKEN)


def with_ridhi_google(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_ADS_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_ADS_CLIENT_SECRET", "csecret")
    monkeypatch.setenv("GOOGLE_ADS_REFRESH_TOKEN", "refresh-secret")
    monkeypatch.setenv("RIDHI_GOOGLE_ADS_CUSTOMER_ID", "123-456-7890")


def meta_answers(request: httpx.Request) -> httpx.Response:
    """Meta as it answers a working token: the account, the token's end date, two ad-days."""
    path = request.url.path
    if path.endswith("/debug_token"):
        return httpx.Response(200, json={"data": {"is_valid": True, "expires_at": 1_800_000_000}})
    if path.endswith("/insights"):
        rows = [{"ad_id": "1", "date_start": "2026-12-06", "spend": "10.50", "impressions": "100"},
                {"ad_id": "2", "date_start": "2026-12-07", "spend": "4.25", "impressions": "40"}]
        return httpx.Response(200, json={"data": rows})
    return httpx.Response(200, json={"name": "Ridhi Block Print", "currency": "USD",
                                     "timezone_name": "America/New_York", "account_status": 1})


def meta_refuses(request: httpx.Request) -> httpx.Response:
    return httpx.Response(400, json={"error": {"code": 190, "message": f"bad token {META_TOKEN}"}})


def google_answers(request: httpx.Request) -> httpx.Response:
    """Google as it answers a working login: the account and one campaign-day."""
    if request.url.host == "oauth2.googleapis.com":
        return httpx.Response(200, json={"access_token": "access-1", "expires_in": 3600})
    query = request.read().decode()
    if "FROM customer" in query:
        customer = {
            "descriptiveName": "Ridhi",
            "currencyCode": "USD",
            "timeZone": "America/New_York",
        }
        return httpx.Response(200, json={"results": [{"customer": customer}]})
    if "FROM campaign WHERE" in query and "conversion_action" not in query:
        row = {"campaign": {"id": "1", "name": "PMax"}, "segments": {"date": "2026-12-07"},
               "metrics": {"costMicros": "9500000", "impressions": "300", "clicks": "5"}}
        return httpx.Response(200, json={"results": [row]})
    return httpx.Response(200, json={"results": []})


def run(transport: Any, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    code = check.main([], now=EARLY_UTC, transport=httpx.MockTransport(transport))
    return code, capsys.readouterr().out


# ---------------------------------------------------------------- the days read
def test_days_end_yesterday_in_the_store_time_zone_not_in_utc() -> None:
    assert check.complete_days("ridhi", 7, EARLY_UTC) == (date(2026, 11, 30), date(2026, 12, 6))
    assert check.complete_days("cpc", 1, EARLY_UTC) == (date(2026, 12, 6), date(2026, 12, 6))


def test_days_cross_the_month_end() -> None:
    first_of_month = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
    span = check.complete_days("ridhi", 2, first_of_month)
    assert span == (date(2026, 11, 29), date(2026, 11, 30))


# ---------------------------------------------------------------- whole runs
def test_nothing_configured_says_so_and_exits_1(capsys: pytest.CaptureFixture[str]) -> None:
    code, out = run(meta_answers, capsys)
    assert code == 1
    assert "missing in .env: RIDHI_META_AD_ACCOUNT_ID, RIDHI_META_ACCESS_TOKEN" in out
    assert "CPC_GOOGLE_ADS_CUSTOMER_ID" in out


def test_only_the_empty_values_are_named(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RIDHI_META_AD_ACCOUNT_ID", "123")
    assert check.missing_meta("ridhi") == ["RIDHI_META_ACCESS_TOKEN"]
    with_ridhi_google(monkeypatch)
    assert check.missing_google("ridhi") == []
    monkeypatch.delenv("GOOGLE_ADS_REFRESH_TOKEN")
    assert check.missing_google("ridhi") == ["GOOGLE_ADS_REFRESH_TOKEN"]


def test_a_customer_id_with_the_wrong_number_of_digits_is_named(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with_ridhi_google(monkeypatch)
    monkeypatch.setenv("RIDHI_GOOGLE_ADS_CUSTOMER_ID", "123-456-789")
    code, out = run(google_answers, capsys)
    assert "RIDHI_GOOGLE_ADS_CUSTOMER_ID (has 9 digits, needs 10)" in out
    assert code == 1


def test_working_meta_shows_the_account_and_adds_up_the_days(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with_ridhi_meta(monkeypatch)
    code, out = run(meta_answers, capsys)
    assert code == 0
    assert "account: Ridhi Block Print  USD  America/New_York" in out
    assert "token: valid until 2027-01-15" in out
    assert "2026-11-30 to 2026-12-06: spend 14.75 USD, 140 impressions, 2 ad-day row(s)" in out


def test_a_refused_meta_token_exits_2_without_showing_the_token(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with_ridhi_meta(monkeypatch)
    code, out = run(meta_refuses, capsys)
    assert code == 2
    assert "FAILED (token_expired)" in out
    assert META_TOKEN not in out


def test_a_meta_token_reported_not_valid_exits_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def token_not_valid(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/debug_token"):
            return httpx.Response(200, json={"data": {"is_valid": False}})
        return meta_answers(request)

    with_ridhi_meta(monkeypatch)
    code, out = run(token_not_valid, capsys)
    assert "token: NOT VALID" in out
    assert code == 2


def test_a_refused_google_login_exits_2_without_showing_secrets(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def login_refused(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "invalid_grant"})

    with_ridhi_google(monkeypatch)
    code, out = run(login_refused, capsys)
    assert "FAILED (" in out
    assert "refresh-secret" not in out
    assert code == 2


def test_working_google_shows_the_account_and_the_spend(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with_ridhi_google(monkeypatch)
    code, out = run(google_answers, capsys)
    assert code == 0
    assert "account: Ridhi  USD  America/New_York" in out
    assert "spend 9.50 USD, 300 impressions, 1 campaign-day row(s)" in out
    assert "refresh-secret" not in out

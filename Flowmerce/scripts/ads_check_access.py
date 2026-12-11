"""Read-only check of the Meta Ads and Google Ads credentials, brand by brand.

Run it after filling or changing the Ads values in .env. It proves that each brand's credentials
work and that its ad account can be read, and nothing else: it only reads, writes nothing to either
platform and nothing to the database.

What it prints, per brand and platform: which .env values are missing, the ad account's name,
currency and time zone, when a Meta token stops working, and the spend and impressions of the last
complete days in the store's own time zone. It never prints a token, a secret, a URL or a
customer's personal data.

Usage:  .venv\\Scripts\\python.exe scripts\\ads_check_access.py
        .venv\\Scripts\\python.exe scripts\\ads_check_access.py --days 30

Exit codes: 0 = every configured platform answered, 1 = nothing is configured yet,
            2 = something is configured but a platform refused.

Errors: a refusal or a network failure is printed for that brand and platform (the clients'
messages hold no secrets) and the check goes on with the rest; the exit code says whether any
failed. Repaired 7 Dec 2026: the Ads module it was written for (Nov 2026) was replaced, so it
imported code that no longer exists.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from flowmerce.modules.ads.config import (  # noqa: E402
    BRANDS,
    STORE_TIMEZONE,
    google_account,
    meta_account,
)
from flowmerce.modules.ads.google_ads import GoogleAdsClient, GoogleAdsError  # noqa: E402
from flowmerce.modules.ads.meta import MetaClient, MetaError  # noqa: E402

DEFAULT_DAYS = 7
MAX_DAYS = 90
GOOGLE_LOGIN = ("GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN")
GOOGLE_CUSTOMER_DIGITS = 10

Span = tuple[date, date]


def main(argv: list[str] | None = None, now: datetime | None = None,
         transport: httpx.BaseTransport | None = None) -> int:
    """Check every brand's Meta and Google access; `now` and `transport` are for tests."""
    parser = argparse.ArgumentParser(description="Read-only check of the Meta and Google Ads credentials")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS,
                        help=f"how many complete days to read (default {DEFAULT_DAYS})")
    days = max(1, min(MAX_DAYS, parser.parse_args(argv).days))
    moment = now or datetime.now(UTC)

    print("Flowmerce - Ads credential check (read-only; nothing is changed or stored)")
    configured = any(meta_account(b) or google_account(b) for b in BRANDS)
    ok = True
    for brand in BRANDS:
        span = complete_days(brand, days, moment)
        ok = check_meta(brand, span, transport) and ok
        ok = check_google(brand, span, transport) and ok

    print()
    if not configured:
        print("Nothing is configured yet. Fill the Meta and Google values into .env and run this again.")
        return 1
    if not ok:
        print("At least one platform refused. The message above says what to fix.")
        return 2
    print("Every configured platform answered. The credentials work for reading.")
    return 0


def complete_days(brand: str, days: int, now: datetime) -> Span:
    """The last `days` complete days in the brand's store time zone, ending yesterday there.

    Meta and Google count each day in the ad account's own time zone (printed next to the totals), so
    an account set west of its store can still be inside "yesterday" just after the store's midnight.
    """
    yesterday = now.astimezone(ZoneInfo(STORE_TIMEZONE[brand])).date() - timedelta(days=1)
    return yesterday - timedelta(days=days - 1), yesterday


def check_meta(brand: str, span: Span, transport: httpx.BaseTransport | None = None) -> bool:
    """Read one brand's Meta ad account. False only when it is configured but refused."""
    print(f"\n--- {brand} - Meta Ads")
    account = meta_account(brand)
    if account is None:
        print(f"    not configured; missing in .env: {', '.join(missing_meta(brand))}")
        return True
    with MetaClient(account, transport=transport) as client:
        try:
            info = client.account_info()
            token = client.token_info()
            rows = client.daily(*span)
        except MetaError as exc:
            print(f"    FAILED ({exc.state}): {exc.message}")
            return False
    print(f"    account: {info.get('name', '')}  {info.get('currency', '')}  {info.get('timezone_name', '')}  "
          f"status={info.get('account_status', '?')}")
    print(f"    token: {_token_text(token.valid, token.expires_at)}")
    _print_totals(span, rows, str(info.get("currency") or ""), "ad-day")
    return token.valid


def check_google(brand: str, span: Span, transport: httpx.BaseTransport | None = None) -> bool:
    """Read one brand's Google Ads account. False only when it is configured but refused."""
    print(f"\n--- {brand} - Google Ads")
    account = google_account(brand)
    if account is None:
        print(f"    not configured; missing in .env: {', '.join(missing_google(brand))}")
        return True
    client = GoogleAdsClient(account, transport=transport)
    try:
        info = client.account_info()
        rows = client.daily("campaign", *span)
    except GoogleAdsError as exc:
        print(f"    FAILED ({exc.state}): {exc.message}")
        return False
    finally:
        client.close()
    print(f"    account: {info['name']}  {info['currency']}  {info['timezone']}")
    _print_totals(span, rows, info["currency"], "campaign-day")
    return True


def missing_meta(brand: str) -> list[str]:
    """The brand's Meta values that are empty in .env."""
    prefix = brand.upper()
    return [name for name in (f"{prefix}_META_AD_ACCOUNT_ID", f"{prefix}_META_ACCESS_TOKEN") if not _env(name)]


def missing_google(brand: str) -> list[str]:
    """The Google values that are empty in .env, and a customer ID that is not ten digits."""
    missing = [name for name in GOOGLE_LOGIN if not _env(name)]
    customer_key = f"{brand.upper()}_GOOGLE_ADS_CUSTOMER_ID"
    digits = sum(ch.isdigit() for ch in _env(customer_key))
    if not digits:
        missing.append(customer_key)
    elif digits != GOOGLE_CUSTOMER_DIGITS:
        missing.append(f"{customer_key} (has {digits} digits, needs {GOOGLE_CUSTOMER_DIGITS})")
    return missing


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _token_text(valid: bool, expires_at: datetime | None) -> str:
    """How long a Meta token keeps working, in words."""
    if not valid:
        return "NOT VALID: make a new one in Meta Business Settings"
    return f"valid until {expires_at:%Y-%m-%d}" if expires_at else "valid; Meta gave no end date"


def _print_totals(span: Span, rows: list[dict[str, Any]], currency: str, unit: str) -> None:
    """Spend and impressions over the days read."""
    spend = sum(float(r.get("spend") or 0) for r in rows)
    impressions = sum(int(r.get("impressions") or 0) for r in rows)
    print(f"    {span[0]} to {span[1]}: spend {spend:,.2f} {currency}, {impressions:,} impressions, "
          f"{len(rows)} {unit} row(s)")


if __name__ == "__main__":
    raise SystemExit(main())

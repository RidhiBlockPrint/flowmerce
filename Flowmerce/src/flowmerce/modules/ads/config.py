"""Ads settings: which ad account belongs to which brand, the API version, the sync timing and the
Supabase client.

The account IDs and tokens come from the server's environment (.env): RIDHI_META_AD_ACCOUNT_ID,
RIDHI_META_ACCESS_TOKEN, CPC_META_AD_ACCOUNT_ID, CPC_META_ACCESS_TOKEN for Meta;
GOOGLE_ADS_CLIENT_ID, GOOGLE_ADS_CLIENT_SECRET, GOOGLE_ADS_REFRESH_TOKEN (one Google login for
both brands), optional GOOGLE_ADS_DEVELOPER_TOKEN and GOOGLE_ADS_LOGIN_CUSTOMER_ID (a manager
account), and RIDHI_GOOGLE_ADS_CUSTOMER_ID / CPC_GOOGLE_ADS_CUSTOMER_ID for Google. They are
never stored in Supabase, never sent to the browser and never logged.

New database (SHIPPING_SCHEMA=flowmerce, 2026-11-27): Ads reads and writes the `flowmerce` tables
(ads_account, ads_campaign, ads_group, ads_ad, ads_creative, ads_daily, ads_google_item_daily,
fx_rate, setting, ads_action_*) through the functions in new-database-sql/ads_functions.sql; see
data.py. Any other SHIPPING_SCHEMA keeps the old `ads` schema, so the same code runs on the live app
until it moves.
"""

from __future__ import annotations

import dataclasses
import os
from dataclasses import dataclass

import httpx

from ..shipping.config import shipping_config
from ..shipping.supabase import SupabaseClient

BRANDS: tuple[str, ...] = ("ridhi", "cpc")
# The Shopify store behind each brand (ops.stores id) and the time zone Shopify reports for it.
# ops.stores.timezone is not kept up to date (both stores say America/Los_Angeles there), so the
# zone Shopify reports is used here.
BRAND_STORE: dict[str, str] = {"ridhi": "RBP", "cpc": "CPC"}
STORE_TIMEZONE: dict[str, str] = {"ridhi": "America/New_York", "cpc": "America/Phoenix"}

OLD_SCHEMA = "ads"
NEW_DB_SCHEMA = "flowmerce"  # SHIPPING_SCHEMA of the new database: Ads uses its tables too


def ads_schema() -> str:
    """The schema Ads' client targets: `flowmerce` on the new database, else the old `ads`."""
    return NEW_DB_SCHEMA if shipping_config().schema == NEW_DB_SCHEMA else OLD_SCHEMA


def is_new_db(c: SupabaseClient) -> bool:
    """Whether this client talks to the new database's `flowmerce` schema."""
    return getattr(getattr(c, "cfg", None), "schema", None) == NEW_DB_SCHEMA


# Meta refuses calls without a version ("deprecated version of the Ads API"), so it is pinned.
# Checked 2026-11-24.
META_API_VERSION = "v27.0"
META_BASE_URL = "https://graph.facebook.com"
# Google Ads API, read with plain REST (googleAds:search). Each version is withdrawn about a year
# after release, so it is pinned and checked. v26 answered on 2026-11-27.
GOOGLE_ADS_API_VERSION = "v26"
GOOGLE_ADS_BASE_URL = "https://googleads.googleapis.com"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - an address, not a secret

# Days loaded on the first sync, and re-read by the nightly full sync (Meta keeps revising recent
# days as late purchases are attributed). Every other run re-reads the last few days only.
FIRST_LOAD_DAYS = 90
FULL_RELOAD_DAYS = 28
QUICK_RELOAD_DAYS = 3
FULL_EVERY_HOURS = 20


@dataclass(frozen=True)
class MetaAccount:
    """One brand's Meta ad account as set in .env."""

    brand: str
    account_id: str  # always with the act_ prefix
    token: str

    @property
    def key(self) -> str:
        """The account's key in schema `ads` ('meta:ridhi')."""
        return f"meta:{self.brand}"


def meta_account(brand: str) -> MetaAccount | None:
    """The brand's Meta account, or None when its ID or token is not set."""
    prefix = brand.upper()
    raw = (os.environ.get(f"{prefix}_META_AD_ACCOUNT_ID") or "").strip()
    token = (os.environ.get(f"{prefix}_META_ACCESS_TOKEN") or "").strip()
    if not raw or not token:
        return None
    return MetaAccount(brand, raw if raw.startswith("act_") else f"act_{raw}", token)


@dataclass(frozen=True)
class GoogleAccount:
    """One brand's Google Ads account as set in .env, with the shared Google login."""

    brand: str
    customer_id: str  # ten digits, no dashes
    client_id: str
    client_secret: str
    refresh_token: str
    developer_token: str  # may be empty: Google answered this login without one (2026-11-27)
    login_customer_id: str  # a manager account to read through, or empty

    @property
    def key(self) -> str:
        """The account's key in schema `ads` ('google:ridhi')."""
        return f"google:{self.brand}"


def _digits(v: str | None) -> str:
    return "".join(ch for ch in (v or "") if ch.isdigit())


def google_account(brand: str) -> GoogleAccount | None:
    """The brand's Google Ads account, or None when its customer ID or the Google login is not
    set."""
    env = {
        n: (os.environ.get(n) or "").strip()
        for n in (
            "GOOGLE_ADS_CLIENT_ID",
            "GOOGLE_ADS_CLIENT_SECRET",
            "GOOGLE_ADS_REFRESH_TOKEN",
            "GOOGLE_ADS_DEVELOPER_TOKEN",
            "GOOGLE_ADS_LOGIN_CUSTOMER_ID",
        )
    }
    customer = _digits(os.environ.get(f"{brand.upper()}_GOOGLE_ADS_CUSTOMER_ID"))
    if len(customer) != 10 or not all(
        env[n]
        for n in ("GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN")
    ):
        return None
    return GoogleAccount(
        brand,
        customer,
        env["GOOGLE_ADS_CLIENT_ID"],
        env["GOOGLE_ADS_CLIENT_SECRET"],
        env["GOOGLE_ADS_REFRESH_TOKEN"],
        env["GOOGLE_ADS_DEVELOPER_TOKEN"],
        _digits(env["GOOGLE_ADS_LOGIN_CUSTOMER_ID"]),
    )


def google_configured(brand: str) -> bool:
    """Whether the brand's Google Ads account and the Google login are set."""
    return google_account(brand) is not None


def check_brand(brand: str) -> str:
    """The brand id, or ValueError: Ads shows one brand at a time and never adds two brands
    together."""
    if brand not in BRANDS:
        raise ValueError("brand must be 'ridhi' or 'cpc'. Ads shows one brand at a time.")
    return brand


def _int_env(key: str, default: int, low: int, high: int) -> int:
    try:
        value = int((os.environ.get(key) or "").strip() or default)
    except ValueError:
        return default
    return max(low, min(high, value))


@dataclass(frozen=True)
class AdsConfig:
    """Tunable settings (all optional in .env)."""

    sync_minutes: int  # how often the ad accounts are read; 0 turns the background job off
    timeout: float  # seconds for one Meta request
    first_load_days: int = 90  # how many days an account's first copy reads (ADS_FIRST_LOAD_DAYS)


def ads_config() -> AdsConfig:
    """Read the Ads settings from the environment."""
    return AdsConfig(
        sync_minutes=_int_env("ADS_SYNC_MINUTES", 60, 0, 1440),
        timeout=90.0,
        first_load_days=_int_env("ADS_FIRST_LOAD_DAYS", FIRST_LOAD_DAYS, FULL_RELOAD_DAYS, 730),
    )


def sheet_test_rule_on() -> bool:
    """Judge test ads by the media buyer's sheet (owner, 9 Dec 2026): after the test spend, ROAS
    2.2+ wins, 1.8-2.2 gets 2 more days, under 1.8 is turned off. Off until ADS_SHEET_TEST_RULE=on,
    switched on locally first, then on Render. To undo, remove the setting: every verdict is then
    the Daily sheet's $110 / $220 rule again."""
    return _is_on("ADS_SHEET_TEST_RULE")


def light_creatives_on() -> bool:
    """On an hourly round, read an ad's creative from Meta only when it is new or changed; the full
    round still reads them all (owner, 9 Dec 2026: reading all ~1,900 creatives every hour kept
    Meta's request limit full). Off until ADS_LIGHT_CREATIVES=on, switched on locally first, then
    on Render. To undo, remove the setting: every ad's creative is then read every round again."""
    return _is_on("ADS_LIGHT_CREATIVES")


def claims_guard_on() -> bool:
    """The offer and claims guard (owner, 17 Dec 2026; docs/plans/ads-claims-guard.md): the claims
    list on Ads > Rules, unconfirmed claims in live ads on Today and Checks, and no approving brief
    words or Creative agent ideas that make one. Off until ADS_CLAIMS_GUARD=on, switched on locally
    first, then on the Droplet. Needs new-database-sql/ads_claims.sql run. To undo, remove the
    setting: the briefs' warnings then judge every claim as not confirmed, as before."""
    return _is_on("ADS_CLAIMS_GUARD")


def ad_rules_on() -> bool:
    """Rules for specific ads (owner, 17 Dec 2026; docs/plans/ads-ad-rules.md): a card on Ads >
    Rules for rules on one ad, an ad set, a campaign or a product line, with their own numbers
    (used by the verdicts, the ABO to CBO move and the CBO budget calls) and their own conditions
    (cards on Today and Checks). Off until ADS_AD_RULES=on; needs new-database-sql/ads_ad_rules.sql
    run. To undo, remove the setting: every ad is judged by the brand rules again, the stored rules
    are kept."""
    return _is_on("ADS_AD_RULES")


def check_fix_on() -> bool:
    """"Mark fixed" and "Read again now" on Ads > Checks (owner, 17 Dec 2026;
    docs/plans/ads-check-fixed.md). Off until ADS_CHECK_FIX=on, switched on locally first, then on
    the Droplet. No SQL: the marks are Ads > Today's. To undo, remove the setting: Checks then
    shows every problem found again, whatever its mark, and the buttons go."""
    return _is_on("ADS_CHECK_FIX")


def google_assets_on() -> bool:
    """Read the headlines, descriptions, pictures and videos of the Google ads once a day (owner,
    31 Dec 2026; google_assets.py, docs/plans/creative-next-ads.md, part 5). Off until
    ADS_GOOGLE_ASSETS=on; needs new-database-sql/ads_google_assets.sql run. The page that shows
    them has its own switch, CREATIVE_GOOGLE. To undo, remove the setting: nothing more is read,
    the last read stays."""
    return _is_on("ADS_GOOGLE_ASSETS")


def _is_on(name: str) -> bool:
    return (os.environ.get(name) or "").strip().lower() in ("on", "1", "true", "yes")


_client: SupabaseClient | None = None


def ads_client() -> SupabaseClient:
    """One shared Supabase client for schema `ads` (`flowmerce` on the new database; Shipping's
    client class and keys, like CRO)."""
    global _client
    if _client is None:
        transport = httpx.HTTPTransport(
            limits=httpx.Limits(max_connections=10, keepalive_expiry=55.0)
        )
        _client = SupabaseClient(
            dataclasses.replace(shipping_config(), schema=ads_schema()), transport
        )
    return _client


def set_ads_client(client: SupabaseClient | None) -> None:
    """Tests swap in a client with a fake transport."""
    global _client
    if _client is not None and _client is not client:
        _client.close()
    _client = client

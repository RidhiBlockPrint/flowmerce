"""CRO settings and the store/brand mapping.

Supabase uses the same URL and service-role key as Shipping (server only); CRO's tables are in
schema `cro`. Shopify uses each brand's existing app keys (RIDHI_SHOPIFY_* / CPC_SHOPIFY_*): one app
per store for every module.

New database (SHIPPING_SCHEMA=flowmerce, 2026-11-27): CRO reads and writes the `flowmerce` tables
instead (shop_order, order_line, sync_job, setting, cro_*); see data.py. Any other SHIPPING_SCHEMA
keeps the old `cro` schema, so the same code runs on the live app until it moves.
"""

from __future__ import annotations

import dataclasses
import os
from dataclasses import dataclass

import httpx

from ..shipping.config import shipping_config
from ..shipping.supabase import SupabaseClient

# ops.stores id -> SEO brand id (whose Shopify keys are used). Same mapping as Shipping. In the new
# database these are flowmerce.store.code values (the store's row id there is a uuid).
STORE_BRAND: dict[str, str] = {"RBP": "ridhi", "CPC": "cpc"}
BRAND_STORE: dict[str, str] = {b: s for s, b in STORE_BRAND.items()}

OLD_SCHEMA = "cro"
NEW_DB_SCHEMA = "flowmerce"  # SHIPPING_SCHEMA of the new database: CRO uses its tables too


def cro_schema() -> str:
    """The schema CRO's client targets: `flowmerce` on the new database, else the old `cro`."""
    return NEW_DB_SCHEMA if shipping_config().schema == NEW_DB_SCHEMA else OLD_SCHEMA


def is_new_db(c: SupabaseClient) -> bool:
    """Whether this client talks to the new database's `flowmerce` schema."""
    return getattr(getattr(c, "cfg", None), "schema", None) == NEW_DB_SCHEMA


# "Too early to compare" limits from the manager's checklist (about 70 orders and 2,800 sessions a
# day,
# 19 Nov 2026): below these a % change is mostly noise, so the page says so instead of printing it.
MIN_ORDERS_FOR_COMPARISON = 20
MIN_SESSIONS_FOR_COMPARISON = 500

# How many days of orders the page keeps in memory. Covers the 4-week same-weekday average, 14 + 14
# day
# trends and 60-day product reports. Shopify lets the app read 60 days without the read_all_orders
# scope.
SNAPSHOT_DAYS = 63
FIRST_RUN_DAYS = 60


def _int_env(key: str, default: int, low: int, high: int) -> int:
    try:
        value = int((os.environ.get(key) or "").strip() or default)
    except ValueError:
        return default
    return max(low, min(high, value))


@dataclass(frozen=True)
class CroConfig:
    """Tunable CRO settings (all optional in .env)."""

    sync_minutes: int  # order sync + alarm check interval; 0 turns the background job off
    cache_seconds: int  # how long ShopifyQL answers are reused
    snapshot_seconds: int  # how long the in-memory order snapshot is reused between syncs
    warm_views: bool  # the background job reads the CRO pages' default views after each round
    cache_max: int  # ShopifyQL answers kept in memory at most
    read_workers: int  # ShopifyQL queries one report runs at the same time (traffic.run_many)
    clarity_read: bool  # the daily Clarity read (behaviour.py); off unless CRO_CLARITY_READ=true
    ga4_page_read: bool  # daily GA4 page report (behaviour.py); off unless CRO_GA4_PAGE_READ=true
    gsc_page_read: bool  # daily Search Console pages (search_pages.py); CRO_GSC_PAGE_READ=true
    lab_test_read: bool  # daily PageSpeed lab tests (speed_tests.py); CRO_LAB_TEST_READ=true
    crux_read: bool  # daily Chrome UX Report per website (speed_tests.py); CRO_CRUX_READ=true
    lab_pages: int  # top landing pages given a lab test each day, besides the homepage
    journey_read: bool  # daily visitor journey (journey.py); off unless CRO_JOURNEY_READ=true
    code_health: bool  # promo code health on Discount codes (promo_codes.py); CRO_CODE_HEALTH
    bundles: bool  # basket analysis and bundle ideas on Products (baskets.py); CRO_BUNDLES
    basket_rules: bool  # trust check on Bundles (baskets.trusted_analysis); CRO_BASKET_RULES
    goal_pace: bool  # weekly and monthly goal pace on the Overview (goal_pace.py); CRO_GOAL_PACE


# The words that switch a CRO setting on. Owner, 14 Dec 2026: three switches took only "true" while
# the rest took "on" too, so CRO_BUNDLES=on left bundles off on the Droplet. One list for all.
SWITCH_ON_WORDS = ("on", "1", "true", "yes")


def switch_on(name: str) -> bool:
    """True when the setting `name` is one of SWITCH_ON_WORDS (any case, spaces ignored)."""
    return (os.environ.get(name) or "").strip().lower() in SWITCH_ON_WORDS


def cro_config() -> CroConfig:
    """Read the CRO settings from the environment."""
    return CroConfig(
        sync_minutes=_int_env("CRO_SYNC_MINUTES", 15, 0, 1440),
        cache_seconds=_int_env("CRO_CACHE_SECONDS", 600, 0, 86_400),
        snapshot_seconds=_int_env("CRO_SNAPSHOT_SECONDS", 120, 0, 3600),
        # The hosted copy (512 MB on Render's free plan) turns the warm-up off and keeps fewer
        # answers: with both on it crashed four times on 2026-11-23 (see the Dockerfile).
        warm_views=(os.environ.get("CRO_WARM_VIEWS") or "true").strip().lower()
        not in ("false", "0", "no"),
        cache_max=_int_env("CRO_CACHE_MAX", 4000, 50, 20_000),
        # The deep recommendations and the landing page deep dive (2026-11-23) run more reports at
        # once; the hosted copy runs 3 queries at a time per report instead of 8 to keep its memory
        # and threads down (see the Dockerfile).
        read_workers=_int_env("CRO_READ_WORKERS", 8, 1, 16),
        # Owner, 7 Dec 2026 (docs/plans/cro-drop-points.md): off until switched on, Render first.
        clarity_read=switch_on("CRO_CLARITY_READ"),
        # Owner, 8 Dec 2026 (phase 2 of the same plan): off until switched on.
        ga4_page_read=switch_on("CRO_GA4_PAGE_READ"),
        # Owner, 8 Dec 2026: Search Console for every page, off until switched on (local first).
        gsc_page_read=switch_on("CRO_GSC_PAGE_READ"),
        # Owner, 10 Dec 2026 (docs/plans/cro-site-health.md): Google's lab tests and visitor
        # report, each off until switched on (local first, then the Droplet). Both need
        # GOOGLE_SPEED_API_KEY.
        lab_test_read=switch_on("CRO_LAB_TEST_READ"),
        crux_read=switch_on("CRO_CRUX_READ"),
        lab_pages=_int_env("CRO_LAB_TEST_PAGES", 10, 1, 25),
        # Owner, 11 Dec 2026 (docs/plans/cro-journey.md): GA4's product step and Shopify's
        # journey once a day, off until switched on (local first, then the Droplet).
        journey_read=switch_on("CRO_JOURNEY_READ"),
        # Managers, 10 Dec 2026: revenue, trend and unused codes per promo code; off until on.
        code_health=switch_on("CRO_CODE_HEALTH"),
        # Managers, 10 Dec 2026: support, confidence, lift and bundle ideas; off until on.
        bundles=switch_on("CRO_BUNDLES"),
        # Owner, 14 Dec 2026 (docs/plans/cro-basket-analysis.md): the Bundles card is live, so its
        # trust check stays off until switched on (local first, then the Droplet).
        basket_rules=switch_on("CRO_BASKET_RULES"),
        # Managers, 10 Dec 2026: the monthly goal split by week with a usual-sales pattern.
        goal_pace=switch_on("CRO_GOAL_PACE"),
    )


def speed_key() -> str:
    """The Google Cloud API key for PageSpeed Insights and the Chrome UX Report
    (GOOGLE_SPEED_API_KEY); empty when not set. Never logged."""
    return (os.environ.get("GOOGLE_SPEED_API_KEY") or "").strip()


def free_shipping_threshold(store: str) -> float | None:
    """The store's free-shipping amount (CRO_FREE_SHIPPING_RBP / CRO_FREE_SHIPPING_CPC in .env),
    used to mark orders just under it on the order-value chart. None when not set."""
    raw = (os.environ.get(f"CRO_FREE_SHIPPING_{store}") or "").strip()
    try:
        value = float(raw) if raw else 0.0
    except ValueError:
        return None
    return value if value > 0 else None


def team_tasks_on() -> bool:
    """Team tasks from the Action plan (managers' request, 10 Dec 2026; see
    docs/plans/cro-team-tasks.md): the Assign button, the Team tasks page and Done writing the
    Change log. Off until CRO_TEAM_TASKS=on, switched on locally first, then on the live server.
    To undo, remove the setting: the Action plan works as before and tasks already saved stay in
    the database."""
    return switch_on("CRO_TEAM_TASKS")


def competitors_on() -> bool:
    """CRO > Competitors and its weekly Chrome UX Report read (owner, 10 Dec 2026; see
    docs/plans/competitors.md). Off until CRO_COMPETITORS=on: switch it on locally first, then on
    the Droplet, after new-database-sql/competitors.sql has run. To undo, remove the setting: the
    tab leaves the sidebar, the weekly read stops, stored figures stay."""
    return switch_on("CRO_COMPETITORS")


def checkout_why_on() -> bool:
    """CRO > Cart & checkout > "Why checkouts are left" (owner, 17 Dec 2026; see
    docs/plans/cro-checkout-why.md). Off until CRO_CHECKOUT_WHY=on: switch it on locally first,
    then on the Droplet. Read only, nothing stored: to undo, remove the setting and the card and
    its route go away."""
    return switch_on("CRO_CHECKOUT_WHY")


def tap_checks_on() -> bool:
    """CRO > Site health's "Why taps are slow on phones" (owner, 16 Dec 2026; see
    docs/plans/cro-tap-checks.md). Off until CRO_TAP_CHECKS=on: switch it on locally first, then on
    the Droplet, after new-database-sql/cro_site_check.sql has run. To undo, remove the setting:
    the section and its Action plan cards disappear and nothing new is saved; stored rows stay."""
    return switch_on("CRO_TAP_CHECKS")


def decisions_on() -> bool:
    """CRO > Action plan > Decisions (owner, 18 Dec 2026; see docs/plans/cro-decisions.md). Off
    until CRO_DECISIONS=on: switch it on locally first, then on the Droplet. Read only, nothing
    stored: to undo, remove the setting and the part goes away."""
    return switch_on("CRO_DECISIONS")


def store_for(brand: str) -> str:
    """The ops.stores id for a brand id ('ridhi' -> 'RBP'). Raises ValueError for an unknown
    brand.
    """
    store = BRAND_STORE.get(brand)
    if store is None:
        raise ValueError(
            f"Unknown brand {brand!r}; expected one of {', '.join(sorted(BRAND_STORE))}."
        )
    return store


_cro: SupabaseClient | None = None
# Supabase is far away: a request takes about 0.4 s on an open connection and about 1 s when a new
# secure connection must be opened first (measured 2026-11-21). httpx closes idle connections after
# 5 s by default, so every CRO page opened after a short pause paid that again for each of its
# reads. Idle connections are kept for SUPABASE_KEEPALIVE seconds instead: below the usual 60 s idle
# limit on the server side, so a write (which is not retried) never meets a connection the server
# has already closed.
SUPABASE_KEEPALIVE = 55.0


def cro_client() -> SupabaseClient:
    """One shared Supabase client for schema `cro` (or `flowmerce` on the new database; Shipping's
    client class, Shipping's keys), its connections kept open between page loads."""
    global _cro
    if _cro is None:
        transport = httpx.HTTPTransport(
            limits=httpx.Limits(
                max_connections=40,
                max_keepalive_connections=20,
                keepalive_expiry=SUPABASE_KEEPALIVE,
            )
        )
        _cro = SupabaseClient(
            dataclasses.replace(shipping_config(), schema=cro_schema()), transport
        )
    return _cro


def set_cro_client(client: SupabaseClient | None) -> None:
    """Tests swap in a client with a fake transport."""
    global _cro
    if _cro is not None and _cro is not client:
        _cro.close()
    _cro = client

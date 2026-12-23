"""Shipping configuration. Secrets come from the environment, `.env`, or `.env.shipping` (both git-ignored)
and never leave the server."""

from __future__ import annotations

import os
from dataclasses import dataclass

from ..seo.config import ROOT, _load_env_file

# .env is already loaded by the SEO config; .env.shipping may hold the Supabase settings instead.
_load_env_file(ROOT / ".env.shipping")


def _env(key: str, default: str = "") -> str:
    return (os.environ.get(key) or default).strip()


@dataclass(frozen=True)
class ShippingConfig:
    url: str  # https://<project>.supabase.co  (no trailing slash)
    key: str  # service-role key: server only, never sent to the browser
    schema: str  # Flowmerce tables live in this Postgres schema
    timeout: float
    refresh_minutes: int  # how often the backend refreshes ops.* from public.orders (0 = off)

    @property
    def configured(self) -> bool:
        return bool(self.url and self.key)


def shipping_config() -> ShippingConfig:
    try:
        refresh = int(_env("SHIPPING_REFRESH_MINUTES", "15"))
    except ValueError:
        refresh = 15
    try:
        timeout = float(_env("SHIPPING_TIMEOUT_SECONDS", "20"))
    except ValueError:
        timeout = 20.0
    return ShippingConfig(
        url=_env("SUPABASE_URL").rstrip("/"),
        key=_env("SUPABASE_SERVICE_ROLE_KEY"),
        schema=_env("SHIPPING_SCHEMA", "ops"),
        timeout=timeout,
        refresh_minutes=max(0, refresh),
    )


def production_page_on() -> bool:
    """The Shipping "In production" page (owner, 7 Dec 2026): off until SHIPPING_PRODUCTION_PAGE=on, switched on
    locally first, then on Render. To undo, remove the setting: the page then says it is switched off."""
    return _env("SHIPPING_PRODUCTION_PAGE").lower() in ("on", "1", "true", "yes")


def mcf_one_tracking_on() -> bool:
    """One tracking number for an Amazon (MCF) box handed to another carrier (owner, 12 Dec 2026): Amazon's parcel and
    the Shopify parcel of the same box are one parcel even when one says "Amazon Logistics" and the other names the
    delivery partner, which keeps its own number. Off until SHIPPING_MCF_ONE_TRACKING=on, switched on locally first,
    then on the Droplet. To undo, remove the setting: both numbers show again as two parcels."""
    return _env("SHIPPING_MCF_ONE_TRACKING").lower() in ("on", "1", "true", "yes")


def order_journey_on() -> bool:
    """The order desk (owner, 12 Dec 2026): In production orders open the shipped orders' panel with its actions and
    stage filters, Shipments gets a Delivered section, and the Overview gets an order search. Off until
    SHIPPING_ORDER_JOURNEY=on, switched on locally first, then on the Droplet. To undo, remove the setting: every page
    is then as it was before."""
    return _env("SHIPPING_ORDER_JOURNEY").lower() in ("on", "1", "true", "yes")


MCF_OFF_WORDS = ("off", "0", "false", "no")


def mcf_page_on() -> bool:
    """Shipping > Send to Amazon (MCF), the page (Dec 2026): Shopify orders Amazon's stock can ship, Amazon's price
    for each speed, and the tracking of orders sent. ON by default (owner, 18 Dec 2026: "everything on for now").
    To switch it off, set SHIPPING_MCF_PAGE=off: the page leaves the sidebar and its routes answer that it is off."""
    return _env("SHIPPING_MCF_PAGE").lower() not in MCF_OFF_WORDS


def mcf_send_on() -> bool:
    """Shipping > Send to Amazon: the Send button, which creates a real MCF order at Amazon (Amazon charges its fee).
    ON by default (owner, 18 Dec 2026), still only for the "shipping:mcf_send" permission (admins) with a typed
    confirm. To stop sends, set SHIPPING_MCF_SEND=off: the page still shows prices and tracking, nothing is sent."""
    return _env("SHIPPING_MCF_SEND").lower() not in MCF_OFF_WORDS


NEW_DB_SCHEMA = "flowmerce"  # SHIPPING_SCHEMA of the new database (multi-workspace design, its own Shopify sync)


def is_new_db(c: object) -> bool:
    """Whether this database client talks to the new database's `flowmerce` schema."""
    return getattr(getattr(c, "cfg", None), "schema", None) == NEW_DB_SCHEMA


# Owner's decision (30 Nov 2026): on the new database the database team fills and refreshes every source (Shopify,
# Amazon MCF, carriers, Meta, Google), old and new. Flowmerce runs none of its own copy jobs there (Ads copy, Amazon
# MCF sheet copy, FedEx check): it only reads, and writes what people type in. The old database is unchanged.
DATABASE_TEAM_FILLS = (
    "On the new database the database team fills and refreshes this data, so Flowmerce does not "
    "copy it."
)
# Owner's decision (1 Dec 2026): Flowmerce owns schema `flowmerce` and takes data streams over one at a time. A
# stream listed in NEW_DB_FLOWMERCE_FILLS (comma separated; today only "ads") is copied by Flowmerce itself on the
# new database. One writer per table: list a stream only once nothing else writes its tables.
FILLS_ENV = "NEW_DB_FLOWMERCE_FILLS"


def flowmerce_fills(stream: str) -> bool:
    """Whether Flowmerce itself fills this data stream on the new database (NEW_DB_FLOWMERCE_FILLS)."""
    raw = os.environ.get(FILLS_ENV, "")
    return stream.lower() in {s.strip().lower() for s in raw.split(",") if s.strip()}


FEDEX_PRODUCTION_URL = "https://apis.fedex.com"
FEDEX_SANDBOX_URL = "https://apis-sandbox.fedex.com"


@dataclass(frozen=True)
class FedExConfig:
    """The FedEx Track API (developer.fedex.com). The key and secret are a FedEx Developer
    project's API key and secret key; that project must have the Track API turned on. They stay
    on the server and are never logged."""

    api_key: str
    secret: str
    base_url: str  # production; FEDEX_API_URL=https://apis-sandbox.fedex.com: test data
    timeout: float
    check_minutes: int  # how often open FedEx parcels are checked with FedEx (0 = off)

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.secret)


def fedex_config() -> FedExConfig:
    try:
        minutes = int(_env("FEDEX_CHECK_MINUTES", "60"))
    except ValueError:
        minutes = 60
    try:
        timeout = float(_env("FEDEX_TIMEOUT_SECONDS", "20"))
    except ValueError:
        timeout = 20.0
    base = _env("FEDEX_API_URL", FEDEX_PRODUCTION_URL).rstrip("/")
    if base not in (FEDEX_PRODUCTION_URL, FEDEX_SANDBOX_URL):  # the key goes there: FedEx only
        base = FEDEX_PRODUCTION_URL
    return FedExConfig(
        api_key=_env("FEDEX_API_KEY"),
        secret=_env("FEDEX_SECRET_KEY"),
        base_url=base,
        timeout=timeout,
        check_minutes=max(0, minutes),
    )


DHL_URL = "https://api-eu.dhl.com"


@dataclass(frozen=True)
class DhlConfig:
    """DHL Shipment Tracking - Unified (developer.dhl.com). Only the API key is sent (header DHL-API-Key); it stays on
    the server and is never logged. DHL's free key allows 250 calls a day, so the check asks only open DHL parcels,
    every DHL_CHECK_MINUTES (default 120), and never more than DHL_DAILY_CALLS (default 200) numbers a day."""

    api_key: str
    timeout: float
    check_minutes: int  # 0 = no background check ("Check DHL now" still works)
    daily_calls: int  # numbers asked per UTC day, all checks together
    pause: float  # seconds between two DHL calls (DHL allows about one call every few seconds)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)


def _int(key: str, default: int) -> int:
    try:
        return int(_env(key, str(default)))
    except ValueError:
        return default


def dhl_config() -> DhlConfig:
    try:
        pause = float(_env("DHL_PAUSE_SECONDS", "5"))
    except ValueError:
        pause = 5.0
    return DhlConfig(
        api_key=_env("DHL_API_KEY"),
        timeout=20.0,
        check_minutes=max(0, _int("DHL_CHECK_MINUTES", 120)),
        daily_calls=max(0, min(_int("DHL_DAILY_CALLS", 200), 250)),
        pause=max(0.0, pause),
    )

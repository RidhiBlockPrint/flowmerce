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
    url: str                 # https://<project>.supabase.co  (no trailing slash)
    key: str                 # service-role key: server only, never sent to the browser
    schema: str              # Flowmerce tables live in this Postgres schema
    timeout: float
    refresh_minutes: int     # how often the backend refreshes ops.* from public.orders (0 = off)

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


FEDEX_PRODUCTION_URL = "https://apis.fedex.com"
FEDEX_SANDBOX_URL = "https://apis-sandbox.fedex.com"


@dataclass(frozen=True)
class FedExConfig:
    """The FedEx Track API (developer.fedex.com). The key and secret are a FedEx Developer
    project's API key and secret key; that project must have the Track API turned on. They stay
    on the server and are never logged."""
    api_key: str
    secret: str
    base_url: str            # production; FEDEX_API_URL=https://apis-sandbox.fedex.com: test data
    timeout: float
    check_minutes: int       # how often open FedEx parcels are checked with FedEx (0 = off)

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
    if base not in (FEDEX_PRODUCTION_URL, FEDEX_SANDBOX_URL):   # the key goes there: FedEx only
        base = FEDEX_PRODUCTION_URL
    return FedExConfig(api_key=_env("FEDEX_API_KEY"), secret=_env("FEDEX_SECRET_KEY"),
                       base_url=base, timeout=timeout, check_minutes=max(0, minutes))

"""Background job: every ADS_SYNC_MINUTES (default 60) read each brand's Meta and Google Ads
accounts into schema `ads` (sync.py and google_sync.py decide how many days to re-read).

* One daemon thread per process, never inside a request. It waits a minute after start-up so the
  server and the other modules' first rounds start first.
* Two processes never sync one account at once (database lock in ads.begin_sync).
* Any error is logged; the thread keeps going and SEO, Shipping and CRO are unaffected.
* Memory: a sync holds one 7-day span of daily rows at a time (a few thousand small rows), then
  sends it on.
* New database (SHIPPING_SCHEMA=flowmerce): off unless NEW_DB_FLOWMERCE_FILLS lists "ads". Off, the
  job does not start and a round or "sync now" answers "off" (the 30 Nov 2026 rule: the database
  team fills the Ads tables). On (owner, 1 Dec 2026: Flowmerce owns schema flowmerce and fills Ads
  itself), it copies into the new database's ads_* tables as it does into the old `ads` schema.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime
from typing import Any

from ..shipping.config import DATABASE_TEAM_FILLS, flowmerce_fills, shipping_config
from ..shipping.supabase import SupabaseError
from . import google_assets, google_sync, sync
from .config import (
    BRANDS,
    ads_client,
    ads_config,
    check_brand,
    google_account,
    is_new_db,
    meta_account,
)

log = logging.getLogger(__name__)
_stop = threading.Event()
_thread: threading.Thread | None = None
_running = threading.Lock()
last_run: dict[str, Any] = {"state": "not_run_yet"}
RETRY_MINUTES = 5
# Failures that waiting a few minutes does not fix (no access, closed account, sign-in refused, a
# request Google or Meta rejects): they wait for the next normal round instead of re-running every
# account (and spending Meta's hourly allowance) every RETRY_MINUTES. A reached request limit is one
# of them (9 Dec 2026): Meta counts the last hour, and retrying every few minutes kept Ridhi's
# account at 90-93% of its processing time all morning, so the account never recovered.
LASTING = {"permission", "not_enabled", "token_expired", "bad_request", "rate_limited"}


def needs_retry(brands: dict[str, dict[str, Any]]) -> bool:
    """Whether a round should run again in RETRY_MINUTES: an account failed for a passing reason
    (network, server, a lock left by a stopped server)."""
    return any(
        r.get("state") in ("failed", "locked") and r.get("reason") not in LASTING
        for r in brands.values()
    )


def sync_one(brand: str) -> dict[str, Any]:
    """Read one brand's Meta and Google accounts now: Meta's answer, with Google's under "google".
    Raises SupabaseError if the database cannot be reached."""
    try:
        check_brand(brand)
    except ValueError as e:
        from .service import InputError

        raise InputError(str(e)) from None
    if _filled_by_database_team():
        return {"brand": brand, "state": "off", "error": DATABASE_TEAM_FILLS}
    out = sync.sync_brand(brand)
    out["google"] = google_sync.sync_google(brand)
    return out


def _filled_by_database_team() -> bool:
    """New database, unless NEW_DB_FLOWMERCE_FILLS lists "ads": the database team fills Meta and
    Google Ads data and Flowmerce copies nothing."""
    if flowmerce_fills("ads"):
        return False
    try:
        return is_new_db(ads_client())
    except Exception:  # noqa: BLE001 - not configured: nothing to copy either way
        return False


def run_once() -> dict[str, Any]:
    """One round for every brand with a Meta or Google account (Meta first). Never raises."""
    global last_run
    out: dict[str, Any] = {"at": datetime.now(UTC).isoformat(), "brands": {}}
    if _filled_by_database_team():
        return {**out, "state": "off", "error": DATABASE_TEAM_FILLS}
    if not _running.acquire(blocking=False):
        return {**out, "state": "already_running"}
    try:
        for brand in BRANDS:
            for platform, ready, run in (
                ("meta", meta_account(brand) is not None, sync.sync_brand),
                ("google", google_account(brand) is not None, google_sync.sync_google),
            ):
                name = brand if platform == "meta" else f"{brand}:google"
                if not ready:
                    out["brands"][name] = {"state": "not_configured"}
                    continue
                try:
                    out["brands"][name] = run(brand)
                except SupabaseError as e:
                    out["brands"][name] = {"state": "failed", "error": e.message[:300]}
                except Exception as e:  # noqa: BLE001 - never let the thread die
                    log.exception("Ads round for %s (%s) crashed", brand, platform)
                    out["brands"][name] = {"state": "failed", "error": str(e)[:300]}
            _google_lines(brand)
    finally:
        _running.release()
    last_run = out
    return out


def _google_lines(brand: str) -> None:
    """The lines of the brand's Google ads, once a day (google_assets.py). Never raises, and never
    changes how the round itself went."""
    try:
        google_assets.read_once_a_day(brand)
    except Exception:
        log.exception("Ads: reading the lines of %s's Google ads crashed", brand)


def _loop(minutes: int) -> None:
    if _stop.wait(60):
        return
    while not _stop.is_set():
        res = run_once()
        states = {b: r.get("state") for b, r in res.get("brands", {}).items()}
        log.info("Ads round: %s", states)
        # A failed or blocked account is tried again soon (a network blip, a lock left by a
        # stopped server) instead of waiting the full interval.
        wait = RETRY_MINUTES if needs_retry(res.get("brands", {})) else minutes
        if _stop.wait(min(wait, minutes) * 60):
            return


def enabled() -> bool:
    """Whether this process may run the job: SCHEDULER is not false, ADS_SYNC_MINUTES > 0, Supabase
    is configured and at least one brand has a Meta or Google account set."""
    from ..seo.config import config

    return (
        bool(config.scheduler)
        and ads_config().sync_minutes > 0
        and shipping_config().configured
        and not _filled_by_database_team()
        and any(meta_account(b) or google_account(b) for b in BRANDS)
    )


def start() -> bool:
    """Start the background job when enabled() and it is not already running."""
    global _thread
    if not enabled() or (_thread and _thread.is_alive()):
        return False
    _stop.clear()
    _thread = threading.Thread(
        target=_loop, args=(ads_config().sync_minutes,), name="ads-sync", daemon=True
    )
    _thread.start()
    return True


def stop() -> None:
    """Ask the background job to stop."""
    _stop.set()

"""Background job: every CRO_SYNC_MINUTES (default 15) copy new Shopify orders into schema `cro`
(on the new database the shared Shopify sync does that instead; see sync.py), reload the page
snapshot, check the alarms of each store and keep its product list cached; then, once a day per
store, read Microsoft Clarity's behaviour figures and GA4's page report (behaviour.py, only with
CRO_CLARITY_READ=true / CRO_GA4_PAGE_READ=true) and Search Console's figures for every page
(search_pages.py, only with CRO_GSC_PAGE_READ=true);
then read the CRO pages' default views (service.warm_views) so a visit answers from the cache. At
start-up it first loads both stores' snapshots, timezones and product lists, so the first visit to
Home or the CRO page does not wait for them; the first round, 30 s later, warms the views.

* One daemon thread per process, never inside a request.
* Two processes cannot sync one store at once (database lock) nor open duplicate alerts (unique
  indexes).
* Any error is logged; the thread keeps going and SEO and Shipping are unaffected.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime
from typing import Any

from ..shipping.config import shipping_config
from ..shipping.supabase import SupabaseError
from . import alarms, behaviour, brief_mail, data, search_pages, service, sync
from .config import STORE_BRAND, cro_config

log = logging.getLogger(__name__)
_stop = threading.Event()
_thread: threading.Thread | None = None
last_run: dict[str, Any] = {"state": "not_run_yet"}


def run_once() -> dict[str, Any]:
    """One round for every store: the order sync, the alarms and the product list first, for all
    stores, then the daily Clarity and GA4 page reads, then the CRO pages' default views
    (service.warm_views), so a slow read or warm-up never delays another store's orders or alarms.
    Never raises."""
    global last_run
    out: dict[str, Any] = {"at": datetime.now(UTC).isoformat(), "stores": {}}
    for store, brand in STORE_BRAND.items():
        try:
            res = sync.sync_store(store)
            if res["state"] == "ok":
                data.snapshot(store, force=True)
            res["alarms"] = alarms.check_store(store, service.today_for(store))
            res["catalog"] = _warm_catalog(store)
            res["brief"] = brief_mail.send_due(
                brand, datetime.now(UTC).astimezone(service.store_timezone(store))
            )
        except SupabaseError as e:
            res = {"store": store, "state": "failed", "error": e.message[:300]}
        except Exception as e:  # noqa: BLE001 - never let the thread die
            log.exception("CRO round for %s crashed", brand)
            res = {"store": store, "state": "failed", "error": str(e)[:300]}
        out["stores"][store] = res
    last_run = out  # orders and alarms are up to date: say so before the warm-up
    for store in STORE_BRAND:  # after every store's orders and alarms: a slow read delays none
        out["stores"][store].update(_behaviour_reads(store))
    if not cro_config().warm_views:  # CRO_WARM_VIEWS=false (the hosted copy): pages read on demand
        for store in STORE_BRAND:
            out["stores"][store]["warm"] = "off"
        return out
    for store, brand in STORE_BRAND.items():
        try:
            out["stores"][store]["warm"] = service.warm_views(brand)
        except Exception as e:  # noqa: BLE001 - never let the thread die
            log.exception("CRO warm-up for %s crashed", brand)
            out["stores"][store]["warm"] = {"failed": ["all"], "error": str(e)[:300]}
    return out


def _behaviour_reads(store: str) -> dict[str, Any]:
    """The store's daily Clarity read, GA4 page report (behaviour.py) and Search Console pages
    (search_pages.py) when due; each off unless switched on. Never raises."""
    try:
        local_now = datetime.now(UTC).astimezone(service.store_timezone(store))
    except Exception as e:  # noqa: BLE001 - the reads wait for the next round
        log.warning("CRO: no time zone for %s, behaviour reads skipped: %s", store, e)
        failed = {"state": "failed", "error": str(e)[:300]}
        return {"clarity": failed, "ga4_pages": failed, "search_pages": failed}
    return {
        "clarity": behaviour.read_clarity_if_due(store, local_now),
        "ga4_pages": behaviour.read_ga4_pages_if_due(store, local_now),
        "search_pages": search_pages.read_if_due(store, local_now),
    }


def _warm_catalog(store: str) -> str:
    """Refresh the store's product list (read from the database) when it is getting old. Never
    raises."""
    try:
        return "read" if data.warm_catalog(store) else "cached"
    except Exception as e:  # noqa: BLE001 - the Products tab reads it itself if this failed
        log.warning("CRO: could not read the product list of %s: %s", store, e)
        return "failed"


def warm() -> None:
    """Load every store's order snapshot (at the same time), then the Home summary, which caches
    each store's timezone and yesterday's conversion figures, then each store's product list. The
    pages' default views are warmed by the first round (30 s later), right after its order sync.
    Never raises."""
    data.warm(list(STORE_BRAND))
    try:
        service.home(None)
    except Exception:  # noqa: BLE001 - the first page visit will try again
        log.warning("CRO: could not prepare the Home summary at start-up", exc_info=True)
    for store in STORE_BRAND:
        _warm_catalog(store)


def _loop(minutes: int) -> None:
    warm()
    if _stop.wait(30):  # let the server (and Shipping's first refresh) start first
        return
    while not _stop.is_set():
        res = run_once()
        log.info("CRO round: %s", {s: r.get("state") for s, r in res["stores"].items()})
        if _stop.wait(minutes * 60):
            return


def enabled() -> bool:
    """Whether this process may run the job: SCHEDULER is not false (the switch the smoke test and
    other short-lived runs use), CRO_SYNC_MINUTES > 0 and Supabase is configured."""
    from ..seo.config import config

    return bool(config.scheduler) and cro_config().sync_minutes > 0 and shipping_config().configured


def start() -> bool:
    """Start the background job when enabled() and it is not already running."""
    global _thread
    minutes = cro_config().sync_minutes
    if not enabled() or (_thread and _thread.is_alive()):
        return False
    _stop.clear()
    _thread = threading.Thread(target=_loop, args=(minutes,), name="cro-sync", daemon=True)
    _thread.start()
    return True


def stop() -> None:
    """Ask the background job to stop."""
    _stop.set()

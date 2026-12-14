"""Background job: every CRO_SYNC_MINUTES (default 15) copy new Shopify orders into schema `cro`
(on the new database the shared Shopify sync does that instead; see sync.py), reload the page
snapshot, check the alarms of each store and keep its product list cached; then, once a day per
store, read Microsoft Clarity's behaviour figures and GA4's page report (behaviour.py, only with
CRO_CLARITY_READ=true / CRO_GA4_PAGE_READ=true), Search Console's figures for every page
(search_pages.py, only with CRO_GSC_PAGE_READ=true), Google's visitor report per website
(speed_tests.py, only with CRO_CRUX_READ=true) and the visitor journey (journey.py, only with
CRO_JOURNEY_READ=true); once a week, Google's Chrome UX Report speed of our stores and the
competitors (competitor_speed.py, only with CRO_COMPETITORS=on and GOOGLE_SPEED_API_KEY) and
each store's Customer interest week (interest.py, only with CRO_INTEREST_READ=on);
then read the CRO pages' default views (service.warm_views) so a visit answers from the cache. At
start-up it first loads both stores' snapshots, timezones and product lists, so the first visit to
Home or the CRO page does not wait for them; the first round, 30 s later, warms the views.

* One daemon thread per process, never inside a request.
* Two processes cannot sync one store at once (database lock) nor open duplicate alerts (unique
  indexes).
* Any error is logged; the thread keeps going and SEO and Shipping are unaffected.
* Google's lab tests (speed_tests.py, only with CRO_LAB_TEST_READ=true) run in a second daemon
  thread, "cro-lab-tests": one test can take 3 minutes, which would hold up the order sync. It
  checks every LAB_CHECK_MINUTES whether a store's tests are due (once per store's day). The switch
  is read when the job starts, so switching it on needs a restart.
* The weekly homepage read (homepage_ideas.py, only with CRO_HOMEPAGE_READ=true) runs in a third
  daemon thread, "cro-homepage", for the same reason: it reads other websites one after the other.
  It checks every homepage_ideas.CHECK_MINUTES whether a store's week is due; the switch is read
  when the job starts.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime
from typing import Any

from ..shipping.config import shipping_config
from ..shipping.supabase import SupabaseError
from . import (
    alarms,
    behaviour,
    brief_mail,
    competitor_speed,
    data,
    homepage_ideas,
    interest,
    journey,
    search_pages,
    service,
    speed_tests,
    sync,
)
from .config import STORE_BRAND, cro_config

log = logging.getLogger(__name__)
_stop = threading.Event()
_thread: threading.Thread | None = None
_lab_thread: threading.Thread | None = None
_homepage_thread: threading.Thread | None = None
LAB_FIRST_WAIT = 120  # seconds after start before the first lab check: let the server settle
LAB_CHECK_MINUTES = 30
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
    # Weekly CrUX speed of our stores and the competitors (CRO_COMPETITORS; never raises).
    out["competitor_speed"] = competitor_speed.read_if_due(datetime.now(UTC))
    # Weekly Customer interest per store (CRO_INTEREST_READ; never raises).
    out["interest"] = interest.round_if_due(datetime.now(UTC))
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
    """The store's daily Clarity read, GA4 page report (behaviour.py), Search Console pages
    (search_pages.py), Google's visitor report (speed_tests.py) and the visitor journey
    (journey.py) when due; each off unless switched on. Never raises."""
    try:
        local_now = datetime.now(UTC).astimezone(service.store_timezone(store))
    except Exception as e:  # noqa: BLE001 - the reads wait for the next round
        log.warning("CRO: no time zone for %s, behaviour reads skipped: %s", store, e)
        failed = {"state": "failed", "error": str(e)[:300]}
        return {
            "clarity": failed,
            "ga4_pages": failed,
            "search_pages": failed,
            "visitor_report": failed,
            "journey": failed,
        }
    return {
        "clarity": behaviour.read_clarity_if_due(store, local_now),
        "ga4_pages": behaviour.read_ga4_pages_if_due(store, local_now),
        "search_pages": search_pages.read_if_due(store, local_now),
        "visitor_report": speed_tests.read_field_if_due(store, local_now),
        "journey": journey.read_journey_if_due(store, local_now),
    }


def lab_round() -> dict[str, Any]:
    """Each store's lab tests when due (speed_tests.LAB_TESTS: once per store's day), one store
    after the other. Never raises."""
    out: dict[str, Any] = {}
    for store in STORE_BRAND:
        try:
            local_now = datetime.now(UTC).astimezone(service.store_timezone(store))
        except Exception as e:  # noqa: BLE001 - the tests wait for the next check
            log.warning("CRO: no time zone for %s, lab tests skipped: %s", store, e)
            out[store] = {"state": "failed", "error": str(e)[:300]}
            continue
        out[store] = speed_tests.read_lab_if_due(store, local_now)
    return out


def _lab_loop() -> None:
    if _stop.wait(LAB_FIRST_WAIT):
        return
    while not _stop.is_set():
        try:
            res = lab_round()
            log.info("CRO lab tests: %s", {s: r.get("state") for s, r in res.items()})
        except Exception:  # noqa: BLE001 - never let the thread die; the next check tries again
            log.exception("CRO lab tests crashed")
        if _stop.wait(LAB_CHECK_MINUTES * 60):
            return


def _start_lab_tests() -> bool:
    """Start the lab-test thread when CRO_LAB_TEST_READ is on and it is not already running."""
    global _lab_thread
    if not cro_config().lab_test_read or (_lab_thread and _lab_thread.is_alive()):
        return False
    _lab_thread = threading.Thread(target=_lab_loop, name="cro-lab-tests", daemon=True)
    _lab_thread.start()
    return True


def _homepage_loop() -> None:
    if _stop.wait(homepage_ideas.FIRST_WAIT):
        return
    while not _stop.is_set():
        try:
            res = homepage_ideas.weekly_round()
            log.info("CRO homepage read: %s", {s: r.get("state") for s, r in res.items()})
        except Exception:  # noqa: BLE001 - never let the thread die; the next check tries again
            log.exception("CRO homepage read crashed")
        if _stop.wait(homepage_ideas.CHECK_MINUTES * 60):
            return


def _start_homepage_read() -> bool:
    """Start the weekly homepage thread when CRO_HOMEPAGE_READ is on and it is not running."""
    global _homepage_thread
    if not homepage_ideas.switched_on() or (_homepage_thread and _homepage_thread.is_alive()):
        return False
    _homepage_thread = threading.Thread(target=_homepage_loop, name="cro-homepage", daemon=True)
    _homepage_thread.start()
    return True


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
    _start_lab_tests()
    _start_homepage_read()
    return True


def stop() -> None:
    """Ask the background job to stop."""
    _stop.set()

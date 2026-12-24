"""The small background job of Gift orders (owner, 22 Dec 2026; plan:
docs/plans/instagram-gift-go-live.md 4.2 and 4.4). Every 5 minutes it settles gifts Amazon left
unclear and dates the rounds whose gift arrived (gift_arrivals.py), and once a day it deletes
addresses (held for a gift, or received through a creator's link) that are too old or no longer
needed, and links that ran out.

Load: four small reads every 5 minutes, and Amazon is asked only about gifts still open (normally
none). Nothing is kept in memory but the day of the last clean-up. It runs only where the jobs run
(SCHEDULER, the Droplet). The clean-up needs no Amazon keys and no gift switch, so an address is
deleted on time even when gifts are switched off.

Errors: nothing here is shown to a person; a failure is logged and the next round tries again.
Before instagram_gift_go_live.sql or instagram_gift_address.sql is run, that part has nothing to do.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime

from ..seo.config import config as seo_config
from ..shipping.config import shipping_config
from ..shipping.supabase import SupabaseError
from ..sync.job_runs import BackgroundJob
from . import gift_address, gift_arrivals, gift_send
from . import gift_data as gdata
from .config import calendar_on, gift_amazon_on

log = logging.getLogger(__name__)

EVERY_MINUTES = 5
_cleaned_on: date | None = None


def run_round(now: datetime | None = None) -> None:
    """One round: settle, then clean up when today's clean-up has not been done."""
    global _cleaned_on
    now = now or datetime.now(UTC)
    try:
        if gift_amazon_on():
            gift_send.settle_open(now)
    except SupabaseError as e:
        _say(e, "settling gifts")
    try:
        if gift_amazon_on():
            gift_arrivals.fill(now)
    except SupabaseError as e:
        _say(e, "filling in arrival dates")
    if _cleaned_on == now.date():
        return
    held = _cleaned("held addresses", gift_send.clean_held, now)
    received = _cleaned("address links", gift_address.clean, now)
    if held and received:
        _cleaned_on = now.date()


def _cleaned(what: str, clean: Callable[[datetime], int], now: datetime) -> bool:
    """Whether today's clean-up of these is done: also when their table is not there yet."""
    try:
        gone = clean(now)
    except SupabaseError as e:
        _say(e, f"deleting {what}")
        return gdata.not_set_up(e)
    if gone:
        log.info("Instagram gifts: %d of the %s deleted.", gone, what)
    return True


def _say(e: SupabaseError, what: str) -> None:
    if not gdata.not_set_up(e):
        log.warning("Instagram gifts: %s failed (%s).", what, e.state)


_job = BackgroundJob("instagram-gifts", run_round, lambda: EVERY_MINUTES)


def start() -> bool:
    """Start the job; False where Flowmerce runs no jobs or has no Instagram."""
    if not (calendar_on() and seo_config.scheduler and shipping_config().configured):
        return False
    _job.start()
    return True

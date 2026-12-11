"""Copy ad figures older than an account's first copy: a one-time back-fill (owner, 8 Dec 2026).

The hourly sync (sync.py, google_sync.py) reads an account's history once, on its first run, and
afterwards only re-reads recent days. On the new database that first copy reached back to 1 Jun
2026, so Home and the Ads page showed $0 of ad spend for every earlier month although Meta and
Google still hold those days. This reads the missing days, from a chosen day up to the day before
the stored history starts, with the sync's own readers, saving functions and lock.

A dry run (the default) only reads: it says which days are missing and how many rows and how much
spend the platform has for them, and writes nothing. A run with `write=True` replaces those days
span by span (each span in one transaction, as the sync does), then moves the account's first day
back, so the pages read the older days too. Run twice, it gives the same rows.

Errors: a platform refusal or a network failure stops that account and is returned (and logged);
days already saved stay saved but the first day only moves once every span is saved, so a second run
reads them all again. An account that another sync holds is skipped ("locked") and can be run again
a few minutes later. A database failure is raised: the caller (scripts/ads_backfill.py) reports it.
Undo: delete the account's rows before its old first day and set first_day back (see
docs/development/setup.md, "Ads back-fill").
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from ..shipping.supabase import SupabaseClient, SupabaseError
from . import data
from .config import ads_config, google_account, meta_account
from .google_ads import KINDS, GoogleAdsClient, GoogleAdsError
from .google_sync import SPAN_DAYS as GOOGLE_SPAN_DAYS
from .meta import MetaClient, MetaError
from .sync import SPAN_DAYS as META_SPAN_DAYS
from .sync import spans

log = logging.getLogger(__name__)

# One span's rows from the platform, and saving them: (first day, last day) -> rows.
Read = Callable[[date, date], dict[str, list[dict[str, Any]]]]
Save = Callable[[date, date, dict[str, list[dict[str, Any]]]], int]


def missing_days(first_day: date | None, since: date) -> tuple[date, date] | None:
    """The days to back-fill: `since` up to the day before the stored history starts. None when
    nothing is missing (the history already reaches `since`, or the account was never copied, in
    which case its first sync loads it)."""
    if first_day is None or since >= first_day:
        return None
    return since, first_day - timedelta(days=1)


def backfill_meta(
    brand: str,
    since: date,
    *,
    write: bool = False,
    client: SupabaseClient | None = None,
    meta: MetaClient | None = None,
) -> dict[str, Any]:
    """Back-fill the brand's Meta account from `since`. Returns the account's summary (state,
    days, rows, spend in the account's currency)."""
    acc = meta_account(brand)
    if acc is None:
        return {"brand": brand, "platform": "meta", "state": "not_configured"}
    own = meta is None
    meta = meta or MetaClient(acc, timeout=ads_config().timeout)

    def read(a: date, b: date) -> dict[str, list[dict[str, Any]]]:
        return {"daily": meta.daily(a, b)}

    def save(a: date, b: date, got: dict[str, list[dict[str, Any]]]) -> int:
        return data.replace_daily(acc.key, a, b, got["daily"], client)

    try:
        return {
            "brand": brand,
            "platform": "meta",
            **_copy(acc.key, since, META_SPAN_DAYS, read, save, "daily", write, client),
        }
    finally:
        if own:
            meta.close()


def backfill_google(
    brand: str,
    since: date,
    *,
    write: bool = False,
    client: SupabaseClient | None = None,
    gads: GoogleAdsClient | None = None,
) -> dict[str, Any]:
    """Back-fill the brand's Google Ads account from `since`: every kind of figure (campaign,
    group, search term, keyword, product). Spend is counted on the campaign rows only, because the
    other kinds split the same spend again."""
    acc = google_account(brand)
    if acc is None:
        return {"brand": brand, "platform": "google", "state": "not_configured"}
    own = gads is None
    gads = gads or GoogleAdsClient(acc, timeout=ads_config().timeout)

    def read(a: date, b: date) -> dict[str, list[dict[str, Any]]]:
        return {kind: gads.daily(kind, a, b) for kind in KINDS}

    def save(a: date, b: date, got: dict[str, list[dict[str, Any]]]) -> int:
        return sum(data.g_replace(acc.key, kind, a, b, got[kind], client) for kind in KINDS)

    try:
        return {
            "brand": brand,
            "platform": "google",
            **_copy(acc.key, since, GOOGLE_SPAN_DAYS, read, save, "campaign", write, client),
        }
    finally:
        if own:
            gads.close()


def _copy(
    key: str,
    since: date,
    size: int,
    read: Read,
    save: Save,
    spend_kind: str,
    write: bool,
    c: SupabaseClient | None,
) -> dict[str, Any]:
    """Read the account's missing days span by span, oldest first; when `write`, save each span
    under the account's sync lock and move its first day back once all are saved."""
    row = data.account(key, c)
    first_day = date.fromisoformat(str(row["first_day"])) if row and row.get("first_day") else None
    days = missing_days(first_day, since)
    base: dict[str, Any] = {"first_day": first_day.isoformat() if first_day else None}
    if days is None:
        return {**base, "state": "nothing_missing", "rows": 0, "spend": 0.0}
    base |= {"from": days[0].isoformat(), "to": days[1].isoformat()}
    if write and data.begin_sync(key, c) is None:
        return {**base, "state": "locked", "rows": 0, "spend": 0.0}
    rows = 0
    spend = 0.0
    # Why the lock is released as failed if the run ends early; None once every span is saved. The
    # `finally` also covers anything unexpected and a run stopped by hand, so the hourly sync is
    # never kept waiting for the database's lock timeout.
    stopped: str | None = "The back-fill stopped before it finished."
    try:
        for a, b in spans(days[0], days[1], size):
            got = read(a, b)
            spend += sum(float(r.get("spend") or 0) for r in got.get(spend_kind, []))
            rows += save(a, b, got) if write else sum(len(v) for v in got.values())
        stopped = None
    except (MetaError, GoogleAdsError) as e:
        log.warning("Ads: back-fill of %s stopped: %s", key, e.message)
        stopped = e.message
        return {
            **base,
            "state": "failed",
            "error": e.message,
            "rows": rows,
            "spend": round(spend, 2),
        }
    except SupabaseError:
        stopped = "The database could not be written."
        raise
    finally:
        if write:
            # ads_end_sync keeps the earlier of the stored and the given first day.
            data.end_sync(
                key, stopped is None, stopped, False, days[0] if stopped is None else None, c
            )
            data.forget(key)
    return {
        **base,
        "state": "saved" if write else "dry_run",
        "rows": rows,
        "spend": round(spend, 2),
    }

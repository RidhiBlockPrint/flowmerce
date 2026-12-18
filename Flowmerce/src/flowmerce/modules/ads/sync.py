"""Copy one brand's Meta ad account into schema `ads` (read-only toward Meta).

One run: take the account's lock, read its details and sign-in expiry, read campaigns, ad sets and
ads (noting budget changes), then the daily figures per ad:
  * the first run loads FIRST_LOAD_DAYS days;
  * a full run (every FULL_EVERY_HOURS hours) re-reads FULL_RELOAD_DAYS days, because Meta keeps
    adding late purchases to recent days, and refreshes each ad's lifetime totals;
  * any other run re-reads the last QUICK_RELOAD_DAYS days.
Days are read 7 at a time, oldest first, and each span replaces the stored rows in one transaction,
so a failed run leaves complete days behind. Rows the database could not keep per ad (an ad it does
not know) are counted as `dropped` and logged. Two processes never sync one account at once
(database lock).
Once a day it also reads the 7-day snapshot for the Diagnosis page (reach, frequency, ThruPlays,
Meta's rankings, ad set learning status; `snapshot`). A problem there is logged and never fails the
run. So is every run's picture step for Ads > Checks (`ad_media`): the images and videos of live
ads, and of ads built but not yet spending, that are not read yet, with their sizes.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ..shipping.supabase import SupabaseClient, SupabaseError
from . import data
from .audiences import AUDIENCE_DAYS
from .config import (
    FIRST_LOAD_DAYS,
    FULL_EVERY_HOURS,
    FULL_RELOAD_DAYS,
    QUICK_RELOAD_DAYS,
    MetaAccount,
    ads_config,
    light_creatives_on,
    meta_account,
)
from .diagnosis import SETTLE_DAYS
from .light_ads import ads_to_read, full_rows, light_row
from .meta import MetaClient, MetaError, media_of, minor_to_major
from .setup_checks import is_planned

log = logging.getLogger(__name__)
SPAN_DAYS = 7


def account_today(tz: str, now: datetime | None = None) -> date:
    """Today in the ad account's time zone."""
    try:
        zone = ZoneInfo(tz)
    except Exception:  # noqa: BLE001 - an unknown zone name: fall back to UTC rather than fail the sync
        zone = ZoneInfo("UTC")
    return (now or datetime.now(UTC)).astimezone(zone).date()


def plan_days(
    today: date,
    first_day: date | None,
    last_full: datetime | None,
    now: datetime,
    first_load_days: int = FIRST_LOAD_DAYS,
) -> tuple[date, bool]:
    """The first day to (re-)read and whether this is a full run. Pure, so the rules are easy to
    test. `first_load_days` is how far back an account's first copy reads (ADS_FIRST_LOAD_DAYS)."""
    if first_day is None:
        return today - timedelta(days=first_load_days - 1), True
    if last_full is None or now - last_full >= timedelta(hours=FULL_EVERY_HOURS):
        return today - timedelta(days=FULL_RELOAD_DAYS - 1), True
    return today - timedelta(days=QUICK_RELOAD_DAYS - 1), False


def spans(since: date, until: date, size: int = SPAN_DAYS) -> list[tuple[date, date]]:
    """since..until cut into spans of `size` days, oldest first."""
    out = []
    d = since
    while d <= until:
        end = min(until, d + timedelta(days=size - 1))
        out.append((d, end))
        d = end + timedelta(days=1)
    return out


def campaign_rows(
    key: str,
    raw: list[dict[str, Any]],
    stored: dict[str, dict[str, Any]],
    changes: dict[str, datetime],
    now: datetime,
) -> list[dict[str, Any]]:
    """Meta campaigns as ads.campaigns rows. budget_changed_at: the newest of Meta's activity log, a
    budget that differs from the stored one (seen now), and what was stored before."""
    out = []
    for c in raw:
        cid = str(c["id"])
        budget = minor_to_major(c.get("daily_budget"))
        old = stored.get(cid) or {}
        times: list[datetime] = []
        if old.get("budget_changed_at"):
            times.append(datetime.fromisoformat(str(old["budget_changed_at"])))
        if cid in changes:
            times.append(changes[cid])
        if (
            old
            and old.get("daily_budget") is not None
            and budget is not None
            and abs(float(old["daily_budget"]) - budget) >= 0.01
        ):
            times.append(now)
        out.append(
            {
                "id": cid,
                "account_key": key,
                "name": str(c.get("name") or ""),
                "objective": c.get("objective"),
                "status": str(c.get("effective_status") or ""),
                "daily_budget": budget,
                "lifetime_budget": minor_to_major(c.get("lifetime_budget")),
                "bid_strategy": c.get("bid_strategy"),
                "created_time": c.get("created_time"),
                "budget_changed_at": max(times).isoformat() if times else None,
                "synced_at": now.isoformat(),
            }
        )
    return out


def sync_brand(
    brand: str,
    client: SupabaseClient | None = None,
    meta: MetaClient | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Copy the brand's Meta account. Returns {state: ok | locked | not_configured | failed, ...}.
    Raises only SupabaseError (the database cannot be reached); Meta problems are recorded on the
    account and returned."""
    acc = meta_account(brand)
    if acc is None:
        return {"brand": brand, "state": "not_configured"}
    own = meta is None
    meta = meta or MetaClient(acc, timeout=ads_config().timeout)
    try:
        return _sync(acc, meta, client, now or datetime.now(UTC))
    finally:
        if own:
            meta.close()


def _sync(
    acc: MetaAccount, meta: MetaClient, c: SupabaseClient | None, now: datetime
) -> dict[str, Any]:
    key = acc.key
    try:
        info = meta.account_info()
        token = meta.token_info()
    except MetaError as e:
        _record_failure(acc, e, c)
        return {"brand": acc.brand, "state": "failed", "error": e.message, "reason": e.state}
    tz = str(info.get("timezone_name") or "UTC")
    data.save_account(
        {
            "key": key,
            "brand": acc.brand,
            "platform": "meta",
            "external_id": acc.account_id,
            "name": str(info.get("name") or ""),
            "currency": str(info.get("currency") or "USD"),
            "timezone": tz,
            "account_status": info.get("account_status"),
            # Left out when Meta's check failed: the expiry saved before stays (TokenInfo.known).
            **(
                {"token_expires_at": token.expires_at.isoformat() if token.expires_at else None}
                if token.known
                else {}
            ),
            "updated_at": now.isoformat(),
        },
        c,
    )
    lock = data.begin_sync(key, c)
    if lock is None:
        return {"brand": acc.brand, "state": "locked"}
    first_day = date.fromisoformat(str(lock["loaded_from"])) if lock.get("loaded_from") else None
    last_full = datetime.fromisoformat(str(lock["full_at"])) if lock.get("full_at") else None
    today = account_today(tz, now)
    since, full = plan_days(today, first_day, last_full, now, ads_config().first_load_days)
    rows_written = 0
    dropped = 0  # ad-day rows the database kept only in the account total (see below)
    saved_to: date | None = None  # last day of the newest span saved in this run
    try:
        stored = data.budgets(key, c)
        changes = meta.budget_changes(now - timedelta(days=4))
        data.save_structure(
            "campaigns", campaign_rows(key, meta.campaigns(), stored, changes, now), c
        )
        data.save_structure(
            "ad_sets",
            [
                {
                    "id": str(s["id"]),
                    "account_key": key,
                    "campaign_id": str(s.get("campaign_id") or ""),
                    "name": str(s.get("name") or ""),
                    "status": str(s.get("effective_status") or ""),
                    "daily_budget": minor_to_major(s.get("daily_budget")),
                    "optimization_goal": s.get("optimization_goal"),
                    "synced_at": now.isoformat(),
                }
                for s in meta.ad_sets()
            ],
            c,
        )
        save_ads(key, meta, c, full, now)
        for a, b in spans(since, today):
            got = meta.daily(a, b)
            n = data.replace_daily(key, a, b, got, c)
            rows_written += n
            # The new database saves a day per ad only for ads it knows (it makes placeholders for
            # archived or deleted ones once ads_keep_unlisted_ads.sql is run). Anything still left
            # out is counted here, so a gap is never silent; the account's daily total has it all.
            dropped += max(0, sum(1 for r in got if r.get("ad_id")) - n)
            saved_to = b
        if dropped:
            log.warning(
                "Ads: %d day(s) of figures for %s were saved only in the account total, not per ad"
                " (their ad is unknown to the database).",
                dropped,
                acc.brand,
            )
        if full:
            data.save_lifetime(key, meta.lifetime(), now, c)
        snapshot(key, meta, today, c)
        audiences(key, meta, today, c)
        ad_media(key, meta, today, c)
    except MetaError as e:
        # A first load that stopped part-way still counts when the days it saved reach into the
        # last FULL_RELOAD_DAYS: the next run is a full one and re-reads those days, closing the
        # gap, instead of starting the whole first load again.
        if first_day is None and saved_to and saved_to >= today - timedelta(days=FULL_RELOAD_DAYS):
            data.mark_loaded_from(key, since, c)
        data.end_sync(key, False, e.message, False, None, c)
        data.forget(key)
        log.warning("Ads: Meta sync of %s stopped: %s", acc.brand, e.message)
        return {
            "brand": acc.brand,
            "state": "failed",
            "error": e.message,
            "reason": e.state,
            "rows": rows_written,
            "dropped": dropped,
        }
    except SupabaseError:
        data.end_sync(key, False, "The database could not be written.", False, None, c)
        raise
    except Exception:
        # Any other failure still lets go of the lock, so the account is not shut for 45 minutes;
        # the round logs the error itself (tester review, 18 Dec 2026).
        data.end_sync(key, False, "The read stopped on an unexpected error.", False, None, c)
        raise
    data.end_sync(key, True, None, full, since if first_day is None else None, c)
    data.forget(key)
    return {
        "brand": acc.brand,
        "state": "ok",
        "from": since.isoformat(),
        "to": today.isoformat(),
        "full": full,
        "rows": rows_written,
        "dropped": dropped,
    }


def snapshot(key: str, meta: MetaClient, today: date, c: SupabaseClient | None) -> int:
    """Read and save the 7 days ending SETTLE_DAYS ago (the Diagnosis page's default window) once a
    day. Returns the rows saved (0 when already saved, on the old database, or when it failed: Meta
    or the database problems are only logged, so the run itself still counts)."""
    until = today - timedelta(days=SETTLE_DAYS)
    since = until - timedelta(days=6)
    try:
        if data.snapshot_saved(key, until, c):
            return 0
        return data.save_snapshot(key, since, until, meta.snapshot(since, until), c)
    except MetaError as e:
        log.warning("Ads: the 7-day snapshot of %s was not read: %s", key, e.message)
    except SupabaseError as e:
        if e.state == "schema_missing":
            log.info("Ads: no ads_snapshot table yet (new-database-sql/ads_snapshot.sql).")
        else:
            log.warning("Ads: the 7-day snapshot of %s was not saved: %s", key, e.message)
    return 0


# The window each account's audience read came back empty for (no spend in those days). Nothing is
# saved then, so the database cannot say it was read; this keeps Meta's two requests to once a day
# instead of every run (14 Dec 2026). One date per ad account; a restart costs one more read.
_EMPTY_AUDIENCE: dict[str, date] = {}


def audiences(key: str, meta: MetaClient, today: date, c: SupabaseClient | None) -> int:
    """Read and save the 30 days ending SETTLE_DAYS ago by age and gender, and by placement, once a
    day (Ads > Audiences). Returns the rows saved (0 when already saved, on the old database, or
    when it failed: problems are only logged, so the run itself still counts)."""
    until = today - timedelta(days=SETTLE_DAYS)
    since = until - timedelta(days=AUDIENCE_DAYS - 1)
    if _EMPTY_AUDIENCE.get(key) == until:
        return 0
    try:
        if data.audience_saved(key, until, c):
            return 0
        saved = data.save_audience(key, since, until, meta.audience(since, until), c)
        if not saved:
            _EMPTY_AUDIENCE[key] = until
        return saved
    except MetaError as e:
        log.warning("Ads: the audience read of %s was not done: %s", key, e.message)
    except SupabaseError as e:
        if e.state == "schema_missing":
            log.info("Ads: no ads_audience table yet (new-database-sql/ads_audience.sql).")
        else:
            log.warning("Ads: the audience read of %s was not saved: %s", key, e.message)
    return 0


# Ads whose pictures one run reads at most (two of Meta's costly creative requests); the rest wait
# for the next run, so the first day after ads_media.sql catches up over a few runs.
MEDIA_ADS_PER_RUN = 100


def ad_media(key: str, meta: MetaClient, today: date, c: SupabaseClient | None) -> int:
    """Read and save the pictures of live and planned ads not read yet (Ads > Checks, point 7).
    Returns the rows saved (0 when nothing is new, on the old database, or when it failed: problems
    are only logged, so the run itself still counts)."""
    try:
        if not data.keeps_ad_media(c):
            return 0  # the old database keeps no pictures: Meta's costly read is not made
        known = data.ad_media(key, c)
        ids = ads_to_size(data.structure(key, c, fresh=True)["ads"], known, today)
        if not ids:
            return 0
        rows = media_rows(meta.ads(ids[:MEDIA_ADS_PER_RUN]), known, meta)
        unsized = sum(1 for r in rows if r["kind"] != "none" and not r.get("width"))
        if unsized:
            log.info("Ads: Meta gave no size for %d picture(s) of %s's ads.", unsized, key)
        return data.save_ad_media(key, rows, c)
    except MetaError as e:
        log.warning("Ads: the pictures of %s's ads were not read: %s", key, e.message)
    except SupabaseError as e:
        if e.state == "schema_missing":
            log.info("Ads: no ads_ad_media table yet (new-database-sql/ads_media.sql).")
        else:
            log.warning("Ads: the pictures of %s's ads were not saved: %s", key, e.message)
    return 0


def ads_to_size(
    ads: list[dict[str, Any]], known: dict[str, list[dict[str, Any]]], today: date
) -> list[str]:
    """Live and planned ads (Ads > Checks' own rule) whose pictures are not read yet; newest
    first. The day an ad was made is read in UTC here, a few hours off the store's day at most."""
    wanted = [
        a
        for a in ads
        if str(a["id"]) not in known
        and (a.get("status") == "ACTIVE" or is_planned(a, _made(a), today))
    ]
    wanted.sort(key=lambda a: str(a.get("created_time") or ""), reverse=True)
    return [str(a["id"]) for a in wanted]


def _made(ad: dict[str, Any]) -> date | None:
    made = str(ad.get("created_time") or "")[:10]
    return date.fromisoformat(made) if made else None


def media_rows(
    read: list[dict[str, Any]], known: dict[str, list[dict[str, Any]]], meta: MetaClient
) -> list[dict[str, Any]]:
    """One row per picture of each ad read, with its size (sizes already saved for another ad are
    reused; the rest are asked of Meta once). An ad with no pictures of its own gets one "none"
    row, so it is not read again. Every row has the same fields: the database refuses a batch
    whose rows differ ("All object keys must match", seen live on 16 Dec 2026)."""
    sized = {
        m["media_key"]: (m["width"], m["height"])
        for ms in known.values()
        for m in ms
        if m.get("width") and m.get("height")
    }
    used = {str(a["id"]): media_of(a.get("creative")) for a in read}
    keys = {m for ms in used.values() for m in ms}
    images = sorted(k for kind, k in keys if kind == "image" and k not in sized)
    videos = {k for kind, k in keys if kind == "video" and k not in sized}
    sized |= meta.image_sizes(images) if images else {}
    sized |= meta.video_sizes(videos)
    out = []
    for ad_id, media in used.items():
        if not media:
            out.append(
                {"ad_id": ad_id, "media_key": "", "kind": "none", "width": None, "height": None}
            )
        for kind, k in media:
            w, h = sized.get(k, (None, None))
            out.append({"ad_id": ad_id, "media_key": k, "kind": kind, "width": w, "height": h})
    return out


def save_ads(
    key: str, meta: MetaClient, c: SupabaseClient | None, full: bool, now: datetime
) -> None:
    """Save the account's ads. With ADS_LIGHT_CREATIVES on, an hourly round reads the creative of
    new and changed ads only (`light_ads`); the full round, and every round with the switch off,
    reads every ad's creative as before. The old database keeps no creative ids, so there every
    ad is read the old way too."""
    saved = (
        {a["id"]: a for a in data.structure(key, c, fresh=True)["ads"]}
        if light_creatives_on() and not full
        else {}
    )
    knows_creatives = any(a.get("creative_id") for a in saved.values())
    if not knows_creatives:  # switch off, full round, old database or nothing saved yet
        data.save_ads(full_rows(key, meta.ads(), now), c)
        return
    listed = meta.ad_list()
    ids = ads_to_read(listed, saved)
    read = full_rows(key, meta.ads(ids), now) if ids else []
    got = {r["id"] for r in read}
    data.save_ads(read, c)
    data.save_ads(
        [
            light_row(key, a, saved[str(a["id"])], now)
            for a in listed
            if str(a["id"]) not in got and str(a["id"]) in saved
        ],
        c,
    )


def read_one_ad(
    brand: str,
    ad_id: str,
    client: SupabaseClient | None = None,
    meta: MetaClient | None = None,
    now: datetime | None = None,
) -> bool:
    """Ads > Checks' "Read again now": read one ad from Meta (status, words, link, creative) and its
    pictures, then save them over the saved copy. False when Meta no longer has the ad. Raises
    MetaError (Meta refused or did not answer: everything is read before anything is saved, so
    nothing is saved) and SupabaseError (the database could not save it)."""
    acc = meta_account(brand)
    if acc is None:
        raise MetaError("not_configured", f"{brand}'s Meta account is not set up.")
    own = meta is None
    meta = meta or MetaClient(acc, timeout=ads_config().timeout)
    try:
        read = meta.ads([ad_id])
        if not read:
            return False
        pictures = None
        if data.keeps_ad_media(client):
            known = {k: v for k, v in data.ad_media(acc.key, client).items() if k != ad_id}
            pictures = media_rows(read, known, meta)
        data.save_ads(full_rows(acc.key, read, now or datetime.now(UTC)), client)
        if pictures is not None:
            data.replace_ad_media(acc.key, ad_id, pictures, client)
        return True
    finally:
        data.forget(acc.key)  # the pages read the ad again, even when only part was saved
        if own:
            meta.close()


def _record_failure(acc: MetaAccount, e: MetaError, c: SupabaseClient | None) -> None:
    """A run that could not even read the account: say so on the account row (when it exists)."""
    try:
        if data.account(acc.key, c) is None:
            return
        lock = data.begin_sync(acc.key, c)
        if lock is not None:
            data.end_sync(acc.key, False, e.message, False, None, c)
    except SupabaseError:
        log.warning("Ads: could not record the failed Meta sync of %s", acc.brand)
    log.warning("Ads: Meta sync of %s failed: %s", acc.brand, e.message)

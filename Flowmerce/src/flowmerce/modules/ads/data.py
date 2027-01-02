"""Reads and writes in schema `ads` (Supabase). Totals are added up in the database
(db/central/115_ads.sql), so the server never holds a long list of daily rows in memory.

Every function takes an optional client (tests pass a fake one) and raises SupabaseError on a
database problem.

New database (SHIPPING_SCHEMA=flowmerce, the client's schema is `flowmerce`): the same functions
read and write the new design's tables, and hand the rest of Ads rows in the old shapes (Meta's and
Google's own ids as `id`, account keys like 'meta:ridhi'), so the service and the syncs do not
change:

* accounts: ads_account (one per store and platform; the store from the brand) with its sign-in
  expiry on a `connection` row; sync state and lock: sync_run rows (source meta_ads / google_ads,
  stream ads.daily);
* structure: ads_campaign, ads_group (Meta ad sets), ads_ad + ads_creative;
* daily figures: ads_daily (Meta per ad plus an account total per day), Google per item in
  ads_google_item_daily; saving and adding up go through the functions in
  new-database-sql/ads_functions.sql (ads_*);
* rupee rate: fx_rate (USD -> INR); the team's rules: a `setting` row (key ads_rules);
  done / skipped marks: ads_action_status and ads_action_history.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..shipping.config import flowmerce_fills
from ..shipping.supabase import SupabaseClient, SupabaseError
from .config import BRAND_STORE, ads_client, is_new_db

log = logging.getLogger(__name__)

STRUCTURE_SECONDS = (
    300  # campaigns, ad sets and ads are kept in memory this long per account (a few hundred KB)
)
# Every Supabase round trip costs 0.3 to 0.9 s (measured 2026-11-24), so rows that rarely change
# (the account, the rules, the rupee rate, the newest saved day) are kept this long, and each
# finished page answer is kept ANSWER_SECONDS. Every write below and every Meta read clears both
# (forget), so a change shows at once. Answers are small (a few KB to a few hundred KB) and at most
# ANSWER_MAX are kept: Render's 512 MB limit (see docs/operations/hosting-render.md). Measured
# 2026-11-24: an Overview is 6 KB, Campaigns 30 KB, Creatives up to 300 KB as JSON, so 24 answers
# stay a few MB in normal use and about 30 MB at most.
SMALL_SECONDS = 300
# When Flowmerce itself fills Ads (NEW_DB_FLOWMERCE_FILLS lists "ads"), the account row and the
# team's rules change only when this app saves them (a sync's start and end, a rules save), and each
# save clears them, so they are kept up to an hour instead (owner, 14 Dec 2026): every Ads page read
# them first, which cost about 0.25 s of Checks' 0.7 s. The hour caps how long a change saved
# elsewhere (the local app shares the database; scripts/ads back-fill) takes to show. When the
# database team fills Ads, nothing here clears them, so they stay at SMALL_SECONDS. Saving rules
# reads the saved ones fresh (rules_as_saved), so a save never writes back an older copy.
KEPT_UNTIL_SAVED_SECONDS = 3600
KEEP_SECONDS = {"account": KEPT_UNTIL_SAVED_SECONDS, "rules": KEPT_UNTIL_SAVED_SECONDS}
ANSWER_SECONDS = 300
ANSWER_MAX = 24


def _c(c: SupabaseClient | None) -> SupabaseClient:
    return c or ads_client()


_small: dict[Hashable, tuple[float, Any]] = {}
_answers: OrderedDict[Hashable, tuple[float, Any]] = OrderedDict()
_kept_lock = threading.Lock()
_clock: Callable[[], float] = time.monotonic  # tests pass in the time
_saves = 0  # counts _changed(): a read that a save overtook is not kept


def _small_read[T](key: Hashable, c: SupabaseClient | None, read: Callable[[], T]) -> T:
    """`read()`, kept KEEP_SECONDS for its kind (the key's first part), else SMALL_SECONDS. A
    test's own client (c) is never served from or stored in memory."""
    if c is not None:
        return read()
    with _kept_lock:
        hit = _small.get(key)
        if hit and _clock() - hit[0] < _keep_seconds(key):
            return hit[1]  # type: ignore[no-any-return]
        saves_before = _saves
    out = read()
    with _kept_lock:
        if _saves == saves_before:  # a save while reading: this row may be older than the save
            _small[key] = (_clock(), out)
    return out


def _keep_seconds(key: Hashable) -> float:
    """How long a kept row of this kind (the key's first part) is answered."""
    kind = key[0] if isinstance(key, tuple) and key else key
    if not isinstance(kind, str) or not flowmerce_fills("ads"):
        return SMALL_SECONDS
    return KEEP_SECONDS.get(kind, SMALL_SECONDS)


def answer[T](key: Hashable, make: Callable[[], T]) -> T:
    """A page answer, kept ANSWER_SECONDS (the oldest dropped past ANSWER_MAX). Errors are not
    kept. Callers must not change what they get back: the next request is served the same object."""
    if ANSWER_SECONDS <= 0:
        return make()
    with _kept_lock:
        hit = _answers.get(key)
        if hit and time.monotonic() - hit[0] < ANSWER_SECONDS:
            _answers.move_to_end(key)
            return hit[1]  # type: ignore[no-any-return]
        saves_before = _saves
    out = make()
    with _kept_lock:
        if _saves != saves_before:
            # A mark or a Meta read was saved while this was worked out: keeping it would show
            # the card open again for five minutes (tester review, 18 Dec 2026).
            return out
        _answers[key] = (time.monotonic(), out)
        _answers.move_to_end(key)
        while len(_answers) > ANSWER_MAX:
            _answers.popitem(last=False)
    return out


def _changed() -> None:
    """Something was written: drop the kept rows and answers (both brands; refilling is cheap)."""
    global _saves
    with _kept_lock:
        _saves += 1
        _small.clear()
        _answers.clear()


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _all(c: SupabaseClient, table: str, params: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Every row of a select, 1,000 at a time."""
    out: list[dict[str, Any]] = []
    offset = 0
    while True:
        page = c.select(table, params, offset=offset, limit=1000)
        out.extend(page.rows)
        if len(page.rows) < 1000:
            return out
        offset += 1000


# ------------------------------------------------------------------ accounts and sync state
def account(key: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """The account row (with its sync state), or None before its first sync."""

    def read() -> dict[str, Any] | None:
        cl = _c(c)
        if is_new_db(cl):
            return _n_account(key, cl)
        rows = cl.select("accounts", [("select", "*"), ("key", f"eq.{key}")], limit=1).rows
        return rows[0] if rows else None

    row = _small_read(("account", key), c, read)
    return dict(row) if row is not None else None


def save_account(row: dict[str, Any], c: SupabaseClient | None = None) -> None:
    """Create or update the account's details (not its sync state)."""
    cl = _c(c)
    if is_new_db(cl):
        _n_save_account(row, cl)
    else:
        cl.upsert("accounts", [row], on_conflict="key")
    _changed()


def begin_sync(key: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """Take the account's sync lock. None when another sync holds it."""
    cl = _c(c)
    if is_new_db(cl):
        rows = cl.rpc("ads_begin_sync", {"p_account": _account_id(key, cl)}) or []
    else:
        rows = cl.rpc("begin_sync", {"p_key": key}) or []
    _changed()
    return rows[0] if rows else None


def end_sync(
    key: str,
    ok: bool,
    error: str | None,
    full: bool,
    first_day: date | None,
    c: SupabaseClient | None = None,
) -> None:
    """Release the lock and record how the sync went."""
    cl = _c(c)
    args = {
        "p_ok": ok,
        "p_error": error,
        "p_full": full,
        "p_first_day": first_day.isoformat() if first_day else None,
    }
    if is_new_db(cl):
        cl.rpc("ads_end_sync", {"p_account": _account_id(key, cl), **args})
    else:
        cl.rpc("end_sync", {"p_key": key, **args})
    _changed()


def mark_loaded_from(key: str, day: date, c: SupabaseClient | None = None) -> None:
    """Record the oldest day loaded when a first load stopped part-way (only if none is set)."""
    cl = _c(c)
    if is_new_db(cl):
        cl.update(
            "ads_account",
            [("id", f"eq.{_account_id(key, cl)}"), ("first_day", "is.null")],
            {"first_day": day.isoformat()},
        )
    else:
        cl.update(
            "accounts",
            [("key", f"eq.{key}"), ("first_day", "is.null")],
            {"first_day": day.isoformat()},
        )
    _changed()


# ------------------------------------------------------------------ structure
def save_structure(table: str, rows: list[dict[str, Any]], c: SupabaseClient | None = None) -> None:
    """Upsert campaigns, ad sets or ads, 500 rows per request. Rows of one call must have the same
    keys."""
    cl = _c(c)
    if is_new_db(cl):
        _n_save_structure(table, rows, cl)
        return
    if table == "ads":  # the old ads.ads has no creative column
        rows = [{k: v for k, v in r.items() if k != "creative_id"} for r in rows]
    for i in range(0, len(rows), 500):
        cl.upsert(table, rows[i : i + 500], on_conflict="id")


COPY_COLUMNS = ("primary_text", "headline", "link_url")
_copy_columns_missing = False


def save_ads(rows: list[dict[str, Any]], c: SupabaseClient | None = None) -> None:
    """Upsert ads with their copy (primary text, headline, link). Until 120_creative_tags.sql has
    added those columns, Supabase rejects them; the ads are then saved without the copy, so the
    sync never fails because of the Creative columns, and a warning says what to run."""
    global _copy_columns_missing
    if not _copy_columns_missing:
        try:
            save_structure("ads", rows, c)
            return
        except SupabaseError as e:
            if e.code != "PGRST204":  # "column not found": anything else is a real failure
                raise
            _copy_columns_missing = True
            log.warning(
                "Ads: ads.ads has no copy columns yet; run db/central/120_creative_tags.sql. "
                "Saving ads without their copy."
            )
    save_structure("ads", [{k: v for k, v in r.items() if k not in COPY_COLUMNS} for r in rows], c)


def ad_links(key: str, c: SupabaseClient | None = None) -> dict[str, str]:
    """{ad id: link_url} for the account's ads that have a link (CRO joins ad spend with the landing
    page it pays for). Old database: ads.ads.link_url (empty until 120_creative_tags.sql has added
    it). New database: the ad's creative, flowmerce.ads_creative.link_url, by Meta's ad id."""
    cl = _c(c)
    if is_new_db(cl):
        platform, brand = _split(key)
        rows = _all(
            cl,
            "ads_ad",
            [
                ("select", "external_id,ads_creative!inner(link_url)"),
                ("store_id", f"eq.{_brand_store(brand, cl)['id']}"),
                ("platform", f"eq.{platform}"),
                ("ads_creative.link_url", "not.is.null"),
            ],
        )
        return {
            str(r["external_id"]): str(link)
            for r in rows
            if (link := (r.get("ads_creative") or {}).get("link_url"))
        }
    try:
        rows = _all(
            cl,
            "ads",
            [("select", "id,link_url"), ("account_key", f"eq.{key}"), ("link_url", "not.is.null")],
        )
    except SupabaseError as e:
        if e.code not in ("42703", "PGRST204"):
            raise
        return {}
    return {str(r["id"]): str(r["link_url"]) for r in rows if r.get("link_url")}


def budgets(key: str, c: SupabaseClient | None = None) -> dict[str, dict[str, Any]]:
    """{campaign id: {daily_budget, budget_changed_at}} as stored, to notice a budget change."""
    cl = _c(c)
    if is_new_db(cl):
        rows = _all(
            cl,
            "ads_campaign",
            [
                ("select", "external_id,daily_budget,budget_changed_at"),
                ("ad_account_id", f"eq.{_account_id(key, cl)}"),
            ],
        )
        return {
            str(r["external_id"]): {
                "id": str(r["external_id"]),
                "daily_budget": r.get("daily_budget"),
                "budget_changed_at": r.get("budget_changed_at"),
            }
            for r in rows
        }
    rows = _all(
        cl,
        "campaigns",
        [("select", "id,daily_budget,budget_changed_at"), ("account_key", f"eq.{key}")],
    )
    return {r["id"]: r for r in rows}


def save_lifetime(
    key: str, rows: list[dict[str, Any]], at: datetime, c: SupabaseClient | None = None
) -> int:
    """Store each ad's lifetime totals in one database call. Ads Meta no longer lists (deleted) are
    skipped. Returns the ads updated."""
    cl = _c(c)
    if is_new_db(cl):
        args: dict[str, Any] = {"p_account": _account_id(key, cl)}
        n = cl.rpc("ads_save_lifetime", {**args, "p_at": at.isoformat(), "p_rows": rows})
    else:
        n = cl.rpc("save_lifetime", {"p_key": key, "p_at": at.isoformat(), "p_rows": rows})
    return int(n or 0)


# ------------------------------------------------------------------ 7-day snapshot (Diagnosis phase
# 3, new-database-sql/ads_snapshot.sql). New database only: the old one has no such table, so it
# reads as "nothing saved" and the sync never asks Meta for it there.
SNAPSHOT_KEEP_DAYS = 120


def snapshot_saved(key: str, window_to: date, c: SupabaseClient | None = None) -> bool:
    """Whether the account's snapshot for the 7 days ending `window_to` is saved (True on the old
    database, so nothing is read for it)."""
    cl = _c(c)
    if not is_new_db(cl):
        return True
    rows = cl.select(
        "ads_snapshot",
        [
            ("select", "level"),
            ("ad_account_id", f"eq.{_account_id(key, cl)}"),
            ("level", "eq.account"),
            ("window_to", f"eq.{window_to.isoformat()}"),
        ],
        limit=1,
    ).rows
    return bool(rows)


def save_snapshot(
    key: str,
    window_from: date,
    window_to: date,
    rows: list[dict[str, Any]],
    c: SupabaseClient | None = None,
) -> int:
    """Store a 7-day snapshot (replacing the same window's rows) and drop rows older than
    SNAPSHOT_KEEP_DAYS. Returns the rows stored."""
    cl = _c(c)
    if not is_new_db(cl) or not rows:
        return 0
    _platform, brand = _split(key)
    store = _brand_store(brand, cl)
    acc = _account_id(key, cl)
    ids = {
        "workspace_id": str(store["workspace_id"]),
        "store_id": str(store["id"]),
        "ad_account_id": acc,
    }
    span = {"window_from": window_from.isoformat(), "window_to": window_to.isoformat()}
    kept = [{**r, **ids, **span} for r in rows if r.get("external_id")]
    for i in range(0, len(kept), 500):
        cl.upsert(
            "ads_snapshot",
            kept[i : i + 500],
            on_conflict="ad_account_id,level,external_id,window_to",
        )
    old = (window_to - timedelta(days=SNAPSHOT_KEEP_DAYS)).isoformat()
    cl.delete_returning(
        "ads_snapshot", [("ad_account_id", f"eq.{acc}"), ("window_to", f"lt.{old}")]
    )
    return len(kept)


def snapshots(key: str, ends: list[date], c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """The account's snapshot rows for the windows ending on `ends` (empty on the old database)."""
    cl = _c(c)
    if not is_new_db(cl) or not ends:
        return []
    days = ",".join(d.isoformat() for d in ends)
    return _all(
        cl,
        "ads_snapshot",
        [
            (
                "select",
                "level,external_id,window_from,window_to,impressions,reach,frequency,spend,"
                "link_clicks,video_3s,thruplays,quality_ranking,engagement_ranking,conversion_ranking,"
                "learning_status",
            ),
            ("ad_account_id", f"eq.{_account_id(key, cl)}"),
            ("window_to", f"in.({days})"),
        ],
    )


# ------------------------------------------------------------------ audiences (Ads > Audiences,
# new-database-sql/ads_audience.sql). New database only, like the snapshot: on the old one nothing
# is read from Meta and the page says its figures are waiting.
AUDIENCE_KEEP_DAYS = 14


def audience_saved(key: str, window_to: date, c: SupabaseClient | None = None) -> bool:
    """Whether the account's audience read for the window ending `window_to` is saved (True on the
    old database, so nothing is read for it)."""
    cl = _c(c)
    if not is_new_db(cl):
        return True
    rows = cl.select(
        "ads_audience",
        [
            ("select", "split"),
            ("ad_account_id", f"eq.{_account_id(key, cl)}"),
            ("window_to", f"eq.{window_to.isoformat()}"),
        ],
        limit=1,
    ).rows
    return bool(rows)


def save_audience(
    key: str,
    window_from: date,
    window_to: date,
    rows: list[dict[str, Any]],
    c: SupabaseClient | None = None,
) -> int:
    """Store one audience read (replacing the same window's rows) and drop reads older than
    AUDIENCE_KEEP_DAYS. Returns the rows stored."""
    cl = _c(c)
    if not is_new_db(cl) or not rows:
        return 0
    _platform, brand = _split(key)
    store = _brand_store(brand, cl)
    acc = _account_id(key, cl)
    ids = {
        "workspace_id": str(store["workspace_id"]),
        "store_id": str(store["id"]),
        "ad_account_id": acc,
    }
    span = {"window_from": window_from.isoformat(), "window_to": window_to.isoformat()}
    kept = [{**r, **ids, **span} for r in rows if r.get("campaign_id")]
    for i in range(0, len(kept), 500):
        cl.upsert(
            "ads_audience",
            kept[i : i + 500],
            on_conflict="ad_account_id,window_to,campaign_id,split,segment",
        )
    old = (window_to - timedelta(days=AUDIENCE_KEEP_DAYS)).isoformat()
    cl.delete_returning(
        "ads_audience", [("ad_account_id", f"eq.{acc}"), ("window_to", f"lt.{old}")]
    )
    return len(kept)


def audience_rows(key: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """The account's newest audience read (empty on the old database or before the first read)."""
    cl = _c(c)
    if not is_new_db(cl):
        return []
    acc = _account_id(key, cl)
    newest = cl.select(
        "ads_audience",
        [("select", "window_to"), ("ad_account_id", f"eq.{acc}"), ("order", "window_to.desc")],
        limit=1,
    ).rows
    if not newest:
        return []
    return _all(
        cl,
        "ads_audience",
        [
            (
                "select",
                "window_from,window_to,campaign_id,campaign_name,split,segment,spend,impressions,"
                "link_clicks,purchases,purchase_value",
            ),
            ("ad_account_id", f"eq.{acc}"),
            ("window_to", f"eq.{newest[0]['window_to']}"),
        ],
    )


def keeps_ad_media(c: SupabaseClient | None = None) -> bool:
    """Whether this database keeps the ads' pictures (the new one; the old one has no table)."""
    return is_new_db(_c(c))


def ad_media(key: str, c: SupabaseClient | None = None) -> dict[str, list[dict[str, Any]]]:
    """Ads > Checks (point 7, 12 Dec 2026): {ad id: [{kind, media_key, width, height}]} for every ad
    whose pictures are read (kind "none": shown from an existing post). Empty on the old database;
    raises SupabaseError("schema_missing") until ads_media.sql is run."""
    cl = _c(c)
    if not is_new_db(cl):
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    for r in _all(
        cl,
        "ads_ad_media",
        [
            ("select", "ad_id,media_key,kind,width,height"),
            ("ad_account_id", f"eq.{_account_id(key, cl)}"),
        ],
    ):
        out.setdefault(str(r["ad_id"]), []).append(r)
    return out


def save_ad_media(key: str, rows: list[dict[str, Any]], c: SupabaseClient | None = None) -> int:
    """Store the pictures of the ads just read (ad_id, media_key, kind, width, height); the same ad
    and picture read again replaces its row. Returns the rows stored."""
    cl = _c(c)
    if not is_new_db(cl) or not rows:
        return 0
    _platform, brand = _split(key)
    store = _brand_store(brand, cl)
    ids = {
        "workspace_id": str(store["workspace_id"]),
        "store_id": str(store["id"]),
        "ad_account_id": _account_id(key, cl),
    }
    kept = [{**r, **ids} for r in rows if r.get("ad_id")]
    for i in range(0, len(kept), 500):
        cl.upsert("ads_ad_media", kept[i : i + 500], on_conflict="ad_account_id,ad_id,media_key")
    return len(kept)


def replace_ad_media(
    key: str, ad_id: str, rows: list[dict[str, Any]], c: SupabaseClient | None = None
) -> int:
    """Store one ad's pictures read again (Ads > Checks' "Read again now"), then remove its saved
    pictures that are no longer used, so a picture the team swapped out no longer counts. Saving
    first means a failed save never leaves the ad with no pictures. Returns the rows stored."""
    cl = _c(c)
    if not is_new_db(cl):
        return 0
    stored = save_ad_media(key, rows, cl)
    kept = ",".join(f'"{r["media_key"]}"' for r in rows if r.get("ad_id") == ad_id)
    if not kept:  # nothing read for the ad: keep what is saved rather than leave it empty
        return stored
    cl.delete_returning(
        "ads_ad_media",
        [
            ("ad_account_id", f"eq.{_account_id(key, cl)}"),
            ("ad_id", f"eq.{ad_id}"),
            ("media_key", f"not.in.({kept})"),
        ],
    )
    return stored


def replace_daily(
    key: str, since: date, until: date, rows: list[dict[str, Any]], c: SupabaseClient | None = None
) -> int:
    """Replace the account's daily rows for since..until (one transaction). Returns the rows
    written."""
    cl = _c(c)
    span = {"p_from": since.isoformat(), "p_to": until.isoformat(), "p_rows": rows}
    if is_new_db(cl):
        n = cl.rpc("ads_replace_daily", {"p_account": _account_id(key, cl), **span})
    else:
        n = cl.rpc("replace_daily", {"p_key": key, **span})
    return int(n or 0)


# ------------------------------------------------------------------ structure for the page (kept a
# few minutes)
_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_lock = threading.Lock()


def structure(key: str, c: SupabaseClient | None = None, *, fresh: bool = False) -> dict[str, Any]:
    """The account's campaigns, ad sets and ads ({campaigns, ad_sets, ads} lists), kept
    STRUCTURE_SECONDS."""
    with _lock:
        hit = _cache.get(key)
        if hit and not fresh and time.monotonic() - hit[0] < STRUCTURE_SECONDS:
            return hit[1]
    cl = _c(c)
    if is_new_db(cl):
        out = _n_structure(key, cl)
    else:
        queries = {
            "campaigns": [
                ("select", "id,name,objective,status,daily_budget,budget_changed_at"),
                ("account_key", f"eq.{key}"),
            ],
            "ad_sets": [
                ("select", "id,campaign_id,name,status,daily_budget"),
                ("account_key", f"eq.{key}"),
            ],
            "ads": [
                (
                    "select",
                    "id,campaign_id,ad_set_id,name,status,created_time,post_id,format,"
                    "video_length_s,lt_spend,lt_purchases,lt_value",
                ),
                ("account_key", f"eq.{key}"),
            ],
        }
        # The three lists at the same time (each round trip costs 0.3 to 0.9 s).
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = {t: pool.submit(_all, cl, t, q) for t, q in queries.items()}
            out = {t: f.result() for t, f in futures.items()}
    with _lock:
        _cache[key] = (time.monotonic(), out)
    return out


def forget(key: str | None = None) -> None:
    """Drop the kept structure (after a sync or a change of rules), for one account or all, and
    every kept row and answer."""
    with _lock:
        if key is None:
            _cache.clear()
            _ids.clear()
            _stores.clear()
        else:
            _cache.pop(key, None)
    _changed()


# ------------------------------------------------------------------ report functions (added up in
# the database)
def account_days(
    key: str, since: date, until: date, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """Per day totals of the account in US dollars, oldest first; a day without spend has no row."""
    cl = _c(c)
    span = {"p_from": since.isoformat(), "p_to": until.isoformat()}
    if is_new_db(cl):
        return list(cl.rpc("ads_account_days", {"p_account": _account_id(key, cl), **span}) or [])
    return list(cl.rpc("account_days", {"p_key": key, **span}) or [])


def ad_windows(
    key: str,
    since: date,
    until: date,
    prev_from: date,
    prev_to: date,
    c: SupabaseClient | None = None,
) -> list[dict[str, Any]]:
    """Per ad totals in US dollars for the windows cur, prev, d3, d7 and d14 (see 115_ads.sql)."""
    cl = _c(c)
    span = {
        "p_from": since.isoformat(),
        "p_to": until.isoformat(),
        "p_prev_from": prev_from.isoformat(),
        "p_prev_to": prev_to.isoformat(),
    }
    if is_new_db(cl):
        return list(cl.rpc("ads_ad_windows", {"p_account": _account_id(key, cl), **span}) or [])
    return list(cl.rpc("ad_windows", {"p_key": key, **span}) or [])


def store_days(
    store: str, tz: str, since: date, until: date, bulk_min: float, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """Store orders and sales per store-local day (cro.orders; flowmerce.shop_order on the new
    database), with bulk orders counted apart."""
    cl = _c(c)
    return list(
        cl.rpc(
            "ads_store_days" if is_new_db(cl) else "store_days",
            {
                "p_store": store,
                "p_tz": tz,
                "p_from": since.isoformat(),
                "p_to": until.isoformat(),
                "p_bulk_min": bulk_min,
            },
        )
        or []
    )


def latest_day(key: str, c: SupabaseClient | None = None) -> date | None:
    """The newest account day with saved figures, or None before the first read."""

    def read() -> date | None:
        cl = _c(c)
        if is_new_db(cl):
            params = [
                ("select", "day"),
                ("level", "eq.account"),
                ("entity_id", f"eq.{_account_id(key, cl)}"),
                ("order", "day.desc"),
            ]
            rows = cl.select("ads_daily", params, limit=1).rows
        else:
            params = [("select", "day"), ("account_key", f"eq.{key}"), ("order", "day.desc")]
            rows = cl.select("daily", params, limit=1).rows
        return date.fromisoformat(str(rows[0]["day"])) if rows else None

    return _small_read(("latest", key), c, read)


def fx_rate(currency: str, on: date, c: SupabaseClient | None = None) -> float:
    """Units of `currency` for one US dollar on a day (1 for USD)."""
    if currency == "USD":
        return 1.0

    def read() -> float:
        cl = _c(c)
        rows = cl.select(
            *_fx_query(cl, currency, "rate", [("valid_from", f"lte.{on.isoformat()}")]), limit=1
        ).rows
        return float(rows[0]["rate"]) if rows else 1.0

    return _small_read(("fx", currency, on), c, read)


def per_dollar(currency: str, on: date) -> float | None:
    """Units of `currency` for one US dollar on a day, from Ads > Rules, for pages that show a
    second currency (Ads' "$ (₹)" figures, Creative in dollars). None when no rate is set (fx_rate
    answers 1) or it cannot be read (logged), so the caller keeps its own figures."""
    try:
        rate = fx_rate(currency, on)
    except SupabaseError as e:
        log.warning("Ads: %s rate not read (%s)", currency, e.state)
        return None
    return rate if rate > 1 else None


def fx_since(currency: str, c: SupabaseClient | None = None) -> str | None:
    """The day the current rate started."""

    def read() -> str | None:
        cl = _c(c)
        rows = cl.select(*_fx_query(cl, currency, "valid_from", []), limit=1).rows
        return str(rows[0]["valid_from"]) if rows else None

    return _small_read(("fx_since", currency), c, read)


def _fx_query(
    c: SupabaseClient, currency: str, column: str, extra: list[tuple[str, str]]
) -> tuple[str, list[tuple[str, str]]]:
    """The table and filters of the newest rate for `currency` (fx_rate USD -> currency on the
    new database)."""
    if is_new_db(c):
        return "fx_rate", [
            ("select", column),
            ("workspace_id", f"eq.{_workspace_id(c)}"),
            ("from_currency", "eq.USD"),
            ("to_currency", f"eq.{currency}"),
            *extra,
            ("order", "valid_from.desc"),
        ]
    return "fx_rates", [
        ("select", column),
        ("currency", f"eq.{currency}"),
        *extra,
        ("order", "valid_from.desc"),
    ]


def set_fx_rate(
    currency: str, on: date, rate: float, by: str, c: SupabaseClient | None = None
) -> None:
    """A new rate from `on` on (replacing one set earlier the same day). Earlier days keep their
    rate."""
    cl = _c(c)
    if is_new_db(cl):
        cl.upsert(
            "fx_rate",
            [
                {
                    "workspace_id": _workspace_id(cl),
                    "from_currency": "USD",
                    "to_currency": currency,
                    "valid_from": on.isoformat(),
                    "rate": rate,
                    "note": f"Set by {by}"[:200],  # created_by is a user id in the new design
                }
            ],
            on_conflict="workspace_id,from_currency,to_currency,valid_from",
        )
    else:
        cl.upsert(
            "fx_rates",
            [{"currency": currency, "valid_from": on.isoformat(), "rate": rate, "set_by": by}],
            on_conflict="currency,valid_from",
        )
    _changed()


# ------------------------------------------------------------------ rules and actions
def rules(brand: str, c: SupabaseClient | None = None) -> dict[str, Any]:
    """The values the team changed for the brand ({} when none), kept (KEEP_SECONDS)."""
    return dict(_small_read(("rules", brand), c, lambda: rules_as_saved(brand, c)))


def rules_as_saved(brand: str, c: SupabaseClient | None = None) -> dict[str, Any]:
    """The brand's changed values read from the database now (a save builds on these)."""
    cl = _c(c)
    if is_new_db(cl):
        rows = cl.select(
            "setting",
            [
                ("select", "value"),
                ("store_id", f"eq.{_brand_store(brand, cl)['id']}"),
                ("key", f"eq.{RULES_KEY}"),
            ],
            limit=1,
        ).rows
        value = rows[0].get("value") if rows else None
        return dict(value) if isinstance(value, dict) else {}
    rows = cl.select("rules", [("select", "rules"), ("brand", f"eq.{brand}")], limit=1).rows
    return dict(rows[0]["rules"]) if rows else {}


def save_rules(
    brand: str, values: dict[str, Any], by: str, c: SupabaseClient | None = None
) -> None:
    """Store the brand's changed values (the whole set)."""
    cl = _c(c)
    if is_new_db(cl):
        _n_save_rules(brand, values, cl)
    else:
        cl.upsert(
            "rules",
            [{"brand": brand, "rules": values, "updated_by": by, "updated_at": _now()}],
            on_conflict="brand",
        )
    _changed()


def action_marks(brand: str, c: SupabaseClient | None = None) -> dict[str, dict[str, Any]]:
    """{action id: {status, reason, look_again, updated_at, updated_by}} for the brand (Ads > Today
    and the "fixed" marks of Ads > Checks). Every
    column is read, so the marks still read before new-database-sql/ads_today.sql adds the reason
    and the look-again day: they are then None."""
    cl = _c(c)
    if is_new_db(cl):
        where = ("store_id", f"eq.{_brand_store(brand, cl)['id']}")
        rows = _all(cl, "ads_action_status", [("select", "*"), where])
    else:
        rows = _all(cl, "action_status", [("select", "*"), ("brand", f"eq.{brand}")])
    return {
        r["action_id"]: {
            k: r.get(k) for k in ("status", "reason", "look_again", "updated_at", "updated_by")
        }
        for r in rows
    }


def action_status(brand: str, c: SupabaseClient | None = None) -> dict[str, str]:
    """{action id: 'done' | 'skipped'} for the brand."""
    cl = _c(c)
    if is_new_db(cl):
        rows = _all(
            cl,
            "ads_action_status",
            [("select", "action_id,status"), ("store_id", f"eq.{_brand_store(brand, cl)['id']}")],
        )
    else:
        rows = _all(cl, "action_status", [("select", "action_id,status"), ("brand", f"eq.{brand}")])
    return {r["action_id"]: r["status"] for r in rows}


def set_action_status(
    brand: str, action: dict[str, Any], status: str, by: str, c: SupabaseClient | None = None
) -> None:
    """Mark a suggestion done, skipped or open again, and add the change to the history. Ads >
    Today also gives a reason and a look-again day (MARK_EXTRAS), saved on the new database only."""
    cl = _c(c)
    if is_new_db(cl):
        _n_set_action_status(brand, action, status, by, cl)
        _changed()
        return
    if _mark_extras(action):
        # Not "schema_missing": the routes would replace this with advice about the Ads tables.
        raise SupabaseError(
            "not_configured", "Ads > Today saves its marks on the new database only."
        )
    if status == "open":
        cl.rpc("reopen_action", {"p_brand": brand, "p_action_id": action["id"]})
    else:
        cl.upsert(
            "action_status",
            [
                {
                    "brand": brand,
                    "action_id": action["id"],
                    "status": status,
                    "updated_by": by,
                    "updated_at": _now(),
                }
            ],
            on_conflict="brand,action_id",
        )
    cl.insert(
        "action_history",
        {
            "brand": brand,
            "action_id": action["id"],
            "title": action.get("title", ""),
            "grp": action.get("group", ""),
            "status": status,
            "by_user": by,
        },
    )
    _changed()


def action_history(
    brand: str, limit: int = 30, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """The brand's latest marks, newest first."""
    cl = _c(c)
    if is_new_db(cl):
        table, where = "ads_action_history", ("store_id", f"eq.{_brand_store(brand, cl)['id']}")
    else:
        table, where = "action_history", ("brand", f"eq.{brand}")
    return cl.select(
        table,
        # Every column: Ads > Today also shows the reason, once ads_today.sql has added it.
        [("select", "*"), where, ("order", "at.desc")],
        limit=limit,
    ).rows


# ------------------------------------------------------------------ Google Ads (117_ads_google.sql)
def save_g_campaigns(rows: list[dict[str, Any]], c: SupabaseClient | None = None) -> None:
    """Upsert Google campaigns, 500 per request."""
    cl = _c(c)
    for i in range(0, len(rows), 500):
        batch = rows[i : i + 500]
        if is_new_db(cl):
            account_id = _account_id(str(batch[0]["account_key"]), cl)
            cl.rpc("ads_save_campaigns", {"p_account": account_id, "p_rows": batch})
        else:
            cl.upsert("g_campaigns", batch, on_conflict="id")
    _changed()


def g_replace(
    key: str,
    kind: str,
    since: date,
    until: date,
    rows: list[dict[str, Any]],
    c: SupabaseClient | None = None,
) -> int:
    """Replace one kind's Google rows of the account for since..until (one transaction)."""
    cl = _c(c)
    span = {"p_kind": kind, "p_from": since.isoformat(), "p_to": until.isoformat(), "p_rows": rows}
    if is_new_db(cl):
        n = cl.rpc("ads_g_replace", {"p_account": _account_id(key, cl), **span})
    else:
        n = cl.rpc("g_replace", {"p_key": key, **span})
    return int(n or 0)


def g_campaigns(key: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """The account's Google campaigns (kept SMALL_SECONDS)."""

    def read() -> list[dict[str, Any]]:
        cl = _c(c)
        if is_new_db(cl):
            rows = _all(
                cl,
                "ads_campaign",
                [
                    ("select", "external_id,name,channel,status,daily_budget,bid_strategy"),
                    ("ad_account_id", f"eq.{_account_id(key, cl)}"),
                ],
            )
            return [
                {
                    "id": str(r["external_id"]),
                    "name": r.get("name") or "",
                    "channel": r.get("channel") or "",
                    "status": r.get("status") or "",
                    "daily_budget": r.get("daily_budget"),
                    "bid_strategy": r.get("bid_strategy"),
                }
                for r in rows
            ]
        return _all(
            cl,
            "g_campaigns",
            [
                ("select", "id,name,channel,status,daily_budget,bid_strategy"),
                ("account_key", f"eq.{key}"),
            ],
        )

    return _small_read(("g_campaigns", key), c, read)


def g_days(
    key: str, since: date, until: date, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """Per day totals of the Google account in US dollars, oldest first."""
    cl = _c(c)
    span = {"p_from": since.isoformat(), "p_to": until.isoformat()}
    if is_new_db(cl):
        return list(cl.rpc("ads_g_days", {"p_account": _account_id(key, cl), **span}) or [])
    return list(cl.rpc("g_days", {"p_key": key, **span}) or [])


def g_sum(
    key: str, kind: str, since: date, until: date, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """Per item totals of one kind (campaign, group, term, keyword, product) in US dollars."""
    cl = _c(c)
    span = {"p_kind": kind, "p_from": since.isoformat(), "p_to": until.isoformat()}
    if is_new_db(cl):
        return list(cl.rpc("ads_g_sum", {"p_account": _account_id(key, cl), **span}) or [])
    return list(cl.rpc("g_sum", {"p_key": key, **span}) or [])


# The lines, pictures and videos of the Google ads (google_assets.py,
# new-database-sql/ads_google_assets.sql). New database only; only the newest read is kept.
GOOGLE_LINE_FIELDS = (
    "window_from,window_to,campaign_id,campaign_name,channel,group_id,group_name,strength,slot,"
    "asset_id,words,link,by_google,spend,impressions,clicks,purchases,purchase_value"
)


def google_lines_saved(key: str, window_to: date, c: SupabaseClient | None = None) -> bool:
    """Whether the account's lines up to `window_to` are saved (True on the old database, so
    nothing is read for it)."""
    cl = _c(c)
    if not is_new_db(cl):
        return True
    account_is = ("ad_account_id", f"eq.{_account_id(key, cl)}")
    day_is = ("window_to", f"eq.{window_to.isoformat()}")
    return bool(
        cl.select("ads_google_line", [("select", "slot"), account_is, day_is], limit=1).rows
    )


def save_google_lines(
    key: str,
    window_from: date,
    window_to: date,
    rows: list[dict[str, Any]],
    c: SupabaseClient | None = None,
) -> int:
    """Store one read and drop the ones before it. One request, so a read is there whole or not at
    all. Returns the rows stored; without rows the earlier read stays."""
    cl = _c(c)
    if not is_new_db(cl) or not rows:
        return 0
    store = _brand_store(_split(key)[1], cl)
    ids = {
        "workspace_id": str(store["workspace_id"]),
        "store_id": str(store["id"]),
        "ad_account_id": _account_id(key, cl),
        "window_from": window_from.isoformat(),
        "window_to": window_to.isoformat(),
    }
    cl.upsert(
        "ads_google_line",
        [{**r, **ids} for r in rows],
        on_conflict="ad_account_id,window_to,campaign_id,group_id,slot,asset_id",
    )
    cl.delete_returning(
        "ads_google_line",
        [
            ("ad_account_id", f"eq.{ids['ad_account_id']}"),
            ("window_to", f"lt.{ids['window_to']}"),
        ],
    )
    _changed()
    return len(rows)


def google_lines(key: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """The account's newest read of lines, most views first (empty on the old database and before
    the first read)."""

    def read() -> list[dict[str, Any]]:
        cl = _c(c)
        if not is_new_db(cl):
            return []
        rows = _all(
            cl,
            "ads_google_line",
            [
                ("select", GOOGLE_LINE_FIELDS),
                ("ad_account_id", f"eq.{_account_id(key, cl)}"),
                ("order", "window_to.desc,impressions.desc,group_id,slot,asset_id"),
            ],
        )
        return [r for r in rows if r["window_to"] == rows[0]["window_to"]]

    return _small_read(("g_lines", key), c, read)


def g_latest_day(key: str, c: SupabaseClient | None = None) -> date | None:
    """The newest Google account day with saved figures, or None before the first read."""

    def read() -> date | None:
        cl = _c(c)
        if is_new_db(cl):
            table, where = "ads_google_item_daily", ("ad_account_id", f"eq.{_account_id(key, cl)}")
        else:
            table, where = "g_daily", ("account_key", f"eq.{key}")
        rows = cl.select(
            table,
            [("select", "day"), where, ("kind", "eq.campaign"), ("order", "day.desc")],
            limit=1,
        ).rows
        return date.fromisoformat(str(rows[0]["day"])) if rows else None

    return _small_read(("g_latest", key), c, read)


# ================================================================================== new database
# (SHIPPING_SCHEMA=flowmerce). Everything below translates between the new design and the row
# shapes above; it is only reached when the client's schema is `flowmerce`.
PROVIDER = {"meta": "meta_ads", "google": "google_ads"}  # connection.provider_code, sync_run.source
SYNC_STREAM = "ads.daily"  # sync_run.stream of an Ads sync (see ads_begin_sync)
RULES_KEY = "ads_rules"  # flowmerce.setting key of the team's changed values (one row per store)
# Meta's numbered account states, as text for ads_account.status
META_ACCOUNT_STATUS = {
    1: "active",
    2: "disabled",
    3: "unsettled",
    7: "pending_risk_review",
    8: "pending_settlement",
    9: "in_grace_period",
    100: "pending_closure",
    101: "closed",
    201: "any_active",
    202: "any_closed",
}
STRUCTURE_FUNCTIONS = {
    "campaigns": "ads_save_campaigns",
    "ad_sets": "ads_save_groups",
    "ads": "ads_save_ads",
}
N_ACCOUNT_COLUMNS = (
    "id,external_id,name,currency,timezone,status,last_full_at,first_day,synced_at,"
    "connection(token_expires_at)"
)

_stores: dict[str, dict[str, Any]] = {}  # store code -> flowmerce.store row
_ids: dict[str, str] = {}  # account key ('meta:ridhi') -> ads_account id


def _brand_store(brand: str, c: SupabaseClient) -> dict[str, Any]:
    """The brand's flowmerce.store row (id, workspace_id), kept for the life of the process."""
    code = BRAND_STORE.get(brand)
    if code is None:
        raise SupabaseError("bad_request", f"Unknown brand {brand!r}.")
    hit = _stores.get(code)
    if hit is not None:
        return hit
    rows = c.select(
        "store", [("select", "id,workspace_id,code"), ("code", f"eq.{code}")], limit=1
    ).rows
    if not rows:
        raise SupabaseError(
            "not_found", f"Store {code} is not set up in the new database (flowmerce.store)."
        )
    _stores[code] = rows[0]
    return rows[0]


def store_of(brand: str, c: SupabaseClient) -> dict[str, Any]:
    """The brand's flowmerce.store row (id, workspace_id, code) on the new database (Creative)."""
    return _brand_store(brand, c)


def read_all(c: SupabaseClient, table: str, params: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Every row of a select, 1,000 at a time (Creative)."""
    return _all(c, table, params)


def _workspace_id(c: SupabaseClient) -> str:
    """The workspace both stores belong to (the rupee rate is kept per workspace)."""
    return str(_brand_store("ridhi", c)["workspace_id"])


def _split(key: str) -> tuple[str, str]:
    """'meta:ridhi' -> ('meta', 'ridhi')."""
    platform, _, brand = key.partition(":")
    return platform, brand


def _account_id(key: str, c: SupabaseClient) -> str:
    """The ads_account id of an account key, kept for the life of the process. Raises
    SupabaseError 'not_found' before the account's first sync."""
    hit = _ids.get(key)
    if hit is not None:
        return hit
    platform, brand = _split(key)
    rows = c.select(
        "ads_account",
        [
            ("select", "id"),
            ("platform", f"eq.{platform}"),
            ("store_id", f"eq.{_brand_store(brand, c)['id']}"),
        ],
        limit=1,
    ).rows
    if not rows:
        raise SupabaseError("not_found", f"The {key} ad account has not been read yet.")
    _ids[key] = str(rows[0]["id"])
    return _ids[key]


def _n_account(key: str, c: SupabaseClient) -> dict[str, Any] | None:
    """The account in the old ads.accounts shape: ads_account, its connection's sign-in expiry, and
    the sync state from its latest sync_run rows (a running one is the lock)."""
    platform, brand = _split(key)
    store = _brand_store(brand, c)
    rows = c.select(
        "ads_account",
        [
            ("select", N_ACCOUNT_COLUMNS),
            ("platform", f"eq.{platform}"),
            ("store_id", f"eq.{store['id']}"),
        ],
        limit=1,
    ).rows
    if not rows:
        return None
    a = rows[0]
    _ids[key] = str(a["id"])
    runs = c.select(
        "sync_run",
        [
            ("select", "status,started_at,finished_at,error"),
            ("store_id", f"eq.{store['id']}"),
            ("source", f"eq.{PROVIDER.get(platform, platform)}"),
            ("stream", f"eq.{SYNC_STREAM}"),
            ("order", "started_at.desc"),
        ],
        limit=5,
    ).rows
    running = next((r for r in runs if r.get("status") == "running"), None)
    done = next((r for r in runs if r.get("status") in ("ok", "partial", "failed")), None)
    conn = a.get("connection") or {}
    return {
        "key": key,
        "brand": brand,
        "platform": platform,
        "external_id": a.get("external_id"),
        "name": a.get("name") or "",
        "currency": a.get("currency") or "USD",
        "timezone": a.get("timezone") or "UTC",
        "account_status": a.get("status"),
        "token_expires_at": conn.get("token_expires_at"),
        "running_since": running.get("started_at") if running else None,
        "last_run_at": (done.get("finished_at") or done.get("started_at")) if done else None,
        # When the last finished read started: a Checks problem marked fixed before it and still
        # found by it comes back (check_fixes.outlived).
        "last_read_from": _read_from(runs),
        "last_status": None if not done else "ok" if done.get("status") == "ok" else "failed",
        "last_error": done.get("error") if done else None,
        "last_full_at": a.get("last_full_at"),
        "first_day": a.get("first_day"),
        "updated_at": a.get("synced_at"),
    }


def _read_from(runs: list[dict[str, Any]]) -> str | None:
    """When the newest Meta read that worked (in full or in part) started; `runs` newest first. A
    failed or running read has not given fresh ads yet."""
    good = next((r for r in runs if r.get("status") in ("ok", "partial")), None)
    return good.get("started_at") if good else None


def _account_status(value: Any) -> str:
    if value is None:
        return "unknown"
    try:
        return META_ACCOUNT_STATUS.get(int(value), str(value))
    except TypeError, ValueError:
        return str(value)


def _n_save_account(row: dict[str, Any], c: SupabaseClient) -> None:
    """The account on ads_account (by platform and its own id), and its sign-in on a `connection`
    row (where the new design keeps a token's expiry; the token itself stays in .env)."""
    platform, brand = str(row["platform"]), str(row["brand"])
    store = _brand_store(brand, c)
    ids = {"workspace_id": str(store["workspace_id"]), "store_id": str(store["id"])}
    now = _now()
    secret = (
        f"{brand.upper()}_META_ACCESS_TOKEN" if platform == "meta" else "GOOGLE_ADS_REFRESH_TOKEN"
    )
    conn = c.upsert_returning(
        "connection",
        [
            {
                **ids,
                "provider_code": PROVIDER.get(platform, platform),
                "account_ref": str(row["external_id"]),
                "display_name": (str(row.get("name") or "") or str(row["external_id"]))[:200],
                "auth_type": "oauth2",
                "secret_name": secret,  # the name of the setting in .env, not the token
                # Not sent when the check failed: the saved expiry stays (meta.TokenInfo.known).
                **(
                    {"token_expires_at": row["token_expires_at"]}
                    if "token_expires_at" in row
                    else {}
                ),
                "updated_at": now,
            }
        ],
        on_conflict="store_id,provider_code,account_ref",
    )
    saved = c.upsert_returning(
        "ads_account",
        [
            {
                **ids,
                "connection_id": conn[0]["id"] if conn else None,
                "platform": platform,
                "external_id": str(row["external_id"]),
                "name": str(row.get("name") or ""),
                "currency": str(row.get("currency") or "USD"),
                "timezone": str(row.get("timezone") or "UTC"),
                "status": _account_status(row.get("account_status")),
                "synced_at": now,
            }
        ],
        on_conflict="platform,external_id",
    )
    if saved:
        _ids[str(row["key"])] = str(saved[0]["id"])


def _n_save_structure(table: str, rows: list[dict[str, Any]], c: SupabaseClient) -> None:
    """Campaigns, ad sets or ads through ads_save_campaigns / ads_save_groups / ads_save_ads,
    which find the parent rows by Meta's ids."""
    fn = STRUCTURE_FUNCTIONS[table]
    for i in range(0, len(rows), 500):
        batch = rows[i : i + 500]
        account_id = _account_id(str(batch[0]["account_key"]), c)
        c.rpc(fn, {"p_account": account_id, "p_rows": batch})


def _n_structure(key: str, c: SupabaseClient) -> dict[str, Any]:
    """Campaigns, ad sets and ads in the old shapes (Meta's ids). One ad account per store and
    platform, so ad sets and ads are found by store and platform."""
    account_id = _account_id(key, c)
    platform, brand = _split(key)
    mine = [("store_id", f"eq.{_brand_store(brand, c)['id']}"), ("platform", f"eq.{platform}")]
    queries = {
        "campaigns": (
            "ads_campaign",
            [
                (
                    "select",
                    "external_id,name,objective,status,daily_budget,lifetime_budget,"
                    "budget_changed_at",
                ),
                ("ad_account_id", f"eq.{account_id}"),
            ],
        ),
        "ad_sets": (
            "ads_group",
            [("select", "external_id,name,status,daily_budget,ads_campaign(external_id)"), *mine],
        ),
        "ads": (
            "ads_ad",
            [
                (
                    "select",
                    "external_id,name,status,src_created_at,post_id,lt_spend,lt_purchases,lt_value,"
                    "ads_group(external_id,ads_campaign(external_id)),"
                    "ads_creative(external_id,format,video_seconds,primary_text,headline)",
                ),
                *mine,
            ],
        ),
    }
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {name: pool.submit(_all, c, t, q) for name, (t, q) in queries.items()}
        raw = {name: f.result() for name, f in futures.items()}
    campaigns = [
        {
            "id": str(r["external_id"]),
            "name": r.get("name") or "",
            "objective": r.get("objective"),
            "status": r.get("status") or "",
            "daily_budget": r.get("daily_budget"),
            "lifetime_budget": r.get("lifetime_budget"),
            "budget_changed_at": r.get("budget_changed_at"),
        }
        for r in raw["campaigns"]
    ]
    ad_sets = [
        {
            "id": str(r["external_id"]),
            "campaign_id": str((r.get("ads_campaign") or {}).get("external_id") or ""),
            "name": r.get("name") or "",
            "status": r.get("status") or "",
            "daily_budget": r.get("daily_budget"),
        }
        for r in raw["ad_sets"]
    ]
    ads = []
    for r in raw["ads"]:
        group = r.get("ads_group") or {}
        creative = r.get("ads_creative") or {}
        ads.append(
            {
                "id": str(r["external_id"]),
                "campaign_id": str((group.get("ads_campaign") or {}).get("external_id") or ""),
                "ad_set_id": str(group.get("external_id") or ""),
                "name": r.get("name") or "",
                "status": r.get("status") or "",
                "created_time": r.get("src_created_at"),
                "post_id": r.get("post_id"),
                # Meta's creative id, so the sync can tell a changed creative (light_ads).
                "creative_id": creative.get("external_id"),
                "format": creative.get("format") or "image",
                "video_length_s": creative.get("video_seconds"),
                # The ad's own words, for the old-sale-text check on Today (owner, 9 Dec 2026).
                "primary_text": creative.get("primary_text") or "",
                "headline": creative.get("headline") or "",
                "lt_spend": r.get("lt_spend"),
                "lt_purchases": r.get("lt_purchases"),
                "lt_value": r.get("lt_value"),
            }
        )
    return {"campaigns": campaigns, "ad_sets": ad_sets, "ads": ads}


def _n_save_rules(brand: str, values: dict[str, Any], c: SupabaseClient) -> None:
    """The brand's rules on its `setting` row. The row's unique key is an expression an upsert
    cannot name, so: update, else insert (and update if another process inserted first)."""
    store = _brand_store(brand, c)
    ids = {"workspace_id": str(store["workspace_id"]), "store_id": str(store["id"])}
    filters = [
        ("workspace_id", f"eq.{ids['workspace_id']}"),
        ("store_id", f"eq.{ids['store_id']}"),
        ("key", f"eq.{RULES_KEY}"),
    ]
    if c.update_returning("setting", filters, {"value": values}):
        return
    try:
        c.insert("setting", {**ids, "key": RULES_KEY, "value": values})
    except SupabaseError as e:
        if e.state != "conflict":
            raise
        c.update("setting", filters, {"value": values})


def _n_set_action_status(
    brand: str, action: dict[str, Any], status: str, by: str, c: SupabaseClient
) -> None:
    store = _brand_store(brand, c)
    ids = {"workspace_id": str(store["workspace_id"]), "store_id": str(store["id"])}
    if status == "open":
        c.delete_returning(
            "ads_action_status",
            [("store_id", f"eq.{ids['store_id']}"), ("action_id", f"eq.{action['id']}")],
        )
    else:
        row = {
            **ids,
            "action_id": action["id"],
            "status": status,
            "updated_by": by,
            "updated_at": _now(),
        }
        _n_save_mark(c, row, _mark_extras(action))
    c.insert(
        "ads_action_history",
        {
            **ids,
            "action_id": action["id"],
            "title": action.get("title", ""),
            "grp": action.get("group", ""),
            "status": status,
            "by_user": by,
            **_history_extras(action),
        },
    )


# Ads > Today's reason for a Dismiss and day for a Look again (new-database-sql/ads_today.sql).
# Today always gives both (None clears an old reason or day).
MARK_EXTRAS = ("reason", "look_again")
# PostgREST's and Postgres's codes for a column the table does not have (yet).
MISSING_COLUMN = ("PGRST204", "42703")
# One mark per card and store.
MARK_KEY = "store_id,action_id"


def _n_save_mark(c: SupabaseClient, row: dict[str, Any], extras: dict[str, Any]) -> None:
    """Upsert one mark. A mark from Actions or Diagnosis clears an older Today reason and day, so a
    Done there after a snooze on Today is not kept as a snooze. Before ads_today.sql has added
    those columns, such a mark is saved as before; Today's own marks need them and fail."""
    cleared = {k: None for k in MARK_EXTRAS}
    try:
        c.upsert("ads_action_status", [{**row, **cleared, **extras}], on_conflict=MARK_KEY)
    except SupabaseError as e:
        if extras or e.code not in MISSING_COLUMN:
            raise
        log.info("Ads mark %s saved without Today's columns (no ads_today.sql)", row["action_id"])
        c.upsert("ads_action_status", [row], on_conflict=MARK_KEY)


def _mark_extras(action: dict[str, Any]) -> dict[str, Any]:
    return {k: action[k] for k in MARK_EXTRAS if k in action}


def _history_extras(action: dict[str, Any]) -> dict[str, Any]:
    """The extras a history line names: only those with a value, since a new line starts empty.
    So an Undo on Today (no reason, no day) still writes its line before ads_today.sql is run
    (reviewer, 11 Dec 2026: it used to delete the mark, then fail on the line)."""
    return {k: v for k, v in _mark_extras(action).items() if v is not None}


# ------------------------------------------------------------ the live offer (Ads > Rules)
# Its table also has the old sale codes the deleted plan pages kept; only live_offer is read now.
OFFER_FACT_FIELDS = ("live_offer", "old_codes", "old_codes_work")


def offer_facts(brand: str, c: SupabaseClient | None = None) -> dict[str, Any]:
    """The brand's live offer facts (new-database-sql/ads_work_items.sql); every field None until
    someone saves the live offer on Ads > Rules."""
    cl = _c(c)
    if not is_new_db(cl):
        raise SupabaseError("schema_missing", "The live offer is kept only on the new database.")
    rows = _all(
        cl,
        "ads_offer_facts",
        [
            ("select", ",".join(OFFER_FACT_FIELDS) + ",updated_by,updated_at"),
            ("store_id", f"eq.{_brand_store(brand, cl)['id']}"),
        ],
    )
    empty: dict[str, Any] = dict.fromkeys((*OFFER_FACT_FIELDS, "updated_by", "updated_at"))
    return {**empty, **(rows[0] if rows else {})}


def claim_marks(brand: str, c: SupabaseClient | None = None) -> dict[str, Any]:
    """The brand's confirmed claims as stored ({claim key: true}; new-database-sql/ads_claims.sql),
    with who changed them last. SupabaseError("schema_missing") before that file is run."""
    cl = _c(c)
    if not is_new_db(cl):
        raise SupabaseError("schema_missing", "The claims list is kept only on the new database.")
    try:
        rows = _all(
            cl,
            "ads_offer_facts",
            [
                ("select", "claims,updated_by,updated_at"),
                ("store_id", f"eq.{_brand_store(brand, cl)['id']}"),
            ],
        )
    except SupabaseError as e:
        if e.code not in MISSING_COLUMN:
            raise
        raise SupabaseError("schema_missing", "Run new-database-sql/ads_claims.sql.") from e
    row = rows[0] if rows else {}
    return {
        "claims": row.get("claims") or {},
        "updated_by": row.get("updated_by"),
        "updated_at": row.get("updated_at"),
    }


def set_offer_facts(
    brand: str, changes: dict[str, Any], by: str, c: SupabaseClient | None = None
) -> dict[str, Any]:
    """Save the changed offer facts in one step; returns the stored row. Only the changed columns
    are sent."""
    cl = _c(c)
    if not is_new_db(cl):
        raise SupabaseError("schema_missing", "The live offer is kept only on the new database.")
    store = _brand_store(brand, cl)
    ids = {"workspace_id": str(store["workspace_id"]), "store_id": str(store["id"])}
    (saved,) = cl.upsert_returning(
        "ads_offer_facts",
        [{**ids, **changes, "updated_by": by, "updated_at": _now()}],
        on_conflict="store_id",
    )
    _changed()
    return saved


# ------------------------------------------------------------------ rules for specific ads
# new-database-sql/ads_ad_rules.sql (owner, 17 Dec 2026). PostgREST answers PGRST205 (or Postgres
# 42P01) for a table that is not there yet.
MISSING_TABLE = ("PGRST205", "42P01")
AD_RULE_FIELDS = (
    "id,name,scope_kind,scope_id,scope_label,numbers,conditions,action,note,enabled,"
    "updated_by,updated_at"
)


def ad_rules(brand: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """The brand's rules for specific ads as stored, oldest first. SupabaseError("schema_missing")
    before ads_ad_rules.sql is run."""
    cl = _c(c)
    if not is_new_db(cl):
        raise SupabaseError("schema_missing", "Rules for specific ads need the new database.")
    try:
        return _all(
            cl,
            "ads_ad_rule",
            [
                ("select", AD_RULE_FIELDS),
                ("store_id", f"eq.{_brand_store(brand, cl)['id']}"),
                ("order", "created_at.asc"),
            ],
        )
    except SupabaseError as e:
        raise _missing_rules_table(e) from e


def save_ad_rule(
    brand: str, rule_id: str | None, rule: dict[str, Any], by: str, c: SupabaseClient | None = None
) -> dict[str, Any] | None:
    """Add a rule (rule_id None) or change one of the brand's; returns the stored row, or None
    when the rule to change is not the brand's (deleted meanwhile)."""
    cl = _c(c)
    store = _brand_store(brand, cl)
    stamp = {"updated_by": by, "updated_at": _now()}
    try:
        if rule_id is None:
            ids = {"workspace_id": str(store["workspace_id"]), "store_id": str(store["id"])}
            row = {**ids, **rule, **stamp}
            saved: dict[str, Any] | None = cl.insert_returning("ads_ad_rule", row)
        else:
            rows = cl.update_returning(
                "ads_ad_rule",
                [("id", f"eq.{rule_id}"), ("store_id", f"eq.{store['id']}")],
                {**rule, **stamp},
            )
            saved = rows[0] if rows else None
    except SupabaseError as e:
        raise _missing_rules_table(e) from e
    _changed()
    return saved


def delete_ad_rule(
    brand: str, rule_id: str, c: SupabaseClient | None = None
) -> dict[str, Any] | None:
    """Delete one of the brand's rules; returns the deleted row, None when it was not there."""
    cl = _c(c)
    try:
        rows = cl.delete_returning(
            "ads_ad_rule",
            [("id", f"eq.{rule_id}"), ("store_id", f"eq.{_brand_store(brand, cl)['id']}")],
        )
    except SupabaseError as e:
        raise _missing_rules_table(e) from e
    _changed()
    return rows[0] if rows else None


def _missing_rules_table(e: SupabaseError) -> SupabaseError:
    if e.code in MISSING_TABLE:
        return SupabaseError("schema_missing", "Run new-database-sql/ads_ad_rules.sql.")
    return e

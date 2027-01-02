"""What the /creative page asks for: insights, concepts, briefs and tests.

Two sources, never mixed in one answer:
  * demo   fixed sample ads and findings, so the page can be built and reviewed before any ad
           account is connected. Every answer carries ``"source": "demo"``.
  * live   the Ads teammate's own sync tables in schema `ads` (``accounts``, ``ads``, ``daily``),
           read through Supabase. That sync is Meta-only today. It stores the ad's own headline,
           primary text and link once 120_creative_tags.sql has run; before that `by_hook` comes
           back empty rather than guessing from the ad's internal name, which is not real ad copy.

New database (SHIPPING_SCHEMA=flowmerce): the live rows come from the Ads module's new tables
(``ads_account``, ``ads_ad`` + ``ads_creative``, ``ads_daily`` at the ad level, Meta's ad ids as
``ad_id``), read page by page so a long period is not cut at Supabase's 1,000-row answer limit, and
concepts are kept in ``flowmerce.creative_concept`` (uuid ids). Google is still campaign-level only
there, as before, so the live rows are Meta's.

The AI step (Claude writing concepts and briefs from these findings) is deliberately not here yet:
the figures have to be right and checkable first. The brief template below is written by rule, not
by a model, so the page has something real to show in the meantime.
"""

from __future__ import annotations

import logging
import math
import re
import time
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any

from . import creative_groups, dollars, insights
from .brief_winners import MIN_PURCHASES
from .config import (
    BRAND_STORE,
    creative_config,
    faded_on,
    fix_ads_on,
    is_new_db,
    store_for,
    tag_details_on,
)

log = logging.getLogger(__name__)


def _side_by_side(*reads: Callable[[], Any]) -> list[Any]:
    """Independent reads at the same time; their answers in order (the first error is raised). One
    after another the 18 reads of the Creative figures took 12 s, side by side about 3 (measured
    22 Dec 2026). Each call has its own threads, so a read may itself read side by side."""
    with ThreadPoolExecutor(max_workers=len(reads)) as pool:
        return [f.result() for f in [pool.submit(r) for r in reads]]


class InputError(ValueError):
    """A value the caller sent that cannot be used (becomes HTTP 400)."""


def _range(days: int) -> tuple[date, date]:
    """The last `days` complete days, ending yesterday (today is still being restated)."""
    if days < 1 or days > 400:
        raise InputError("Choose between 1 and 400 days.")
    yesterday = datetime.now(UTC).date() - timedelta(days=1)
    return yesterday - timedelta(days=days - 1), yesterday


def _explicit_range(since: date, until: date) -> tuple[date, date]:
    """A caller-picked date range (the page's own calendar), checked the same way as `_range`.

    `until` is clamped to today rather than refused: a picker that lets today be the end of
    "custom range" would otherwise error on the one day people are most likely to pick. Today is
    allowed through (unlike `_range`'s rolling windows): the Ads sync already reads today's figures
    every run, so there is something real to show; the caller marks it "partial" rather than hiding
    it, since Meta can still revise today's numbers later.
    """
    today = datetime.now(UTC).date()
    if until > today:
        until = today
    if since > until:
        raise InputError("The start date must be on or before the end date.")
    if (until - since).days + 1 > 400:
        raise InputError("Choose a range of at most 400 days.")
    return since, until


# ------------------------------------------------------------------ demo ads
# Fixed sample rows in the shape of ads.v_ad_daily: one row per ad per day would be long, so each ad
# appears once with its totals, which the grouping treats identically.
#
# The copy matches what these stores actually sell and how their brand guide says they speak.
# Read on 2026-11-25: Ridhi has 1,045 products (196 tablecloths, 88 pillow covers, placemats,
# napkins, runners) and Cotton Print Club 493, and the brand guide sets US customers aged 35-70,
# promotions of "up to 40% off" and free standard shipping on all orders. The first samples written
# that day were Hindi copy about clothing with a 50% discount and a shipping threshold in rupees;
# Claude's first live answer correctly flagged all of it as breaking the guide.
_DEMO_ADS: list[dict[str, Any]] = [
    {
        "ad_id": "1", "platform": "meta", "ad_name": "Craft story · artisan hands",
        "ad_format": "video", "headline": "Hand block printed in Jaipur",
        "primary_text": "Watch how one tablecloth is printed, one carved block at a time.",
        "spend": 1240.0, "impressions": 184_000, "clicks": 3_128, "purchases": 48.0,
        "purchase_value": 7_680.0, "video_3s_views": 42_300, "video_thruplays": 9_800,
    },
    {
        "ad_id": "2", "platform": "meta", "ad_name": "Discount · up to 40 off",
        "ad_format": "image", "headline": "Up to 40% off",
        "primary_text": "Up to 40% off our hand block printed tablecloths. This week only.",
        "spend": 1480.0, "impressions": 221_000, "clicks": 2_652, "purchases": 31.0,
        "purchase_value": 4_200.0, "video_3s_views": 0, "video_thruplays": 0,
    },
    {
        "ad_id": "3", "platform": "meta", "ad_name": "Table styling · carousel",
        "ad_format": "carousel", "headline": "One cloth, four tables",
        "primary_text": "Watch how one tablecloth is styled, from breakfast to a dinner party.",
        "spend": 890.0, "impressions": 131_400, "clicks": 2_103, "purchases": 27.0,
        "purchase_value": 4_490.0, "video_3s_views": 0, "video_thruplays": 0,
    },
    {
        "ad_id": "4", "platform": "meta", "ad_name": "Customer review · UGC",
        "ad_format": "video", "headline": "What customers say",
        "primary_text": "Washed it for three months and the colour has not moved. Honestly.",
        "spend": 625.0, "impressions": 76_000, "clicks": 1_303, "purchases": 22.0,
        "purchase_value": 3_278.0, "video_3s_views": 19_400, "video_thruplays": 6_100,
    },
    {
        "ad_id": "5", "platform": "google", "ad_name": "Search · block print tablecloth",
        "ad_format": "rsa", "headline": "Hand Block Print Tablecloth",
        "primary_text": "Handmade cotton tablecloths with free shipping on every order.",
        "spend": 1890.0, "impressions": 141_300, "clicks": 4_521, "purchases": 61.0,
        "purchase_value": 9_760.0, "video_3s_views": 0, "video_thruplays": 0,
    },
    {
        "ad_id": "6", "platform": "meta", "ad_name": "New arrivals · too early",
        "ad_format": "image", "headline": "New this week",
        "primary_text": "New arrivals are here.",
        "spend": 42.0, "impressions": 4_100, "clicks": 38, "purchases": 0.0,
        "purchase_value": 0.0, "video_3s_views": 0, "video_thruplays": 0,
    },
]


AD_BASE_COLUMNS = "id,account_key,format,name,thumbnail_url,created_time,post_id"
AD_COPY_COLUMNS = "primary_text,headline,link_url"


PAGES_AT_ONCE = 4  # pages of one long read asked for together
PAGE_ROWS = 1000  # Supabase (PostgREST) returns at most this many rows per request
MAX_PAGES = 500


def select_all(client: Any, table: str, params: list[tuple[str, str]], order: str) -> list[Any]:
    """Every row a filter matches, read 1,000 at a time.

    Supabase caps one request at 1,000 rows whatever `limit` asks for, so a single read silently
    returned only the first 1,000 (on 2026-11-30 that cut Ridhi's 30 days of ad figures short).
    `order` names unique columns so the pages neither overlap nor skip rows.
    """
    out: list[Any] = []
    for page in range(MAX_PAGES):
        rows = list(
            client.select(
                table, [*params, ("order", order)], offset=page * PAGE_ROWS, limit=PAGE_ROWS
            ).rows
        )
        out.extend(rows)
        if len(rows) < PAGE_ROWS:
            break
    return out


def ad_details(
    ads: Any, key_list: str, since: date | None = None, ad_ids: list[str] | None = None
) -> dict[str, dict[str, Any]]:
    """ads.ads rows for some accounts, by ad id, with the ad's copy when the database has it; with
    `since`, only the ads made on that day or later, with `ad_ids` only those.

    The copy columns arrive with 120_creative_tags.sql. Before that file is run, asking for them is
    an error, so the read is repeated without them and the copy stays None (hooks then come back
    empty, as they did before).
    """
    from ..shipping.supabase import SupabaseError

    def read(columns: str) -> list[dict[str, Any]]:
        return select_all(
            ads,
            "ads",
            [
                ("select", columns),
                ("account_key", f"in.({key_list})"),
                *([("created_time", f"gte.{since.isoformat()}")] if since else []),
                *([("id", f"in.({','.join(ad_ids)})")] if ad_ids else []),
            ],
            "id.asc",
        )

    try:
        rows = read(f"{AD_BASE_COLUMNS},{AD_COPY_COLUMNS}")
    except SupabaseError as exc:
        if exc.state not in ("bad_request", "error"):
            raise
        log.info("Creative: ads.ads has no copy columns yet (run 120_creative_tags.sql).")
        rows = read(AD_BASE_COLUMNS)
    return {str(a["id"]): a for a in rows if a.get("id")}


def _rows(brand: str, since: date, until: date) -> tuple[list[dict[str, Any]], str, str]:
    """`_read_rows`, kept like an Ads page answer (ads.data.answer: 5 minutes, cleared by every Ads
    sync). It reads every ad and every ad-day of the period, and the Overview asks for it twice
    (insights and what wins): 1.5-4 s each on the hosted server (2 Dec 2026). Callers only read the
    rows (checked 2 Dec 2026), so one copy is shared. Tags, products and rules are not kept: they
    are read fresh, so a change to them shows at once."""
    from ..ads import data as ads_data

    return ads_data.answer(
        ("creative_rows", brand, since.isoformat(), until.isoformat()),
        lambda: _rows_shown(brand, since, until),
    )


def _rows_shown(brand: str, since: date, until: date) -> tuple[list[dict[str, Any]], str, str]:
    """`_read_rows`, in US dollars when CREATIVE_IN_DOLLARS is on (dollars.py)."""
    rows, source, currency = _read_rows(brand, since, until)
    convert = source == "live" and currency != dollars.USD
    per_dollar = dollars.rate(brand) if convert else None
    if per_dollar is None:
        return rows, source, currency
    return dollars.rows_in_dollars(rows, per_dollar), source, dollars.USD


def _read_rows(brand: str, since: date, until: date) -> tuple[list[dict[str, Any]], str, str]:
    """The ad-level rows one round of insights works from, where they came from, and their currency.

    Live rows are built from three of the Ads teammate's tables, none of which this module ever
    writes to: ``ads.accounts`` (one row per ad account, to find this brand's account keys, each
    one's platform, and the currency it reports spend in), ``ads.ads`` (the ad's format and name,
    synced once), and ``ads.daily`` (the figures for the period, one row per ad per day). There is
    no view joining them yet, so this builds the join itself, in memory, from a handful of small
    reads. A brand's accounts are assumed to share one currency (true today: one Meta account per
    brand); spend is not converted or added across currencies.
    """
    cfg = creative_config()
    if cfg.demo:
        return list(_DEMO_ADS), "demo", "USD"
    store_for(brand)  # raises for an unknown brand; the real tables key by brand text, not store id
    from ..ads.config import ads_client
    from ..shipping.supabase import SupabaseClient

    ads = ads_client()
    assert isinstance(ads, SupabaseClient)  # noqa: S101 - narrows the lazily built client
    if is_new_db(ads):
        return _n_rows(brand, since, until, ads)

    accounts = ads.select(
        "accounts", [("select", "key,platform,currency"), ("brand", f"eq.{brand}")], limit=50
    ).rows
    keys = [str(a["key"]) for a in accounts if a.get("key")]
    if not keys:
        return [], "live", "USD"
    platform_of = {str(a["key"]): str(a.get("platform") or "") for a in accounts}
    # ads.daily holds Meta's figures only (Google has its own tables), so the currency is the Meta
    # account's. Taking the first account instead showed Ridhi's rupees as dollars whenever Supabase
    # listed the Google (USD) account first.
    meta = [a for a in accounts if str(a.get("platform") or "") == "meta"] or accounts
    currency = str(meta[0].get("currency") or "USD").strip() or "USD"
    key_list = ",".join(keys)

    ad_info = ad_details(ads, key_list)

    daily_rows = select_all(
        ads,
        "daily",
        [
            (
                "select",
                "ad_id,account_key,day,spend,impressions,clicks,purchases,value,v3,plays,p25,p50,p75,"
                "p95",
            ),
            ("account_key", f"in.({key_list})"),
            ("day", f"gte.{since.isoformat()}"),
            ("day", f"lte.{until.isoformat()}"),
        ],
        "ad_id.asc,day.asc",
    )

    out: list[dict[str, Any]] = []
    for row in daily_rows:
        ad_id = str(row.get("ad_id") or "")
        info = ad_info.get(ad_id, {})
        # An ad with figures but no row in ads.ads was archived or deleted in Meta (the Ads sync
        # lists only current ads). Owner's choice: show only current ads, so leave its figures out.
        # When ads.ads gave nothing at all, keep every row rather than blank the page.
        if ad_info and not info:
            continue
        out.append(
            {
                "ad_id": ad_id,
                "day": row.get("day"),
                "platform": platform_of.get(str(row.get("account_key") or ""), ""),
                "ad_name": info.get("name") or (f"Ad {ad_id}" if not info else ""),
                "ad_format": info.get("format") or "",
                # The ad's own copy, synced by the Ads module once 120_creative_tags.sql has run;
                # None before that, and hooks then cannot be grouped.
                "headline": info.get("headline"),
                "primary_text": info.get("primary_text"),
                "link_url": info.get("link_url"),
                "thumbnail_url": info.get("thumbnail_url"),
                "post_id": info.get("post_id"),
                "spend": row.get("spend"),
                "impressions": row.get("impressions"),
                "clicks": row.get("clicks"),
                "purchases": row.get("purchases"),
                "purchase_value": row.get("value"),
                "video_3s_views": row.get("v3"),
                "video_plays": row.get("plays"),  # these five: see watch.py
                "video_p25": row.get("p25"),
                "video_p50": row.get("p50"),
                "video_p75": row.get("p75"),
                "video_p95": row.get("p95"),
                "video_thruplays": None,  # this older database never kept ThruPlays: no hold rate
            }
        )
    return out, "live", currency


def new_db_ads(
    ads: Any, store_id: str, since: date | None = None, ad_ids: list[str] | None = None
) -> list[dict[str, Any]]:
    """Every ad of a store on the new database (with `since`, only those made on that day or
    later; with `ad_ids`, only those of Meta's ids), each with its creative's format, picture, copy
    and link. The copy is filled by the Ads sync once new-database-sql/main_catch_up.sql has run;
    until then it is None. If the creative columns are missing the read is repeated with the format
    only.

    The whole list is kept like an Ads answer (5 minutes, cleared by every Ads sync, the only writer
    of these rows): the figures and the copies of a creative both need it. Callers only read it.
    """
    from ..ads import data as ads_data

    if since or ad_ids:
        return _read_new_db_ads(ads, store_id, since, ad_ids)
    return ads_data.answer(
        ("creative_every_ad", store_id), lambda: _read_new_db_ads(ads, store_id, None, None)
    )


def _read_new_db_ads(
    ads: Any, store_id: str, since: date | None, ad_ids: list[str] | None
) -> list[dict[str, Any]]:
    from ..ads.data import read_all
    from ..shipping.supabase import SupabaseError

    def read(creative: str) -> list[dict[str, Any]]:
        columns = f"id,external_id,name,src_created_at,post_id,ads_creative({creative})"
        made = [("src_created_at", f"gte.{since.isoformat()}")] if since else []
        if ad_ids:
            made.append(("external_id", f"in.({','.join(ad_ids)})"))
        return read_all(
            ads,
            "ads_ad",
            [("select", columns), ("store_id", f"eq.{store_id}"), *made, ("order", "id.asc")],
        )

    try:
        return read(f"format,thumbnail_url,video_seconds,{AD_COPY_COLUMNS}")
    except SupabaseError as exc:
        if exc.state not in ("bad_request", "error"):
            raise
        log.warning("Creative: ads_creative lacks the picture or copy columns; using format only.")
        return read("format")


def _every_page(client: Any, table: str, params: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Every row of a select: the first page says how many there are, then the others are read
    PAGES_AT_ONCE at a time. `params` order the rows by unique columns, so no page overlaps."""
    from ..ads.data import read_all

    def page(offset: int, count: bool = False) -> Any:
        return client.select(table, params, offset=offset, limit=PAGE_ROWS, count=count)

    first = page(0, count=True)
    rows = list(first.rows)
    if first.total is None and len(rows) == PAGE_ROWS:  # not told how many: ask page after page
        return read_all(client, table, params)
    offsets = range(PAGE_ROWS, first.total or 0, PAGE_ROWS)
    if not offsets:
        return rows
    with ThreadPoolExecutor(max_workers=PAGES_AT_ONCE) as pool:
        return rows + [row for p in pool.map(page, offsets) for row in p.rows]


def _n_rows(
    brand: str, since: date, until: date, ads: Any
) -> tuple[list[dict[str, Any]], str, str]:
    """`_rows` on the new database: the brand's ad accounts (by store), its ads with their
    creative's format, and the ad-level daily figures of the period, every page of them. The
    currency is the Meta account's (the ad-level rows are Meta's), else the first account's."""
    from ..ads.data import store_of

    store_id = str(store_of(brand, ads)["id"])
    accounts = ads.select(
        "ads_account",
        [("select", "id,platform,currency"), ("store_id", f"eq.{store_id}")],
        limit=50,
    ).rows
    if not accounts:
        return [], "live", "USD"
    meta = next((a for a in accounts if a.get("platform") == "meta"), accounts[0])
    currency = str(meta.get("currency") or "USD").strip() or "USD"

    figures = [
        (
            "select",
            "entity_id,day,platform,spend,impressions,clicks,purchases,purchase_value,"
            "video_3s_views,video_plays,video_p25,video_p50,video_p75,video_p95,video_thruplays,"
            # For Creative > My creatives (creators.py, owner 14 Dec 2026).
            "link_clicks,add_to_cart,video_watch_seconds",
        ),
        ("store_id", f"eq.{store_id}"),
        ("level", "eq.ad"),
        ("day", f"gte.{since.isoformat()}"),
        ("day", f"lte.{until.isoformat()}"),
        ("order", "day.asc,entity_id.asc"),
    ]
    every_ad, daily_rows = _side_by_side(
        lambda: new_db_ads(ads, store_id),
        lambda: _every_page(ads, "ads_daily", figures),
    )
    ad_info = {str(a["id"]): a for a in every_ad if a.get("id")}
    out: list[dict[str, Any]] = []
    for row in daily_rows:
        info = ad_info.get(str(row.get("entity_id") or ""), {})
        creative = info.get("ads_creative") or {}
        out.append(
            {
                "ad_id": str(info.get("external_id") or row.get("entity_id") or ""),
                "day": row.get("day"),
                "platform": str(row.get("platform") or ""),
                "ad_name": info.get("name") or "",
                "ad_format": creative.get("format") or "",
                "headline": creative.get("headline"),
                "primary_text": creative.get("primary_text"),
                "link_url": creative.get("link_url"),
                "thumbnail_url": creative.get("thumbnail_url"),
                "post_id": info.get("post_id"),
                "spend": row.get("spend"),
                "impressions": row.get("impressions"),
                "clicks": row.get("clicks"),
                "purchases": row.get("purchases"),
                "purchase_value": row.get("purchase_value"),
                "video_3s_views": row.get("video_3s_views"),
                "video_plays": row.get("video_plays"),
                "video_p25": row.get("video_p25"),
                "video_p50": row.get("video_p50"),
                "video_p75": row.get("video_p75"),
                "video_p95": row.get("video_p95"),
                "video_thruplays": row.get("video_thruplays"),  # None: not read for that day
                # My creatives (creators.py): no money, and only on the new database.
                "link_clicks": row.get("link_clicks"),
                "add_to_cart": row.get("add_to_cart"),
                "video_watch_seconds": row.get("video_watch_seconds"),
                "video_seconds": creative.get("video_seconds"),
                "created_at": info.get("src_created_at"),
            }
        )
    return out, "live", currency


# ------------------------------------------------------------------ insights
def findings(
    brand: str,
    days: int | None = None,
    since: date | None = None,
    until: date | None = None,
) -> dict[str, Any]:
    """What the ads showed over the period: formats, hooks and platforms compared.

    Each group says whether there is enough data behind it. Nothing here is a recommendation yet:
    the page shows these figures next to the concepts so a suggestion can be checked against them.

    `since`/`until` (the page's own date picker) win when both are given; otherwise the period is
    the last `days` complete days, or the configured default when `days` is also None.
    """
    cfg = creative_config()
    if since is not None and until is not None:
        since, until = _explicit_range(since, until)
    else:
        # None means "the configured default"; any other value is checked, so days=0 is an error
        # rather than a silent fall back to 28.
        since, until = _range(cfg.insight_days if days is None else days)
    rows, source, currency = _rows(brand, since, until)
    by_format = insights.by_format(rows)
    by_hook = insights.by_hook(rows)
    by_platform = insights.by_platform(rows)
    rule = judging_rule(brand)
    low, spend_floor = round(rule["min_impressions"]), rule["min_spend"]
    return {
        "brand": brand,
        "source": source,
        "currency": currency,
        "from": since.isoformat(),
        "to": until.isoformat(),
        "partial": until >= datetime.now(UTC).date(),
        "adsSeen": len({str(r.get("ad_id") or "") for r in rows if r.get("ad_id")}),
        "formats": [g.as_dict(low, spend_floor) for g in by_format],
        "hooks": [g.as_dict(low, spend_floor) for g in by_hook],
        "platforms": [g.as_dict(low, spend_floor) for g in by_platform],
        "comparisons": {
            "formatRoas": insights.compare(by_format, "roas", low, spend_floor),
            "hookCtr": insights.compare(by_hook, "ctr", low, spend_floor),
            "formatHookRate": insights.compare(by_format, "hook_rate", low, spend_floor),
        },
        "thresholds": {"minImpressions": low, "minSpend": spend_floor},
        "note": (
            "Purchases and value are what the platform reports, not Shopify orders. A group marked "
            "“Not yet” has too little behind it to act on."
        ),
    }


def _day_point(day: str, acc: dict[str, float]) -> dict[str, Any]:
    """One day's totals, with CTR and ROAS worked out the same way as a `Group`."""
    ctr = round(acc["clicks"] / acc["impressions"] * 100, 2) if acc["impressions"] else None
    roas = round(acc["value"] / acc["spend"], 2) if acc["spend"] > 0 else None
    return {
        "date": day,
        "spend": round(acc["spend"], 2),
        "impressions": int(acc["impressions"]),
        "clicks": int(acc["clicks"]),
        "purchases": round(acc["purchases"], 2),
        "purchaseValue": round(acc["value"], 2),
        "ctr": ctr,
        "roas": roas,
    }


# Monday..Sunday relative weight, so the demo trend looks like a real campaign (weekend lift)
# instead of a flat, obviously-fake line.
_DEMO_DAY_WEIGHT = (0.85, 0.95, 1.0, 0.95, 1.1, 1.35, 1.2)


def _demo_shares(since: date, n: int, amplitude: float, period: float, phase: float) -> list[float]:
    """One metric's share of each day in the period: the same weekday shape every metric uses,
    bent by its own gentle wave so CTR and ROAS move day to day instead of staying flat.

    If every metric scaled by the identical weekday weight, spend and clicks would rise and fall
    together in lockstep, and a ratio of two such series is mathematically constant: the first
    version of this function did exactly that, and the chart showed a dead-flat CTR and ROAS line.
    Each metric here gets its own normalised share list (summing to 1 across the period, so the
    metric's own total is unchanged), with a different wave period and phase so the shapes diverge.
    """
    raw = [
        _DEMO_DAY_WEIGHT[(since + timedelta(days=i)).weekday()]
        * (1 + amplitude * math.sin(2 * math.pi * i / period + phase))
        for i in range(n)
    ]
    raw = [max(w, 0.05) for w in raw]
    total = sum(raw) or 1.0
    return [w / total for w in raw]


def _demo_trend(brand: str, since: date, until: date, currency: str) -> dict[str, Any]:
    """A day-by-day split of the demo totals, so the chart has something to show before any ad
    account is connected. The demo ads themselves carry no day, only a period total."""
    totals = {"spend": 0.0, "impressions": 0.0, "clicks": 0.0, "purchases": 0.0, "value": 0.0}
    for ad in _DEMO_ADS:
        totals["spend"] += ad["spend"]
        totals["impressions"] += ad["impressions"]
        totals["clicks"] += ad["clicks"]
        totals["purchases"] += ad["purchases"]
        totals["value"] += ad["purchase_value"]
    n = (until - since).days + 1
    spend_share = _demo_shares(since, n, 0.0, 7, 0.0)
    impr_share = _demo_shares(since, n, 0.15, 6, 0.4)
    click_share = _demo_shares(since, n, 0.22, 5, 1.1)
    value_share = _demo_shares(since, n, 0.28, 8, 2.0)
    days = []
    for i in range(n):
        day = since + timedelta(days=i)
        acc = {
            "spend": totals["spend"] * spend_share[i],
            "impressions": totals["impressions"] * impr_share[i],
            "clicks": totals["clicks"] * click_share[i],
            "purchases": totals["purchases"] * value_share[i],
            "value": totals["value"] * value_share[i],
        }
        days.append(_day_point(day.isoformat(), acc))
    return {
        "brand": brand,
        "source": "demo",
        "currency": currency,
        "from": since.isoformat(),
        "to": until.isoformat(),
        "partial": until >= datetime.now(UTC).date(),
        "days": days,
    }


def trend(
    brand: str,
    days: int | None = None,
    since: date | None = None,
    until: date | None = None,
) -> dict[str, Any]:
    """Day-by-day totals across the period, for a chart: spend, CTR and ROAS over time.

    Reuses `_rows`, so live and demo stay the same two sources as `findings`; the grouping here is
    by day instead of by format or hook. `since`/`until` win when both are given, same as
    `findings`.
    """
    cfg = creative_config()
    if since is not None and until is not None:
        since, until = _explicit_range(since, until)
    else:
        since, until = _range(cfg.insight_days if days is None else days)
    rows, source, currency = _rows(brand, since, until)
    if source == "demo":
        return _demo_trend(brand, since, until, currency)
    by_day: dict[str, dict[str, float]] = {}
    for row in rows:
        day = str(row.get("day") or "")
        if not day:
            continue
        acc = by_day.setdefault(
            day, {"spend": 0.0, "impressions": 0.0, "clicks": 0.0, "purchases": 0.0, "value": 0.0}
        )
        acc["spend"] += float(row.get("spend") or 0)
        acc["impressions"] += float(row.get("impressions") or 0)
        acc["clicks"] += float(row.get("clicks") or 0)
        acc["purchases"] += float(row.get("purchases") or 0)
        acc["value"] += float(row.get("purchase_value") or 0)
    return {
        "brand": brand,
        "source": source,
        "currency": currency,
        "from": since.isoformat(),
        "to": until.isoformat(),
        "partial": until >= datetime.now(UTC).date(),
        "days": [_day_point(day, acc) for day, acc in sorted(by_day.items())],
    }


# ------------------------------------------------------------------ brief template
# Written by rule, not by a model: a brief has a fixed shape, and the team can use it today while
# the AI step is still to come. Claude's job later is to fill the same shape with sharper words.
def brief_markdown(concept: dict[str, Any]) -> str:
    """One brief in markdown, ready to paste into a message to a designer or editor."""
    title = str(concept.get("title") or "Untitled concept").strip()
    hook = str(concept.get("hook") or "").strip()
    angle = str(concept.get("angle") or "").strip()
    message = str(concept.get("message") or "").strip()
    offer = str(concept.get("offer") or "").strip()
    stage = str(concept.get("funnel_stage") or concept.get("funnelStage") or "tof").lower()
    stage_text = {
        "tof": "People who do not know the brand yet. Lead with the craft, not the discount.",
        "mof": "People comparing options. Answer the doubt: quality, fit, how it washes.",
        "bof": "People ready to buy. Make the offer and the delivery promise plain.",
    }.get(stage, "")
    lines = [
        f"# {title}",
        "",
        f"**Funnel stage:** {stage.upper()} — {stage_text}",
        "",
        "## The idea",
        angle or "(angle not set)",
        "",
        "## Hook (first line or first three seconds)",
        f"> {hook}" if hook else "> (hook not set)",
        "",
        "## What the ad must say",
        message or "(message not set)",
    ]
    if offer:
        lines += ["", "## Offer", offer]
    lines += [
        "",
        "## Deliverables",
        "- 1 main version, 9:16 for Reels and Stories",
        "- 1 cut to 1:1 for the feed",
        "- Captions burnt in: most people watch with the sound off",
        "",
        "## Rules",
        "- Brand voice: no claim the brand guide does not allow",
        "- Show the real product; no stock footage of somebody else's goods",
        "- One variable changes against the current ad, nothing else",
    ]
    evidence = concept.get("evidence")
    if isinstance(evidence, list):
        evidence = "; ".join(str(e) for e in evidence if e)
    if evidence:
        lines += ["", "## Why this idea", f"```\n{evidence}\n```"]
    return "\n".join(lines)


# ------------------------------------------------------------------ demo concepts
# Derived from the demo findings above by hand, so the page shows the connection between a finding
# and an idea. Live concepts will be written by Claude from the same findings, in a later task.
_DEMO_CONCEPTS: list[dict[str, Any]] = [
    {
        "id": 1,
        "title": "From the carved block to your table",
        "hook": "One block. Pressed by hand, hundreds of times.",
        "angle": "The craft story outperforms the discount ad, so lead with how it is made.",
        "message": "Every cloth is hand block printed in Jaipur; the small wobble in the print is "
                   "the proof of a human hand, not a fault.",
        "offer": "",
        "funnel_stage": "tof",
        "status": "idea",
        "origin": "human",
        "evidence": "video format ROAS 6.19 vs image 2.84 over 28 days; craft hook CTR 1.70%",
    },
    {
        "id": 2,
        "title": "Three months later: the colour test",
        "hook": "Three months of washing. The colour has not moved.",
        "angle": "The review ad holds attention best, so answer the washing doubt directly.",
        "message": "Machine washable, colourfast and pre-washed. Shown on a cloth a customer has "
                   "used daily for three months.",
        "offer": "",
        "funnel_stage": "mof",
        "status": "idea",
        "origin": "human",
        "evidence": "UGC video hold rate 31.4%, the highest of any format in the period",
    },
    {
        "id": 3,
        "title": "Free shipping, said plainly",
        "hook": "Free shipping on every order. No minimum.",
        "angle": "Search already converts on intent; put the brand's own shipping promise in the "
                 "headline for people who are close to buying.",
        "message": "Hand block printed cotton tablecloths with free worldwide standard shipping on "
                   "all orders.",
        "offer": "Free standard shipping on all orders",
        "funnel_stage": "bof",
        "status": "idea",
        "origin": "human",
        "evidence": "google search ROAS 5.16 on 1,890 spend; highest CTR of all groups",
    },
]


def concepts(brand: str) -> dict[str, Any]:
    """The concept list for a store.

    In demo mode these are the three worked examples above. Live concepts are read from
    creative.concept once the page can write them (a later task); until then the live answer is an
    empty list rather than a pretend one.
    """
    cfg = creative_config()
    if cfg.demo:
        return {
            "brand": brand,
            "source": "demo",
            "concepts": _DEMO_CONCEPTS,
            "note": "Sample concepts, written by hand from the sample findings.",
        }
    store = store_for(brand)
    from ..shipping.supabase import SupabaseClient
    from .config import creative_client

    client = creative_client()
    assert isinstance(client, SupabaseClient)  # noqa: S101 - narrows the lazily built client
    if is_new_db(client):
        from ..ads.data import store_of

        table, where = "creative_concept", ("store_id", f"eq.{store_of(brand, client)['id']}")
    else:
        table, where = "concept", ("store", f"eq.{store}")
    page = client.select(table, [where, ("order", "created_at.desc"), ("select", "*")], limit=200)
    return {
        "brand": brand,
        "source": "live",
        "concepts": [{**r, "store": store} for r in page.rows],
        "note": "Concepts saved in Flowmerce. Writing them from the AI step is a later task.",
    }


_FUNNEL_STAGES = ("tof", "mof", "bof")


def _clip(value: Any, limit: int) -> str | None:
    text = str(value or "").strip()
    return text[:limit] or None


def save_concept(brand: str, concept: dict[str, Any], by: str) -> dict[str, Any]:
    """Keep one concept (from the AI pack, or written by hand) in ``creative.concept``.

    Not available in demo mode: there is nothing real yet to attach a saved idea to, and the demo
    concepts already behave as if saved. The row keeps `evidence` as a list, same shape as a pack
    concept's, so a later re-read and `brief_markdown` both already know what to do with it.
    """
    cfg = creative_config()
    if cfg.demo:
        raise InputError("Switch off demo mode before saving a concept.")
    store = store_for(brand)
    title = _clip(concept.get("title"), 300)
    if not title:
        raise InputError("A concept needs at least a title.")
    stage = str(concept.get("funnel_stage") or concept.get("funnelStage") or "tof").lower()
    evidence = concept.get("evidence")
    if isinstance(evidence, str):
        evidence = [evidence] if evidence.strip() else []
    elif not isinstance(evidence, list):
        evidence = []
    row = {
        "store": store,
        "title": title,
        "hook": _clip(concept.get("hook"), 500),
        "angle": _clip(concept.get("angle"), 500),
        "message": _clip(concept.get("message"), 1000),
        "offer": _clip(concept.get("offer"), 500),
        "funnel_stage": stage if stage in _FUNNEL_STAGES else "tof",
        "persona": _clip(concept.get("persona"), 300),
        "evidence": [str(e) for e in evidence if str(e).strip()][:10],
        "origin": concept.get("origin")
        if concept.get("origin") in ("ai", "human", "mixed")
        else "ai",
        "status": "idea",
        "created_by": by,
    }
    from ..shipping.supabase import SupabaseClient
    from .config import creative_client

    client = creative_client()
    assert isinstance(client, SupabaseClient)  # noqa: S101 - narrows the lazily built client
    if is_new_db(client):  # flowmerce.creative_concept: the store's ids instead of its code
        from ..ads.data import store_of

        ids = store_of(brand, client)
        new = {k: v for k, v in row.items() if k != "store"}
        new.update(workspace_id=str(ids["workspace_id"]), store_id=str(ids["id"]))
        saved = {**client.insert_returning("creative_concept", new), "store": store}
    else:
        saved = client.insert_returning("concept", row)
    return {"brand": brand, "source": "live", "concept": saved}


def brief_for(concept_id: int | str, brand: str) -> dict[str, Any]:
    """The brief markdown for one concept.

    In demo mode the concept comes from the samples; live it is read from creative.concept
    (flowmerce.creative_concept on the new database, whose ids are uuids: ids compare as text).
    """
    cfg = creative_config()
    if cfg.demo:
        found = next((c for c in _DEMO_CONCEPTS if str(c["id"]) == str(concept_id)), None)
        if found is None:
            raise InputError(f"No sample concept with id {concept_id}.")
        return {"source": "demo", "conceptId": concept_id, "markdown": brief_markdown(found)}
    rows = concepts(brand)["concepts"]
    found = next((c for c in rows if str(c.get("id") or "") == str(concept_id)), None)
    if found is None:
        raise InputError(f"No concept with id {concept_id} for this store.")
    return {"source": "live", "conceptId": concept_id, "markdown": brief_markdown(found)}


# ------------------------------------------------------------------ patterns, rules and seasons
def _creative_rows(table: str, store: str) -> list[dict[str, Any]]:
    from . import products

    return list(
        products.client().select(table, [("select", "*"), ("store", f"eq.{store}")], limit=100).rows
    )


def rules(brand: str) -> dict[str, Any]:
    """The store's winner / loser rule and season calendar (defaults in demo mode)."""
    from . import patterns as p

    if creative_config().demo:
        return {"brand": brand, "source": "demo", "rule": dict(p.DEFAULT_RULE),
                "seasons": list(p.DEFAULT_SEASONS)}
    store = store_for(brand)
    rule, per_dollar, seasons = _side_by_side(
        lambda: judging_rule(brand),
        lambda: dollars.rate(brand),
        lambda: _creative_rows("season", store),
    )
    return {
        "brand": brand,
        "source": "live",
        "rule": rule,
        "currency": dollars.USD if per_dollar else None,  # None: "the ad account currency"
        "seasons": p.ordered_calendar(seasons),
    }


def judging_rule(brand: str) -> dict[str, float]:
    """The one winner / loser rule of every Creative page (owner, 22 Dec 2026): the test spend and
    winning ROAS of Ads > Rules, with the store's own minimum impressions and break-even ROAS. When
    the ad account or its dollar rate cannot be read, the store's saved minimum spend (in the
    account's currency) stands in, logged by dollars.py."""
    from ..ads import data as ads_data
    from ..ads import metrics
    from . import patterns as p

    if creative_config().demo:
        return dict(p.DEFAULT_RULE)
    stored = stored_rule(store_for(brand))
    ads_rules = metrics.rules_for(brand, ads_data.rules(brand))
    spend = dollars.judging_spend(brand, float(ads_rules["test_spend"]))
    return {
        **stored,
        "min_spend": stored["min_spend"] if spend is None else spend,
        "target_roas": float(ads_rules["win_roas"]),
    }


def stored_rule(store: str) -> dict[str, float]:
    """The store's row of creative.rule. Its minimum spend and winning ROAS are kept but no longer
    judge anything (see judging_rule), so undoing this change brings them back."""
    from . import patterns as p

    rule_rows = _creative_rows("rule", store)
    return p.rule_from_row(rule_rows[0] if rule_rows else None)


def save_rule(brand: str, values: dict[str, Any], by: str) -> dict[str, Any]:
    """Change the store's minimum impressions or break-even ROAS (the rest is on Ads > Rules)."""
    from . import patterns as p
    from . import products

    products.require_live("Saving the rules")
    store = store_for(brand)
    checked = p.check_rule(values, judging_rule(brand))
    stored = stored_rule(store)
    merged = {**stored, **{k: checked[k] for k in p.SAVED_HERE}}
    # The table refuses a break-even above its own, no longer shown, winning ROAS: that one follows.
    merged["target_roas"] = max(stored["target_roas"], merged["breakeven_roas"])
    row: dict[str, Any] = {"store": store, **merged, "updated_by": by}
    # creative.rule.min_impressions is an integer column: PostgREST refuses "1000.0".
    row["min_impressions"] = round(merged["min_impressions"])
    products.client().upsert("rule", [row], on_conflict="store")
    return rules(brand)


def save_seasons(brand: str, entries: Any) -> dict[str, Any]:
    """Change season date ranges."""
    from . import patterns as p
    from . import products

    products.require_live("Saving the season calendar")
    store = store_for(brand)
    checked = p.check_seasons(entries)
    products.client().upsert(
        "season",
        [{"store": store, "season": e["season"], "start_mmdd": e["start"], "end_mmdd": e["end"]}
         for e in checked],
        on_conflict="store,season",
    )
    return rules(brand)


def _collections_or_empty(brand: str) -> dict[str, dict[str, Any]]:
    """Collections by handle; empty (patterns still work) while 121 has not been run."""
    from ..shipping.supabase import SupabaseError
    from . import products

    try:
        return products.collections(brand)
    except SupabaseError as exc:
        if exc.state not in ("schema_missing", "bad_request"):
            raise
        log.info("Creative: creative.collection missing (run 121_creative_collections.sql).")
        return {}


def creative_patterns(
    brand: str, days: int | None = None, since: date | None = None, until: date | None = None
) -> dict[str, Any]:
    """Every ad's verdict and tags, and results grouped by hook, visual, format, print, color,
    category, season and product, for the period (same period rule as `findings`). While
    CREATIVE_TAG_DETAILS is on, also what creative_groups.py adds. Asked without a period, as
    Claude's work does, also which losing ads only faded (CREATIVE_FADED) and which ads are worth
    fixing (CREATIVE_FIX_ADS)."""
    from . import patterns as p

    for_claude = days is None and since is None and until is None
    if since is not None and until is not None:
        since, until = _explicit_range(since, until)
    else:
        since, until = _range(creative_config().insight_days if days is None else days)
    judged = _judged(brand, since, until)
    ads, rule = judged["ads"], judged["period"]["rule"]
    details: dict[str, Any] = {}
    if tag_details_on():
        details = {
            "dimensions": creative_groups.what_wins(ads, rule),
            "fixFirst": creative_groups.fix_first(
                ads, judged["creatives"], judged["tags"], judged["shared"]
            ),
        }
    if for_claude and (faded_on() or fix_ads_on()):
        details |= _advice_for_claude(brand, since, until)
    return {**judged["period"], "ads": ads, **p.summary(ads, rule), **details}


def _judged(brand: str, since: date, until: date) -> dict[str, Any]:
    """The period's ads with their verdict and tags, and what they were worked out from: the ad-day
    `rows`, the `creatives` (empty while CREATIVE_TAG_DETAILS is off) and the stored and `shared`
    tags. `period` has the fields every page's answer starts with."""
    from . import patterns as p
    from . import products, tagging

    store_for(brand)
    demo = creative_config().demo
    (rows, source, currency), setup, tags, product_map, collection_map = _side_by_side(
        lambda: _rows(brand, since, until),
        lambda: rules(brand),
        lambda: {} if demo else tagging.tags_by_ad(brand),
        lambda: {} if demo else products.by_handle(brand),
        lambda: {} if demo else _collections_or_empty(brand),
    )
    creatives = _creatives(brand, rows, source) if tag_details_on() else {}
    shared = creative_groups.share_tags(creatives, tags) if creatives else tags
    ads = p.ad_performance(
        rows, shared, product_map, setup["seasons"], setup["rule"], collection_map
    )
    if tag_details_on():
        ads = creative_groups.add_details(ads, rows, shared, setup["seasons"])
    return {
        "period": {
            "brand": brand,
            "source": source,
            "currency": currency,
            "from": since.isoformat(),
            "to": until.isoformat(),
            "rule": setup["rule"],
            "minPurchases": MIN_PURCHASES,
        },
        "ads": ads,
        "rows": rows,
        "creatives": creatives,
        "tags": tags,
        "shared": shared,
    }


def winners_page(
    brand: str, since: date | None = None, until: date | None = None
) -> dict[str, Any]:
    """Creative > Winners (winners.py). Kept like an Ads answer: 5 minutes, cleared by every Ads
    sync, and worked out again after any save of tags, products, seasons or the rule (the edit box
    is filled from this answer, so an old one would put old tags back)."""
    from ..ads import data as ads_data
    from .newdb import judging_saves

    if since is not None and until is not None:
        since, until = _explicit_range(since, until)
    else:
        since, until = _range(creative_config().insight_days)
    first, last = since, until
    return ads_data.answer(
        ("creative_winners", brand, first.isoformat(), last.isoformat(), judging_saves()),
        lambda: _build_winners(brand, first, last),
    )


def faded_page(
    brand: str, since: date | None = None, until: date | None = None
) -> dict[str, Any]:
    """Which losing cards of `winners_page` sold well before its dates (winners.faded). Asked after
    the cards are on screen: it reads the whole history of the losing ads. A read that fails is
    said on the page; the cards stay."""
    page = winners_page(brand, since, until)
    dates = {k: page[k] for k in ("brand", "from", "to")}
    sold = _faded(page)
    return {**dates, "faded": sold, **_confirmed_fixes(page, sold)}


def _confirmed_fixes(page: Mapping[str, Any], sold: Mapping[str, Any]) -> dict[str, Any]:
    """What to do about each losing ad now that it is known which ones faded, with the quarter its
    strip marks (`gap`): a faded ad can turn another's Stop into a fix. Empty while
    CREATIVE_FIX_ADS is off or the cards could not be diagnosed."""
    from . import winners

    if not page.get("fixes"):
        return {}
    cards = winners.fixed(page["cards"], page["usual"], sold)
    return {
        "fixes": {
            c["adId"]: {**c["fix"], "gap": (c["video"] or {}).get("gap")}
            for c in winners.losing(cards)
        }
    }


def _faded(page: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    from . import tracking, winners

    ad_ids = sorted({i for c in winners.losing(page["cards"]) for i in c["adIds"]})
    if page["source"] == "demo" or not ad_ids:
        return {}
    history = tracking._figures(page["brand"], ad_ids)
    return winners.faded(page["cards"], history, page["from"], page["rule"])


def ads_to_fix(
    brand: str, since: date | None = None, until: date | None = None
) -> list[dict[str, Any]]:
    """The cards of `winners_page` worth fixing, the most urgent first; the faded ones among them
    while CREATIVE_FADED is on. Empty while CREATIVE_FIX_ADS is off. For a save: when the earlier
    sales cannot be read it raises, as the reason is kept on the card for good."""
    page = winners_page(brand, since, until)
    return _worth_fixing(page, _faded(page) if page.get("fixes") and page["fadedMarks"] else {})


def ads_to_fix_quietly(brand: str) -> list[dict[str, Any]]:
    """`ads_to_fix` in the module's usual days, for suggestions: when the earlier sales cannot be
    read the fixes stand without them, and the log says why."""
    from ..shipping.supabase import SupabaseError

    try:
        return ads_to_fix(brand)
    except SupabaseError as e:
        log.warning("Creative %s: earlier sales not read (%s)", brand, e.state)
        return _worth_fixing(winners_page(brand), {})


def _worth_fixing(page: Mapping[str, Any], sold: Mapping[str, Any]) -> list[dict[str, Any]]:
    from . import diagnosis, winners

    if not page.get("fixes"):
        return []
    fixed = winners.fixed(page["cards"], page["usual"], sold)
    return [dict(c) for c in diagnosis.most_urgent(fixed)]


def _advice_for_claude(brand: str, since: date, until: date) -> dict[str, Any]:
    """`faded` and `fixes`, each while its switch is on. Extra context: when it cannot be read, the
    work goes on without it and the log says why."""
    from . import diagnosis

    out: dict[str, Any] = {"faded": {}} if faded_on() else {}
    try:
        page = winners_page(brand, since, until)
        sold = _faded(page) if faded_on() else {}
        if faded_on():
            out["faded"] = _by_copy(page["cards"], sold)
        if page.get("fixes"):
            out["fixes"] = diagnosis.told(_can_be_remade(brand, _worth_fixing(page, sold)))
    except Exception:  # noqa: BLE001 - optional context, never a reason to fail Claude's work
        log.warning("Creative: the advice on %s's ads could not be read", brand, exc_info=True)
    return out


def _can_be_remade(brand: str, cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Those To make may suggest: a catalogue ad has no block, a Christmas ad is over."""
    from . import board, versions

    blocks = versions.blocks_to_fix(brand, [c["adId"] for c in cards])
    return [c for c in cards if board.may_suggest_fix(blocks.get(c["adId"]))]


def _by_copy(cards: Iterable[Mapping[str, Any]], sold: Mapping[str, Any]) -> dict[str, Any]:
    """The faded ads by the id of every copy, each with its card's ad (`lead`)."""
    return {
        ad_id: {**sold[card["adId"]], "lead": card["adId"]}
        for card in cards
        if card["adId"] in sold
        for ad_id in card["adIds"]
    }


def _build_winners(brand: str, since: date, until: date) -> dict[str, Any]:
    from . import winners

    judged = _judged(brand, since, until)
    creatives = judged["creatives"] or _alone_when_nameless(
        creative_groups.creative_by_ad(judged["rows"])
    )
    rule = judged["period"]["rule"]
    page = {
        **judged["period"],
        "tagDetails": tag_details_on(),
        "fadedMarks": faded_on(),
        **winners.build(judged["ads"], judged["rows"], creatives, rule),
    }
    return _with_fixes(page, judged, creatives) if fix_ads_on() else page


def _with_fixes(
    page: dict[str, Any], judged: Mapping[str, Any], creatives: Mapping[str, str]
) -> dict[str, Any]:
    """The page with what to do about each ad. When that cannot be worked out the cards stay as they
    are without it, and the log says why."""
    from . import winners

    try:
        return {**winners.with_fixes(page, judged, creatives), "fixes": True}
    except Exception:  # noqa: BLE001 - extra advice, never a reason to lose the page
        log.warning("Creative: no advice for the ads of %s", page["brand"], exc_info=True)
        return page


def _creatives(brand: str, rows: list[dict[str, Any]], source: str) -> dict[str, str]:
    """The creative of every ad of the store, by ad id. All of them, not only the ads in `rows`: a
    person may have tagged a copy that did not run in these dates. Kept like an Ads answer (5
    minutes, cleared by every Ads sync); an ad the store list does not have comes from `rows`."""
    from ..ads import data as ads_data
    from . import tagging

    in_rows = creative_groups.creative_by_ad(rows)
    if source == "demo":
        return _alone_when_nameless(in_rows)
    store = ads_data.answer(
        ("creative_copies", brand),
        lambda: creative_groups.creative_by_store_ad(tagging.store_ads(brand)),
    )
    return _alone_when_nameless({**in_rows, **store})


def _alone_when_nameless(creatives: dict[str, str]) -> dict[str, str]:
    """An ad without a name (archived in Meta, or not in the ad list yet) is a copy of nothing: its
    creative would start with an empty title, the same for all of them."""
    return {i: i if creative.startswith("|") else creative for i, creative in creatives.items()}


def _shown_tags(
    brand: str, rows: list[dict[str, Any]], tags: dict[str, dict[str, Any]], source: str
) -> dict[str, dict[str, Any]]:
    """The tags to show for the ads in `rows`: shared between copies of a creative while
    CREATIVE_TAG_DETAILS is on, else each ad's own."""
    if not tag_details_on():
        return tags
    return creative_groups.share_tags(_creatives(brand, rows, source), tags)


def video_hooks(
    brand: str, days: int | None = None, since: date | None = None, until: date | None = None
) -> dict[str, Any]:
    """Where the video ads keep and lose people, and what to make next (watch.py), for the period
    (same period rule as `findings`). Products are not read: an ad's own tags say enough here."""
    from . import patterns as p
    from . import tagging, watch

    cfg = creative_config()
    if since is not None and until is not None:
        since, until = _explicit_range(since, until)
    else:
        since, until = _range(cfg.insight_days if days is None else days)
    rows, source, currency = _rows(brand, since, until)
    tags = {} if source == "demo" else tagging.tags_by_ad(brand)
    shown = _shown_tags(brand, rows, tags, source)
    ads = p.ad_performance(rows, shown, {}, [], rules(brand)["rule"])
    return {
        "brand": brand,
        "source": source,
        "currency": currency,
        "from": since.isoformat(),
        "to": until.isoformat(),
        **watch.build({"ads": ads}, rows),
    }


def watch_of(found: dict[str, Any]) -> dict[str, Any]:
    """watch.build for the period `creative_patterns` answered for (its rows are still kept)."""
    from . import watch

    rows, _source, _currency = _rows(
        found["brand"], date.fromisoformat(found["from"]), date.fromisoformat(found["to"])
    )
    return watch.build(found, rows)


def creators_page(
    brand: str,
    since: date | None,
    until: date | None,
    ask: Any,
    who: Mapping[str, str | None],
) -> dict[str, Any]:
    """Creative > My creatives for the period (creators.py; same period rule as `findings`), with
    who made each ad (makers.py). No money and no currency in the answer (owner, 14 Dec 2026).
    `who` is the person asking: their sign-in id ("me") and workspace, both None on this computer.
    """
    from . import creators, makers, tagging

    if since is not None and until is not None:
        since, until = _explicit_range(since, until)
    else:
        since, until = _range(creative_config().insight_days)
    rows, source, _currency = _rows(brand, since, until)
    live = source != "demo"
    people = makers.team(who.get("workspace")) if live else []
    return {
        "brand": brand,
        "source": source,
        "from": since.isoformat(),
        "to": until.isoformat(),
        "teamListed": bool(people),
        **creators.build(
            rows,
            _shown_tags(brand, rows, tagging.tags_by_ad(brand), source) if live else {},
            makers.by_ad(brand) if live else {},
            people,
            who.get("me"),
            ask,
            creators.running_since(until, datetime.now(UTC).date()),
        ),
    }


def creator_ad_dates(brand: str, ad_id: str) -> dict[str, Any]:
    """The first and last day one ad was shown over its whole life (the My creatives drawer): one
    read of that ad's days, two columns."""
    from ..ads.config import ads_client
    from ..ads.data import read_all, store_of
    from . import creators, products

    if not re.fullmatch(r"\d{1,30}", ad_id):
        raise InputError(f"Unknown ad {ad_id!r}: use the ad's ID from Ads Manager.")
    store_for(brand)
    if creative_config().demo:
        return {"adId": ad_id, "firstShown": None, "lastShown": None}
    ads = ads_client()
    if is_new_db(ads):
        store_id = str(store_of(brand, ads)["id"])
        found = ads.select(
            "ads_ad",
            [("select", "id"), ("store_id", f"eq.{store_id}"), ("external_id", f"eq.{ad_id}")],
            limit=1,
        ).rows
        if not found:
            raise products.NotFoundError(f"No ad {ad_id} for {brand}.")
        days = read_all(
            ads,
            "ads_daily",
            [
                ("select", "day,impressions"),
                ("store_id", f"eq.{store_id}"),
                ("level", "eq.ad"),
                ("entity_id", f"eq.{found[0]['id']}"),
                ("impressions", "gt.0"),
                ("order", "day.asc"),
            ],
        )
    else:
        days = select_all(
            ads,
            "daily",
            [("select", "day,impressions"), ("ad_id", f"eq.{ad_id}"), ("impressions", "gt.0")],
            "day.asc",
        )
    return {"adId": ad_id, **creators.lifetime_dates(days)}


NEW_AD_DAYS = 7


def new_ads(brand: str) -> dict[str, Any]:
    """The ads made in Meta in the last NEW_AD_DAYS days, newest first, in the shape of the `ads`
    of `creative_patterns` plus `createdAt`. An ad is listed as soon as the Ads sync has read it,
    also before it has delivered. `untagged` is the number in the menu; `readAt` and `readOk` say
    when Meta was last read and whether that worked, so an empty day is not mistaken for no new ads.

    The menu asks for this too, so the ads are kept like the other ad reads (see `_rows`) and only
    their own tags are read fresh."""
    from ..ads import data as ads_data
    from . import patterns as p
    from . import tagging

    store_for(brand)
    if creative_config().demo:
        return {
            "brand": brand,
            "days": NEW_AD_DAYS,
            "readAt": None,
            "readOk": True,
            "untagged": 0,
            "ads": [],
        }
    since = datetime.now(UTC).date() - timedelta(days=NEW_AD_DAYS)
    made = ads_data.answer(
        ("creative_new_ads", brand, since.isoformat()), lambda: tagging.store_ads(brand, since)
    )
    rows = [
        {**a, "ad_id": i, "ad_name": a.get("name"), "ad_format": a.get("format")}
        for i, a in made.items()
    ]
    details = tag_details_on() and bool(made)  # a new copy has the tags of its older copies
    tags = tagging.tags_by_ad(brand, None if details else list(made)) if made else {}
    if details:
        tags = _shown_tags(brand, rows, tags, "live")
    ads = p.ad_performance(rows, tags, {}, [], p.DEFAULT_RULE, keep_idle=True)
    if details:
        ads = creative_groups.add_details(ads, rows, tags, [])
    for ad in ads:
        ad["createdAt"] = made[ad["adId"]].get("created_time")
    ads.sort(key=lambda a: str(a["createdAt"]), reverse=True)
    meta = ads_data.account(f"meta:{brand}") or {}
    return {
        "brand": brand,
        "days": NEW_AD_DAYS,
        "readAt": meta.get("last_run_at"),
        "readOk": meta.get("last_status") in (None, "ok"),
        "untagged": sum(1 for a in ads if not a["tags"]["source"]),
        "ads": ads,
    }


SYNC_DAYS = 7  # products are read from Shopify by hand; the reminder asks for it this often
TO_TAG_SECONDS = 300
_to_tag: tuple[float, list[dict[str, Any]]] | None = None


def to_tag(fresh: bool = False) -> list[dict[str, Any]]:
    """What is left to tag, per brand, for the menu, the Tasks list and the daily reminder: new ads
    and products without tags, whether the product list is due to be read from Shopify, and how much
    of the weekly agent's plan waits for somebody.

    Every page's frame asks for it, so the answer (a few hundred bytes) is kept TO_TAG_SECONDS;
    `fresh` reads it again after someone has tagged."""
    global _to_tag
    if creative_config().demo:
        return []
    if not fresh and _to_tag and time.monotonic() - _to_tag[0] < TO_TAG_SECONDS:
        return _to_tag[1]
    with ThreadPoolExecutor(max_workers=len(BRAND_STORE)) as pool:
        out = list(pool.map(_to_tag_of, BRAND_STORE))
    _to_tag = (time.monotonic(), out)
    return out


def forget_to_tag() -> None:
    """Read `to_tag` again on the next request (the weekly agent tagged or planned something)."""
    global _to_tag
    _to_tag = None


def _to_tag_of(brand: str) -> dict[str, Any]:
    from . import agent, products

    waiting = [a["createdAt"] for a in new_ads(brand)["ads"] if not a["tags"]["source"]]
    c = products.client()
    mine = ("store", f"eq.{store_for(brand)}")
    untagged = c.select(
        "product",
        [("select", "handle"), mine, ("active", "eq.true"), ("source", "is.null")],
        count=True,
        limit=1,
    ).total
    last = c.select(
        "product", [("select", "synced_at"), mine, ("order", "synced_at.desc")], limit=1
    ).rows
    synced = last[0].get("synced_at") if last else None
    week_ago = datetime.now(UTC) - timedelta(days=SYNC_DAYS)
    return {
        "brand": brand,
        "ads": len(waiting),
        "adsSince": min(waiting, default=None),
        "products": untagged or 0,
        "syncedAt": synced,
        "syncDue": not synced or datetime.fromisoformat(str(synced)) < week_ago,
        "plan": agent.waiting(brand),
    }


# ------------------------------------------------------------ designer briefs (creative.brief)
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def concept_key(concept_id: int | str) -> int | str:
    """A saved concept's id as the database keeps it: a number on the old database, a uuid on the
    new one (flowmerce.creative_concept). Anything else is refused."""
    text = str(concept_id).strip().lower()
    if text.isdigit():
        return int(text)
    if _UUID.match(text):
        return text
    raise InputError(f"Not a concept id: {str(concept_id)[:60]!r}.")


def concept_row(brand: str, concept_id: int | str) -> dict[str, Any]:
    """One saved concept of the store; NotFoundError when it is not this store's."""
    from . import products

    store = store_for(brand)
    rows = products.client().select(
        "concept",
        [("select", "*"), ("id", f"eq.{concept_key(concept_id)}"), ("store", f"eq.{store}")],
        limit=1,
    ).rows
    if not rows:
        raise products.NotFoundError(f"No saved concept {concept_id} for {brand}.")
    return dict(rows[0])


def save_brief(
    store: str, concept_id: int | str, body_md: str, requirements: dict[str, Any], by: str
) -> dict[str, Any]:
    """Keep one designer brief as a draft in creative.brief and return it."""
    from . import products

    row = {
        "concept_id": concept_key(concept_id),
        "brief_type": "ad",
        "target_platform": "meta",
        "body_md": body_md[:20000],
        "requirements": requirements,
        "status": "draft",
        "created_by": by,
    }
    return dict(products.client().insert_returning("brief", row))


def briefs_for(brand: str, concept_id: int | str) -> dict[str, Any]:
    """The designer briefs of one saved concept, newest first (none in demo mode)."""
    from . import products

    if creative_config().demo:
        store_for(brand)
        return {"brand": brand, "source": "demo", "briefs": []}
    concept_row(brand, concept_id)  # checks the concept belongs to this store
    rows = products.client().select(
        "brief",
        [("select", "*"), ("concept_id", f"eq.{concept_key(concept_id)}"),
         ("order", "created_at.desc")],
        limit=50,
    ).rows
    return {"brand": brand, "source": "live", "briefs": list(rows)}


def approve_brief(brand: str, brief_id: int, by: str) -> dict[str, Any]:
    """Mark a draft brief approved, recording who approved it and when."""
    from . import products

    products.require_live("Approving a brief")
    c = products.client()
    rows = c.select("brief", [("select", "*"), ("id", f"eq.{int(brief_id)}")], limit=1).rows
    if not rows:
        raise products.NotFoundError(f"No brief {brief_id}.")
    concept_row(brand, rows[0]["concept_id"])  # the brief must belong to this store
    c.update(
        "brief",
        [("id", f"eq.{int(brief_id)}")],
        {"status": "approved", "approved_by": by, "approved_at": datetime.now(UTC).isoformat()},
    )
    saved = c.select("brief", [("select", "*"), ("id", f"eq.{int(brief_id)}")], limit=1).rows
    return dict(saved[0])

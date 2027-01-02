"""Once a day: every headline, description, picture and video of the Google ads that are on, with
its figures of the last WINDOW_DAYS full days (owner, 31 Dec 2026; behind ADS_GOOGLE_ASSETS;
docs/plans/creative-next-ads.md, part 5; read by Creative > Google).

Reading only, four Google requests a brand a day. One view shows several lines at once, so the
figures of lines overlap: they compare lines with each other and are never added up. That is why
they are kept in a table of their own (new-database-sql/ads_google_assets.sql).

What Google says (checked on Ridhi's account, 31 Dec 2026): Performance Max gives purchases per
line by action, so the $1 clicks are left out as everywhere (counts_as_purchase). For search ads it
refuses that split, so their purchases are kept as unknown (None), never as 0.

Whose line it is: Google also puts words of its own in an ad. In Performance Max it marks them; in
a search ad every line the ad itself does not list is one of those (its mark misses some).

Errors: nothing here fails the Ads round. A refused read and a save that failed are logged and
tried again on the next round; before the SQL file is run Google is not asked at all.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..shipping.supabase import SupabaseClient, SupabaseError
from . import data
from .config import ads_config, google_account, google_assets_on
from .google_ads import (
    BUY,
    BUY_WHERE,
    CHANNEL_TYPE,
    FIG,
    GoogleAdsClient,
    GoogleAdsError,
    _g,
    _span,
    counts_as_purchase,
)
from .sync import account_today

log = logging.getLogger(__name__)

WINDOW_DAYS = 90
_NOTHING_ON: dict[str, date] = {}  # an account without ads that are on: asked once a day too
WORD_SLOTS = ("HEADLINE", "LONG_HEADLINE", "DESCRIPTION")
WORDS_MAX, LINK_MAX = 1000, 2000
YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{5,20}$")

ASSET = (
    "asset.id, asset.type, asset.text_asset.text, asset.image_asset.full_size.width_pixels, "
    "asset.image_asset.full_size.height_pixels, asset.image_asset.full_size.url, "
    "asset.youtube_video_asset.youtube_video_id"
)
PMAX_KEY = "campaign.id, asset_group.id, asset_group_asset.field_type, asset.id"
PMAX_ON = (
    "campaign.status = 'ENABLED' AND asset_group.status = 'ENABLED' "
    "AND asset_group_asset.status = 'ENABLED'"
)
AD_ON = (
    "campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED' "
    "AND ad_group_ad.status = 'ENABLED' AND ad_group_ad_asset_view.enabled = TRUE"
)

Line = dict[str, Any]
Key = tuple[str, str, str, str]


# ------------------------------------------------------------------ the daily read
def read_once_a_day(
    brand: str,
    client: SupabaseClient | None = None,
    gads: GoogleAdsClient | None = None,
    now: datetime | None = None,
) -> str:
    """Read and save the brand's lines unless today's read is there. Returns what happened: off,
    not_configured, waiting (no table or no account row yet), kept, empty, saved or failed."""
    acc = google_account(brand)
    if not google_assets_on():
        return "off"
    if acc is None:
        return "not_configured"
    try:
        row = data.account(acc.key, client)
        if row is None:
            return "waiting"  # the first Google sync makes the account's row
        until = account_today(str(row["timezone"]), now or datetime.now(UTC)) - timedelta(days=1)
        if _NOTHING_ON.get(acc.key) == until:
            return "empty"
        if data.google_lines_saved(acc.key, until, client):
            return "kept"
        own = gads is None
        gads = gads or GoogleAdsClient(acc, timeout=ads_config().timeout)
        since = until - timedelta(days=WINDOW_DAYS - 1)
        try:
            found = lines(gads, since, until)
        finally:
            if own:
                gads.close()
        saved = data.save_google_lines(acc.key, since, until, found, client)
        log.info("Ads: %d lines of %s's Google ads read", saved, brand)
        if saved:
            return "saved"
        _NOTHING_ON[acc.key] = until
        return "empty"
    except GoogleAdsError as e:
        log.warning("Ads: the lines of %s's Google ads were not read: %s", brand, e.message)
    except SupabaseError as e:
        if e.state == "schema_missing":
            log.info("Ads: no ads_google_line table (new-database-sql/ads_google_assets.sql).")
            return "waiting"
        log.warning("Ads: the lines of %s's Google ads were not saved: %s", brand, e.message)
    return "failed"


# ------------------------------------------------------------------ what Google is asked
def lines(gads: GoogleAdsClient, since: date, until: date) -> list[Line]:
    """Every line, picture and video of the ads that are on, with its figures of these days."""
    span = _span(since, until)
    return [*_pmax_lines(gads, span), *_ad_lines(gads, span)]


def _pmax_lines(gads: GoogleAdsClient, span: str) -> list[Line]:
    """Performance Max: the list of lines first, so one that was never shown is there too."""
    found: dict[Key, Line] = {}
    for r in gads.search(
        f"SELECT {PMAX_KEY}, campaign.name, campaign.advertising_channel_type, asset_group.name, "  # noqa: S608
        f"asset_group.ad_strength, asset_group_asset.source, {ASSET} "
        f"FROM asset_group_asset WHERE {PMAX_ON}"
    ):
        line = _line(r, "assetGroup", "assetGroupAsset")
        if line:
            line |= {"purchases": 0.0, "purchase_value": 0.0}
            line["by_google"] = _g(r, "assetGroupAsset.source") == "AUTOMATICALLY_CREATED"
            found[_key(r)] = line
    for r in gads.search(
        f"SELECT {PMAX_KEY}, {FIG} FROM asset_group_asset WHERE {span} AND {PMAX_ON}"  # noqa: S608
    ):
        if line := found.get(_key(r)):
            _add_figures(line, r)
    for r in gads.search(
        f"SELECT {PMAX_KEY}, {BUY} FROM asset_group_asset "  # noqa: S608
        f"WHERE {span} {BUY_WHERE} AND {PMAX_ON}"
    ):
        name = str(_g(r, "segments.conversionActionName") or "")
        category = str(_g(r, "segments.conversionActionCategory") or "")
        line = found.get(_key(r))
        if line and counts_as_purchase(name, category):
            line["purchases"] += float(_g(r, "metrics.conversions") or 0)
            line["purchase_value"] += float(_g(r, "metrics.conversionsValue") or 0)
    return [_rounded(line) for line in found.values()]


def _ad_lines(gads: GoogleAdsClient, span: str) -> list[Line]:
    """Search ads and the like: only lines that were shown; purchases are not known."""
    found: dict[Key, Line] = {}
    for r in gads.search(
        "SELECT campaign.id, campaign.name, campaign.advertising_channel_type, ad_group.name, "  # noqa: S608
        "ad_group_ad.ad.id, ad_group_ad.ad_strength, ad_group_ad_asset_view.field_type, "
        "ad_group_ad.ad.responsive_search_ad.headlines, "
        "ad_group_ad.ad.responsive_search_ad.descriptions, "
        f"asset.source, {ASSET}, {FIG} FROM ad_group_ad_asset_view WHERE {span} AND {AD_ON}"
    ):
        ad = {**r, "ad": {"id": _g(r, "adGroupAd.ad.id"), "name": _g(r, "adGroup.name")}}
        ad["ad"]["adStrength"] = _g(r, "adGroupAd.adStrength")
        line = _line(ad, "ad", "adGroupAdAssetView")
        if not line:
            continue
        listed = _listed(r)
        by_mark = _g(r, "asset.source") == "AUTOMATICALLY_CREATED"
        line["by_google"] = line["words"] not in listed if listed else by_mark
        key = (line["campaign_id"], line["group_id"], line["slot"], line["asset_id"])
        _add_figures(found.setdefault(key, line), r)
    return [_rounded(line) for line in found.values()]


def _listed(r: dict[str, Any]) -> set[str]:
    """The lines a search ad lists itself; empty for another kind of ad."""
    own = _g(r, "adGroupAd.ad.responsiveSearchAd") or {}
    return {
        str(x.get("text") or "").strip()
        for part in ("headlines", "descriptions")
        for x in own.get(part) or []
    }


def _key(r: dict[str, Any]) -> Key:
    return (
        str(_g(r, "campaign.id")),
        str(_g(r, "assetGroup.id")),
        str(_g(r, "assetGroupAsset.fieldType")),
        str(_g(r, "asset.id")),
    )


def _line(r: dict[str, Any], group: str, link: str) -> Line | None:
    """One line without figures; None for what the page has no use for (logos, the business's name,
    the button)."""
    slot, kind = str(_g(r, f"{link}.fieldType") or ""), _g(r, "asset.type")
    shown = _shown(r, slot, kind)
    if shown is None:
        return None
    channel = str(_g(r, "campaign.advertisingChannelType") or "")
    return {
        "campaign_id": str(_g(r, "campaign.id")),
        "campaign_name": str(_g(r, "campaign.name") or ""),
        "channel": CHANNEL_TYPE.get(channel, channel.lower()),
        "group_id": str(_g(r, f"{group}.id")),
        "group_name": str(_g(r, f"{group}.name") or ""),
        "strength": str(_g(r, f"{group}.adStrength") or ""),
        "slot": slot,
        "asset_id": str(_g(r, "asset.id")),
        "words": shown[0][:WORDS_MAX],
        "link": shown[1],
        "by_google": False,
        "spend": 0.0,
        "impressions": 0,
        "clicks": 0,
        "purchases": None,
        "purchase_value": None,
    }


def _shown(r: dict[str, Any], slot: str, kind: Any) -> tuple[str, str | None] | None:
    """The words and the address of an asset: a line's text, a picture's size or a video."""
    if slot in WORD_SLOTS:
        text = str(_g(r, "asset.textAsset.text") or "").strip()
        return (text, None) if text else None
    if kind == "IMAGE" and "LOGO" not in slot:
        size = _g(r, "asset.imageAsset.fullSize") or {}
        url = str(size.get("url") or "")
        link = url if url.startswith("https://") and len(url) <= LINK_MAX else None
        return f"{size.get('widthPixels') or '?'}×{size.get('heightPixels') or '?'}", link
    if kind == "YOUTUBE_VIDEO":
        video = str(_g(r, "asset.youtubeVideoAsset.youtubeVideoId") or "")
        known = YOUTUBE_ID.match(video)
        return "", f"https://www.youtube.com/watch?v={video}" if known else None
    return None


def _add_figures(line: Line, r: dict[str, Any]) -> None:
    line["spend"] += int(_g(r, "metrics.costMicros") or 0) / 1e6
    line["impressions"] += int(_g(r, "metrics.impressions") or 0)
    line["clicks"] += int(_g(r, "metrics.clicks") or 0)


def _rounded(line: Line) -> Line:
    known = line["purchases"] is not None
    return line | {
        "spend": round(line["spend"], 4),
        "purchases": round(line["purchases"], 2) if known else None,
        "purchase_value": round(line["purchase_value"], 2) if known else None,
    }

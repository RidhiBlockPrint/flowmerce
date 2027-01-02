"""Creative Strategist > Google (owner, 31 Dec 2026; CREATIVE_GOOGLE; part 5 of
docs/plans/creative-next-ads.md): which lines of the Google ads are shown most, which sell best and
which are worth replacing. Words first: pictures and videos are listed without advice.

The figures are Google's own, from the Ads job's daily read (ads/google_assets.py). They are not
judged by the winner rule of the Meta ads: one view shows several lines at once, so a line's
figures say how it did beside the others, never what it brought alone, and they are never added up.

A line is compared only with the lines of its own kind in its own ad:
* hardly shown: fewer views than HARDLY of the middle line of the team's, once the kind has
  FAIR_VIEWS views. Google already chose others; a line that sold more than its share is spared.
* sells less, or sells best: at most half, or at least one and a half times, the purchases its
  clicks bring the other lines, and further off than chance explains. Both the line and the others
  together need the clicks for FAIR_PURCHASES, so a few clicks on either side decide nothing.
Only the team's own lines are worth replacing: Google's own cannot be rewritten. New lines for them
are written by Claude, when a person asks (google_words.py).

Errors: a brand without a Google Ads account, a table still to be made and a read still to come are
said on the page. Any other database problem is raised for the page to show with Retry.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable
from statistics import median
from typing import Any

from ..ads import data
from ..ads.config import google_account, google_assets_on
from ..shipping.supabase import SupabaseError
from . import google_words
from .config import creative_config, store_for
from .service import InputError
from .version_words import BRAND_NAME
from .watch import CHANCE

KINDS = {  # Google's slot -> its name here and the longest line it takes
    "HEADLINE": ("Headline", 30),
    "LONG_HEADLINE": ("Long headline", 90),
    "DESCRIPTION": ("Description", 90),
}
HARDLY = 0.25
FAIR_VIEWS = 1000
FAIR_PURCHASES = 3
LESS, MORE = 0.5, 1.5

Row = dict[str, Any]


def page(brand: str) -> Row:
    """What the page shows: the ads that are on, their lines with a verdict, and their pictures and
    videos. `note` says why when there is nothing yet."""
    store_for(brand)  # an unknown brand is a 400
    empty: Row = {"brand": brand, "demo": False, "note": None, "ads": [], "media": []}
    if creative_config().demo:
        return empty | {"demo": True}
    key = f"google:{brand}"
    try:
        account = data.account(key)
        rows = data.google_lines(key) if account else []
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        return empty | {"note": "The table is still to be made: ads_google_assets.sql."}
    if not account or not rows:
        return empty | {"note": _why_nothing(brand, bool(account))}
    names = _ad_names(rows)
    return empty | {
        "from": rows[0]["window_from"],
        "to": rows[0]["window_to"],
        "currency": account["currency"],
        "ads": google_words.with_choices(brand, _ads(rows, names)),
        "writing": google_words.allowance(brand),
        "media": [_media(r, names) for r in rows if r["slot"] not in KINDS],
    }


def write_lines(brand: str, ad_id: str) -> Row:
    """Ask Claude for new lines in place of the ad's weak ones (costs money), and return the page
    with them."""
    ads = page(brand)["ads"]
    ad = next((a for a in ads if a["id"] == ad_id), None)
    if ad is None:
        raise InputError("This Google ad is not on the page any more: reload it.")
    google_words.write(brand, ad, ads)
    return page(brand)


def _why_nothing(brand: str, has_account: bool) -> str:
    if not has_account and google_account(brand) is None:
        return f"{BRAND_NAME[brand]} has no Google Ads account in Flowmerce."
    if not google_assets_on():
        return "The daily read of the Google ads is switched off (ADS_GOOGLE_ASSETS)."
    return "The lines arrive with the next daily read, for the Google ads that are on."


# ------------------------------------------------------------------ the ads and their lines
def _ads(rows: list[Row], names: dict[str, str]) -> list[Row]:
    """Each ad that is on, the most shown first, with its lines, the most shown first."""
    by_ad: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        if r["slot"] in KINDS:
            by_ad[r["group_id"]].append(r)
    ads = [
        {
            "id": ad_id,
            "name": names[ad_id],
            "campaign": lines[0]["campaign_name"],
            "channel": lines[0]["channel"],
            "strength": lines[0]["strength"],
            "salesKnown": any(r["purchases"] is not None for r in lines),
            "lines": judged(lines),
        }
        for ad_id, lines in by_ad.items()
    ]
    # Every view has a headline, so the most seen line is a fair size of the ad.
    return sorted(ads, key=lambda a: -max(line["views"] for line in a["lines"]))


def judged(rows: Iterable[Row]) -> list[Row]:
    """The lines of one ad, the most shown first, each compared with the others of its kind."""
    by_kind: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        by_kind[r["slot"]].append(r)
    lines = [_line(r, same) for same in by_kind.values() for r in same]
    return sorted(lines, key=lambda x: (-x["views"], x["words"]))


def _line(r: Row, same: list[Row]) -> Row:
    expected = _expected(r, same)
    kind, longest = KINDS[r["slot"]]
    return {
        "id": r["asset_id"],
        "kind": kind,
        "longest": longest,
        "words": r["words"],
        "byGoogle": bool(r["by_google"]),
        "views": int(r["impressions"]),
        "clicks": int(r["clicks"]),
        "cost": float(r["spend"]),
        "purchases": _number(r["purchases"]),
        "sales": _number(r["purchase_value"]),
        "expected": None if expected is None else round(expected, 1),
        "verdict": _verdict(r, same, expected),
    }


def _verdict(r: Row, same: list[Row], expected: float | None) -> str | None:
    """best, less (sells less) or hardly (hardly shown); None when nothing stands out."""
    sold = _number(r["purchases"])
    if expected is not None and sold is not None and _is_beyond_chance(r, same):
        if sold >= MORE * expected:
            return "best"
        if sold <= LESS * expected:
            return None if r["by_google"] else "less"
    sold_its_share = sold is not None and expected is not None and sold > expected
    if not r["by_google"] and not sold_its_share and _hardly_shown(r, same):
        return "hardly"
    return None


def _is_beyond_chance(r: Row, same: list[Row]) -> bool:
    """Whether the line's part of the kind's purchases is off its part of the clicks by more than
    luck: with no difference between lines, each purchase falls on a line as often as a click."""
    clicks = sum(int(x["clicks"]) for x in same)
    bought = sum(float(x["purchases"] or 0) for x in same)
    part = int(r["clicks"]) / clicks if clicks else 0.0
    if bought * min(part, 1 - part) < FAIR_PURCHASES:
        return False
    off = abs(float(r["purchases"] or 0) - bought * part)
    return off > CHANCE * math.sqrt(bought * part * (1 - part))


def _expected(r: Row, same: list[Row]) -> float | None:
    """The purchases this line's clicks would bring at the rate of the other lines of its kind;
    None when Google does not say who bought, or no other line was clicked."""
    others = [x for x in same if x is not r]
    clicks = sum(int(x["clicks"]) for x in others)
    if r["purchases"] is None or not clicks:
        return None
    return int(r["clicks"]) * sum(float(x["purchases"] or 0) for x in others) / clicks


def _hardly_shown(r: Row, same: list[Row]) -> bool:
    if sum(int(x["impressions"]) for x in same) < FAIR_VIEWS:
        return False
    middle = median(int(x["impressions"]) for x in same if not x["by_google"])
    return int(r["impressions"]) < HARDLY * middle


# ------------------------------------------------------------------ names, pictures and videos
def _ad_names(rows: Iterable[Row]) -> dict[str, str]:
    """A name for each ad; two of the same name get a number, so they can be told apart."""
    names = {r["group_id"]: r["group_name"] or r["campaign_name"] or "Ad" for r in rows}
    times = Counter(names.values())
    seen: Counter[str] = Counter()
    for ad_id in sorted(names):
        name = names[ad_id]
        seen[name] += 1
        if times[name] > 1:
            names[ad_id] = f"{name} ({seen[name]})"
    return names


def _media(r: Row, names: dict[str, str]) -> Row:
    return {
        "id": f"{r['group_id']}-{r['slot']}-{r['asset_id']}",
        "ad": r["group_id"],
        "adName": names[r["group_id"]],
        "video": "VIDEO" in r["slot"],
        "size": r["words"],
        "url": r["link"],
        "byGoogle": bool(r["by_google"]),
        "views": int(r["impressions"]),
        "clicks": int(r["clicks"]),
        "cost": float(r["spend"]),
        "purchases": _number(r["purchases"]),
    }


def _number(value: Any) -> float | None:
    return None if value is None else float(value)

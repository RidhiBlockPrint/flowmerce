"""What the Monday ideas are written from, besides the web: each store's voice and claims guide, its
real products with their photos, its own figures and what was already used (owner, 22 Dec 2026;
docs/plans/instagram-content-engine.md, sections 2, 3 and 11).

Figures: best-sellers of the last 90 days, and the Google searches that showed the store to people
in the US over the last 28 days (one Search Console query, US only; today's saved searches are
worldwide). They are business figures for the team's card and notes, never for public words.

Error strategy: quiet, logged and noted on the page: a figure source or the list of similar brands
that cannot be read is left out, and the ideas are written from the rest. A missing brand guide is
not quiet: engine.why_not refuses before anything is spent, because without it the sample put
private people on camera and invented a family recipe.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any, Final

from ..creative.prompts import brand_voice
from ..cro import competitors
from ..cro.config import cro_client
from ..seo.config import config as seo_config
from ..seo.integrations import google
from ..seo.services.image_prompts import small
from ..seo.services.sync import products_for
from ..shipping.supabase import SupabaseError
from . import best_sellers, data, engine_data
from .config import BRANDS
from .engine_checks import both_forms

log = logging.getLogger(__name__)

BRANDS_STUDIED: Final = 10  # per store (decision E5)
PRODUCTS_SHOWN: Final = 40
PHOTO_WIDTH: Final = 400  # about 200 tokens a photo
SEARCH_DAYS: Final = 28
SEARCH_LAG_DAYS: Final = 3  # Search Console's newest days are not final
SEARCHES_SHOWN: Final = 12
USED_DAYS: Final = 90  # nothing used in the last 90 days is proposed again
AHEAD_DAYS: Final = 120
# The kinds of product a week's list is drawn from in turn, so it is not all tablecloths.
KIND_WORDS: Final = (
    "tablecloth", "napkin", "runner", "placemat", "quilt", "pillow", "towel", "apron",
)  # fmt: skip


def guide(brand: str) -> str:
    """The brand's full voice and claims guide; '' when this copy of Flowmerce does not have it."""
    return brand_voice(brand)


def similar_brands(notes: list[str]) -> list[str]:
    """The names of the brands ticked in Competitors that compete with either store, each once."""
    try:
        ticked = competitors.compared_on_speed(competitors.competitor_list(cro_client()))
    except SupabaseError as e:
        log.warning("Instagram ideas: the competitor list was not read (%s)", e.message)
        notes.append("The list of similar brands could not be read.")
        return []
    names = [
        str(r["name"])
        for b in BRANDS
        for r in competitors.for_brand(ticked, b)[:BRANDS_STUDIED]
    ]  # fmt: skip
    return list(dict.fromkeys(names))


def products(brand: str, best: list[dict[str, Any]], week: date) -> dict[str, dict[str, str]]:
    """Up to PRODUCTS_SHOWN of the store's real products by code (P1, P2…), each with its photo:
    the best-sellers first, then each kind in turn. The rest of the list moves on every week, so
    the whole catalogue gets its turn."""
    live = {
        str(p["handle"]): p
        for p in products_for(brand)
        if p.get("handle") and p.get("image_url") and "sample" not in str(p["title"]).lower()
    }
    chosen = [p["id"] for p in best if p["id"] in live]
    chosen += [h for h in _by_kind_in_turn(live, week) if h not in chosen]
    return {
        f"P{n}": {
            "id": handle,
            "title": str(live[handle]["title"]),
            "photo": small(str(live[handle]["image_url"]), PHOTO_WIDTH),
        }
        for n, handle in enumerate(chosen[:PRODUCTS_SHOWN], 1)
    }


def _by_kind_in_turn(live: dict[str, Any], week: date) -> list[str]:
    kinds = [[h for h, p in live.items() if k in str(p["title"]).lower()] for k in KIND_WORDS]
    each = PRODUCTS_SHOWN // len(KIND_WORDS)
    turned = []
    for handles in kinds:
        start = (week.toordinal() // 7 * each) % len(handles) if handles else 0
        turned.append(handles[start:] + handles[:start])
    longest = max(map(len, turned), default=0)
    mixed = [handles[i] for i in range(longest) for handles in turned if i < len(handles)]
    return list(dict.fromkeys(mixed))


def figures(brand: str, now: datetime, notes: list[str]) -> tuple[dict[str, str], list[Any]]:
    """The store's own figures by code (F1, F2…), each as the exact sentence a card may show, and
    its best-sellers."""
    best = _best_sellers(brand, now, notes)
    lines = [f"{p['title']}: {p['units']} sold in the last 90 days" for p in best]
    lines += _us_searches(brand, now.date(), notes)
    return {f"F{n}": line for n, line in enumerate(lines, 1)}, best


def _best_sellers(brand: str, now: datetime, notes: list[str]) -> list[dict[str, Any]]:
    try:
        answer = best_sellers.best_sellers_page(brand, "90", now)
    except SupabaseError as e:
        log.warning("Instagram ideas: best-sellers of %s not read (%s)", brand, e.message)
        answer = {"available": False}
    if not answer["available"]:
        notes.append(f"{_name(brand)}'s best-sellers could not be read.")
        return []
    return [p for p in answer["products"] if p["units"] > 0]


def _us_searches(brand: str, today: date, notes: list[str]) -> list[str]:
    """The Google searches that showed the store most to people in the US, without the store's own
    name."""
    b = seo_config.brands[brand]
    if not google.gsc_configured(b):
        notes.append(f"Google searches are not connected for {_name(brand)}.")
        return []
    last = today - timedelta(days=SEARCH_LAG_DAYS)
    in_the_us = {"dimension": "country", "operator": "equals", "expression": "usa"}
    body = {
        "startDate": (last - timedelta(days=SEARCH_DAYS - 1)).isoformat(),
        "endDate": last.isoformat(),
        "dimensions": ["query"],
        "dimensionFilterGroups": [{"filters": [in_the_us]}],
        "type": "web",
        "rowLimit": 200,
    }
    try:
        rows = google.gsc_search_analytics(b, body).get("rows") or []
    except (google.GoogleApiError, RuntimeError) as e:
        log.warning("Instagram ideas: US Google searches of %s not read (%s)", brand, e)
        notes.append(f"{_name(brand)}'s US Google searches could not be read.")
        return []
    own_name = _name(brand).lower().split()
    other = [r for r in rows if not all(w in str(r["keys"][0]).lower() for w in own_name)]
    other.sort(key=lambda r: -int(r.get("impressions") or 0))
    return [
        f'"{r["keys"][0]}": our store was shown {int(r["impressions"]):,} times in US Google '
        f"searches in {SEARCH_DAYS} days"
        for r in other[:SEARCHES_SHOWN]
    ]


def used(brand: str, today: date) -> tuple[list[str], list[str]]:
    """What the store's new ideas must not repeat: the words of its ideas and posts of the last
    USED_DAYS, and the ideas the team passed, with why."""
    store = data.store(brand)
    ideas = engine_data.recent_ideas(store, today - timedelta(days=USED_DAYS))
    posts = data.posts_between(
        [store["id"]], today - timedelta(days=USED_DAYS), today + timedelta(days=AHEAD_DAYS)
    )
    seen = [form for i in ideas for form in both_forms(i)]
    passed = [
        f"{i['title']} ({i['pass_reason']})" if i.get("pass_reason") else str(i["title"])
        for i in ideas
        if i.get("engine_state") == engine_data.PASSED
    ]
    return [*seen, *(str(p["title"]) for p in posts)], passed


def _name(brand: str) -> str:
    return str(seo_config.brands[brand].name)

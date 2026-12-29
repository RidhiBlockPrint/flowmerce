"""What the Monday ideas are written from, besides the web: each store's voice and claims guide, its
real products with their photos, its own figures, what was already used, and what the team has
planned (owner, 22 Dec 2026; docs/plans/instagram-content-engine.md, sections 2, 3 and 11, and
instagram-content-planner-fixes.md, section 3).

Figures: best-sellers of the last 90 days, and the Google searches that showed the store to people
in the US over the last 28 days (one Search Console query, US only; today's saved searches are
worldwide). They are business figures for the team's card and notes, never for public words.

Error strategy: quiet, logged and noted on the page: a figure source, the month's focus or the list
of similar brands that cannot be read is left out, and the ideas are written from the rest. A
missing brand guide is not quiet: engine.check_can_read refuses before anything is spent, because
without it the sample put private people on camera and invented a family recipe.
"""

from __future__ import annotations

import logging
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Final

from ..creative.prompts import brand_voice, voice_text
from ..cro import competitors
from ..cro.config import cro_client
from ..seo.config import config as seo_config
from ..seo.integrations import google
from ..seo.services.image_prompts import small
from ..seo.services.sync import products_for
from ..shipping.supabase import SupabaseError
from . import best_sellers, data, engine_data, focus, service, week_plan, week_series
from .config import BRANDS, guides_dir
from .engine_checks import MonthPlan, both_forms
from .side_by_side import together

log = logging.getLogger(__name__)

Row = dict[str, Any]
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


# ------------------------------------------------------------------------ what is planned already
@dataclass(frozen=True)
class Ahead:
    """What the team has already decided for both stores' coming weeks."""

    until: date  # the last day looked at
    posts: list[Row]  # data.days_held
    ideas: list[Row]  # the ideas waiting for the team
    focus: list[Row]  # each month's focus, from this month on
    no_focus: str  # why the focus is missing; '' when it was read


def ahead(today: date) -> Ahead:
    """Read what is planned from this week on, for both stores."""
    stores = [data.store(b)["id"] for b in BRANDS]
    until = today + timedelta(days=AHEAD_DAYS)
    posts, ideas, (saved, no_focus) = together(
        lambda: data.days_held(stores, today, until),
        lambda: engine_data.open_ideas(stores),
        # one month more: the page also offers the month after the next ideas'
        lambda: focus.rows(stores, today.replace(day=1), until + timedelta(days=31)),
    )
    return Ahead(until, posts, ideas, saved, no_focus)


def calendar(brand: str, seen: Ahead, frame: Row) -> week_plan.StoreCalendar:
    """One store's calendar as the day rules read it. A post nobody touched since Fill month made it
    keeps no day: an approved idea fills it in."""
    store_id = data.store(brand)["id"]
    posts = [
        p
        for p in seen.posts
        if p["store_id"] == store_id and not week_series.is_untouched(p, brand)
    ]
    changed = [i for i in seen.ideas if i["store_id"] == store_id and int(i["version"]) > 1]
    return week_plan.StoreCalendar(
        series=frame["week_series"][brand] or week_series.suggested(frame["lists"]),
        taken=[str(p["publish_day"]) for p in posts] + [str(i["proposed_day"]) for i in changed],
        posts_a_week={
            str(r["month"])[:7]: int(r["posts_a_week"])
            for r in _focus_of(brand, seen)
            if r["posts_a_week"] is not None
        },
        script_on_time=service.script_on_time(frame),
    )


def why_no_ideas(brand: str, store: week_plan.StoreCalendar, monday: date, until: date) -> str:
    """Why the store gets no ideas in the week of `monday`, and when it does again."""
    if not store.series:
        return f"{_name(brand)} has no weekly series that fits the lists: set it on Lists."
    opens = week_plan.next_open_week(store, monday, until)
    weeks = range(week_plan.FIRST_WEEK, week_plan.LAST_WEEK + 1)
    starts = [monday + n * week_plan.A_WEEK for n in weeks]
    none_wanted = [w for w in starts if store.posts_a_week.get(f"{w:%Y-%m}") == 0]
    if none_wanted:
        why = f"{_name(brand)}'s focus asks for 0 posts a week in {none_wanted[0]:%B}."
    elif opens is None:
        why = f"{_name(brand)} needs no new ideas in the coming weeks."
    else:
        why = f"{_name(brand)} is planned to {_said(opens[1] - timedelta(days=1))}."
    if opens is None:
        return why
    reading, week = opens
    return f"{why} New ideas start on Monday {_said(reading)}, for the week of {_said(week)}."


def to_push(brand: str, seen: Ahead, days: Sequence[week_plan.IdeaDay]) -> dict[str, Row]:
    """The saved focus of each month the days are in, by month, where it names products to push."""
    months = {f"{d.day:%Y-%m}" for d in days}
    found = {str(r["month"])[:7]: r for r in _focus_of(brand, seen) if r["products"]}
    return {m: r for m, r in sorted(found.items()) if m in months}


def month_plans(
    brand: str, saved: dict[str, Row], shown: dict[str, dict[str, str]], notes: list[str]
) -> dict[str, MonthPlan]:
    """Each month's plan as an idea may rest on it: only with a product that is among those `shown`
    to Claude, which are in the shop with a photo. The others are named on the page."""
    code_of = {p["id"]: code for code, p in shown.items()}
    plans, gone = {}, set()
    for month, row in saved.items():
        codes = frozenset(code_of[p["id"]] for p in row["products"] if p["id"] in code_of)
        gone |= {str(p["title"]) for p in row["products"] if p["id"] not in code_of}
        if codes:
            name = f"{date.fromisoformat(f'{month}-01'):%B}"
            plans[month] = MonthPlan(name, str(row["coming"] or ""), codes)
    if gone:
        named = ", ".join(sorted(gone))
        notes.append(f"{_name(brand)}: not in the shop with a photo, so not used: {named}.")
    return plans


def _focus_of(brand: str, seen: Ahead) -> list[Row]:
    store_id = data.store(brand)["id"]
    return [r for r in seen.focus if r["store_id"] == store_id]


def _said(day: date) -> str:
    return f"{day.day} {day:%B}"


# ------------------------------------------------------------------------------- voice and products
def guide(brand: str) -> str:
    """The brand's full voice and claims guide; '' when this copy of Flowmerce does not have it.
    With a folder of its own (config.guides_dir) Instagram reads that one only: a brand missing
    there is missing, so a half-done set-up is said on the button instead of hidden."""
    folder = guides_dir()
    if folder is None:
        return brand_voice(brand)
    try:
        text = voice_text(sorted((folder / brand).glob("*.md")))
    except (OSError, UnicodeDecodeError) as e:
        log.warning("Instagram: the brand guide of %s was not read (%s)", brand, e)
        return ""
    if not text:
        log.warning("Instagram: no brand guide of %s that can be read in %s", brand, folder)
    return text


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


def products(
    brand: str, best: list[dict[str, Any]], week: date, push: Collection[str] = ()
) -> dict[str, dict[str, str]]:
    """Up to PRODUCTS_SHOWN of the store's real products by code (P1, P2…), each with its photo:
    those the team wants to `push`, then the best-sellers, then each kind in turn. The rest of
    the list moves on every week, so the whole catalogue gets its turn."""
    live = {
        str(p["handle"]): p
        for p in products_for(brand)
        if p.get("handle") and p.get("image_url") and "sample" not in str(p["title"]).lower()
    }
    wanted = [*push, *(p["id"] for p in best)]
    chosen = [h for h in dict.fromkeys(wanted) if h in live]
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


def used(brand: str, today: date, rewritten: str | None = None) -> tuple[list[str], list[str]]:
    """What the store's new ideas must not repeat: the words of its ideas and posts of the last
    USED_DAYS, and the ideas the team passed, with why. When the list of the week `rewritten` is
    written again, that week's untouched ideas do not count: the new ones take their place."""
    store = data.store(brand)
    ideas = [
        i
        for i in engine_data.recent_ideas(store, today - timedelta(days=USED_DAYS))
        if rewritten is None or not _makes_room(i, rewritten)
    ]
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


def _makes_room(idea: Row, week: str) -> bool:
    untouched = idea["engine_state"] in (engine_data.PROPOSED, engine_data.RETIRED)
    return untouched and idea["week"] == week and int(idea["version"]) == 1


def _name(brand: str) -> str:
    return str(seo_config.brands[brand].name)

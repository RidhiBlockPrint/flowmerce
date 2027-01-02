"""Creative Strategist settings and the Supabase client for schema `creative`.

Supabase is the same project Shipping, CRO and Ads use; only the schema differs. Claude is the one
the SEO and CRO modules already use (ANTHROPIC_API_KEY), so no new credential and no new package.

New database (SHIPPING_SCHEMA=flowmerce, 2026-11-27): concepts are kept in
flowmerce.creative_concept and the ad figures are read from the Ads module's new tables
(ads_account, ads_ad, ads_creative, ads_daily); see service.py. Any other SHIPPING_SCHEMA keeps
the old `creative` and `ads` schemas.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from ..ads.config import BRAND_STORE, NEW_DB_SCHEMA, is_new_db

STORE_BRAND: dict[str, str] = {store: brand for brand, store in BRAND_STORE.items()}

__all__ = [
    "BRAND_STORE",
    "NEW_DB_SCHEMA",
    "STORE_BRAND",
    "CreativeConfig",
    "creative_client",
    "creative_config",
    "creative_schema",
    "is_new_db",
    "set_creative_client",
    "store_for",
]


def store_for(brand: str) -> str:
    """The ops.stores id for a brand id ('ridhi' -> 'RBP'). Raises ValueError for an unknown one."""
    store = BRAND_STORE.get(brand)
    if store is None:
        raise ValueError(
            f"Unknown brand {brand!r}; expected one of {', '.join(sorted(BRAND_STORE))}."
        )
    return store


# My creatives judges an ad from this many impressions. Below it the page still shows the row,
# marked as too early, rather than hiding it: hidden data makes people distrust the page. The other
# pages use the store's own rule (service.judging_rule).
MIN_IMPRESSIONS = 1000

# How many days of ad figures one round of insights reads. Four weeks covers a full weekly cycle
# without reaching back into a different season of the catalogue.
INSIGHT_DAYS = 28


def _int_env(key: str, default: int, low: int, high: int) -> int:
    try:
        value = int((os.environ.get(key) or "").strip() or default)
    except ValueError:
        return default
    return max(low, min(high, value))


@dataclass(frozen=True)
class CreativeConfig:
    """Tunable Creative settings (all optional in .env)."""

    insight_days: int  # how many complete days one round of insights reads
    max_concepts: int  # how many concepts one AI round may propose
    demo: bool  # show sample insights and concepts instead of reading ads.*


def creative_config() -> CreativeConfig:
    """Read the Creative settings from the environment.

    Demo follows whether the Ads module has a Meta account to read: while neither brand's account
    is configured there is nothing real to read, so the page shows samples and says so.
    """
    from ..ads.config import BRANDS, meta_account

    flag = (os.environ.get("CREATIVE_DEMO") or "").strip().lower()
    demo_mode = (os.environ.get("DEMO_MODE") or "").strip().lower() in ("true", "1", "yes")
    if flag in ("false", "0", "no"):
        demo = demo_mode  # DEMO_MODE wins: it must never show real figures
    elif flag in ("true", "1", "yes"):
        demo = True
    else:
        demo = demo_mode or not any(meta_account(b) for b in BRANDS)
    return CreativeConfig(
        insight_days=_int_env("CREATIVE_INSIGHT_DAYS", INSIGHT_DAYS, 7, 180),
        max_concepts=_int_env("CREATIVE_MAX_CONCEPTS", 5, 1, 20),
        demo=demo,
    )


# ------------------------------------------------------------ Supabase client (schema `creative`)
_creative: object | None = None


def creative_schema() -> str:
    """The schema Creative's client targets: `flowmerce` on the new database, else `creative`."""
    from ..shipping.config import shipping_config

    return NEW_DB_SCHEMA if shipping_config().schema == NEW_DB_SCHEMA else "creative"


def creative_client() -> object:
    """One shared Supabase client for schema `creative` (`flowmerce` on the new database;
    Shipping's client class and keys)."""
    global _creative
    if _creative is None:
        import dataclasses

        import httpx

        from ..cro.config import SUPABASE_KEEPALIVE
        from ..shipping.config import shipping_config
        from ..shipping.supabase import SupabaseClient

        transport = httpx.HTTPTransport(
            limits=httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10,
                keepalive_expiry=SUPABASE_KEEPALIVE,
            )
        )
        schema = creative_schema()
        if schema == NEW_DB_SCHEMA:  # new names and store ids (newdb.py, creative_tags.sql)
            from .newdb import NewDbCreative

            cls: type[SupabaseClient] = NewDbCreative
        else:
            cls = SupabaseClient
        _creative = cls(dataclasses.replace(shipping_config(), schema=schema), transport)
    return _creative


def set_creative_client(client: object | None) -> None:
    """Tests swap in a client with a fake transport."""
    global _creative
    close = getattr(_creative, "close", None)
    if _creative is not None and _creative is not client and callable(close):
        close()
    _creative = client


def version_briefs_on() -> bool:
    """Creative Strategist > Video briefs and Static briefs (owner, 9 Dec 2026, Phase 2 of the media
    buyer's sheets). Off until CREATIVE_VERSION_BRIEFS=on: switch it on locally first, then on
    Render; removing it undoes it (the pages say they are switched off)."""
    flag = (os.environ.get("CREATIVE_VERSION_BRIEFS") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def in_dollars_on() -> bool:
    """Creative Strategist in US dollars (owner, 11 Dec 2026; see dollars.py): Ridhi's rupee
    figures are shown in dollars at the rate on Ads > Rules. Off until CREATIVE_IN_DOLLARS=on:
    switch it on locally first, then on the Droplet. Removing it undoes it (rupees again; nothing
    stored is changed)."""
    flag = (os.environ.get("CREATIVE_IN_DOLLARS") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def creators_on() -> bool:
    """Creative Strategist > My creatives (owner, 14 Dec 2026; creators.py): the editors' and
    designers' own figures, with no money in them, and who made each ad. Off until
    CREATIVE_CREATORS=on: run new-database-sql/creative_makers.sql and access_creators_section.sql
    first, then switch it on locally, then on the Droplet. Removing it undoes it: the tab and its
    section in Settings → Team go away; who made which ad stays stored. A role saved in Settings →
    Team while it is off loses its My creatives level: give it again after switching back on."""
    flag = (os.environ.get("CREATIVE_CREATORS") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def to_make_on() -> bool:
    """Creative Strategist > To make (owner, 22 Dec 2026; board.py, cards.py): the board of work
    from idea to live ad. Off until CREATIVE_TO_MAKE=on: run new-database-sql/creative_cards.sql
    first, then switch it on locally, then on the Droplet. Removing it undoes it: the page goes and
    the weekly plan works as before; the cards stay stored."""
    flag = (os.environ.get("CREATIVE_TO_MAKE") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def test_plan_on() -> bool:
    """The test plan and the result on every card of To make (owner, 29 Dec 2026; test_plan.py,
    docs/plans/creative-next-ads.md part 4), the lessons given to Claude, and words approved only by
    somebody with Creative Strategist access who does not own the card. Off until
    CREATIVE_TEST_PLAN=on (and CREATIVE_TO_MAKE): run new-database-sql/creative_card_result.sql
    first, then switch it on locally, then on the Droplet. Removing it undoes it: the cards are as
    before and stored results stay stored."""
    flag = (os.environ.get("CREATIVE_TEST_PLAN") or "").strip().lower()
    return to_make_on() and flag in ("on", "1", "true", "yes")


def tag_details_on() -> bool:
    """Step 2 of the Creative redesign (owner, 22 Dec 2026; creative_groups.py): copies of an ad
    share their tags, ads get a product type, an offer and an audience, and Ad tags opens with the
    creatives to fix first. Off until CREATIVE_TAG_DETAILS=on: run
    new-database-sql/creative_tag_details.sql first, then switch it on locally, then on the
    Droplet. Removing it undoes it: the pages are as before and saved tags stay stored."""
    flag = (os.environ.get("CREATIVE_TAG_DETAILS") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def video_details_on() -> bool:
    """What happens in an ad's video (step 4 of the Creative redesign, part A, owner 22 Dec 2026;
    video_details.py, docs/plans/creative-material.md): on Winners, on a brief and in Claude's
    ideas. Off until CREATIVE_VIDEO_DETAILS=on: run new-database-sql/creative_video_details.sql
    first, then switch it on locally, then on the Droplet. A video is read only when a person
    presses Read, and that costs money. Removing it undoes it: the pages are as before, saved notes
    stay stored."""
    flag = (os.environ.get("CREATIVE_VIDEO_DETAILS") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def footage_on() -> bool:
    """Footage from Dropbox and the product's price, sizes, photos and units sold on a brief (step 4
    of the Creative redesign, part B, owner 22 Dec 2026; footage.py, product_facts.py). Off until
    CREATIVE_FOOTAGE=on: run new-database-sql/creative_footage.sql first, then switch it on locally,
    then on the Droplet. Removing it undoes it: what was attached stays stored."""
    flag = (os.environ.get("CREATIVE_FOOTAGE") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def reviews_on() -> bool:
    """Customer words: the stores' reviews from Judge.me, sorted by product type (step 4 of the
    Creative redesign, part C, owner 22 Dec 2026; reviews.py, review_themes.py). Off until
    CREATIVE_REVIEWS=on: run new-database-sql/creative_reviews.sql and add RIDHI_JUDGEME_TOKEN and
    CPC_JUDGEME_TOKEN first, then switch it on locally, then on the Droplet. Removing it undoes
    it: the reviews and themes stay stored."""
    flag = (os.environ.get("CREATIVE_REVIEWS") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def winners_on() -> bool:
    """Creative Strategist > Winners (step 3 of the Creative redesign, owner 22 Dec 2026;
    winners.py, docs/plans/creative-winners-and-to-make.md): a picture card per creative with what
    sold, why, and where viewers left. Off until CREATIVE_WINNERS=on: switch it on locally first,
    then on the Droplet. Removing it undoes it: the page leaves the sidebar, nothing is stored."""
    flag = (os.environ.get("CREATIVE_WINNERS") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def faded_on() -> bool:
    """Winners marks a losing ad that sold well before the chosen dates as Faded, and Claude is told
    to refresh it rather than drop the idea (owner, 22 Dec 2026; winners.faded). Off until
    CREATIVE_FADED=on: switch it on locally first, then on the Droplet. Removing it undoes it:
    nothing is stored."""
    flag = (os.environ.get("CREATIVE_FADED") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def fix_ads_on() -> bool:
    """Winners says what to do about every ad that had a fair test: keep it, fix it or stop remaking
    it, and what it is lacking ("Fix this ad", owner, 31 Dec 2026; diagnosis.py,
    docs/plans/creative-next-ads.md). Off until CREATIVE_FIX_ADS=on: switch it on locally first,
    then on the Droplet. Removing it undoes it: nothing is stored."""
    flag = (os.environ.get("CREATIVE_FIX_ADS") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def fresh_ideas_on() -> bool:
    """The AI pack and the weekly plan may hold up to two ideas our own ads have not tested, each
    from a source Flowmerce names: an occasion, a best-seller or the season (owner, 31 Dec 2026;
    fresh_facts.py, docs/plans/creative-next-ads.md). Off until CREATIVE_FRESH_IDEAS=on: switch it
    on locally first, then on the Droplet. Removing it undoes it: ideas already saved stay."""
    flag = (os.environ.get("CREATIVE_FRESH_IDEAS") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def trend_study_on() -> bool:
    """Once a month Claude studies outside trends, and a fresh idea may rest on what it found
    (owner, 31 Dec 2026; trend_study.py, docs/plans/creative-next-ads.md, part 3 B). PAID: at
    most $3 a month, and switching it on starts the first study within a few minutes on the copy
    that runs the jobs. Off until CREATIVE_TREND_STUDY=on; without
    CREATIVE_FRESH_IDEAS nothing would read it, so it stays off then too. Removing it undoes it:
    ideas already saved stay."""
    flag = (os.environ.get("CREATIVE_TREND_STUDY") or "").strip().lower()
    return flag in ("on", "1", "true", "yes") and fresh_ideas_on()


def google_on() -> bool:
    """Creative Strategist > Google (owner, 31 Dec 2026; google_page.py,
    docs/plans/creative-next-ads.md, part 5): which lines of the Google ads are shown, sell or are
    worth replacing. Off until CREATIVE_GOOGLE=on: run new-database-sql/ads_google_assets.sql and
    switch ADS_GOOGLE_ASSETS on first, which fills it. Removing it undoes it: nothing is stored."""
    flag = (os.environ.get("CREATIVE_GOOGLE") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")


def competitor_ads_on() -> bool:
    """Creative Strategist > Competitor ads (owner, 10 Dec 2026; docs/plans/competitors.md): the
    team logs competitors' ads by hand, tagged like our own. Off until CREATIVE_COMPETITOR_ADS=on:
    switch it on locally first, then on the Droplet, after new-database-sql/competitors.sql has run.
    Removing it undoes it: the tab leaves the sidebar, logged ads and screenshots stay stored."""
    flag = (os.environ.get("CREATIVE_COMPETITOR_ADS") or "").strip().lower()
    return flag in ("on", "1", "true", "yes")

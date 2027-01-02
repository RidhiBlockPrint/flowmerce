"""Instagram settings: the switch, the brand ↔ store mapping and the shared database client.

The tables live in the new database only (schema `flowmerce`,
new-database-sql/instagram_calendar.sql);
the client is Shipping's client class with Shipping's keys, like CRO and Creative.
"""

from __future__ import annotations

import dataclasses
import os
from pathlib import Path

import httpx

from ..seo.config import config as seo_config
from ..shipping.config import shipping_config
from ..shipping.supabase import SupabaseClient

NEW_DB_SCHEMA = "flowmerce"
# Brand id (the top-bar switch) -> flowmerce.store.code.
BRAND_STORE: dict[str, str] = {"ridhi": "RBP", "cpc": "CPC"}
BRANDS = tuple(BRAND_STORE)
# Owner's decision 3 (17 Dec 2026): the team works in India, so India's date decides "today" and
# "late"; a post's own date is in its store's time zone (flowmerce.store.timezone).
TEAM_TIMEZONE = "Asia/Kolkata"
# Same keep-alive as CRO's client: below Supabase's own 60 s idle limit.
SUPABASE_KEEPALIVE = 55.0
SWITCH_ON_WORDS = ("on", "1", "true", "yes")


def calendar_on() -> bool:
    """The Instagram module (owner, 17 Dec 2026). Off until INSTAGRAM_CALENDAR=on: run
    new-database-sql/instagram_calendar.sql and access_instagram_section.sql first, then switch it
    on locally, then on the Droplet. Removing it hides the module and its row in Settings → Team;
    everything the team wrote stays stored."""
    return (os.environ.get("INSTAGRAM_CALENDAR") or "").strip().lower() in SWITCH_ON_WORDS


def creator_work_on() -> bool:
    """Instagram > Creators and Collaborations (owner, 17 Dec 2026; plan:
    docs/plans/instagram-creators.md). Off until INSTAGRAM_CREATOR_WORK=on, and only while
    INSTAGRAM_CALENDAR is on too (they live in the Instagram module). Run
    new-database-sql/instagram_creator_work.sql first. Switching it off hides both pages and Today's
    Creators group; everything the team wrote stays stored."""
    on = (os.environ.get("INSTAGRAM_CREATOR_WORK") or "").strip().lower() in SWITCH_ON_WORDS
    return on and calendar_on()


def sales_on() -> bool:
    """Instagram > Sales and the tracked links (owner, 18 Dec 2026; plan:
    docs/plans/instagram-sales-and-creator-finder.md, phase A). Off until INSTAGRAM_SALES=on, and
    only while INSTAGRAM_CALENDAR is on too. Run new-database-sql/instagram_sales.sql first.
    Switching it off hides the page, the Tracked links card and the post's link button; it stores
    nothing, so there is nothing to undo."""
    on = (os.environ.get("INSTAGRAM_SALES") or "").strip().lower() in SWITCH_ON_WORDS
    return on and calendar_on()


def stage_panel_on() -> bool:
    """The calmer post panel (owner, 18 Dec 2026; plan: docs/plans/instagram-post-panel.md): a post
    opens on its current stage, the calendar shows stage cards, a new Story starts with Script
    Skipped and Send back needs a note. Off until INSTAGRAM_STAGE_PANEL=on, and only while
    INSTAGRAM_CALENDAR is on too. Switched off, the old panel, chips and rules are back; Stories
    made while it was on keep Script Skipped until the team sets it back to To do."""
    on = (os.environ.get("INSTAGRAM_STAGE_PANEL") or "").strip().lower() in SWITCH_ON_WORDS
    return on and calendar_on()


def new_look_on() -> bool:
    """The Flowmerce look for Instagram (owner, 21 Dec 2026; plan: docs/plans/instagram-look.md):
    Today's plan card and figures, format icons and step dots on the work rows. Off until
    INSTAGRAM_NEW_LOOK=on, and only while INSTAGRAM_CALENDAR is on too. Switched off, the pages look
    as before and the work lists stop reading each post's steps; it stores nothing."""
    on = (os.environ.get("INSTAGRAM_NEW_LOOK") or "").strip().lower() in SWITCH_ON_WORDS
    return on and calendar_on()


def content_page_on() -> bool:
    """Instagram > Content (owner, 21 Dec 2026; plan: docs/plans/instagram-content-board.md): one
    board with Ideas, Script, Shoot & edit and Verification in place of the four pages. Off until
    INSTAGRAM_CONTENT_PAGE=on, and only while INSTAGRAM_CALENDAR is on too. Switched off, the four
    pages are back exactly as before; it stores nothing."""
    on = (os.environ.get("INSTAGRAM_CONTENT_PAGE") or "").strip().lower() in SWITCH_ON_WORDS
    return on and calendar_on()


def content_engine_on() -> bool:
    """This week's ideas on Instagram > Content (owner, 22 Dec 2026; plan:
    docs/plans/instagram-content-engine.md, part A): once a week Flowmerce reads what is current in
    the United States with Claude and proposes ideas, which a person approves. It spends money (at
    most $10 a week) and sends the brand guides to Claude. Off until INSTAGRAM_CONTENT_ENGINE=on,
    and only while the Content page and the calmer post panel are on. Run
    new-database-sql/instagram_content_engine.sql first. Switched off, the ideas leave Content and
    the weekly job stops; they and the posts made from them stay stored."""
    on = (os.environ.get("INSTAGRAM_CONTENT_ENGINE") or "").strip().lower() in SWITCH_ON_WORDS
    return on and content_page_on() and stage_panel_on()


def gemini_script_on() -> bool:
    """Google Gemini writes a post's script and camera angles, shot by shot, as text in the post's
    own boxes, which the team edits like any other words (owner, 24 Dec 2026;
    docs/plans/instagram-gemini-script.md). It spends money (at most $10 a week) and sends the brand
    guide and product photos to Google. Off until INSTAGRAM_GEMINI_SCRIPT=on, and only while the
    calmer post panel is on. It does not need INSTAGRAM_CONTENT_ENGINE, and never starts the weekly
    ideas. Needs instagram_script.sql and instagram_month_plan.sql (both run 22 Dec 2026). Switched
    off, the button leaves the post; the words written stay in its boxes."""
    on = (os.environ.get("INSTAGRAM_GEMINI_SCRIPT") or "").strip().lower() in SWITCH_ON_WORDS
    return on and stage_panel_on()


def guides_dir() -> Path | None:
    """Instagram's own folder of brand guides, one folder a brand inside (INSTAGRAM_GUIDES_DIR), or
    None to read the shared guides of SEO & Blog. On the Droplet the guides are for Instagram only:
    in the shared folder the live blogs and Creative would start sending them to Claude too (owner,
    28 Dec 2026)."""
    folder = (os.environ.get("INSTAGRAM_GUIDES_DIR") or "").strip()
    return Path(folder) if folder else None


def scripts_on() -> bool:
    """Whether Flowmerce writes scripts at all: with Gemini, or as part of the content engine. The
    filming places belong to it: a script is written for one of them."""
    return gemini_script_on() or content_engine_on()


def edit_brief_on() -> bool:
    """Write edit brief on a Reel (owner, 22 Dec 2026; plan: docs/plans/instagram-edit-brief.md):
    a frame-by-frame plan for an editor, written from the raw clips with Google Gemini and Claude.
    It spends money (at most $6 a week on each) and sends the clips a person confirmed to Google,
    with their sound. Off until INSTAGRAM_EDIT_BRIEF=on, and only while the Content page and the
    calmer post panel are on. Run new-database-sql/instagram_edit_brief.sql first. Switched off, the
    box leaves the post and a brief being written stops at its next step; briefs stay stored."""
    on = (os.environ.get("INSTAGRAM_EDIT_BRIEF") or "").strip().lower() in SWITCH_ON_WORDS
    return on and content_page_on() and stage_panel_on()


def day_plan_on() -> bool:
    """The 2-day carousel and the 3-day Reel (owner, 29 Dec 2026; plan:
    docs/plans/instagram-day-plan.md): step dates count working days, every writer writes for the
    same reader, a carousel gets picture prompts for Higgsfield or Gemini, a Reel's edit brief has a
    21-second length and a prompt for Higgsfield, and a post can be given a time from the store's
    own visits. It spends nothing and sends nothing anywhere. Off until INSTAGRAM_DAY_PLAN=on.
    Switched off, the new parts leave the screens; step dates set meanwhile stay as they are."""
    on = (os.environ.get("INSTAGRAM_DAY_PLAN") or "").strip().lower() in SWITCH_ON_WORDS
    return on and calendar_on()


def work_page_on() -> bool:
    """Instagram > Work in place of Today, Edit and Remove on every post and idea, and the props
    lists (owner, 29 Dec 2026; plan: docs/plans/instagram-work-page.md). It spends nothing. Off
    until INSTAGRAM_WORK_PAGE=on, and only while INSTAGRAM_CALENDAR is on too. The stock beside a
    product also needs new-database-sql/instagram_prop_stock.sql. Switched off, Today is back and
    the buttons leave; posts and ideas removed meanwhile stay hidden until somebody brings them
    back."""
    on = (os.environ.get("INSTAGRAM_WORK_PAGE") or "").strip().lower() in SWITCH_ON_WORDS
    return on and calendar_on()


def gift_orders_on() -> bool:
    """Instagram > Gift orders, TEST ONLY (owner, 21 Dec 2026; plan:
    docs/plans/instagram-gift-orders.md): the social media team makes a gift order for a round, as
    Amazon MCF will take it, but nothing is sent to Amazon. Off until INSTAGRAM_GIFT_ORDERS=on, and
    only while INSTAGRAM_CREATOR_WORK is on (gifts belong to rounds). Run
    new-database-sql/instagram_gift_orders.sql first. Switched off, the page and the round's Send a
    gift button disappear; the test orders stay stored."""
    on = (os.environ.get("INSTAGRAM_GIFT_ORDERS") or "").strip().lower() in SWITCH_ON_WORDS
    return on and creator_work_on()


def gift_amazon_on() -> bool:
    """Amazon's stock now, prices and fee quotes on Gift orders (owner, 22 Dec 2026; plan:
    docs/plans/instagram-gift-go-live.md). Off until INSTAGRAM_GIFT_AMAZON=on, and only while
    INSTAGRAM_GIFT_ORDERS is on. Run new-database-sql/instagram_gift_go_live.sql first. It only
    reads and asks; keep it on once a real gift was sent, because the list reads those gifts'
    states with it. Switched off, the page is the plain test page again."""
    on = (os.environ.get("INSTAGRAM_GIFT_AMAZON") or "").strip().lower() in SWITCH_ON_WORDS
    return on and gift_orders_on()


def gift_send_on() -> bool:
    """REAL gift orders: Send gift to Amazon places an order that Amazon packs, ships and charges
    for (owner, 22 Dec 2026, L1). Off until INSTAGRAM_GIFT_SEND=on, and only while
    INSTAGRAM_GIFT_AMAZON is on; it also needs GIFT_ADDRESS_KEY and the store's Amazon keys.
    Switched off, nothing new is sent; gifts already with Amazon stay listed and can still be
    cancelled."""
    on = (os.environ.get("INSTAGRAM_GIFT_SEND") or "").strip().lower() in SWITCH_ON_WORDS
    return on and gift_amazon_on()


def gift_results_on() -> bool:
    """Gift totals, each gift's Amazon Attribution link, the weekly report and the results by
    creator (owner, 22 Dec 2026, part 4 of docs/plans/instagram-gift-go-live.md). Off until
    INSTAGRAM_GIFT_RESULTS=on, and only while INSTAGRAM_GIFT_AMAZON is on. Run
    new-database-sql/instagram_gift_results.sql first. Switched off, the figures and the question
    about a typed gift cost disappear; saved links and reports stay stored."""
    on = (os.environ.get("INSTAGRAM_GIFT_RESULTS") or "").strip().lower() in SWITCH_ON_WORDS
    return on and gift_amazon_on()


def gift_address_link_on() -> bool:
    """A creator's private address link: the public page /gift-address and its two calls (owner,
    22 Dec 2026, part 2 of docs/plans/instagram-gift-go-live.md). Off until
    INSTAGRAM_GIFT_ADDRESS_LINK=on, and only while INSTAGRAM_GIFT_ORDERS is on; it also needs
    GIFT_ADDRESS_KEY. Run new-database-sql/instagram_gift_address.sql first. Switched off, every
    link stops working; addresses already received are still deleted on time."""
    on = (os.environ.get("INSTAGRAM_GIFT_ADDRESS_LINK") or "").strip().lower() in SWITCH_ON_WORDS
    return on and gift_orders_on()


def gift_address_key() -> str:
    """The key that encrypts a creator's held address (GIFT_ADDRESS_KEY); '' when it is not set."""
    return (os.environ.get("GIFT_ADDRESS_KEY") or "").strip()


def storefront(brand: str) -> str:
    """The brand's shop address (ridhiblockprint.com), from SEO's brand settings: defined once."""
    return str(seo_config.brands[brand].storefront_domain)


_client: SupabaseClient | None = None


def instagram_client() -> SupabaseClient:
    """One shared Supabase client for schema `flowmerce`; connections stay open between pages."""
    global _client
    if _client is None:
        transport = httpx.HTTPTransport(
            limits=httpx.Limits(
                max_connections=10, max_keepalive_connections=5, keepalive_expiry=SUPABASE_KEEPALIVE
            )
        )
        _client = SupabaseClient(
            dataclasses.replace(shipping_config(), schema=NEW_DB_SCHEMA), transport
        )
    return _client


def set_instagram_client(client: SupabaseClient | None) -> None:
    """Use `client` for every Instagram read and write (tests); None goes back to the shared one."""
    global _client
    _client = client

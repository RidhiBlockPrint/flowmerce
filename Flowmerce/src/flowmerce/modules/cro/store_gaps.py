"""CRO > Action plan > "What to do now", the gaps found by looking at other stores (owner, 18 Dec
2026; docs/plans/cro-decisions.md, section 3). Nine gaps of our stores against 11 others:

* Flowmerce checks two itself, from what it already stores: two chat tools (tap_checks.py's facts)
  and product pages Google's daily phone test cannot finish (speed_tests.py's rows). Their cards
  come and go by themselves.
* The team checks seven (TEAM_GAPS): they sit in the theme, which our Shopify app may not read.
  Each card says when it was seen, how to check it in a minute, and stays until somebody presses
  "Fixed" (the recommendation status the Action plan already saves; no new table). Flowmerce cannot
  tell whether it really was fixed, so the card says who looks.

Larger changes wait until January (`holiday_rush`). Nothing here changes a store.

Errors: nothing fails loudly here. Facts that are missing, old or too few leave their check out and
are named by `not_judged`; a failed read is named by decisions.read_facts. Saving "Fixed" does fail
loudly, in service.set_rec_status.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, timedelta, tzinfo
from typing import Any

from . import data, speed_tests, tap_checks
from .config import cro_client, is_new_db

PREFIX = "store_gap:"  # the status keys of the team's gaps
SEEN_ON = date(2026, 12, 18)  # the day the stores were looked at
TEST_DAYS = 7  # Google's phone tests of the last days, today included
MIN_TESTS = 6  # product page tests before they are judged
UNFINISHED = 0.25  # a quarter of them not finished is too many

URGENT, FIRST, NORMAL, NEXT, UNSURE, LATER = range(6)  # where a card stands in the list


@dataclass(frozen=True)
class Card:
    """One decision. `unsure` says what the figures cannot settle; empty means sure. `seen` is the
    day the team's gap was seen, `check` how to look at it again, `wait` why not to start yet."""

    key: str
    title: str
    why: str
    steps: list[str]
    who: str = "Store team"
    needs_yes: bool = False
    unsure: str = ""
    watch: str = ""
    facts: list[str] = field(default_factory=list)
    order: int = NORMAL
    seen: date | None = None
    check: str = ""
    wait: str = ""


@dataclass(frozen=True)
class SiteFacts:
    """What Flowmerce already stores about our pages. `chats`: the chat tools named when there are
    two or more, "" for one or none, None when not known."""

    chats: str | None
    tests: int  # phone tests of product pages in the last TEST_DAYS days
    unfinished: int


def holiday_rush(today: date) -> bool:
    """15 November to the end of the year: no large change to the store (pure)."""
    return (11, 15) <= (today.month, today.day)


# ------------------------------------------------------------------------------ the team's gaps
def _timer(how: str, check: str) -> Card:
    return Card(
        key="restarting_timer",
        title="Stop the sale timer that starts again",
        why=f"{how} The sale does not end when the timer does, so it is not true. "
        "Shoppers notice, and it brings a legal risk.",
        steps=[
            "In the theme editor, find the sale timer and turn it off.",
            "To keep a timer, set it to the real last day of the sale, the same for everybody.",
        ],
        needs_yes=True,
        order=FIRST,
        check=check,
    )


def _button(px: int, more: list[str]) -> Card:
    return Card(
        key="add_to_cart_low",
        title="Move the Add to Cart button up",
        why="On a computer a shopper must scroll before Add to Cart shows. 10 of the 11 other "
        "stores we looked at show it at once.",
        steps=[
            "On the product page, use this order: price, size, Add to Cart, then the bundles.",
            *more,
            "Add it under Experiments with today's date, so its result is measured.",
        ],
        who="Developer",
        needs_yes=True,
        watch="Compare how many visitors add to cart in the 14 days before and after.",
        facts=[f"The button starts {px:,} px down the page; a computer screen is about 900 px"],
        order=NEXT,
        check="Open a tablecloth on a computer. Without scrolling, you should see the price, the "
        "sizes and Add to Cart.",
    )


def _delivery(today_says: str) -> Card:
    return Card(
        key="delivery_date",
        title="Say when the order arrives",
        why=f"{today_says} 8 of the 11 other stores show it on the product page.",
        steps=[
            "Ask the shipping team how many days a ready item and a made-to-order item take.",
            'Show "Order today, arrives by ..." beside Add to Cart.',
            "Write the same days on the homepage and in the shipping policy.",
        ],
        who="Store team, with the shipping team",
        needs_yes=True,
        watch="Compare how many carts reach the checkout in the 14 days before and after.",
        order=LATER,
        check="Open a tablecloth. Beside Add to Cart you should see when it arrives.",
    )


def _size_help(why: str, step: str) -> Card:
    return Card(
        key="size_help",
        title="Put the size help beside the sizes",
        why=f"{why} Size is hard to judge online, and a wrong size comes back.",
        steps=[step, "Add the picture that shows how far the cloth hangs to the product photos."],
        watch="Look at returns because of size after 4 weeks.",
        order=LATER,
        check="Open a tablecloth on a phone. The size help should be right beside the sizes.",
    )


WISHLIST = Card(
    key="wishlist",
    title='Try "Email me this" before adding a wishlist',
    why="6 of the 11 other stores let shoppers save a product for later. Ours do not.",
    steps=[
        'Put a small "Email me this" link on the 10 most visited products for 4 weeks.',
        "If people use it, choose a wishlist app then. If not, leave it.",
    ],
    needs_yes=True,
    unsure="None of our figures shows that our shoppers want it.",
    order=LATER,
    check='Open a product and look for "Save", a heart or "Email me this".',
)

# Per store (STORE_BRAND's codes), most important first. Wording: what was seen on SEEN_ON.
TEAM_GAPS: dict[str, tuple[Card, ...]] = {
    "RBP": (
        _timer(
            "The timer starts at 24 hours for every new visitor.",
            "Open the store in a private window and note the time left. Close it and open a new "
            "private window: the time must go on, not start at 24 hours.",
        ),
        _button(1319, ["On a computer, keep a small buying bar on the screen."]),
        _delivery(
            "The homepage says 3 to 10 days, the shipping policy says 5 to 12 business days, and "
            "the product page says nothing."
        ),
        _size_help(
            "The size guide is good, but it is behind a small link.",
            "Open the size guide from a clear button right under the sizes.",
        ),
        Card(
            key="size_filter",
            title="Let shoppers filter tablecloths by size",
            why="The tablecloth list can be filtered by price and colour only, but people need "
            "the size of their table.",
            steps=[
                "In Shopify, open the app that makes the filters (often Search & Discovery).",
                "Add Size to the filters, above Price.",
            ],
            order=LATER,
            check="Open the rectangle tablecloths on a phone and press Filter. Size should be "
            "there.",
        ),
        WISHLIST,
    ),
    "CPC": (
        Card(
            key="sold_claims",
            title='Take the false "sold" numbers off the store',
            why="The banner said 338, then 310, then 263 tablecloths sold in 24 hours. Our orders "
            "show 15 on 17 December. Shoppers notice, and a false number brings a legal risk.",
            steps=[
                'Turn off "... tablecloths sold in last 24 hrs" in the banner above the products.',
                'Turn off "... customers bought this in the last 7 days" under Add to Cart.',
                "If a number must stay, it has to come from our real orders. The review rating "
                "can take its place.",
            ],
            needs_yes=True,
            facts=[
                "Tablecloths sold on 17 Dec: 15. The banner said 263 to 338",
                "One product: 7 orders in 7 days. Its page said 60 customers",
            ],
            order=FIRST,
            check="Open the tablecloth list and one tablecloth in a private window. Neither line "
            "should be there.",
        ),
        _timer(
            "The timer reached zero on 18 Dec and began again at 24 hours.",
            "Note the time left today and look again tomorrow. It must be a day less, not back "
            "near 24 hours.",
        ),
        _button(1170, []),
        _delivery(
            "The homepage says when an order ships, but no product page says when it arrives."
        ),
        _size_help(
            "The size finder is good, but it is only in the menu and at the bottom of the page.",
            "Link the size finder right beside the sizes on every tablecloth.",
        ),
        WISHLIST,
    ),
}


def _team(store: str) -> list[Card]:
    return [
        replace(c, key=PREFIX + c.key, seen=SEEN_ON, facts=list(c.facts))
        for c in TEAM_GAPS.get(store, ())
    ]


# ------------------------------------------------------------------------- what Flowmerce checks
def _chats(store: str, site: SiteFacts) -> list[Card]:
    """More than one chat tool on our pages (pure)."""
    if not site.chats:
        return []
    covers = " On 18 Dec the chat also covered the price in the buying bar." * (store == "RBP")
    return [
        Card(
            key="two_chats",
            title="Keep one chat button",
            why=f"Our pages load more than one chat tool: {site.chats}. Each one takes room on "
            f"a phone and makes the page slower.{covers}",
            steps=[
                "Ask customer service which chat they answer, and keep that one.",
                "Turn the other one off in Shopify, under Apps (or in the Shopify Inbox settings).",
                "On a phone, check that the chat button does not cover the price or Add to Cart.",
            ],
            who="Store team, with customer service",
            needs_yes=True,
            order=NEXT,
        )
    ]


def _heavy_pages(site: SiteFacts) -> list[Card]:
    """Product pages Google's phone test often cannot finish (pure)."""
    if site.tests < MIN_TESTS or site.unfinished < site.tests * UNFINISHED:
        return []
    return [
        Card(
            key="heavy_pages",
            title="Make the product pages lighter",
            why=f"In the last {TEST_DAYS} days Google's phone test could not finish "
            f"{site.unfinished} of {site.tests} tests of our product pages. That usually means "
            "the page loads too much for a phone.",
            steps=[
                "Load a video only when the shopper taps it.",
                "Take out apps nobody uses any more.",
                "Site health shows the tests of every page.",
            ],
            who="Developer",
            needs_yes=True,
            watch=f"The test runs every day and this card counts {TEST_DAYS} days, so it can stay "
            "for up to a week after the pages are fixed.",
            order=LATER,
        )
    ]


def cards(store: str, today: date, site: SiteFacts | None) -> list[Card]:
    """Every gap of one store (pure)."""
    found = [*_chats(store, site), *_heavy_pages(site)] if site else []
    found += _team(store)  # after ours, so the wishlist, which matters least, stands last
    if not holiday_rush(today):
        return found
    return [replace(c, wait="Start in January") if c.order == LATER else c for c in found]


def not_judged(site: SiteFacts | None) -> list[str]:
    """What was read but is missing, old or too little to judge by (pure)."""
    if site is None:
        return []
    out = []
    if site.chats is None:
        out.append("chat tools on our pages (no recent read)")
    if site.tests < MIN_TESTS:
        out.append("how heavy product pages are (too few phone tests)")
    return out


# --------------------------------------------------------------------------- "Fixed" by the team
def split_fixed(
    answer: dict[str, Any], statuses: dict[str, dict[str, Any]], tz: tzinfo
) -> dict[str, Any]:
    """The answer with the gaps the team marked as fixed moved to `fixed` and the cards it ignored
    to `ignored`, newest first (pure: the kept answer itself is not changed). Only the team's gaps
    can be marked fixed (Flowmerce checks the others itself); an urgent card (a payment alert) is
    never hidden."""
    todo, fixed, ignored = [], [], []
    for c in answer["decisions"]:
        saved = statuses.get(c["key"]) or {}
        if c["key"].startswith(PREFIX) and saved.get("status") == "done":
            fixed.append({**c, "fixed_on": tap_checks.store_day(saved.get("updated_at"), tz)})
        elif saved.get("status") == "ignored" and not c.get("urgent"):
            ignored.append({**c, "fixed_on": tap_checks.store_day(saved.get("updated_at"), tz)})
        else:
            todo.append(c)
    for done in (fixed, ignored):
        done.sort(key=lambda c: c["fixed_on"] or "", reverse=True)
    return {**answer, "decisions": todo, "fixed": fixed, "ignored": ignored}


# ----------------------------------------------------------------------------------- the reading
def read_site(store: str, today: date) -> SiteFacts:
    """The stored facts of one store, in two small reads. Raises SupabaseError."""
    c = cro_client()
    if not is_new_db(c):  # both tables are on the new database only
        return SiteFacts(None, 0, 0)
    store_id = str(data.store_row(store, c)["id"])
    facts = tap_checks.fresh_facts(tap_checks.stored_row(store_id, c), today)
    rule: Callable[[dict[str, Any]], list[dict[str, Any]] | None] = next(
        k.rule for k in tap_checks.CHECKS if k.key == "two_chats"
    )
    found = rule(facts)
    chats = None if found is None else "".join(f["evidence"] for f in found[:1])
    rows = c.select(
        speed_tests.TABLE,
        [
            ("select", "status"),
            ("store_id", f"eq.{store_id}"),
            ("source", f"eq.{speed_tests.LAB}"),
            ("device", "eq.mobile"),
            ("page_path", "like./products/*"),
            ("status", "in.(ok,did_not_finish)"),  # a refused test says nothing about the page
            ("day", f"gte.{(today - timedelta(days=TEST_DAYS - 1)).isoformat()}"),
        ],
        limit=1000,
    ).rows
    return SiteFacts(
        chats=None if chats is None else chats.removeprefix("Chat tools: "),
        tests=len(rows),
        unfinished=sum(r["status"] == "did_not_finish" for r in rows),
    )

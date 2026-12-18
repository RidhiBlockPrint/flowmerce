"""Ads > Checks (team feedback, 12 Dec 2026; owner decided the details the same day): every live
Meta ad, and every new ABO ad set, checked for three set-up mistakes, as pure rules (no database, no
network, no clock: the inputs are passed in).

1. Wrong page: the ad's product (read from its ad set's name, then its campaign's name) against the
   page its link opens (the store's product or collection). Prints and colours may differ; the
   kind of product (quilt, tablecloth, runner ...) and a tablecloth's shape (square, rectangle,
   round, oval) may not.
2. Wrong offer or code: sale days that are over, a discount the live offer does not give (the live
   offer on Ads > Rules), and a code the store does not have live (Shopify's active codes).
3. Budget too high: a new ABO ad set (its oldest ad under NEW_DAYS days old) set above
   NEW_AD_SET_MAX_BUDGET a day. Ad sets in CBO campaigns share the campaign's budget and are not
   checked (owner, 12 Dec 2026).

Point 7 of the team's feedback (owner's choices, 12 Dec 2026: "every running and planned campaign
has the right landing page and the creatives it needs"):
4. Planned ads: ads built in Meta but not spending yet (`is_planned`) get checks 1-3 too, before
   money is spent on them.
5. Vertical version: an ad whose images and videos have no 9:16 one (`vertical_problem`); Meta
   crops it for Stories and Reels.
6. Video and still mix: a CBO scaling campaign whose live ads are all videos or all stills.
7. Ads per scaling ad set: a live CBO ad set with fewer live ads than the rules' scale_set_min_ads.
8. Fresh creative: a product line still spending with no new ad in the rules' fresh_ad_days.
9. Page loads: an ad whose clicks to the site reach the page less than page_load_min_pct of the
   time, once it has page_load_min_clicks clicks in 7 days (a rule of thumb, not Meta's).

A problem is a plain dict: check (page, offer, budget, vertical, mix, few_ads, fresh, page_load),
severity ("fix": clearly wrong; "look": Flowmerce cannot tell, so a person looks once), level (ad,
ad_set, campaign, line), problem and fix (plain words). Problems are worked out again on every
read, so a fixed ad leaves the list by itself.

Units: money in US dollars.
"""

from __future__ import annotations

import math
import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import urlparse

from . import claims_guard
from .metrics import discounts_in, stale_offer_reasons

# The team starts every new ad set at most this much a day (team feedback, 12 Dec 2026).
NEW_AD_SET_MAX_BUDGET = 20.0
# An ad set is new while its oldest ad is younger than this (the "new" of Ads > Campaigns).
NEW_DAYS = 7

# Kinds of product, each with the words that name it in an ad set, campaign, product or collection.
CATEGORIES: dict[str, tuple[str, ...]] = {
    "quilt": ("quilt", "quilts", "coverlet", "coverlets", "bedspread", "bedspreads"),
    "tree skirt": ("tree skirt", "tree skirts"),
    "runner": ("runner", "runners", "table runner", "table runners"),
    "napkin": ("napkin", "napkins"),
    "placemat": ("placemat", "placemats", "place mat", "place mats"),
    "pillow cover": ("pillow", "pillows", "cushion", "cushions"),
    "tablecloth": ("tablecloth", "tablecloths", "table cloth", "table cloths", "tc"),
}
# A tablecloth's shapes. A plain "tablecloth" with no shape word is the store's rectangle one.
SHAPES: dict[str, tuple[str, ...]] = {
    "square": ("square",),
    "rectangle": ("rectangle", "rectangular", "oblong"),
    "round": ("round",),
    "oval": ("oval",),
}
# A code in the ad's words: "use code XMAS20", "Coupon: SAVE10". Only upper-case codes count, so
# "use code below" is not read as a code.
# "Promo code", "coupon code" and "discount code" are read as one keyword, so the word "code" is
# never taken for the code (reviewer, 12 Dec 2026).
CODE_IN_TEXT = re.compile(
    r"\b(?:(?:promo|coupon|discount)\s+code|code|coupon|promo)\b\s*[:\-]?\s*[\"'“‘]?"
    r"([A-Za-z0-9]{3,20})\b",
    re.I,
)
# Words a code is never, though written in capitals after "code".
NOT_A_CODE = {"AT", "FOR", "AND", "THE", "NOW", "OFF", "SALE", "CODE", "COUPON", "PROMO"}


@dataclass(frozen=True)
class Kind:
    """What a name or a page is about: kinds of product and tablecloth shapes (either may be
    empty)."""

    categories: frozenset[str] = frozenset()
    shapes: frozenset[str] = frozenset()

    @property
    def known(self) -> bool:
        return bool(self.categories or self.shapes)


# ------------------------------------------------------------------ words
def kind_of(text: str) -> Kind:
    """The kinds of product and shapes a name or title names. "year-round" stays one word, so it
    is never "round"."""
    return _kind_of_words(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower()))


def kind_of_handle(handle: str) -> Kind:
    """The kinds of product and shapes a Shopify handle names: every hyphen separates words."""
    return _kind_of_words(re.findall(r"[a-z0-9]+", handle.lower()))


def _kind_of_words(words: list[str]) -> Kind:
    # "Round 2" in a name is a test round, not a round tablecloth.
    words = [
        w for w, after in zip(words, [*words[1:], ""], strict=True) if not _is_test_round(w, after)
    ]
    pairs = {f"{a} {b}" for a, b in zip(words, words[1:], strict=False)}
    found = set(words) | pairs

    def named(table: Mapping[str, tuple[str, ...]]) -> frozenset[str]:
        return frozenset(k for k, names in table.items() if found & set(names))

    categories, shapes = named(CATEGORIES), named(SHAPES)
    if "tablecloth" in categories or not categories:
        return Kind(categories, shapes)
    return Kind(categories, frozenset())  # "round" on a quilt or a runner is not a tablecloth shape


def _is_test_round(word: str, after: str) -> bool:
    return word == "round" and after.isdigit()


def ad_kind(ad_set: str, campaign: str) -> Kind:
    """The product an ad is for: its ad set's name, else its campaign's (owner, 12 Dec 2026)."""
    own = kind_of(ad_set)
    return own if own.known else kind_of(campaign)


# ------------------------------------------------------------------ the page a link opens
@dataclass(frozen=True)
class Page:
    """The store page an ad's link opens: kind is product, collection, home, other, unknown (a
    product Flowmerce has not read) or none (no link saved: not judged)."""

    kind: str
    label: str = ""
    what: Kind = Kind()
    on_sale: bool = True


PRODUCT_PATH = re.compile(r"/products/([a-z0-9][a-z0-9\-]*)", re.I)
COLLECTION_PATH = re.compile(r"/collections/([a-z0-9][a-z0-9\-]*)", re.I)


def page_of(
    link: str | None,
    products: Mapping[str, Mapping[str, Any]],
    collections: Mapping[str, Mapping[str, Any]],
) -> Page:
    """The page an ad's link opens, described from the store's saved products and collections.
    A collection's kind is its own name's, plus the kinds its products have."""
    if not link:
        return Page("none")
    path = urlparse(link).path or "/"
    if m := PRODUCT_PATH.search(path):
        handle = m.group(1).lower()
        p = products.get(handle)
        if p is None:
            return Page("unknown", handle)
        title = str(p.get("title") or handle)
        return Page("product", title, product_kind(handle, p), bool(p.get("active", True)))
    if m := COLLECTION_PATH.search(path):
        handle = m.group(1).lower()
        col = collections.get(handle) or {}
        own = _merge(kind_of(str(col.get("title") or "")), kind_of_handle(handle))
        if own.shapes:
            return Page("collection", str(col.get("title") or handle), own)
        members = [
            product_kind(h, p) for h in col.get("product_handles") or [] if (p := products.get(h))
        ]
        shapes = frozenset(s for k in members for s in k.shapes)
        cats = own.categories or frozenset(c for k in members for c in k.categories)
        return Page("collection", str(col.get("title") or handle), Kind(cats, shapes))
    return Page("home" if path.strip("/") == "" else "other", path)


def product_kind(handle: str, p: Mapping[str, Any]) -> Kind:
    """What one store product is, from its title, type and handle. The store names every other
    shape, so a tablecloth with no shape word is the rectangle one (as the Ads product lines read
    it: metrics.PRODUCT_LINES); this holds for the products of a collection too (live data, 12 Dec
    2026: a scallop collection of plain tablecloths and two round ones read as "round")."""
    text = f"{p.get('title') or ''} {p.get('product_type') or ''}"
    what = _merge(kind_of(text), kind_of_handle(handle))
    if "tablecloth" in what.categories and not what.shapes:
        return Kind(what.categories, frozenset({"rectangle"}))
    return what


def _merge(a: Kind, b: Kind) -> Kind:
    return Kind(a.categories | b.categories, a.shapes | b.shapes)


# ------------------------------------------------------------------ check 1: the page
def page_problem(ad: Kind, page: Page) -> dict[str, str] | None:
    """Why the page an ad opens is wrong for its product, or None when it fits (or the ad's name
    names no product, so there is nothing to compare)."""
    if page.kind == "none":
        # Ads made from an existing post keep their link in the post, which is not read: nothing
        # the team can fix here, so the page says how many were not checked (live data, 12 Dec
        # 2026: 36 of Ridhi's 126 live ads).
        return None
    if page.kind == "unknown":
        return _look(
            f"Opens /products/{page.label}, a product Flowmerce has not read from the store.",
            "Check the link opens a product that is on sale.",
        )
    if page.kind in ("home", "other"):
        where = "the home page" if page.kind == "home" else f"{page.label}"
        return _look(
            f"Opens {where}, not a product or collection page.",
            "Point the ad at the page of the product it shows.",
        )
    if not page.on_sale:
        return _fix(
            f"Opens {page.label}, which is no longer on sale in the store.",
            "Point the ad at a product that is on sale.",
        )
    if not ad.known:
        return None
    if ad.categories and page.what.categories and not ad.categories & page.what.categories:
        return _fix(
            f"The ad is for {_list(ad.categories)} but opens {page.label} "
            f"({_list(page.what.categories)}).",
            f"Point the ad at a {_list(ad.categories)} page.",
        )
    return _shape_problem(ad, page)


def _shape_problem(ad: Kind, page: Page) -> dict[str, str] | None:
    if not ad.shapes or ad.shapes & page.what.shapes:
        return None
    shown = page.what.shapes
    if not shown:
        if ad.shapes <= {"rectangle"}:
            return None  # a tablecloth with no shape word is the rectangle one
        return _look(
            f"The ad is for a {_list(ad.shapes)} tablecloth; {page.label} does not say its shape.",
            "Check the page shows the shape the ad shows.",
        )
    if len(shown) > 1:
        return _look(
            f"The ad is for a {_list(ad.shapes)} tablecloth; {page.label} shows {_list(shown)}.",
            f"Point the ad at the {_list(ad.shapes)} tablecloths.",
        )
    return _fix(
        f"The ad is for a {_list(ad.shapes)} tablecloth but opens {page.label} ({_list(shown)}).",
        f"Point the ad at a {_list(ad.shapes)} tablecloth page.",
    )


# ------------------------------------------------------------------ check 2: offer and code
def offer_problems(
    text: str,
    live_offer: str | None,
    live_codes: Collection[str] | None,
    today: date,
    max_offer_pct: float,
) -> list[dict[str, str]]:
    """What in an ad's words disagrees with the live offer: past sale days, a discount the live
    offer does not give, a code the store does not have live. `live_codes` None means Shopify's
    list could not be read, so codes are not judged; with no live offer the store's highest
    discount (the rules' max_offer_pct) is the limit, as before 12 Dec 2026."""
    live_pcts = set(discounts_in(live_offer or ""))
    out = [
        _fix(reason, "Use the live offer in the ad's text.")
        for reason in stale_offer_reasons(text, today, 0 if live_pcts else max_offer_pct)
    ]
    for pct in sorted(set(discounts_in(text)) - live_pcts if live_pcts else ()):
        higher = pct > max(live_pcts)
        problem = f'Offers {pct}% off; the live offer is "{live_offer}".'
        p = (
            _fix(problem, "Use the live offer in the ad's text.")
            if higher
            else _look(problem, "Check the ad's offer is still on in the store.")
        )
        # Named by the discount, not the words: editing the live offer on Rules must not turn every
        # offer problem into a new one and drop its "fixed" mark (tester review, 18 Dec 2026).
        out.append({**p, "key": f"pct{pct}"})
    if live_codes is not None:
        known = {c.upper() for c in live_codes} | set(codes_in(live_offer or ""))
        for code in codes_in(text):
            if code not in known:
                p = _fix(
                    f"Names the code {code}, which is not a live code in the store.",
                    "Use a live code, or remove the code from the ad.",
                )
                out.append({**p, "key": f"code-{code}"})
    return out


def claim_problems(
    text: str, confirmed: Collection[str], live_offer: str | None
) -> list[dict[str, str]]:
    """What in an ad's words claims something the owner has not confirmed for the brand (the
    claims guard, owner 17 Dec 2026; the list is claims_guard.CLAIMS), one fix per claim."""
    return [
        _fix(problem, "Take the claim out of the ad's text, or confirm it on Ads › Rules if true.")
        for problem in claims_guard.problems(text, confirmed, live_offer or "")
    ]


def codes_in(text: str) -> list[str]:
    """The discount codes an ad's words name, upper case, each once."""
    out: list[str] = []
    for raw in CODE_IN_TEXT.findall(text):
        code = raw.upper()
        if raw == code and code not in NOT_A_CODE and not code.isdigit() and code not in out:
            out.append(code)
    return out


# ------------------------------------------------------------------ check 3: a new ad set's budget
def budget_problem(
    campaign_type: str, daily_budget: float | None, oldest_ad: date | None, to: date
) -> dict[str, str] | None:
    """A new ABO ad set set above NEW_AD_SET_MAX_BUDGET a day (budget in US dollars)."""
    if campaign_type != "abo" or daily_budget is None or oldest_ad is None:
        return None
    if (to - oldest_ad).days >= NEW_DAYS or daily_budget <= NEW_AD_SET_MAX_BUDGET:
        return None
    return _fix(
        f"New ad set at ${daily_budget:,.0f}/day; new ad sets start at "
        f"${NEW_AD_SET_MAX_BUDGET:,.0f}/day at most.",
        f"Lower its daily budget to ${NEW_AD_SET_MAX_BUDGET:,.0f}.",
    )


# ------------------------------------------------------------------ check 4: planned ads
# Meta's states of an ad that is built but not spending: paused (itself, its ad set or campaign) or
# still being reviewed. An ad set scheduled to start later is "ACTIVE" in Meta and is checked as
# live already.
PLANNED_STATUSES = frozenset(
    {"PAUSED", "ADSET_PAUSED", "CAMPAIGN_PAUSED", "PENDING_REVIEW", "IN_PROCESS", "PREAPPROVED"}
)
# An ad built this many days ago or more and never live is left behind, not planned.
PLANNED_DAYS = 30


def is_planned(ad: Mapping[str, Any], made: date | None, today: date) -> bool:
    """An ad built in Meta in the last PLANNED_DAYS days that has never spent and is paused or in
    review (owner, 12 Dec 2026: "paused or scheduled in Meta"). `made` is its day of creation."""
    if ad.get("status") not in PLANNED_STATUSES or made is None:
        return False
    return (today - made).days < PLANNED_DAYS and not float(ad.get("lt_spend") or 0)


# ------------------------------------------------------------------ check 5: a vertical version
# Width divided by height at or under which a picture is vertical (9:16 is 0.5625).
VERTICAL_MAX_RATIO = 0.6
# The other shapes, by the same ratio: up to 0.9 is 4:5, up to 1.15 square, above that wide.
SHAPE_NAMES = ((VERTICAL_MAX_RATIO, "9:16"), (0.9, "4:5"), (1.15, "square"))


def vertical_problem(media: Iterable[Mapping[str, Any]]) -> dict[str, str] | None:
    """An ad none of whose images or videos is vertical, or None. Not judged while any picture's
    size is unknown, or when the ad has no pictures of its own (shown from a post, a carousel)."""
    pictures = [m for m in media if m.get("kind") in ("image", "video")]
    if not pictures or not all(m.get("width") and m.get("height") for m in pictures):
        return None
    shapes = {shape_of(int(m["width"]), int(m["height"])) for m in pictures}
    if "9:16" in shapes:
        return None
    kinds = " and ".join(sorted({"video" if m["kind"] == "video" else "image" for m in pictures}))
    verb = "is" if len(pictures) == 1 else "are"
    return _fix(
        f"No vertical (9:16) version: its {kinds} {verb} {_list(shapes)}.",
        "Add a 9:16 version for Stories and Reels; without one Meta crops this one to fit.",
    )


def shape_of(width: int, height: int) -> str:
    """A picture's shape name from its width and height."""
    ratio = width / height
    return next((name for limit, name in SHAPE_NAMES if ratio <= limit), "wide")


# ------------------------------------------------------------------ check 6: video and still mix
def mix_problem(formats: Collection[str]) -> dict[str, str] | None:
    """A scaling campaign whose live ads (`formats`: "video" or "image" each) are all one kind,
    or None. A campaign with one live ad is left to the ads-per-ad-set check."""
    kinds = set(formats)
    if len(formats) < 2 or len(kinds) != 1:
        return None
    only, other = ("videos", "still images") if kinds == {"video"} else ("still images", "videos")
    return _fix(
        f"All {len(formats)} live ads are {only}.",
        f"Add {other}: Meta then shows each person the kind they respond to.",
    )


# ------------------------------------------------------------------ check 7: ads per scaling ad set
def few_ads_problem(live_ads: int, least: int) -> dict[str, str] | None:
    """A live scaling ad set holding fewer than `least` live ads (an ad set with none is not
    spending, so it is left alone)."""
    if live_ads == 0 or live_ads >= least:
        return None
    short = least - live_ads
    return _fix(
        f"{live_ads} live ad{'' if live_ads == 1 else 's'} in a scaling ad set; the team runs at "
        f"least {least}.",
        f"Add {short} more proven ad{'' if short == 1 else 's'} to it.",
    )


# ------------------------------------------------------------------ check 8: fresh creative
def stale_line_problem(newest: date | None, today: date, days: int) -> dict[str, str] | None:
    """A product line whose newest ad was made `days` days ago or more, or None."""
    if newest is None or (today - newest).days < days:
        return None
    return _fix(
        f"No new ad in {(today - newest).days} days; the newest was made on "
        f"{newest.day} {newest:%b %Y}.",
        f"Launch new ads for it; the team adds new ones at least every {days} days.",
    )


# ------------------------------------------------------------------ check 9: page loads
def page_load_problem(
    clicks: int, page_views: int, r: Mapping[str, float]
) -> dict[str, str] | None:
    """An ad whose clicks to the site in 7 days reach the page less than page_load_min_pct of the
    time, once it has page_load_min_clicks clicks; None otherwise."""
    if clicks < r["page_load_min_clicks"] or not clicks:
        return None
    share = page_views / clicks * 100
    if share >= r["page_load_min_pct"]:
        return None
    # Rounded down, so 69.7% never reads as the 70% limit (reviewer, 12 Dec 2026).
    return _look(
        f"Only {page_views:,} of {clicks:,} clicks to the site in 7 days reached the page "
        f"({math.floor(share)}%; the team looks under {r['page_load_min_pct']:.0f}%).",
        "Open the ad's link on a phone: a slow, broken or redirected page loses the click.",
    )


# ------------------------------------------------------------------ the list
SEVERITY_ORDER = {"fix": 0, "look": 1}


def ranked(problems: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Clearly wrong first, then by money spent in the last 7 days, then by name."""
    return sorted(
        (dict(p) for p in problems),
        key=lambda p: (SEVERITY_ORDER[p["severity"]], -float(p.get("spend_7d") or 0), p["name"]),
    )


def _fix(problem: str, fix: str) -> dict[str, str]:
    return {"severity": "fix", "problem": problem, "fix": fix}


def _look(problem: str, fix: str) -> dict[str, str]:
    return {"severity": "look", "problem": problem, "fix": fix}


def _list(values: Iterable[str]) -> str:
    items = sorted(values)
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} or {items[-1]}"

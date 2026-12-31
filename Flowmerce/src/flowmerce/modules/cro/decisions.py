"""CRO > Action plan > "Decisions" (owner, 18 Dec 2026; docs/plans/cro-decisions.md, read only).

The person who runs Flowmerce is a developer, not a shop manager. So this part does not ask: it
looks at the store's own figures and says what to do, why, who does it and whether the manager must
say yes, with a message ready to send. Rules only, no Claude and no cost. It never changes the
store. Five checks:

1. old codes: a sale code still running after its sale, beside the code the homepage advertises
2. many offers: the homepage shows another store-wide "N% off" beside the main offer
3. discounts: we gave more discount than before, but a visit did not earn more
4. spend offer: "Spend $500, get ..." when the average order is far below it
5. wrong words: a past season, or worldwide shipping when the checkout ships to a few countries

The gaps found by looking at other stores are store_gaps.py, the two payment alerts are
payment_alert.py; their cards stand in the same list, the alerts first.

A finding the figures cannot settle is marked not sure and says what to look at first.

Errors: nothing here fails loudly. A source that cannot be read leaves its checks out and names
them in `not_checked` (logged), so "no decisions" is never shown for something nobody looked at.
Switched off (CRO_DECISIONS), the part is not shown and nothing is read.
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ..seo.config import config as brands
from . import (
    conversion,
    data,
    homepage_offers,
    metrics,
    payment_alert,
    products,
    promo_codes,
    shopify,
    store_gaps,
)
from .config import STORE_BRAND, cro_client, is_new_db
from .periods import days_window
from .store_gaps import UNSURE, URGENT, Card, SiteFacts

log = logging.getLogger(__name__)
Days = tuple[date, date]
Section = dict[str, Any]

WEEK_DAYS = 7  # code use is judged on the last 7 complete days: what shoppers do now
COMPARE_DAYS = 28  # discounts and sales per visit: 28 complete days against the 28 before
MIN_CODE_ORDERS = 5  # orders in the week before an old code is worth a decision
MIN_VISITS = 1000  # in each period, before sales per visit is compared
MIN_ORDERS = 100  # in each period, before averages are compared
DISCOUNT_ROSE = 1.2  # discounts up by a fifth or more
VISIT_FLAT = 1.02  # sales per visit up by less than 2% counts as no better
SPEND_FAR = 2.0  # a spend offer from twice the average order is far away
SPEND_USED = 0.05  # unless at least this share of the orders reaches it anyway
SPEND_REACH = 1.3  # a reachable spend offer: about a third above the average order
REWARD_SHARE = 0.10  # the reward suggested with it, as a share of the amount
WORLD_COUNTRIES = 100  # "worldwide" is fair from this many countries
HOME_OLD_DAYS = 8  # the homepage is read weekly: an older read is marked not sure
HOME_TOO_OLD_DAYS = 21  # and one older than this is not used

HOME_TABLE = "cro_homepage_read"

# When a season's words are out of date. `over_from` is a little after the day itself (sales run on
# for a few days); `over_to` is before shops start to prepare the next one, so "Fall" is not called
# over in August. Days between the two ends are left alone, also by the codes.
_MonthDay = tuple[int, int]


@dataclass(frozen=True)
class Season:
    """One season: its words on a page, its letters in a code, and the days it is over."""

    word: str
    on_page: re.Pattern[str]
    in_code: re.Pattern[str]
    over_from: _MonthDay
    over_to: _MonthDay

    def over(self, today: date) -> bool:
        """Whether the season is clearly over on this day."""
        at = (today.month, today.day)
        if self.over_from <= self.over_to:
            return self.over_from <= at <= self.over_to
        return at >= self.over_from or at <= self.over_to  # runs past the new year


def _words(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.I)


SEASONS: tuple[Season, ...] = (
    Season("New Year", _words(r"\bnew\s+year"), re.compile(r"NEWYEAR"), (1, 16), (11, 15)),
    Season("Valentine's Day", _words(r"valentine"), re.compile(r"VALENTINE"), (2, 16), (12, 15)),
    Season(
        "Mother's Day", _words(r"mother.?s\s+day"), re.compile(r"MOTHERS?DAY"), (5, 16), (3, 15)
    ),
    Season(
        "July 4th",
        _words(r"july\s+4|4th\s+of\s+july|fourth\s+of\s+july"),
        re.compile(r"JULY4|4JULY|4THOFJULY"),
        (7, 8),
        (5, 31),
    ),
    Season("Halloween", _words(r"hallowe.?en"), re.compile(r"HALLOWEEN|SPOOKY"), (11, 8), (7, 31)),
    Season("Thanksgiving", _words(r"thanksgiving"), re.compile(r"THANKSGIVING"), (12, 1), (8, 31)),
    Season(
        "Fall",
        _words(
            r"\b(?:fall|autumn)\s+(?:collection|decor|table|favou?rites|edit|sale|and|celebration)"
            r"|\b(?:for|this|your)\s+(?:fall|autumn)\b"
        ),
        re.compile(r"^FALL\d|AUTUMN"),
        (12, 1),
        (7, 31),
    ),
    Season(
        "Black Friday",
        _words(r"black\s*friday|\bbfcm\b"),
        re.compile(r"^BLACK\d|BLACKFRIDAY|BFCM"),
        (12, 8),
        (9, 30),
    ),
    Season(
        "Cyber Monday",
        _words(r"cyber\s*(?:monday|week)"),
        re.compile(r"CYBER"),
        (12, 8),
        (9, 30),
    ),
    # until the end of June: "Christmas in July" is a real sale, and shops start in August
    Season(
        "Christmas", _words(r"christmas|\bxmas"), re.compile(r"XMAS|CHRISTMAS"), (12, 28), (6, 30)
    ),
)


def season_over(words: str, today: date) -> bool:
    """Whether the words name a season that is over on this day ("the christmas collection")."""
    return any(s.over(today) and s.on_page.search(words) for s in SEASONS)


# Parts of a page whose words are not ours to date: shoppers' reviews and old articles.
NOT_OUR_WORDS = re.compile(r"review|testimonial|journal|blog|article|recent", re.I)

_REWARD = r"(?:an?\s+)?(?:extra\s+)?(?:\$\s?\d[\d,]*|\d{1,2}\s?%)"
SPEND_OFFER = re.compile(
    rf"\bspend\s+(?:over\s+)?{homepage_offers.AMOUNT}[\s,+:\-\u2013\u2014]*(?:or\s+more[\s,]*)?"
    rf"(?:(?:and|&|to)\s+)?(?:get|save|take|enjoy)\s+{_REWARD}(?:\s+off)?"
    rf"|\b(?:get|save|take|enjoy)\s+{_REWARD}(?:\s+off)?\s+(?:when|if)\s+you\s+spend\s+"
    rf"(?:over\s+)?{homepage_offers.AMOUNT}"
    rf"|{_REWARD}\s+off\s+(?:all\s+)?orders?\s+(?:over|above|of)\s+{homepage_offers.AMOUNT}",
    re.I,
)
# A "% off" counts as the whole store's only when the words say so: "10% off your first order" and
# "Quilts up to 50% off" are not other sales.
_STORE = r"(?:site|store)\s?-?wide|everything|the\s+(?:entire|whole)\s+store"
STORE_FLAT = re.compile(rf"(?<![\d.])(\d{{1,2}})\s?%\s?off\s+(?:on\s+)?(?:{_STORE})\b", re.I)
SALE_UP_TO = re.compile(r"\bup\s?to\s+(\d{1,2})\s?%(?:\s?off)?", re.I)
NEAR = 40  # letters around a percent in which the main code's name makes it that code's offer
_NOT_PEOPLE = r"(?!\s+(?:customers|shoppers|buyers|fans|homes|families|community))"
WORLDWIDE = re.compile(
    r"\b(?:free\s+)?world\s?-?wide\s+(?:free\s+)?(?:shipping|delivery)\b"
    r"|\b(?:free\s+)?(?:ship|ships|shipping|deliver|delivers|delivery)\s+(?:is\s+)?(?:free\s+)?"
    rf"world\s?-?wide\b{_NOT_PEOPLE}",
    re.I,
)
COUNTRY = {
    "AE": "the UAE",
    "AU": "Australia",
    "CA": "Canada",
    "DE": "Germany",
    "FR": "France",
    "GB": "the UK",
    "IN": "India",
    "NZ": "New Zealand",
    "US": "the US",
}


# ------------------------------------------------------------------------------------ the facts
@dataclass(frozen=True)
class Code:
    """One live code that anyone can use: no end date means it runs until someone stops it."""

    code: str
    live_since: str  # store day, or "" when Shopify gives none
    has_end: bool


@dataclass(frozen=True)
class CodeUse:
    """What shoppers used in the last WEEK_DAYS complete days."""

    orders: int
    by_code: dict[str, int]
    discount_pct: dict[str, float]  # average % off on that code's orders


@dataclass(frozen=True)
class Home:
    """Our homepage as it was last read."""

    sections: list[Section]
    read_on: date


@dataclass(frozen=True)
class Period:
    """Complete days added up, money in cents."""

    orders: int
    visits: int
    paid: int  # gross sales less discounts: what the average order is made of
    net: int
    discounts: int

    @property
    def average_order(self) -> float | None:
        """The average order in dollars."""
        return self.paid / self.orders / 100 if self.orders else None

    @property
    def per_visit(self) -> float | None:
        """Net sales a visit brings, in dollars."""
        return self.net / self.visits / 100 if self.visits else None


@dataclass(frozen=True)
class Facts:
    """All the checks look at. None: that source could not be read."""

    store: str  # the store's name as people say it
    today: date
    codes: list[Code] | None = None
    use: CodeUse | None = None
    home: Home | None = None
    now: Period | None = None
    before: Period | None = None
    order_values: list[float] | None = None  # before the code's discount, last COMPARE_DAYS days
    ships_to: list[str] | None = None
    code: str = ""  # STORE_BRAND's code: which of the team's gaps are this store's
    site: SiteFacts | None = None
    flow: payment_alert.OrderFlow | None = None
    payments: payment_alert.PaymentReport | None = None


def _money(value: float) -> str:
    return f"${value:,.0f}"


def _cents(value: float) -> str:
    return f"${value:,.2f}"


def _list(words: list[str]) -> str:
    """["A", "B", "C"] -> "A, B and C"."""
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _day(d: date) -> str:
    return f"{d.day} {d:%b}"


def _place(s: Section, i: int) -> str:
    """Where a part is, numbered as Homepage ideas numbers it."""
    return "the strip at the top" if s.get("role") == "top_bar" else f"part {i + 1} of the homepage"


def _said(s: Section) -> str:
    """A part's own words, once: its text holds its headings and buttons when it has any text."""
    text = str(s.get("text") or "")
    more = [str(x) for x in [*(s.get("headings") or []), *(s.get("buttons") or [])]]
    return " | ".join(x for x in [text, *(m for m in more if m not in text)] if x)


def _ours(sections: list[Section]) -> list[tuple[int, Section]]:
    """The parts that speak for the store: not product lists, reviews or articles."""
    return [
        (i, s)
        for i, s in enumerate(sections)
        if not homepage_offers._is_products(s) and not NOT_OUR_WORDS.search(str(s.get("kind")))
    ]


def past_season(code: str, today: date) -> str | None:
    """The season in a code's name when that season is over ("CYBER20" in mid December)."""
    return next(
        (s.word for s in SEASONS if s.in_code.search(code) and s.over(today)),
        None,
    )


def _home_note(f: Facts) -> str:
    """Why a homepage finding is not sure: the page was read too long ago."""
    if f.home is None or (f.today - f.home.read_on).days <= HOME_OLD_DAYS:
        return ""
    read = _day(f.home.read_on)
    return f"The homepage was last read on {read}. Open it and look before changing it."


def main_code(f: Facts) -> str | None:
    """The code to keep: the live one our homepage advertises (the most used when it names several).
    None when the homepage names no live code, names only a finished sale's code (XMAS15 in
    January) or was not read."""
    if f.home is None or f.codes is None:
        return None
    live = {c.code for c in f.codes if not past_season(c.code, f.today)}
    named = [c for c in homepage_offers.offers(f.home.sections)["codes"] if c in live]
    used = f.use.by_code if f.use else {}
    return max(named, key=lambda c: used.get(c, 0)) if named else None


# ------------------------------------------------------------------------------------ the checks
def _still_used(f: Facts, main: str | None) -> list[tuple[Code, int]]:
    """Live codes with no end date that shoppers still use, most used first: a finished sale's, and
    any other one older than the main code."""
    if f.codes is None or f.use is None:
        return []
    start = next((c.live_since for c in f.codes if c.code == main), "")
    rows = [
        (c, f.use.by_code.get(c.code, 0))
        for c in f.codes
        if c.code != main
        and not c.has_end
        and (past_season(c.code, f.today) or not start or c.live_since < start)
    ]
    return sorted([r for r in rows if r[1] >= MIN_CODE_ORDERS], key=lambda r: (-r[1], r[0].code))


def _code_facts(f: Facts, rows: list[tuple[Code, int]], main: str | None) -> list[str]:
    use = f.use or CodeUse(0, {}, {})
    shown = [(c.code, n) for c, n in rows]
    if main:
        shown.append((main, use.by_code.get(main, 0)))
    out = []
    for code, n in shown:
        pct = use.discount_pct.get(code)
        off = f", {pct:.0f}% off on average" if pct else ""
        keep = " (the one to keep)" if code == main else ""
        out.append(f"{code}{keep}: {n} of {use.orders} orders{off}")
    return out


def _stop_steps(f: Facts, stop: list[str], main: str | None) -> list[str]:
    swap = f"change it to {main}" if main else "take it out"
    codes = _list(stop)
    sections = f.home.sections if f.home else []
    shown = [
        _place(x, i)
        for i, x in _ours(sections)
        if any(re.search(rf"\b{re.escape(c)}\b", _said(x)) for c in stop)
    ]
    # first the page, so no shopper is shown a code that no longer works
    steps = [f"First take it off the homepage: {_list(shown)}."] if shown else []
    steps += [
        f"In Shopify, open Discounts, open {codes} and press Deactivate.",
        f"Look in the Omnisend emails and the ads: if one still names an old code, {swap}.",
    ]
    if any(c.code == main and not c.has_end for c in f.codes or []):
        steps.append(f"Give {main} an end date now, so it does not run on by mistake too.")
    return steps


def old_codes(f: Facts) -> list[Card]:
    """Check 1: codes left running. A finished sale's code is stopped; another old code in use is
    a not-sure card, because an email or a partner may still need it."""
    main = main_code(f)
    rows = _still_used(f, main)
    over = [r for r in rows if past_season(r[0].code, f.today)]
    # Without a main code nothing says which of the other codes is the old one.
    other = [r for r in rows if r not in over] if main else []
    cards = []
    if over and f.use:
        names = _list([c.code for c, _ in over])
        many = len(over) > 1
        n = sum(x for _, x in over)
        seasons = _list(list(dict.fromkeys(past_season(c.code, f.today) or "" for c, _ in over)))
        beside = f" Our offer now is {main}." if main else ""
        cards.append(
            Card(
                key="old_codes",
                title=f"Stop the old code{'s' if many else ''} {names}",
                why=(
                    f"{seasons} {'are' if len(over) > 1 and ' and ' in seasons else 'is'} over, "
                    f"but {'these codes still work' if many else 'this code still works'} and "
                    f"{'have' if many else 'has'} no end date. In the last {WEEK_DAYS} days "
                    f"{n} of {f.use.orders} orders used {'them' if many else 'it'}.{beside}"
                ),
                steps=_stop_steps(f, [c.code for c, _ in over], main),
                needs_yes=True,
                unsure=_home_note(f) if main else "",
                watch=(
                    "Orders may fall a little, because some shoppers came for the bigger discount. "
                    f"Look at orders and sales per visit again after {WEEK_DAYS} days."
                ),
                facts=_code_facts(f, over, main),
            )
        )
    if other:
        names = _list([c.code for c, _ in other])
        one = len(other) == 1
        it = "it" if one else "them"
        cards.append(
            Card(
                key="other_codes",
                title=f"Find out who uses {names}, then stop {it} if nobody needs {it}",
                why=(
                    f"{'It is an older code' if one else 'They are older codes'} with no end date "
                    f"that shoppers still use beside {main}."
                ),
                steps=[
                    f"Search the Omnisend emails and partner posts for {names}.",
                    f"Found in none: stop {it} in Shopify > Discounts. "
                    "Found in one: keep it and set an end date.",
                ],
                needs_yes=True,
                unsure="An email or a partner may be using it on purpose. Shopify does not say.",
                facts=_code_facts(f, other, main),
            )
        )
    return cards


def spend_offers(sections: list[Section]) -> list[tuple[int, str, int]]:
    """Each "Spend $N, get ..." on the homepage once: (amount, its words, part), lowest first."""
    found: dict[int, tuple[int, str, int]] = {}
    for i, s in _ours(sections):
        for m in SPEND_OFFER.finditer(_said(s)):
            amount = homepage_offers._dollars(m)
            found.setdefault(amount, (amount, " ".join(m.group(0).split()), i))
    return [found[k] for k in sorted(found)]


def reachable(average_order: float) -> tuple[int, int]:
    """A spend offer most shoppers can reach: the amount (next $10 above SPEND_REACH times the
    average order) and a reward (about REWARD_SHARE of it, in $5 steps)."""
    amount = math.ceil(round(average_order * SPEND_REACH / 10, 6)) * 10
    return amount, max(5, math.floor(amount * REWARD_SHARE / 5 + 0.5) * 5)


def spend_target(f: Facts) -> list[Card]:
    """Check 4: the lowest "Spend $N" is at least SPEND_FAR times the average order."""
    average = f.now.average_order if f.now and f.now.orders >= MIN_ORDERS else None
    offers = spend_offers(f.home.sections) if f.home else []
    if not offers or average is None or f.home is None or offers[0][0] < average * SPEND_FAR:
        return []
    low = offers[0][0]
    reached = sum(1 for v in f.order_values or [] if v >= low)
    if f.order_values and reached / len(f.order_values) >= SPEND_USED:
        return []
    amount, reward = reachable(average)
    main = main_code(f)
    names = _list([f'"Spend {_money(a)}"' for a, _, _ in offers])
    reach = ""
    if f.order_values:
        some = f"Only {reached} of {len(f.order_values):,} orders"
        none = f"None of the last {len(f.order_values):,} orders"
        reach = f" {some if reached else none} reached {_money(low)}."
    # a smaller offer is a new discount: not beside a main code, nor when discounts do not pay
    later = bool(main or discount_return(f))
    if main:
        then = f"Show only {main} until that sale ends. After it, "
    else:
        then = "Put no new offer there for the next 14 days. After that, "
    parts = _list(list(dict.fromkeys(_place(f.home.sections[i], i) for *_, i in offers)))
    new = f'"Spend {_money(amount)}, get {_money(reward)} off"'
    return [
        Card(
            key="spend_target",
            title=(f"Take {names} off the homepage" if later else f"Change {names} to {new}"),
            why=(
                f"An average order is {_money(average)}, so {_money(low)} is "
                f"{low / average:.0f} times that.{reach} The offer takes space and "
                "few shoppers can use it."
            ),
            steps=[
                f"In the theme editor, open {parts} and "
                + (f"remove {names}." if later else f"write {new} in place of {names}."),
                *([f"{then}{new} is a good first amount to try."] if later else []),
            ],
            needs_yes=True,
            unsure=_home_note(f)
            or ("" if f.order_values else "How many orders reach it could not be read."),
            facts=[
                f"Average order, last {COMPARE_DAYS} days: {_cents(average)}",
                *[f'On the homepage: "{words}"' for _, words, _ in offers],
            ],
        )
    ]


def _store_wide(f: Facts, main: str | None) -> list[tuple[int, bool, str, int]]:
    """The "% off" lines in the top strip and the headings: (percent, up to?, words, part), each
    once. An "up to" line may be the sale to keep; a flat one counts only when its words say it is
    for the whole store. Spend offers and the main code's own offer are left out."""
    own = round(f.use.discount_pct.get(main or "", 0)) if f.use else 0
    out: dict[tuple[int, bool], tuple[int, bool, str, int]] = {}
    for i, s in _ours(f.home.sections if f.home else []):
        top = s.get("role") == "top_bar"
        lines = [str(s.get("text") or "")] if top else [str(h) for h in s.get("headings") or []]
        for line in lines:
            rest = SPEND_OFFER.sub(" ", line)
            ups = list(SALE_UP_TO.finditer(rest))
            at = {m.start(1) for m in ups}
            for m in [*ups, *(m for m in STORE_FLAT.finditer(rest) if m.start(1) not in at)]:
                pct, up = int(m.group(1)), m.start(1) in at
                around = rest[max(0, m.start() - NEAR) : m.end() + NEAR]
                if not up and (pct == own or (main and main in around)):
                    continue
                if 0 < pct <= homepage_offers.MAX_PCT:
                    words = f"{'up to ' if up else ''}{pct}% off"
                    out.setdefault((pct, up), (pct, up, words, i))
    return list(out.values())


def many_offers(f: Facts) -> list[Card]:
    """Check 2: another "N% off" for the whole store beside the main offer. Kept: the main
    code and the biggest "up to" sale; with neither, the first one on the page (not sure)."""
    if f.home is None:
        return []
    main = main_code(f)
    found = _store_wide(f, main)
    ups = [x for x in found if x[1]]
    keep = max(ups, key=lambda x: x[0]) if ups else (None if main else next(iter(found), None))
    extra = [x for x in found if x is not keep and not x[1]]
    if not extra:
        return []
    kept = [f'"{keep[2]}"'] if keep else []
    if main:
        kept.append(f"the code {main}")
    drop = _list([f'"{w}"' for _, _, w, _ in extra])
    places = _list(list(dict.fromkeys(_place(f.home.sections[i], i) for *_, i in extra)))
    guess = "" if ups or main else "Nothing shows which offer is the main one. The first was kept."
    return [
        Card(
            key="many_offers",
            title=f"Take {drop} off the homepage",
            why=(
                f"The homepage also shows {_list(kept)}. With several offers a shopper does not "
                "know which one they get."
            ),
            steps=[
                f"In the theme editor, open {places} and remove {drop}.",
                f"Keep {_list(kept)}, in the same words everywhere.",
            ],
            needs_yes=True,
            unsure=guess or _home_note(f),
        )
    ]


def discount_return(f: Facts) -> list[Card]:
    """Check 3: discounts rose by a fifth or more and a visit earns no more than before. Always
    marked not sure: other things changed in the same days."""
    a, b = f.now, f.before
    if a is None or b is None or min(a.orders, b.orders) < MIN_ORDERS:
        return []
    if min(a.visits, b.visits) < MIN_VISITS or b.discounts <= 0:
        return []
    now, was = a.per_visit, b.per_visit
    if now is None or was is None or was <= 0:
        return []
    if a.discounts < b.discounts * DISCOUNT_ROSE or now >= was * VISIT_FLAT:
        return []
    main = main_code(f)
    return [
        Card(
            key="discount_return",
            title=f"Do not add a new discount for now{f': {main} is enough' if main else ''}",
            why=(
                # The result first: the card shows only the first sentence until it is opened.
                f"More discount did not bring more sales: a visit brings {_cents(now)}, "
                f"and it was {_cents(was)} before. In the last {COMPARE_DAYS} days we gave "
                f"{_money(a.discounts / 100)} in discounts, up from {_money(b.discounts / 100)}."
            ),
            steps=[
                "Start no new code and no bigger sale for the next 14 days.",
                "Then look at this page again: it compares the newer days by itself.",
            ],
            who="Manager",
            needs_yes=True,
            unsure=(
                "The season and the visitors changed in the same days, so discounts may not be "
                "the only reason."
            ),
            facts=[
                f"Net sales: {_money(b.net / 100)} before, {_money(a.net / 100)} now",
                f"Average order: {_cents(b.average_order or 0)} before, "
                f"{_cents(a.average_order or 0)} now",
                f"Visits: {b.visits:,} before, {a.visits:,} now",
            ],
        )
    ]


def _quote(text: str, m: re.Match[str]) -> str:
    """The match with a few words around it, for a part without headings."""
    left, right = text[: m.start()].split(), text[m.end() :].split()
    return " ".join([*left[-4:], m.group(0), *right[:3]])


def _piece(s: Section, rx: re.Pattern[str]) -> str | None:
    """The short heading or button that holds the words, else a few words around them."""
    for line in [*(s.get("headings") or []), *(s.get("buttons") or [])]:
        if rx.search(str(line)) and len(str(line)) <= 80:
            return str(line)
    text = _said(s)
    m = rx.search(text)
    return _quote(text, m) if m else None


def past_words(f: Facts) -> list[Card]:
    """Check 5, first half: words of a season that is over, on our homepage."""
    if f.home is None:
        return []
    over = [s for s in SEASONS if s.over(f.today)]
    words: list[str] = []
    lines: list[tuple[int, str]] = []
    for i, s in _ours(f.home.sections):
        for season in over:
            piece = _piece(s, season.on_page)
            if piece:
                words.append(season.word)
                lines.append((i, piece))
    if not lines:
        return []
    lines = list(dict.fromkeys(lines))
    words = list(dict.fromkeys(words))
    sections = f.home.sections
    said = "; ".join(f'{_place(sections[i], i)} says "{piece}"' for i, piece in lines)
    places = _list(list(dict.fromkeys(_place(sections[i], i) for i, _ in lines)))
    return [
        Card(
            key="past_season",
            title=f"Change the {_list(words)} words on the homepage",
            why=(
                f"{said[0].upper()}{said[1:]}. {_list(words)} "
                f"{'are' if len(words) > 1 else 'is'} over, so the store looks out of date."
            ),
            steps=[
                f"In the theme editor, open {places}.",
                "Write the season we are in now, or words that fit all year.",
            ],
            unsure=_home_note(f),
        )
    ]


def shipping_words(f: Facts) -> list[Card]:
    """Check 5, second half: the homepage promises worldwide shipping, the checkout ships to a few
    countries."""
    if f.home is None or not f.ships_to or len(f.ships_to) >= WORLD_COUNTRIES:
        return []
    at = next(((i, s) for i, s in _ours(f.home.sections) if WORLDWIDE.search(_said(s))), None)
    if at is None:
        return []
    n = len(f.ships_to)
    # US first: it is where the stores sell most
    order = sorted(
        f.ships_to, key=lambda c: (c != "US", str(COUNTRY.get(c, c)).removeprefix("the "))
    )
    few = n <= 6
    where = _list([COUNTRY.get(c, c) for c in order]) if few else f"{n} countries"
    words = WORLDWIDE.search(_said(at[1]))
    said = words.group(0) if words else "worldwide shipping"
    # "Free" only when the page says it of this shipping: never promise more than it does today
    promise = "Free shipping" if "free" in said.lower() else "We ship"
    line = f'"{promise} to {where}"' if few else f'"{promise} to {where}", with a link to the list'
    return [
        Card(
            key="shipping_words",
            title=f"Say where we really ship: {where}",
            why=(
                f'{_place(at[1], at[0])[0].upper()}{_place(at[1], at[0])[1:]} says "{said}", but '
                f"the checkout only ships to {where}. A shopper from another country finds out at "
                "the last step."
            ),
            steps=[
                f"In the theme editor, change it to {line}.",
                "Read the shipping policy page too: it must say the same countries.",
            ],
            unsure=_home_note(f),
        )
    ]


CHECKS: tuple[Callable[[Facts], list[Card]], ...] = (
    old_codes,
    spend_target,
    many_offers,
    discount_return,
    shipping_words,
    past_words,
)


def not_judged(f: Facts) -> list[str]:
    """What was read but is too thin or too old to judge by, so that "nothing to do" is not said of
    it (pure)."""
    out = []
    if f.home and _home_note(f):
        out.append(f"today's homepage (last read on {_day(f.home.read_on)})")
    if f.home and f.codes is not None and main_code(f) is None:
        out.append("older codes without a sale name (the homepage names no code to compare with)")
    if f.now and f.before:
        if min(f.now.orders, f.before.orders) < MIN_ORDERS:
            out.append("average order and discounts (too few orders)")
        elif min(f.now.visits, f.before.visits) < MIN_VISITS:
            out.append("discounts against sales per visit (too few visits)")
    out += payment_alert.not_judged(f.flow, f.payments)
    return [*out, *store_gaps.not_judged(f.site)]


def message(f: Facts, c: Card) -> str:
    """The card as a plain message to send to the manager or the team."""
    lines = [
        f"{f.store}: {c.title}",
        "",
        f"Why: {c.why}",
        "",
        "What to do:",
        *[f"{i}. {s}" for i, s in enumerate(c.steps, 1)],
    ]
    if c.seen:
        lines.insert(3, f"We saw this on {_day(c.seen)}. Please look first if it is still there.")
    if c.check:
        lines += ["", f"How to check: {c.check}"]
    if c.wait:
        lines += ["", f"When: {c.wait[0].lower()}{c.wait[1:]}."]
    if c.unsure:
        lines += ["", f"Not sure yet: {c.unsure}"]
    if c.watch:
        lines += ["", f"After that: {c.watch}"]
    if c.needs_yes:
        lines += ["", "Please reply yes or no before anyone changes it."]
    return "\n".join(lines)


def _order(c: Card) -> int:
    return max(c.order, UNSURE) if c.unsure else c.order


def decide(f: Facts) -> list[dict[str, Any]]:
    """Every decision the facts support, in the order to do them: the payment alerts, what is not
    true on the store, the sure ones, the ones to look at first, then what can wait (pure)."""
    cards = payment_alert.cards(f.code, f.flow, f.payments)
    cards += [c for check in CHECKS for c in check(f)]
    cards += store_gaps.cards(f.code, f.today, f.site)
    # a stable sort keeps the checks' own order
    cards.sort(key=_order)
    return [
        {
            "key": c.key,
            "title": c.title,
            "why": c.why,
            "steps": c.steps,
            "who": c.who,
            "needs_yes": c.needs_yes,
            "sure": not c.unsure,
            "urgent": c.order == URGENT,
            "unsure": c.unsure,
            "watch": c.watch,
            "facts": c.facts,
            "seen": c.seen.isoformat() if c.seen else None,
            "check": c.check,
            "wait": c.wait,
            "order": i,  # its place, so "Open again" can put it back
            "message": message(f, c),
        }
        for i, c in enumerate(cards)
    ]


# ----------------------------------------------------------------------------------- the reading
def _codes(store: str, tz: ZoneInfo) -> list[Code]:
    raw = shopify.live_discounts(store)
    ends = {promo_codes.code_key(d.get("code")) for d in raw if d.get("ends_at")}
    return [
        Code(c.code, c.live_since, c.code in ends)
        for c in promo_codes.campaign_codes(raw, tz).codes
    ]


def _use(store: str, week: Days) -> CodeUse:
    got = products.discount_codes(store, week, None)
    return CodeUse(
        orders=got["total_orders"],
        by_code={c["code"]: c["orders"] for c in got["codes"]},
        discount_pct={c["code"]: c["discount_pct"] for c in got["codes"] if c["discount_pct"]},
    )


def _home(store: str, tz: ZoneInfo, today: date) -> Home | None:
    """The last good read of our own homepage; None when there is none young enough."""
    c = cro_client()
    if not is_new_db(c):
        return None
    rows = c.select(
        HOME_TABLE,
        [
            ("select", "read_at,sections"),
            ("store_id", f"eq.{data.store_row(store, c)['id']}"),
            ("is_ours", "eq.true"),
            ("status", "eq.read"),
            ("order", "week_start.desc"),
        ],
        limit=1,
    ).rows
    if not rows:
        return None
    read_on = datetime.fromisoformat(str(rows[0]["read_at"])).astimezone(tz).date()
    if (today - read_on).days > HOME_TOO_OLD_DAYS:
        return None
    return Home(list(rows[0].get("sections") or []), read_on)


def _periods(store: str, today: date) -> tuple[Period, Period]:
    """The last COMPARE_DAYS complete days and the same number before them, from one sales report
    and one visits report."""
    last = today - timedelta(days=1)
    start = last - timedelta(days=COMPARE_DAYS - 1)
    first = start - timedelta(days=COMPARE_DAYS)
    sales = conversion.sales_daily(store, first, last)
    visits = {r["date"]: r["sessions"] for r in conversion.daily_between(store, first, last, today)}

    def add(a: date, b: date) -> Period:
        days = [(a + timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]
        rows = [sales[d] for d in days]
        return Period(
            orders=int(sum(r["orders"] for r in rows)),
            visits=sum(visits.get(d, 0) for d in days),
            paid=round(sum(r["gross"] - abs(r["discounts"]) for r in rows) * 100),
            net=round(sum(r["net"] for r in rows) * 100),
            discounts=round(sum(abs(r["discounts"]) for r in rows) * 100),
        )

    return add(start, last), add(first, start - timedelta(days=1))


def _order_values(store: str, tz: ZoneInfo, today: date) -> list[float]:
    """What each order was worth before its discount, last COMPARE_DAYS complete days."""
    w = days_window(today - timedelta(days=COMPARE_DAYS), today - timedelta(days=1), tz)
    snap = data.snapshot_since(store, w.start)
    return [o.subtotal + o.discounts for o in metrics.live(snap.orders, w)]


def read_facts(
    store: str,
    tz: ZoneInfo,
    today: date,
    together: Callable[..., list[Any]],
) -> tuple[Facts, list[str]]:
    """The facts, read at the same time, and the sources that could not be read (logged)."""
    week = (today - timedelta(days=WEEK_DAYS), today - timedelta(days=1))
    missing: list[str] = []

    def read(what: str, fn: Callable[[], Any]) -> Callable[[], Any]:
        def run() -> Any:
            try:
                got = fn()
            except Exception as e:  # noqa: BLE001 - one source only leaves its own checks out
                log.warning("CRO decisions: %s for %s not read: %s", what, store, e)
                got = None
            if got is None:
                missing.append(what)
            return got

        return run

    codes, use, home, periods, values, ships, site, flow, payments = together(
        read("live discount codes", lambda: _codes(store, tz)),
        read("code use", lambda: _use(store, week)),
        read("our homepage", lambda: _home(store, tz, today)),
        read("sales and visits", lambda: _periods(store, today)),
        read("order values", lambda: _order_values(store, tz, today)),
        read("countries we ship to", lambda: shopify.ships_to(store) or None),
        read("our stored page tests", lambda: store_gaps.read_site(store, today)),
        read("orders of the last hours", lambda: payment_alert.read_orders(store, tz)),
        read("failed payments", lambda: payment_alert.read_payments(store, tz, today)),
    )
    now, before = periods or (None, None)
    return (
        Facts(
            store=brands.brands[STORE_BRAND[store]].name,
            today=today,
            codes=codes,
            use=use,
            home=home,
            now=now,
            before=before,
            order_values=values,
            ships_to=ships,
            code=store,
            site=site,
            flow=flow,
            payments=payments,
        ),
        sorted(missing),
    )


def decisions(
    store: str, tz: ZoneInfo, today: date, together: Callable[..., list[Any]]
) -> dict[str, Any]:
    """The Decisions part of the Action plan for one store."""
    facts, missing = read_facts(store, tz, today, together)
    return {
        "on": True,
        "today": today.isoformat(),
        "decisions": decide(facts),
        "not_checked": [*missing, *not_judged(facts)],
        "complete": not missing,  # every source answered: the answer may be kept
    }

"""The plain checks between what Claude writes and what the team sees (owner, 22 Dec 2026;
docs/plans/instagram-content-engine.md, sections 3 and 11). No Claude, no database, no clock: the
dates are passed in.

Two questions:
  * is a finding really on the page it names? (`supported`: a short exact quote and every figure
    must be in the page's own text);
  * may an idea be shown? (`checked_ideas`: it rests on a confirmed finding or one of our own
    figures, uses real products of that store, claims nothing unconfirmed, keeps our own figures
    out of the words to film, fits the season it posts in, names no protected event or other brand,
    does not repeat, and gets a free day on which none of its steps is late).
Everything left out is returned with its reason, so the page can say how many and the log why.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Final
from urllib.parse import urlsplit

from ..ads import claims_guard
from ..seo.util import similarity

Row = dict[str, Any]
IDEAS_SHOWN: Final = 8  # per store and week (decision E3)
QUICK_AT_MOST: Final = 2
QUICK_FORMATS: Final = ("image", "story")
PRODUCTS_AT_MOST: Final = 3
MAX_DAYS_AHEAD: Final = 90
QUOTE_WORDS: Final = 5  # a shorter "quote" could be on any page
SAME_TITLE: Final = 0.5  # shared words: at or above this two ideas count as the same
SAME_IDEA: Final = 0.45
NUMBER: Final = re.compile(r"\d[\d,.]*\d|\d")

# Words the brands do not use, and promises about the cloth nobody confirmed.
NOT_OUR_WORDS: Final = re.compile(
    r"\b(luxur\w*|premium|heirloom|sustainab\w*|eco[- ]?friendly|organic"
    r"|(?:fade|stain|water|wrinkle|spill|crease)[- ]?(?:proof|resistant|repellent|free)"
    r"|elevate\w*|natural dyes?|discounts?|\d+\s?% off)\b",
    re.I,
)
# Talk of our own sales in the words to film: those figures are for the team only.
SALES_TALK: Final = re.compile(r"\b(sold|sales?|best[- ]?sell\w*)\b", re.I)
# The count in one of our figures (engine_inputs.figures): "41 sold", "shown 1,204 times". A size in
# the product's name or in the search words is no figure of ours.
OUR_COUNT: Final = re.compile(r"\b(\d[\d,]*) (?:sold in|times in)\b")
# Names an event's owner protects; "the big game" or "awards night" is how to say it.
PROTECTED: Final = re.compile(
    r"\b(super ?bowl|olympics?|paralympics?|world cup|march madness|final four|the oscars?"
    r"|academy awards?|grammys?|emmys?|golden globes?|met gala|kentucky derby|world series"
    r"|wimbledon|coachella|nfl|nba|disney)\b",
    re.I,
)
# A season's words and the months a post may use them in.
SEASONS: Final = (
    (
        re.compile(r"\b(christmas|xmas|hanukkah|advent|holiday (?:season|table|party))\b", re.I),
        {11, 12},
    ),
    (re.compile(r"\b(thanksgiving|friendsgiving)\b", re.I), {10, 11}),
    (re.compile(r"\bhalloween\b", re.I), {9, 10}),
    (re.compile(r"\bnew year'?s?\b", re.I), {12, 1}),
    (re.compile(r"\b(valentine'?s?|galentine'?s?)\b", re.I), {1, 2}),
    (re.compile(r"\beaster\b", re.I), {2, 3, 4}),
    (re.compile(r"\bmother'?s day\b", re.I), {4, 5}),
    (re.compile(r"\bfather'?s day\b", re.I), {5, 6}),
    (re.compile(r"\b(memorial day|(?:4th|fourth) of july|july 4(?:th)?)\b", re.I), {5, 6, 7}),
    (re.compile(r"\blabor day\b", re.I), {8, 9}),
    (re.compile(r"\bspring(?:time)?\b(?! (?:roll|onion|water))", re.I), {2, 3, 4, 5}),
    (re.compile(r"\bsummer(?:time)?\b", re.I), {5, 6, 7, 8}),
    # "fall" is also something a cloth does, so only where it can only be the season.
    (
        re.compile(
            r"\bautumn\w*\b|\b(?:this|early|late|every) fall\b|\b(?:in|for) (?:the )?fall\b"
            r"|\bfall (?:table|decor|colou?rs?|leaves|season|hosting|dinner|linens?|quilts?)\b",
            re.I,
        ),
        {8, 9, 10, 11},
    ),
    (re.compile(r"\bwinter\w*\b|\bsnow(?:y|ed)?\b", re.I), {11, 12, 1, 2}),
)  # fmt: skip


# --------------------------------------------------------------------------- findings and pages
def supported(finding: Mapping[str, Any], page_text: str) -> bool:
    """Whether the page itself carries the finding: its quote word for word, and every figure the
    finding mentions."""
    quote, page = _plain(finding["quote"]), _plain(page_text)
    if len(quote.split()) < QUOTE_WORDS or quote not in page:
        return False
    return unknown_numbers(f"{finding['name']} {finding['what']}", [page_text]) == []


def unknown_numbers(words: str, allowed: Collection[str]) -> list[str]:
    """The figures in `words` that none of the `allowed` texts carries."""
    known = {_number(n) for text in allowed for n in NUMBER.findall(text)}
    return [n for n in NUMBER.findall(words) if _number(n) not in known]


def site_of(url: str) -> str:
    """The site a link leads to, as the card names it ("apartmenttherapy.com")."""
    return (urlsplit(url).hostname or "").removeprefix("www.")


def _number(text: str) -> str:
    return text.replace(",", "").rstrip(".")


def _plain(text: str) -> str:
    """Letters and figures only, so curly quotes, dashes and line breaks do not matter."""
    return " ".join(re.findall(r"[^\W_]+", str(text).replace("’", "").replace("'", "").lower()))


# ----------------------------------------------------------------------------------------- ideas
@dataclass(frozen=True)
class Known:
    """What one store's ideas are checked against."""

    findings: Mapping[str, Row]  # by code: T1… trends, B1… brand patterns; only confirmed ones
    figures: Mapping[str, str]  # by code: F1…
    products: Mapping[str, Mapping[str, str]]  # by code: P1…
    formats: Collection[str]
    purposes: Collection[str]
    used: Collection[str]  # the words of earlier ideas and posts, and the other store's new ideas
    other_brands: Collection[str]
    confirmed_claims: Collection[str]


@dataclass
class Days:
    """A store's posting days: `taken` already hold a post; `on_time(day, format)` says whether a
    new post there would have no step late at once."""

    first: date
    on_time: Callable[[date, str], bool]
    taken: set[str] = field(default_factory=set)

    def free_day(self, fmt: str) -> date | None:
        """The first free day on which none of the format's steps is late."""
        for n in range(MAX_DAYS_AHEAD):
            day = self.first + timedelta(days=n)
            if day.isoformat() not in self.taken and self.on_time(day, fmt):
                return day
        return None


def checked_ideas(written: list[Row], known: Known, days: Days) -> tuple[list[Row], list[Row]]:
    """The ideas that may be shown, at most IDEAS_SHOWN in the order written, each with its day; and
    those left out, each {what, why}. `days` keeps the days given out."""
    kept: list[Row] = []
    dropped: list[Row] = []
    quick = 0
    for idea in written:
        if len(kept) == IDEAS_SHOWN:
            break
        is_quick = idea["format"] in QUICK_FORMATS
        day = days.free_day(idea["format"]) if idea["format"] in known.formats else None
        earlier = [*known.used, *(form for k in kept for form in both_forms(k))]
        why = _why_not(idea, known, day, earlier)
        if not why and is_quick and quick == QUICK_AT_MOST:
            why = "more than two quick ideas"
        if why or day is None:
            dropped.append({"what": str(idea["title"])[:200], "why": why or "no free day"})
            continue
        quick += is_quick
        days.taken.add(day.isoformat())
        kept.append({**idea, "day": day.isoformat()})
    return kept, dropped


def _why_not(idea: Row, known: Known, day: date | None, earlier: list[str]) -> str:
    """Why the idea may not be shown; '' when it may."""
    if not str(idea["title"]).strip() or not str(idea["what_happens"]).strip():
        return "it has no title or does not say what happens"
    if idea["format"] not in known.formats or idea["purpose"] not in known.purposes:
        return "its format or purpose is not on the team's lists"
    return (
        _why_unproven(idea, known)
        or _why_wrong_products(idea, known)
        or _why_wrong_words(idea, known)
        or ("no free day with enough time" if day is None else _why_off_season(idea, day))
        or _why_repeated(idea, earlier)
    )


def _why_unproven(idea: Row, known: Known) -> str:
    trends = [known.findings[c] for c in idea["trend_ids"] if _is_trend(c, known)]
    figure = known.figures.get(idea["figure_id"], "")
    if len(trends) < len(idea["trend_ids"]) or (idea["figure_id"] and not figure):
        return "it names a trend or figure that was not confirmed"
    if not trends and not figure:
        return "no confirmed source and none of our own figures"
    unknown = unknown_numbers(
        idea["why_now"], [*(f"{t['name']} {t['what']} {t['quote']}" for t in trends), figure]
    )
    return f"a figure without a source ({', '.join(unknown)})" if unknown else ""


def _is_trend(code: str, known: Known) -> bool:
    """Whether the code is a confirmed trend: a brand's pattern (B…) is no reason why now."""
    return code.startswith("T") and code in known.findings


def _why_wrong_products(idea: Row, known: Known) -> str:
    codes = idea["product_codes"]
    if not codes or len(codes) > PRODUCTS_AT_MOST or any(c not in known.products for c in codes):
        return "its products are not one to three of this store's own"
    return ""


def _why_wrong_words(idea: Row, known: Known) -> str:
    public = f"{idea['title']}. {idea['what_happens']}. {idea['difference']}"
    everything = f"{public} {idea['who_for']} {idea['why_now']}"
    if m := NOT_OUR_WORDS.search(public):
        return f'a word the brand does not use ("{m.group()}")'
    if claims := claims_guard.unconfirmed(public, known.confirmed_claims):
        return f"an unconfirmed claim: {claims[0].label}"
    if ours := _own_figure_in(public, known):
        return f'our own sales or search figure in the words to film ("{ours}")'
    if m := PROTECTED.search(everything):
        return f'a protected name ("{m.group()}")'
    for name in known.other_brands:
        if re.search(rf"\b{re.escape(name)}\b", public, re.I):
            return f"it names another brand ({name})"
    return ""


def _own_figure_in(public: str, known: Known) -> str:
    """What gives away one of our own figures in words meant for the video; '' when nothing does.
    A single digit is left alone ("3 ways to fold")."""
    if m := SALES_TALK.search(public):
        return m.group()
    ours = {_number(n) for line in known.figures.values() for n in OUR_COUNT.findall(line)}
    said = (n for n in NUMBER.findall(public) if len(_number(n)) > 1 and _number(n) in ours)
    return next(said, "")


def _why_off_season(idea: Row, day: date) -> str:
    word = off_season(f"{idea['title']} {idea['what_happens']} {idea['who_for']}", day)
    return f'"{word}" does not fit a post on {day.isoformat()}' if word else ""


def off_season(words: str, day: date) -> str:
    """The first word of a season that a post on `day` is not in; '' when there is none."""
    found = ((season.search(words), months) for season, months in SEASONS)
    return next((m.group() for m, months in found if m and day.month not in months), "")


def _why_repeated(idea: Row, earlier: list[str]) -> str:
    title, words = both_forms(idea)
    for seen in earlier:
        if similarity(title, seen) >= SAME_TITLE or similarity(words, seen) >= SAME_IDEA:
            return f'nearly the same as "{seen[:80]}"'
    return ""


def both_forms(idea: Mapping[str, Any]) -> tuple[str, str]:
    """An idea as later ones are compared with it: its title alone, and with what happens (which a
    stored idea keeps as its description)."""
    title = str(idea["title"])
    return title, f"{title} {idea.get('what_happens') or idea.get('description') or ''}".strip()

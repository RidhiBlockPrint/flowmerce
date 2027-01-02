"""Claude writes new lines for the weak lines of a Google ad (owner, 31 Dec 2026; step 3 of part 5
in docs/plans/creative-next-ads.md), on Creative > Google (CREATIVE_GOOGLE).

One press asks for every weak line of one ad that has no choice to copy yet. Claude is given the
ad's own lines, which of them sell best, the claims the owner confirmed and the live offer. It is
asked for ASKED lines each, because some come back too long; CHOICES of them are kept.

Checked here, not by Claude: a line that is too long, or that the ad already has, is dropped. A
line with an unconfirmed claim, a sale that is over, or an offer or price that is not the live one
is kept with its problem named, and the page gives it no Copy. The problems are read again on every
opening, because an offer ends. Flowmerce changes nothing at Google: a person pastes the line.

Kept in app_settings under `creative_google_lines:<brand>`, so no table is added; a line that has
left the ads is forgotten at the next save.

Cost: one call per press, recorded under the same kind as the words of briefs and ad texts, so it
shares their weekly limit per brand and the shared Claude budget.

Errors: no key, a used limit, a press while the same ad is being written, and an answer without one
usable line are said to the person, and what was saved before stays. A live offer or confirmed
claims that cannot be read count as none (logged), which stops more lines, never fewer.
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import date
from typing import Any, Final

from ..ads import claims_guard
from ..ads.metrics import stale_offer_reasons
from ..seo.integrations import claude
from ..seo.services import ai_budget
from ..seo.util import HttpError
from . import agent_budget, generate, version_words, versions
from .service import InputError

log = logging.getLogger(__name__)

WORTH_REPLACING: Final = ("less", "hardly")
ASKED, CHOICES = 4, 2
MAX_TOKENS: Final = 6000
# What an offer sounds like in an ad (reviewer, 31 Dec 2026: "Half Off" had passed as no offer).
_NUMBER: Final = (
    r"(?:five|ten|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)"
    r"(?:[\s-](?:one|two|three|four|five|six|seven|eight|nine))?"
)
COTTON: Final = re.compile(r"\b100\s?(?:%|percent)\s+(?:\w+\s+)?cotton\b", re.I)  # no discount
FREE_SHIPPING: Final = claims_guard.BY_KEY["free_shipping"].words  # judged as a claim
PERCENT: Final = re.compile(r"\b(\d{1,3})\s?(?:%|percent\b)", re.I)
MONEY: Final = re.compile(
    r"(?:[$£€₹]|\bUSD)\s?(\d[\d,]*(?:\.\d+)?)|\b(\d[\d,]*(?:\.\d+)?)\s?(?:USD|dollars?|bucks)\b",
    re.I,
)
# These say what the offer is, so the live offer must say the same words.
OFFER_KIND: Final = re.compile(
    r"\b(?:\d|two|three)\s+for\s+(?:\d|one|two)\b|"
    r"\bhalf[\s-](?:off|price[d]?)\b|\bbogo\b|\bbuy\s+\w+,?\s+get\b|(?<![\w-])free\b|\bcomplimentary\b|"
    r"\bgifts?\s+with\b|\bclearance\b|\blimited[\s-]time\b|\blast\s+chance\b|\btoday\s+only\b|"
    r"\bends?\s+(?:soon|today|tonight|tomorrow)\b|\bcodes?\b(?:\s+\w+)?|\bcoupons?\b|\bvouchers?\b|"
    rf"\b{_NUMBER}\s+(?:percent|dollars?|bucks|off)\b",
    re.I,
)
# These only say that there is one, so any live offer will do.
SALE: Final = re.compile(
    r"\b(?:sales?|discount(?:s|ed)?|deals?|offers?|savings?|save|promo(?:tion)?s?|bargains?|reduced|"
    r"markdowns?|off|(?:special|lower|low|best)\s+prices?)\b",
    re.I,
)

SCHEMA: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["lines"],
    "properties": {
        "lines": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["number", "words"],
                "properties": {
                    "number": {"type": "integer"},
                    "words": {"type": "array", "items": {"type": "string"}},
                },
            },
        }
    },
}

Row = dict[str, Any]
_lock = threading.Lock()
_writing: set[tuple[str, str]] = set()


# ------------------------------------------------------------------ what the page shows
def with_choices(brand: str, ads: list[Row]) -> list[Row]:
    """The ads with, on every weak line, its saved `choices` and whether it still `needsWords`."""
    saved = _saved(brand)
    rules = _Rules(brand) if saved else None
    return [{**ad, "lines": [_shown(ad, x, saved, rules) for x in ad["lines"]]} for ad in ads]


def _shown(ad: Row, line: Row, saved: dict[str, list[str]], rules: _Rules | None) -> Row:
    if line["verdict"] not in WORTH_REPLACING:
        return line
    words = saved.get(_key(ad, line), []) if rules else []
    choices = [{"words": w, "problems": rules.problems(w)} for w in words] if rules else []
    return {**line, "choices": choices, "needsWords": all(c["problems"] for c in choices)}


def allowance(brand: str) -> Row:
    """Whether Claude can write, and what this week's limit for the brand's words has left."""
    return {
        "ready": claude.configured(),
        "weekUsd": round(agent_budget.spent((version_words.WORDS_KIND,), brand), 2),
        "limitUsd": version_words.weekly_cap(_today()),
    }


def _today() -> date:
    """The business date. Not the Meta account's: this page works before Meta is read."""
    return date.fromisoformat(ai_budget.today())


# ------------------------------------------------------------------ one press
def write(brand: str, ad: Row, all_ads: Iterable[Row]) -> None:
    """Ask Claude for the lines of one ad that need words, and keep them. `ad` and `all_ads` are
    as the page shows them."""
    if not claude.configured():
        raise HttpError(
            412,
            "ANTHROPIC_API_KEY is not set on the server, so Claude cannot write the lines.",
            "pending_setup",
        )
    with _one_at_a_time(brand, ad):
        # Read again here: somebody else's press may have ended since the page was read.
        ad = with_choices(brand, [ad])[0]
        weak = [x for x in ad["lines"] if x.get("needsWords")]
        if not weak:
            raise InputError(
                f"{ad['name']}: every weak line has new lines already. Reload the page."
            )
        _check_limit(brand)
        rules = _Rules(brand)
        found = _kept(ad, weak, _asked(brand, ad, weak, rules), rules)
        if not found:
            raise HttpError(
                502,
                f"{ad['name']}: every line Claude wrote was too long or already in the ad, so "
                "nothing was saved. Press again.",
                "claude_error",
            )
        _save(brand, found, {_key(a, x) for a in all_ads for x in a["lines"]})
    log.info("Creative %s: Claude wrote lines for %s of Google ad %s", brand, len(found), ad["id"])


def _check_limit(brand: str) -> None:
    """The brand's weekly limit, shared with the briefs, then the shared Claude budget (429 either
    way). Not versions.check_words_cap: that one asks the Meta account for the date."""
    now = allowance(brand)
    if now["weekUsd"] >= now["limitUsd"]:
        raise HttpError(
            429,
            f"This week's Claude allowance for this brand's briefs, ad texts and Google lines is "
            f"used up (${now['weekUsd']:.2f} of ${now['limitUsd']:.2f}). It resets on Monday; "
            "until then, write the line by hand in Google Ads.",
            "daily_limit",
        )
    ai_budget.check(version_words.WORDS_KIND)


@contextmanager
def _one_at_a_time(brand: str, ad: Row) -> Iterator[None]:
    """A second press on the same ad, from another screen, would pay for the same lines."""
    key = (brand, ad["id"])
    with _lock:
        if key in _writing:
            raise InputError(f"{ad['name']}: Claude is writing these lines already.")
        _writing.add(key)
    try:
        yield
    finally:
        with _lock:
            _writing.discard(key)


def _asked(brand: str, ad: Row, weak: list[Row], rules: _Rules) -> Row:
    """Claude's answer; its cost is recorded whether it worked or not."""
    try:
        answer, _model = claude._structured(
            _system(rules),
            _prompt(brand, ad, weak, rules),
            SCHEMA,
            version_words.EFFORT,
            max_tokens=MAX_TOKENS,
        )
        return answer
    finally:
        ai_budget.record(claude.take_usage(), brand, version_words.WORDS_KIND)


def _kept(ad: Row, weak: list[Row], answer: Row, rules: _Rules) -> dict[str, list[str]]:
    """The lines to keep for each weak line: short enough, neither in the ad nor offered for it
    before, those without a problem first. A weak line without one is left out, so
    its earlier lines stay."""
    taken = {_plain(x["words"]) for x in ad["lines"]}
    taken |= {_plain(c["words"]) for x in ad["lines"] for c in x.get("choices", [])}
    kept: dict[str, list[str]] = {}
    for item in answer.get("lines") or []:
        number = int(item.get("number") or 0)
        if not 1 <= number <= len(weak):
            continue
        line, fits = weak[number - 1], []
        for raw in item.get("words") or []:
            words = " ".join(str(raw).split())
            if words and len(words) <= line["longest"] and _plain(words) not in taken:
                taken.add(_plain(words))
                fits.append(words)
        if fits:
            kept[_key(ad, line)] = sorted(fits, key=lambda w: bool(rules.problems(w)))[:CHOICES]
    return kept


def _plain(words: str) -> str:
    """The words as Google compares them: capitals and end marks make no new line."""
    return " ".join(words.lower().split()).rstrip(".!")


# ------------------------------------------------------------------ what a line may say
class _Rules:
    """What the brand's lines may say today: its confirmed claims and its live offer."""

    def __init__(self, brand: str) -> None:
        self.confirmed = versions._confirmed_claims(brand)
        self.offer = versions._live_offer_quietly(brand) or ""
        self.today = _today()

    def problems(self, words: str) -> list[str]:
        """Why a line may not be copied; empty when it may."""
        found = claims_guard.problems(words, self.confirmed, self.offer)
        found += stale_offer_reasons(words, self.today, 0)
        return found + self._not_the_offer(FREE_SHIPPING.sub("", COTTON.sub("", words)))

    def _not_the_offer(self, words: str) -> list[str]:
        """What `words` offer that the live offer does not. The product an offer is for is not
        compared, so a person still reads the line."""
        offer = _spaced(self.offer)
        percents = set(PERCENT.findall(words)) - set(PERCENT.findall(self.offer))
        amounts = _amounts(words) - _amounts(self.offer)
        kinds = {m.group() for m in OFFER_KIND.finditer(words)}
        wrong = [
            *(f"{p}%" for p in sorted(percents)),
            *(f"${a}" for a in sorted(amounts)),
            *(f'"{k}"' for k in sorted(kinds) if not re.search(rf"\b{_spaced(k)}\b", offer)),
        ]
        found = [f"{w} is not in the live offer on Ads > Rules." for w in wrong]
        if not found and not self.offer and SALE.search(words):
            found.append("Names an offer, but no live offer is saved on Ads > Rules.")
        return found


def _amounts(words: str) -> set[str]:
    """The sums of money named, written one way: 1,059 and 1059.00 are both 1059."""
    named = (a or b for a, b in MONEY.findall(words))
    return {f"{float(n.replace(',', '')):.2f}".removesuffix(".00") for n in named}


def _spaced(words: str) -> str:
    return " ".join(re.sub(r"[-,]", " ", words.lower()).split())


# ------------------------------------------------------------------ the request
def _system(rules: _Rules) -> str:
    return (
        "You write headlines and descriptions for the Google ads of a home-textile brand whose "
        "customers are US women aged 30-65. Google shows several lines of an ad together, in any "
        "order, so each line must make sense alone. Plain, specific American English: name the "
        "product or a real reason to buy; no exclamation marks, no emojis, no ALL CAPS words.\n"
        "Only these product claims may be used: "
        + "; ".join(claims_guard.allowed_lines(rules.confirmed))
        + ".\nNever write any of these: "
        + "; ".join(claims_guard.forbidden_lines(rules.confirmed))
        + "; a sale that is over. A price, a discount or a sale only exactly as the live offer "
        "states it."
    )


def _prompt(brand: str, ad: Row, weak: list[Row], rules: _Rules) -> str:
    marks = {"best": " [sells best]", "less": " [weak]", "hardly": " [weak]"}
    lines = [
        f"Brand: {version_words.BRAND_NAME.get(brand, brand)}.",
        f"Google ad: {ad['name']} (campaign: {ad['campaign']}).",
        f"Live offer: {rules.offer or 'none, so write no price, discount or sale'}.",
        "",
        "The ad's lines now:",
        *(f"- {x['kind']}{marks.get(x['verdict'], '')}: {x['words']}" for x in ad["lines"]),
        "",
        f"Write {ASKED} new lines in place of each weak line below. Stay with the products this "
        "ad is about. Learn from the lines that sell best, give each new line its own reason to "
        "click, and repeat no line the ad has. The limit counts every letter and space; a longer "
        "line is thrown away.",
        *(
            f"{n}. {x['kind']}, at most {x['longest']} characters: {x['words']}"
            for n, x in enumerate(weak, 1)
        ),
        "Return one entry per number above, nothing else.",
    ]
    return "\n".join(lines)


# ------------------------------------------------------------------ what is kept
def _key(ad: Row, line: Row) -> str:
    """One line in one place: the same words can stand in two ads, or as two kinds."""
    return f"{ad['id']}|{line['kind']}|{line['id']}"


def _setting(brand: str) -> str:
    return f"creative_google_lines:{brand}"


def _saved(brand: str) -> dict[str, list[str]]:
    lines = generate._read(_setting(brand)).get("lines")
    return lines if isinstance(lines, dict) else {}


def _save(brand: str, found: dict[str, list[str]], still_there: set[str]) -> None:
    """Add the new lines to the saved ones, read again here: another ad's may have been added."""
    with _lock:
        lines = {k: v for k, v in _saved(brand).items() if k in still_there} | found
        generate._write(_setting(brand), {"lines": lines})

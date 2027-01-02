"""Creative Strategist > To make: how a card's ad is tested with the least money, what became of it,
and the lesson the next idea learns from (part 4 of docs/plans/creative-next-ads.md, owner 29 Dec
2026; behind CREATIVE_TEST_PLAN).

The plan: what is tested, where, how much a day and when to stop, by the rule the Ads pages use at
that moment (ads/metrics.py says it in words, so a card never states another one).
The result: every copy of the new ad added up and judged by that rule. An answer stays the answer:
an ad that wears out later did not fail its test; only becoming a winner changes it.
The lesson: once a day, after the day's first Meta read, each live card's result is stored
(creative_card.result and result_on) and a new answer writes one line in the card's history. The
weekly plan and the AI pack are given those lines.

NO MONEY for makers: budget, rule, spend, purchases and ROAS are worked out only for somebody with
Creative Strategist access (`sees_money`). What is stored, and every history line, has none.

Errors: nothing here is saved by a person, so nothing fails loudly. Figures or rules that cannot be
read leave the card as it was stored ("Live in Meta" before that); a daily step that fails, also
because the SQL file has not run, runs again the next day. All of it is logged.

Limit: rules set for one ad or product line on Ads > Rules are not used here.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..ads import metrics
from ..ads.config import sheet_test_rule_on
from ..shipping.supabase import SupabaseError
from . import board, creators, dollars, generate, products, tracking, version_briefs, versions
from . import patterns as p
from .brief_winners import MIN_PURCHASES
from .config import MIN_IMPRESSIONS, creative_config, store_for, test_plan_on

log = logging.getLogger(__name__)

TESTING, PASSED, FAILED, WINNER = "testing", "passed", "failed", "winner"
UNCLEAR, EARLY = "unclear", "early"
ANSWERS = (PASSED, FAILED, WINNER)
# What the Ads rule answers, as a stage of the card. "hold": it earns well on too few purchases.
STAGE_OF = {
    "testing": TESTING,
    "continue": TESTING,
    "hold": TESTING,
    "graduate": PASSED,
    "scale": PASSED,
    "stop": FAILED,
    "iterate": FAILED,
}
OUTCOME = {PASSED: "passed its test", FAILED: "did not pass its test", WINNER: "became a winner"}

HOOK, HOLD, CLICKS = "hookRate", "holdRate", "ctr"
# How the figure a change was made for reads on the card and in a lesson.
SAID = {
    HOOK: ("Opening", "stay"),
    HOLD: ("Holding", "keep watching"),
    CLICKS: ("Clicks", "click"),
}
USUAL_DAYS = 30  # the store's usual is the middle of its ads of these days
MOST_LESSONS = 10  # given to Claude, the newest first
BY = "Flowmerce"

Card = Mapping[str, Any]
Ads = Mapping[str, Mapping[str, Any]]


@dataclass(frozen=True)
class Rulebook:
    """The rule a test ad is judged by now, its numbers, and the ad account's own date."""

    rule: metrics.AdTestRule
    numbers: dict[str, float]
    today: date


# ------------------------------------------------------------------------------------- the plan
def tested(brief: Mapping[str, Any]) -> str:
    """The one thing this ad tests, in words."""
    if brief.get("type") != "new_ad":
        return f"{brief.get('change')}. Everything else stays as in the original."
    production = brief.get("production")
    test = production.get("test") if isinstance(production, Mapping) else None
    if isinstance(test, Mapping) and isinstance(test.get("variable"), str):
        variants = test.get("variants")
        texts = [v for v in variants if isinstance(v, str) and v] if variants else []
        name = test["variable"].replace("_", " ").capitalize()
        return f"{name}: {' against '.join(texts)}" if texts else name
    return "The idea itself: does this new ad sell."


def first_answer(book: Rulebook) -> str:
    """When a test ad can be answered, without its budget."""
    r = book.numbers
    first = metrics.test_days(r["test_spend"], r)
    last = metrics.test_days(book.rule.longest_spend(r), r)
    longer = f", or after {last} when it needs longer" if last > first else ""
    return f"{first} days after it starts{longer}."


def budget_and_rule(book: Rulebook) -> list[str]:
    """The smallest fair test by the store's own numbers (Creative Strategist access only)."""
    r = book.numbers
    a_day = r["test_spend"] / metrics.FAIR_TEST_DAYS
    return [
        f"Budget: ${a_day:,.0f} a day for {metrics.FAIR_TEST_DAYS} days "
        f"(${r['test_spend']:,.0f} in all).",
        *book.rule.words(r),
        f"A winner: {MIN_PURCHASES} or more purchases at ROAS {r['win_roas']:g} or more.",
    ]


# ------------------------------------------------------------------------------------- the result
def judged(total: Mapping[str, Any], book: Rulebook) -> dict[str, Any]:
    """Where a test stands, from all copies of its ad added up (`tracking.added_up`, in dollars):
    its stage, whether to make a new version (`again`) and the day of the next possible answer. The
    rule's own reason is left out: it speaks of 3 and 7 days, and here every day counts."""
    first, r = total["firstDay"], book.numbers
    if not first:
        return {"stage": EARLY, "again": False, "answerFrom": None}
    sums = total["sums"]
    life = metrics.Totals(
        spend=sums["spend"], purchases=sums["purchases"], value=sums["value"]
    )
    days = metrics.test_days(metrics.next_answer_spend(book.rule, life, r), r)
    answer, _reason = book.rule.judge(life, life, life, True, r)
    stage = WINNER if _won(life, r) else STAGE_OF[answer]
    if stage == FAILED and total["marketplace"]:
        stage = UNCLEAR
    return {
        "stage": stage,
        "again": stage == FAILED and answer == "iterate",
        "answerFrom": (date.fromisoformat(first) + timedelta(days=days)).isoformat()
        if stage == TESTING
        else None,
    }


def _won(life: metrics.Totals, r: Mapping[str, float]) -> bool:
    """A winner as on Winners: enough spend to judge, MIN_PURCHASES and the winning ROAS."""
    enough = life.spend >= r["test_spend"] and life.purchases >= MIN_PURCHASES
    return enough and life.roas >= r["win_roas"]


def settled(kept: Mapping[str, Any], fresh: dict[str, Any]) -> dict[str, Any]:
    """The stored answer of a test stands; only becoming a winner changes it."""
    if kept.get("stage") not in ANSWERS or fresh["stage"] in (WINNER, kept["stage"]):
        return fresh
    return {k: kept.get(k) for k in ("stage", "again", "answerFrom")}


def figure_of(brief: Mapping[str, Any]) -> str:
    """The viewer figure that shows whether the change worked: the opening, the holding or the
    clicks. A new video is looked at by its opening."""
    if brief.get("type") in board.HOLD_TYPES:
        return HOLD
    new_video = brief.get("type") == "new_ad" and brief.get("kind") == "video"
    return HOOK if new_video or brief.get("type") in board.HOOK_TYPES else CLICKS


def viewers(
    brief: Mapping[str, Any], new: Mapping[str, Any], original: Mapping[str, Any] | None
) -> dict[str, Any]:
    """The changed thing in viewer figures: the new ad's and the original's; None when too few
    people saw it, or it cannot be measured."""
    key = figure_of(brief)
    return {"figure": key, "new": _seen(new, key), "original": _seen(original, key)}


def _seen(ad: Mapping[str, Any] | None, key: str) -> float | None:
    if not ad or ad["sums"]["impressions"] < MIN_IMPRESSIONS:
        return None
    value = ad["rates"][key]
    return None if value is None else round(float(value), 1)


def viewer_line(shown: Mapping[str, Any], usual: float | None) -> str | None:
    """"Opening: 31% stay; the original 18%; 24% is usual here."""
    if shown["new"] is None:
        return None
    name, do = SAID[shown["figure"]]
    parts = [f"{name}: {shown['new']:g}% {do}"]
    if shown["original"] is not None:
        parts.append(f"the original {shown['original']:g}%")
    if usual is not None:
        parts.append(f"{round(usual, 1):g}% is usual here")
    return "; ".join(parts) + "."


def lesson(card: Card, stage: str, shown: Mapping[str, Any]) -> str:
    """What a finished test teaches, without money: "Changed on CR396: Hook. Opening 18% to 31%,
    passed its test."."""
    brief = card["brief"]
    original = metrics.ad_code(str((brief.get("ad") or {}).get("name") or ""))
    what = (
        f"Changed on {original}: {brief.get('change')}"
        if original and brief.get("type") != "new_ad"
        else f"New {brief.get('kind')} \"{str(card['title'])[:200]}\""
    )
    figures = ""
    if shown["new"] is not None:
        name = SAID[shown["figure"]][0]
        before = f"{shown['original']:g}% to " if shown["original"] is not None else ""
        figures = f"{name} {before}{shown['new']:g}%, "
    end = f"{figures}{OUTCOME[stage]}."
    return f"{what}. {end[0].upper()}{end[1:]}"


# ------------------------------------------------------------------------------------- the ads
def ad_ids(card: Card, seen: Mapping[str, Any], creatives: Mapping[str, str]) -> set[str]:
    """Every copy of a card's new ad: the ads with its code (`seen`, cards._in_meta), and the
    linked ad with its copies as Winners finds them. An ad named like the original cannot be told
    from the original's copies, so it is then judged alone."""
    code = str((card.get("brief") or {}).get("code") or "").upper()
    ids = set(seen["codes"].get(code, ())) if card["source"] == board.VERSION else set()
    linked = card.get("live_ad_id")
    if not linked:
        return ids
    copies = versions._copies(str(linked), dict(creatives))
    return ids | ({str(linked)} if original_of(card) in copies else copies)


def original_of(card: Card) -> str | None:
    return ((card.get("brief") or {}).get("ad") or {}).get("id")


def rulebook(brand: str) -> Rulebook:
    from ..ads import data as ads_data

    return Rulebook(
        metrics.SHEET_TEST_RULE if sheet_test_rule_on() else metrics.DAILY_TEST_RULE,
        metrics.rules_for(brand, ads_data.rules(brand)),
        versions._today(brand),
    )


def _creatives(brand: str, cards: Iterable[Card]) -> dict[str, str]:
    """Which ads are copies of each other; read only when an ad was linked by hand."""
    return versions._creatives(brand) if any(c.get("live_ad_id") for c in cards) else {}


def _ads(
    brand: str, ids: set[str], read: Callable[[str, list[str]], list[dict[str, Any]]]
) -> dict[str, dict[str, Any]] | None:
    """These ads' figures since they were made, in dollars, by id; None when the account's rate is
    not known (logged by dollars.py): rupees are never judged by a rule in dollars."""
    per_dollar = _per_dollar(brand)
    if per_dollar is None:
        return None
    rows = dollars.rows_in_dollars(read(brand, sorted(ids)), per_dollar) if ids else []
    ads = p.ad_performance(rows, {}, {}, [], dict(p.DEFAULT_RULE), keep_idle=True)
    return {a["adId"]: a for a in ads}


def _per_dollar(brand: str) -> float | None:
    """Units of the ad account's currency for one dollar, whatever CREATIVE_IN_DOLLARS shows
    elsewhere. The account is read once: a second read must not turn an unknown currency into
    dollars."""
    account = dollars._account_quietly(brand)
    if account is None:
        return None
    if dollars._currency_of(account) == dollars.USD:
        return 1.0
    return dollars._rate_of(brand, account)


# ------------------------------------------------------------------------------------- the card
def kept(card: Card) -> dict[str, Any]:
    """The result the daily step stored; empty before it, or before the SQL file has run."""
    return dict(card.get("result") or {})


def stored(card: Card) -> dict[str, Any] | None:
    """What the board shows of a live card, from the card itself: no figures are read."""
    result = kept(card)
    if not result:
        return None
    return {k: result.get(k) for k in ("stage", "again", "answerFrom")}


def shown(
    brand: str, card: Card, seen: Mapping[str, Any], sees_money: bool
) -> dict[str, Any]:
    """The test on a card's own page. `seen`: what Meta has for it (cards._in_meta)."""
    brief = card["brief"]
    book = _quietly(brand, "the test rule", lambda: rulebook(brand))
    return {
        "tested": tested(brief),
        "when": first_answer(book) if book else None,
        "where": brief.get("whereToTest") if sees_money else None,
        "money": budget_and_rule(book) if book and sees_money else [],
        "result": _result(brand, card, seen, book, sees_money)
        if board.live_ad(card, seen["made"])
        else None,
    }


def _result(
    brand: str,
    card: Card,
    seen: Mapping[str, Any],
    book: Rulebook | None,
    sees_money: bool,
) -> dict[str, Any] | None:
    ads = _quietly(brand, "the test's ads", lambda: _card_ads(brand, card, seen)) if book else None
    if book is None or not ads:
        return stored(card)
    new, original = ads
    now = settled(kept(card), judged(new, book))
    seen_by = viewers(card["brief"], new, original)
    usual = (kept(card).get("usual") or {}).get(seen_by["figure"])
    return {
        "stage": now["stage"],
        "again": now["again"],
        "answerFrom": now["answerFrom"],
        "viewers": viewer_line(seen_by, usual),
        "beside": seen_by["new"] is not None and seen_by["original"] is not None,
        "shop": new["marketplace"],
        "money": _earned(new) if sees_money else [],
    }


def _card_ads(
    brand: str, card: Card, seen: Mapping[str, Any]
) -> tuple[dict[str, Any], Mapping[str, Any] | None] | None:
    """The card's new ad, all copies added up, and its original: one read, kept 5 minutes."""
    ids = ad_ids(card, seen, _creatives(brand, [card]))
    original = original_of(card)
    ads = _ads(brand, ids | ({original} if original else set()), tracking._figures)
    return None if ads is None else _split(ids, original, ads)


def _split(
    ids: set[str], original: str | None, ads: Ads
) -> tuple[dict[str, Any], Mapping[str, Any] | None]:
    return tracking.added_up(ads[i] for i in ids if i in ads), ads.get(original or "")


def _earned(new: Mapping[str, Any]) -> list[str]:
    s = new["sums"]
    if not s["spend"]:
        return []
    sold = "1 purchase" if s["purchases"] == 1 else f"{s['purchases']:,.0f} purchases"
    return [f"${s['spend']:,.0f} spent, {sold}, ROAS {s['value'] / s['spend']:.2f}."]


def _quietly[T](brand: str, what: str, read: Callable[[], T]) -> T | None:
    try:
        return read()
    except SupabaseError as e:
        log.warning("Creative %s: %s not read (%s)", brand, what, e.state)
        return None


# ------------------------------------------------------------------------------------- once a day
def _day_key(brand: str) -> str:
    return f"creative_test_results:{brand}"


def is_due(brand: str, now: datetime | None = None) -> bool:
    """Whether today's results are still to be stored: Meta has been read today, on the ad
    account's own date, and the step has not begun today."""
    from ..ads import data as ads_data
    from ..ads.sync import account_today

    account = ads_data.account(f"meta:{brand}") or {}
    if not account.get("last_run_at"):
        return False
    zone = str(account.get("timezone") or "UTC")
    today = account_today(zone, now or datetime.now(UTC))
    read_on = account_today(zone, datetime.fromisoformat(str(account["last_run_at"])))
    return read_on == today and generate._read(_day_key(brand)).get("day") != today.isoformat()


def keep_results(brand: str) -> int:
    """Store where every live card's test stands; returns how many were stored. Run twice, it
    stores the same and writes no second line. The day is marked first, so a step that fails waits
    for the next day."""
    from . import cards  # it imports this file

    book = rulebook(brand)
    generate._write(_day_key(brand), {"day": book.today.isoformat()})
    every = cards._cards(brand)
    seen = cards._in_meta(brand, every)
    live = [
        c
        for c in every
        if cards._stage(c, seen) == board.LIVE
        and cards._shown(c, seen)
        and kept(c).get("stage") != WINNER  # nothing more to learn
    ]
    # Without Meta's list a version's copies are unknown, and an answer on some of them would stay.
    if not live or not seen["read"]:
        return 0
    creatives = _creatives(brand, live)
    ids = {str(c["id"]): ad_ids(c, seen, creatives) for c in live}
    originals = {o for c in live if (o := original_of(c))}
    ads = _ads(brand, originals.union(*ids.values()), tracking._ad_rows)
    if ads is None:
        return 0
    usual = _usual(brand, book.today)
    return sum(
        _keep(brand, c, book, _split(ids[str(c["id"])], original_of(c), ads), usual) for c in live
    )


def _keep(
    brand: str,
    card: Card,
    book: Rulebook,
    ads: tuple[dict[str, Any], Mapping[str, Any] | None],
    usual: Mapping[str, Mapping[str, float | None]],
) -> bool:
    """Store one card's result; the first time it gets an answer, write the lesson. Only if nobody
    stored one meanwhile. `updated_at` stays, so a person's open page can still be saved."""
    from . import cards

    before, (new, original) = kept(card), ads
    now = settled(before, judged(new, book))
    result = {k: now[k] for k in ("stage", "again", "answerFrom")}
    answered = now["stage"] in ANSWERS and now["stage"] != before.get("stage")
    text = (
        lesson(card, now["stage"], viewers(card["brief"], new, original))
        if answered
        else before.get("lesson")
    )
    row = {
        "result": {
            **result,
            "lesson": text,
            "usual": usual.get(str(card["brief"].get("kind")), {}),
        },
        # The date of an answer is the day it was given, not of the last look.
        "result_on": card.get("result_on")
        if now["stage"] in ANSWERS and not answered
        else book.today.isoformat(),
    }
    on = card.get("result_on")
    filters = [
        ("store", f"eq.{store_for(brand)}"),
        ("id", f"eq.{card['id']}"),
        ("result_on", f"eq.{on}" if on else "is.null"),
        # The ad it was judged by is still the linked one.
        ("live_ad_id", f"eq.{card['live_ad_id']}" if card.get("live_ad_id") else "is.null"),
    ]
    hit = products.client().update_returning(cards.CARD, filters, row)
    if hit and answered:
        cards._note(brand, card, str(text), BY)
    return bool(hit)


def _usual(brand: str, today: date) -> dict[str, dict[str, float | None]]:
    """The middle of the store's own ads of the last USUAL_DAYS, by kind; empty when they cannot be
    read: a card then shows no usual."""
    from ..ads import service as ads_service

    since = (today - timedelta(days=USUAL_DAYS)).isoformat()
    found = _quietly(
        brand, "the usual figures", lambda: ads_service.creatives(brand, since, None)["ads"]
    )
    if not found:
        return {}
    rates = version_briefs.usual_rates(found)
    clicks = {
        kind: creators.middle(
            a.get("ctr")
            for a in found
            if a.get("format") == form and (a.get("impressions") or 0) >= MIN_IMPRESSIONS
        )
        for kind, form in (("video", "video"), ("static", "image"))
    }
    return {
        "video": {HOOK: rates["hook_rate"], HOLD: rates["hold_rate"], CLICKS: clicks["video"]},
        "static": {CLICKS: clicks["static"]},
    }


# ------------------------------------------------------------------------------------- for Claude
def lessons(brand: str) -> list[str]:
    """What the store's finished tests taught, the newest first; none while the switch is off."""
    from . import cards

    if not test_plan_on() or creative_config().demo:
        return []
    params = [
        ("select", "result,result_on"),
        ("store", f"eq.{store_for(brand)}"),
        ("result_on", "not.is.null"),
        ("order", "result_on.desc"),
    ]
    rows = _quietly(
        brand,
        "the lessons",
        lambda: products.client().select(cards.CARD, params, limit=cards.MOST_CARDS).rows,
    )
    return [text for r in rows or [] if (text := kept(r).get("lesson"))][:MOST_LESSONS]

"""Ads > Today (owner, 11 Dec 2026; docs/plans/ads-today.md): the media buyer's one list a day, as
pure rules: no database, no network, no clock (the account's last full day and today are passed
in). today_service.py gathers the cards the existing rules already make (Actions, the losing ads,
the copy and audience tests, Diagnosis, Google's search terms, the whole account's device, placement
and age rows from Ads > Audiences); this file adds the new checks, puts
every card in one shape, applies the team's marks and ranks the list.

Full days only: `to` is the ad account's last full day (yesterday). Today's part-day is never
judged, because Meta adds purchases to the days after the click.

A card is a plain dict: id, group, title, where, current, proposed, evidence, confidence,
money_per_day (what the list is ranked by), money_label (how that money reads on the card) and
platform; an ad card also has ad_id, and a card that is worked on another page has tab.

Units: money in US dollars, ROAS and MER as plain ratios.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping
from datetime import date, timedelta
from typing import Any

from .metrics import FAIR_TEST_DAYS

# An ad is judged on at least this many full days: Meta adds purchases for days after the click, so
# a younger ad's stop or new-version card waits (owner's plan, 11 Dec 2026: no call before about 3
# days of data).
MIN_FULL_DAYS = 3
# An ad set whose live ads spent nothing in their last 3 full days is not spending (the d3 window).
IDLE_DAYS = 3
# A test ad still under its test spend after this many full days is stalled: Meta is not delivering
# it (owner, 11 Dec 2026). Younger ones keep the Fair test card or wait.
STALLED_DAYS = 14
# A stalled ABO ad with at least this many purchases at the winner's ROAS (the rules' win_roas) is
# worth a fair test of its own; every other stalled ad is turned off (owner, 11 Dec 2026).
RETEST_MIN_PURCHASES = 1
# Retargeting and bottom-of-funnel ad sets reach a small audience that already knows the shop, so
# they spend under the test spend by nature and are never stalled (owner, 11 Dec 2026). Found by
# the campaign's or the ad set's name, as the team writes them: "#3 CBO BOF", "Retargetting".
RETARGETING_NAME = re.compile(r"retarget|remarket|\bbofu?\b", re.IGNORECASE)
# Said on a re-test's line when its text names an old sale (Actions' Old sale text check).
OLD_SALE_NOTE = "; its text names an old sale: use the live offer in the new ad"
# Actions' kinds of card that are about one ad.
AD_CARD_KINDS = ("stop", "iterate", "test", "offer")
# A Done or a Dismiss holds this long; after it, a rule that still fires is a new call (a budget can
# need raising again next week). "Look again" holds until its own date.
MARK_HOLDS_DAYS = 7
# The furthest "Look again" date a person can pick.
LOOK_AGAIN_MAX_DAYS = 60
# The most cards of one kind, so one rule cannot bury the rest.
MOST_PER_GROUP = 6
# The most growth tests suggested at once: they are worth doing, not urgent.
MOST_GROW_CARDS = 2
# Google's search terms are judged on this many full days: a term gets few clicks a week.
GOOGLE_DAYS = 30

# Words that make a search term the brand's own name, which is never made a negative keyword.
# "riddhi" is the one misspelling in Ridhi's Google search terms of a year (owner, 18 Dec 2026).
BRAND_WORDS: dict[str, tuple[str, ...]] = {
    "ridhi": ("ridhi", "riddhi"),
    "cpc": ("cotton print", "cottonprint"),
}

# Each kind of card and its label on the page, in the order two cards worth the same money show.
GROUPS: dict[str, str] = {
    "stop": "Stop",
    "budget": "Budget",
    "idle": "Not spending",
    "offer": "Old sale text",
    "setup": "Set-up check",
    "result": "Test result",
    "refresh": "Scale a winner",
    "test": "Fair test",
    "stalled": "Stalled tests",
    "iterate": "New version",
    "grow": "Next test",
    "diagnosis": "Diagnosis",
    "audience": "Placement or audience",
    "google": "Google",
}
CONFIDENCE_ORDER = {"High": 0, "Medium": 1, "Low": 2}
# The ad cards a young ad cannot have yet: they judge its results.
JUDGES_RESULTS = ("stop", "iterate")


def is_live(a: Mapping[str, Any]) -> bool:
    """An ad that is delivering now and whose words and money the team sets (catalogue ads take
    theirs from the product feed)."""
    return bool(a["status"] == "ACTIVE" and a["_ctype"] != "catalog")


def look_again_on(to: date, days_live: int | None, days_needed: float) -> date | None:
    """The first day the ad will have `days_needed` full days: the day after its last needed day
    ends. None when its age is unknown."""
    if days_live is None:
        return None
    return to + timedelta(days=max(int(days_needed) - days_live, 0) + 1)


# ------------------------------------------------------------------ cards from the existing rules
def action_cards(
    actions: Iterable[Mapping[str, Any]], rows_by_id: Mapping[str, Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """The Actions rules' suggestions (service._action_cards) in Today's shape."""
    return [_from_action(a, rows_by_id) for a in actions]


def old_sale_ads(actions: Iterable[Mapping[str, Any]]) -> set[str]:
    """The ads whose text names an old sale (Actions' Old sale text check)."""
    return {ad_id for a in actions if a["group"] == "offer" and (ad_id := _ad_id_of(a))}


def _ad_id_of(a: Mapping[str, Any]) -> str | None:
    # Actions' ad cards are named "<kind>:<ad id>"; budget cards "budget:<campaign id>".
    return str(a["id"]).split(":", 1)[1] if a["group"] in AD_CARD_KINDS else None


def _from_action(
    a: Mapping[str, Any], rows_by_id: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    ad_id = _ad_id_of(a)
    ad = rows_by_id.get(ad_id or "")
    money, label = 0, ""
    if a["group"] == "stop" and ad:
        money = round(ad["spend_7d"] / 7)
        label = f"${money:,}/day spent on it"
    elif a["group"] == "budget":
        change = int(a.get("daily_impact") or 0)
        money = abs(change)
        label = f"{'+' if change > 0 else '−'}${money:,}/day"
    elif a["group"] == "test":
        label = f"${int(a.get('daily_impact') or 0):,}/day for the test"
    return {
        "id": a["id"],
        "group": a["group"],
        "title": a["title"],
        "where": a.get("where", ""),
        "current": a.get("current", ""),
        "proposed": a.get("proposed", ""),
        "evidence": a.get("evidence", ""),
        "confidence": a.get("confidence", "Medium"),
        "money_per_day": money,
        "money_label": label,
        "platform": "meta",
        "ad_id": ad_id,
        **({"tab": a["tab"]} if a.get("tab") else {}),
    }


def losing_cards(losing: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Losing ads in scaling campaigns (buyer_plan.losing_ads): pause them, and what to do with the
    campaign budget."""
    out = []
    for x in losing:
        money = round(x["spend_7d"] / 7)
        out.append(
            {
                "id": x["item_id"],
                "group": "stop",
                "title": x["name"],
                "where": f"{x['campaign']} › {x['ad_set']}",
                "current": "Active",
                "proposed": "Paused",
                "evidence": (
                    f"${round(x['spend_7d']):,} in the last 7 days at ROAS "
                    f"{x['roas_7d'] or 0:.2f}. {x['todo']}"
                ),
                "confidence": "High",
                "money_per_day": money,
                "money_label": f"${money:,}/day spent on it",
                "platform": "meta",
                "ad_id": x["id"],
            }
        )
    return out


def result_cards(
    copy_runs: Iterable[Mapping[str, Any]], audience_runs: Iterable[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Copy and audience tests with an answer to act on (ad_tests): won, lost, or set up wrong."""
    out = []
    for t in copy_runs:
        if t["state"] == "won":
            out.append(_result_card(f"copy:{t['code']}:{t['ad_set']}", "Copy test", t))
    for t in audience_runs:
        if t["state"] in ("won", "lost", "unclear"):
            out.append(_result_card(f"aud:{t['code']}:{t['ad_set']}", "Audience test", t))
    return out


def _result_card(card_id: str, kind: str, t: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "id": card_id[:200],
        "group": "result",
        "title": f"{kind} {t['code']}",
        "where": t["ad_set"],
        "current": f"Running {t['days']} days",
        "proposed": "Done: act on the answer",
        "evidence": t["answer"],
        "confidence": "High" if t["state"] in ("won", "lost") else "Medium",
        "money_per_day": 0,
        "money_label": "",
        "platform": "meta",
    }


def grow_cards(
    copy_ready: Iterable[Mapping[str, Any]],
    audience_ready: Iterable[Mapping[str, Any]],
    opts: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Proven winners worth a copy test or an audience test (ad_tests' candidates), the most
    purchases first. `opts`: the brand's rules (`rules`) and how many audience tests run now
    (`audience_running`)."""
    r = opts["rules"]
    free = max(int(r["audience_max_running"]) - int(opts["audience_running"]), 0)
    out = [
        _grow_card(
            a,
            "copy",
            "Copy test: the same ad with 3 texts",
            f"Run it {r['copy_test_days']:g} days; the best ROAS with "
            f"{r['copy_min_purchases']:g}+ purchases wins.",
        )
        for a in _worth_growing(copy_ready)[:MOST_GROW_CARDS]
    ]
    out += [
        _grow_card(
            a,
            "aud",
            "Audience test: a CONTROL and a TEST copy at "
            f"${round(r['audience_daily_budget']):,}/day",
            f"Run it {r['audience_test_days']:g} days; TEST wins at "
            f"{r['audience_win_pct']:g}% better ROAS with {r['audience_test_purchases']:g}+ "
            "purchases.",
        )
        for a in _worth_growing(audience_ready)[: min(free, MOST_GROW_CARDS)]
    ]
    return out


def _worth_growing(ads: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """The candidates the most bought first, without stalled ads: their Stalled tests card says
    what to do with them, so they don't take one of the MOST_GROW_CARDS places."""
    live = (a for a in ads if not is_stalled(a))
    return sorted(live, key=lambda a: -float(a["lifetime"]["purchases"]))


def _grow_card(a: Mapping[str, Any], kind: str, proposed: str, rule: str) -> dict[str, Any]:
    life = a["lifetime"]
    return {
        "id": f"grow-{kind}:{a['code']}"[:200],
        "group": "grow",
        "title": a["name"],
        "where": f"{a['campaign']} › {a['ad_set']}",
        "current": f"{int(life['purchases'])} purchases at ROAS {life['roas'] or 0:.2f}",
        "proposed": proposed,
        "evidence": f"A proven winner with no test running. {rule}",
        "confidence": "Medium",
        "money_per_day": 0,
        "money_label": "",
        "platform": "meta",
        "ad_id": a["id"],
    }


def audience_cards(found: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The whole account's flagged devices, placements and age groups (team feedback point 6, 12
    Dec 2026), worked on Ads > Audiences. Money at stake per day over the read's days: all of a
    no-sale row's spend; for a weak row, the part of its spend that did not earn the account's
    ROAS. Medium confidence: the split is Meta's own estimate."""
    window = found.get("window")
    if not window:
        return []
    days = (date.fromisoformat(window["to"]) - date.fromisoformat(window["from"])).days + 1
    return [_audience_card(s, window, days) for s in found["flags"]]


def _audience_card(s: Mapping[str, Any], window: Mapping[str, str], days: int) -> dict[str, Any]:
    spend = float(s["spend"])
    if s["flag"]["kind"] == "weak" and s["account_roas"]:
        spend *= max(0.0, 1 - float(s["roas"]) / float(s["account_roas"]))
    money = round(spend / days)
    return {
        "id": f"audience:{s['split']}:{s['segment']}",
        "group": "audience",
        "title": s["label"],
        "where": f"All products · {s['split_label']}",
        "current": s["flag"]["why"],
        "proposed": s["flag"]["do"],
        "evidence": f"Meta's own estimate for {window['from']} to {window['to']}; "
        "see Ads › Audiences, All products.",
        "confidence": "Medium",
        "money_per_day": money,
        "money_label": f"about ${money:,}/day at stake" if money else "",
        "platform": "meta",
        "tab": "audiences",
    }


def diagnosis_cards(findings: Iterable[Mapping[str, Any]], days: int) -> list[dict[str, Any]]:
    """Diagnosis's findings that call for action (severity "act"), the most money first. Its money
    at stake is for the whole window of `days` days."""
    act = [f for f in findings if f["severity"] == "act"]
    act.sort(key=lambda f: -float(f["money_at_stake"] or 0))
    out = []
    for f in act[:MOST_PER_GROUP]:
        money = round(float(f["money_at_stake"] or 0) / days)
        out.append(
            {
                "id": f["id"],
                "group": "diagnosis",
                "title": f["title"],
                "where": f["entity"]["name"],
                "current": f["cause"],
                "proposed": (f["actions"] or ["See Diagnosis"])[0],
                "evidence": " ".join(f["evidence"]),
                "confidence": "Medium",
                "money_per_day": money,
                "money_label": f"about ${money:,}/day at stake" if money else "",
                "platform": "meta",
                "tab": "diagnosis",
            }
        )
    return out


def google_cards(
    answer: Mapping[str, Any], brand: str, r: Mapping[str, float]
) -> list[dict[str, Any]]:
    """Google search terms of the last GOOGLE_DAYS full days (service.search_terms): terms that
    spent the test spend without a sale become negative keywords (never the brand's own name), and
    terms that win by the sheet's rule become keywords of their own."""
    keywords = {str(k["text"]).lower() for k in answer["keywords"]}
    terms = [t for t in answer["terms"] if t["term"]]
    waste = [
        t
        for t in terms
        if not _is_brand_term(t, brand) and t["purchases"] == 0 and t["spend"] >= r["test_spend"]
    ]
    wins = [
        t
        for t in terms
        if str(t["term"]).lower() not in keywords
        and t["purchases"] >= r["graduate_min_purchases"]
        and (t["roas"] or 0) >= r["win_roas"]
    ]
    out = [_negative_card(t) for t in sorted(waste, key=lambda t: -t["spend"])[:MOST_PER_GROUP]]
    out += [_keyword_card(t) for t in sorted(wins, key=lambda t: -t["purchases"])[:MOST_PER_GROUP]]
    return out


def _is_brand_term(t: Mapping[str, Any], brand: str) -> bool:
    words = BRAND_WORDS.get(brand, ())
    return bool(t["is_brand"]) or any(w in str(t["term"]).lower() for w in words)


def _negative_card(t: Mapping[str, Any]) -> dict[str, Any]:
    money = round(t["spend"] / GOOGLE_DAYS)
    return {
        "id": f"gneg:{t['term']}"[:200],
        "group": "google",
        "title": f"“{t['term']}”",
        "where": "Google search terms",
        "current": "Search term, no sale",
        "proposed": "Negative keyword",
        "evidence": (
            f"${round(t['spend']):,} and {t['clicks']:,} clicks in {GOOGLE_DAYS} days, no purchase."
        ),
        "confidence": "High",
        "money_per_day": money,
        "money_label": f"${money:,}/day with no sale" if money else "",
        "platform": "google",
    }


def _keyword_card(t: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "id": f"gkw:{t['term']}"[:200],
        "group": "google",
        "title": f"“{t['term']}”",
        "where": "Google search terms",
        "current": "Search term only",
        "proposed": "Its own keyword (exact match)",
        "evidence": (
            f"{int(t['purchases'])} purchases at ROAS {t['roas'] or 0:.2f} in {GOOGLE_DAYS} days."
        ),
        "confidence": "Medium",
        "money_per_day": 0,
        "money_label": "",
        "platform": "google",
    }


# ------------------------------------------------------------------ the new checks
def idle_cards(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Ad sets whose live ads all spent nothing in their last IDLE_DAYS full days, every ad live at
    least that long: Meta is not delivering them, so they need checking or switching off."""
    by_set: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for a in rows:
        if is_live(a):
            by_set[str(a["ad_set_id"])].append(a)
    out = []
    for set_id, ads in by_set.items():
        ages = [a["days_live"] for a in ads]
        if any(d is None or d < IDLE_DAYS for d in ages) or any(a["spend_3d"] for a in ads):
            continue
        if all(is_stalled(a) for a in ads):
            continue  # its Stalled tests card says which ads to turn off
        first = ads[0]
        out.append(
            {
                "id": f"idle:{set_id}",
                "group": "idle",
                "title": first["ad_set"],
                "where": first["campaign"],
                "current": f"$0 in the last {IDLE_DAYS} full days",
                "proposed": "Spending again, or switched off",
                "evidence": (
                    f"{len(ads)} live ad{'' if len(ads) == 1 else 's'}, none spent anything in "
                    f"{IDLE_DAYS} full days. Check the budget, the schedule, the audience size and "
                    "whether the ads were approved; if the ad set is not needed, switch it off."
                ),
                "confidence": "High",
                "money_per_day": 0,
                "money_label": "",
                "platform": "meta",
            }
        )
    return out


# Which of Ads > Checks' problems become Today cards, by check and severity (team feedback, 12 Dec
# 2026; point 7 approved by the owner the same day). Offer problems are Actions' offer cards; the
# vertical-version and video-and-still checks stay on Checks, as nearly every square picture would
# otherwise fill Today.
TODAY_CHECKS: dict[str, frozenset[str]] = {
    "page": frozenset({"fix"}),
    "budget": frozenset({"fix"}),
    "few_ads": frozenset({"fix"}),
    "fresh": frozenset({"fix"}),
    "page_load": frozenset({"look"}),
    # A live ad that claims something unconfirmed (the claims guard, owner 17 Dec 2026).
    "claim": frozenset({"fix"}),
    # A rule for specific ads whose conditions hold (owner, 17 Dec 2026, ADS_AD_RULES).
    "rule": frozenset({"fix", "look"}),
}


def setup_cards(problems: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Ads > Checks' problems that TODAY_CHECKS sends to Today, worked on Ads > Checks; a planned
    ad's says it is not live yet."""
    out = []
    for p in problems:
        if p["severity"] not in TODAY_CHECKS.get(p["check"], frozenset()):
            continue
        money = round(float(p["spend_7d"]) / 7)
        out.append(
            {
                "id": f"setup:{p['id']}",
                "group": "setup",
                "title": p["name"],
                "where": f"Not live yet · {p['where']}" if p.get("planned") else p["where"],
                "current": p["problem"],
                "proposed": p["fix"],
                "evidence": "Found by Ads › Checks; the card goes once it is fixed.",
                "confidence": "High" if p["severity"] == "fix" else "Medium",
                "money_per_day": money,
                "money_label": f"${money:,}/day spent on it" if money else "",
                "platform": "meta",
                "tab": "checks",
                # Opens the part of Checks the problem is listed in (tester review, 18 Dec 2026).
                "part": p["severity"],
                **({"ad_id": p["ad_id"]} if p.get("ad_id") else {}),
            }
        )
    return out


def is_stalled(a: Mapping[str, Any]) -> bool:
    """A live test ad still under its test spend after STALLED_DAYS full days or more, outside
    retargeting and bottom-of-funnel ad sets."""
    days = a["days_live"]
    old_enough = days is not None and days >= STALLED_DAYS
    return is_live(a) and a["verdict"] == "testing" and old_enough and not is_retargeting(a)


def is_retargeting(a: Mapping[str, Any]) -> bool:
    """An ad in a retargeting or bottom-of-funnel campaign or ad set, by their names."""
    return bool(RETARGETING_NAME.search(f"{a['campaign'] or ''} {a['ad_set'] or ''}"))


def stalled_cards(
    rows: Iterable[Mapping[str, Any]], r: Mapping[str, float], old_sale: Collection[str] = ()
) -> list[dict[str, Any]]:
    """One card per ad set with stalled test ads: the ABO ads worth it get a fair test in an ad set
    of their own, the rest are turned off. In a CBO Meta already chose not to spend on them, so
    they are always turned off (owner, 11 Dec 2026). `old_sale`: the ads whose text names an old
    sale, so a re-test is made with the live offer."""
    by_set: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for a in rows:
        if is_stalled(a):
            by_set[str(a["ad_set_id"])].append(a)
    return [_stalled_card(ads, r, old_sale) for ads in by_set.values()]


def left_to_stalled_cards(
    cards: Iterable[dict[str, Any]], rows_by_id: Mapping[str, Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """The cards without those about a stalled ad: its ad set's Stalled tests card says what to do
    with it, so no ad shows twice on Today (owner, 11 Dec 2026)."""
    return [c for c in cards if not _about_a_stalled_ad(c, rows_by_id)]


def _about_a_stalled_ad(
    card: Mapping[str, Any], rows_by_id: Mapping[str, Mapping[str, Any]]
) -> bool:
    ad = rows_by_id.get(card.get("ad_id") or "")
    return ad is not None and is_stalled(ad)


def _stalled_card(
    ads: list[Mapping[str, Any]], r: Mapping[str, float], old_sale: Collection[str]
) -> dict[str, Any]:
    ads = sorted(ads, key=lambda a: -float(a["lifetime"]["spend"]))
    retest = [a for a in ads if _worth_a_retest(a, r)]
    off = [a for a in ads if not _worth_a_retest(a, r)]
    first, test = ads[0], round(r["test_spend"])
    days = sorted(a["days_live"] for a in ads)
    ages = f"{days[0]}" if days[0] == days[-1] else f"{days[0]} to {days[-1]}"
    money = round(sum(float(a["spend_7d"] or 0) for a in ads) / 7)
    why = (
        f"In a CBO Meta chooses which ads get the money; after {STALLED_DAYS}+ full days it has "
        f"not given these their ${test:,} test spend."
        if first["_ctype"] == "cbo"
        else f"After {STALLED_DAYS}+ full days none has had its ${test:,} test spend."
    )
    todo = []
    if retest:
        todo.append(
            f"Re-test in a new ad set, ${test:,} over {FAIR_TEST_DAYS} days: "
            f"{'; '.join(_stalled_line(a, _old_sale_note(a, old_sale)) for a in retest)}."
        )
    if off:
        todo.append(f"Turn off: {'; '.join(_stalled_line(a) for a in off)}.")
    return {
        "id": f"stalled:{first['ad_set_id']}",
        "group": "stalled",
        "title": first["ad_set"],
        "where": first["campaign"],
        "current": f"{_count(len(ads), 'test ad')} under ${test:,} after {ages} full days",
        "proposed": _stalled_plan(len(off), len(retest)),
        "evidence": " ".join([why, *todo]),
        "confidence": "High",
        "money_per_day": money,
        "money_label": f"${money:,}/day spent on them" if money else "",
        "platform": "meta",
    }


def _stalled_plan(off: int, retest: int) -> str:
    """'Turn off 4, re-test 1', 'Turn off 4' or 'Re-test 1'."""
    text = ", ".join(
        p for p in (f"turn off {off}" if off else "", f"re-test {retest}" if retest else "") if p
    )
    return text[:1].upper() + text[1:]


def _worth_a_retest(a: Mapping[str, Any], r: Mapping[str, float]) -> bool:
    life = a["lifetime"]
    return bool(
        a["_ctype"] == "abo"
        and life["purchases"] >= RETEST_MIN_PURCHASES
        and (life["roas"] or 0) >= r["win_roas"]
    )


def _old_sale_note(a: Mapping[str, Any], old_sale: Collection[str]) -> str:
    return OLD_SALE_NOTE if str(a["id"]) in old_sale else ""


def _stalled_line(a: Mapping[str, Any], note: str = "") -> str:
    """The ad by its full name (codes repeat across copies and can be cut short), what it spent
    and sold, then the note."""
    life = a["lifetime"]
    bought = round(life["purchases"])  # Meta sends counts as decimals (2.0)
    sales = (
        f"{_count(bought, 'purchase')}, ROAS {life['roas'] or 0:.2f}" if bought else "no purchase"
    )
    return f"{a['name']} (${round(life['spend']):,}, {sales}{note})"


def _count(n: int, thing: str) -> str:
    return f"{n} {thing}{'' if n == 1 else 's'}"


def waiting(rows: Iterable[Mapping[str, Any]], to: date, test_spend: float) -> list[dict[str, Any]]:
    """Live ads still in their test (the sheet's "testing": under the test spend), the most spent
    first, each with when to look again: the day it has MIN_FULL_DAYS full days, or once it has
    spent the test spend. Stalled ads are not waiting: they are on a Stalled tests card."""
    ads = sorted(
        (a for a in rows if is_live(a) and a["verdict"] == "testing" and not is_stalled(a)),
        key=lambda a: -float(a["lifetime"]["spend"]),
    )
    return [_waiting_ad(a, to, a["reason"]) for a in ads]


def too_early(
    cards: Iterable[dict[str, Any]], rows_by_id: Mapping[str, Mapping[str, Any]], to: date
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(cards to act on, ads that wait): a stop or new-version card for an ad with fewer than
    MIN_FULL_DAYS full days waits until it has them."""
    act, wait = [], []
    for c in cards:
        ad = rows_by_id.get(c.get("ad_id") or "")
        young = ad is not None and (ad["days_live"] or 0) < MIN_FULL_DAYS
        if c["group"] in JUDGES_RESULTS and young and ad is not None:
            wait.append(
                _waiting_ad(
                    ad, to, f"{c['proposed']} is not judged before {MIN_FULL_DAYS} full days."
                )
            )
        else:
            act.append(c)
    return act, wait


def _waiting_ad(a: Mapping[str, Any], to: date, why: str) -> dict[str, Any]:
    young = (a["days_live"] or 0) < MIN_FULL_DAYS
    day = look_again_on(to, a["days_live"], MIN_FULL_DAYS) if young else None
    return {
        "id": a["id"],
        "title": a["name"],
        "where": f"{a['campaign']} › {a['ad_set']}",
        "days_live": a["days_live"],
        "spent": a["lifetime"]["spend"],
        "why": why,
        "look_again": day.isoformat() if day else None,
    }


def running_tests(
    copy_runs: Iterable[Mapping[str, Any]],
    audience_runs: Iterable[Mapping[str, Any]],
    opts: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Copy and audience tests without an answer yet, each with the day it has its test days.
    `opts`: the brand's rules (`rules`) and the account's last full day (`to`)."""
    r, to = opts["rules"], opts["to"]
    out = []
    # A copy test with no text at its purchases yet keeps running; an audience test without its
    # CONTROL copy is set up wrong, so it is a card (result_cards), not a wait.
    for kind, runs, days, waits in (
        ("Copy test", copy_runs, r["copy_test_days"], ("running", "unclear")),
        ("Audience test", audience_runs, r["audience_test_days"], ("running",)),
    ):
        for t in runs:
            if t["state"] not in waits:
                continue
            day = look_again_on(to, t["days"], days) if t["state"] == "running" else None
            out.append(
                {
                    "id": f"{kind}:{t['code']}:{t['ad_set']}"[:200],
                    "title": f"{kind} {t['code']}",
                    "where": t["ad_set"],
                    "days_live": t["days"],
                    "spent": None,
                    "why": t["answer"],
                    "look_again": day.isoformat() if day else None,
                }
            )
    return out


# ------------------------------------------------------------------ marks and order
def mark_state(mark: Mapping[str, Any] | None, today: date) -> str:
    """What a card's saved mark means on `today`: 'open', 'done', 'dismissed' or 'later'. `mark`:
    {status, look_again (date or None), marked_on (the store's day or None)}."""
    if not mark:
        return "open"
    if mark.get("look_again"):
        return "later" if mark["look_again"] > today else "open"
    marked_on = mark.get("marked_on")
    if marked_on is not None and (today - marked_on).days >= MARK_HOLDS_DAYS:
        return "open"
    return "done" if mark["status"] == "done" else "dismissed"


def with_marks(
    cards: Iterable[dict[str, Any]], marks: Mapping[str, Mapping[str, Any]], today: date
) -> list[dict[str, Any]]:
    """Each card with its state and, when snoozed, its look-again day (new dicts)."""
    out = []
    for c in cards:
        mark = marks.get(c["id"])
        state = mark_state(mark, today)
        later = mark["look_again"].isoformat() if state == "later" and mark else None
        out.append({**c, "state": state, "look_again": later})
    return out


def ranked(cards: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ranked by the money per day, then confidence, then the kind's place in GROUPS; one card per
    id (two sources can name the same ad: the higher-ranked card stays) and at most MOST_PER_GROUP
    of a kind."""
    seen: set[str] = set()
    per_group: dict[str, int] = defaultdict(int)
    order = list(GROUPS)
    out = []
    for c in sorted(
        cards,
        key=lambda c: (
            -c["money_per_day"],
            CONFIDENCE_ORDER.get(c["confidence"], 9),
            order.index(c["group"]),
        ),
    ):
        if c["id"] in seen or per_group[c["group"]] >= MOST_PER_GROUP:
            continue
        seen.add(c["id"])
        per_group[c["group"]] += 1
        out.append(c)
    return out


def stop_wins(cards: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """The cards without an "Add to the scaling campaign" card for an ad that also has a Stop card:
    one ad cannot be both copied and paused, and Stop wins (owner, 18 Dec 2026)."""
    cards = list(cards)
    stopped = {c["id"].removeprefix("stop:") for c in cards if c["id"].startswith("stop:")}
    return [c for c in cards if not (c["id"].startswith("add:") and c["id"][4:] in stopped)]


def held_back(cards: Iterable[dict[str, Any]]) -> dict[str, int]:
    """Per kind, how many open cards ranked() left out for MOST_PER_GROUP (not the repeats of an
    id): the page says so, so a seventh Stop card is never silently missing (tester review,
    18 Dec 2026)."""
    cards = list(cards)
    shown = {c["id"] for c in ranked(cards)}
    left_out: dict[str, str] = {}  # id -> its kind; an id shown under any kind is not left out
    for c in cards:
        if c["id"] not in shown:
            left_out.setdefault(c["id"], c["group"])
    return dict(Counter(left_out.values()))


def check_look_again(day: date, today: date) -> str | None:
    """Why a "Look again" day cannot be used, or None when it can."""
    if day <= today:
        return "Pick a day after today."
    if day > today + timedelta(days=LOOK_AGAIN_MAX_DAYS):
        return f"Pick a day within {LOOK_AGAIN_MAX_DAYS} days."
    return None


# ------------------------------------------------------------------ the store line
def store_line(overview: Mapping[str, Any], break_even: float) -> dict[str, Any]:
    """The brand's store sales against all its ad spend (Overview's answer for the last 7 full
    days, bulk orders left out as on Overview), against the break-even, beside what Meta and Google
    each claim. The claims stay apart, as on Overview: two platforms can claim the same order."""
    m = overview["metrics"]
    mer = m["mer_ex_bulk"]["value"]
    return {
        "from": overview.get("from"),
        "to": overview.get("to"),
        "mer": mer,
        "break_even": break_even,
        "state": break_even_state(mer, break_even),
        "sales": m["sales_ex_bulk"]["value"],
        "spend": m["total_spend"]["value"],
        # Missing spend days make the figure look better than it is (tester review, 18 Dec 2026).
        "complete": bool(overview.get("complete", True)),
        "platforms": [
            {"platform": p["platform"], "roas": p["roas"], "value": p["value"]}
            for p in overview["platforms"]
            if p.get("value") is not None
        ],
    }


def break_even_state(mer: float | None, break_even: float) -> str | None:
    """'above', 'at' or 'below' the break-even, to the cent (the owner: the brand makes money only
    above it); None with no ad spend."""
    if mer is None:
        return None
    if round(mer, 2) == round(break_even, 2):
        return "at"
    return "above" if mer > break_even else "below"

"""The Ads rules, as pure functions: no database, no network. The same rules drive the sample data
in the preview copy (frontend/src/demo/modules/ads.js), so the screens behave the same on sample
and real numbers.

Units: money in US dollars, rates in percent (3.6 means 3.6%), ROAS and MER as plain ratios.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, fields
from datetime import date, timedelta
from typing import Any

# The rule set from the Daily sheet's Rules tab (24 Oct 2026). Every value is editable per brand on
# the Rules tab; ads.rules stores only what the team changed. fx_rate is not here: rates live in
# ads.fx_rates with a start day.
DEFAULT_RULES: dict[str, float] = {
    "goal_daily_sales": 20000,
    "bulk_order_min": 1500,
    "target_roas": 2.2,
    "target_mer": 2.5,
    "mer_floor": 2.2,
    # The store's sales per $1 of all ad spend (bulk orders left out) at which the brand breaks
    # even (owner, 11 Dec 2026: "above 3"). Ads > Today's top line is judged against it.
    "break_even_mer": 3.0,
    "gate_green_3d": 2.2,
    "gate_green_7d": 2.0,
    "gate_red": 1.8,
    "budget_up_7d": 2.2,
    "budget_up_3d": 1.8,
    "budget_down_7d": 1.6,
    "budget_down_3d": 1.4,
    "budget_step_pct": 20,
    "test_spend": 110,
    "proven_spend": 220,
    "stop_roas": 1.5,
    "scale_roas": 2.2,
    "scale_3d_roas": 1.8,
    "scale_min_purchases": 5,
    "graduate_min_purchases": 3,
    "cbo_min_ads": 4,
    "cbo_max_ads": 8,
    # ABO to CBO (team feedback, 12 Dec 2026; owner chose them for this page only): a test ad still
    # running with at least this many lifetime purchases and a lifetime ROAS above this moves to its
    # product's scaling campaign.
    "move_cbo_purchases": 8,
    "move_cbo_roas": 1.9,
    # Audiences (team feedback, 12 Dec 2026, point 5; owner chose "figures plus flags"): a segment
    # is judged once it has spent this many times its product line's cost per purchase, and flagged
    # when it sold nothing or its ROAS is under this % of the line's.
    "segment_spend_x": 1.5,
    "segment_weak_pct": 50,
    # Ads > Checks (team feedback, 12 Dec 2026, point 7; owner chose them): a live scaling ad set
    # holds at least this many live ads; each product line gets a new ad at least every
    # fresh_ad_days; an ad with page_load_min_clicks clicks in 7 days is looked at when under
    # page_load_min_pct % of them reach the page (a rule of thumb, Meta sets none).
    "scale_set_min_ads": 3,
    "fresh_ad_days": 30,
    "page_load_min_clicks": 30,
    "page_load_min_pct": 70,
    # The highest discount the store offers now (owner, 9 Dec 2026: "up to 70%" on both stores). An
    # ad claiming more gets an Old sale text card on Today; 0 turns that check off.
    "max_offer_pct": 70,
    # The media buyer's sheet (owner, 9 Dec 2026; used while ADS_SHEET_TEST_RULE is on): after the
    # test spend, ROAS at least win_roas wins, from extend_roas gets extend_days more days, below is
    # turned off.
    "win_roas": 2.2,
    "extend_roas": 1.8,
    "extend_days": 2,
    # Copy test: the same winning ad with 3 texts. Only winners with this many lifetime purchases
    # (Flowmerce's starting value: the sheet named 6 winners without a number), judged after
    # copy_test_days; the best ROAS wins if it has at least copy_min_purchases.
    "copy_winner_purchases": 20,
    "copy_test_days": 3,
    "copy_min_purchases": 5,
    # Audience test: a CONTROL and a TEST copy of a proven winner's ad set at the same daily budget.
    "audience_min_purchases": 30,
    "audience_min_roas": 2.2,
    "audience_daily_budget": 50,
    "audience_test_days": 5,
    "audience_win_pct": 15,
    "audience_test_purchases": 10,
    "audience_max_running": 2,
}
# Cotton Print Club's own starting goal; everything else starts as Ridhi's.
BRAND_DEFAULTS: dict[str, dict[str, float]] = {"cpc": {"goal_daily_sales": 8000}}
RULE_LIMITS: dict[str, tuple[float, float]] = {
    "fx_rate": (1, 500),
    "goal_daily_sales": (100, 1e7),
    "bulk_order_min": (50, 1e6),
    "budget_step_pct": (1, 50),
    "cbo_min_ads": (1, 50),
    "cbo_max_ads": (1, 50),
    "move_cbo_purchases": (1, 1000),
    "segment_spend_x": (0.5, 10),
    "segment_weak_pct": (1, 100),
    "scale_set_min_ads": (1, 50),
    "fresh_ad_days": (7, 180),
    "page_load_min_clicks": (10, 1000),
    "page_load_min_pct": (1, 100),
    "max_offer_pct": (0, 100),
    "extend_days": (1, 14),
    "copy_winner_purchases": (1, 1000),
    "copy_test_days": (1, 30),
    "copy_min_purchases": (1, 100),
    "audience_min_purchases": (1, 1000),
    "audience_daily_budget": (1, 10000),
    "audience_test_days": (1, 30),
    "audience_win_pct": (1, 200),
    "audience_test_purchases": (1, 100),
    "audience_max_running": (1, 10),
}
DEFAULT_LIMITS = (0.1, 100000.0)

# Where an ad loses people first. Placeholders until the owner sets them (docs/plans/ads-module.md).
WEAK_HOOK_PCT = 20.0
WEAK_CTR_PCT = 2.5
WEAK_ATC_PCT = 9.0
WEAK_PURCHASE_PCT = 8.0
MIN_IMPRESSIONS = 300

# Product line from a campaign name. First match wins, so "round" comes before the general
# "tablecloth".
PRODUCT_LINES: list[tuple[str, str, tuple[str, ...]]] = [
    ("quilt", "Quilt", ("quilt",)),
    ("skirt", "Tree skirt", ("tree skirt", "skirt")),
    ("round", "Round tablecloth", ("round", "oval")),
    ("stripe", "Stripe tablecloth", ("stripe", "striped", "scallop", "scalloped")),
    ("runner", "Table runner", ("runner",)),
    ("pillow", "Pillow cover", ("pillow", "cushion")),
    ("rectangle", "Rectangle tablecloth", ("rectangle", "tablecloth", "table cloth", " tc ")),
    ("all", "All products", ()),
]
LINE_LABEL = {k: label for k, label, _ in PRODUCT_LINES}


def rules_for(brand: str, saved: dict[str, Any]) -> dict[str, float]:
    """The brand's rules: the defaults, the brand's own defaults, then what the team changed."""
    out = {**DEFAULT_RULES, **BRAND_DEFAULTS.get(brand, {})}
    for k, v in saved.items():
        if k in out and isinstance(v, int | float):
            out[k] = float(v)
    return out


# Pairs of rules where the first must not be above the second, or the page gives two opposite
# answers at once (tester review, 18 Dec 2026), with the message the page shows.
ORDERED_RULES: tuple[tuple[str, str, str], ...] = (
    ("gate_red", "gate_green_3d", "'Red: MER below' cannot be above 'Green: 3-day MER at least'."),
    ("gate_red", "gate_green_7d", "'Red: MER below' cannot be above 'Green: 7-day MER at least'."),
    (
        "budget_down_7d",
        "budget_up_7d",
        "'Lower: 7-day ROAS below' cannot be above 'Raise: 7-day ROAS at least'.",
    ),
    (
        "budget_down_3d",
        "budget_up_3d",
        "'Lower: 3-day ROAS below' cannot be above 'Raise: 3-day ROAS at least'.",
    ),
    (
        "stop_roas",
        "scale_roas",
        "'Stop: ROAS below' cannot be above 'Scale or proven: ROAS at least'.",
    ),
)


def check_rule_changes(changes: dict[str, Any], current: dict[str, float]) -> dict[str, float]:
    """Validated changes, or ValueError with a message for the page. `fx_rate` is allowed besides
    the rules."""
    out: dict[str, float] = {}
    for k, v in changes.items():
        if k not in DEFAULT_RULES and k != "fx_rate":
            raise ValueError(f"Unknown setting: {k}.")
        lo, hi = RULE_LIMITS.get(k, DEFAULT_LIMITS)
        if isinstance(v, bool) or not isinstance(v, int | float) or not lo <= float(v) <= hi:
            raise ValueError(f"{k} must be a number between {lo:g} and {hi:g}.")
        out[k] = float(v)
    merged = {**current, **out}
    if merged["cbo_min_ads"] > merged["cbo_max_ads"]:
        raise ValueError("The smallest number of ads in a CBO cannot be above the largest.")
    if merged["extend_roas"] > merged["win_roas"]:
        raise ValueError("'More days: ROAS at least' cannot be above 'Win: ROAS at least'.")
    for low, high, words in ORDERED_RULES:
        if merged[low] > merged[high]:
            raise ValueError(words)
    if extended_spend(merged) >= merged["proven_spend"]:
        raise ValueError(
            f"The test spend plus {merged['extend_days']:g} more days "
            f"(${extended_spend(merged):,.0f}) must stay under the proven spend "
            f"(${merged['proven_spend']:g}): give fewer days or raise the proven spend."
        )
    return out


def extended_spend(r: dict[str, float]) -> float:
    """The test spend plus the extra days the media buyer's rule gives an ad between the lines."""
    return r["test_spend"] + r["test_spend"] * r["extend_days"] / FAIR_TEST_DAYS


# ------------------------------------------------------------------ small helpers
def div(a: float | None, b: float | None) -> float | None:
    """a / b, or None when b is missing or 0."""
    return a / b if a is not None and b else None


def ratio(a: float | None, b: float | None) -> float | None:
    """a / b rounded to 2 decimals, or None."""
    v = div(a, b)
    return round(v, 2) if v is not None else None


def pct(a: float | None, b: float | None) -> float | None:
    """a as a percent of b, 1 decimal, or None."""
    v = div(a, b)
    return round(v * 100, 1) if v is not None else None


def block(
    value: float | None, base: float | None, compared: float | None = None
) -> dict[str, float | None]:
    """A figure with its comparison: {value, baseline_value, compared_value, change_pct}.
    `compared` is the figure over the days the comparison covers: the range less a still-running
    today (owner, 18 Dec 2026); without it, the whole figure is compared."""
    now = value if compared is None else compared
    change = None if now is None or not base else round((now / base - 1) * 100, 1)
    return {
        "value": None if value is None else round(value, 2),
        "baseline_value": None if base is None else round(base, 2),
        "compared_value": None if now is None else round(now, 2),
        "change_pct": change,
    }


# ------------------------------------------------------------------ the media buyer's sheet
# Hook and hold rate as the media buyer's sheet defines them (owner, 10 Dec 2026: "the sheet's
# formulas"). Both are shares of the ad's impressions, so they can be read side by side. The older
# Ads pages' "hook" (3-second views of video impressions) is a different figure and stays there.
def hook_rate(watched_25: float | None, impressions: float | None) -> float | None:
    """Watched 25% of the video ÷ impressions, in percent; None without impressions."""
    return pct(watched_25 or 0, impressions)


def hold_rate(thruplays: float | None, impressions: float | None) -> float | None:
    """ThruPlays ÷ impressions, in percent. None without impressions, and None when ThruPlays were
    not read for these days (Flowmerce keeps them from 10 Dec 2026 on): never a guess."""
    return None if thruplays is None else pct(thruplays, impressions)


def has_video(fmt: str | None, watched_25: float | None) -> bool:
    """A video ad, or a carousel of videos (Meta files it as an image) that someone watched to 25%.
    Plays alone are not enough: Meta counts plays on some image ads, which then showed a 0% hook
    rate (seen on Ridhi and CPC statics, 10 Dec 2026)."""
    return fmt == "video" or bool(watched_25)


# The funnel of the Daily sheet. Link clicks, not outbound clicks: outbound clicks can be below the
# landing page views. The names are Ads Manager's (owner, 19 Dec 2026).
FUNNEL_STEPS: tuple[tuple[str, str], ...] = (
    ("impressions", "Impressions"),
    ("link_clicks", "Link clicks"),
    ("lpv", "Landing page views"),
    ("atc", "Adds to cart"),
    ("ic", "Checkouts initiated"),
    ("purchases", "Purchases"),
)


def funnel_drops(sums: dict[str, float], spend: float) -> list[dict[str, Any]]:
    """Each funnel step: the people who reached it, the share kept from the step before and the
    share lost, and what one person reaching it cost (spend ÷ people; owner, 10 Dec 2026: a fact,
    never an estimate of lost sales). A step nobody reached has no cost and no shares after it."""
    out: list[dict[str, Any]] = []
    before: float | None = None
    for key, label in FUNNEL_STEPS:
        people = float(sums.get(key) or 0)
        kept = pct(people, before) if before is not None else None
        out.append(
            {
                "key": key,
                "label": label,
                "people": people,
                "kept_pct": kept,
                "lost_pct": None if kept is None else round(100 - kept, 1),
                "cost_each": ratio(spend, people),
            }
        )
        before = people
    return out


def _whole_words(words: tuple[str, ...]) -> re.Pattern[str]:
    """Any of `words` (or its plural) as a whole word: letters and digits on either side, or a
    hyphen ("year-round"), make it part of another word. Underscores and bars separate words, as
    in "TC_ABO_Testing"."""
    alts = "|".join(re.escape(w.strip()) for w in words)
    return re.compile(rf"(?<![a-z0-9-])(?:{alts})(?:e?s)?(?![a-z0-9-])")


LINE_WORDS = {key: _whole_words(words) for key, _label, words in PRODUCT_LINES if words}
# The item decides first and the shape only for tablecloths, as for the store's products
# (audiences.item_line): "Stripe Runner" sells runners, "Round 2 - Runner" too.
ITEM_LINES = ("quilt", "skirt", "runner", "pillow")
SHAPE_LINES = ("round", "stripe")


def product_line(name: str) -> str:
    """The product line a campaign sells, from its name ('all' when none matches). Whole words only:
    "Ground", "Background" and "Year-round" were read as round tablecloths and paired winners with
    the wrong scaling campaign (tester review, 18 Dec 2026)."""
    n = name.lower()
    for key in (*ITEM_LINES, *SHAPE_LINES, "rectangle"):
        if LINE_WORDS[key].search(n):
            return key
    return "all"


def campaign_type(
    name: str, objective: str | None, daily_budget: float | None, lifetime: bool = False
) -> str:
    """cbo (one budget for the campaign, a day's or the whole run's), abo (a budget per ad set),
    catalog or retargeting. `lifetime`: the campaign has a lifetime budget, which also makes it a
    CBO; without it such a campaign's ads were judged as tests (tester review, 18 Dec 2026)."""
    n = name.lower()
    if "catalog" in n or (objective or "").upper() == "PRODUCT_CATALOG_SALES":
        return "catalog"
    if "retarget" in n or "remarket" in n:
        return "retargeting"
    if daily_budget is not None or lifetime or re.search(r"\bcbo\b", n):
        return "cbo"
    return "abo"


def has_lifetime_budget(campaign: Mapping[str, Any]) -> bool:
    """Whether a saved campaign has a lifetime budget (Meta sends 0 when it has none)."""
    value = campaign.get("lifetime_budget")
    return value is not None and float(value) > 0


def ad_code(name: str) -> str:
    """The short code at the start of an ad's name: 'CR291 | Real Product ...' -> 'CR291'."""
    head = name.split("|", 1)[0].strip()
    return head.split()[0] if head else name[:12]


# ------------------------------------------------------------------ verdicts
@dataclass(frozen=True)
class Totals:
    """An ad's figures for one window (money in US dollars)."""

    spend: float = 0.0
    purchases: float = 0.0
    value: float = 0.0
    impressions: int = 0
    vimp: int = 0
    clicks: int = 0
    lpv: int = 0
    atc: int = 0
    v3: int = 0
    ic: int = 0  # checkouts started (12 Dec 2026, for the Campaigns table's funnel columns)

    @property
    def roas(self) -> float:
        """Purchase value per dollar spent (0 without spend)."""
        return self.value / self.spend if self.spend else 0.0


def add_up(items: Iterable[Totals]) -> Totals:
    """Several ads' figures as one (a campaign or an ad set is the sum of its ads)."""
    rows = list(items)
    return Totals(**{f.name: sum(getattr(t, f.name) for t in rows) for f in fields(Totals)})


# The funnel figures only Meta reports; a Google row has them as None ("—" on the screen).
FUNNEL_FIGURES = (
    "lpv",
    "atc",
    "ic",
    "atc_rate",
    "ic_rate",
    "checkout_buy_rate",
    "cost_per_atc",
)


def row_figures(t: Totals) -> dict[str, float | None]:
    """What the team judges a campaign's or ad set's health by (team feedback, 12 Dec 2026):
    money, delivery and the steps from page view to purchase, each rate of the step before it.
    No click-to-page rate: Meta counts more page views than outbound clicks (108% on live Ridhi
    data, 12 Dec 2026)."""
    out: dict[str, float | None] = {
        "spend": round(t.spend, 2),
        "value": round(t.value, 2),
        "purchases": t.purchases,
        "roas": ratio(t.value, t.spend),
        "cpa": ratio(t.spend, t.purchases),
        "aov": ratio(t.value, t.purchases),
        "impressions": t.impressions,
        "cpm": ratio(t.spend * 1000, t.impressions),
        "clicks": t.clicks,
        "ctr": pct(t.clicks, t.impressions),
        "cpc": ratio(t.spend, t.clicks),
        "hook_rate": pct(t.v3, t.vimp),
    }
    return {
        **out,
        "lpv": t.lpv,
        "atc": t.atc,
        "ic": t.ic,
        "atc_rate": pct(t.atc, t.lpv),
        "ic_rate": pct(t.ic, t.atc),
        # Purchases of checkouts; an ad row's purchase_rate is purchases of add to cart.
        "checkout_buy_rate": pct(t.purchases, t.ic),
        "cost_per_atc": ratio(t.spend, t.atc),
    }


def figures_without_funnel(t: Totals) -> dict[str, float | None]:
    """A Google row's figures: Google gives no page views, add to cart or checkouts, so those show
    as "—", never as 0."""
    return {**row_figures(t), **dict.fromkeys(FUNNEL_FIGURES)}


def verdict(
    t3: Totals, t7: Totals, life: Totals, is_test: bool, r: dict[str, float]
) -> tuple[str, str]:
    """The rule set's answer for one ad, and the reason in words."""

    def money(v: float) -> str:
        return f"${round(v):,}"

    if life.spend < r["test_spend"]:
        return "testing", f"In test: {money(life.spend)} of {money(r['test_spend'])} spent."
    if life.purchases == 0:
        return (
            "stop",
            f"No purchase after {money(life.spend)} (test limit {money(r['test_spend'])}).",
        )
    if life.spend < r["proven_spend"]:
        n = int(life.purchases)
        return "continue", (
            f"{n} purchase{'' if n == 1 else 's'} at {money(life.spend)}: "
            f"continue to {money(r['proven_spend'])}."
        )
    if t7.spend >= r["test_spend"] and t7.roas < r["stop_roas"]:
        return (
            "stop",
            f"7-day ROAS {t7.roas:.2f} on {money(t7.spend)} (stop below {r['stop_roas']:g}).",
        )
    if life.roas < r["stop_roas"]:
        return (
            "stop",
            f"Lifetime ROAS {life.roas:.2f} on {money(life.spend)} "
            f"(stop below {r['stop_roas']:g}).",
        )
    if (
        t7.roas >= r["scale_roas"]
        and t7.purchases >= r["scale_min_purchases"]
        and t3.roas >= r["scale_3d_roas"]
    ):
        return (
            "scale",
            f"7-day ROAS {t7.roas:.2f} with {int(t7.purchases)} purchases, 3-day {t3.roas:.2f}.",
        )
    if is_test and life.roas >= r["scale_roas"] and life.purchases >= r["graduate_min_purchases"]:
        return "graduate", (
            f"Lifetime ROAS {life.roas:.2f} with {int(life.purchases)} purchases: ready for the "
            "scaling campaign."
        )
    if t7.roas < r["scale_roas"] and t7.spend > 0:
        if t7.roas < r["stop_roas"]:  # below the stop line, but on too little spend to stop on
            return "iterate", (
                f"7-day ROAS {t7.roas:.2f} on only {money(t7.spend)} (stop needs "
                f"{money(r['test_spend'])}); lifetime ROAS {life.roas:.2f}."
            )
        return (
            "iterate",
            f"7-day ROAS {t7.roas:.2f} is between {r['stop_roas']:g} and {r['scale_roas']:g}.",
        )
    return "hold", f"Lifetime ROAS {life.roas:.2f}; nothing to change."


def is_proven_winner(life: Totals, r: Mapping[str, float]) -> bool:
    """Proven spend reached at a lifetime ROAS at the scale line: one weak week does not stop it
    (owner, 18 Dec 2026)."""
    return life.spend >= r["proven_spend"] and life.roas >= r["scale_roas"]


def proven_winner_kept(
    answer: tuple[str, str], t7: Totals, t14: Totals, life: Totals, r: Mapping[str, float]
) -> tuple[str, str]:
    """A proven winner (proven spend reached, lifetime ROAS at the scale line) is stopped only after
    two weak weeks in a row, not one (owner, 18 Dec 2026). A weak week is the Stop rule's: at least
    the test spend at a ROAS under the stop line. `answer` is verdict()'s; the week before is the
    last 14 days less the last 7."""
    if answer[0] != "stop" or not is_proven_winner(life, r):
        return answer
    before = Totals(
        spend=t14.spend - t7.spend,
        purchases=t14.purchases - t7.purchases,
        value=t14.value - t7.value,
    )
    if before.spend >= r["test_spend"] and before.roas < r["stop_roas"]:
        return answer  # the second weak week in a row
    return "hold", (
        f"One weak week (7-day ROAS {t7.roas:.2f}) for a proven winner (lifetime ROAS "
        f"{life.roas:.2f}): keep it and look again next week; a second weak week stops it."
    )


def verdict_by_sheet(
    t3: Totals, t7: Totals, life: Totals, is_test: bool, r: dict[str, float]
) -> tuple[str, str]:
    """The media buyer's sheet's answer (owner, 9 Dec 2026): an ad is judged once it has had its
    test spend. Under the test spend and from the proven spend on, the Daily sheet's rules stand,
    because the sheet changes only the test itself. A 1.8-2.2 ad gets 2 more days of its test
    budget (test spend / 3 a day); still in between after that, it needs a new version."""
    if life.spend < r["test_spend"] or life.spend >= r["proven_spend"]:
        return verdict(t3, t7, life, is_test, r)
    after = f"after ${round(life.spend):,}"
    if life.roas >= r["win_roas"]:
        if is_test:
            return "graduate", (
                f"ROAS {life.roas:.2f} {after}: a win. Copy the same post into the scaling "
                "campaign."
            )
        return "continue", f"ROAS {life.roas:.2f} {after}: a win; keep it running."
    if life.roas < r["extend_roas"]:
        return "stop", f"ROAS {life.roas:.2f} {after} (off below {r['extend_roas']:g})."
    if life.spend < extended_spend(r):
        return "continue", (
            f"ROAS {life.roas:.2f} {after}: give it {r['extend_days']:g} more days "
            f"(about ${round(extended_spend(r) - r['test_spend']):,} more)."
        )
    return "iterate", (
        f"ROAS {life.roas:.2f} {after}, still between {r['extend_roas']:g} and "
        f"{r['win_roas']:g} after the extra days: make a new version."
    )


@dataclass(frozen=True)
class AdTestRule:
    """One of the two rules a test ad is judged by (ADS_SHEET_TEST_RULE picks), for a page that has
    to say it in words (Creative > To make's test plan, owner 29 Dec 2026)."""

    judge: Callable[[Totals, Totals, Totals, bool, dict[str, float]], tuple[str, str]]
    words: Callable[[dict[str, float]], list[str]]
    longest_spend: Callable[[dict[str, float]], float]  # by here it has always answered
    waits_once_sold: bool  # an ad that sold something gets no answer at the test spend


def _after_proven_words(r: dict[str, float]) -> str:
    """What both rules say once an ad has its proven spend, in words (verdict's lines)."""
    return (
        f"From ${r['proven_spend']:,.0f}: stop under ROAS {r['stop_roas']:g}; passed at "
        f"{r['scale_roas']:g} or more with {r['graduate_min_purchases']:g} or more purchases; in "
        "between, make a new version."
    )


def _daily_words(r: dict[str, float]) -> list[str]:
    return [
        f"At ${r['test_spend']:,.0f} with nothing sold: stop. Once it has sold something it runs "
        f"on to ${r['proven_spend']:,.0f}, with no answer before that.",
        _after_proven_words(r),
    ]


def _sheet_words(r: dict[str, float]) -> list[str]:
    days = "day" if r["extend_days"] == 1 else "days"
    return [
        f"At ${r['test_spend']:,.0f}: passed at ROAS {r['win_roas']:g} or more; turned off under "
        f"{r['extend_roas']:g}; in between it gets {r['extend_days']:g} more {days}, to about "
        f"${_sheet_longest(r):,.0f}.",
        "Still in between after that: make a new version.",
        _after_proven_words(r),
    ]


def _sheet_longest(r: dict[str, float]) -> float:
    return min(extended_spend(r), r["proven_spend"])


DAILY_TEST_RULE = AdTestRule(verdict, _daily_words, lambda r: r["proven_spend"], True)
SHEET_TEST_RULE = AdTestRule(verdict_by_sheet, _sheet_words, _sheet_longest, False)


def test_days(spend: float, r: Mapping[str, float]) -> int:
    """The days a fair test takes to spend this much: the test spend over FAIR_TEST_DAYS."""
    return math.ceil(round(spend / (r["test_spend"] / FAIR_TEST_DAYS), 6))


def next_answer_spend(rule: AdTestRule, life: Totals, r: dict[str, float]) -> float:
    """The spend at which the rule can next give a test ad an answer."""
    waits = rule.waits_once_sold and life.purchases > 0
    if life.spend < r["test_spend"] and not waits:
        return r["test_spend"]
    return rule.longest_spend(r)


def weakest(is_video: bool, t: Totals) -> dict[str, str]:
    """Where the ad loses people first: hook, click, landing page or checkout ('none', or 'early' if
    too new)."""
    if t.impressions < MIN_IMPRESSIONS:
        return {"key": "early", "label": "Too early"}
    if is_video and t.vimp and t.v3 / t.vimp * 100 < WEAK_HOOK_PCT:
        return {"key": "hook", "label": "Hook"}
    if t.clicks / t.impressions * 100 < WEAK_CTR_PCT:
        return {"key": "click", "label": "Call to action" if is_video else "Image"}
    if t.lpv >= 20 and t.atc / t.lpv * 100 < WEAK_ATC_PCT:
        return {"key": "landing", "label": "Landing page"}
    if t.atc >= 10 and t.purchases / t.atc * 100 < WEAK_PURCHASE_PCT:
        return {"key": "checkout", "label": "Checkout"}
    return {"key": "none", "label": "None"}


def proven(life: Totals, r: dict[str, float]) -> bool:
    """A proven test ad (Creatives' benchmark): spend, ROAS and purchases since the ad started."""
    return (
        life.spend >= r["proven_spend"]
        and life.roas >= r["scale_roas"]
        and life.purchases >= r["graduate_min_purchases"]
    )


def ready_for_cbo(life: Totals, r: Mapping[str, float]) -> bool:
    """ABO to CBO's rule (team feedback, 12 Dec 2026): purchases and ROAS since the ad started. The
    page asks it only of ads still running in testing (owner)."""
    return life.purchases >= r["move_cbo_purchases"] and life.roas > r["move_cbo_roas"]


# 72 hours, in days: a budget change or a newly added ad settles this long before the next call.
SETTLE_DAYS_72H = 3


def cbo_move(
    adds: Sequence[Mapping[str, Any]],
    delivering: Sequence[Mapping[str, Any]],
    daily_budget: float | None,
    r: Mapping[str, float],
) -> dict[str, Any]:
    """What to change in one scaling campaign to take its proven test ads (owner, 12 Dec 2026):
    when the winners would take it past its most delivering ads, its weakest by 7-day ROAS are
    paused first; the budget rises by at most one budget step. `adds` and `delivering` are ad rows
    (id, name, roas_7d, spend_7d, age_days); delivering means it spent in the last 3 days."""
    most = int(r["cbo_max_ads"])
    over = max(0, len(delivering) + len(adds) - most)
    # An ad added in the last 72 hours is never the one to pause: a winner just moved in
    # gets its 72 hours (owner, 18 Dec 2026).
    settled = [a for a in delivering if not is_new_ad(a)]
    # Lowest 7-day ROAS first; among equals (often no sale at all) the one that spent most.
    weakest = sorted(
        settled,
        key=lambda a: (a.get("roas_7d") or 0, -(a.get("spend_7d") or 0), str(a["name"])),
    )
    step = r["budget_step_pct"]
    return {
        "add": [dict(a) for a in adds],
        "pause": [dict(a) for a in weakest[: min(over, len(weakest))]],
        "delivering": len(delivering),
        "max_ads": most,
        "budget": None
        if not adds or daily_budget is None
        else {"now": daily_budget, "to": round(daily_budget * (1 + step / 100), 2), "pct": step},
    }


# ------------------------------------------------------------------ budgets and the scaling gate
def is_new_ad(ad: Mapping[str, Any]) -> bool:
    """Whether an ad started less than 72 hours ago (age_days, from its start to now, under 3;
    unknown: settled)."""
    days = ad.get("age_days")
    return days is not None and days < SETTLE_DAYS_72H


def changed_lately(changed_days_ago: float | None) -> bool:
    """Whether a campaign budget changed less than 72 hours ago: Meta is still re-learning, so no
    other budget change is suggested yet."""
    return changed_days_ago is not None and changed_days_ago < SETTLE_DAYS_72H


def budget_call(
    budget: float, roas7: float, roas3: float, changed_days_ago: float | None, r: dict[str, float]
) -> dict[str, Any]:
    """What the CBO budget rule says: raise, lower or hold, with the new budget."""
    step = r["budget_step_pct"]
    if changed_lately(changed_days_ago):
        return {
            "key": "hold",
            "label": "Hold",
            "why": "The budget changed in the last 72 hours.",
            "new_budget": None,
        }
    if roas7 >= r["budget_up_7d"] and roas3 >= r["budget_up_3d"]:
        return {
            "key": "increase",
            "label": f"Raise {step:g}%",
            "new_budget": round(budget * (1 + step / 100)),
            "why": f"7-day ROAS {roas7:.2f} and 3-day {roas3:.2f} are both above the raise line.",
        }
    if roas7 < r["budget_down_7d"] or roas3 < r["budget_down_3d"]:
        return {
            "key": "decrease",
            "label": f"Lower {step:g}%",
            "new_budget": round(budget * (1 - step / 100)),
            "why": f"7-day ROAS {roas7:.2f}, 3-day {roas3:.2f}: below the lower line.",
        }
    return {
        "key": "hold",
        "label": "Hold",
        "new_budget": None,
        "why": f"7-day ROAS {roas7:.2f} is between {r['budget_down_7d']:g} and "
        f"{r['budget_up_7d']:g}.",
    }


def gate(
    mer3: float | None,
    mer7: float | None,
    avg_spend: float,
    r: dict[str, float],
    complete: bool = True,
) -> dict[str, Any]:
    """Red, amber or green from the 3-day and 7-day MER without bulk orders, and the daily spend it
    suggests. "unknown" (no call) when either MER is missing or the ad spend of those days is not
    all saved yet: a missing figure is not a bad one, so it must never read as "cut back"."""
    if mer3 is None or mer7 is None or not complete:
        return {
            "state": "unknown",
            "mer_3d": None if mer3 is None else round(mer3, 2),
            "mer_7d": None if mer7 is None else round(mer7, 2),
            "avg_daily_spend_7d": round(avg_spend),
            "recommended_daily_spend": round(avg_spend / 10) * 10,
            "advice": "No spend call until the ad spend of the last 7 days is saved.",
        }
    m3, m7 = mer3, mer7
    if m3 >= r["gate_green_3d"] and m7 >= r["gate_green_7d"]:
        state, factor = "green", 1 + r["budget_step_pct"] / 100
        advice = f"Raise total spend by up to {r['budget_step_pct']:g}% over the next 72 hours."
    elif min(m3, m7) < r["gate_red"]:
        state, factor = "red", 1 - r["budget_step_pct"] * 0.75 / 100
        advice = "Cut total spend by 10 to 20% and fix from inside the campaigns."
    else:
        state, factor = "amber", 1.0
        advice = "Hold total spend and move budget to the better campaigns."
    return {
        "state": state,
        "mer_3d": None if mer3 is None else round(mer3, 2),
        "mer_7d": None if mer7 is None else round(mer7, 2),
        "avg_daily_spend_7d": round(avg_spend),
        "recommended_daily_spend": round(avg_spend * factor / 10) * 10,
        "advice": advice,
    }


def day_colour(mer: float | None, r: dict[str, float]) -> str | None:
    """A day's colour on the strip from its MER without bulk orders."""
    if mer is None:
        return None
    return "green" if mer >= r["gate_green_3d"] else "amber" if mer >= r["gate_red"] else "red"


# ------------------------------------------------- Meta against Google (owner, 17 Dec 2026)
# The Overview's comparison table carries up to three plain lines under "What it means", so a
# director reads which platform is doing better without comparing columns. Written by these rules
# from the table's own figures: no AI and no cost. Errors: nothing here fails; a platform without
# spend, or without a previous period, simply gives fewer lines (none when fewer than two
# platforms spent).

# A platform's ROAS falling, or its cost per purchase rising, by at least this % against the
# previous period earns a "Watch" line.
WATCH_CHANGE_PCT = 10.0
PLATFORM_NAME = {"meta": "Meta", "google": "Google"}


def platform_lines(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """Up to three lines comparing the platforms that spent: which returns more per $1, which
    brings most purchases, and the one move worth watching."""
    live = [r for r in rows if (r.get("spend") or 0) > 0]
    if len(live) < 2:
        return []
    lines = [_return_line(live), _purchases_line(live)]
    watch = _watch_line(live)
    return lines + ([watch] if watch else [])


def _change_pct(now: float | None, before: float | None) -> float | None:
    """The change from `before` to `now` in percent, 1 decimal (so exactly 10% is 10.0, not
    9.999...), or None when either is missing or 0."""
    return None if now is None or not before else round((now / before - 1) * 100, 1)


def _return_line(live: Sequence[Mapping[str, Any]]) -> str:
    ranked = sorted(live, key=lambda r: r.get("roas") or 0, reverse=True)
    best, other = ranked[0], ranked[1]
    if (best.get("roas") or 0) == (other.get("roas") or 0):
        return f"Both return the same per $1 ({best.get('roas') or 0:.2f})."
    share = best.get("share_of_spend")
    on = f" on {share:.0f}% of the spend" if share is not None else ""
    return (
        f"{PLATFORM_NAME[best['platform']]} returns more per $1 "
        f"({best['roas']:.2f} against {other.get('roas') or 0:.2f}){on}."
    )


def _purchases_line(live: Sequence[Mapping[str, Any]]) -> str:
    top = max(live, key=lambda r: r.get("purchases") or 0)
    total = sum(r.get("purchases") or 0 for r in live)
    name = PLATFORM_NAME[top["platform"]]
    if not total:
        return "No platform claims a purchase in these days."
    share = round((top.get("purchases") or 0) / total * 100)
    change = _change_pct(top.get("cpa"), top.get("prev_cpa"))
    if change is None or round(change) == 0:
        return f"{name} brings {share}% of purchases, at ${top.get('cpa') or 0:,.2f} each."
    moved = "fell" if change < 0 else "rose"
    return f"{name} brings {share}% of purchases; its cost per purchase {moved} {abs(change):.0f}%."


def _watch_line(live: Sequence[Mapping[str, Any]]) -> str | None:
    """The biggest bad move of WATCH_CHANGE_PCT or more: ROAS down or cost per purchase up."""
    moves: list[tuple[float, str]] = []
    for r in live:
        name = PLATFORM_NAME[r["platform"]]
        roas = _change_pct(r.get("roas"), r.get("prev_roas"))
        cpa = _change_pct(r.get("cpa"), r.get("prev_cpa"))
        if roas is not None and -roas >= WATCH_CHANGE_PCT:
            moves.append((-roas, f"Watch {name}: its ROAS fell {-roas:.0f}%."))
        if cpa is not None and cpa >= WATCH_CHANGE_PCT:
            moves.append((cpa, f"Watch {name}: its cost per purchase rose {cpa:.0f}%."))
    return max(moves, key=lambda m: m[0])[1] if moves else None


# ------------------------------------------------- old sale text and fair tests (9 Dec 2026)
# After the Black Friday sale, live ads still said "Black Friday", "Thanksgiving" and "Up to 75%
# off" when the store offered up to 70%, and nine new versions never got their $110 test. These two
# rules find both, so the team does not have to search Ads Manager by hand (owner, 9 Dec 2026).
# Errors: nothing here fails loudly; the checks only add cards to Ads > Today and write nothing. An
# ad with no saved words simply gets no "Old sale text" card; when no live ad has words at all,
# service.py logs why the group is empty.

# An event's words are out of date from the day after it until this many days before it comes round
# again: a Christmas ad from late September on is current, one from last year is not.
SEASON_LEAD_DAYS = 90
# A test ad is given this many days to reach the test spend before it is called starved.
STARVED_DAYS = 3
# The spend a starved ad is still owed is spread over this many days ("$110 over 3 days").
FAIR_TEST_DAYS = 3


def _thanksgiving(year: int) -> date:
    """The fourth Thursday of November."""
    first = date(year, 11, 1)
    return first + timedelta(days=(3 - first.weekday()) % 7 + 21)


def _black_friday(year: int) -> date:
    return _thanksgiving(year) + timedelta(days=1)


def _cyber_monday(year: int) -> date:
    return _thanksgiving(year) + timedelta(days=4)


def _boxing_day(year: int) -> date:
    """Christmas words are current up to 26 December."""
    return date(year, 12, 26)


# (name, words in the ad, the event's last day in a year)
SALE_EVENTS: list[tuple[str, re.Pattern[str], Callable[[int], date]]] = [
    ("Thanksgiving", re.compile(r"thanksgiving", re.I), _thanksgiving),
    ("Black Friday", re.compile(r"black\s*friday", re.I), _black_friday),
    ("Cyber Monday", re.compile(r"cyber\s*monday", re.I), _cyber_monday),
    ("Christmas", re.compile(r"christmas|\bx-?mas\b", re.I), _boxing_day),
]
# A discount the ad offers: "46% off", "save up to 75%", "upto 75% OFF". Never "100% cotton".
_DISCOUNT = re.compile(
    r"(?:save|up\s*to|upto)\s*(\d{1,3})\s*%|(\d{1,3})\s*%\s*(?:off\b|discount|savings?\b)", re.I
)


def discounts_in(text: str) -> list[int]:
    """The discounts, in percent, a text offers ("46% off", "save up to 75%"), in order."""
    return [int(a or b) for a, b in _DISCOUNT.findall(text)]


def is_event_over(last_day: date, today: date) -> bool:
    """Whether words about an event whose last day this year is `last_day` are out of date today."""
    return today > last_day or (last_day - today).days > SEASON_LEAD_DAYS


def stale_offer_reasons(text: str, today: date, max_offer_pct: float) -> list[str]:
    """Why an ad's words are out of date: past sale days it names, and discounts above the store's
    highest live one (max_offer_pct; 0 skips that). Empty when the words are fine."""
    reasons = []
    for name, words, last_day in SALE_EVENTS:
        if words.search(text) and is_event_over(last_day(today.year), today):
            reasons.append(f'Says "{name}", which is over.')
    claimed = discounts_in(text)
    if max_offer_pct > 0 and claimed and max(claimed) > max_offer_pct:
        reasons.append(
            f"Offers {max(claimed)}% off; the store's highest live discount is {max_offer_pct:g}%."
        )
    return reasons


def is_starved(
    status: str, days_live: int | None, lifetime_spend: float, test_spend: float
) -> bool:
    """Whether a live test ad has run STARVED_DAYS or more and still has not had its test spend."""
    return (
        status == "ACTIVE"
        and days_live is not None
        and days_live >= STARVED_DAYS
        and lifetime_spend < test_spend
    )

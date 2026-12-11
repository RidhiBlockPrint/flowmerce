"""The Ads rules, as pure functions: no database, no network. The same rules drive the sample data
in the preview copy (frontend/src/demo/modules/ads.js), so the screens behave the same on sample
and real numbers.

Units: money in US dollars, rates in percent (3.6 means 3.6%), ROAS and MER as plain ratios.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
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
    ("stripe", "Stripe tablecloth", ("stripe", "scallop")),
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


def block(value: float | None, base: float | None) -> dict[str, float | None]:
    """A figure with its comparison: {value, baseline_value, change_pct}."""
    change = None if value is None or not base else round((value / base - 1) * 100, 1)
    return {
        "value": None if value is None else round(value, 2),
        "baseline_value": None if base is None else round(base, 2),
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
# landing page views.
FUNNEL_STEPS: tuple[tuple[str, str], ...] = (
    ("impressions", "Impressions"),
    ("link_clicks", "Link clicks"),
    ("lpv", "Landing page views"),
    ("atc", "Add to cart"),
    ("ic", "Checkout started"),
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


def product_line(name: str) -> str:
    """The product line a campaign sells, from its name ('all' when none matches)."""
    n = f" {name.lower()} "
    for key, _label, words in PRODUCT_LINES:
        if any(w in n for w in words):
            return key
    return "all"


def campaign_type(name: str, objective: str | None, daily_budget: float | None) -> str:
    """cbo (one budget for the campaign), abo (a budget per ad set), catalog or retargeting."""
    n = name.lower()
    if "catalog" in n or (objective or "").upper() == "PRODUCT_CATALOG_SALES":
        return "catalog"
    if "retarget" in n or "remarket" in n:
        return "retargeting"
    if daily_budget is not None or re.search(r"\bcbo\b", n):
        return "cbo"
    return "abo"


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

    @property
    def roas(self) -> float:
        """Purchase value per dollar spent (0 without spend)."""
        return self.value / self.spend if self.spend else 0.0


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
    """The ABO to CBO gap's rule: spend, ROAS and purchases since the ad started."""
    return (
        life.spend >= r["proven_spend"]
        and life.roas >= r["scale_roas"]
        and life.purchases >= r["graduate_min_purchases"]
    )


# ------------------------------------------------------------------ budgets and the scaling gate
def budget_call(
    budget: float, roas7: float, roas3: float, changed_days_ago: float | None, r: dict[str, float]
) -> dict[str, Any]:
    """What the CBO budget rule says: raise, lower or hold, with the new budget."""
    step = r["budget_step_pct"]
    if changed_days_ago is not None and changed_days_ago < 3:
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
    claimed = [int(a or b) for a, b in _DISCOUNT.findall(text)]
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

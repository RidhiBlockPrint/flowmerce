"""Root-cause diagnosis for Meta ads (docs/plans/ads-root-cause.md, phase 1): which step of the
buying journey is broken, how much it costs, and what to do. Pure functions: no database, no
network. The service (phase 2) reads the windows and hands them in.

The method:

* ROAS splits into a chain of rates (the driver tree):
      ROAS = (1000 / CPM) x CTR x page load x add-to-cart rate x checkout rate x purchase rate x AOV
  where CTR = link clicks / impressions, page load = landing page views / link clicks, add-to-cart
  rate = carts / page views, checkout rate = checkouts started / carts, purchase rate = purchases /
  checkouts started. Link clicks, not outbound clicks: Meta's outbound clicks can be below the page
  views (the Daily sheet's funnel uses link clicks too).
* Each step is judged against a baseline: the entity's own earlier days when it has enough of them,
  else a peer (the product line or the account), else a fallback reference rate.
* A step is only called broken when it is clearly worse (MIN_DROP) **and** the difference is
  statistically real (a two-proportion z-test); worse but unproven is "watch".
* Money at stake = the revenue the window would have had with that one step at its baseline and
  everything else unchanged. Findings are ranked by it.

Units: money in US dollars, rates as fractions (0.034 = 3.4%) inside, percent in the texts.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, fields, replace
from datetime import date
from statistics import NormalDist
from typing import Any

# Meta keeps adding purchases to a day for up to 7 days after the click: the page's default window
# and the daily 7-day snapshot both end this many days before today.
SETTLE_DAYS = 3
# Days after a click in which Meta can still add a purchase to it. A finding resting on purchases,
# on days closer to today than this, is "early": it may ease as Meta fills in (owner, 18 Dec 2026:
# keep SETTLE_DAYS at 3, say which findings are early).
CLICK_WINDOW_DAYS = 7
# Steps whose findings rest on purchases or order value.
EARLY_STEPS = frozenset({"tracking", "checkout", "order_value"})
# Each ad, line and campaign gets one test per funnel step; "proven worse" must hold across all of
# them, not each alone: 5% one-sided, shared over the steps (Bonferroni; owner, 18 Dec 2026). With
# 6 steps that is z of about 2.39, where one test alone needed 1.645.
FALSE_ALARM = 0.05
STEPS_TESTED = 6  # len(STEPS) below; a test keeps the two equal

# ------------------------------------------------------------------ settings (phase 2: Rules tab)
SETTINGS: dict[str, float] = {
    "z": round(NormalDist().inv_cdf(1 - FALSE_ALARM / STEPS_TESTED), 3),  # "proven worse"
    "min_drop": 0.10,  # a rate must be at least 10% worse than its baseline to count
    "min_money": 100.0,  # a finding worth less than this in the window is "watch", not "act"
    "money_cap": 3.0,  # baseline / current never counted above 3x (a near-zero rate is not $1M)
    "cpm_rise": 0.15,  # CPM 15% above its baseline
    "aov_drop": 0.10,  # average order 10% below its baseline
    "clickbait_ctr": 1.3,  # CTR 30% above baseline ...
    "clickbait_atc": 0.7,  # ... while add-to-cart rate is 30% below it
    "fatigue_days": 14,  # an ad this old whose CTR falls vs its own past is tired, not weak
    "cbo_top_share": 0.70,  # one ad takes 70% of a CBO's spend ...
    "cbo_top_roas": 0.85,  # ... at under 85% of the ROAS of the rest
    "cbo_min_spend": 220.0,  # campaign spend before the CBO concentration rule looks
    "tracking_drop": 0.25,  # Meta's share of Shopify orders falls 25%+
    "value_band": 0.30,  # Meta value / Shopify sales moves 30%+ either way
    "sitewide_share": 2 / 3,  # share of ads whose cart rate fell together
    "freq_prospecting": 3.0,  # 7-day frequency above which a prospecting audience is saturated
    "freq_retargeting": 6.0,  # ... and a retargeting one
    "fatigue_freq": 2.5,  # an ad seen this often per person, whose CTR falls, is tired at any age
    "learning_share": 0.20,  # learning-limited ad sets with this share of ad set spend: act
    "learning_min_spend": 50.0,  # an ad set with less 7-day spend is not counted as a problem
}

# Smallest denominator before a rate is judged at all.
MIN_BASE: dict[str, float] = {
    "hook": 500,  # video impressions
    "ctr": 500,  # impressions
    "page_load": 100,  # link clicks
    "atc_rate": 100,  # landing page views
    "checkout_rate": 30,  # carts
    "purchase_rate": 20,  # checkouts started
    "cpm": 3000,  # impressions
    "aov": 20,  # purchases
    "hold": 300,  # 3-second video views (ThruPlays / 3-second views)
}

# Fallback "weak below" lines when there is no own or peer history (plan section 4). Being below
# one of these with a significant margin is a finding; the money is then counted up to the line
# only, so it is a cautious figure.
REFERENCE: dict[str, float] = {
    "hook": 0.20,
    "ctr": 0.010,
    "page_load": 0.70,
    "atc_rate": 0.06,
    "checkout_rate": 0.35,
    "purchase_rate": 0.40,
    "hold": 0.15,
}


# ------------------------------------------------------------------ the figures
@dataclass(frozen=True)
class Funnel:
    """Summed figures of one entity over one window (money in US dollars)."""

    spend: float = 0.0
    value: float = 0.0
    purchases: float = 0.0
    impressions: float = 0.0
    link_clicks: float = 0.0
    lpv: float = 0.0
    atc: float = 0.0
    ic: float = 0.0
    v3: float = 0.0
    vimp: float = 0.0  # impressions of video ads (the hook rate's base)

    @classmethod
    def of(cls, row: Mapping[str, Any] | None, video: bool = False) -> Funnel:
        """From a saved row or window sum (ads.daily / ad_windows keys). `video`: every impression
        is a video impression (an ad row); account rows pass vimp themselves."""
        r = row or {}

        def n(k: str) -> float:
            return float(r.get(k) or 0)

        imp = n("impressions")
        return cls(
            spend=n("spend"),
            value=n("value"),
            purchases=n("purchases"),
            impressions=imp,
            link_clicks=n("link_clicks"),
            lpv=n("lpv"),
            atc=n("atc"),
            ic=n("ic"),
            v3=n("v3"),
            vimp=imp if video else n("vimp"),
        )

    def __add__(self, o: Funnel) -> Funnel:
        return Funnel(**{f.name: getattr(self, f.name) + getattr(o, f.name) for f in fields(self)})

    def __sub__(self, o: Funnel) -> Funnel:
        """Never below zero (a lifetime figure refreshed later than a window)."""
        return Funnel(
            **{f.name: max(0.0, getattr(self, f.name) - getattr(o, f.name)) for f in fields(self)}
        )

    @property
    def roas(self) -> float | None:
        return self.value / self.spend if self.spend else None


def total(funnels: Iterable[Funnel]) -> Funnel:
    """The sum of several funnels."""
    out = Funnel()
    for f in funnels:
        out = out + f
    return out


@dataclass(frozen=True)
class Step:
    """One rate of the chain: numerator and denominator fields of Funnel."""

    key: str
    label: str
    num: str
    den: str


STEPS: tuple[Step, ...] = (
    Step("hook", "Hook rate", "v3", "vimp"),
    Step("ctr", "Click-through rate", "link_clicks", "impressions"),
    Step("page_load", "Click to page view", "lpv", "link_clicks"),
    Step("atc_rate", "Page to add to cart", "atc", "lpv"),
    Step("checkout_rate", "Cart to checkout", "ic", "atc"),
    Step("purchase_rate", "Checkout to purchase", "purchases", "ic"),
)
STEP = {s.key: s for s in STEPS}


def rate(f: Funnel, key: str) -> float | None:
    """A step's rate, or None without a denominator."""
    s = STEP[key]
    den = getattr(f, s.den)
    return getattr(f, s.num) / den if den else None


def cpm(f: Funnel) -> float | None:
    return f.spend / f.impressions * 1000 if f.impressions else None


def aov(f: Funnel) -> float | None:
    return f.value / f.purchases if f.purchases else None


# ------------------------------------------------------------------ statistics
def z_worse(k1: float, n1: float, k0: float, n0: float | None) -> float:
    """How many standard errors rate k1/n1 is below rate k0/n0 (positive = worse). n0 None: k0 is a
    fixed reference rate (a one-sample test)."""
    if n1 <= 0:
        return 0.0
    p1 = k1 / n1
    if n0 is None:
        p0 = k0
        se = math.sqrt(p0 * (1 - p0) / n1) if 0 < p0 < 1 else 0.0
    else:
        if n0 <= 0:
            return 0.0
        p0 = k0 / n0
        pool = (k1 + k0) / (n1 + n0)
        se = math.sqrt(pool * (1 - pool) * (1 / n1 + 1 / n0)) if 0 < pool < 1 else 0.0
    if se == 0:
        return 0.0 if p1 == p0 else math.copysign(math.inf, p0 - p1)
    return (p0 - p1) / se


@dataclass(frozen=True)
class Judged:
    """One step against its baseline."""

    key: str
    label: str
    value: float | None
    baseline: float | None
    source: str  # own, peer, reference or none
    state: str  # red (worse, proven), amber (worse, unproven), green, unknown (too little data)
    change_pct: float | None
    z: float = 0.0


def judge_step(
    key: str,
    cur: Funnel,
    own: Funnel | None,
    peer: Funnel | None,
    s: Mapping[str, float] = SETTINGS,
) -> Judged:
    """A rate step against the first baseline with enough data: own past, peer, then reference."""
    st = STEP[key]
    n1 = getattr(cur, st.den)
    k1 = getattr(cur, st.num)
    label = st.label
    if n1 < MIN_BASE[key]:
        return Judged(key, label, rate(cur, key), None, "none", "unknown", None)
    p1 = k1 / n1
    k0: float
    n0: float | None
    source = "reference"
    for name, base in (("own", own), ("peer", peer)):
        if base is not None and getattr(base, st.den) >= MIN_BASE[key]:
            k0, n0, source = getattr(base, st.num), getattr(base, st.den), name
            break
    else:
        k0, n0 = REFERENCE[key], None
    p0 = k0 if n0 is None else k0 / n0
    z = z_worse(k1, n1, k0, n0)
    change = round((p1 / p0 - 1) * 100, 1) if p0 else None
    worse = p0 > 0 and p1 <= p0 * (1 - s["min_drop"])
    if source == "reference":  # a reference is a "weak below" line, not a normal level
        worse = p1 < p0
    state = "red" if worse and z >= s["z"] else "amber" if worse else "green"
    return Judged(key, label, p1, p0, source, state, change, round(z, 2) if math.isfinite(z) else z)


def judge_cpm(cur: Funnel, base: Funnel | None, s: Mapping[str, float] = SETTINGS) -> Judged:
    """CPM against its baseline (no reference: what an auction costs depends on the market)."""
    c = cpm(cur)
    if base is None or cur.impressions < MIN_BASE["cpm"] or base.impressions < MIN_BASE["cpm"]:
        return Judged("cpm", "Cost per 1,000 impressions", c, None, "none", "unknown", None)
    b = cpm(base)
    if c is None or not b:
        return Judged("cpm", "Cost per 1,000 impressions", c, None, "none", "unknown", None)
    change = round((c / b - 1) * 100, 1) if b else None
    state = "red" if b and c >= b * (1 + s["cpm_rise"]) else "green"
    return Judged("cpm", "Cost per 1,000 impressions", c, b, "own", state, change)


def judge_aov(cur: Funnel, base: Funnel | None, s: Mapping[str, float] = SETTINGS) -> Judged:
    """Average order value (Meta's) against its baseline."""
    c = aov(cur)
    if base is None or cur.purchases < MIN_BASE["aov"] or base.purchases < MIN_BASE["aov"]:
        return Judged("aov", "Average order value", c, None, "none", "unknown", None)
    b = aov(base)
    if c is None or not b:
        return Judged("aov", "Average order value", c, None, "none", "unknown", None)
    change = round((c / b - 1) * 100, 1) if b else None
    state = "red" if c <= b * (1 - s["aov_drop"]) else "green"
    return Judged("aov", "Average order value", c, b, "own", state, change)


def health(
    cur: Funnel, own: Funnel | None, peer: Funnel | None = None, s: Mapping[str, float] = SETTINGS
) -> list[Judged]:
    """Every step of the journey for the health strip, in journey order."""
    rates = [judge_step(st.key, cur, own, peer, s) for st in STEPS]
    return [judge_cpm(cur, own, s), *rates, judge_aov(cur, own, s)]


# ------------------------------------------------------------------ the driver tree
MIN_SPLIT = 0.05  # ROAS must move 5% before its move is split into shares
DRIVERS: tuple[tuple[str, str], ...] = (
    ("cpm", "Auction cost (CPM)"),
    ("ctr", "Click-through rate"),
    ("page_load", "Click to page view"),
    ("atc_rate", "Page to add to cart"),
    ("checkout_rate", "Cart to checkout"),
    ("purchase_rate", "Checkout to purchase"),
    ("aov", "Average order value"),
)


def _factor(f: Funnel, key: str) -> float | None:
    """The driver's factor in ROAS = product of factors (CPM enters as impressions per $1,000)."""
    if key == "cpm":
        c = cpm(f)
        return 1000 / c if c else None
    if key == "aov":
        return aov(f)
    return rate(f, key)


def why_roas_moved(cur: Funnel, base: Funnel) -> dict[str, Any] | None:
    """What moved ROAS, driver by driver. Each driver's `effect_pct` is how much it alone changed
    ROAS (CPM up 50% cuts ROAS by a third). When ROAS itself moved at least MIN_SPLIT, `share_pct`
    is the driver's share of that move by a log decomposition (ln of its ratio / ln of ROAS's
    ratio, so the shares add up to 100%); on a smaller move shares would blow up, so they are None
    and the drivers simply cancel out. None when a factor is zero or missing on either side."""
    r1, r0 = cur.roas, base.roas
    if not r1 or not r0:
        return None
    total_log = math.log(r1 / r0)
    split = abs(total_log) >= math.log(1 + MIN_SPLIT)
    out = []
    for key, label in DRIVERS:
        a, b = _factor(cur, key), _factor(base, key)
        if not a or not b:
            return None
        lg = math.log(a / b)
        shown_cur, shown_base = (1000 / a, 1000 / b) if key == "cpm" else (a, b)
        out.append(
            {
                "key": key,
                "label": label,
                "value": round(shown_cur, 4),
                "baseline": round(shown_base, 4),
                "change_pct": round((shown_cur / shown_base - 1) * 100, 1),
                # What this driver alone did to ROAS, in percent.
                "effect_pct": round((a / b - 1) * 100, 1),
                # Its share of the ROAS move (None when ROAS hardly moved).
                "share_pct": round(lg / total_log * 100, 1) if split else None,
                "pushes": "up" if lg > 1e-9 else "down" if lg < -1e-9 else "none",
            }
        )
    return {
        "roas": round(r1, 2),
        "baseline_roas": round(r0, 2),
        "change_pct": round((r1 / r0 - 1) * 100, 1),
        "split": split,
        "drivers": sorted(out, key=lambda d: -abs(math.log(1 + d["effect_pct"] / 100))),
    }


# ------------------------------------------------------------------ findings
RANK_WORDS = {
    "ABOVE_AVERAGE": "above average",
    "AVERAGE": "average",
    "BELOW_AVERAGE_35": "below average (bottom 35%)",
    "BELOW_AVERAGE_20": "below average (bottom 20%)",
    "BELOW_AVERAGE_10": "below average (bottom 10%)",
}


@dataclass(frozen=True)
class Delivery:
    """An entity's 7-day snapshot from Meta (new-database-sql/ads_snapshot.sql): reach and
    frequency for the 7 days as a whole, ThruPlays, Meta's rankings (ads) and the learning status
    (ad sets). Spend in US dollars."""

    impressions: float = 0.0
    reach: float = 0.0
    frequency: float | None = None
    spend: float = 0.0
    link_clicks: float = 0.0
    video_3s: float = 0.0
    thruplays: float = 0.0
    quality: str | None = None
    engagement: str | None = None
    conversion: str | None = None
    learning: str | None = None

    @classmethod
    def of(cls, row: Mapping[str, Any] | None, rate: float = 1.0) -> Delivery | None:
        """From an ads_snapshot row (`rate`: account currency units per US dollar)."""
        if not row:
            return None

        def n(k: str) -> float:
            return float(row.get(k) or 0)

        freq = row.get("frequency")
        return cls(
            impressions=n("impressions"),
            reach=n("reach"),
            frequency=float(freq) if freq not in (None, "") else None,
            spend=n("spend") / (rate or 1.0),
            link_clicks=n("link_clicks"),
            video_3s=n("video_3s"),
            thruplays=n("thruplays"),
            quality=row.get("quality_ranking"),
            engagement=row.get("engagement_ranking"),
            conversion=row.get("conversion_ranking"),
            learning=row.get("learning_status"),
        )

    @property
    def cpm(self) -> float | None:
        return self.spend / self.impressions * 1000 if self.impressions else None

    @property
    def ctr(self) -> float | None:
        return self.link_clicks / self.impressions if self.impressions else None


@dataclass(frozen=True)
class Entity:
    """One thing to diagnose: the account, a product line, a campaign, an ad set or an ad.

    `own` is its own earlier days (the baseline window); `peer` is what it is compared with when
    its own past is too thin (an ad's product line or the account)."""

    id: str
    name: str
    level: str  # account, line, campaign, ad_set, ad
    cur: Funnel
    own: Funnel | None = None
    peer: Funnel | None = None
    is_video: bool = False
    days_live: int | None = None
    product_line: str | None = None
    campaign_type: str | None = None
    # The clicks are Meta's outbound clicks, not link clicks (the saved per-ad windows have only
    # those). Outbound clicks can be below the page views, so click-to-page-view is not judged.
    outbound: bool = False
    # The 7 days ending on the window's last day, and the 7 days before them (phase 3).
    delivery: Delivery | None = None
    delivery_base: Delivery | None = None


@dataclass(frozen=True)
class Finding:
    code: str  # the plan's rule, e.g. E1
    step: str  # tracking, auction, ad, page_load, page, checkout, order_value, audience, profit
    title: str
    cause: str
    actions: tuple[str, ...]
    owner: str
    entity_id: str
    entity_name: str
    level: str
    severity: str  # act or watch
    money_at_stake: float | None
    evidence: tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "step": self.step,
            "title": self.title,
            "cause": self.cause,
            "actions": list(self.actions),
            "owner": self.owner,
            "entity": {"id": self.entity_id, "name": self.entity_name, "level": self.level},
            "severity": self.severity,
            "money_at_stake": self.money_at_stake,
            "evidence": list(self.evidence),
        }


@dataclass(frozen=True)
class Rule:
    code: str
    step: str
    title: str
    cause: str
    actions: tuple[str, ...]
    owner: str


RULES: dict[str, Rule] = {
    r.code: r
    for r in (
        Rule(
            "A1",
            "tracking",
            "Meta is seeing fewer of the sales",
            "Meta's purchases fell much more than the store's orders: the pixel or Conversions "
            "API is losing events (broken event, lower match quality, consent or iOS loss).",
            (
                "Check Events Manager: purchase events, Conversions API status and deduplication.",
                "Compare Event Match Quality with last week.",
                "Do not cut budgets on Meta ROAS until tracking is confirmed; judge on MER.",
            ),
            "Tech",
        ),
        Rule(
            "A2",
            "tracking",
            "Meta's sales value moved away from the store's",
            "Meta's claimed purchase value against Shopify sales left its normal band: over- or "
            "under-attribution (view-through, discount codes, returning customers).",
            (
                "Judge spend on MER (store sales / ad spend) rather than Meta ROAS for now.",
                "Look at the 1-day-view share of purchases in Ads Manager.",
            ),
            "Media buyer",
        ),
        Rule(
            "A3",
            "tracking",
            "Funnel events do not add up",
            "More page views than link clicks, carts without page views or more purchases than "
            "checkouts: an event fires twice or on the wrong page.",
            (
                "Check the pixel / Conversions API events with Meta's Test Events tool.",
                "Until fixed, the page and checkout steps of this entity are not judged.",
            ),
            "Tech",
        ),
        Rule(
            "B1",
            "auction",
            "Paying more to be seen",
            "Cost per 1,000 impressions rose while the ad and the site did not change much: "
            "auction pressure (season, competitors) or an audience that is too narrow.",
            (
                "Broaden targeting (Advantage+ audience) so Meta can find cheaper impressions.",
                "Move budget to the campaigns and placements with the lowest CPM for their ROAS.",
                "If MER still holds, accept it for the season; otherwise lower spend 10 to 20%.",
            ),
            "Media buyer",
        ),
        Rule(
            "B2",
            "auction",
            "The same people see the ads too often",
            "Frequency is high: the audience has seen the ads many times this week, so it is "
            "saturated. Costs rise and clicks fall because Meta runs out of new people to show.",
            (
                "Broaden the audience (Advantage+ audience, wider ages, more countries) or add "
                "lookalikes.",
                "Launch new creative angles, not only new versions of the same ad.",
                "Exclude people who bought in the last 30 days from prospecting; cap retargeting "
                "budget.",
            ),
            "Media buyer",
        ),
        Rule(
            "B3",
            "auction",
            "Ad sets stuck in learning",
            "Meta marks these ad sets learning limited: they do not reach the ~50 purchases a "
            "week Meta needs to optimise, so delivery stays unstable and expensive.",
            (
                "Consolidate: fewer, bigger ad sets (or move the ads into one CBO campaign).",
                "Give the best ad sets enough budget for ~50 purchases a week (CPA x 50 / 7 a "
                "day).",
                "Avoid big edits (budget jumps over 20%, new audiences) that restart learning.",
                "If purchases are too few, optimise for add to cart until volume builds.",
            ),
            "Media buyer",
        ),
        Rule(
            "B4",
            "auction",
            "One ad eats the CBO budget without selling",
            "Meta gives most of the campaign budget to one ad (usually the cheapest clicks) "
            "while it returns less than the other ads.",
            (
                "Move the ad out of the CBO or test it alone in an ABO ad set.",
                "Keep 4 to 8 ads in the CBO so budget can spread.",
            ),
            "Media buyer",
        ),
        Rule(
            "C1",
            "ad",
            "The first 3 seconds do not stop people",
            "Few people watch past 3 seconds: the opening frame does not grab attention.",
            (
                "New opening: product in motion, a pattern break or a bold text hook in frame 1.",
                "Keep the rest of the video; test 2 to 3 new hooks on it.",
            ),
            "Creative",
        ),
        Rule(
            "C2",
            "ad",
            "Viewers drop off before the message",
            "People stop for the first 3 seconds but few reach a ThruPlay (15 seconds or the end): "
            "the middle of the video drags or the product shows too late.",
            (
                "Cut to the product and the price within 5 seconds; shorten the edit.",
                "Add captions and a reason to keep watching (before / after, a reveal).",
            ),
            "Creative",
        ),
        Rule(
            "C3",
            "ad",
            "People see the ad but do not click",
            "Click-through rate is low: weak offer, weak call to action or no reason to click now.",
            (
                "Make the offer and the price clear; add a call to action and an end card.",
                "Test a different angle (problem, gifting, room makeover) on the same product.",
            ),
            "Creative",
        ),
        Rule(
            "C4",
            "ad",
            "The ad is tiring",
            "Click-through rate fell against the ad's own past: the audience has seen it "
            "too often.",
            (
                "Refresh: same concept with a new first frame, format or copy.",
                "Retire the ad after two refreshes that do not bring the rate back.",
            ),
            "Creative",
        ),
        Rule(
            "C5",
            "ad",
            "The ad promises something the page does not deliver",
            "Many clicks but very few add to cart: the ad attracts the wrong people or shows a "
            "different product, price or look than the page.",
            (
                "Send the ad to the exact product it shows, with the same price and visuals.",
                "Remove clickbait claims; qualify the click (show the price in the ad).",
            ),
            "Creative",
        ),
        Rule(
            "D1",
            "page_load",
            "Clicks do not arrive on the page",
            "Many clicks never become page views: slow mobile page, redirects, a broken link or "
            "heavy app scripts.",
            (
                "Open the ad's link on a phone: check it lands directly and loads in under 3 s.",
                "Remove redirects and unused apps; compress the hero images.",
            ),
            "Website",
        ),
        Rule(
            "E1",
            "page",
            "Landing page does not persuade",
            "Visitors arrive (click-through is fine) but few add to cart: a landing or product "
            "page problem (photos, price, sizes, reviews, speed, variant choice).",
            (
                "Show reviews and the delivery date next to the add-to-cart button.",
                "Make sizes and variants obvious; add a sticky add-to-cart button on mobile.",
                "Check the page matches the ad (same product, same price).",
            ),
            "Website",
        ),
        Rule(
            "E2",
            "page",
            "This product line adds to cart less than the rest",
            "One product line converts page views to carts far below the account: price, "
            "product fit or missing stock of the best variants.",
            (
                "Check stock of the advertised sizes and colours; pause ads for sold-out items.",
                "Compare the price with competitors; test a bundle or offer.",
            ),
            "Ops / merchandising",
        ),
        Rule(
            "E3",
            "page",
            "Add-to-cart fell across the whole site",
            "The add-to-cart rate dropped for most ads at once, so the cause is on the site, not "
            "in the ads (theme or app change, price change, shipping banner, a bug).",
            (
                "List every site change of the last few days (theme, apps, prices, banners).",
                "Test add to cart on mobile and desktop; roll back the change if it broke.",
            ),
            "Website",
        ),
        Rule(
            "F1",
            "checkout",
            "Carts are not turning into checkouts",
            "People add to cart but do not start checkout: shipping cost or delivery time shown "
            "in the cart, a minimum order, or no express payment.",
            (
                "Show shipping cost early; set a free-shipping threshold just above the average "
                "order.",
                "Offer Shop Pay / Apple Pay / Google Pay buttons in the cart.",
            ),
            "Website",
        ),
        Rule(
            "F2",
            "checkout",
            "Checkouts are not completing",
            "Checkouts start but do not finish: payment failures, surprise taxes or duties, or "
            "trust.",
            (
                "Check payment failures and declined cards in Shopify.",
                "Show duties and taxes up front for international buyers.",
                "Check discount-code behaviour at checkout.",
            ),
            "Website",
        ),
        Rule(
            "F3",
            "order_value",
            "Orders are smaller than usual",
            "Conversion holds but the average order fell, so each sale returns less of the spend.",
            (
                "Add bundles and 'complete the table' upsells on the product page and in the cart.",
                "Set the free-shipping threshold just above the usual average order.",
            ),
            "Ops / merchandising",
        ),
    )
}

# What each rate step is called when it fails, by baseline source.
STEP_RULE = {
    "hook": "C1",
    "ctr": "C3",
    "page_load": "D1",
    "atc_rate": "E1",
    "checkout_rate": "F1",
    "purchase_rate": "F2",
}
DOWNSTREAM = ("page_load", "atc_rate", "checkout_rate", "purchase_rate")


def _pct(v: float | None, digits: int = 1) -> str:
    return "n/a" if v is None else f"{v * 100:.{digits}f}%"


def _money(v: float) -> str:
    return f"${v:,.0f}"


def _source_words(e: Entity, source: str) -> str:
    return {
        "own": "its own earlier days",
        "peer": "the account" if e.level == "line" else "its product line / the account",
        "reference": "the reference line",
    }.get(source, "")


def _make(
    code: str,
    e: Entity,
    money: float | None,
    evidence: list[str],
    s: Mapping[str, float],
    proven: bool = True,
    act_unpriced: bool = False,
) -> Finding:
    """A finding; "act" when proven and worth at least min_money, or proven and `act_unpriced` (a
    cause that cannot be priced on its own, such as saturation)."""
    r = RULES[code]
    priced = money is not None and money >= s["min_money"]
    act = proven and (priced or (money is None and act_unpriced))
    return Finding(
        code=code,
        step=r.step,
        title=r.title,
        cause=r.cause,
        actions=r.actions,
        owner=r.owner,
        entity_id=e.id,
        entity_name=e.name,
        level=e.level,
        severity="act" if act else "watch",
        money_at_stake=None if money is None else round(money, 2),
        evidence=tuple(evidence),
    )


def _step_money(cur: Funnel, j: Judged, s: Mapping[str, float]) -> float | None:
    """Revenue lost to one rate step: value x (baseline / current - 1), capped. Hook acts through
    the click rate, so it carries no money of its own."""
    if j.key == "hook" or j.value is None or j.baseline is None:
        return None
    if j.value <= 0:
        factor = s["money_cap"]
    else:
        factor = min(j.baseline / j.value, s["money_cap"])
    if cur.value <= 0:  # no sales to scale: count the lost purchases at nothing (unknown)
        return None
    return max(0.0, cur.value * (factor - 1))


def tracking_odd(f: Funnel, outbound: bool = False) -> list[str]:
    """Evidence that the funnel's events do not add up (rule A3); empty when they do. `outbound`:
    the clicks are outbound clicks, which may be below the page views."""
    out = []
    if not outbound and f.link_clicks >= 100 and f.lpv > f.link_clicks * 1.05:
        out.append(f"{f.lpv:,.0f} page views from {f.link_clicks:,.0f} link clicks.")
    if f.atc >= 10 and f.lpv == 0:
        out.append(f"{f.atc:,.0f} adds to cart with no page views.")
    if f.ic >= 10 and f.purchases > f.ic * 1.1:
        out.append(f"{f.purchases:,.0f} purchases from {f.ic:,.0f} checkouts started.")
    return out


def diagnose(
    e: Entity, target_roas: float | None = None, s: Mapping[str, float] = SETTINGS
) -> list[Finding]:
    """Every finding for one entity (unsorted). `target_roas`: the brand's target; the auction and
    order value rules only call "act" below it."""
    out: list[Finding] = []
    cur = e.cur
    odd = tracking_odd(cur, e.outbound)
    if odd:
        out.append(_make("A3", e, None, odd, s, proven=False))
    below_target = target_roas is None or (cur.roas or 0) < target_roas

    # Rate steps.
    judged = {st.key: judge_step(st.key, cur, e.own, e.peer, s) for st in STEPS}
    if not e.is_video:
        judged.pop("hook")
    if e.outbound:
        judged.pop("page_load")
    ctr, atc = judged["ctr"], judged["atc_rate"]

    # C5 first: a click-bait ad explains its own low cart rate.
    clickbait = (
        ctr.baseline
        and atc.baseline
        and ctr.value is not None
        and atc.value is not None
        and ctr.source != "reference"
        and atc.source != "reference"
        and ctr.value >= ctr.baseline * s["clickbait_ctr"]
        and atc.state == "red"
        and atc.value <= atc.baseline * s["clickbait_atc"]
    )
    if clickbait:
        out.append(
            _make(
                "C5",
                e,
                _step_money(cur, atc, s),
                [
                    f"Click-through {_pct(ctr.value, 2)} vs {_pct(ctr.baseline, 2)} "
                    f"({_source_words(e, ctr.source)}).",
                    f"Add to cart {_pct(atc.value)} of page views vs {_pct(atc.baseline)}.",
                ],
                s,
            )
        )

    for key, j in judged.items():
        if j.state not in ("red", "amber"):
            continue
        if odd and key in DOWNSTREAM:
            continue
        if clickbait and key == "atc_rate":
            continue
        code = STEP_RULE[key]
        if key in ("hook", "ctr") and j.source == "own":
            code = "C4" if (e.days_live or 0) >= s["fatigue_days"] or _seen_often(e, s) else code
        if key == "atc_rate" and e.level == "line":
            code = "E2"
        money = _step_money(cur, j, s)
        out.append(
            _make(
                code,
                e,
                money,
                [
                    f"{j.label} {_pct(j.value, 2 if key == 'ctr' else 1)} vs "
                    f"{_pct(j.baseline, 2 if key == 'ctr' else 1)} "
                    f"({_source_words(e, j.source)}), {j.change_pct:+.0f}%."
                    if j.change_pct is not None
                    else f"{j.label} {_pct(j.value)}.",
                    *(
                        [f"Worth about {_money(money)} in this window at the baseline rate."]
                        if money
                        else []
                    ),
                ],
                s,
                proven=j.state == "red",
            )
        )

    # Auction cost.
    c = judge_cpm(cur, e.own, s)
    if c.state == "red" and c.value and c.baseline:
        money = cur.value * min(c.value / c.baseline - 1, s["money_cap"] - 1)
        out.append(
            _make(
                "B1",
                e,
                money,
                [
                    f"CPM {_money(c.value)} vs {_money(c.baseline)} on its own earlier days, "
                    f"{c.change_pct:+.0f}%.",
                    f"ROAS {cur.roas or 0:.2f}"
                    + (f" (target {target_roas:g})." if target_roas else "."),
                ],
                s,
                proven=below_target,
            )
        )

    # Order value: only a cause when the conversion steps are not the problem.
    a = judge_aov(cur, e.own, s)
    conv_fine = all(judged[k].state not in ("red",) for k in DOWNSTREAM if k in judged)
    if a.state == "red" and a.value and a.baseline and conv_fine:
        money = cur.purchases * (a.baseline - a.value)
        out.append(
            _make(
                "F3",
                e,
                money,
                [
                    f"Average order {_money(a.value)} vs {_money(a.baseline)}, "
                    f"{a.change_pct:+.0f}%, on {cur.purchases:,.0f} purchases.",
                ],
                s,
                proven=below_target,
            )
        )
    sat = saturation(e, s)
    if sat:
        out.append(sat)
    hold = hold_rate(e, s)
    if hold:
        out.append(hold)
    return [_with_delivery(f, e) for f in out]


def _seen_often(e: Entity, s: Mapping[str, float]) -> bool:
    """An ad seen at least fatigue_freq times per person this week, more than the week before."""
    d, b = e.delivery, e.delivery_base
    return bool(
        d
        and d.frequency
        and d.frequency >= s["fatigue_freq"]
        and (b is None or b.frequency is None or d.frequency > b.frequency)
    )


# Which of Meta's rankings speaks to which finding (ads only).
RANKING_FOR = {
    "C1": ("quality", "Quality"),
    "C2": ("quality", "Quality"),
    "C3": ("engagement", "Engagement rate"),
    "C4": ("engagement", "Engagement rate"),
    "C5": ("conversion", "Conversion rate"),
    "E1": ("conversion", "Conversion rate"),
    "F1": ("conversion", "Conversion rate"),
    "F2": ("conversion", "Conversion rate"),
}


def _with_delivery(f: Finding, e: Entity) -> Finding:
    """Adds what the 7-day snapshot says about an ad's finding: a high frequency on fatigue, and
    the matching Meta ranking when Meta ranks the ad below average."""
    d = e.delivery
    if d is None or e.level != "ad":
        return f
    extra: list[str] = []
    if f.code == "C4" and d.frequency and d.frequency >= SETTINGS["fatigue_freq"]:
        before = e.delivery_base.frequency if e.delivery_base else None
        extra.append(
            f"Seen {d.frequency:.1f} times per person in 7 days"
            + (f", {before:.1f} the week before." if before else ".")
        )
    pick = RANKING_FOR.get(f.code)
    if pick:
        value = getattr(d, pick[0])
        if value in RANK_WORDS and str(value).startswith("BELOW"):
            extra.append(
                f"Meta ranks its {pick[1].lower()} {RANK_WORDS[value]} against ads "
                "competing for the same people."
            )
    return replace(f, evidence=f.evidence + tuple(extra)) if extra else f


def saturation(e: Entity, s: Mapping[str, float] = SETTINGS) -> Finding | None:
    """Rule B2: the account or an ad set reaches the same people too often this week. "Act" when
    costs or clicks show it too (CPM up or CTR down against the week before)."""
    d = e.delivery
    if e.level not in ("account", "ad_set") or d is None or not d.frequency:
        return None
    retarget = e.campaign_type == "retargeting"
    limit = s["freq_retargeting"] if retarget else s["freq_prospecting"]
    if d.frequency <= limit:
        return None
    b = e.delivery_base
    evidence = [
        f"Frequency {d.frequency:.1f} in 7 days: each person reached saw the ads "
        f"{d.frequency:.1f} times (limit {limit:g} for "
        f"{'retargeting' if retarget else 'prospecting'})."
    ]
    if b and b.frequency:
        evidence.append(f"The week before: {b.frequency:.1f}.")
    hurting = False
    if b and d.cpm and b.cpm and d.cpm >= b.cpm * (1 + s["cpm_rise"]):
        hurting = True
        evidence.append(f"CPM {_money(d.cpm)} vs {_money(b.cpm)} the week before.")
    if b and d.ctr is not None and b.ctr and d.ctr <= b.ctr * (1 - s["min_drop"]):
        hurting = True
        evidence.append(f"Click-through {_pct(d.ctr, 2)} vs {_pct(b.ctr, 2)} the week before.")
    return _make("B2", e, None, evidence, s, proven=hurting, act_unpriced=True)


def hold_rate(e: Entity, s: Mapping[str, float] = SETTINGS) -> Finding | None:
    """Rule C2: a video's ThruPlays per 3-second view, against its own week before (else the
    reference line). Acts through the click rate, so it is "watch" with no money."""
    d = e.delivery
    if not e.is_video or d is None or d.video_3s < MIN_BASE["hold"]:
        return None
    b = e.delivery_base
    p1 = d.thruplays / d.video_3s
    if b and b.video_3s >= MIN_BASE["hold"]:
        p0, z, where = (
            b.thruplays / b.video_3s,
            z_worse(d.thruplays, d.video_3s, b.thruplays, b.video_3s),
            "the week before",
        )
        worse = p0 > 0 and p1 <= p0 * (1 - s["min_drop"])
    else:
        p0 = REFERENCE["hold"]
        z, where = z_worse(d.thruplays, d.video_3s, p0, None), "the reference line"
        worse = p1 < p0
    if not worse or z < s["z"]:
        return None
    return _make(
        "C2",
        e,
        None,
        [
            f"Hold rate (ThruPlays / 3-second views) {_pct(p1)} vs {_pct(p0)} ({where}), on "
            f"{d.video_3s:,.0f} views."
        ],
        s,
        proven=False,
    )


def learning_limited(
    account: Entity, ad_sets: list[tuple[str, Delivery]], s: Mapping[str, float] = SETTINGS
) -> Finding | None:
    """Rule B3, one finding for the account: how many active ad sets Meta marks learning limited
    and how much of the ad set spend they take. `ad_sets`: (name, snapshot) of active ad sets."""
    known = [(n, d) for n, d in ad_sets if d.learning]
    stuck = [
        (n, d) for n, d in known if d.learning == "FAIL" and d.spend >= s["learning_min_spend"]
    ]
    if not stuck:
        return None
    total_spend = sum(d.spend for _, d in known) or 1.0
    stuck_spend = sum(d.spend for _, d in stuck)
    share = stuck_spend / total_spend
    top = sorted(stuck, key=lambda x: -x[1].spend)[:3]
    evidence = [
        f"{sum(1 for _, d in known if d.learning == 'FAIL')} of {len(known)} active ad sets are "
        f"learning limited; the {len(stuck)} with ${s['learning_min_spend']:,.0f}+ spend took "
        f"{_money(stuck_spend)} in 7 days ({share * 100:.0f}% of ad set spend).",
        "Largest: " + "; ".join(f"{n} ({_money(d.spend)})" for n, d in top) + ".",
    ]
    return _make(
        "B3", account, None, evidence, s, proven=share >= s["learning_share"], act_unpriced=True
    )


def cbo_concentration(
    campaign: Entity, ads: list[Entity], s: Mapping[str, float] = SETTINGS
) -> Finding | None:
    """Rule B4: in a CBO, one ad takes most of the spend while returning less than the others."""
    if campaign.campaign_type != "cbo" or len(ads) < 2:
        return None
    spend = sum(a.cur.spend for a in ads)
    if spend < s["cbo_min_spend"]:
        return None
    top = max(ads, key=lambda a: a.cur.spend)
    rest = total(a.cur for a in ads if a is not top)
    share = top.cur.spend / spend
    if share < s["cbo_top_share"] or rest.purchases < 3 or not rest.roas:
        return None
    top_roas = top.cur.roas or 0.0
    if top_roas >= rest.roas * s["cbo_top_roas"]:
        return None
    # Money: the top ad's spend earning the rest's ROAS instead of its own.
    money = top.cur.spend * (rest.roas - top_roas)
    e = replace(campaign, name=f"{campaign.name} / {top.name}")
    return _make(
        "B4",
        e,
        money,
        [
            f"{top.name} takes {share * 100:.0f}% of {_money(spend)} spend.",
            f"Its ROAS {top_roas:.2f} vs {rest.roas:.2f} for the other ads.",
        ],
        s,
    )


def sitewide_drop(
    recent: list[Funnel], before: list[Funnel], s: Mapping[str, float] = SETTINGS
) -> Finding | None:
    """Rule E3: the add-to-cart rate fell for most ads at once. `recent[i]` and `before[i]` are the
    same ad's last days and its days before that."""
    pairs = [(r, b) for r, b in zip(recent, before, strict=True) if r.lpv >= 30 and b.lpv >= 30]
    if len(pairs) < 3:
        return None
    fell = sum(1 for r, b in pairs if (rate(r, "atc_rate") or 0) < (rate(b, "atc_rate") or 0))
    share = fell / len(pairs)
    r_all, b_all = total(r for r, _ in pairs), total(b for _, b in pairs)
    j = judge_step("atc_rate", r_all, b_all, None, s)
    if share < s["sitewide_share"] or j.state != "red":
        return None
    e = Entity("account", "Whole account", "account", r_all)
    money = _step_money(r_all, j, s)
    return _make(
        "E3",
        e,
        money,
        [
            f"{fell} of {len(pairs)} ads with page views lost add-to-cart rate together.",
            f"Account add to cart {_pct(j.value)} vs {_pct(j.baseline)} before, "
            f"{j.change_pct:+.0f}%.",
        ],
        s,
    )


@dataclass(frozen=True)
class StoreSide:
    """Shopify's orders and sales (without bulk orders) and the number of days they cover."""

    orders: float
    sales: float
    days: int


def tracking_check(
    meta_cur: Funnel,
    meta_base: Funnel,
    store_cur: StoreSide,
    store_base: StoreSide,
    s: Mapping[str, float] = SETTINGS,
) -> list[Finding]:
    """Rules A1 and A2: does Meta still see the store's sales the way it usually does? Bulk orders
    must already be left out of the store side (rule H2)."""
    out: list[Finding] = []
    e = Entity("account", "Whole account", "account", meta_cur, meta_base)
    if min(store_cur.orders, store_base.orders) < 20 or min(store_cur.days, store_base.days) < 1:
        return out
    share_c = meta_cur.purchases / store_cur.orders
    share_b = meta_base.purchases / store_base.orders
    per_day_c = store_cur.orders / store_cur.days
    per_day_b = store_base.orders / store_base.days
    store_change = per_day_c / per_day_b - 1
    if share_b and share_c <= share_b * (1 - s["tracking_drop"]) and store_change > -0.10:
        out.append(
            _make(
                "A1",
                e,
                None,
                [
                    f"Meta purchases are {share_c * 100:.0f}% of store orders, usually "
                    f"{share_b * 100:.0f}%.",
                    f"Store orders per day changed {store_change * 100:+.0f}%.",
                ],
                s,
                proven=False,
            )
        )
    if store_cur.sales and store_base.sales and meta_base.value:
        vs_c = meta_cur.value / store_cur.sales
        vs_b = meta_base.value / store_base.sales
        if vs_b and abs(vs_c / vs_b - 1) >= s["value_band"]:
            out.append(
                _make(
                    "A2",
                    e,
                    None,
                    [
                        f"Meta's purchase value is {vs_c * 100:.0f}% of store sales (without bulk "
                        f"orders), usually {vs_b * 100:.0f}%.",
                    ],
                    s,
                    proven=False,
                )
            )
    return out


# Causes that are about the market or the whole site when the account has them: the same finding on
# a campaign or an ad then says nothing new (in BFCM week every campaign's CPM rises).
ACCOUNT_WIDE = ("B1", "F3")


def is_early(step: str, window_end: date, today: date) -> bool:
    """Whether a finding may still ease: it rests on purchases and its days end inside Meta's
    click window, so purchases can still be added to them."""
    return step in EARLY_STEPS and (today - window_end).days < CLICK_WINDOW_DAYS


def drop_repeats(findings: list[Finding]) -> list[Finding]:
    """Leaves out a campaign's, product line's or ad's ACCOUNT_WIDE finding when the whole account
    has the same one."""
    on_account = {f.code for f in findings if f.level == "account" and f.code in ACCOUNT_WIDE}
    return [f for f in findings if f.level == "account" or f.code not in on_account]


def rank(findings: Iterable[Finding]) -> list[Finding]:
    """Tracking first (it changes how every other number is read), then "act" before "watch", then
    by money at stake, largest first."""

    def key(f: Finding) -> tuple[int, int, float]:
        return (
            0 if f.step == "tracking" else 1,
            0 if f.severity == "act" else 1,
            -(f.money_at_stake or 0.0),
        )

    return sorted(findings, key=key)


def judged_dict(j: Judged) -> dict[str, Any]:
    """A health tile for the page."""
    return {
        "key": j.key,
        "label": j.label,
        "value": None if j.value is None else round(j.value, 4),
        "baseline": None if j.baseline is None else round(j.baseline, 4),
        "source": j.source,
        "state": j.state,
        "change_pct": j.change_pct,
    }

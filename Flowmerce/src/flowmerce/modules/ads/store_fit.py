"""Fit the Diagnosis advice to this store (docs/plans/ads-root-cause.md, "store-specific").

The rules in diagnosis.py say what usually causes a leak. This module checks each cause against the
store's own figures for the same days (the CRO reports: payments, order values, discount codes,
products, page speed, landing pages) and against how the Meta account is already set up, then:

- adds the store's facts to the finding ("From your store"),
- drops advice the store already follows or that its data rules out (payments that succeed, express
  pay already on, Advantage+ audiences already used),
- puts the store's own products, codes and amounts into the advice that stays.

Pure functions: the inputs are the CRO answers as dicts (None when a report could not be read).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any

from .diagnosis import RULES

# A sale week: at least this share of orders used a code, and 1.5x the share of the days before.
SALE_CODE_SHARE = 40.0
SALE_JUMP = 1.5
PAYMENTS_OK = 97.0  # success rate (%) that rules payments out, unless it fell by PAYMENT_DROP pts
PAYMENT_DROP = 2.0
EXPRESS_OK = 50.0  # share of payments (%) through Shop Pay / Apple Pay / Google Pay / PayPal
ADVANTAGE_OK = 0.8  # share of active ad sets named Advantage+ that makes "broaden" redundant
THRESHOLD_LIFT = 1.15  # free-shipping threshold: ~15% above the average order, rounded up to $5
PAGE_MIN_SESSIONS = 100
LCP_SLOW_MS = 2500.0  # Google's "good" limit for the largest paint
SHOWN = 3  # products, pages or pairs named per finding

ADVANTAGE_NAME = re.compile(r"advantage|adv\s*\+|\ba\+", re.I)
EXPRESS = ("shopify_pay", "apple_pay", "google_pay", "paypal")

# Meta product line (metrics.PRODUCT_LINES) -> the store's product category (CRO Products) and a
# word the product name must hold, when the category is shared by several lines.
LINE_CATEGORY: dict[str, tuple[str, str | None]] = {
    "quilt": ("Quilts", None),
    "skirt": ("Tree skirts", None),
    "round": ("Tablecloths", "round"),
    "stripe": ("Tablecloths", "stripe"),
    "rectangle": ("Tablecloths", None),
    "runner": ("Table runners", None),
    "pillow": ("Pillow covers", None),
}
PAIR_MIN_ORDERS = 3  # orders with both products before a set is suggested


def _money(v: float) -> str:
    return f"${v:,.0f}" if float(v).is_integer() else f"${v:,.2f}"


def _n(v: Any) -> float | None:
    return float(v) if isinstance(v, int | float) and not isinstance(v, bool) else None


def threshold_for(average: float) -> float:
    """A free-shipping amount just above the average order: +15%, rounded up to the next $5."""
    return float(math.ceil(average * THRESHOLD_LIFT / 5) * 5)


def setup(structure: Mapping[str, Any]) -> dict[str, int]:
    """How the account is already built: active ad sets and how many are Advantage+ (by name)."""
    sets = [s for s in structure.get("ad_sets") or [] if s.get("status") == "ACTIVE"]
    adv = sum(1 for s in sets if ADVANTAGE_NAME.search(str(s.get("name") or "")))
    return {"ad_sets": len(sets), "advantage": adv}


def sale_week(codes: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """A sale running in the window: code use high and well above the days before."""
    if not codes:
        return None
    share = _n((codes.get("with_code") or {}).get("share_of_orders"))
    before = _n(((codes.get("previous") or {}).get("with_code") or {}).get("share_of_orders"))
    if share is None or share < SALE_CODE_SHARE or (before and share < before * SALE_JUMP):
        return None
    top = (codes.get("codes") or [{}])[0]
    return {
        "code_share": share,
        "code_share_before": before,
        "top_code": top.get("code"),
        "top_code_share": _n(top.get("share_of_orders")),
        "aov_with_code": _n((codes.get("with_code") or {}).get("aov")),
        "aov_without_code": _n((codes.get("without_code") or {}).get("aov")),
    }


def _sale_words(sale: Mapping[str, Any]) -> str:
    before = sale.get("code_share_before")
    was = f" ({before:.0f}% the days before)" if before is not None else ""
    top = (
        f"; {sale['top_code']} alone on {sale['top_code_share']:.0f}%"
        if sale.get("top_code") and sale.get("top_code_share") is not None
        else ""
    )
    return f"{sale['code_share']:.0f}% of orders used a discount code{was}{top}"


def _payments(checkout: Mapping[str, Any] | None) -> tuple[list[str], bool | None, str | None]:
    """(facts, payments are fine?, the method failing most) from Shopify's payment attempts."""
    pay = (checkout or {}).get("payments")
    if not pay:
        return [], None, None
    rate, before = _n(pay.get("success_rate")), _n(pay.get("previous_success_rate"))
    if rate is None:
        return [], None, None
    fell = before is not None and before - rate >= PAYMENT_DROP
    fine = rate >= PAYMENTS_OK and not fell
    was = f" ({before:.1f}% before)" if before is not None else ""
    facts = [
        f"Payments: {rate:.1f}% of {int(pay.get('attempts') or 0):,} attempts succeeded{was}, "
        f"{int(pay.get('failed_attempts') or 0)} failed."
    ]
    worst = None
    rows = [*(pay.get("methods") or []), *(pay.get("wallets") or [])]
    failing = [r for r in rows if (r.get("failed_attempts") or 0) > 0 and r.get("label") != "None"]
    if failing and not fine:
        w = max(failing, key=lambda r: r.get("failed_attempts") or 0)
        worst = str(w["label"]).replace("_", " ")
        facts.append(
            f"Most failures: {worst}, {w['failed_attempts']} of {w['attempts']} attempts "
            f"({w.get('success_rate')}% succeed)."
        )
    return facts, fine, worst


def _express_share(checkout: Mapping[str, Any] | None) -> tuple[float, str]:
    wallets = ((checkout or {}).get("payments") or {}).get("wallets") or []
    methods = ((checkout or {}).get("payments") or {}).get("methods") or []
    used = [
        r
        for r in [*wallets, *methods]
        if r.get("label") in EXPRESS and (r.get("share_of_payments") or 0) >= 1
    ]
    share = sum(float(r.get("share_of_payments") or 0) for r in used)
    words = ", ".join(
        f"{str(r['label']).replace('_', ' ').title()} {float(r['share_of_payments']):.0f}%"
        for r in sorted(used, key=lambda r: -float(r.get("share_of_payments") or 0))
    )
    return min(share, 100.0), words


def _order_values(checkout: Mapping[str, Any] | None) -> dict[str, Any]:
    ov = (checkout or {}).get("order_values") or {}
    prev = (checkout or {}).get("previous_order_values") or {}
    return {
        "average": _n(ov.get("average")),
        "before": _n(prev.get("average")),
        "median": _n(ov.get("median")),
        "threshold": _n(ov.get("threshold")),
        "near_share": _n(ov.get("near_threshold_share")),
        "single": _n((ov.get("items") or {}).get("single_item_share")),
    }


def _pairs(products: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    rows = ((products or {}).get("bought_together") or {}).get("rows") or []
    rows = [r for r in rows if (r.get("orders_together") or 0) >= PAIR_MIN_ORDERS]
    return sorted(rows, key=lambda r: -(r.get("orders_together") or 0))[:SHOWN]


def _fix_first(
    products: Mapping[str, Any] | None, category: str | None = None, word: str | None = None
) -> list[str]:
    rows = ((products or {}).get("groups") or {}).get("fix_first") or []
    if category:
        rows = [r for r in rows if r.get("category") == category]
    if word:
        rows = [r for r in rows if word in str(r.get("name") or "").lower()]
    return [
        f"{r['name']}: {r.get('views', 0):,} views, {r.get('conversion_rate', 0)}% bought "
        f"(other {str(r.get('compared_with') or 'products').lower()} "
        f"{r.get('category_rate', 0)}%), "
        f"{r.get('add_to_cart_rate', 0)}% add to cart; about "
        f"{_money(float(r.get('left_on_table') or 0))} missed"
        for r in rows[:SHOWN]
    ]


def _ad_pages(landing: Mapping[str, Any] | None) -> list[str]:
    """Landing pages that mostly get social (ad) traffic and lose it: most bounce first."""
    rows = [
        r
        for r in (landing or {}).get("pages") or []
        if r.get("top_source") == "social"
        and (r.get("sessions") or 0) >= PAGE_MIN_SESSIONS
        and not r.get("too_few_sessions")
    ]
    if not rows:
        return []
    site: Mapping[str, Any] = next(
        (s for s in (landing or {}).get("by_source") or [] if s.get("label") == "social"), {}
    )
    norm = _n(site.get("added_to_cart_rate"))
    weak = [r for r in rows if norm is None or (r.get("added_to_cart_rate") or 0) < norm]
    weak.sort(key=lambda r: -(r.get("sessions") or 0))
    return [
        f"{r['path']}: {r['sessions']:,} visits ({r.get('top_source_share', 0):.0f}% social), "
        f"{r.get('bounce_rate', 0):.0f}% leave at once, {r.get('added_to_cart_rate', 0):.1f}% add "
        "to cart" + (f" vs {norm:.1f}% for all social visits" if norm is not None else "")
        for r in weak[:SHOWN]
    ]


def _speed(health: Mapping[str, Any] | None) -> tuple[list[str], bool | None]:
    """(facts, the site is fast?) from real visitors' page speed (mobile first)."""
    if not health or not health.get("speed_available"):
        return [], None
    mob = ((health.get("devices") or {}).get("Mobile") or {}).get("lcp") or {}
    p75 = _n(mob.get("p75"))
    if p75 is None:
        return [], None
    facts = [
        f"Mobile pages show their main content in {p75 / 1000:.1f} s for 3 in 4 visits "
        f"({mob.get('rating', 'n/a')}; {mob.get('good_share', 0):.0f}% of loads are fast)."
    ]
    slow = [
        p
        for p in health.get("pages") or []
        if (_n((p.get("lcp") or {}).get("p75")) or 0) > LCP_SLOW_MS
    ]
    slow.sort(key=lambda p: -((p.get("lcp") or {}).get("p75") or 0))
    facts += [
        f"Slow page: {p['path']} ({p['lcp']['p75'] / 1000:.1f} s, {p.get('page_loads', 0):,} loads)"
        for p in slow[:SHOWN]
    ]
    return facts, p75 <= LCP_SLOW_MS and not slow


def _actions(code: str) -> list[str]:
    return list(RULES[code].actions)


def _without(actions: list[str], *words: str) -> list[str]:
    return [a for a in actions if not any(w.lower() in a.lower() for w in words)]


def fit(
    *,
    checkout: Mapping[str, Any] | None,
    codes: Mapping[str, Any] | None,
    products: Mapping[str, Any] | None,
    health: Mapping[str, Any] | None,
    landing: Mapping[str, Any] | None,
    account: Mapping[str, int],
    rules: Mapping[str, float],
) -> dict[str, Any]:
    """{sale, setup, fits: {code: {facts, actions}}, lines: {line: facts}} for the window."""
    sale = sale_week(codes)
    pay_facts, pay_fine, worst = _payments(checkout)
    express, express_words = _express_share(checkout)
    ov = _order_values(checkout)
    pairs = _pairs(products)
    pages = _ad_pages(landing)
    speed_facts, fast = _speed(health)
    sets, adv = account.get("ad_sets", 0), account.get("advantage", 0)
    adv_done = sets > 0 and adv / sets >= ADVANTAGE_OK
    fits: dict[str, dict[str, Any]] = {}

    def put(code: str, facts: list[str], actions: list[str] | None = None) -> None:
        facts = [f for f in facts if f]
        if facts or actions is not None:
            fits[code] = {"facts": facts, "actions": actions or _actions(code)}

    sale_fact = f"Sale running: {_sale_words(sale)}." if sale else ""
    aov_fact = ""
    if ov["average"] is not None:
        was = f" ({_money(ov['before'])} before)" if ov["before"] is not None else ""
        med = f", half of orders under {_money(ov['median'])}" if ov["median"] is not None else ""
        aov_fact = f"Average order {_money(ov['average'])}{was}{med}."
    single = f"{ov['single']:.0f}% of orders are a single item." if ov["single"] is not None else ""
    threshold = ov["threshold"]
    suggest = threshold_for(ov["average"]) if ov["average"] and threshold is None else None
    ship_fact = (
        f"Free shipping starts at {_money(threshold)}"
        + (
            f"; {ov['near_share']:.0f}% of orders sit just under it."
            if ov["near_share"] is not None
            else "."
        )
        if threshold is not None
        else ("No free-shipping amount is set for this store." if ov["average"] else "")
    )
    ship_action = (
        f"Set free shipping at {_money(suggest)} (about 15% above the {_money(ov['average'] or 0)} "
        "average order) and show the amount left in the cart."
        if suggest
        else (
            f"Show 'add {_money(max(threshold - (ov['median'] or 0), 0))} more for free shipping' "
            "in the cart."
            if threshold
            else ""
        )
    )
    pair_actions = [
        f"Offer {p['a']} with {p['b']} as a set: {p['orders_together']} orders already have both "
        f"({p['pct_of_a']:.0f}% of {p['a']} orders)."
        for p in pairs[:2]
    ]

    # A: tracking. In a sale, codes shared off Meta inflate store orders against Meta's count.
    if sale:
        put("A1", [sale_fact, "Code buyers who never clicked an ad add store orders, not Meta's."])
        put("A2", [sale_fact])

    # B: the auction.
    adv_fact = f"{adv} of {sets} active ad sets already use Advantage+ audience." if sets else ""
    sale_cpm = (
        "Sale weeks push every advertiser's CPM up; judge against the same sale last year, "
        "not the weeks before."
        if sale
        else ""
    )
    if adv_done:
        b1 = _without(_actions("B1"), "Broaden targeting")
        b2 = [
            "Audiences are already Advantage+, so widening further adds little: launch new "
            "creative angles (gifting, room makeover, the craft) to reach new people.",
            *_without(_actions("B2"), "Broaden the audience", "new creative angles"),
        ]
        put("B1", [adv_fact, sale_cpm], b1)
        put("B2", [adv_fact], b2)
    elif sale:
        put("B1", [sale_cpm])
    lo, hi = rules.get("cbo_min_ads"), rules.get("cbo_max_ads")
    if lo and hi:
        put(
            "B4",
            [f"Your rules: {lo:.0f} to {hi:.0f} ads per CBO."],
            [
                *_without(_actions("B4"), "Keep 4 to 8"),
                f"Keep {lo:.0f} to {hi:.0f} ads in the CBO (your rule) so budget can spread.",
            ],
        )

    # C5 / E1: where ad visitors land and leave.
    if pages or products:
        put("C5", pages[:2])
        e1_actions = _actions("E1")
        if fast:
            e1_actions = [a for a in e1_actions if "speed" not in a.lower()]
        put("E1", [*pages, *_fix_first(products)], e1_actions)

    # D1: page load. A fast site points to the link, not the page.
    if speed_facts:
        d1 = _actions("D1")
        if fast:
            d1 = [
                "Pages load fast for real visitors, so check the ad's link: wrong or old URL, "
                "a redirect, or UTM tags that break the page.",
                *_without(d1, "compress the hero"),
            ]
        put("D1", speed_facts, d1)

    # E3: the whole site.
    if speed_facts or pages:
        put("E3", [*speed_facts[:1], sale_fact])

    # F1: cart to checkout. Express pay already used widely means the cause is elsewhere.
    f1 = [a for a in _actions("F1") if "free-shipping threshold" not in a]
    if express >= EXPRESS_OK:
        f1 = [a for a in f1 if "Shop Pay" not in a]
    if ship_action:
        f1 = [ship_action, *f1]
    put(
        "F1",
        [
            ship_fact,
            aov_fact,
            f"Express pay is already used for {express_words}." if express >= EXPRESS_OK else "",
        ],
        f1,
    )

    # F2: checkout to purchase.
    f2 = _actions("F2")
    if pay_fine:
        f2 = [a for a in f2 if "payment failures" not in a]
        pay_facts.append("Payments are not the cause.")
    elif pay_fine is False:
        where = f" ({worst})" if worst else ""
        f2 = [
            f"Payment success fell: open Shopify > Settings > Payments and the failed orders"
            f"{where} first.",
            *[a for a in f2 if "payment failures" not in a],
        ]
    if sale and sale.get("top_code"):
        f2 = [
            a.replace(
                "Check discount-code behaviour at checkout.",
                f"Check {sale['top_code']} applies at checkout on every product the ads show.",
            )
            for a in f2
        ]
    put("F2", [*pay_facts, sale_fact], f2)

    # F3: smaller orders. In a sale the code is usually why.
    f3_facts = [aov_fact, single]
    if sale and sale.get("aov_with_code") and sale.get("aov_without_code"):
        f3_facts.append(
            f"Orders with a code average {_money(sale['aov_with_code'])}, without "
            f"{_money(sale['aov_without_code'])}: {_sale_words(sale)}."
        )
    f3 = [*pair_actions, *([ship_action] if ship_action else [])]
    f3 += [a for a in _actions("F3") if "free-shipping" not in a and "bundles" not in a.lower()]
    if not pair_actions:
        f3 = [_actions("F3")[0], *f3]
    if sale:
        f3.append("Expect the average order back when the sale ends; judge it again after.")
    put("F3", f3_facts, f3)

    lines = {
        line: facts
        for line, (cat, word) in LINE_CATEGORY.items()
        if (facts := _fix_first(products, cat, word))
    }
    return {
        "sale": sale,
        "setup": {"ad_sets": sets, "advantage": adv},
        "fits": fits,
        "lines": lines,
    }

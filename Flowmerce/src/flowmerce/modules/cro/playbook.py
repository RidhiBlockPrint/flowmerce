"""D2C playbook: ideas seen on leading D2C home brands, as Action plan items (2026-11-30).

The manager shared brands to learn CRO from (Boll & Branch, Blueland, Fable, The Oodie). Their
product pages were compared with ridhiblockprint.com on 2026-11-30; what they do and the store does
not yet do became these items. Flowmerce never changes the store: each item says what to change and
where (Shopify setting, app or theme) for the team to do, with an owner and due date like any
action. Marked done, it is measured by itself like every action (an experiment on its metric).

Where the store's own figures make an idea concrete they are used (the gift threshold from the
average order and the order values); otherwise the item carries no money estimate and ranks after
the items that do. Pure functions, no I/O.
"""

from __future__ import annotations

import math
from typing import Any

CHECK_DAYS = 21  # store-wide changes need a few weeks of orders before their result is clear


def _item(
    slug: str,
    title: str,
    seen: str,
    diagnosis: str,
    steps: list[str],
    where: str,
    metric: str,
    measure_metric: str,
    baseline: str,
    goal: str,
    effort: str = "Low",
) -> dict[str, Any]:
    return {
        "key": f"playbook:{slug}",
        "kind": "playbook",
        "action": "test",
        "effort": effort,
        "area": "D2C playbook",
        "segment": f"Seen at {seen}",
        "title": title,
        "explanation": diagnosis,
        "diagnosis": diagnosis,
        "evidence": f"Seen at {seen} (product pages checked 30 Nov 2026)",
        "evidence_list": [f"Seen at {seen} (product pages checked 30 Nov 2026)", f"Where: {where}"],
        "priority": "Medium",
        "suggested_action": steps[0],
        "steps": steps,
        "affected_metric": measure_metric,
        "measure": {
            "metric": measure_metric,
            "baseline": baseline,
            "goal": goal,
            "check_after_days": CHECK_DAYS,
        },
        "experiment_metric": metric,
        "page_path": "",
        "impact": None,
        "impact_formula": "",
        "where": where,
        "seen_at": seen,
    }


def gift_threshold(aov: float | None, values: list[float] | None) -> dict[str, Any] | None:
    """A free-gift amount just above the usual basket (pure): the average order x 1.3, rounded up
    to $10, and the share of the last 28 days' orders already at or above it (from the order copy;
    subtotal after discounts). None without an average order."""
    if not aov:
        return None
    amount = float(math.ceil(aov * 1.3 / 10) * 10)
    vals = [v for v in (values or []) if v > 0]
    above = round(sum(1 for v in vals if v >= amount) / len(vals) * 100) if vals else None
    return {"amount": amount, "share_above": above, "orders": len(vals)}


def items(
    *, aov: float | None, cvr: float | None, values: list[float] | None = None
) -> list[dict[str, Any]]:
    """The playbook's items (pure). `aov` and `cvr` (%) are the store's last 28 days; `values` are
    the order subtotals of the same days, for the gift threshold."""
    a = f"${aov:,.0f}" if aov else "the average order"
    c = f"{cvr:.2f}%" if cvr else "now"
    gift = gift_threshold(aov, values)
    gift_amount = f"${gift['amount']:,.0f}" if gift else "an amount above the usual basket"
    gift_share = (
        f" Today {gift['share_above']}% of orders already reach {gift_amount}."
        if gift and gift["share_above"] is not None
        else ""
    )
    return [
        _item(
            "review_count",
            "Show the real review count next to the product title",
            "Boll & Branch (10.5K reviews) and Blueland (59,041 reviews)",
            "The quilt page says '4.9/5 Ridhi customer rating' by the title with no count, while "
            "the product's own reviews further down say 4.8 from 16 reviews. Two different ratings "
            "on one page cost trust; a count next to the stars is what shoppers look for first.",
            [
                "Show the product's own stars and count by the title, e.g. '4.8 ★ (16 reviews)', "
                "linking to the reviews.",
                "If the store-wide figure stays, label it clearly ('2,215 reviews across Ridhi').",
            ],
            "Theme: product page header (Judge.me star badge)",
            "conversion_rate",
            "Store conversion",
            c,
            "higher than now",
        ),
        _item(
            "delivery_date",
            "Promise a delivery date next to Add to cart",
            "Boll & Branch and The Oodie (shipping and returns right under the button)",
            "A review on the quilt page says the order took 6-7 weeks while the homepage says "
            "3-10 days. Shoppers who cannot tell when an order arrives wait or leave; a date by "
            "the button answers it before they ask. Use the real delivery times from Flowmerce's "
            "Shipping module so the promise holds.",
            [
                "Take the usual delivery time to the US from Flowmerce Shipping (the days most "
                "parcels arrive within).",
                "Show 'Order today, arrives by <date>' under Add to cart with a delivery-date app "
                "or theme block.",
                "Keep the homepage's '3-10 days' in line with the same figure.",
            ],
            "Theme or app: product page, under Add to cart",
            "conversion_rate",
            "Store conversion",
            c,
            "higher than now",
            effort="Medium",
        ),
        _item(
            "gift_threshold",
            f"Free gift for orders over {gift_amount}",
            "Boll & Branch (free throw with orders $599+)",
            f"Your average order is {a}. A small free gift (napkins, a pillow cover) for orders a "
            f"little above it gives shoppers a reason to add one more piece.{gift_share}",
            [
                f"Set an automatic 'free gift over {gift_amount}' discount in Shopify (Discounts > "
                "Buy X get Y, or a gift app).",
                "Say it in the announcement bar and in the cart ('$X away from your free gift').",
                "Pick a gift that costs little to make and ships with the order.",
            ],
            "Shopify discount + announcement bar + cart",
            "aov",
            "Average order value",
            a,
            f"{gift_amount} reached more often",
        ),
        _item(
            "installments",
            "Show 'pay in 4 installments' on product pages",
            "The Oodie ('4 interest-free payments of $27.25' under the price)",
            f"Quilts and bundles cost $98-$130 and more. Splitting the price into four small "
            f"payments under the price makes it feel smaller; your average order is {a}.",
            [
                "Turn on Shop Pay Installments in Shopify Payments (Settings > Payments).",
                "Make sure the installments line shows under the price on product pages.",
            ],
            "Shopify setting: Shop Pay Installments",
            "conversion_rate",
            "Store conversion",
            c,
            "higher than now",
        ),
        _item(
            "review_summary",
            "Add a short 'what customers say' summary to reviews",
            "Blueland (AI summary from recent reviews, topics, '94% would recommend')",
            "Reviews already say useful things (lightweight, colours true to the photo, washes "
            "well, good as a gift) but shoppers must read them one by one. A summary and topic "
            "chips answer the usual doubts in seconds.",
            [
                "Turn on the review app's AI summary and topics (Judge.me has review highlights).",
                "Show 'x% would recommend' next to the stars.",
            ],
            "Review app (Judge.me) settings",
            "conversion_rate",
            "Store conversion",
            c,
            "higher than now",
        ),
        _item(
            "first_order_offer",
            "Give the newsletter signup a clear first-order offer",
            "Boll & Branch ('25% off your first order')",
            "The signup now promises 'subscriber-only offers' with no number. A clear first-order "
            "offer turns more first-time visitors into email contacts and first orders.",
            [
                "Offer a clear first-order discount in the signup and popup (for example 15%).",
                "Send the code by email so the address is confirmed.",
            ],
            "Email app (signup form / popup)",
            "conversion_rate",
            "Store conversion",
            c,
            "higher than now",
        ),
        _item(
            "giftable",
            "Mark giftable pieces and offer a gift note",
            "Blueland ('Giftable' badge on kits)",
            "Reviews mention buying quilts as gifts. In the holiday weeks a 'Giftable' badge and "
            "a gift note option help gift buyers choose and check out.",
            [
                "Add a 'Giftable' badge to napkin sets, pillow covers and bundles.",
                "Offer a free gift note in the cart (an order note or a gift-note app).",
            ],
            "Theme: product badges + cart note",
            "conversion_rate",
            "Store conversion",
            c,
            "higher than now",
        ),
    ]

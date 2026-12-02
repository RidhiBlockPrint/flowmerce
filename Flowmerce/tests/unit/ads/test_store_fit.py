"""Diagnosis advice fitted to the store (modules/ads/store_fit.py)."""

from __future__ import annotations

from typing import Any

from flowmerce.modules.ads import store_fit as sf
from flowmerce.modules.ads.diagnosis import RULES

RULES_TEAM = {"cbo_min_ads": 3.0, "cbo_max_ads": 6.0}


def checkout(rate: float = 99.0, before: float = 98.2, threshold: float | None = None) -> dict:
    return {
        "payments": {
            "attempts": 600,
            "failed_attempts": 7,
            "success_rate": rate,
            "previous_success_rate": before,
            "methods": [
                {
                    "label": "credit_card",
                    "attempts": 560,
                    "failed_attempts": 30,
                    "success_rate": 94.6,
                    "share_of_payments": 92.0,
                },
                {
                    "label": "paypal",
                    "attempts": 40,
                    "failed_attempts": 0,
                    "success_rate": 100.0,
                    "share_of_payments": 6.0,
                },
            ],
            "wallets": [
                {
                    "label": "shopify_pay",
                    "attempts": 430,
                    "failed_attempts": 2,
                    "success_rate": 99.5,
                    "share_of_payments": 71.0,
                },
                {
                    "label": "apple_pay",
                    "attempts": 90,
                    "failed_attempts": 0,
                    "success_rate": 100.0,
                    "share_of_payments": 15.0,
                },
            ],
        },
        "order_values": {
            "average": 95.61,
            "median": 67.2,
            "threshold": threshold,
            "near_threshold_share": 12.0 if threshold else None,
            "items": {"single_item_share": 56.1},
        },
        "previous_order_values": {"average": 102.84},
    }


CODES = {
    "with_code": {"share_of_orders": 72.9, "aov": 91.34},
    "without_code": {"share_of_orders": 27.1, "aov": 106.15},
    "codes": [{"code": "BLACK20", "share_of_orders": 50.7}],
    "previous": {"with_code": {"share_of_orders": 35.9}},
}
PRODUCTS = {
    "groups": {
        "fix_first": [
            {
                "name": "Prune Red Round Tablecloth",
                "category": "Tablecloths",
                "views": 64,
                "add_to_cart_rate": 1.6,
                "conversion_rate": 0.0,
                "compared_with": "Tablecloths",
                "category_rate": 5.59,
                "left_on_table": 429.24,
            },
            {
                "name": "Apple Red Quilt",
                "category": "Quilts",
                "views": 177,
                "add_to_cart_rate": 5.6,
                "compared_with": "Quilts",
                "category_rate": 2.3,
                "left_on_table": 301.55,
            },
        ]
    },
    "bought_together": {
        "rows": [
            {
                "a": "Columbia Blue Quilt",
                "b": "Columbia Blue Pillow Cover",
                "orders_together": 9,
                "pct_of_a": 69.2,
            },
            {"a": "Tiny", "b": "Rare", "orders_together": 2, "pct_of_a": 50.0},
        ]
    },
}
FAST = {
    "speed_available": True,
    "devices": {"Mobile": {"lcp": {"p75": 1404.0, "rating": "good", "good_share": 94.6}}},
    "pages": [],
}
LANDING = {
    "by_source": [{"label": "social", "added_to_cart_rate": 8.1}],
    "pages": [
        {
            "path": "/collections/quilts",
            "sessions": 2982,
            "top_source": "social",
            "top_source_share": 74.5,
            "bounce_rate": 58.0,
            "added_to_cart_rate": 4.5,
        },
        {
            "path": "/products/good",
            "sessions": 500,
            "top_source": "social",
            "top_source_share": 80.0,
            "bounce_rate": 30.0,
            "added_to_cart_rate": 12.0,
        },
        {
            "path": "/blogs/x",
            "sessions": 900,
            "top_source": "search",
            "bounce_rate": 80.0,
            "added_to_cart_rate": 0.5,
        },
    ],
}


def run(**over: Any) -> dict[str, Any]:
    args: dict[str, Any] = {
        "checkout": checkout(),
        "codes": CODES,
        "products": PRODUCTS,
        "health": FAST,
        "landing": LANDING,
        "account": {"ad_sets": 72, "advantage": 67},
        "rules": RULES_TEAM,
    }
    return sf.fit(**{**args, **over})


def test_a_sale_week_is_seen_from_code_use_and_named():
    out = run()
    assert out["sale"]["top_code"] == "BLACK20"
    assert "BLACK20" in out["fits"]["F2"]["actions"][-1]
    assert any("Sale running" in f for f in out["fits"]["A1"]["facts"])
    # Normal code use is not a sale.
    calm = {**CODES, "with_code": {"share_of_orders": 30.0}}
    assert sf.sale_week(calm) is None
    assert "A1" not in run(codes=calm)["fits"]


def test_payments_that_succeed_drop_the_payment_advice():
    f2 = run()["fits"]["F2"]
    assert not any("payment failures" in a for a in f2["actions"])
    assert "Payments are not the cause." in f2["facts"]


def test_payments_that_fell_come_first_with_the_failing_method():
    f2 = run(checkout=checkout(rate=88.9, before=96.9))["fits"]["F2"]
    assert f2["actions"][0].startswith("Payment success fell")
    assert "credit card" in f2["actions"][0]
    assert any("Most failures: credit card" in f for f in f2["facts"])


def test_free_shipping_amount_is_suggested_from_the_average_order():
    assert sf.threshold_for(95.61) == 110
    f1 = run()["fits"]["F1"]
    assert f1["actions"][0].startswith("Set free shipping at $110")
    # Express pay already used: the Shop Pay advice goes.
    assert not any("Shop Pay" in a for a in f1["actions"])
    assert any("Express pay is already used" in f for f in f1["facts"])
    with_amount = run(checkout=checkout(threshold=100.0))["fits"]["F1"]
    assert "Free shipping starts at $100" in with_amount["facts"][0]


def test_smaller_orders_name_the_store_s_own_pairs():
    f3 = run()["fits"]["F3"]
    assert "Columbia Blue Quilt" in f3["actions"][0]
    assert not any("Tiny" in a for a in f3["actions"])  # 2 orders together is too few
    assert any("single item" in f for f in f3["facts"])


def test_advantage_plus_already_used_drops_the_broaden_advice():
    out = run()
    assert not any("Broaden" in a for a in out["fits"]["B1"]["actions"])
    assert out["fits"]["B2"]["actions"][0].startswith("Audiences are already Advantage+")
    few = run(account={"ad_sets": 10, "advantage": 2}, codes=None)
    assert "B2" not in few["fits"]


def test_cbo_size_uses_the_team_s_own_rule():
    b4 = run()["fits"]["B4"]["actions"]
    assert "Keep 3 to 6 ads in the CBO (your rule) so budget can spread." in b4
    assert not any("4 to 8" in a for a in b4)


def test_fast_pages_point_a_page_load_leak_at_the_link():
    d1 = run()["fits"]["D1"]
    assert d1["actions"][0].startswith("Pages load fast")
    assert "1.4 s" in d1["facts"][0]


def test_ad_landing_pages_that_lose_social_visitors_are_named():
    facts = run()["fits"]["E1"]["facts"]
    assert facts[0].startswith("/collections/quilts")
    assert not any("/products/good" in f or "/blogs/x" in f for f in facts)
    assert any("Prune Red Round Tablecloth" in f for f in facts)


def test_product_lines_get_their_own_weak_products():
    lines = run()["lines"]
    assert lines["round"][0].startswith("Prune Red Round")
    assert "stripe" not in lines  # no stripe product among the weak ones
    assert lines["quilt"][0].startswith("Apple Red Quilt")


def test_missing_reports_leave_the_general_advice():
    out = run(checkout=None, codes=None, products=None, health=None, landing=None)
    assert out["sale"] is None
    for code, fit in out["fits"].items():
        assert fit["actions"], code
    assert "F2" not in out["fits"] or out["fits"]["F2"]["actions"] == list(RULES["F2"].actions)


def test_setup_counts_active_advantage_ad_sets_by_name():
    st = {
        "ad_sets": [
            {"status": "ACTIVE", "name": "Quilt | Advantage+ | US"},
            {"status": "ACTIVE", "name": "Runner | Adv+ audience"},
            {"status": "ACTIVE", "name": "Stripe | Interests"},
            {"status": "PAUSED", "name": "Old | Advantage+"},
        ]
    }
    assert sf.setup(st) == {"ad_sets": 3, "advantage": 2}

"""Action plan > "Do these first": honest money, proof, one card per problem, and the order."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from flowmerce.modules.cro import ads_landing, decisions, playbook, priority, recommendations


def card(kind: str, key: str, impact: float | None, **over: Any) -> dict[str, Any]:
    return {
        "key": f"{kind}:{key}",
        "kind": kind,
        "title": key,
        "segment": key,
        "impact": impact,
        "impact_formula": "10 visits × gap",
        "evidence_list": ["a line"],
        "priority": "High",
        "page_path": key if key.startswith("/") else "",
        "sample": (5000, 1.0, 3.0, None),
        **over,
    }


def by_key(recs: list[dict[str, Any]], **over: Any) -> dict[str, dict[str, Any]]:
    return {r["key"]: r for r in priority.finish(recs, **over)}


@pytest.mark.parametrize(
    ("sample", "want"),
    [
        (None, "weak"),
        ((0, 0.0, 3.0, None), "weak"),
        ((1000, 1.0, 0.0, None), "weak"),
        ((166, 0.0, 3.0, None), "weak"),  # 4.98 orders expected: too few to judge
        ((167, 0.0, 3.0, None), "some"),  # 5.01 expected, none came
        ((1000, 2.0, 3.0, None), "weak"),  # 1.9 standard errors
        ((1000, 1.9, 3.0, None), "some"),  # 2.04
        ((1000, 1.3, 3.0, None), "strong"),  # 3.15
        ((1000, 4.0, 3.0, None), "weak"),  # better than usual is no problem
        ((1000, 1.9, 3.0, 1000), "weak"),  # the usual rate rests on few visits itself
        ((100, 100.0, 100.0, None), "weak"),
        ((150, 102.0, 115.0, 400), "weak"),  # buy-now links: more checkouts than carts
        ((150, 50.0, 115.0, 400), "strong"),
    ],
)
def test_proof_is_the_gap_against_chance(sample: Any, want: str) -> None:
    assert priority.proof(sample) == want


def test_only_half_of_a_gap_counts_and_earned_sales_never_do() -> None:
    got = by_key(
        [
            card("landing_fix", "/a", 1000.0),
            card("landing_promote", "/b", 9000.0),
            card("source_promote", "search", 7004.0),
            card("free_shipping", "x", 500.0, sample=None),
            card("search_clicks", "x", 300.0, sample=None),
            card("refunds", "x", 800.0, sample=None),
        ]
    )
    assert got["landing_fix:/a"]["impact"] == 500.0
    assert "half" in got["landing_fix:/a"]["impact_formula"]
    for promote in ("landing_promote:/b", "source_promote:search"):
        assert (got[promote]["impact"], got[promote]["top"]) == (None, False)
        assert "no extra sales" in got[promote]["evidence_list"][-1]
    assert got["free_shipping:x"]["impact"] == 500.0  # these two already count a part only
    assert got["search_clicks:x"]["impact"] == 300.0
    assert (got["refunds:x"]["proof"], got["refunds:x"]["top"]) == ("weak", False)
    assert all("sample" not in r for r in got.values())


def test_the_order_is_proven_money_first_then_the_rest_and_ideas_last() -> None:
    recs = [
        card("playbook", "idea", None, sample=None, priority="Medium"),
        card("check", "alarm", None, sample=None),
        card("landing_fix", "/weak", 9000.0, sample=(100, 1.0, 3.0, None)),
        card("landing_fix", "/small", 199.0),
        card("landing_fix", "/edge", 200.0),
        card("landing_fix", "/big", 4000.0),
        card("cvr_drop", "store", 8000.0),
    ]
    out = priority.finish(recs)
    assert [r["key"] for r in out if r["top"]] == ["landing_fix:/big", "landing_fix:/edge"]
    assert [r["rank"] for r in out] == list(range(1, 8))
    assert out[2]["key"] == "cvr_drop:store"  # a sum of the others, so never a first thing
    assert [r["kind"] for r in out[-2:]] == ["check", "playbook"]
    assert recs[2]["impact"] == 9000.0  # the given cards are not changed
    assert priority.finish([]) == []


def test_a_collection_and_its_products_are_one_card() -> None:
    got = by_key(
        [
            card("landing_fix", "/collections/quilts", 4000.0),
            card("landing_fix", "/products/taupe-quilt", 600.0),
            card("landing_fix", "/products/blue-quilt", 500.0, sample=(100, 1.0, 3.0, None)),
            card("landing_fix", "/products/quilted-bag", 700.0),
            card("product_leaky", "7", 900.0, segment="Product · Dark Salmon Quilt"),
        ]
    )
    main = got["landing_fix:/collections/quilts"]
    assert main["title"] == "Fix how we sell quilts" and main["part_of"] is None
    assert main["impact"] == 2000.0 + 300.0  # the unproven page and the product views add nothing
    assert "1 quilt page" in main["impact_formula"]
    assert (
        main["evidence_list"][-1] == "Same problem on: taupe quilt, blue quilt, dark salmon quilt"
    )
    for part in (
        "landing_fix:/products/taupe-quilt",
        "landing_fix:/products/blue-quilt",
        "product_leaky:7",
    ):
        assert got[part]["part_of"] == main["key"] and not got[part]["top"]
    assert got["landing_fix:/products/quilted-bag"]["top"]  # a bag is not a quilt


def test_plurals_and_longer_names_join_and_money_counts_once() -> None:
    got = by_key(
        [
            card("landing_fix", "/collections/table-runners", 3000.0),
            card("landing_fix", "/collections/napkins", 2000.0),
            card("ads_page_fix", "/products/blue-table-runner", 400.0),
            card("landing_fix", "/products/set-of-6-cotton-napkins", 600.0),
            card("landing_fix", "/products/table-runner-napkin-set", 800.0),
            card("landing_fix", "/products/runner", 500.0),
        ]
    )
    runners, napkins = (
        got["landing_fix:/collections/table-runners"],
        got["landing_fix:/collections/napkins"],
    )
    assert runners["title"] == "Fix how we sell table runners"
    assert runners["impact"] == 1500.0 + 200.0 + 400.0  # the set joins the bigger one only
    assert napkins["impact"] == 1000.0 + 300.0
    assert got["landing_fix:/products/runner"]["top"]


def test_an_ads_card_and_a_nameless_product_join_rightly() -> None:
    views = card("product_leaky", "7", 900.0, segment="Product · Red Round")
    got = by_key(
        [
            card("ads_page_fix", "/products/red-round", 800.0),
            views,
            card("landing_fix", "/collections/sale-items", 700.0),
            card("product_leaky", "8", 5000.0, segment="Product · रजाई"),
        ]
    )
    assert got["ads_page_fix:/products/red-round"]["part_of"] == "product_leaky:7"
    assert got["landing_fix:/collections/sale-items"]["part_of"] is None


def test_an_unproven_collection_does_not_swallow_its_products() -> None:
    got = by_key(
        [
            card("landing_fix", "/collections/quilts", 400.0, sample=(100, 1.0, 3.0, None)),
            card("landing_fix", "/products/taupe-quilt", 600.0),
        ]
    )
    assert got["landing_fix:/products/taupe-quilt"]["top"]
    assert got["landing_fix:/products/taupe-quilt"]["part_of"] is None


def test_one_product_found_twice_is_one_card() -> None:
    page = card("landing_fix", "/products/red-round", 900.0, sample=(300, 1.0, 3.0, None))
    views = card("product_leaky", "7", 400.0, segment="Product · Red Round!", handle="red-round")
    got = by_key([page, views])
    assert got["product_leaky:7"]["top"]  # the surer one stays
    assert got["landing_fix:/products/red-round"]["part_of"] == "product_leaky:7"


def test_a_past_season_and_a_repeated_device_are_not_first() -> None:
    recs = [
        card("landing_fix", "/collections/the-christmas-collection", 3000.0),
        card("device_gap", "mobile", 3000.0),
        card("funnel_step", "mobile:completed_checkout", 2000.0),
        card("device_gap", "tablet", 2000.0),
        card("funnel_step", "tablet:reached_checkout", 150.0),
        card("landing_fix", "/products/christmas-runner", 900.0),
        card("product_leaky", "9", 900.0, segment="Product · Christmas Napkins"),
        card("discount_rise", "store", 900.0, sample=None),
    ]

    def over_on(day: date) -> dict[str, dict[str, Any]]:
        return by_key(recs, season_over=lambda words: decisions.season_over(words, day))

    late = over_on(date(2026, 12, 28))
    assert not late["landing_fix:/collections/the-christmas-collection"]["top"]
    assert late["landing_fix:/collections/the-christmas-collection"]["season_over"]
    assert over_on(date(2026, 12, 27))["landing_fix:/collections/the-christmas-collection"]["top"]
    assert not late["device_gap:mobile"]["top"]  # the broken step says it better
    assert late["funnel_step:mobile:completed_checkout"]["top"] and late["device_gap:tablet"]["top"]
    assert not late["landing_fix:/products/christmas-runner"]["top"]
    assert not late["product_leaky:9"]["top"]
    assert not late["discount_rise:store"]["top"]  # discount given away is not extra sales


@pytest.mark.parametrize(
    ("kind", "key", "path", "want"),
    [
        ("landing_fix", "x", "/", "home"),
        ("landing_fix", "x", "/collections/quilts", "category"),
        ("landing_promote", "x", "/collections", "category"),
        ("landing_fix", "x", "/collections/quilts/products/taupe-quilt", "product"),
        ("ads_page_fix", "x", "/products/taupe-quilt", "product"),
        ("landing_bounce", "x", "/cart", "checkout"),
        ("landing_fix", "x", "/search", "search"),
        ("landing_fix", "x", "/blogs/news/search-tips", "store"),
        ("landing_fix", "x", "/pages/about", "store"),
        ("product_leaky", "7", "", "product"),
        ("refunds", "sage runner", "", "product"),
        ("bundle", "a|b", "", "product"),
        ("check", "product_decline:cart cover", "", "product"),
        ("check", "product_gap:quilt", "", "product"),
        ("check", "funnel:cart_to_checkout", "", "checkout"),
        ("check", "pacing:today", "", "store"),
        ("funnel_step", "mobile:completed_checkout", "", "checkout"),
        ("payment_method", "paypal", "", "checkout"),
        ("free_shipping", "near", "", "checkout"),
        ("search_none", "terms", "", "search"),
        ("search_clicks", "terms", "", "search"),
        ("page_speed", "homepage", "", "home"),
        ("page_speed", "collection", "", "category"),
        ("page_speed", "blog", "", "store"),
        ("device_gap", "mobile", "", "store"),
        ("source_test", "search", "", "store"),
        ("discount_rise", "no_code", "", "store"),
        ("landing_fix", "x", "/en-ca", "home"),
        ("landing_fix", "x", "/en-ca/collections/quilts", "category"),
        ("landing_fix", "x", "/fr/products/taupe-quilt", "product"),
        ("playbook", "giftable", "", "product"),
        ("playbook", "review_count", "", "product"),
        ("playbook", "gift_threshold", "", "checkout"),
        ("playbook", "first_order_offer", "", "store"),
        ("something_new", "x", "", "store"),
    ],
)
def test_every_card_has_its_part_of_the_website(kind: str, key: str, path: str, want: str) -> None:
    full = key if kind == "check" else f"{kind}:{key}"
    (got,) = priority.finish([{**card(kind, key, 500.0), "key": full, "page_path": path}])
    assert got["place"] == want and want in priority.PLACES


def test_past_seasons_are_not_searched_for() -> None:
    search = {
        "search_click_rate": 60.0,
        "searches": 500,
        "searcher_conversion_rate": 5.0,
        "sessions_with_searches": 300,
        "top_terms": [],
        "zero_result_terms": [
            {"term": "christmas runner", "searches": 90},
            {"term": "king quilt", "searches": 12},
        ],
    }
    items = recommendations.search_items(search, 80.0, lambda words: "christmas" in words)
    assert "king quilt" in str(items) and "christmas" not in str(items)


def test_a_page_with_dearer_orders_need_not_sell_as_often() -> None:
    def page(path: str, visits: int, cvr: float, orders: int, revenue: float) -> dict[str, Any]:
        return {
            "path": path, "page_type": "Collection", "sessions": visits, "conversion_rate": cvr,
            "bounce_rate": 50.0, "added_to_cart_rate": 4.0, "orders": orders, "revenue": revenue,
        }  # fmt: skip

    by_device = [{"sessions": 40000, "conversion_rate": 3.0, "bounce_rate": 45.0}]

    def fixes(*pages: dict[str, Any]) -> dict[str, dict[str, Any]]:
        landing = {"pages": list(pages), "by_device": by_device}
        items = recommendations._landing_items(landing, 3.0, 75.0, "before")
        return {i["key"]: i for i in items}

    # quilt orders are worth $150, twice the usual $75: 1.5 of 100 is fair, not 3
    quilts = page("/collections/quilts", 5000, 1.2, 60, 9000.0)
    got = fixes(quilts, page("/products/taupe-quilt", 500, 0.5, 2, 300.0))
    assert got["landing_fix:/collections/quilts"]["impact"] == pytest.approx(5000 * 0.003 * 150)
    assert "1.50% is fair" in got["landing_fix:/collections/quilts"]["impact_formula"]
    assert got["landing_fix:/products/taupe-quilt"]["impact"] == pytest.approx(500 * 0.01 * 150)
    assert got["landing_fix:/collections/quilts"]["measure"]["goal"] != "2.10%"
    enough = {**quilts, "conversion_rate": 1.6}
    assert fixes(enough) == {}  # sells enough for its price, also when ads pay for its visits
    ads = [{"name": "A", "link_url": "https://x.test/collections/quilts", "spend": 900.0,
            "lpv": 3000, "purchases": 1, "value": 1.0}]  # fmt: skip
    values = recommendations.order_values([enough], 75.0)
    assert ads_landing.join(ads, [enough], 3.0, 75.0, values)[0]["verdict"] == "ok"
    assert ads_landing.join(ads, [enough], 3.0, 75.0)[0]["verdict"] == "fix_page"
    # under 20 orders a page's own average order is not known yet
    few = fixes(page("/collections/quilts", 5000, 1.2, 19, 9000.0))
    assert few["landing_fix:/collections/quilts"]["impact"] == pytest.approx(5000 * 0.018 * 75)


def test_private_orders_and_nameless_payments_are_left_out() -> None:
    row = {
        "product_id": 1, "category": "Other", "views": 700, "add_to_cart_rate": 0.0,
        "conversion_rate": 0.0, "category_rate": 3.3, "price": 45.0, "left_on_table": 1036.0,
    }  # fmt: skip
    names = ["Order for Angela", "Custom order - Lee", "Made to Order Runner"]
    fix = [{**row, "product_id": i, "name": n} for i, n in enumerate(names)]
    items = recommendations.leaky_items({"fix_first": fix, "days": 28})
    assert [i["key"] for i in items] == ["product_leaky:2"]
    assert items[0]["evidence"] == "700 views, nobody buys. Similar products: 3.3 of 100."
    bad = {"attempts": 80, "failed_attempts": 9, "success_rate": 88.0}
    pay = {"success_rate": 97.0, "methods": [{**bad, "label": "None"}, {**bad, "label": "paypal"}]}
    paid = recommendations._payment_items(pay, 80.0)
    assert [r["key"] for r in paid] == ["payment_method:paypal"]


def test_ideas_say_only_what_was_seen_on_that_store() -> None:
    ridhi = str(playbook.items(brand="ridhi", aov=80.0, cvr=3.0))
    cpc = str(playbook.items(brand="cpc", aov=80.0, cvr=3.0))
    assert "3-10 days" in ridhi and "Ridhi customer rating" in ridhi
    for words in ("Ridhi", "3-10 days", "2,215", "quilt page", "$98"):
        assert words not in cpc
    assert len(playbook.items(brand="cpc", aov=80.0, cvr=3.0)) == 7

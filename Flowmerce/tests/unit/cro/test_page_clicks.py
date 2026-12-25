"""CRO > Page clicks (page_clicks.py, owner 14 Dec 2026): product pages' add-to-cart clicks per view
against their own kind, listing pages' product pages opened per 100 views, the 95% ranges, phone
against computer, what a weak page costs, and the reads behind them. No network: GA4, Shopify and
the product list are faked."""

from __future__ import annotations

import re
import threading
from datetime import date, datetime
from typing import Any

import pytest

from flowmerce.modules.cro import conversion, shopify
from flowmerce.modules.cro import page_clicks as pc
from flowmerce.modules.cro.products import ViewsError

W = (date(2026, 11, 15), date(2026, 12, 12))


@pytest.fixture(autouse=True)
def _clean() -> Any:
    pc.clear_cache()
    conversion.clear_cache()
    yield
    pc.clear_cache()
    conversion.clear_cache()


def ga4(rows: list[tuple[list[str], list[float]]]) -> dict[str, Any]:
    return {
        "rowCount": len(rows),
        "rows": [
            {
                "dimensionValues": [{"value": d} for d in dims],
                "metricValues": [{"value": str(v)} for v in vals],
            }
            for dims, vals in rows
        ],
    }


# ------------------------------------------------------------------------------ the days
def test_the_days_are_the_28_ga4_has_finished() -> None:
    assert pc.window(date(2026, 12, 14)) == W
    # the last day of a leap February, across the month end
    assert pc.window(date(2028, 3, 1)) == (date(2028, 2, 1), date(2028, 2, 28))
    assert pc.window(date(2027, 1, 1)) == (date(2026, 12, 3), date(2026, 12, 30))


# ----------------------------------------------------------------------------- the pages
@pytest.mark.parametrize(
    ("page", "kind"),
    [
        ("/", "home"),
        ("/products/ruby-stripe", "product"),
        ("/products/", None),
        ("/products/a/b", None),
        ("/collections/quilts", "collection"),
        ("/collections/quilts/products/x", None),  # same_page makes this /products/x first
        ("/pages/about", "page"),
        ("/search", "search"),
        ("/blogs/news/care", None),
        ("/cart", None),
        ("/checkouts/cn/abc", None),
    ],
)
def test_kind_of(page: str, kind: str | None) -> None:
    assert pc.kind_of(page) == kind


def test_listing_pages_are_named_once_however_reached() -> None:
    assert pc.listing_page("https://shop.com/collections/Quilts/?page=2&utm_source=fb") == (
        "/collections/quilts"
    )
    assert pc.listing_page("/en-us/collections/quilts") == "/collections/quilts"
    assert pc.listing_page("https://shop.com/") == "/"
    assert pc.listing_page("https://shop.com/search?q=quilt") == "/search"
    assert pc.listing_page("https://shop.com/products/x") is None
    assert pc.listing_page("https://shop.com/collections/q/products/x") is None


# ------------------------------------------------------------------------------ the ranges
def test_wilson_range() -> None:
    assert pc.wilson(0, 0) == (0.0, 0.0)
    lo, hi = pc.wilson(10, 100)
    assert lo == pytest.approx(0.0552, abs=1e-4) and hi == pytest.approx(0.1744, abs=1e-4)
    lo, hi = pc.wilson(0, 100)
    assert lo == 0.0 and hi == pytest.approx(0.0370, abs=1e-4)
    assert pc.wilson(120, 100) == pc.wilson(100, 100)  # more clicks than views: capped
    assert pc.wilson(100, 100)[1] == pytest.approx(1.0)


def test_count_range() -> None:
    assert pc.count_range(5, 0) == (0.0, 0.0)
    lo, hi = pc.count_range(100, 200)
    assert lo == pytest.approx(0.402, abs=1e-3) and hi == pytest.approx(0.598, abs=1e-3)
    lo, hi = pc.count_range(0, 100)  # no opens is not "exactly 0"
    assert lo == 0.0 and hi == pytest.approx(0.0196)
    assert pc.count_range(300, 200)[0] > 1  # more opens than views is possible


def test_verdict_needs_the_whole_range_on_one_side() -> None:
    assert pc.verdict(0.03, 0.0799, 0.08) == "below"
    assert pc.verdict(0.03, 0.08, 0.08) == "usual"  # touching is not below
    assert pc.verdict(0.0801, 0.12, 0.08) == "above"
    assert pc.verdict(0.08, 0.12, 0.08) == "usual"
    assert pc.verdict(0.0, 0.01, None) == "usual"


def test_phone_against_computer() -> None:
    views = {"desktop": 1000.0, "mobile": 4000.0}
    lower = pc.device_rates({"desktop": 100.0, "mobile": 200.0}, views, share=True)
    assert lower["phone"] == "lower"
    assert lower["desktop"] == {"views": 1000, "rate": 10.0, "lo": 8.3, "hi": 12.0}
    assert lower["mobile"]["rate"] == 5.0
    same = pc.device_rates({"desktop": 100.0, "mobile": 380.0}, views, share=True)
    assert same["phone"] == "same"
    higher = pc.device_rates({"desktop": 50.0, "mobile": 400.0}, views, share=True)
    assert higher["phone"] == "higher"
    few = pc.device_rates(
        {"desktop": 30.0, "mobile": 0.0}, {"desktop": 299.0, "mobile": 4000.0}, True
    )
    assert few["phone"] == "too_few"
    phone_few = pc.device_rates(
        {"desktop": 300.0, "mobile": 0.0}, {"desktop": 4000.0, "mobile": 299.0}, True
    )
    assert phone_few["phone"] == "too_few"  # the phone side alone too small
    edge = pc.device_rates(
        {"desktop": 30.0, "mobile": 0.0}, {"desktop": 300.0, "mobile": 300.0}, True
    )
    assert edge["phone"] == "lower"  # 300 a side is enough
    opens = pc.device_rates({"desktop": 300.0, "mobile": 2400.0}, views, share=False)
    assert opens["mobile"]["rate"] == 60.0 and opens["phone"] == "higher"
    nothing = pc.device_rates({}, {}, share=True)
    assert nothing["desktop"]["rate"] is None and nothing["phone"] == "too_few"


# ---------------------------------------------------------------------------- the products
def test_product_pages_are_one_page_however_reached() -> None:
    got = pc.product_counts(
        ga4(
            [
                (["/products/ruby", "desktop"], [100, 10]),
                (["/collections/linens/products/ruby", "mobile"], [200, 8]),
                (["/en-us/products/Ruby/", "mobile"], [50, 2]),
                (["/collections/linens", "mobile"], [999, 99]),  # not a product page
                (["/products/sage", "tablet"], [30, 3]),
            ]
        )
    )
    assert set(got) == {"ruby", "sage"}
    assert got["ruby"]["all"] == {"views": 350.0, "carts": 20.0}
    assert got["ruby"]["mobile"] == {"views": 250.0, "carts": 10.0}
    assert got["sage"]["all"] == {"views": 30.0, "carts": 3.0}  # tablets count in all


def sides(views: float, carts: float, phone_share: float = 0.8) -> dict[str, dict[str, float]]:
    pv, pcarts = views * phone_share, carts * phone_share
    return {
        "all": {"views": views, "carts": carts},
        "mobile": {"views": pv, "carts": pcarts},
        "desktop": {"views": views - pv, "carts": carts - pcarts},
    }


CATALOG: dict[int, dict[str, Any]] = {
    1: {"title": "Ruby Stripe Tablecloth", "handle": "ruby", "product_type": "", "price": 60.0},
    2: {"title": "Sage Scallop Tablecloth", "handle": "sage", "product_type": "", "price": 64.0},
    3: {"title": "Rust Square Tablecloth", "handle": "rust", "product_type": "", "price": 70.0},
    4: {"title": "Indigo Quilt", "handle": "indigo-quilt", "product_type": "", "price": 140.0},
    5: {"title": "Rose Quilt", "handle": "rose-quilt", "product_type": "", "price": 150.0},
    6: {"title": "Mughal Quilt", "handle": "mughal-quilt", "product_type": "", "price": 160.0},
    7: {"title": "Tiny Quilt", "handle": "tiny-quilt", "product_type": "", "price": 90.0},
    8: {"title": "Lone Apron", "handle": "apron", "product_type": "Apron", "price": 20.0},
}
COUNTS = {
    "ruby": sides(2000, 160),  # 8.0
    "sage": sides(2000, 160),  # 8.0
    "rust": sides(2000, 60),  # 3.0: clearly below tablecloths
    "indigo-quilt": sides(1000, 44),  # 4.4: below the store, but usual for a quilt
    "rose-quilt": sides(1000, 45),
    "mughal-quilt": sides(1000, 46),
    "tiny-quilt": sides(99, 0),  # one view short of a verdict
    "apron": sides(500, 100),  # 20.0, the only apron: compared with all products
    "gone": sides(700, 7),  # not in our product list
}


def test_a_quilt_is_compared_with_quilts_not_the_store() -> None:
    d = pc.judge_products(COUNTS, CATALOG, 0.4)
    by = {p["title"]: p for p in d["fix"] + d["best"]}
    assert "Indigo Quilt" not in by  # 4.4 against the other quilts' 4.3: usual
    rust = by["Rust Square Tablecloth"]
    assert rust["verdict"] == "below" and rust["compared_with"] == "Tablecloths"
    # against the other tablecloths, itself left out: (160+160) / 4000
    assert rust["yardstick"] == 8.0
    assert rust["rate"] == 3.0 and rust["hi"] < rust["yardstick"]
    # missed = 2000 x (0.08 - 0.03) = 100 add-to-carts, x 0.4 orders each x $70
    assert rust["missed_carts"] == 100
    assert rust["lost_cents"] == 280_000
    assert d["lost_cents"] == rust["lost_cents"]


def test_small_kinds_and_small_pages() -> None:
    d = pc.judge_products(COUNTS, CATALOG, 0.4)
    apron = next(p for p in d["best"] if p["title"] == "Lone Apron")
    assert apron["compared_with"] == "all products" and apron["verdict"] == "above"
    store = (160 + 160 + 60 + 44 + 45 + 46 + 0) / (6000 + 3000 + 99)  # the apron left out
    assert apron["yardstick"] == round(store * 100, 1)
    assert apron["gain_carts"] == round(500 * (0.2 - store))
    assert d["judged"] == 7 and d["too_few"] == 1
    quilts = next(k for k in d["kinds"] if k["category"] == "Quilts")
    assert quilts["views"] == 3099 and quilts["judged"] == 3  # the tiny quilt counts in its kind
    assert d["unknown_views"] == 700
    assert d["views"] == 9599  # the page not in our list is left out of the figures
    assert d["judged_views_share"] == pytest.approx((9599 - 99) / 9599 * 100, abs=0.05)


def test_a_handle_in_capitals_still_matches() -> None:
    # GA4's paths come lower case (same_page); our product list may keep a capital
    catalog = {1: {"title": "Ruby Stripe Tablecloth", "handle": "Ruby-Stripe", "price": 60.0}}
    d = pc.judge_products({"ruby-stripe": sides(500, 40)}, catalog, 0.4)
    assert d["views"] == 500 and d["unknown_views"] == 0


def test_exactly_100_views_is_judged() -> None:
    counts = {**COUNTS, "tiny-quilt": sides(100, 0)}
    d = pc.judge_products(counts, CATALOG, 0.4)
    assert d["judged"] == 8 and d["too_few"] == 0
    assert "Tiny Quilt" in [p["title"] for p in d["fix"]]


def test_no_shopify_ratio_means_no_money() -> None:
    d = pc.judge_products(COUNTS, CATALOG, None)
    assert d["fix"][0]["lost_cents"] is None and d["lost_cents"] is None
    assert d["fix"][0]["missed_carts"] == 100


def test_fix_first_is_the_most_money_first() -> None:
    counts = {
        "ruby": sides(5000, 400),
        "sage": sides(5000, 400),
        "rust": sides(3000, 120),  # 4.0, $70
        "indigo-quilt": sides(1000, 45),
        "rose-quilt": sides(1000, 45),
        "mughal-quilt": sides(1000, 45),
    }
    catalog = {**CATALOG, 2: {**CATALOG[2], "price": 300.0}}
    counts["sage"] = sides(2500, 100)  # 4.0, $300: fewer misses but more money
    d = pc.judge_products(counts, catalog, 0.5)
    assert [p["title"] for p in d["fix"][:2]] == [
        "Sage Scallop Tablecloth",
        "Rust Square Tablecloth",
    ]


def test_orders_per_cart() -> None:
    got = pc.orders_per_cart([{"added_to_cart_rate": 0.05, "conversion_rate": 0.02}])
    assert got == pytest.approx(0.4)
    assert pc.orders_per_cart([{"added_to_cart_rate": 0, "conversion_rate": 0.02}]) is None
    assert pc.orders_per_cart([]) is None
    assert pc.orders_per_cart([{"added_to_cart_rate": 0.01, "conversion_rate": 0.02}]) == 1.0


# ---------------------------------------------------------------------------- the listings
def test_collections_against_collections() -> None:
    views = {
        "/collections/all": {"all": 2000.0, "desktop": 400.0, "mobile": 1500.0},
        "/collections/quilts": {"all": 6000.0, "desktop": 1000.0, "mobile": 4800.0},
        "/collections/small": {"all": 99.0, "mobile": 99.0},  # no verdict, still in the average
        "/": {"all": 1000.0},
        "/search": {"all": 500.0},
        "/pages/about": {"all": 150.0},
    }
    opens = {
        "/collections/all": {"all": 340.0},
        "/collections/quilts": {"all": 3300.0},
        "/collections/small": {"all": 60.0},
        "/": {"all": 2000.0},
        "/search": {"all": 10.0},
    }
    d = pc.judge_listings(views, opens, {"desktop": 400.0, "mobile": 2900.0})
    yard = 3700 / 8099
    assert d["collection_per_100"] == round(yard * 100, 1)
    assert d["collections_judged"] == 2 and d["collections_too_few"] == 1
    worst = d["fix"][0]
    assert worst["page"] == "/collections/all" and worst["per_100"] == 17.0
    others = (3300 + 60) / (6000 + 99)  # the other collections, itself left out
    assert worst["missed_opens"] == round(2000 * others - 340)
    assert [p["page"] for p in d["best"]] == ["/collections/quilts"]
    assert d["home"]["per_100"] == 200.0 and d["home"]["verdict"] == "usual"  # shown, not judged
    assert d["search"]["verdict"] == "usual"
    assert [p["page"] for p in d["own_pages"]] == ["/pages/about"]
    assert d["own_pages"][0]["opens"] == 0
    assert d["collection_devices"]["desktop"]["views"] == 1400
    assert d["collection_devices"]["mobile"]["rate"] == round(2900 / 6399 * 100, 1)


def test_page_counts_and_devices() -> None:
    got = pc.page_counts(
        ga4(
            [
                (["https://shop.com/collections/q?page=2"], [10]),
                (["https://shop.com/collections/q"], [5]),
                (["https://shop.com/products/x"], [99]),
            ]
        ),
        pc.listing_page,
    )
    assert got == {"/collections/q": {"all": 15.0}}
    split = pc.page_counts(
        ga4([(["/collections/q", "mobile"], [7]), (["/collections/q/", "desktop"], [3])]),
        pc.listing_page,
    )
    assert split == {"/collections/q": {"all": 10.0, "mobile": 7.0, "desktop": 3.0}}
    assert pc.device_counts(ga4([(["mobile"], [4]), (["Mobile"], [1]), ([""], [2])])) == {
        "mobile": 5.0,
        "other": 2.0,
    }


# ---------------------------------------------------------------------------- the reads
def test_the_reads_ask_for_us_visitors_and_the_right_pages() -> None:
    b = pc.bodies(W, "shop.com")
    assert b["opens"]["dimensions"] == [{"name": "pageReferrer"}]
    for body in b.values():
        assert body["dateRanges"] == [{"startDate": "2026-11-15", "endDate": "2026-12-12"}]
        text = str(body["dimensionFilter"])
        assert "'country'" in text and "United States" in text
    opens = b["opens"]["dimensionFilter"]["andGroup"]["expressions"]
    referrer = next(e for e in opens if e["filter"]["fieldName"] == "pageReferrer")
    pattern = re.compile(referrer["filter"]["stringFilter"]["value"])
    for ok in (
        "https://shop.com/",
        "https://shop.com/collections/quilts?page=2&utm_source=fb",
        "https://shop.com/en-us/collections/quilts/",
        "https://shop.com/search?q=quilt",
        "https://shop.com/pages/about",
    ):
        assert pattern.fullmatch(ok), ok
    for no in (
        "https://shop.com/products/x",
        "https://shop.com/collections/q/products/x",
        "https://other.com/collections/q",
        "https://shopxcom/",
    ):
        assert not pattern.fullmatch(no), no
    col = b["collection_opens"]["dimensionFilter"]["andGroup"]["expressions"][-1]
    col_pattern = re.compile(col["filter"]["stringFilter"]["value"])
    assert col_pattern.fullmatch("https://shop.com/collections/q?filter=red")
    assert not col_pattern.fullmatch("https://shop.com/")
    listing = re.compile(pc.LISTING_PATHS)
    assert listing.fullmatch("/collections/q/") and not listing.fullmatch("/collections/q/x")


def test_our_address_with_or_without_www_or_myshopify() -> None:
    for host in ("shop.com", "www.shop.com", "WWW.Shop.com"):
        opens = pc.bodies(W, host)["opens"]["dimensionFilter"]["andGroup"]["expressions"]
        value = next(e for e in opens if e["filter"]["fieldName"] == "pageReferrer")
        pattern = re.compile(value["filter"]["stringFilter"]["value"])
        for ok in (
            "https://shop.com/collections/q",
            "https://www.shop.com/collections/q",
            "https://ridhi-home.myshopify.com/collections/q",
        ):
            assert pattern.fullmatch(ok), (host, ok)
        assert not pattern.fullmatch("https://evil-shop.com/collections/q")
    empty = pc.bodies(W, "")["opens"]["dimensionFilter"]["andGroup"]["expressions"][-1]
    assert re.compile(empty["filter"]["stringFilter"]["value"]).fullmatch(
        "https://x.myshopify.com/"
    )


def test_every_read_has_a_fixed_order() -> None:
    for body in pc.bodies(W, "shop.com").values():
        assert body["orderBys"] == [{"dimension": {"dimensionName": body["dimensions"][0]["name"]}}]


def test_a_market_homepage_is_the_homepage() -> None:
    assert pc.listing_page("https://shop.com/en-us/") == "/"
    assert pc.listing_page("/en-us") == "/"
    assert pc.listing_page("/en/") == "/"
    assert pc.listing_page("/blogs/") is None


def counting_post(total: int, calls: list[int], lock: threading.Lock) -> Any:
    def post(body: dict[str, Any]) -> dict[str, Any]:
        with lock:
            calls.append(body["offset"])
        n = max(0, min(body["limit"], total - body["offset"]))
        return {"rowCount": total, "rows": [{"dimensionValues": [], "metricValues": []}] * n}

    return post


def test_read_all_reads_every_page_once() -> None:
    calls: list[int] = []
    got, cut = pc.read_all(counting_post(25_000, calls, threading.Lock()), {})
    assert sorted(calls) == [0, 10_000, 20_000] and len(got["rows"]) == 25_000 and not cut
    calls.clear()
    pc.read_all(counting_post(25_000, calls, threading.Lock()), {}, pages=2)
    assert sorted(calls) == [0, 10_000, 20_000]
    calls.clear()
    got, _ = pc.read_all(counting_post(300, calls, threading.Lock()), {})
    assert calls == [0] and len(got["rows"]) == 300
    calls.clear()
    pc.read_all(counting_post(10_000, calls, threading.Lock()), {})
    assert calls == [0]  # exactly one page: no empty second request


def test_read_all_stops_at_the_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pc, "MAX_ROWS", 20_000)
    calls: list[int] = []
    got, cut = pc.read_all(counting_post(35_000, calls, threading.Lock()), {})
    assert sorted(calls) == [0, 10_000] and cut


# ------------------------------------------------------------------------------- the view
def fake_ga4(fail: set[str] | None = None) -> Any:
    def post(body: dict[str, Any]) -> dict[str, Any]:
        dims = [d["name"] for d in body["dimensions"]]
        name = (
            "products"
            if "addToCarts" in str(body["metrics"])
            else "opens"
            if dims == ["pageReferrer"]
            else "collection_opens"
            if dims == ["deviceCategory"]
            else "listings"
        )
        if name in (fail or set()):
            raise RuntimeError(f"{name} timed out")
        rows = {
            "products": [
                ([f"/products/{h}", "mobile"], [s["all"]["views"], s["all"]["carts"]])
                for h, s in COUNTS.items()
            ],
            "listings": [(["/collections/q", "mobile"], [500]), (["/", "desktop"], [300])],
            "opens": [(["https://shop.com/collections/q?page=2"], [200])],
            "collection_opens": [(["mobile"], [200])],
        }[name]
        answer = ga4(rows)
        if body.get("offset", 0) >= len(rows):  # past the last row GA4 sends none
            answer["rows"] = []
        return answer

    return post


def shopify_cart(rate: float = 0.05, bought: float = 0.02, fail: bool = False) -> Any:
    def gql(_q: str, v: dict[str, Any] | None = None) -> dict[str, Any]:
        if fail:
            return {"shopifyqlQuery": {"parseErrors": ["throttled"], "tableData": None}}
        rows = [{"sessions": 1000, "added_to_cart_rate": rate, "conversion_rate": bought}]
        return {"shopifyqlQuery": {"parseErrors": None, "tableData": {"columns": [], "rows": rows}}}

    return gql


def test_build_puts_it_together() -> None:
    d = pc.build("RBP", "shop.com", W, fake_ga4(), lambda: CATALOG, shopify_cart())
    assert d["notes"] == {} and d["cut_off"] == []
    assert d["products"]["orders_per_cart"] == 40.0
    assert d["products"]["fix"][0]["title"] == "Rust Square Tablecloth"
    assert d["listings"]["collection_per_100"] == 40.0
    assert d["listings"]["home"] is not None and d["listings"]["home"]["per_100"] == 0.0


def test_a_failed_read_leaves_its_part_out_and_says_so(caplog: pytest.LogCaptureFixture) -> None:
    d = pc.build("RBP", "shop.com", W, fake_ga4({"opens"}), lambda: CATALOG, shopify_cart())
    assert d["listings"] is None and d["products"] is not None
    assert "opens timed out" in d["notes"]["ga4"] and "GA4 opens not read" in caplog.text
    conversion.clear_cache()  # the answer above is kept; a new read now fails
    d = pc.build("RBP", "shop.com", W, fake_ga4(), lambda: CATALOG, shopify_cart(fail=True))
    assert d["products"]["lost_cents"] is None and "money is not shown" in d["notes"]["shopify"]

    def no_catalog() -> dict[int, dict[str, Any]]:
        raise shopify.AnalyticsError("not_found", "no product table")

    d = pc.build("RBP", "shop.com", W, fake_ga4(), no_catalog, shopify_cart())
    assert d["products"] is None and "product list" in d["notes"]["catalog"]
    assert d["listings"] is not None


def test_no_opens_from_any_collection_is_a_note() -> None:
    inner = fake_ga4()

    def post(body: dict[str, Any]) -> dict[str, Any]:
        answer = inner(body)
        if body["dimensions"] == [{"name": "pageReferrer"}] or body["dimensions"] == [
            {"name": "deviceCategory"}
        ]:
            answer = ga4([])
        return answer

    d = pc.build("RBP", "shop.com", W, post, lambda: CATALOG, shopify_cart())
    assert d["listings"] is not None and "another web address" in d["notes"]["ga4"]
    assert "shop.com" in d["notes"]["ga4"]


def test_for_tab_keeps_one_answer_a_day(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    inner = fake_ga4()

    def post(body: dict[str, Any]) -> dict[str, Any]:
        calls.append(str(body["dimensions"]))
        return inner(body)

    monkeypatch.setattr(pc, "_ga4_post", lambda store: post)
    monkeypatch.setattr(pc.data, "product_catalog", lambda store: CATALOG)
    monkeypatch.setattr(
        pc,
        "run",
        lambda store, query, gql=None: [{"added_to_cart_rate": 0.05, "conversion_rate": 0.02}],
    )
    now = datetime(2026, 12, 14, 9, 0)
    first = pc.for_tab("ridhi", now)
    assert first["from"] == "2026-11-15" and first["to"] == "2026-12-12"
    # four reads; the long one (opens) asks for its first two pages at once
    assert len(calls) == 5 and first["products"] is not None
    again = pc.for_tab("ridhi", now)
    assert len(calls) == 5 and again["products"] == first["products"]
    pc.for_tab("ridhi", datetime(2026, 12, 15, 0, 1))  # a new day: new days, read again
    assert len(calls) == 10


def test_for_tab_does_not_keep_an_answer_with_a_note(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    inner = fake_ga4({"opens"})

    def post(body: dict[str, Any]) -> dict[str, Any]:
        calls.append("x")
        return inner(body)

    monkeypatch.setattr(pc, "_ga4_post", lambda store: post)
    monkeypatch.setattr(pc.data, "product_catalog", lambda store: CATALOG)
    monkeypatch.setattr(pc, "run", lambda store, query, gql=None: [])
    clock = [1000.0]
    monkeypatch.setattr(pc.time, "monotonic", lambda: clock[0])
    now = datetime(2026, 12, 14, 9, 0)
    assert "ga4" in pc.for_tab("ridhi", now)["notes"]
    n = len(calls)
    clock[0] += pc.NOTE_KEEP_SECONDS - 1
    assert "ga4" in pc.for_tab("ridhi", now)["notes"]
    assert len(calls) == n  # a lasting failure is not read again at every opening
    clock[0] += 2
    pc.for_tab("ridhi", now)
    assert len(calls) > n  # but tried again after a while


def test_for_tab_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    d = pc.for_tab("nobody", datetime(2026, 12, 14))
    assert d["products"] is None and "nobody" in d["notes"]["ga4"]

    def not_set_up(store: str) -> Any:
        raise ViewsError("not_configured", "GA4 is not set up for this store.")

    monkeypatch.setattr(pc, "_ga4_post", not_set_up)
    d = pc.for_tab("ridhi", datetime(2026, 12, 14))
    assert d["notes"]["ga4"] == "GA4 is not set up for this store." and d["listings"] is None


# ----------------------------------------------------------------- any dates (owner, 25 Dec 2026)
@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """GA4, Shopify and the product list faked; the list holds every GA4 body asked."""
    asked: list[dict[str, Any]] = []
    inner = fake_ga4()

    def post(body: dict[str, Any]) -> dict[str, Any]:
        asked.append(body)
        return inner(body)

    monkeypatch.setattr(pc, "_ga4_post", lambda store: post)
    monkeypatch.setattr(pc.data, "product_catalog", lambda store: CATALOG)
    monkeypatch.setattr(
        pc,
        "run",
        lambda store, query, gql=None: [{"added_to_cart_rate": 0.05, "conversion_rate": 0.02}],
    )
    pc.clear_cache()
    return asked


NOW = datetime(2026, 12, 14, 9, 0)
PICKED = (date(2026, 12, 1), date(2026, 12, 7))


def test_picked_days_are_read_judged_and_kept(live: list[dict[str, Any]]) -> None:
    d = pc.for_tab("ridhi", NOW, days=PICKED)
    assert (d["from"], d["to"], d["days"]) == ("2026-12-01", "2026-12-07", 7)
    assert d["products"]["fix"] and d["listings"] and d["notes"] == {}
    assert all(
        b["dateRanges"] == [{"startDate": "2026-12-01", "endDate": "2026-12-07"}] for b in live
    )
    n = len(live)
    assert pc.for_tab("ridhi", NOW, days=PICKED) == d and len(live) == n
    assert pc.for_tab("ridhi", NOW)["days"] == 28 and len(live) > n  # the opening view is its own


def test_the_days_compared_with_are_plain_rates(live: list[dict[str, Any]]) -> None:
    shown = pc.for_tab("ridhi", NOW, days=PICKED)
    d = pc.before("ridhi", PICKED)
    assert (d["from"], d["to"]) == ("2026-12-01", "2026-12-07")
    assert d["products"]["rate"] == shown["products"]["rate"]
    assert d["products"]["lost_cents"] == shown["products"]["lost_cents"]
    weak = shown["products"]["fix"][0]
    assert d["products"]["pages"][weak["handle"].lower()] == weak["rate"]
    kind = shown["products"]["kinds"][0]
    assert d["products"]["kinds"][kind["category"]] == kind["rate"]
    assert d["listings"]["collection_per_100"] == 40.0
    assert d["listings"]["pages"] == {"/collections/q": 40.0, "/": 0.0}
    assert "fix" not in d["products"] and "verdict" not in str(d)


def test_a_page_with_few_views_before_has_no_rate_before(
    live: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pc, "MIN_VIEWS", 301)
    d = pc.before("ridhi", PICKED)
    assert d["listings"]["pages"] == {"/collections/q": 40.0}
    few = [h for h, s in COUNTS.items() if s["all"]["views"] < 301]
    assert few and not set(few) & set(d["products"]["pages"])
    pc.clear_cache()
    monkeypatch.setattr(pc, "MIN_VIEWS", 10**9)
    assert pc.before("ridhi", PICKED)["products"]["kinds"] == {}  # nor has a kind with few views


def test_compared_days_ga4_cannot_answer_for_say_so(monkeypatch: pytest.MonkeyPatch) -> None:
    def not_set_up(store: str) -> Any:
        raise ViewsError("not_configured", "GA4 is not set up for this store.")

    monkeypatch.setattr(pc, "_ga4_post", not_set_up)
    pc.clear_cache()
    d = pc.before("ridhi", PICKED)
    assert d["products"] is None and d["notes"] == {"ga4": "GA4 is not set up for this store."}
    pc.clear_cache()


def days_of(monkeypatch: pytest.MonkeyPatch, **kw: Any) -> Any:
    from flowmerce.modules.cro import service

    monkeypatch.setattr(service, "_today", lambda tz, now: date(2026, 12, 25))
    _store, cur, base = service._clicks_days("ridhi", service.RangeQuery(**kw))
    return [tuple(d.isoformat()[5:] for d in w) if w else None for w in (cur, base)]


def test_the_days_end_when_ga4_has_finished_them(monkeypatch: pytest.MonkeyPatch) -> None:
    assert days_of(monkeypatch) == [("11-26", "12-23"), ("10-29", "11-25")]
    assert days_of(monkeypatch, frm="2026-12-20", to="2026-12-23") == [
        ("12-20", "12-23"),
        ("12-16", "12-19"),
    ]
    # yesterday is not finished: it is left out, and the comparison loses its last day too
    assert days_of(monkeypatch, frm="2026-12-21", to="2026-12-24") == [
        ("12-21", "12-23"),
        ("12-17", "12-19"),
    ]
    assert days_of(monkeypatch, frm="2026-12-20", to="2026-12-23", compare="none")[1] is None


def test_days_page_clicks_cannot_show_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    from flowmerce.modules.cro import service

    with pytest.raises(service.InputError, match="up to 23 Dec 2026"):
        days_of(monkeypatch, frm="2026-12-24", to="2026-12-24")
    with pytest.raises(service.InputError, match="at most 92 days"):
        days_of(monkeypatch, frm="2026-09-22", to="2026-12-23")
    assert days_of(monkeypatch, frm="2026-09-23", to="2026-12-23")[0] == ("09-23", "12-23")


def test_the_kept_opening_view_does_not_wait_for_other_dates(live: list[dict[str, Any]]) -> None:
    opening = pc.for_tab("ridhi", NOW)
    got: list[Any] = []
    with pc._locks["RBP"]:  # someone else's dates are being read
        person = threading.Thread(target=lambda: got.append(pc.for_tab("ridhi", NOW)))
        person.start()
        person.join(5)
        assert got == [opening]


def test_the_days_compared_with_skip_the_report_they_do_not_show(
    live: list[dict[str, Any]],
) -> None:
    pc.for_tab("ridhi", NOW, days=PICKED)
    shown = len(live)
    pc.before("ridhi", PICKED)
    assert len(live) - shown == shown - 1

"""Blog revenue (owner, 7 Dec 2026): Shopify orders whose customer visited a blog article before buying.

Shopify is replaced by a fake reader; the orders below are made up."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.db import all_rows, run
from flowmerce.modules.seo.integrations import shopify
from flowmerce.modules.seo.integrations.status import status_of
from flowmerce.modules.seo.services import analytics, blog_orders, workflow
from flowmerce.modules.seo.services.articles import create_article
from flowmerce.modules.seo.util import add_days, today

STORE = "https://www.ridhiblockprint.com"
GUIDE = f"{STORE}/blogs/news/tablecloth-size-guide"
PRODUCT = f"{STORE}/products/indigo-tablecloth"
NEW_YORK = "America/New_York"


# ---------------- helpers ----------------

def order(oid, first=None, later=(), amount="100.00", created="2026-12-01T15:00:00Z", cancelled=None, journey=True, test=False):
    """A Shopify order the way the order query returns it."""
    summary = {"firstVisit": {"landingPage": first} if first else None,
               "moments": {"nodes": [{"landingPage": p} for p in ([first] if first else []) + list(later)]}} if journey else None
    return {"legacyResourceId": oid, "createdAt": created, "cancelledAt": cancelled, "test": test,
            "currentTotalPriceSet": {"shopMoney": {"amount": amount, "currencyCode": "USD"}},
            "customerJourneySummary": summary}


def reader(*orders, zone=NEW_YORK, truncated=False):
    def read(_brand, _since):
        out = shopify.OrderListing(orders)
        out.timezone, out.truncated = zone, truncated
        return out
    return read


def utc(moment):
    return datetime.fromisoformat(moment).replace(tzinfo=timezone.utc)


def live_article(title, url=GUIDE):
    """A Flowmerce article that is live at the given address (the guide's by default)."""
    a = create_article(None, "ridhi", {"title": title})
    run("UPDATE articles SET live_url = ?, shopify_published = 1, published_at = '2026-10-01' WHERE id = ?", url, a["id"])
    return a


def remove_article(a):
    run("DELETE FROM article_revisions WHERE article_id = ?", a["id"])
    run("DELETE FROM articles WHERE id = ?", a["id"])


def stored(brand="ridhi"):
    return {r["order_id"]: r for r in all_rows("SELECT * FROM blog_orders WHERE brand_id = ?", brand)}


@pytest.fixture
def switched_on(monkeypatch):
    monkeypatch.setattr(config, "seo_blog_orders", True)
    yield
    run("DELETE FROM blog_orders")
    run("DELETE FROM integration_status WHERE key = ?", blog_orders.STATUS_KEY)


# ---------------- which orders count ----------------

def test_an_order_that_first_arrived_on_a_blog_article_is_kept_with_its_money(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(order(1, first=GUIDE, amount="129.50")))
    row = stored()["1"]
    assert row["blog_path"] == "/blogs/news/tablecloth-size-guide"
    assert row["arrived_on_blog"] == 1 and row["amount_cents"] == 12950 and row["currency"] == "USD"


def test_a_blog_read_on_a_later_visit_counts_but_not_as_first_arrival(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(order(2, first=PRODUCT, later=[GUIDE])))
    row = stored()["2"]
    assert row["blog_path"] == "/blogs/news/tablecloth-size-guide" and row["arrived_on_blog"] == 0


def test_orders_with_no_blog_visit_or_no_journey_are_not_kept(switched_on):
    details = blog_orders.sync_blog_orders("ridhi", reader(order(3, first=PRODUCT), order(4, journey=False)))
    assert stored() == {}
    assert details["orders"] == 2 and details["blogOrders"] == 0 and details["withoutFirstPage"] == 1


@pytest.mark.parametrize("url", [f"{STORE}/blogs/news", f"{STORE}/blogs/news/", f"{STORE}/blogs/news/tagged/linen",
                                 f"{STORE}/blogs/news/tagged/linen/page-2", f"{STORE}/blogs/news/a/comments", PRODUCT, None])
def test_index_tag_and_other_pages_are_not_articles(url):
    assert blog_orders.article_path(url) is None


def test_an_article_under_a_market_prefix_is_credited_to_the_article_itself():
    for url in (f"{STORE}/en-ca/blogs/news/tablecloth-size-guide", f"{STORE}/fr/blogs/news/tablecloth-size-guide"):
        assert blog_orders.article_path(url) == "/blogs/news/tablecloth-size-guide"


def test_link_variants_of_one_article_give_the_same_path():
    for url in (GUIDE, f"{GUIDE}/", f"{GUIDE}?utm_source=pinterest", "http://ridhiblockprint.com/blogs/news/tablecloth-size-guide"):
        assert blog_orders.first_blog_page({"firstVisit": {"landingPage": url}, "moments": {"nodes": []}})[0] == "/blogs/news/tablecloth-size-guide"


def test_a_fully_refunded_order_does_not_count_and_a_refund_later_removes_it(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(order(30, first=GUIDE, amount="0.00"), order(31, first=GUIDE, amount="40.00")))
    assert set(stored()) == {"31"}
    blog_orders.sync_blog_orders("ridhi", reader(order(31, first=GUIDE, amount="0.00")))
    assert stored() == {}


def test_an_unreadable_amount_is_left_out_and_counted(switched_on, caplog):
    details = blog_orders.sync_blog_orders("ridhi", reader(order(32, first=GUIDE, amount="n/a")))
    assert stored() == {} and details["unreadableAmount"] == 1
    assert "Blog order 32" in caplog.text


def test_test_and_cancelled_orders_are_not_kept(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(order(5, first=GUIDE, test=True), order(6, first=GUIDE, cancelled="2026-12-02T00:00:00Z")))
    assert stored() == {}


# ---------------- money and dates ----------------

@pytest.mark.parametrize("amount, cents", [("19.99", 1999), ("12.345", 1235), ("0.00", 0), ("0", 0), ("1000", 100000), (None, None), ("n/a", None)])
def test_amounts_become_whole_cents_rounded_once(amount, cents):
    assert blog_orders.to_cents(amount) == cents


@pytest.mark.parametrize("created, day", [
    ("2026-12-01T04:59:59Z", "2026-11-30"),   # 23:59:59 in New York: still the day before
    ("2026-12-01T05:00:00Z", "2026-12-01"),   # midnight in New York
    ("2026-12-01T03:30:00Z", "2026-11-30"),   # last day of the month, evening in New York
    ("2026-03-08T07:30:00Z", "2026-03-08"),   # the morning the clocks go forward
])
def test_the_order_day_is_the_stores_own_date(created, day):
    assert blog_orders.business_day(created, ZoneInfo(NEW_YORK)) == day


def test_an_unknown_store_time_zone_falls_back_to_utc(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(order(7, first=GUIDE, created="2026-12-01T02:00:00Z"), zone="Not/AZone"))
    assert stored()["7"]["order_day"] == "2026-12-01"


# ---------------- safe to repeat ----------------

def test_reading_the_same_orders_twice_gives_the_same_rows(switched_on):
    read = reader(order(8, first=GUIDE, amount="50.00"), order(9, first=PRODUCT, later=[GUIDE], amount="70.00"))
    blog_orders.sync_blog_orders("ridhi", read)
    first = {k: {**v, "synced_at": None} for k, v in stored().items()}
    blog_orders.sync_blog_orders("ridhi", read)
    assert {k: {**v, "synced_at": None} for k, v in stored().items()} == first


def test_a_refund_or_cancellation_on_a_later_read_updates_the_stored_order(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(order(10, first=GUIDE, amount="80.00"), order(11, first=GUIDE)))
    blog_orders.sync_blog_orders("ridhi", reader(order(10, first=GUIDE, amount="30.00"), order(11, first=GUIDE, cancelled="2026-12-03T00:00:00Z")))
    rows = stored()
    assert rows["10"]["amount_cents"] == 3000 and "11" not in rows


# ---------------- the switch, failures and the read window ----------------

def test_nothing_is_read_while_the_switch_is_off(monkeypatch):
    monkeypatch.setattr(config, "seo_blog_orders", False)
    with pytest.raises(RuntimeError, match="switched off"):
        blog_orders.sync_blog_orders("ridhi", reader(order(12, first=GUIDE)))
    assert stored() == {}


def test_a_failed_read_is_recorded_and_keeps_the_stored_orders(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(order(13, first=GUIDE)))

    def broken(_b, _s):
        raise RuntimeError("Shopify 503")
    with pytest.raises(RuntimeError):
        blog_orders.sync_blog_orders("ridhi", broken)
    st = status_of(blog_orders.STATUS_KEY, "ridhi")
    assert st["status"] == "error" and "503" in st["last_error"] and st["last_success_at"]
    assert "13" in stored()


def test_the_first_read_covers_60_days_and_later_reads_start_a_day_before_the_last_good_one(switched_on):
    day = today()
    assert blog_orders.read_since("ridhi", day) == add_days(day, -60)
    blog_orders.sync_blog_orders("ridhi", reader(), today=day)
    assert blog_orders.read_since("ridhi", day) == add_days(day, -1)
    later = add_days(day, 100)                       # a long gap: never further back than Shopify allows
    assert blog_orders.read_since("ridhi", later) == add_days(later, -60)


def test_a_read_cut_short_at_the_page_limit_keeps_its_orders_but_does_not_move_the_next_start(switched_on):
    day = today()
    blog_orders.sync_blog_orders("ridhi", reader(), today=add_days(day, -10))
    start = blog_orders.read_since("ridhi", day)
    with pytest.raises(RuntimeError, match="page limit"):
        blog_orders.sync_blog_orders("ridhi", reader(order(40, first=GUIDE), truncated=True), today=day)
    assert "40" in stored() and status_of(blog_orders.STATUS_KEY, "ridhi")["status"] == "error"
    assert blog_orders.read_since("ridhi", day) == start


def test_the_six_hour_refresh_leaves_blog_orders_out_while_the_switch_is_off(monkeypatch):
    called = []
    monkeypatch.setattr(config, "seo_blog_orders", False)
    monkeypatch.setattr(workflow, "sync_shopify", lambda b: None)
    monkeypatch.setattr(workflow, "gsc_configured", lambda b: False)
    monkeypatch.setattr(workflow, "ga4_configured", lambda b: False)
    monkeypatch.setattr(workflow, "sync_blog_orders", lambda b: called.append(b))
    out = workflow._performance_tracking("ridhi")
    assert called == [] and out["status"] == "succeeded" and "Blog" not in out["message"]
    monkeypatch.setattr(config, "seo_blog_orders", True)
    out = workflow._performance_tracking("ridhi")
    assert called == ["ridhi"] and "Blog orders ✓" in out["message"]


def test_the_order_query_reads_every_page_from_the_given_day_with_the_store_time_zone(monkeypatch):
    pages = {None: ("c1", True, [{"legacyResourceId": 1}]), "c1": ("c2", True, [{"legacyResourceId": 2}]), "c2": (None, False, [{"legacyResourceId": 3}])}
    seen = []

    def fake_gql(_b, query, variables):
        seen.append(variables)
        cursor, more, nodes = pages[variables["after"]]
        return {"shop": {"ianaTimezone": NEW_YORK}, "orders": {"nodes": nodes, "pageInfo": {"hasNextPage": more, "endCursor": cursor}}}
    monkeypatch.setattr(shopify, "_gql", fake_gql)
    out = shopify.list_orders_with_journey(config.brands["ridhi"], "2026-11-01")
    assert [o["legacyResourceId"] for o in out] == [1, 2, 3] and out.timezone == NEW_YORK and out.truncated is False
    assert all(v["q"] == "updated_at:>=2026-11-01" for v in seen)


def test_the_order_query_says_when_it_stopped_at_the_page_limit(monkeypatch):
    monkeypatch.setattr(shopify, "ORDER_PAGES", 2)
    monkeypatch.setattr(shopify, "_gql", lambda _b, _q, v: {"shop": {"ianaTimezone": "UTC"},
                        "orders": {"nodes": [{}], "pageInfo": {"hasNextPage": True, "endCursor": "next"}}})
    out = shopify.list_orders_with_journey(config.brands["ridhi"], "2026-11-01")
    assert len(out) == 2 and out.truncated is True


# ---------------- figures for the screens ----------------

def test_no_figure_before_the_first_good_read(switched_on):
    assert blog_orders.revenue(["ridhi"]) is None
    assert blog_orders.by_article("ridhi", "2026-11-01", "2026-11-30") is None


def test_a_good_read_with_no_blog_orders_shows_zero_not_nothing(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(order(14, first=PRODUCT)))
    r = blog_orders.revenue(["ridhi"], utc("2026-11-30T20:00:00"))
    assert r["orders"] == 0 and r["cents"] == 0 and r["topArticle"] is None


def test_the_window_includes_its_first_and_last_day_only(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(
        order(15, first=GUIDE, amount="10.00", created="2026-11-01T12:00:00Z"),    # first day
        order(16, first=GUIDE, amount="20.00", created="2026-11-30T12:00:00Z"),    # last day
        order(17, first=GUIDE, amount="40.00", created="2026-10-31T12:00:00Z"),    # the day before
        order(18, first=GUIDE, amount="80.00", created="2026-12-01T12:00:00Z")))   # the day after
    r = blog_orders.revenue(["ridhi"], utc("2026-12-01T04:59:00"))    # 23:59 on 30 Nov in New York
    assert (r["from"], r["to"]) == ("2026-11-01", "2026-11-30")
    assert r["orders"] == 2 and r["cents"] == 3000
    r = blog_orders.revenue(["ridhi"], utc("2026-12-01T05:00:00"))    # midnight in New York: the window moves a day
    assert (r["from"], r["to"]) == ("2026-11-02", "2026-12-01")
    assert r["orders"] == 2 and r["cents"] == 10000


def test_both_brands_are_added_and_the_top_article_earned_most(switched_on):
    other = "https://www.cottonprintclub.com/blogs/blogs/christmas-table"
    blog_orders.sync_blog_orders("ridhi", reader(order(19, first=GUIDE, amount="60.00"), order(20, first=PRODUCT, later=[GUIDE], amount="5.00")))
    blog_orders.sync_blog_orders("cpc", reader(order(21, first=other, amount="90.00")))
    r = blog_orders.revenue(["ridhi", "cpc"], utc("2026-12-15T12:00:00"))
    assert r["orders"] == 3 and r["cents"] == 15500 and r["arrivedOrders"] == 2
    assert r["topArticle"]["brand"] == "cpc" and r["topArticle"]["path"] == "/blogs/blogs/christmas-table"


def test_the_top_article_is_named_from_flowmerce_when_it_is_there(switched_on):
    a = live_article("BOT Tablecloth size guide")
    try:
        blog_orders.sync_blog_orders("ridhi", reader(order(22, first=GUIDE)))
        top = blog_orders.revenue(["ridhi"], utc("2026-12-15T12:00:00"))["topArticle"]
        assert top["id"] == a["id"] and top["title"] == "BOT Tablecloth size guide"
    finally:
        remove_article(a)


def test_the_article_table_shows_orders_and_revenue_per_article(switched_on):
    a = live_article("BOT Table guide")
    try:
        before = analytics.article_performance("ridhi", "2026-11-01", "2026-12-31")
        row = next(r for r in before["rows"] if r["id"] == a["id"])
        assert row["orders"] is None and row["revenueCents"] is None and before["ordersMeasured"] is False
        blog_orders.sync_blog_orders("ridhi", reader(order(23, first=GUIDE, amount="45.00"), order(24, first=PRODUCT, later=[GUIDE], amount="5.00")))
        row = next(r for r in analytics.article_performance("ridhi", "2026-11-01", "2026-12-31")["rows"] if r["id"] == a["id"])
        assert row["orders"] == 2 and row["revenueCents"] == 5000
    finally:
        remove_article(a)


def test_each_brands_share_the_30_days_before_and_the_money_per_day(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(
        order(30, first=GUIDE, amount="10.00", created="2026-11-01T12:00:00Z"),    # first day of the window
        order(31, first=GUIDE, amount="20.00", created="2026-11-30T12:00:00Z"),    # last day
        order(32, first=GUIDE, amount="5.00", created="2026-11-30T13:00:00Z"),     # same day: added
        order(33, first=GUIDE, amount="40.00", created="2026-10-31T12:00:00Z"),    # last day before
        order(34, first=GUIDE, amount="80.00", created="2026-10-02T12:00:00Z"),    # first day before
        order(35, first=GUIDE, amount="160.00", created="2026-10-01T12:00:00Z")))  # older: in neither
    blog_orders.sync_blog_orders("cpc", reader(order(36, first=GUIDE, amount="1.00", created="2026-11-30T19:00:00Z"), zone="America/Phoenix"))
    r = blog_orders.revenue(["ridhi", "cpc"], utc("2026-12-01T04:59:00"))     # 30 Nov in both stores
    assert r["byBrand"] == {"ridhi": {"orders": 3, "cents": 3500}, "cpc": {"orders": 1, "cents": 100}}
    assert r["previous"] == {"orders": 2, "cents": 12000}
    assert len(r["daily"]) == 30 and r["daily"][0] == 1000 and r["daily"][29] == 2600 and sum(r["daily"]) == r["cents"]


def test_a_brand_with_no_orders_shows_zero_days_and_zero_before(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(order(37, first=PRODUCT)))
    r = blog_orders.revenue(["ridhi"], utc("2026-11-30T20:00:00"))
    assert r["daily"] == [0] * 30 and r["previous"] == {"orders": 0, "cents": 0} and r["byBrand"]["ridhi"]["cents"] == 0


def test_the_revenue_card_gives_each_articles_share_for_the_top_articles(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(order(38, first=GUIDE, amount="70.00", created="2026-11-20T12:00:00Z"),
                                                 order(39, first=PRODUCT, later=[GUIDE], amount="5.00", created="2026-11-21T12:00:00Z"),
                                                 order(40, first=GUIDE, amount="9.00", created="2026-10-20T12:00:00Z")))   # before the window
    r = blog_orders.revenue(["ridhi", "cpc"], utc("2026-11-30T20:00:00"))
    assert r["byArticle"] == {"ridhi": {"/blogs/news/tablecloth-size-guide": {"orders": 2, "cents": 7500}}}


def test_the_top_articles_rank_by_money_before_clicks_and_take_their_orders_from_the_revenue_card(monkeypatch):
    seller, popular = live_article("BOT Sells", f"{STORE}/blogs/news/sells"), live_article("BOT Popular", f"{STORE}/blogs/news/popular")
    try:
        searches(("/blogs/news/popular", "2001-03-10", 50), ("/blogs/news/sells", "2001-03-10", 2))
        sold = {"ridhi": {"/blogs/news/sells": {"orders": 1, "cents": 7000}}}
        top = analytics.top_articles(["ridhi"], "2001-03-01", "2001-03-30", sold)
        mine = [t for t in top if t["id"] in (seller["id"], popular["id"])]
        assert [t["id"] for t in mine] == [seller["id"], popular["id"]]
        assert (mine[0]["orders"], mine[0]["revenueCents"]) == (1, 7000) and (mine[1]["orders"], mine[1]["revenueCents"]) == (0, 0)
        unmeasured = next(t for t in analytics.top_articles(["ridhi"], "2001-03-01", "2001-03-30", {}) if t["id"] == popular["id"])
        assert unmeasured["orders"] is None and unmeasured["revenueCents"] is None
    finally:
        run("DELETE FROM gsc_page_daily WHERE date LIKE '2001-%'")
        remove_article(seller)
        remove_article(popular)


def searches(*rows):
    """Search Console rows (page, day, clicks) from the live API, each shown 10 times per click."""
    for page, day, clicks in rows:
        run("""INSERT INTO gsc_page_daily (brand_id, date, page, clicks, impressions, ctr, position, source, source_timestamp, imported_at)
               VALUES ('ridhi', ?, ?, ?, ?, 0.1, 5, 'api', '2001-01-01', '2001-01-01')""", day, page, clicks, clicks * 10)


def visits(*rows):
    """Google Analytics rows (page, day, sessions) from the live API."""
    for page, day, sessions in rows:
        run("""INSERT INTO ga4_page_daily (brand_id, date, page_path, sessions, engaged_sessions, engagement_rate, avg_engagement_seconds, key_events, source, source_timestamp, imported_at)
               VALUES ('ridhi', ?, ?, ?, 0, 0, 0, 0, 'api', '2001-01-01', '2001-01-01')""", day, page, sessions)


def test_clicks_and_visitors_count_each_window_from_its_first_to_its_last_day():
    page = "/blogs/news/a"
    try:     # window 1-30 March 2001; the 30 days before are 30 Jan - 28 Feb
        searches((page, "2001-01-29", 1000), (page, "2001-01-30", 1), (page, "2001-02-28", 2),
                 (page, "2001-03-01", 10), (page, "2001-03-30", 20), (page, "2001-03-31", 1000))
        visits((page, "2001-01-29", 1000), (page, "2001-01-30", 3), (page, "2001-02-28", 4),
               (page, "2001-03-01", 30), (page, "2001-03-30", 40), (page, "2001-03-31", 1000))
        t = analytics._traffic("ridhi", "2001-03-01", "2001-03-30")
        assert t == {"clicks": 30, "clicksBefore": 3, "impressions": 300, "sessions": 70, "sessionsBefore": 7}
    finally:
        run("DELETE FROM gsc_page_daily WHERE date LIKE '2001-%'")
        run("DELETE FROM ga4_page_daily WHERE date LIKE '2001-%'")


def test_a_source_with_no_rows_is_not_measured_rather_than_zero():
    assert analytics._traffic("ridhi", "1990-03-01", "1990-03-30") == {"clicks": None, "clicksBefore": None, "impressions": None, "sessions": None, "sessionsBefore": None}


def test_the_results_band_adds_brands_and_leaves_a_brand_without_data_out_of_the_total(monkeypatch):
    figures = {"ridhi": {"clicks": 10, "clicksBefore": 2, "impressions": 500, "sessions": None, "sessionsBefore": None},
               "cpc": {"clicks": 4, "clicksBefore": None, "impressions": 100, "sessions": None, "sessionsBefore": None}}
    monkeypatch.setattr(analytics, "_traffic", lambda b, frm, to: figures[b])
    monkeypatch.setattr(analytics, "_live_articles", lambda b: {"ridhi": 14, "cpc": 0}[b])
    monkeypatch.setattr(analytics, "top_articles", lambda *a: [])
    monkeypatch.setattr(blog_orders, "orders_in_windows", lambda *a: None)
    r = analytics.blog_results(["ridhi", "cpc"], "2026-12-07", {})
    assert r["window"] == {"from": "2026-11-05", "to": "2026-12-04"}       # ends 3 days ago, 30 days long
    assert r["previousWindow"] == {"from": "2026-10-06", "to": "2026-11-04"}
    assert r["totals"] == {"clicks": 14, "clicksBefore": 2, "impressions": 600, "sessions": None, "sessionsBefore": None, "live": 14,
                           "orders": None, "ordersBefore": None, "conversion": None, "conversionBefore": None}
    assert r["brands"]["cpc"]["live"] == 0


# ---------------- blog conversion rate (owner, 7 Dec 2026) ----------------

def test_orders_are_counted_in_the_window_and_the_days_before_from_edge_to_edge(switched_on):
    blog_orders.sync_blog_orders("ridhi", reader(
        order(41, first=GUIDE, created="2026-09-30T16:00:00Z"),     # day before the earlier window: out
        order(42, first=GUIDE, created="2026-10-01T16:00:00Z"),     # first day of the earlier window
        order(43, first=GUIDE, created="2026-10-31T16:00:00Z"),     # last day before the window
        order(44, first=GUIDE, created="2026-11-01T16:00:00Z"),     # first day of the window
        order(45, first=GUIDE, created="2026-11-30T16:00:00Z"),     # last day
        order(46, first=GUIDE, created="2026-12-01T16:00:00Z")))    # after: out
    assert blog_orders.orders_in_windows("ridhi", "2026-10-01", "2026-11-01", "2026-11-30") == {"orders": 2, "ordersBefore": 2}


def test_no_order_figures_before_the_first_good_read(switched_on):
    assert blog_orders.orders_in_windows("ridhi", "2026-10-01", "2026-11-01", "2026-11-30") is None


@pytest.mark.parametrize("orders, sessions, rate", [(9, 4348, 9 / 4348), (0, 500, 0.0), (3, 0, None), (None, 500, None), (3, None, None)])
def test_the_conversion_rate_is_orders_over_visits_and_unknown_without_both(orders, sessions, rate):
    assert analytics.conversion_rate(orders, sessions) == rate


def test_both_brands_rate_leaves_out_a_brand_without_order_data(monkeypatch):
    figures = {"ridhi": {"clicks": 0, "clicksBefore": 0, "impressions": 0, "sessions": 1000, "sessionsBefore": 500},
               "cpc": {"clicks": 0, "clicksBefore": 0, "impressions": 0, "sessions": 9000, "sessionsBefore": 100}}
    orders = {"ridhi": {"orders": 10, "ordersBefore": 1}, "cpc": None}
    monkeypatch.setattr(analytics, "_traffic", lambda b, frm, to: figures[b])
    monkeypatch.setattr(analytics, "_live_articles", lambda b: 0)
    monkeypatch.setattr(analytics, "top_articles", lambda *a: [])
    monkeypatch.setattr(blog_orders, "orders_in_windows", lambda b, *w: orders[b])
    r = analytics.blog_results(["ridhi", "cpc"], "2026-12-07", {})
    assert r["totals"]["conversion"] == 0.01 and r["totals"]["conversionBefore"] == 0.002 and r["totals"]["orders"] == 10
    assert r["brands"]["cpc"]["conversion"] is None and r["brands"]["ridhi"]["conversion"] == 0.01


def test_the_rate_counts_orders_over_the_visitors_days_and_the_30_before(monkeypatch):
    asked = []
    monkeypatch.setattr(analytics, "_traffic", lambda b, frm, to: {"clicks": 0, "clicksBefore": 0, "impressions": 0, "sessions": 1, "sessionsBefore": 1})
    monkeypatch.setattr(analytics, "_live_articles", lambda b: 0)
    monkeypatch.setattr(analytics, "top_articles", lambda *a: [])
    monkeypatch.setattr(blog_orders, "orders_in_windows", lambda *a: asked.append(a))
    analytics.blog_results(["ridhi"], "2026-12-07", {})
    assert asked == [("ridhi", "2026-10-06", "2026-11-05", "2026-12-04")]

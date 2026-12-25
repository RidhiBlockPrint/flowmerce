"""The Drop points funnel (cro/drop_funnel.py and service.drop_points_page): how Shopify's rows
become each step's rate against our usual and last year, when a step is called worse, which page
comes first, the Seen step, GA4's figures per page, and what happens when a source does not
answer. No network: Shopify, Ads, Search and GA4 are faked.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import data, drop_cards, drop_funnel, service
from flowmerce.modules.cro.drop_funnel import Trio, Windows
from flowmerce.modules.cro.shopify import AnalyticsError

WEEK = (date(2026, 12, 1), date(2026, 12, 7))
W = drop_funnel.windows(WEEK)


def visit_row(path: str, sessions: int, **kw: Any) -> dict[str, Any]:
    """One Shopify row: a landing page's visits on one device, split by product view."""
    return {
        "landing_page_path": path,
        "landing_page_type": kw.get("page_type", "Product"),
        "session_viewed_product": kw.get("viewed", True),
        "session_device_type": kw.get("device", "mobile"),
        "sessions": str(sessions),
        "sessions_with_cart_additions": str(kw.get("cart", 0)),
        "sessions_that_reached_checkout": str(kw.get("checkout", 0)),
        "sessions_that_completed_checkout": str(kw.get("bought", 0)),
    }


def counts(visits: int, viewed: int, cart: int, checkout: int, bought: int) -> dict[str, int]:
    return {
        "visits": visits,
        "viewed_product": viewed,
        "added_to_cart": cart,
        "reached_checkout": checkout,
        "completed_checkout": bought,
    }


# ----------------------------------------------------------------------------- windows
def test_usual_is_the_28_days_before_and_last_year_keeps_the_weekdays() -> None:
    assert W.usual == (date(2026, 11, 3), date(2026, 11, 30))
    assert W.last_year == (date(2025, 12, 2), date(2025, 12, 8))
    assert W.last_year[0].weekday() == WEEK[0].weekday()


def test_a_range_starting_on_the_first_of_march_takes_all_of_february_as_usual() -> None:
    w = drop_funnel.windows((date(2027, 3, 1), date(2027, 3, 1)))
    assert w.usual == (date(2027, 2, 1), date(2027, 2, 28))


# ----------------------------------------------------------------------------- counting
def test_a_visit_that_went_further_counts_at_every_step_before() -> None:
    rows = [
        visit_row("/collections/quilts", 100, viewed=False, cart=4, checkout=6, bought=2),
        visit_row("/collections/quilts", 50, viewed=True, cart=10, checkout=5, bought=3),
    ]
    page = (drop_funnel.page_counts(rows, "all") or {})["/collections/quilts"]
    # quick-add or "Buy it now" without a product view: 6 reached checkout, so 6 viewed and 6 carted
    assert page["viewed_product"] == 6 + 50
    assert page["added_to_cart"] == 6 + 10
    assert page["reached_checkout"] == 6 + 5
    assert page["completed_checkout"] == 2 + 3


def test_one_device_or_every_device_added_up() -> None:
    rows = [visit_row("/p", 40, device="mobile"), visit_row("/p", 10, device="Desktop")]
    assert (drop_funnel.page_counts(rows, "mobile") or {})["/p"]["visits"] == 40
    assert (drop_funnel.page_counts(rows, "desktop") or {})["/p"]["visits"] == 10
    assert (drop_funnel.page_counts(rows, "all") or {})["/p"]["visits"] == 50


def test_spellings_of_one_page_are_added_up_and_totals_rows_skipped() -> None:
    rows = [
        visit_row("/products/x/", 5),
        visit_row("/products/x?variant=1", 7),
        {"landing_page_path": None, "sessions": "999"},
    ]
    assert drop_funnel.page_counts(rows, "all") == {
        "/products/x": {"page_type": "Product", **counts(12, 12, 0, 0, 0)}
    }


def test_a_comparison_shopify_did_not_answer_stays_none() -> None:
    assert drop_funnel.page_counts(None, "all") is None
    assert drop_funnel.store_counts(None, "all") is None


def test_store_counts_skip_the_totals_row() -> None:
    rows = [visit_row("x", 30, cart=3), {"session_device_type": None, "sessions": "500"}]
    assert drop_funnel.store_counts(rows, "all") == counts(30, 30, 3, 0, 0)


# ----------------------------------------------------------------------------- judging a step
def test_too_little_below_30_at_the_step_before_in_either_period() -> None:
    assert drop_funnel.verdict((0, 29), (50, 1000)) == "too_little"
    assert drop_funnel.verdict((0, 30), (50, 29)) == "too_little"
    assert drop_funnel.verdict((0, 30), (500, 1000)) == "worse"


def test_a_clear_drop_is_worse_a_small_one_usual_a_clear_rise_better() -> None:
    assert drop_funnel.verdict((50, 1000), (100, 1000)) == "worse"
    assert drop_funnel.verdict((95, 1000), (100, 1000)) == "usual"
    assert drop_funnel.verdict((150, 1000), (100, 1000)) == "better"


def test_nothing_passed_in_either_period_is_usual_not_a_crash() -> None:
    assert drop_funnel.verdict((0, 100), (0, 100)) == "usual"
    assert drop_funnel.verdict((100, 100), (100, 100)) == "usual"


def test_a_worse_step_says_how_many_it_lost_against_the_usual_rate() -> None:
    t = Trio(counts(1000, 500, 25, 0, 0), counts(4000, 2000, 200, 0, 0), None)
    card = drop_funnel.step_card(("viewed_product", "added_to_cart"), t)
    assert (card["rate"], card["usual_rate"], card["state"]) == (5.0, 10.0, "worse")
    assert card["lost"] == 25  # 10% of 500 = 50 expected, 25 happened
    assert card["last_year_rate"] is None


def test_a_usual_step_gives_no_lost_figure() -> None:
    t = Trio(counts(1000, 500, 49, 0, 0), counts(4000, 2000, 200, 0, 0), None)
    card = drop_funnel.step_card(("viewed_product", "added_to_cart"), t)
    assert (card["state"], card["lost"]) == ("usual", None)


def test_without_our_usual_the_step_is_not_judged() -> None:
    t = Trio(counts(1000, 500, 25, 0, 0), None, None)
    card = drop_funnel.step_card(("viewed_product", "added_to_cart"), t)
    assert (card["state"], card["usual_rate"], card["lost"]) == ("no_usual", None, None)


def test_last_year_needs_30_at_the_step_before() -> None:
    t29 = Trio(counts(100, 50, 5, 0, 0), None, counts(100, 29, 3, 0, 0))
    t30 = Trio(counts(100, 50, 5, 0, 0), None, counts(100, 30, 3, 0, 0))
    step = ("viewed_product", "added_to_cart")
    assert drop_funnel.step_card(step, t29)["last_year_rate"] is None
    assert drop_funnel.step_card(step, t30)["last_year_rate"] == 10.0


def test_the_worst_step_is_the_one_furthest_below_its_usual() -> None:
    steps = [
        {"key": "a", "state": "worse", "rate": 8.0, "usual_rate": 10.0},
        {"key": "b", "state": "worse", "rate": 50.0, "usual_rate": 70.0},
        {"key": "c", "state": "usual", "rate": 1.0, "usual_rate": 10.0},
    ]
    assert drop_funnel.worst_step(steps) == "b"
    assert drop_funnel.worst_step(steps[2:]) is None


def test_visits_per_day_against_the_usual_and_last_year() -> None:
    t = Trio(counts(700, 0, 0, 0, 0), counts(2800, 0, 0, 0, 0), counts(0, 0, 0, 0, 0))
    assert drop_funnel.visits_card(t, W) == {
        "count": 700,
        "per_day": 100.0,
        "usual_per_day": 100.0,
        "last_year_per_day": None,
    }


# ----------------------------------------------------------------------------- seen
def test_seen_gives_click_rates_of_impressions_to_two_decimals() -> None:
    now = {"impressions": 30000, "lpv": 1000}
    usual = {"impressions": 120000, "lpv": 6000}
    card = drop_funnel.seen_card({}, {"now": now, "usual": usual, "last_year": None})
    assert card["search"] is None  # no search impressions now
    ads = card["ads"]
    assert (ads["rate"], ads["usual_rate"], ads["state"]) == (3.33, 5.0, "worse")
    assert ads["lost"] == 500  # 5% of 30,000 = 1,500 expected, 1,000 came
    assert ads["before"] == 30000


def test_a_source_with_zero_impressions_now_shows_nothing() -> None:
    card = drop_funnel.seen_card({"now": {"impressions": 0, "clicks": 0}}, {"now": None})
    assert card == {"search": None, "ads": None}


# ----------------------------------------------------------------------------- the answer
def sources(pages_now: dict[str, Any], pages_usual: dict[str, Any] | None) -> drop_funnel.Sources:
    store = counts(5000, 2500, 250, 150, 100)
    return drop_funnel.Sources(
        pages={"now": pages_now, "usual": pages_usual, "last_year": {}},
        store={"now": store, "usual": store, "last_year": None},
        search={
            "now": {"/blogs/a": {"clicks": 10, "impressions": 900}},
            "usual": None,
            "last_year": None,
        },
        ads={
            "now": {"/p/busy": {"lpv": 50, "impressions": 2000}},
            "usual": None,
            "last_year": None,
        },
    )


def page(visits: int, bought: int) -> dict[str, Any]:
    return {"page_type": "Product", **counts(visits, visits, bought * 3, bought * 2, bought)}


def test_pages_worst_first_by_orders_lost_and_quiet_pages_left_out() -> None:
    now = {
        "/p/busy": page(1000, 10),
        "/p/bad": page(400, 0),
        "/p/new": page(3000, 30),  # the busiest, but new: no usual to lose against
        "/p/edge": page(100, 1),
        "/p/tiny": page(99, 0),
    }
    usual = {"/p/busy": page(4000, 40), "/p/bad": page(1600, 32), "/p/edge": page(400, 4)}
    d = drop_funnel.build(sources(now, usual), W, "all")
    assert [r["path"] for r in d["pages"]] == ["/p/bad", "/p/busy", "/p/edge", "/p/new"]
    assert [r["orders_lost"] for r in d["pages"]] == [8, 0, 0, None]
    assert (d["min_visits"], d["left_out"]) == (100, 1)  # /p/tiny has 99 visits in a week


def test_a_page_selling_more_than_usual_has_negative_orders_lost() -> None:
    assert drop_funnel.orders_lost(counts(100, 0, 0, 0, 5), counts(400, 0, 0, 0, 4), 100) == -4
    assert drop_funnel.orders_lost(counts(100, 0, 0, 0, 5), counts(99, 0, 0, 0, 4), 100) is None


def test_seen_is_added_up_for_the_store_and_given_per_page() -> None:
    d = drop_funnel.build(sources({"/p/busy": page(1000, 10)}, {}), W, "all")
    assert d["store"]["seen"]["search"]["before"] == 900
    assert d["store"]["seen"]["ads"]["count"] == 50
    assert d["pages"][0]["seen"]["ads"]["before"] == 2000
    assert d["pages"][0]["seen"]["search"] is None


def test_one_device_has_no_seen_step_because_impressions_are_not_split_by_device() -> None:
    d = drop_funnel.build(sources({"/p/busy": page(1000, 10)}, {}), W, "mobile")
    assert "seen" not in d["store"] and "seen" not in d["pages"][0]
    assert "seen_read" not in d


def test_seen_read_tells_not_read_and_nothing_stored_apart_from_figures() -> None:
    rows = {"/blogs/a": {"clicks": 0, "impressions": 0}}
    assert drop_funnel.seen_read({"now": None, "usual": {}, "last_year": {}}) == "not_read"
    assert drop_funnel.seen_read({"now": {}, "usual": rows, "last_year": None}) == "none_stored"
    # rows with no showings still count as read: the card then says no showings, not "not read"
    assert drop_funnel.seen_read({"now": rows, "usual": rows, "last_year": rows}) == "read"
    # only the range itself decides: a failed usual or last year does not make the source unread
    assert drop_funnel.seen_read({"now": rows, "usual": None, "last_year": None}) == "read"
    assert drop_funnel.seen_read({}) == "not_read"


def test_the_answer_says_which_seen_source_was_read() -> None:
    src = sources({"/p/busy": page(1000, 10)}, {})
    d = drop_funnel.build(src, W, "all")
    assert d["seen_read"] == {"search": "read", "ads": "read"}
    blank = drop_funnel.Sources(
        pages=src.pages,
        store=src.store,
        search={"now": {}, "usual": {}, "last_year": {}},
        ads={"now": None, "usual": None, "last_year": None},
    )
    d = drop_funnel.build(blank, W, "all")
    assert d["seen_read"] == {"search": "none_stored", "ads": "not_read"}
    assert d["store"]["seen"] == {"search": None, "ads": None}


def test_without_the_usual_read_every_page_is_unjudged_rather_than_new() -> None:
    d = drop_funnel.build(sources({"/p/busy": page(1000, 10)}, None), W, "all")
    assert {s["state"] for s in d["pages"][0]["steps"]} == {"no_usual"}
    assert d["pages"][0]["orders_lost"] is None


# ----------------------------------------------------------------------------- GA4 per page
def ga4_row(path: str, start: str, sessions: int) -> dict[str, Any]:
    figures = {
        "sessions": sessions,
        "engagedSessions": sessions / 2,
        "userEngagementDuration": sessions * 20,
        "totalUsers": sessions,
        "scrolledUsers": sessions / 4,
    }
    return {"page_path": path, "window_start": start, "metrics": {"Page": figures}}


def test_ga4_days_in_new_york_and_los_angeles_land_on_their_own_dates() -> None:
    rows = [
        ga4_row("/a", "2026-12-01T05:00:00+00:00", 100),  # New York midnight, 1 Dec
        ga4_row("/a", "2026-12-07T08:00:00+00:00", 100),  # Los Angeles midnight, 7 Dec
        ga4_row("/a", "2026-12-08T05:00:00+00:00", 999),  # 8 Dec: after the range
        ga4_row("/a", "2026-11-30T08:00:00+00:00", 999),  # 30 Nov: before it
    ]
    assert drop_funnel.ga4_figures(rows, WEEK)["/a"] == {
        "visits": 200,
        "engaged_pct": 50.0,
        "scrolled_pct": 25.0,
        "seconds_per_visit": 20,
        "days": 2,
        "of_days": 7,
    }


def test_a_ga4_day_east_of_london_starts_the_evening_before_in_utc() -> None:
    rows = [ga4_row("/b", "2026-11-30T18:30:00+00:00", 100)]  # Kolkata midnight: 1 Dec there
    assert drop_funnel.ga4_figures(rows, WEEK)["/b"]["days"] == 1


def test_ga4_with_no_visits_gives_no_rates() -> None:
    got = drop_funnel.ga4_figures([ga4_row("/a", "2026-12-02T05:00:00+00:00", 0)], WEEK)["/a"]
    assert (got["engaged_pct"], got["seconds_per_visit"]) == (None, None)


# ----------------------------------------------------------------------------- the service
@pytest.fixture
def quiet_sources(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """Shopify, Ads, Search and GA4 faked; `state` says what each one answers."""
    empty = service.PageBehaviour([], [])
    state: dict[str, Any] = {
        "average": (drop_cards.AverageOrder(100_000, 10), None),
        "shopify_errors": {},
        "google_reaches": service.GoogleReach(date(2026, 12, 7), known=True),
    }
    data.forget_reads()
    monkeypatch.setattr(service, "store_timezone", lambda store: ZoneInfo("UTC"))

    def shopify(store: str, w: Windows) -> tuple[dict[str, Any], dict[str, str]]:
        rows = {
            f"{kind}_{p}": [visit_row("/p", 500, cart=50, bought=10)]
            for kind in ("pages", "store")
            for p in drop_funnel.PERIODS
        }
        for name in state["shopify_errors"]:
            rows[name] = None
        return rows, dict(state["shopify_errors"])

    def no_ads(brand: str, w: Any) -> dict[str, Any]:
        raise RuntimeError("Meta is not connected")

    monkeypatch.setattr(drop_funnel, "read_shopify", shopify)
    monkeypatch.setattr(service, "_ad_impressions", no_ads)
    monkeypatch.setattr(service, "_search_impressions", lambda brand, w: {})
    monkeypatch.setattr(service, "_search_reaches", lambda store, today: state["google_reaches"])
    monkeypatch.setattr(
        service, "_page_behaviour", lambda run, paths, device: state.get("behaviour", empty)
    )
    monkeypatch.setattr(service, "_average_order", lambda run: state["average"])
    monkeypatch.setattr(service, "_page_speed", lambda run, path: ("poor", None))
    yield state
    data.forget_reads()


RANGE = service.RangeQuery(frm="2026-12-01", to="2026-12-07")


def test_the_page_answers_with_the_comparisons_it_has_and_lists_the_rest(
    quiet_sources: dict[str, Any],
) -> None:
    quiet_sources["shopify_errors"] = {"pages_usual": "Shopify timed out"}
    d = service.drop_points_page("ridhi", RANGE, "all", 0)
    assert set(d["missing"]) == {"usual", "ads", "clarity_votes"}
    assert "Meta is not connected" in d["missing"]["ads"]
    assert d["pages"][0]["ga4"] is None
    assert d["periods"]["usual"] == {"from": "2026-11-03", "to": "2026-11-30"}


def test_a_range_ending_after_googles_newest_day_lists_the_delay(
    quiet_sources: dict[str, Any],
) -> None:
    quiet_sources["google_reaches"] = service.GoogleReach(date(2026, 12, 5), known=True)
    d = service.drop_points_page("ridhi", RANGE, "all", 0)
    assert set(d["missing"]) == {"ads", "search_late", "clarity_votes"}
    assert "5 Dec" in d["missing"]["search_late"]


def test_shopify_not_answering_for_the_range_fails_the_page(quiet_sources: dict[str, Any]) -> None:
    quiet_sources["shopify_errors"] = {"pages_now": "Shopify timed out"}
    with pytest.raises(AnalyticsError):
        service.drop_points_page("ridhi", RANGE, "all", 0)


def test_an_unknown_device_is_refused(quiet_sources: dict[str, Any]) -> None:
    with pytest.raises(service.InputError):
        service.drop_points_page("ridhi", RANGE, "phone", 0)


def test_one_device_does_not_read_impressions(
    quiet_sources: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def must_not_read(brand: str, w: Any) -> dict[str, Any]:
        raise AssertionError("impressions are not split by device: no read")

    monkeypatch.setattr(service, "_search_impressions", must_not_read)
    d = service.drop_points_page("ridhi", RANGE, "mobile", 0)
    assert "ads" not in d["missing"] and "seen" not in d["store"]


def test_show_more_gives_the_next_15_pages(quiet_sources: dict[str, Any]) -> None:
    d = service.drop_points_page("ridhi", RANGE, "all", 15)
    assert (d["offset"], d["page_size"], d["total_pages"], d["pages"]) == (15, 15, 1, [])


# --- The Seen step's sources and GA4's page figures, read through their own helpers ---------


def an_ad(ad_id: str, impressions: int, spend: float = 5.0) -> dict[str, Any]:
    """One Meta ad row as the Ads module keeps it."""
    return {
        "id": ad_id,
        "name": f"Ad {ad_id}",
        "campaign": "Winter",
        "spend": spend,
        "purchases": 0.0,
        "value": 0.0,
        "lpv": 10,
        "impressions": impressions,
    }


def test_meta_impressions_are_added_up_per_landing_page(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two ads linking to one page (different URL spellings) add up; an ad with no spend or no
    saved link does not count."""
    from flowmerce.modules.ads import service as ads_service

    ctx = type("Ctx", (), {"frm": WEEK[0], "to": WEEK[1], "key": "ridhi"})()
    ads = [an_ad("1", 1000), an_ad("2", 500), an_ad("3", 9999, spend=0), an_ad("4", 7777)]
    links = {
        "1": "https://ridhi.example/products/quilt?utm_source=meta",
        "2": "https://www.ridhi.example/products/quilt/",
        "3": "https://ridhi.example/products/quilt",
    }
    monkeypatch.setattr(ads_service, "context", lambda *a, **k: ctx)
    monkeypatch.setattr(ads_service, "_ads", lambda c: (ads, {}, {}))
    monkeypatch.setattr(ads_service.data, "ad_links", lambda key: links)
    pages = service._ad_impressions("ridhi", WEEK)
    assert list(pages) == ["/products/quilt"]
    assert pages["/products/quilt"]["impressions"] == 1500


def test_search_impressions_join_url_spellings_of_one_blog_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from flowmerce.modules.seo.services import analytics

    monkeypatch.delenv("CRO_GSC_PAGE_READ", raising=False)  # blog pages only, whatever .env says
    asked: list[tuple[str, str, str]] = []

    def search_pages(brand: str, frm: str, to: str) -> dict[str, dict[str, int]]:
        asked.append((brand, frm, to))
        return {
            "https://ridhi.example/blogs/news/a": {"clicks": 3, "impressions": 100},
            "https://ridhi.example/blogs/news/a/": {"clicks": 1, "impressions": 50},
            "https://ridhi.example/blogs/news/b": {"clicks": 0, "impressions": 7},
        }

    monkeypatch.setattr(analytics, "search_pages", search_pages)
    pages = service._search_impressions("ridhi", WEEK)
    assert asked == [("ridhi", "2026-12-01", "2026-12-07")]
    assert pages == {
        "/blogs/news/a": {"clicks": 4, "impressions": 150},
        "/blogs/news/b": {"clicks": 0, "impressions": 7},
    }


def test_search_pages_counts_only_the_days_asked() -> None:
    """Stored Search Console rows from the first to the last day; no rows give an empty answer."""
    from flowmerce.modules.seo.db import run
    from flowmerce.modules.seo.services import analytics

    page = "https://ridhi.example/blogs/news/drop"
    rows = [("2001-02-28", 100), ("2001-03-01", 2), ("2001-03-07", 3), ("2001-03-08", 100)]
    try:
        assert analytics.search_pages("ridhi", "2001-03-01", "2001-03-07") == {}
        for day, clicks in rows:
            run(
                """INSERT INTO gsc_page_daily (brand_id, date, page, clicks, impressions, ctr,
                   position, source, source_timestamp, imported_at)
                   VALUES ('ridhi', ?, ?, ?, ?, 0.1, 5, 'api', '2001-01-01', '2001-01-01')""",
                day,
                page,
                clicks,
                clicks * 10,
            )
        got = analytics.search_pages("ridhi", "2001-03-01", "2001-03-07")
        assert got == {page: {"clicks": 5, "impressions": 50}}
    finally:
        run("DELETE FROM gsc_page_daily WHERE date LIKE '2001-%'")


class FakeTable:
    """A cro_behaviour_daily stand-in: hands out `total` rows 1,000 at a time and keeps the asks."""

    def __init__(self, total: int) -> None:
        self.total = total
        self.asks: list[tuple[list[tuple[str, str]], int]] = []

    def select(
        self, table: str, params: list[tuple[str, str]], offset: int = 0, limit: int = 0
    ) -> Any:
        self.asks.append((params, offset))
        n = max(0, min(limit, self.total - offset))
        return type("Page", (), {"rows": [{"n": offset + i} for i in range(n)]})()


def test_ga4_is_read_for_the_pages_shown_around_the_range() -> None:
    """A day either side of the range (GA4 days sit in the property's own zone); a path with a
    quote is left out rather than breaking the ask."""
    table = FakeTable(3)
    ask = drop_funnel.Ga4Ask("store-1", ["/p/a", '/p/"b', "/p/c"], WEEK, "mobile")
    assert len(drop_funnel.read_ga4(table, ask)) == 3  # type: ignore[arg-type]
    params = table.asks[0][0]
    assert ("page_path", 'in.("/p/a","/p/c")') in params
    assert ("window_start", "gte.2026-11-30") in params
    assert ("window_start", "lt.2026-12-09") in params
    assert ("device", "eq.mobile") in params and ("channel", "eq.all") in params


def test_ga4_reads_past_1000_rows_page_by_page() -> None:
    table = FakeTable(2000)
    ask = drop_funnel.Ga4Ask("store-1", ["/p/a"], WEEK, "all")
    assert len(drop_funnel.read_ga4(table, ask)) == 2000  # type: ignore[arg-type]
    assert [offset for _p, offset in table.asks] == [0, 1000, 2000]
    # Paged reads need a unique order: by day alone, rows of one day could repeat or go missing
    # between pages. Day, page address and device are the table's key once source and channel
    # are fixed, oldest first.
    orders = [v for p, _o in table.asks for k, v in p if k == "order"]
    assert orders == ["window_start.asc,page_url.asc,device.asc"] * 3


def test_ga4_with_only_quoted_paths_asks_nothing() -> None:
    table = FakeTable(5)
    ask = drop_funnel.Ga4Ask("store-1", ['/p/"x'], WEEK, "all")
    assert drop_funnel.read_ga4(table, ask) == [] and table.asks == []  # type: ignore[arg-type]


@pytest.fixture
def stored_store(monkeypatch: pytest.MonkeyPatch) -> service._DropRun:
    monkeypatch.setattr(service, "cro_client", lambda: object())
    monkeypatch.setattr(service.data, "store_row", lambda store, c: {"id": "store-1"})
    return service._DropRun({}, {}, None, W, WEEK, "ridhi-store", ZoneInfo("UTC"))  # type: ignore[arg-type]


def test_stored_rows_on_the_old_database_say_why_and_show_nothing(
    monkeypatch: pytest.MonkeyPatch, stored_store: service._DropRun
) -> None:
    monkeypatch.setattr(service, "is_new_db", lambda c: False)
    got = service._page_behaviour(stored_store, ["/p/a"], "all")
    assert got.ga4 == [] and got.clarity == []
    assert got.ga4_why == "GA4 page figures need the new database."
    assert got.clarity_why == "Clarity needs the new database."


def test_one_source_not_answering_leaves_the_other_and_says_why(
    monkeypatch: pytest.MonkeyPatch, stored_store: service._DropRun
) -> None:
    from flowmerce.modules.shipping.supabase import SupabaseError

    def clarity_refuses(c: Any, ask: Any) -> list[dict[str, Any]]:
        raise SupabaseError("failed", "timeout reading cro_behaviour_daily")

    monkeypatch.setattr(service, "is_new_db", lambda c: True)
    monkeypatch.setattr(drop_funnel, "read_ga4", lambda c, ask: [{"page_path": "/p/a"}])
    monkeypatch.setattr(drop_funnel, "read_clarity", clarity_refuses)
    got = service._page_behaviour(stored_store, ["/p/a"], "all")
    assert got.ga4 == [{"page_path": "/p/a"}] and got.ga4_why is None
    assert got.clarity == [] and "timeout reading" in (got.clarity_why or "")


def test_stored_rows_are_asked_from_the_start_of_the_usual_days_to_the_end_of_the_range(
    monkeypatch: pytest.MonkeyPatch, stored_store: service._DropRun
) -> None:
    asked: list[Any] = []
    monkeypatch.setattr(service, "is_new_db", lambda c: True)
    monkeypatch.setattr(drop_funnel, "read_ga4", lambda c, ask: asked.append(ask) or [])
    monkeypatch.setattr(drop_funnel, "read_clarity", lambda c, ask: asked.append(ask) or [])
    service._page_behaviour(stored_store, ["/p/a"], "mobile")
    assert [a.window for a in asked] == [(date(2026, 11, 3), date(2026, 12, 7))] * 2
    assert asked[0].device == "mobile"


def test_no_pages_shown_asks_nothing(stored_store: service._DropRun) -> None:
    got = service._page_behaviour(stored_store, [], "all")
    assert got == service.PageBehaviour([], [])


def test_ga4_figures_reach_the_pages_shown(quiet_sources: dict[str, Any]) -> None:
    quiet_sources["behaviour"] = service.PageBehaviour(
        [ga4_row("/p", "2026-12-02T00:00:00+00:00", 40)], []
    )
    d = service.drop_points_page("ridhi", RANGE, "all", 0)
    assert d["pages"][0]["ga4"]["engaged_pct"] == 50.0


def test_the_why_of_each_page_shown_comes_with_the_page(quiet_sources: dict[str, Any]) -> None:
    d = service.drop_points_page("ridhi", RANGE, "all", 0)
    why = d["pages"][0]["why"]
    assert set(why) == {"verdict", "votes", "money_cents", "cause", "speed"}
    assert set(why["votes"]) == {"shopify", "ga4", "clarity"}


def test_a_page_with_no_average_order_has_no_money_figure(quiet_sources: dict[str, Any]) -> None:
    quiet_sources["average"] = (None, "The money at stake could not be worked out: x")
    d = service.drop_points_page("ridhi", RANGE, "all", 0)
    assert d["pages"][0]["why"]["money_cents"] is None
    assert d["missing"]["money"].startswith("The money at stake")


def test_clarity_with_too_few_days_says_so_under_updates(quiet_sources: dict[str, Any]) -> None:
    d = service.drop_points_page("ridhi", RANGE, "all", 0)
    assert "0 of the 21 days" in d["missing"]["clarity_votes"]


def test_one_page_why_has_the_speed_and_refuses_a_page_not_in_the_list(
    quiet_sources: dict[str, Any],
) -> None:
    got = service.drop_point_why("ridhi", RANGE, "all", "/p")
    assert got["path"] == "/p" and got["why"]["speed"] == "poor"
    with pytest.raises(service.InputError):
        service.drop_point_why("ridhi", RANGE, "all", "/not-a-landing-page")


# --- Phase 4 reads: Clarity rows, average order, biggest ad, page speed ---


def test_clarity_is_read_for_every_device_of_the_pages_shown() -> None:
    table = FakeTable(2)
    ask = drop_funnel.Ga4Ask("store-1", ["/p/a"], WEEK, "mobile")
    assert len(drop_funnel.read_clarity(table, ask)) == 2  # type: ignore[arg-type]
    params = table.asks[0][0]
    assert ("source", "eq.clarity") in params
    assert not any(key == "device" for key, _ in params)  # the card compares devices


def test_the_average_order_comes_from_the_order_copy_over_the_usual_days(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime

    def order(n: int, day: int, total: float, cancelled: bool = False) -> data.Order:
        placed = datetime(2026, 11, day, 12, tzinfo=UTC)
        return data.Order(
            n,
            f"#{n}",
            placed,
            placed if cancelled else None,
            "paid",
            "USD",
            total,
            total,
            0,
            0,
            0,
            0,
        )

    orders = (
        order(1, 5, 60.0),
        order(2, 20, 40.0),
        order(3, 21, 999.0, cancelled=True),  # a cancelled order is not an order
        order(4, 29, 55.5),
        order(5, 2, 1000.0),  # before the usual days
    )
    seen: list[Any] = []

    def snapshot(store: str, since: Any) -> Any:
        seen.append(since)
        return type("Snap", (), {"orders": orders})()

    monkeypatch.setattr(service.data, "snapshot_since", snapshot)
    run = service._DropRun({}, {}, None, W, WEEK, "ridhi-store", ZoneInfo("UTC"))  # type: ignore[arg-type]
    average, why = service._average_order(run)
    assert why is None and average == drop_cards.AverageOrder(15_550, 3)
    assert seen[0].date() == date(2026, 11, 3)
    # compared with last year: still today's average order, so the copy is not read a year back
    last_year = drop_funnel.windows(WEEK, (date(2025, 12, 1), date(2025, 12, 7)))
    run = service._DropRun({}, {}, None, last_year, WEEK, "ridhi-store", ZoneInfo("UTC"))  # type: ignore[arg-type]
    assert service._average_order(run) == (average, None) and seen[1] == seen[0]


def test_no_orders_in_the_usual_days_is_no_average_and_not_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        service.data, "snapshot_since", lambda store, since: type("S", (), {"orders": ()})()
    )
    run = service._DropRun({}, {}, None, W, WEEK, "ridhi-store", ZoneInfo("UTC"))  # type: ignore[arg-type]
    assert service._average_order(run) == (None, None)


def test_an_order_copy_that_cannot_be_read_says_so_and_gives_no_average(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(store: str, since: Any) -> Any:
        raise RuntimeError("order copy is loading")

    monkeypatch.setattr(service.data, "snapshot_since", broken)
    run = service._DropRun({}, {}, None, W, WEEK, "ridhi-store", ZoneInfo("UTC"))  # type: ignore[arg-type]
    average, why = service._average_order(run)
    assert average is None and "money at stake" in (why or "")


def sources_with_ads(ads: dict[str, Any] | None) -> drop_funnel.Sources:
    return drop_funnel.Sources({}, {}, {}, {"now": ads})


def test_the_biggest_ad_is_the_one_with_the_most_landing_page_views() -> None:
    ads = {"/p": {"ads": [{"lpv": 40}, {"lpv": 300}, {"lpv": 9}]}}
    run = service._DropRun({}, {}, sources_with_ads(ads), W, WEEK, "s", ZoneInfo("UTC"))
    assert service._top_ad_visits(run, "/p", "all") == 300
    assert service._top_ad_visits(run, "/other", "all") == 0  # read, and no ad sent anyone there


def test_ad_views_are_not_split_by_device_or_known_when_ads_were_not_read() -> None:
    ads = {"/p": {"ads": [{"lpv": 300}]}}
    run = service._DropRun({}, {}, sources_with_ads(ads), W, WEEK, "s", ZoneInfo("UTC"))
    assert service._top_ad_visits(run, "/p", "mobile") is None
    unread = service._DropRun({}, {}, sources_with_ads(None), W, WEEK, "s", ZoneInfo("UTC"))
    assert service._top_ad_visits(unread, "/p", "all") is None


def speed_row(loads: float, lcp: float | None, inp: float | None) -> list[dict[str, Any]]:
    return [{"page_loads": loads, "lcp_p75_ms": lcp, "inp_p75_ms": inp}]


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        (speed_row(500, 5000, 100), "poor"),  # LCP over 4 s
        (speed_row(500, 1500, 600), "poor"),  # INP over 500 ms
        (speed_row(500, 1500, 100), "good"),
        (speed_row(500, 3000, 100), "good"),  # needs improvement is not poor
        (speed_row(99, 5000, 100), None),  # too few loads to judge
        (speed_row(500, None, None), None),  # nothing measured
        ([], None),
    ],
)
def test_a_pages_mobile_speed_is_poor_good_or_not_known(
    monkeypatch: pytest.MonkeyPatch, rows: list[dict[str, Any]], expected: str | None
) -> None:
    from flowmerce.modules.cro import site_health

    asked: list[str] = []

    def answer(store: str, query: str, gql: Any = None) -> list[dict[str, Any]]:
        asked.append(query)
        return rows

    monkeypatch.setattr(site_health, "run", answer)
    assert site_health.page_speed("s", "/p", WEEK) == expected
    assert "page_path = '/p'" in asked[0] and "device_type = 'Mobile'" in asked[0]


def test_a_path_with_a_quote_is_not_put_into_the_query(monkeypatch: pytest.MonkeyPatch) -> None:
    from flowmerce.modules.cro import site_health

    def must_not_ask(store: str, query: str, gql: Any = None) -> list[dict[str, Any]]:
        raise AssertionError("a quote would end the ShopifyQL string")

    monkeypatch.setattr(site_health, "run", must_not_ask)
    assert site_health.page_speed("s", "/p'; DROP", WEEK) is None


def test_shopify_not_answering_for_the_speed_says_why(monkeypatch: pytest.MonkeyPatch) -> None:
    from flowmerce.modules.cro import site_health

    def refuses(*a: Any, **k: Any) -> Any:
        raise AnalyticsError("shopify_error", "Shopify timed out")

    monkeypatch.setattr(site_health, "page_speed", refuses)
    run = service._DropRun({}, {}, None, W, WEEK, "s", ZoneInfo("UTC"))  # type: ignore[arg-type]
    speed, why = service._page_speed(run, "/p")
    assert speed is None and "mobile speed could not be read" in (why or "")


# --------------------------------------------------------- "Compare to" (owner, 25 Dec 2026)
def test_the_days_picked_to_compare_with_take_the_place_of_normal(
    quiet_sources: dict[str, Any],
) -> None:
    def usual(**kw: Any) -> tuple[bool, str, str]:
        rq = service.RangeQuery(frm="2026-12-01", to="2026-12-07", **kw)
        d = service.drop_points_page("ridhi", rq, "all", 0)
        return d["normal"], d["periods"]["usual"]["from"], d["periods"]["usual"]["to"]

    normal = (True, "2026-11-03", "2026-11-30")
    assert usual() == usual(compare="usual") == usual(compare="none") == normal
    assert usual(compare="previous") == (False, "2026-11-24", "2026-11-30")
    assert usual(compare="previous_year") == (False, "2025-12-01", "2025-12-07")
    assert usual(compare="custom", compare_from="2026-11-10") == (
        False,
        "2026-11-10",
        "2026-11-16",
    )


@pytest.mark.parametrize(
    ("usual", "windows"),
    [
        (("2026-11-03", "2026-11-30"), [("2026-11-03", "2026-12-07")]),
        (("2026-11-22", "2026-11-28"), [("2026-11-22", "2026-12-07")]),  # reads would meet
        (
            ("2026-11-21", "2026-11-27"),
            [("2026-11-21", "2026-11-27"), ("2026-12-01", "2026-12-07")],
        ),
        (
            ("2025-12-01", "2025-12-07"),
            [("2025-12-01", "2025-12-07"), ("2026-12-01", "2026-12-07")],
        ),
        (("2026-11-28", "2026-12-04"), [("2026-11-28", "2026-12-07")]),  # overlapping
    ],
)
def test_stored_behaviour_is_not_read_for_the_days_between(usual: Any, windows: Any) -> None:
    def days(w: Any) -> Any:
        return (date.fromisoformat(w[0]), date.fromisoformat(w[1]))

    got = service._behaviour_windows(days(("2026-12-01", "2026-12-07")), days(usual))
    assert got == [days(w) for w in windows]

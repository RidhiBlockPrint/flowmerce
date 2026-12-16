"""CRO > Page clicks phase 2, "Did the fix work?" (page_changes.py, owner 16 Dec 2026): the page
in a change-log line, which marks are followed, the GA4 reads, before / after against the whole
shop, week by week, and the kept answers. No network: GA4 and the change log are faked."""

from __future__ import annotations

import re
import threading
import time
from datetime import date, datetime, timedelta
from typing import Any

import pytest

from flowmerce.modules.cro import page_changes as ch
from flowmerce.modules.cro import page_clicks as pc
from flowmerce.modules.cro import service
from flowmerce.modules.cro.products import ViewsError

LAST = date(2026, 12, 13)


@pytest.fixture(autouse=True)
def _clean() -> Any:
    ch.clear_cache()
    pc.clear_cache()
    yield
    ch.clear_cache()
    pc.clear_cache()


# ------------------------------------------------------------------------------- the mark
@pytest.mark.parametrize(
    ("page", "clean"),
    [
        ("/collections/all", "/collections/all"),
        ("https://www.shop.com/collections/All/?page=2", "/collections/all"),
        ("/en-us/collections/all", "/collections/all"),
        ("/collections/linens/products/Ruby", "/products/ruby"),
        ("/products/ruby/", "/products/ruby"),
        ("/", "/"),
        ("/en-us/", "/"),
        ("/search?q=quilt", "/search"),
        ("/pages/about", "/pages/about"),
        ("/cart", None),
        ("/blogs/news/care", None),
        ("", None),
        ("/products/" + "x" * 300, None),  # longer than any page address
    ],
)
def test_clean_page(page: str, clean: str | None) -> None:
    assert ch.clean_page(page) == clean


def test_a_mark_is_one_change_log_line_and_reads_back() -> None:
    line = ch.tagged("https://shop.com/collections/All", "  Sorted by best selling ")
    assert line == "[/collections/all] Sorted by best selling"
    assert ch.page_of(line) == ("/collections/all", "Sorted by best selling")
    assert ch.page_of("Price change on quilts") == (None, "Price change on quilts")
    assert ch.page_of("[/cart] Something") == (None, "[/cart] Something")  # not a page we follow
    assert ch.page_of("[/Collections/All] x") == (None, "[/Collections/All] x")  # not written by us
    with pytest.raises(ValueError, match="not a product, collection"):
        ch.tagged("/checkout", "x")


def test_the_save_puts_the_page_first(monkeypatch: pytest.MonkeyPatch) -> None:
    saved: list[dict[str, Any]] = []
    monkeypatch.setattr(service.data, "add_change", lambda row: saved.append(row) or row)
    service.add_change("ridhi", {"page": "/collections/all", "change": "Best selling first"}, "me")
    assert saved[-1]["change"] == "[/collections/all] Best selling first"
    service.add_change("ridhi", {"change": "A sale"}, "me")
    assert saved[-1]["change"] == "A sale"  # no page: as before
    with pytest.raises(service.InputError, match="not a product, collection"):
        service.add_change("ridhi", {"page": "/cart", "change": "x"}, "me")
    with pytest.raises(service.InputError, match="1 to 1000"):
        service.add_change("ridhi", {"page": "/collections/all", "change": " "}, "me")
    # the database allows 1000 characters with the page in front
    fits = "x" * (1000 - len("[/collections/all] "))
    service.add_change("ridhi", {"page": "/collections/all", "change": fits}, "me")
    assert len(saved[-1]["change"]) == 1000
    with pytest.raises(service.InputError, match="1000 characters with the page"):
        service.add_change("ridhi", {"page": "/collections/all", "change": fits + "x"}, "me")
    assert len(saved) == 3


def entry(i: int, day: str, text: str) -> dict[str, Any]:
    return {"id": i, "entry_date": day, "change": text}


def test_which_marks_are_followed() -> None:
    today = date(2026, 12, 15)
    entries = [
        entry(1, "2026-12-01", "[/collections/all] Sorted"),
        entry(2, "2026-12-01", "A sale on quilts"),  # no page
        entry(3, "2026-08-16", "[/products/a] Too old"),  # 121 days back
        entry(4, "2026-08-17", "[/products/b] Just in time"),  # exactly 120 days back
        entry(5, "2026-12-16", "[/products/c] Tomorrow"),  # a typo in the date
        entry(6, "2026-12-15", "[/products/d] Today"),
    ]
    got = ch.marked(entries, today)
    assert [c["id"] for c in got] == [6, 1, 4]
    assert got[1] == {"id": 1, "page": "/collections/all", "change": "Sorted", "date": "2026-12-01"}
    many = [entry(i, f"2026-12-{i:02d}", f"[/products/p{i}] x") for i in range(1, 16)]
    assert [c["id"] for c in ch.marked(many, today)] == list(range(15, 5, -1))  # the newest 10


# -------------------------------------------------------------------------------- the reads
def test_the_reads_find_one_page_however_reached() -> None:
    product = ch.reads("/products/ruby", "shop.com", (date(2026, 11, 1), LAST))
    assert list(product) == ["page"]
    body = product["page"]
    assert body["dimensions"] == [{"name": "date"}]
    assert body["dateRanges"] == [{"startDate": "2026-11-01", "endDate": "2026-12-13"}]
    assert [m["name"] for m in body["metrics"]] == ["screenPageViews", "addToCarts"]
    assert "United States" in str(body["dimensionFilter"])
    path = re.compile(
        body["dimensionFilter"]["andGroup"]["expressions"][-1]["filter"]["stringFilter"]["value"]
    )
    for ok in (
        "/products/ruby",
        "/products/ruby/",
        "/en-us/products/ruby",
        "/collections/x/products/ruby",
    ):
        assert path.fullmatch(ok), ok
    for no in ("/products/ruby-red", "/products/rubyx", "/collections/ruby"):
        assert not path.fullmatch(no), no

    listing = ch.reads("/collections/all", "shop.com", (date(2026, 11, 1), LAST))
    assert set(listing) == {"page", "opens"}
    exprs = listing["opens"]["dimensionFilter"]["andGroup"]["expressions"]
    referrer = re.compile(exprs[-1]["filter"]["stringFilter"]["value"])
    for ok in (
        "https://shop.com/collections/all",
        "https://www.shop.com/collections/all/?page=2&utm_source=fb",
        "https://shop.com/en-us/collections/all",
    ):
        assert referrer.fullmatch(ok), ok
    assert referrer.fullmatch("https://ridhi-home.myshopify.com/collections/all")
    for no in (
        "https://shop.com/collections/all-pillow-covers",
        "https://shop.com/",
        "https://other.com/collections/all",
    ):
        assert not referrer.fullmatch(no), no
    home = ch.reads("/", "shop.com", (date(2026, 11, 1), LAST))
    home_path = home["page"]["dimensionFilter"]["andGroup"]["expressions"][-1]
    assert re.compile(home_path["filter"]["stringFilter"]["value"]).fullmatch("/en-us/")
    home_ref = home["opens"]["dimensionFilter"]["andGroup"]["expressions"][-1]
    home_pattern = re.compile(home_ref["filter"]["stringFilter"]["value"])
    assert home_pattern.fullmatch("https://shop.com/?utm_source=x")
    assert not home_pattern.fullmatch("https://shop.com/collections/all")


def test_the_shop_reads_only_what_is_asked() -> None:
    days = (date(2026, 11, 1), LAST)
    assert set(ch.shop_reads("shop.com", days, {"product"})) == {"products"}
    assert set(ch.shop_reads("shop.com", days, {"collection"})) == {
        "collections",
        "collection_opens",
    }
    assert set(ch.shop_reads("shop.com", days, {"product", "home"})) == {
        "products",
        "collections",
        "collection_opens",
    }
    reads = ch.shop_reads("shop.com", days, {"collection"})
    last = reads["collections"]["dimensionFilter"]["andGroup"]["expressions"][-1]
    listing = re.compile(last["filter"]["stringFilter"]["value"])
    for ok in ("/collections/all", "/en-us/collections/all/"):
        assert listing.fullmatch(ok), ok
    for no in ("/collections/all/products/ruby", "/products/ruby", "/"):
        assert not listing.fullmatch(no), no
    last = reads["collection_opens"]["dimensionFilter"]["andGroup"]["expressions"][-1]
    referrer = re.compile(last["filter"]["stringFilter"]["value"])
    for ok in (
        "https://shop.com/collections/all",
        "https://www.shop.com/en-us/collections/linens/?page=2",
        "https://ridhi.myshopify.com/collections/all",
    ):
        assert referrer.fullmatch(ok), ok
    for no in ("https://other.com/collections/all", "https://shop.com/", "https://shop.com/cart"):
        assert not referrer.fullmatch(no), no


def ga4(rows: list[tuple[str, list[float]]]) -> dict[str, Any]:
    return {
        "rowCount": len(rows),
        "rows": [
            {"dimensionValues": [{"value": d}], "metricValues": [{"value": str(v)} for v in vals]}
            for d, vals in rows
        ],
    }


def test_by_day_and_total() -> None:
    page = by = ch.by_day(ga4([("20261201", [100, 7]), ("20261202", [50, 2]), ("bad", [9, 9])]))
    assert by == {
        "2026-12-01": {"views": 100.0, "hits": 7.0},
        "2026-12-02": {"views": 50.0, "hits": 2.0},
    }
    opens = ch.by_day(ga4([("20261201", [80])]), ga4([("20261201", [30]), ("20261203", [4])]))
    assert opens["2026-12-01"] == {"views": 80.0, "hits": 30.0}
    assert opens["2026-12-03"] == {"views": 0.0, "hits": 4.0}
    # with the opens given, a second figure of the page read is not a hit
    two = ch.by_day(ga4([("20261201", [80, 5])]), ga4([("20261201", [30])]))
    assert two["2026-12-01"] == {"views": 80.0, "hits": 30.0}
    assert ch.total(page, date(2026, 12, 1), date(2026, 12, 1)) == {"views": 100.0, "hits": 7.0}
    assert ch.total(page, date(2026, 12, 2), date(2026, 12, 9)) == {"views": 50.0, "hits": 2.0}
    assert ch.total({}, date(2026, 12, 1), date(2026, 12, 9)) == {"views": 0.0, "hits": 0.0}


# ------------------------------------------------------------------------------ the verdict
def t(views: float, hits: float) -> dict[str, float]:
    return {"views": views, "hits": hits}


SHOP = t(100_000, 6_000)  # 6.0 of 100, the same before and after unless said


def test_better_worse_and_not_sure() -> None:
    better = ch.judge("product", t(1000, 40), t(1000, 80), SHOP, SHOP, 14)
    assert better["verdict"] == "better" and better["before"]["rate"] == 4.0
    assert better["after"]["rate"] == 8.0 and better["shop_change"] == 0.0
    assert ch.judge("product", t(1000, 80), t(1000, 40), SHOP, SHOP, 14)["verdict"] == "worse"
    assert ch.judge("product", t(1000, 40), t(1000, 50), SHOP, SHOP, 14)["verdict"] == "not_sure"


def test_the_shop_moving_up_is_not_our_win() -> None:
    # the page went from 4 to 8, but the whole shop went from 6 to 12 in the same days
    got = ch.judge("product", t(1000, 40), t(1000, 80), SHOP, t(100_000, 12_000), 14)
    assert got["verdict"] == "not_sure" and got["shop_change"] == 100.0 and got["expected"] == 8.0
    # and a fall in the whole shop does not make the page look worse
    fall = ch.judge("product", t(1000, 80), t(1000, 40), SHOP, t(100_000, 3_000), 14)
    assert fall["verdict"] == "not_sure"


def test_too_early() -> None:
    assert ch.judge("product", t(1000, 40), t(1000, 90), SHOP, SHOP, 6)["verdict"] == "too_early"
    assert ch.judge("product", t(1000, 40), t(1000, 90), SHOP, SHOP, 7)["verdict"] == "better"
    assert ch.judge("product", t(1000, 40), t(99, 30), SHOP, SHOP, 14)["verdict"] == "too_early"
    assert ch.judge("product", t(1000, 40), t(100, 30), SHOP, SHOP, 14)["verdict"] == "better"
    # a quiet page before the change never gets a verdict, however long we wait: it says so
    assert ch.judge("product", t(99, 1), t(1000, 90), SHOP, SHOP, 60)["verdict"] == "too_few"
    assert ch.judge("product", t(100, 1), t(1000, 90), SHOP, SHOP, 60)["verdict"] == "better"
    assert ch.judge("product", t(99, 1), t(1000, 90), SHOP, SHOP, 3)["verdict"] == "too_few"
    nothing = ch.judge("product", t(0, 0), t(0, 0), t(0, 0), t(0, 0), 0)
    assert nothing["verdict"] == "too_few" and nothing["before"]["rate"] is None


def test_a_listing_counts_opens_per_view() -> None:
    shop = t(10_000, 4_400)
    got = ch.judge("collection", t(1745, 299), t(1530, 452), shop, shop, 21)
    assert (
        got["verdict"] == "better"
        and got["before"]["rate"] == 17.1
        and got["after"]["rate"] == 29.5
    )
    more = ch.judge("collection", t(1000, 1200), t(1000, 1500), shop, shop, 21)
    assert more["after"]["rate"] == 150.0  # it can pass 100: a visitor opens several
    assert more["verdict"] == "better"


def test_the_edge_of_the_ranges() -> None:
    # better needs the after range's bottom strictly above the before range's top
    before, after = t(1000, 40), t(1000, 80)
    b_lo, b_hi = pc.wilson(40, 1000)
    a_lo, _ = pc.wilson(80, 1000)
    season = a_lo / b_hi  # the shop moved exactly so much that the two touch
    shop_after = t(100_000, 6_000 * season)
    assert ch.judge("product", before, after, SHOP, shop_after, 14)["verdict"] == "not_sure"
    just_less = t(100_000, 6_000 * season * 0.999)
    assert ch.judge("product", before, after, SHOP, just_less, 14)["verdict"] == "better"


# ----------------------------------------------------------------------------- following
def fake_ga4(
    days: dict[str, tuple[float, float]],
    fail: set[str] | None = None,
    collections_from: date | None = None,
) -> Any:
    """Answers each daily read: the page (views, clicks), its opens, and the shop. From
    `collections_from` on, the shop's collections lead to twice as many product pages."""

    def post(body: dict[str, Any]) -> dict[str, Any]:
        text = str(body["dimensionFilter"])
        metrics = [m["name"] for m in body["metrics"]]
        if "pageReferrer" in text:
            name = "shop_opens" if r"collections/[^/?#]+" in text else "opens"
        elif r"collections/[^/?#]+/?" in text and "pagePath" in text:
            name = "shop_lists"
        elif "CONTAINS" in text:
            name = "shop_products"
        else:
            name = "page"
        if name in (fail or set()):
            raise RuntimeError(f"{name} timed out")
        if body.get("offset", 0):
            return {"rowCount": 0, "rows": []}
        start = date.fromisoformat(body["dateRanges"][0]["startDate"])
        end = date.fromisoformat(body["dateRanges"][0]["endDate"])
        rows = []
        d = start
        while d <= end:
            key = d.isoformat()
            if name.startswith("shop"):
                vals = [1000.0, 60.0] if "addToCarts" in metrics else [1000.0]
                if name == "shop_opens":
                    vals = [880.0 if collections_from and d >= collections_from else 440.0]
            elif name == "opens":
                vals = [days.get(key, (0, 0))[1]]
            elif "addToCarts" in metrics:
                vals = list(days.get(key, (0, 0)))
            else:
                vals = [days.get(key, (0, 0))[0]]
            rows.append((d.strftime("%Y%m%d"), vals))
            d += timedelta(days=1)
        return ga4(rows)

    return post


def steady(change: date, before: tuple[float, float], after: tuple[float, float]) -> dict[str, Any]:
    out = {}
    for i in range(-40, 30):
        d = change + timedelta(days=i)
        out[d.isoformat()] = before if i < 0 else (999.0, 999.0) if i == 0 else after
    return out


def test_follow_leaves_the_change_day_out() -> None:
    day = date(2026, 11, 20)
    post = fake_ga4(steady(day, (50, 2), (50, 5)))  # the change day itself is wild
    changes = [{"id": 1, "page": "/products/ruby", "change": "New photo", "date": day.isoformat()}]
    got, note = ch.follow(changes, "shop.com", LAST, post, {"/products/ruby": "Ruby Tablecloth"})
    assert note is None
    f = got[0]["figures"]
    assert got[0]["title"] == "Ruby Tablecloth" and got[0]["kind"] == "product"
    assert f["before"]["views"] == 28 * 50 and f["before"]["hits"] == 28 * 2
    assert f["after"]["views"] == 23 * 50 and f["days_after"] == 23
    assert f["before_from"] == "2026-10-23" and f["after_to"] == "2026-12-13"
    assert f["verdict"] == "better"


def test_follow_a_collection_against_the_collections() -> None:
    day = date(2026, 11, 20)
    post = fake_ga4(steady(day, (60, 10), (60, 18)))
    changes = [{"id": 1, "page": "/collections/all", "change": "Sorted", "date": day.isoformat()}]
    got, _ = ch.follow(changes, "shop.com", LAST, post)
    f = got[0]["figures"]
    assert f["before"]["hits"] == 280 and f["after"]["hits"] == 23 * 18
    assert f["shop_change"] == 0.0 and f["verdict"] == "better" and got[0]["title"] is None


def test_each_page_against_its_own_kind_of_shop_figure() -> None:
    day = date(2026, 11, 20)
    post = fake_ga4(steady(day, (60, 10), (60, 18)), collections_from=day)
    changes = [
        {"id": 1, "page": "/collections/all", "change": "Sorted", "date": day.isoformat()},
        {"id": 2, "page": "/products/ruby", "change": "Photo", "date": day.isoformat()},
    ]
    got, _ = ch.follow(changes, "shop.com", LAST, post)
    collection, product = got[0]["figures"], got[1]["figures"]
    assert collection["shop_change"] == 100.0  # all collections doubled: so did this one
    assert collection["verdict"] == "not_sure"
    assert product["shop_change"] == 0.0  # product pages did not move


def test_a_page_not_read_says_so_and_the_rest_stay() -> None:
    day = date(2026, 11, 20)
    changes = [
        {"id": 1, "page": "/collections/all", "change": "Sorted", "date": day.isoformat()},
        {"id": 2, "page": "/products/ruby", "change": "Photo", "date": day.isoformat()},
    ]
    got, note = ch.follow(
        changes, "shop.com", LAST, fake_ga4(steady(day, (50, 2), (50, 2)), {"opens"})
    )
    assert got[0]["figures"] is None and got[1]["figures"] is not None
    assert note and "some changed pages" in note
    got, note = ch.follow(changes, "shop.com", LAST, fake_ga4({}, {"shop_products"}))
    assert all(c["figures"] is None for c in got) and note and "did not answer" in note
    assert ch.follow([], "shop.com", LAST, fake_ga4({})) == ([], None)


def test_for_view_keeps_one_answer_per_set_of_marks() -> None:
    day = date(2026, 11, 20)
    calls: list[str] = []
    inner = fake_ga4(steady(day, (50, 2), (50, 5)))

    def post(body: dict[str, Any]) -> dict[str, Any]:
        calls.append("x")
        return inner(body)

    log = [entry(1, day.isoformat(), "[/products/ruby] Photo")]
    w = (LAST - timedelta(days=27), LAST)
    got, note = ch.for_view("RBP", "shop.com", w, lambda: post, lambda: log, lambda: {})
    assert note is None and got[0]["figures"]["verdict"] == "better"
    n = len(calls)
    assert ch.for_view("RBP", "shop.com", w, lambda: post, lambda: log, lambda: {})[0] == got
    assert len(calls) == n  # kept
    log.append(entry(2, day.isoformat(), "[/collections/all] Sorted"))
    again, _ = ch.for_view("RBP", "shop.com", w, lambda: post, lambda: log, lambda: {})
    assert len(again) == 2 and len(calls) > n  # a new mark reads again at once
    m = len(calls)
    ch.for_view(
        "RBP", "shop.com", (w[0], w[1] + timedelta(days=1)), lambda: post, lambda: log, lambda: {}
    )
    assert len(calls) > m  # a new day reads again


def test_two_openings_at_once_read_ga4_once() -> None:
    day = date(2026, 11, 20)
    inner = fake_ga4(steady(day, (50, 2), (50, 5)))
    calls: list[str] = []
    started = threading.Event()

    def post(body: dict[str, Any]) -> dict[str, Any]:
        calls.append("x")
        started.set()
        time.sleep(0.05)  # GA4 takes a moment, the second opening arrives meanwhile
        return inner(body)

    log = [entry(1, day.isoformat(), "[/products/ruby] Photo")]
    w = (LAST - timedelta(days=27), LAST)
    answers: list[Any] = []

    def open_page() -> None:
        answers.append(ch.for_view("RBP", "shop.com", w, lambda: post, lambda: log, dict))

    first = threading.Thread(target=open_page)
    first.start()
    started.wait(2)
    second = threading.Thread(target=open_page)
    second.start()
    first.join(5)
    second.join(5)
    assert len(answers) == 2 and answers[0] == answers[1]
    assert len(calls) == 2  # the page and the shop, once: the second opening waited


def test_for_view_without_marks_reads_nothing() -> None:
    def post_of() -> pc.Post:
        raise AssertionError("GA4 must not be asked")

    w = (LAST - timedelta(days=27), LAST)
    assert ch.for_view(
        "RBP", "shop.com", w, post_of, lambda: [entry(1, "2026-12-01", "A sale")], dict
    ) == ([], None)


def test_for_view_failures_are_notes() -> None:
    w = (LAST - timedelta(days=27), LAST)
    log = [entry(1, "2026-11-20", "[/products/ruby] Photo")]

    def broken_log() -> list[dict[str, Any]]:
        raise service.SupabaseError("timeout", "the database did not answer")

    got, note = ch.for_view("RBP", "shop.com", w, lambda: fake_ga4({}), broken_log, dict)
    assert got == [] and note and "change log could not be read" in note

    def not_set_up() -> pc.Post:
        raise ViewsError("not_configured", "GA4 is not set up for this store.")

    got, note = ch.for_view("RBP", "shop.com", w, not_set_up, lambda: log, dict)
    assert got[0]["figures"] is None and note == "GA4 is not set up for this store."

    def no_titles() -> dict[str, str]:
        raise RuntimeError("no product list")

    got, note = ch.for_view("RBP", "shop.com", w, lambda: fake_ga4({}), lambda: log, no_titles)
    assert note is None and got[0]["title"] is None and got[0]["figures"] is not None
    # an answer with a note is not kept
    calls: list[str] = []
    failing = fake_ga4({}, {"page"})

    def counting(body: dict[str, Any]) -> dict[str, Any]:
        calls.append("x")
        return failing(body)

    ch.clear_cache()
    ch.for_view("RBP", "shop.com", w, lambda: counting, lambda: log, dict)
    n = len(calls)
    ch.for_view("RBP", "shop.com", w, lambda: counting, lambda: log, dict)
    assert len(calls) > n


# --------------------------------------------------------------------------- week by week
def test_week_starts_are_whole_weeks() -> None:
    sunday = date(2026, 12, 13)
    starts = ch.week_starts(sunday)
    assert len(starts) == 13 and all(m.weekday() == 0 for m in starts)
    assert starts[-1] == date(2026, 12, 7) and starts[0] == date(2026, 9, 14)
    assert ch.week_starts(date(2026, 12, 12))[-1] == date(
        2026, 11, 30
    )  # Saturday: last week ends Sunday 6
    assert ch.week_starts(date(2026, 12, 14))[-1] == date(2026, 12, 7)  # Monday
    assert ch.week_starts(date(2027, 1, 3))[-1] == date(2026, 12, 28)  # across the new year


def test_weekly_rows() -> None:
    counts = {"2026-12-07": t(100, 5), "2026-12-13": t(100, 3), "2026-12-14": t(999, 999)}
    shop = {"2026-12-08": t(1000, 60)}
    rows = ch.weekly(counts, shop, [date(2026, 11, 30), date(2026, 12, 7)], "product")
    assert rows[0] == {
        "from": "2026-11-30",
        "to": "2026-12-06",
        "views": 0,
        "hits": 0,
        "rate": None,
        "shop_rate": None,
    }
    assert rows[1] == {
        "from": "2026-12-07",
        "to": "2026-12-13",
        "views": 200,
        "hits": 8,
        "rate": 4.0,
        "shop_rate": 6.0,
    }
    over = ch.weekly({"2026-12-07": t(10, 30)}, shop, [date(2026, 12, 7)], "product")
    assert over[0]["rate"] == 100.0  # more clicks than views: capped for a product page
    opens = ch.weekly({"2026-12-07": t(10, 30)}, shop, [date(2026, 12, 7)], "collection")
    assert opens[0]["rate"] == 300.0  # opens per view can pass 100


def test_weeks_for_one_page(monkeypatch: pytest.MonkeyPatch) -> None:
    post = fake_ga4(steady(date(2026, 11, 20), (50, 2), (50, 5)))
    now = datetime(
        2026, 12, 16, 9, 0
    )  # last finished day: Monday 14 Dec, so the last week ends 13 Dec
    got = ch.weeks("ridhi", "/collections/linens/products/Ruby", now, post)
    assert got["page"] == "/products/ruby" and got["kind"] == "product" and got["note"] is None
    assert len(got["weeks"]) == 13 and got["weeks"][-1]["to"] == "2026-12-13"
    assert got["weeks"][-1]["rate"] == 10.0 and got["weeks"][-1]["shop_rate"] == 6.0
    with pytest.raises(ValueError, match="not a product"):
        ch.weeks("ridhi", "/cart", now, post)
    bad = ch.weeks("ridhi", "/collections/all", now, fake_ga4({}, {"page"}))
    assert bad["weeks"] == [] and "did not answer" in bad["note"]


def test_weeks_are_kept_per_page_and_day(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    inner = fake_ga4({})

    def post(body: dict[str, Any]) -> dict[str, Any]:
        calls.append("x")
        return inner(body)

    monkeypatch.setattr(ch, "_ga4_post", lambda store: post)
    now = datetime(2026, 12, 16, 9, 0)
    ch.weeks("ridhi", "/collections/all", now)
    n = len(calls)
    ch.weeks("ridhi", "/collections/all/", now)
    assert len(calls) == n
    ch.weeks("ridhi", "/collections/sale", now)
    assert len(calls) > n
    monkeypatch.setattr(ch, "KEEP_WEEKS", 2)
    ch.weeks("ridhi", "/collections/linens", now)  # a third page pushes the oldest out
    m = len(calls)
    ch.weeks("ridhi", "/collections/sale", now)
    assert len(calls) == m  # still kept
    ch.weeks("ridhi", "/collections/all", now)
    assert len(calls) > m  # pushed out


# ---------------------------------------------------------------------------------- the view
def test_view_adds_the_changes_to_page_clicks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        pc, "for_tab", lambda *a: {"from": "2026-11-16", "to": "2026-12-13", "notes": {"x": 1}}
    )
    monkeypatch.setattr(
        ch.data, "product_catalog", lambda store: {1: {"handle": "Ruby", "title": "Ruby"}}
    )
    log = [entry(1, "2026-11-20", "[/products/ruby] Photo")]
    post = fake_ga4(steady(date(2026, 11, 20), (50, 2), (50, 5)))
    got = ch.view("ridhi", lambda: log, datetime(2026, 12, 15, 9, 0), post)
    assert got["changes"][0]["title"] == "Ruby" and got["notes"] == {"x": 1}
    got = ch.view("ridhi", lambda: log, datetime(2026, 12, 15, 9, 0), fake_ga4({}, {"page"}))
    assert "changes" in got["notes"] and got["notes"]["x"] == 1


def test_titles_by_page(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ch.data,
        "product_catalog",
        lambda store: {
            1: {"handle": "Ruby-Stripe", "title": "Ruby"},
            2: {"handle": "", "title": "X"},
        },
    )
    assert ch._titles("RBP") == {"/products/ruby-stripe": "Ruby"}


def test_view_for_a_brand_we_do_not_have() -> None:
    got = ch.view("nobody", list, datetime(2026, 12, 15))
    assert got["changes"] == [] and "nobody" in got["notes"]["ga4"]

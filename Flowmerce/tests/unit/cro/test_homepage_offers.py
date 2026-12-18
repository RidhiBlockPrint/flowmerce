"""CRO Offers calendar, phase 1 (cro/homepage_offers.py, owner 12 Dec 2026): reading the offers a
homepage shows, the calendar weeks and comparison, the calendar answer, and saving offers with the
weekly read (only once the column exists; older rows filled once). No network: Supabase is a
MockTransport.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from tests.unit.cro.test_behaviour import CFG, STORE, FakeDb

from flowmerce.modules.cro import behaviour, data
from flowmerce.modules.cro import homepage_ideas as hi
from flowmerce.modules.cro import homepage_offers as ho
from flowmerce.modules.cro import homepage_read as hr
from flowmerce.modules.seo.db import run
from flowmerce.modules.shipping.supabase import SupabaseClient

NY = ZoneInfo("America/New_York")
OURS = "ridhiblockprint.com"


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CRO_HOMEPAGE_READ", "true")
    hi._state.clear()
    data._stores.clear()
    run("DELETE FROM app_settings WHERE key LIKE 'cro_homepage_sites:%'")
    yield
    hi._state.clear()
    data._stores.clear()
    run("DELETE FROM app_settings WHERE key LIKE 'cro_homepage_sites:%'")


def sec(
    kind: str,
    text: str = "",
    headings: list[str] | None = None,
    buttons: list[str] | None = None,
    prices: list[str] | None = None,
    role: str = "section",
) -> dict[str, Any]:
    return {
        "id": f"t__{kind}",
        "kind": kind,
        "role": role,
        "text": text,
        "headings": headings or [],
        "buttons": buttons or [],
        "prices": prices or [],
    }


def bar(text: str) -> dict[str, Any]:
    return sec("announcement-bar", text, role="top_bar")


# ----------------------------------------------------------------------------- reading offers
def test_nothing_shown_reads_as_no_offer() -> None:
    got = ho.offers([sec("hero", "A fresh take on white"), sec("reviews", "100% cotton, 4.9/5")])
    assert got == {
        "v": ho.VERSION,
        "pct": None,
        "pct_up_to": False,
        "where": None,
        "product_pct": None,
        "dollars_off": None,
        "free_ship": False,
        "free_ship_over": None,
        "codes": [],
        "deadline": None,
        "events": [],
        "sale": False,
    }
    assert not ho.has_offer(got)
    assert ho.offers([]) == got


def test_the_biggest_store_wide_discount_wins_and_says_where_it_came_from() -> None:
    got = ho.offers([bar("10% off your first order | UP TO 70% | Sale"), sec("hero", "25% Off")])
    assert (got["pct"], got["pct_up_to"], got["where"], got["sale"]) == (70, True, "top_bar", True)


def test_up_to_followed_by_off_is_an_up_to() -> None:
    got = ho.offers([bar("Up to 40% off sitewide")])
    assert (got["pct"], got["pct_up_to"]) == (40, True)


def test_an_exact_discount_beats_an_up_to_of_the_same_size() -> None:
    got = ho.offers([bar("Up to 40% off"), sec("promo_banner", "40% off sitewide")])
    assert (got["pct"], got["pct_up_to"], got["where"]) == (40, False, "promo_banner")


def test_a_discount_on_product_cards_is_kept_apart() -> None:
    grid = sec("best_sellers", "Quilt 45% off | Runner 47% off", prices=["$36", "$97", "$12"])
    many_prices = sec("mixed", "Sale 30% off", prices=["$1", "$2", "$3"])
    got = ho.offers([grid, many_prices])
    assert got["pct"] is None
    assert got["product_pct"] == 47
    assert ho.has_offer(got)


@pytest.mark.parametrize(
    ("words", "pct"),
    [
        ("100% cotton, 4.9/5 from 2,265 reviews", None),  # not a discount
        ("95% off", None),  # past MAX_PCT
        ("Save 20% today", 20),
        ("2.5% off", None),  # a decimal is not a whole discount
        ("50%OFF", 50),
    ],
)
def test_only_real_discounts_count(words: str, pct: int | None) -> None:
    assert ho.offers([bar(words)])["pct"] == pct


@pytest.mark.parametrize(
    ("words", "free_ship", "over"),
    [
        ("Free shipping over $100 & 365-day returns", True, 100),
        ("FREE Ground SHIPPING ON ALL ORDERS OVER $250 excluding rugs", True, 250),
        ("Free Shipping on Every Order", True, 0),
        ("Free shipping on all orders", True, 0),
        ("Free US shipping on orders of $150+", True, 150),
        ("FREE GROUND SHIPPING", True, None),
        ("Shipping calculated at checkout", False, None),
        ("Free returns | Orders over $100 ship fast", False, None),
        # reviewer, 12 Dec 2026: a dollar amount after free shipping is not always its threshold
        ("Free shipping + $25 off your order", True, None),
        ("Free shipping on all orders, plus $10 off with code TEN10", True, 0),
        ("Free shipping on U.S. orders over $100", True, 100),
        ("Spend $150, get free shipping", True, 150),
        ("Free shipping on orders over $49.99", True, 50),  # rounded up: $49 would not qualify
        ("Free 2-day shipping on $35+", True, 35),
        ("Free shipping on orders over $1,200", True, 1200),
    ],
)
def test_the_free_shipping_threshold(words: str, free_ship: bool, over: int | None) -> None:
    got = ho.offers([bar(words)])
    assert (got["free_ship"], got["free_ship_over"]) == (free_ship, over)


def test_the_lowest_threshold_shown_is_kept() -> None:
    got = ho.offers([bar("Free shipping over $250"), sec("promo", "Free shipping over $150")])
    assert got["free_ship_over"] == 150


def test_dollars_off_codes_deadlines_and_events() -> None:
    got = ho.offers(
        [
            bar("$105 Off | $135 Off | Use code XMAS15 | Order by 12/18 for Christmas"),
            sec("hero", "Black Friday ends soon", headings=["Gift Guide"]),
            sec("promo", "Save $20 on bundles; code: sale (not a code)"),
        ]
    )
    assert got["dollars_off"] == 135
    assert got["codes"] == ["XMAS15"]
    assert got["deadline"] == "Order by 12/18"
    assert got["events"] == ["Christmas", "Black Friday", "Gift guide"]  # top bar first


def test_dollar_amounts_on_product_cards_are_not_store_wide() -> None:
    grid = sec("featured_products", "$40 off this quilt", prices=["$1", "$2", "$3"])
    assert ho.offers([grid])["dollars_off"] is None


def test_codes_need_letters_and_capitals() -> None:
    got = ho.offers([bar("Code 2026 | code Holiday | CODE GIFT25 | code GIFT25")])
    assert got["codes"] == ["GIFT25"]


@pytest.mark.parametrize(
    ("words", "codes"),
    [
        ("25% OFF SITEWIDE - NO CODE NEEDED", []),
        ("PROMO CODE REQUIRED AT CHECKOUT", []),
        ("DISCOUNT CODE APPLIED", []),
        ("Use code HOLIDAY", ["HOLIDAY"]),  # a word is a code only after use / with / enter / apply
        ("Enter code: WELCOME at checkout", ["WELCOME"]),
        ("WITH CODE NEEDED", []),  # never these words
        ("CODE WORKS AT CHECKOUT", []),  # a plain word without use / with / enter / apply
        ("CODE SAVE20", ["SAVE20"]),
    ],
)
def test_capital_words_are_not_codes(words: str, codes: list[str]) -> None:
    assert ho.offers([bar(words)])["codes"] == codes


@pytest.mark.parametrize(
    ("words", "pct", "dollars"),
    [
        ("Save 30-70%", 70, None),
        ("Save 30% - 70% on bedding", 70, None),
        ("$1,200 off", None, 1200),
        ("Save $1,200 today", None, 1200),
        ("$20.50 off", None, 21),
    ],
)
def test_ranges_and_large_amounts(words: str, pct: int | None, dollars: int | None) -> None:
    got = ho.offers([bar(words)])
    assert (got["pct"], got["dollars_off"]) == (pct, dollars)


def test_buy_one_get_one_is_an_event() -> None:
    assert ho.offers([bar("BOGO towels")])["events"] == ["Buy one, get one"]
    assert ho.offers([bar("Buy 1, get 1 free")])["events"] == ["Buy one, get one"]


def test_a_product_grid_gives_only_its_product_discount() -> None:
    grid = sec(
        "best_sellers",
        "Sale | Christmas Tree Skirt 30% off | Free shipping | code GIFT25",
        prices=["$1", "$2", "$3"],
    )
    got = ho.offers([grid])
    assert got["product_pct"] == 30
    assert (got["sale"], got["events"], got["codes"], got["free_ship"]) == (False, [], [], False)


# ----------------------------------------------------------------------------- the calendar
def test_twelve_mondays_oldest_first() -> None:
    got = ho.weeks(date(2026, 12, 7))
    assert len(got) == ho.WEEKS
    assert (got[0], got[-1]) == ("2026-09-21", "2026-12-07")
    assert ho.weeks(date(2027, 1, 4), 3) == ["2026-12-21", "2026-12-28", "2027-01-04"]


def row(site: str, week: str, status: str = "read", **o: Any) -> dict[str, Any]:
    offers = {**ho.offers([]), **o} if status == "read" else None
    return {"site": site, "week_start": week, "status": status, "offers": offers}


WEEKS = ["2026-11-30", "2026-12-07"]


def test_the_calendar_has_ours_first_and_a_cell_per_week_read() -> None:
    rows = [
        row(OURS, "2026-12-07", pct=70, free_ship_over=0),
        row("a.example", "2026-12-07", pct=25, free_ship_over=150),
        row("b.example", "2026-12-07", pct=40, free_ship_over=100),
        row("c.example", "2026-12-07", status="refused"),
        row("a.example", "2026-11-30"),
        row("gone.example", "2026-12-07", pct=90),  # no longer watched
        row("a.example", "2026-09-01", pct=10),  # outside the weeks
    ]
    got = ho.build([OURS, "a.example", "b.example", "c.example"], OURS, rows, WEEKS)
    assert [(s["site"], s["is_ours"]) for s in got["sites"]] == [
        (OURS, True),
        ("a.example", False),
        ("b.example", False),
        ("c.example", False),
    ]
    a = got["sites"][1]["cells"]
    assert set(a) == set(WEEKS)
    assert got["sites"][3]["cells"]["2026-12-07"] == {"status": "refused", "offers": None}
    assert got["compare"] == {
        "week": "2026-12-07",
        "ours_pct": 70,
        "ours_free_ship": True,
        "ours_free_ship_over": 0,
        "theirs_read": 2,  # the refused site is not counted
        "theirs_pct": [25, 40],
        "theirs_with_pct": 2,
        "theirs_with_free_ship": 2,
        "theirs_free_ship_over": [100, 150],
    }


def test_the_comparison_is_for_the_newest_week_we_were_read() -> None:
    rows = [row(OURS, "2026-11-30", pct=50), row("a.example", "2026-11-30", pct=20)]
    got = ho.build([OURS, "a.example"], OURS, rows, WEEKS)
    assert got["compare"]["week"] == "2026-11-30"
    assert ho.build(["a.example"], OURS, rows, WEEKS)["compare"] is None


def test_no_comparison_when_our_newest_read_failed() -> None:
    rows = [row(OURS, "2026-12-07", status="failed"), row("a.example", "2026-12-07", pct=20)]
    assert ho.build([OURS, "a.example"], OURS, rows, WEEKS)["compare"] is None


def test_a_failed_newest_read_compares_the_week_before() -> None:
    rows = [
        row(OURS, "2026-12-07", status="failed"),
        row("a.example", "2026-12-07", pct=30),
        row(OURS, "2026-11-30", pct=50),
        row("a.example", "2026-11-30", pct=20),
    ]
    assert ho.build([OURS, "a.example"], OURS, rows, WEEKS)["compare"]["week"] == "2026-11-30"


def test_our_own_early_check_waits_for_the_brands_before_it_is_compared() -> None:
    rows = [
        row(OURS, "2026-12-07", pct=10),  # "Check again now" on Monday: no brand read yet
        row(OURS, "2026-11-30", pct=50),
        row("a.example", "2026-11-30", pct=20),
    ]
    got = ho.build([OURS, "a.example"], OURS, rows, WEEKS)
    assert got["compare"]["week"] == "2026-11-30" and got["compare"]["ours_pct"] == 50
    assert got["sites"][0]["cells"]["2026-12-07"]["offers"]["pct"] == 10  # shown in the calendar


def test_brands_whose_offers_are_not_filled_yet_are_not_counted() -> None:
    waiting = {"site": "b.example", "week_start": "2026-12-07", "status": "read", "offers": None}
    rows = [row(OURS, "2026-12-07", pct=50), row("a.example", "2026-12-07", pct=20), waiting]
    got = ho.build([OURS, "a.example", "b.example"], OURS, rows, WEEKS)["compare"]
    assert (got["theirs_read"], got["theirs_with_pct"]) == (1, 1)


def test_a_free_shipping_on_all_orders_counts_as_zero_not_missing() -> None:
    rows = [row(OURS, "2026-12-07"), row("a.example", "2026-12-07", free_ship_over=0)]
    got = ho.build([OURS, "a.example"], OURS, rows, WEEKS)["compare"]
    assert got["theirs_free_ship_over"] == [0, 0]
    assert got["ours_free_ship_over"] is None
    assert (got["ours_free_ship"], got["theirs_with_free_ship"]) == (False, 1)


def test_free_shipping_without_a_minimum_still_counts() -> None:
    rows = [
        row(OURS, "2026-12-07", free_ship=True),
        row("a.example", "2026-12-07", free_ship=True),
        row("b.example", "2026-12-07", pct=20),  # no free shipping shown
    ]
    got = ho.build([OURS, "a.example", "b.example"], OURS, rows, WEEKS)["compare"]
    assert (got["ours_free_ship"], got["ours_free_ship_over"]) == (True, None)
    assert (got["theirs_read"], got["theirs_with_free_ship"]) == (2, 1)
    assert got["theirs_free_ship_over"] is None


def client(db: FakeDb) -> SupabaseClient:
    return SupabaseClient(CFG, httpx.MockTransport(db))


def test_the_calendar_answer_reads_only_the_offers_of_the_last_weeks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hr.set_sites("ridhi", ["a.example"], frozenset(), "x")
    db = FakeDb()
    db.tables[ho.READ_TABLE] = [row(OURS, "2026-12-07", pct=70), row("a.example", "2026-12-07")]
    asked: list[dict[str, str]] = []
    real = db.__call__

    def spy(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(ho.READ_TABLE):
            asked.append(dict(request.url.params))
        return real(request)

    monkeypatch.setattr(ho, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(spy)))
    monkeypatch.setattr(ho.clarity, "web_address", lambda b: "www." + OURS)
    got = ho.calendar("ridhi", today=date(2026, 12, 13))  # a Sunday: still the week of 7 Dec
    assert got["weeks"][-1] == "2026-12-07"
    assert [s["site"] for s in got["sites"]] == [OURS, "a.example"]
    assert got["compare"]["ours_pct"] == 70
    assert got["notes"] == {}
    assert asked[0]["select"] == "site,week_start,status,offers"  # never the sections
    assert asked[0]["week_start"] == "gte.2026-09-21"
    # only the listed sites, newest first: older brands never push this week past the limit
    assert asked[0]["site"] == f'in.("{OURS}","a.example")'
    assert asked[0]["order"] == "week_start.desc,site.asc"
    assert [w for w in db.writes if w[0] != "GET"] == []


def test_the_calendar_explains_a_missing_column(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/store"):
            return httpx.Response(200, json=[STORE], headers={"content-range": "*/1"})
        return httpx.Response(
            400, json={"code": "42703", "message": "column offers does not exist"}
        )

    monkeypatch.setattr(ho, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(missing)))
    got = ho.calendar("ridhi", today=date(2026, 12, 13))
    assert got["sites"] == []
    assert "cro_offers.sql" in got["notes"]["offers"]


def test_an_empty_calendar_says_it_fills_week_by_week(monkeypatch: pytest.MonkeyPatch) -> None:
    db = FakeDb()
    monkeypatch.setattr(ho, "cro_client", lambda: client(db))
    got = ho.calendar("cpc", today=date(2026, 12, 13))
    assert "week by week" in got["notes"]["offers"]


# ----------------------------------------------------------------------------- saving with the read
class Sites:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def __call__(self, site: str) -> hr.HomeRead:
        self.asked.append(site)
        if site == "down.example":
            return hr.HomeRead("failed", f"https://{site}/", "why", [])
        return hr.HomeRead("read", f"https://{site}/", "", [bar("Up to 30% off")])


@pytest.fixture
def no_figures(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        hi,
        "read_figures",
        lambda *a: {"period": {}, "ga4": {}, "ga4_state": "ok", "clarity": None},
    )
    monkeypatch.setattr(hi.clarity, "web_address", lambda b: "www." + OURS)


def week_run(db: FakeDb) -> dict[str, Any]:
    conn = behaviour.Connections(client(db), None, lambda x: None)
    return hi.run_if_due("RBP", datetime(2026, 12, 13, 12, 0, tzinfo=NY), conn, Sites())


class ColumnDb(FakeDb):
    """FakeDb whose cro_homepage_read has the offers column or not, and answers `offers=is.null`."""

    def __init__(self, has_column: bool, waiting: list[dict[str, Any]] | None = None) -> None:
        super().__init__()
        self.has_column = has_column
        self.waiting = waiting or []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        if request.url.path.endswith(ho.READ_TABLE):
            body = request.content.decode() if request.content else ""
            if not self.has_column and ("offers" in params.get("select", "") or '"offers"' in body):
                return httpx.Response(400, json={"code": "PGRST204", "message": "no offers column"})
            if request.method == "GET" and params.get("offers") == "is.null":
                rows = self.waiting
                return httpx.Response(200, json=rows, headers={"content-range": f"*/{len(rows)}"})
        return super().__call__(request)


def test_reads_are_saved_with_their_offers_once_the_column_exists(no_figures: None) -> None:
    hr.set_sites("ridhi", ["a.example", "down.example"], frozenset(), "x")
    db = ColumnDb(has_column=True)
    got = week_run(db)
    saved = {w[3][0]["site"]: w[3][0] for w in db.posted(hi.READ_TABLE)}
    assert saved[OURS]["offers"]["pct"] == 30
    assert saved["a.example"]["offers"]["pct_up_to"] is True
    assert saved["down.example"]["offers"] is None  # a failed read has no offers
    assert got["offers_filled"] == 0


def test_without_the_column_reads_are_saved_as_before(no_figures: None) -> None:
    hr.set_sites("ridhi", ["a.example"], frozenset(), "x")
    db = ColumnDb(has_column=False)
    got = week_run(db)
    saved = [w[3][0] for w in db.posted(hi.READ_TABLE)]
    assert [s["site"] for s in saved] == [OURS, "a.example"]
    assert all("offers" not in s for s in saved)
    assert got["complete"] is True
    assert got["offers_filled"] == 0


def test_older_reads_get_their_offers_from_their_own_sections(no_figures: None) -> None:
    hr.set_sites("ridhi", [], frozenset(), "x")
    old = {"site": "a.example", "week_start": "2026-11-30", "sections": [bar("Up to 25% off")]}
    db = ColumnDb(has_column=True, waiting=[old])
    db.tables[hi.READ_TABLE] = [{"site": OURS, "status": "read"}]  # this week is read already
    db.tables[hi.IDEA_TABLE] = [{"figures": {"ga4_state": "ok"}}]
    got = week_run(db)
    patches = [w for w in db.writes if w[0] == "PATCH"]
    assert len(patches) == 1
    _, table, params, body = patches[0]
    assert table == hi.READ_TABLE
    assert params == {
        "store_id": f"eq.{STORE['id']}",
        "week_start": "eq.2026-11-30",
        "site": "eq.a.example",
    }
    assert body["offers"]["pct"] == 25
    assert got["offers_filled"] == 1


def test_a_store_with_nothing_waiting_fills_nothing() -> None:
    db = ColumnDb(has_column=True, waiting=[])
    assert ho.fill_missing(client(db), STORE["id"]) == 0
    assert [w for w in db.writes if w[0] == "PATCH"] == []


def test_the_column_check_passes_other_database_errors_on() -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"code": "XX000", "message": "down"})

    with pytest.raises(ho.SupabaseError):
        ho.column_ready(SupabaseClient(CFG, httpx.MockTransport(broken)), STORE["id"])


def test_week_start_used_by_the_calendar_is_the_stores_monday() -> None:
    sunday = date(2026, 12, 13)
    assert ho.weeks(sunday - timedelta(days=sunday.weekday()), 1) == ["2026-12-07"]

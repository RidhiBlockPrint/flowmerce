"""CRO > Customer interest (cro/interest.py, owner 14 Dec 2026): which week is read when, GA4's and
Search Console's bodies and answers, the week's orders in store time, the weekly read and when it
runs again, the verdicts (push, easy, fix, fading), the searches we don't sell and the page's
answer. No network: Supabase is a MockTransport, GA4, Search Console and the orders are faked.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from tests.unit.cro.test_behaviour import CFG, STORE, FakeDb

from flowmerce.modules.cro import behaviour, data
from flowmerce.modules.cro import interest as it
from flowmerce.modules.seo.integrations import google
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

NY = ZoneInfo("America/New_York")
MON = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def _switch(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CRO_INTEREST_READ", "on")
    it._state.clear()
    data._stores.clear()
    yield
    it._state.clear()
    data._stores.clear()


# ----------------------------------------------------------------------------- which week
@pytest.mark.parametrize(
    ("now", "week"),
    [
        (datetime(2026, 12, 17, 12, 0, tzinfo=NY), date(2026, 12, 7)),  # Thursday noon: last week
        (datetime(2026, 12, 17, 11, 59, tzinfo=NY), date(2026, 11, 30)),  # a minute before: not yet
        (datetime(2026, 12, 14, 0, 0, tzinfo=NY), date(2026, 11, 30)),  # Monday midnight
        (datetime(2026, 12, 13, 23, 59, tzinfo=NY), date(2026, 11, 30)),  # Sunday, late
        (datetime(2026, 12, 20, 23, 59, tzinfo=NY), date(2026, 12, 7)),
        (datetime(2027, 1, 1, 12, 0, tzinfo=NY), date(2026, 12, 21)),  # across the new year
        # the clocks went back on Sunday 1 Nov 2026: the week of 26 Oct is read on Thursday noon
        (datetime(2026, 11, 5, 12, 0, tzinfo=NY), date(2026, 10, 26)),
    ],
)
def test_the_newest_whole_week_is_read_from_thursday_noon(now: datetime, week: date) -> None:
    assert it.last_whole_week(now) == week


BOTH = {"ga4": True, "gsc": True}


def test_due_weeks_are_the_eight_up_to_the_newest_oldest_first() -> None:
    assert it.weeks_due(MON, {}, BOTH) == [
        (MON - timedelta(days=7 * i), ("ga4", "gsc")) for i in range(7, -1, -1)
    ]


def test_only_the_part_that_failed_is_read_again() -> None:
    ok = {"ga4": "ok", "gsc": "ok"}
    stored = {(MON - timedelta(days=7 * i)).isoformat(): ok for i in range(8)}
    assert it.weeks_due(MON, stored, BOTH) == []
    stored["2026-11-23"] = {"ga4": "quota", "gsc": "ok"}
    stored["2026-11-30"] = {"ga4": "ok", "gsc": "timeout"}
    assert it.weeks_due(MON, stored, BOTH) == [
        (date(2026, 11, 23), ("ga4",)),
        (date(2026, 11, 30), ("gsc",)),
    ]
    stored.pop("2026-10-19")  # the oldest of the eight, never read
    assert it.weeks_due(MON, stored, BOTH)[0] == (date(2026, 10, 19), ("ga4", "gsc"))


def test_a_part_not_set_up_then_is_read_once_it_is_set_up() -> None:
    # another copy of the app (no Google settings) saved the weeks: the server, set up, reads them
    stored = {
        (MON - timedelta(days=7 * i)).isoformat(): {"ga4": "ok", "gsc": "not_configured"}
        for i in range(8)
    }
    assert it.weeks_due(MON, stored, BOTH)[0] == (MON - timedelta(days=49), ("gsc",))
    assert len(it.weeks_due(MON, stored, BOTH)) == 8
    assert it.weeks_due(MON, stored, {"ga4": True, "gsc": False}) == []


# ----------------------------------------------------------------------------- bodies
US = {"filter": {"fieldName": "country", "stringFilter": {"value": "United States"}}}


def test_ga4_reads_products_of_us_visitors_for_the_seven_days() -> None:
    body = it.items_body(MON, 10000)
    assert body["dateRanges"] == [{"startDate": "2026-12-07", "endDate": "2026-12-13"}]
    assert [d["name"] for d in body["dimensions"]] == ["itemId", "itemName", "itemCategory"]
    assert [m["name"] for m in body["metrics"]] == ["itemsViewed", "itemsAddedToCart"]
    assert body["dimensionFilter"] == US
    assert body["offset"] == 10000


def test_site_search_is_us_visitors_search_results() -> None:
    body = it.search_body(MON)
    us, event = body["dimensionFilter"]["andGroup"]["expressions"]
    assert us == US
    assert event["filter"] == {
        "fieldName": "eventName",
        "stringFilter": {"value": "view_search_results"},
    }
    assert body["dimensions"] == [{"name": "searchTerm"}]


def test_search_console_reads_final_figures_for_the_week() -> None:
    body = it.gsc_body(MON)
    assert (body["startDate"], body["endDate"], body["dataState"]) == (
        "2026-12-07",
        "2026-12-13",
        "final",
    )
    assert body["dimensions"] == ["query"]


# ----------------------------------------------------------------------------- answers
def ga4(*rows: tuple[list[str], list[Any]], count: int | None = None) -> dict[str, Any]:
    return {
        "rows": [
            {
                "dimensionValues": [{"value": d} for d in dims],
                "metricValues": [{"value": str(m)} for m in mets],
            }
            for dims, mets in rows
        ],
        "rowCount": len(rows) if count is None else count,
    }


def test_variants_add_up_per_product_and_odd_ids_are_counted_apart() -> None:
    into: dict[str, dict[str, Any]] = {}
    got = it.add_items(
        ga4(
            (["shopify_US_11_1", "(not set)", ""], [10, 1]),
            (["shopify_US_11_2", "Red Stripe Tablecloth", "Tablecloth"], [5, 2]),
            (["shopify_US_12_3", "Blue Quilt", "Quilt"], ["oops", 1]),
            (["(not set)", "Something", ""], [7, 0]),
        ),
        into,
    )
    assert got == (4, 7)
    assert into["11"] == {"t": "Red Stripe Tablecloth", "k": "Tablecloth", "v": 15, "c": 3}
    assert into["12"]["v"] == 0 and into["12"]["c"] == 1  # a figure that is not a number counts 0


def test_search_terms_add_up_spellings_and_drop_empty_ones() -> None:
    answer = ga4(
        (["Round  Tablecloth"], [3]),
        (["round tablecloth"], [4]),
        (["(not set)"], [9]),
        (["napkins"], [0]),
    )
    assert it.terms(answer, "ga4") == {"round tablecloth": 7}
    gsc = {"rows": [{"keys": ["Block Print Quilt"], "impressions": 12, "clicks": 1}]}
    assert it.terms(gsc, "gsc") == {"block print quilt": 12}


def at(y: int, m: int, d: int, h: int = 12, minute: int = 0) -> datetime:
    return datetime(y, m, d, h, minute, tzinfo=NY).astimezone(UTC)


def order(oid: int, placed: datetime, cancelled: bool = False) -> data.Order:
    return data.Order(
        oid, f"#{oid}", placed, placed if cancelled else None, "paid", "USD", 0, 0, 0, 0, 0, 0
    )


def line(oid: int, placed: datetime, pid: int | None, qty: int, price: float) -> data.Line:
    return data.Line(oid, placed, pid, f"Product {pid}", "Tablecloth", "", qty, price)


def snapshot(*pairs: tuple[data.Order, list[data.Line]]) -> data.Snapshot:
    return data.Snapshot(
        "RBP",
        tuple(o for o, _ in pairs),
        tuple(ln for _, lines in pairs for ln in lines),
        at(2026, 12, 14),
        at(2026, 10, 1),
    )


def test_the_weeks_orders_are_counted_in_store_time_without_cancelled_ones() -> None:
    first, last = at(2026, 12, 7, 0, 0), at(2026, 12, 13, 23, 59)
    snap = snapshot(
        (order(1, first), [line(1, first, 11, 2, 19.99), line(1, first, 12, 1, 5)]),
        (order(2, last), [line(2, last, 11, 1, 20)]),
        (
            order(3, at(2026, 12, 14, 0, 0)),
            [line(3, at(2026, 12, 14, 0, 0), 11, 9, 9)],
        ),  # next week
        (order(4, at(2026, 12, 6, 23, 59)), [line(4, at(2026, 12, 6, 23, 59), 11, 9, 9)]),  # before
        (order(5, last, cancelled=True), [line(5, last, 11, 9, 9)]),
        (order(6, last), [line(6, last, None, 9, 9)]),  # a custom item without a product
    )
    into: dict[str, dict[str, Any]] = {}
    assert it.add_orders(snap, MON, NY, into) == (2, "USD")
    assert into["11"]["u"] == 3 and into["11"]["n"] == 3998 + 2000  # cents
    assert into["12"] == {"t": "Product 12", "k": "Tablecloth", "v": 0, "c": 0, "u": 1, "n": 500}


# ----------------------------------------------------------------------------- the read
class FakeGoogle:
    """GA4 and Search Console answers; `fail` makes that API raise."""

    def __init__(self, fail: str = "") -> None:
        self.fail = fail
        self.calls: list[str] = []
        self.pages = 1  # GA4 product pages per week
        self.since: list[datetime] = []  # what the order snapshot was asked for

    def ga4(self, brand: Any, body: dict[str, Any], hooks: Any) -> dict[str, Any]:
        self.calls.append("ga4")
        search = body["dimensions"][0]["name"] == "searchTerm"
        if self.fail == "ga4" or (self.fail == "ga4_search" and search):
            raise google.GoogleApiError("quota", "GA4 quota used up")
        if search:
            return ga4((["duvet cover"], [5]))
        # one row per page: product 11 on the first page, 11 + n on page n
        n = body["offset"] // it.GA4_PAGE
        pid = 11 + n
        return (
            ga4(
                ([f"shopify_US_{pid}_1", "Red Stripe Tablecloth", "Tablecloth"], [100, 9]),
                count=self.pages * it.GA4_PAGE,
            )
            if n < self.pages
            else ga4()
        )

    def gsc(self, brand: Any, body: dict[str, Any], hooks: Any) -> dict[str, Any]:
        self.calls.append("gsc")
        if self.fail == "gsc":
            raise google.GoogleApiError("timeout", "no answer")
        return {"rows": [{"keys": ["block print comforter"], "impressions": 20}]}


@pytest.fixture
def fake_google(monkeypatch: pytest.MonkeyPatch) -> FakeGoogle:
    g = FakeGoogle()
    monkeypatch.setattr(it.google, "ga4_configured", lambda b: True)
    monkeypatch.setattr(it.google, "gsc_configured", lambda b: True)
    monkeypatch.setattr(it.google, "ga4_run_report", g.ga4)
    monkeypatch.setattr(it.google, "gsc_search_analytics", g.gsc)
    monkeypatch.setattr(it, "store_zone", lambda store: NY)
    monkeypatch.setattr(it, "GA4_PAGE", 1)  # each fake page holds one row
    first = at(2026, 12, 8)
    snap = snapshot((order(1, first), [line(1, first, 11, 2, 10)]))

    def since(store: str, when: datetime) -> data.Snapshot:
        g.since.append(when)
        return snap

    monkeypatch.setattr(it.data, "snapshot_since", since)
    return g


def test_a_week_holds_products_searches_and_orders(fake_google: FakeGoogle) -> None:
    snap = it.data.snapshot_since("RBP", at(2026, 12, 1))
    row = it.read_week("RBP", MON, snap, NY, google.Hooks())
    assert row["states"] == {"ga4": "ok", "gsc": "ok"}
    assert row["products"]["11"] == {
        "t": "Red Stripe Tablecloth",
        "k": "Tablecloth",
        "v": 100,
        "c": 9,
        "u": 2,
        "n": 2000,
    }
    assert row["site_search"] == {"duvet cover": 5}
    assert row["google"] == {"block print comforter": 20}
    assert row["orders"] == 1


def test_every_ga4_page_is_read(fake_google: FakeGoogle) -> None:
    fake_google.pages = 3
    snap = it.data.snapshot_since("RBP", at(2026, 12, 1))
    row = it.read_week("RBP", MON, snap, NY, google.Hooks())
    assert sorted(row["products"]) == ["11", "12", "13"]
    assert fake_google.calls.count("ga4") == 4  # three pages, then the site search


def test_a_part_read_alone_leaves_the_other_parts_columns_out(fake_google: FakeGoogle) -> None:
    snap = it.data.snapshot_since("RBP", at(2026, 12, 1))
    row = it.read_week("RBP", MON, snap, NY, google.Hooks(), ("gsc",))
    assert row == {"google": {"block print comforter": 20}, "states": {"gsc": "ok"}}
    assert fake_google.calls == ["gsc"]
    row = it.read_week("RBP", MON, snap, NY, google.Hooks(), ("ga4",))
    assert "google" not in row and row["states"] == {"ga4": "ok"}
    assert row["products"]["11"]["u"] == 2


def test_ga4_failing_keeps_the_orders_and_says_why(fake_google: FakeGoogle) -> None:
    fake_google.fail = "ga4"
    snap = it.data.snapshot_since("RBP", at(2026, 12, 1))
    row = it.read_week("RBP", MON, snap, NY, google.Hooks())
    assert row["states"] == {"ga4": "quota", "gsc": "ok"}
    assert row["products"]["11"]["v"] == 0 and row["products"]["11"]["u"] == 2
    assert row["site_search"] == {}


def test_ga4_failing_half_way_keeps_no_half_read_views(fake_google: FakeGoogle) -> None:
    fake_google.fail = "ga4_search"  # the products were read, the site search was not
    snap = it.data.snapshot_since("RBP", at(2026, 12, 1))
    row = it.read_week("RBP", MON, snap, NY, google.Hooks())
    assert row["states"]["ga4"] == "quota"
    assert row["products"]["11"]["v"] == 0 and row["products"]["11"]["u"] == 2


def test_nothing_set_up_reads_only_the_orders(
    fake_google: FakeGoogle, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(it.google, "ga4_configured", lambda b: False)
    monkeypatch.setattr(it.google, "gsc_configured", lambda b: False)
    snap = it.data.snapshot_since("RBP", at(2026, 12, 1))
    row = it.read_week("RBP", MON, snap, NY, google.Hooks())
    assert row["states"] == {"ga4": "not_configured", "gsc": "not_configured"}
    assert fake_google.calls == []


def week_run(db: FakeDb, now: datetime) -> dict[str, Any]:
    conn = behaviour.Connections(SupabaseClient(CFG, httpx.MockTransport(db)), None, lambda x: None)
    return it.run_if_due("RBP", now, conn)


THURSDAY = datetime(2026, 12, 17, 12, 0, tzinfo=NY)


def test_the_first_read_saves_eight_weeks_oldest_first_then_waits_a_week(
    fake_google: FakeGoogle,
) -> None:
    db = FakeDb()
    got = week_run(db, THURSDAY)
    saved = [w[3][0] for w in db.posted(it.TABLE)]
    assert [r["week_start"] for r in saved] == [
        (MON - timedelta(days=7 * i)).isoformat() for i in range(7, -1, -1)
    ]
    assert saved[0]["store_id"] == STORE["id"]
    assert saved[0]["workspace_id"] == STORE["workspace_id"]
    assert all(w[2]["on_conflict"] == "store_id,week_start" for w in db.posted(it.TABLE))
    # the order copy reaches back to the oldest week's Monday, store time
    assert fake_google.since == [datetime(2026, 10, 19, tzinfo=NY).astimezone(UTC)]
    deletes = [w for w in db.writes if w[0] == "DELETE"]
    assert [w[2]["week_start"] for w in deletes] == ["lt.2025-11-02"]  # 400 days before
    assert got["complete"] is True
    assert week_run(db, THURSDAY + timedelta(days=2))["state"] == "not_due"
    # the next week is due from the next Thursday noon
    assert week_run(db, THURSDAY + timedelta(days=7))["state"] == "ok"


def test_a_failed_part_is_tried_again_six_hours_later(fake_google: FakeGoogle) -> None:
    fake_google.fail = "gsc"
    db = FakeDb()
    assert week_run(db, THURSDAY)["complete"] is False
    assert week_run(db, THURSDAY + timedelta(hours=5, minutes=59))["state"] == "not_due"
    assert week_run(db, THURSDAY + timedelta(hours=6))["state"] == "ok"


def test_google_failing_stops_the_round_at_the_first_week(fake_google: FakeGoogle) -> None:
    fake_google.fail = "ga4"
    db = FakeDb()
    got = week_run(db, THURSDAY)
    assert got["complete"] is False
    assert [w[3][0]["week_start"] for w in db.posted(it.TABLE)] == ["2026-10-19"]
    assert fake_google.calls == ["ga4", "gsc"]  # not 8 weeks of a failing GA4


def stored_week(week: str, ga4: str, gsc: str) -> dict[str, Any]:
    return {"week_start": week, "states": {"ga4": ga4, "gsc": gsc}}


def test_a_retry_reads_only_the_failed_part_and_keeps_the_rest(fake_google: FakeGoogle) -> None:
    db = FakeDb()
    weeks = [(MON - timedelta(days=7 * i)).isoformat() for i in range(7, -1, -1)]
    db.tables[it.TABLE] = [stored_week(w, "ok", "ok") for w in weeks]
    db.tables[it.TABLE][3] = stored_week(weeks[3], "ok", "timeout")
    got = week_run(db, THURSDAY)
    assert got["complete"] is True
    [(_m, _t, _params, [row])] = db.posted(it.TABLE)
    assert row["week_start"] == weeks[3]
    # only Search Console's columns: GA4's products and site search stay as they were
    assert "products" not in row and "site_search" not in row
    assert row["google"] == {"block print comforter": 20}
    assert row["states"] == {"ga4": "ok", "gsc": "ok"}
    assert fake_google.calls == ["gsc"]


def test_weeks_already_read_are_not_read_again(fake_google: FakeGoogle) -> None:
    db = FakeDb()
    db.tables[it.TABLE] = [
        stored_week((MON - timedelta(days=7 * i)).isoformat(), "ok", "ok") for i in range(1, 8)
    ]
    week_run(db, THURSDAY)
    assert [w[3][0]["week_start"] for w in db.posted(it.TABLE)] == [MON.isoformat()]


def test_no_time_zone_means_no_read(
    fake_google: FakeGoogle, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_zone(store: str) -> str:
        raise SupabaseError("failed", "database not reached")

    monkeypatch.setattr(it.data, "db_timezone", no_zone)
    monkeypatch.setattr(it, "store_zone", lambda store: it.ZoneInfo(it.data.db_timezone(store)))
    got = it.round_if_due(THURSDAY)
    assert all(v["state"] == "failed" for v in got.values())
    assert fake_google.calls == []


def test_the_store_zone_is_the_databases_not_utc(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(it.data, "db_timezone", lambda store: "America/New_York")
    assert it.store_zone("RBP") == NY

    def unreadable(store: str) -> str:
        raise SupabaseError("failed", "database not reached")

    monkeypatch.setattr(it.data, "db_timezone", unreadable)
    with pytest.raises(SupabaseError):  # never a quiet UTC
        it.store_zone("RBP")


def test_the_switch_off_reads_nothing(
    fake_google: FakeGoogle, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CRO_INTEREST_READ", "off")
    db = FakeDb()
    assert week_run(db, THURSDAY) == {"state": "off"}
    assert it.round_if_due(THURSDAY) == {"state": "off"}
    assert db.writes == [] and fake_google.calls == []


def test_a_database_failure_never_raises(fake_google: FakeGoogle) -> None:
    got = week_run(FakeDb(fail=True), THURSDAY)
    assert got["state"] == "failed" and got["complete"] is False


# ----------------------------------------------------------------------------- verdicts
def g(v: float, u: float, c: float = 0, n: float = 0) -> dict[str, float]:
    return {"v": v, "c": c, "u": u, "n": n}


TOT = g(10000, 500)  # the store sells 50 per 1,000 views


@pytest.mark.parametrize(
    ("recent", "before", "tag"),
    [
        (g(1200, 60), g(1000, 55), "push"),  # views share up exactly a fifth, sells as the store
        (g(1199, 60), g(1000, 55), None),  # just under a fifth
        (g(1000, 60), g(1000, 50), "push"),  # pieces-sold share up a fifth
        (g(1200, 59), g(1000, 50), None),  # rising but selling below the store
        (g(1000, 30), g(1000, 50), "fix"),  # 30 per 1,000: 0.6 x the store
        (g(1000, 31), g(1000, 50), None),
        (g(25, 1), g(25, 1), None),  # too few views to judge
        (g(200, 2), g(200, 2), "fix"),  # exactly MIN_VIEWS is judged
        (g(199, 2), g(199, 2), None),
        (g(500, 33), g(500, 33), "easy"),  # 66 per 1,000 with 5% of views (< 1 / 4 groups)
        (g(3000, 196), g(3000, 196), None),  # sells well but already has 30% of views
        (g(1000, 40), g(1100, 55), "fading"),
        (g(400, 20), g(0, 0), "push"),  # new: nothing before
    ],
)
def test_verdicts(recent: dict[str, float], before: dict[str, float], tag: str | None) -> None:
    assert it.judge(recent, before, TOT, TOT, 4, TOT["v"]) == tag


def test_a_store_wide_rise_does_not_make_a_group_rise() -> None:
    # Black Friday: the store and the group both double, so the group's shares stay the same
    assert it.judge(g(2000, 100), g(1000, 50), g(20000, 1000), TOT, 4, 20000) is None


def test_few_see_them_is_measured_within_the_dimension() -> None:
    # 30% of all views but 75% of the tablecloths the shape rules place: not "few see them"
    assert it.judge(g(3000, 196), g(3000, 196), TOT, TOT, 2, 4000) is None
    # the same group with 30% of its dimension's views (under half, 2 groups) is
    assert it.judge(g(3000, 196), g(3000, 196), TOT, TOT, 2, 10000) == "easy"


def test_a_group_gone_to_nothing_is_still_listed() -> None:
    rows = it.group_rows({}, {"Ikat": g(500, 20)}, TOT, TOT, 0)
    assert [(r["name"], r["views"], r["views_before"]) for r in rows] == [("Ikat", 0, 500)]
    assert rows[0]["tag"] is None and rows[0]["per_1000"] is None


# ----------------------------------------------------------------------------- the page
WEEKS = [date(2026, 10, 12) + timedelta(days=7 * i) for i in range(8)]


def week_row(
    w: date, products: dict[str, Any], site: dict[str, int] | None = None, ok: bool = True
) -> dict[str, Any]:
    return {
        "week_start": w.isoformat(),
        "products": products,
        "site_search": site or {},
        "google": {},
        "currency": "USD",
        "states": {"ga4": "ok" if ok else "quota", "gsc": "ok"},
    }


def p(title: str, v: int, u: int, n: int = 0) -> dict[str, Any]:
    return {"t": title, "k": "", "v": v, "c": v // 10, "u": u, "n": n}


def eight_weeks(**override: Any) -> list[dict[str, Any]]:
    rows = []
    for i, w in enumerate(WEEKS):
        recent = i >= 4
        products = {
            "1": p("Red Stripe Tablecloth", 200 if recent else 100, 12 if recent else 5, 9000),
            "2": p("Blue Quilt", 300, 3 if recent else 6, 4000),
            "3": p("Green Napkins", 60, 6, 2000),
        }
        site = {"duvet cover": 4, "table cloth": 10, "ridhi quilt": 30, "lampshade": 3}
        rows.append(week_row(w, products, site if recent else {}, **override))
    return rows


def test_the_page_compares_the_last_four_weeks_with_the_four_before() -> None:
    s = it.summary(eight_weeks(), "ridhi")
    assert s["complete"] is True
    assert s["recent"] == {"from": "2026-11-09", "to": "2026-12-06", "weeks": 4}
    assert s["before"] == {"from": "2026-10-12", "to": "2026-11-08", "weeks": 4}
    assert s["totals"]["views"] == 2240 and s["totals"]["units"] == 84
    assert s["totals"]["per_1000"] == 37.5
    assert [(r["name"], r["dimension"]) for r in s["cards"]["push"]] == [
        ("Tablecloth", "Category"),
        ("Red", "Colour"),
        ("Stripe", "Print"),
    ]
    assert [r["name"] for r in s["cards"]["fix"]] == ["Quilt", "Blue"]
    assert [r["name"] for r in s["cards"]["easy"]] == ["Napkin", "Green"]
    assert s["cards"]["gaps"] == [
        {"words": "duvet cover", "site": 16, "google": 0, "example": "duvet cover"}
    ]
    assert s["print_known"] == pytest.approx(800 / 2240)
    category = next(d for d in s["dimensions"] if d["key"] == "category")
    assert [r["name"] for r in category["rows"]] == ["Quilt", "Tablecloth", "Napkin"]


def test_push_lists_the_biggest_sellers_first() -> None:
    rows = eight_weeks()
    for r in rows[4:]:
        r["products"]["4"] = p("Pink Runner", 150, 10, 90000)  # new: from nothing, sells well
    names = [r["name"] for r in it.summary(rows, "ridhi")["cards"]["push"]]
    assert names[:2] == ["Table runner", "Pink"]  # 360,000 cents each, before 36,000


def test_seven_weeks_give_figures_but_no_verdicts() -> None:
    s = it.summary(eight_weeks()[1:], "ridhi")
    assert s["complete"] is False and s["weeks_stored"] == 7
    assert s["cards"] == {"push": [], "easy": [], "fix": [], "gaps": []}
    assert all(r["tag"] is None for d in s["dimensions"] for r in d["rows"])
    assert s["totals"]["views"] == 2240


def test_a_week_without_ga4_gives_no_verdicts() -> None:
    rows = eight_weeks()
    rows[2] = {**rows[2], "states": {"ga4": "quota", "gsc": "ok"}}
    assert it.summary(rows, "ridhi")["complete"] is False


def test_a_week_ga4_had_no_views_for_is_left_out_of_the_figures() -> None:
    # Cotton Print Club: GA4 answered, but had no product views before mid-November 2026
    rows = eight_weeks()
    rows[0] = {**rows[0], "products": {k: {**v, "v": 0} for k, v in rows[0]["products"].items()}}
    s = it.summary(rows, "ridhi")
    assert s["complete"] is False and s["weeks_usable"] == 7
    assert s["before"]["weeks"] == 3
    # its pieces sold are left out too, so sales and views come from the same weeks
    assert s["totals"]["units_before"] == 3 * (5 + 6 + 6)
    assert all(r["tag"] is None for d in s["dimensions"] for r in d["rows"])


def test_no_weeks_yet() -> None:
    s = it.summary([], "ridhi")
    assert s["weeks_stored"] == 0 and s["totals"] is None and s["dimensions"] == []


def test_a_search_needs_fifteen_searches_to_count() -> None:
    rows = eight_weeks()
    for r in rows[4:]:
        r["site_search"]["oval tablecloth"] = 3  # 12 in four weeks, so not shown
    rows[7]["site_search"]["oval tablecloth"] = 6  # 15
    gaps = it.summary(rows, "ridhi")["cards"]["gaps"]
    assert [x["words"] for x in gaps] == ["duvet cover", "oval tablecloth"]


def test_google_searches_count_from_fifty_showings() -> None:
    rows = eight_weeks()
    for r in rows[4:]:
        r["google"] = {"block print comforter": 13}  # 52
    gaps = it.summary(rows, "ridhi")["cards"]["gaps"]
    assert {
        "words": "comforter",
        "site": 0,
        "google": 52,
        "example": "block print comforter",
    } in gaps


def test_notes_say_what_is_missing() -> None:
    n = it.notes(False, 3, False, {"ga4": "quota", "gsc": "not_configured"})
    assert set(n) == {"switch", "weeks", "ga4", "gsc"}
    assert "3 of 8 weeks" in n["weeks"]
    assert "(quota)" in n["ga4"]
    assert "not set up" in n["gsc"]
    assert it.notes(True, 8, True, {"ga4": "ok", "gsc": "ok"}) == {}
    # eight weeks stored, one without GA4: not "8 of 8 weeks are read"
    weeks = it.notes(True, 8, False, {"ga4": "ok", "gsc": "ok"}, usable=3)["weeks"]
    assert weeks.startswith("GA4 has product views for 3 of the 8 weeks")


def test_the_page_names_the_sql_when_the_table_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    class NoTable:
        cfg = CFG

        def select(self, *a: Any, **k: Any) -> Any:
            raise SupabaseError("schema_missing", "relation does not exist")

    monkeypatch.setattr(it, "cro_client", lambda: NoTable())
    monkeypatch.setattr(it.data, "store_row", lambda store, c: STORE)
    got = it.for_tab("ridhi")
    assert "cro_interest.sql" in got["notes"]["switch"]
    assert got["weeks_stored"] == 0


def test_the_page_reads_the_stored_weeks(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Any] = []

    class Db:
        cfg = CFG

        def select(self, table: str, params: Any, **k: Any) -> Any:
            seen.append((table, dict(params), k))
            return type("R", (), {"rows": eight_weeks()})()

    monkeypatch.setattr(it, "cro_client", lambda: Db())
    monkeypatch.setattr(it.data, "store_row", lambda store, c: STORE)
    got = it.for_tab("ridhi")
    assert got["complete"] is True and got["switched_on"] is True and got["notes"] == {}
    assert seen == [
        (
            it.TABLE,
            {
                "select": "week_start,products,site_search,google,orders,currency,states",
                "store_id": f"eq.{STORE['id']}",
                "order": "week_start.desc",
            },
            {"limit": 8},
        )
    ]

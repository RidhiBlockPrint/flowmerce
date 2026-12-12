"""CRO Homepage ideas, phase 1 (cro/homepage_ideas.py, owner 11 Dec 2026): the store's week, GA4's
bodies and answers (US visitors, our homepage as the previous page), Clarity's homepage figures,
which sites are due, the side-by-side view, the notes, the weekly read and when it runs again. No
network: Supabase is a MockTransport, the sites and GA4 are faked.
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
from flowmerce.modules.cro import homepage_read as hr
from flowmerce.modules.seo.db import run
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient

NY = ZoneInfo("America/New_York")
SUNDAY_LATE = datetime(2026, 12, 13, 23, 59, tzinfo=NY)
MONDAY_MIDNIGHT = datetime(2026, 12, 14, 0, 0, tzinfo=NY)
TUESDAY_NOON = datetime(2026, 12, 15, 12, 0, tzinfo=NY)
SATURDAY_NOON = datetime(2026, 12, 12, 12, 0, tzinfo=NY)
W = (date(2026, 11, 13), date(2026, 12, 10))


@pytest.fixture(autouse=True)
def _switch(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CRO_HOMEPAGE_READ", "true")
    hi._state.clear()
    data._stores.clear()
    run("DELETE FROM app_settings WHERE key LIKE 'cro_homepage_sites:%'")
    yield
    hi._state.clear()
    data._stores.clear()
    run("DELETE FROM app_settings WHERE key LIKE 'cro_homepage_sites:%'")


# ----------------------------------------------------------------------------- the week
@pytest.mark.parametrize(
    ("day", "monday"),
    [
        (date(2026, 12, 14), date(2026, 12, 14)),  # a Monday is its own week
        (date(2026, 12, 13), date(2026, 12, 7)),  # Sunday belongs to the week before
        (date(2026, 12, 31), date(2026, 12, 28)),
        (date(2027, 1, 1), date(2026, 12, 28)),  # the week runs across the new year
        (date(2026, 3, 1), date(2026, 2, 23)),
    ],
)
def test_a_week_starts_on_monday(day: date, monday: date) -> None:
    assert hi.week_start(day) == monday


def test_ga4_reads_the_28_complete_days_before_today() -> None:
    assert hi.window(date(2026, 12, 11)) == W
    assert hi.window(date(2026, 3, 1)) == (date(2026, 2, 1), date(2026, 2, 28))


# ----------------------------------------------------------------------------- GA4 bodies
def _filters(body: dict[str, Any]) -> list[dict[str, Any]]:
    return list(body["dimensionFilter"]["andGroup"]["expressions"])


def test_next_pages_count_us_visitors_whose_previous_page_was_our_homepage() -> None:
    body = hi.next_pages_body(W, "shop.example")
    us, referrer = _filters(body)
    assert us == {"filter": {"fieldName": "country", "stringFilter": {"value": "United States"}}}
    got = {
        (e["filter"]["stringFilter"]["matchType"], e["filter"]["stringFilter"]["value"])
        for e in referrer["orGroup"]["expressions"]
    }
    assert got == {
        ("EXACT", "https://shop.example/"),
        ("BEGINS_WITH", "https://shop.example/?"),
        ("EXACT", "https://www.shop.example/"),
        ("BEGINS_WITH", "https://www.shop.example/?"),
    }
    assert body["dateRanges"] == [{"startDate": "2026-11-13", "endDate": "2026-12-10"}]
    assert [d["name"] for d in body["dimensions"]] == ["deviceCategory", "pagePath"]


def test_visits_are_us_only_and_the_homepage_part_starts_on_the_homepage() -> None:
    home, store = hi.visits_body(W, True), hi.visits_body(W, False)
    assert _filters(store) == [_filters(home)[0]]
    assert _filters(home)[0]["filter"]["fieldName"] == "country"
    assert _filters(home)[1] == {
        "filter": {"fieldName": "landingPage", "stringFilter": {"value": "/"}}
    }
    assert [m["name"] for m in home["metrics"]] == ["sessions", "transactions"]


def ga4(*rows: tuple[list[str], list[float]]) -> dict[str, Any]:
    return {
        "rows": [
            {
                "dimensionValues": [{"value": d} for d in dims],
                "metricValues": [{"value": str(m)} for m in mets],
            }
            for dims, mets in rows
        ]
    }


def test_next_pages_merge_spellings_leave_out_reloads_and_add_up_to_at_most_all() -> None:
    answer = ga4(
        (["mobile", "/collections/Quilts/"], [60]),
        (["mobile", "/collections/quilts?page=2"], [40]),
        (["mobile", "/"], [500]),  # a reload of the homepage
        (["mobile", "/search"], [100]),
        (["desktop", "/search"], [5]),
        (["smart tv", "/search"], [9]),  # not a device the page shows
        (["mobile", "/x"], ["oops"]),  # type: ignore[list-item]
    )
    got = hi.next_pages(answer)
    assert set(got) == {"mobile", "desktop"}
    assert got["mobile"]["views"] == 200
    assert got["mobile"]["pages"] == [
        {"path": "/collections/quilts", "views": 100, "share": 0.5},
        {"path": "/search", "views": 100, "share": 0.5},
    ]
    assert got["desktop"]["pages"] == [{"path": "/search", "views": 5, "share": 1.0}]


def test_only_the_busiest_next_pages_are_kept() -> None:
    rows = [(["mobile", f"/p{n:02d}"], [float(n + 1)]) for n in range(hi.NEXT_SHOWN + 3)]
    pages = hi.next_pages(ga4(*rows))["mobile"]["pages"]
    assert len(pages) == hi.NEXT_SHOWN
    assert pages[0]["path"] == f"/p{hi.NEXT_SHOWN + 2:02d}"
    assert sum(p["share"] for p in pages) < 1


def test_no_ga4_rows_give_no_next_pages() -> None:
    assert hi.next_pages({}) == {}
    assert hi.next_pages(ga4()) == {}


def test_homepage_visits_are_set_against_the_whole_store() -> None:
    home = ga4((["mobile"], [3251, 181]), (["desktop"], [0, 0]))
    store = ga4((["mobile"], [51027, 1505]), (["desktop"], [7399, 361]))
    got = hi.visits(home, store)
    assert got["mobile"] == {
        "home_visits": 3251,
        "home_orders": 181,
        "home_rate": 0.0557,
        "store_visits": 51027,
        "store_orders": 1505,
        "store_rate": 0.0295,
    }
    assert got["desktop"]["home_rate"] is None  # no visits: no rate, never 0
    assert "tablet" not in got


# ----------------------------------------------------------------------------- Clarity
def clarity_row(path: str, device: str, day: int, sessions: int, scroll: float) -> dict[str, Any]:
    start = datetime(2026, 12, day, 5, 13, tzinfo=ZoneInfo("UTC"))
    return {
        "window_start": start.isoformat(),
        "window_end": (start + timedelta(days=1)).isoformat(),
        "page_path": path,
        "device": device,
        "metrics": {
            "Traffic": {"totalSessionCount": sessions},
            "ScrollDepth": {"averageScrollDepth": scroll},
        },
    }


def test_clarity_gives_the_homepage_per_device_and_the_days_it_covers() -> None:
    rows = [
        clarity_row("/", "Mobile", 8, 30, 20.0),
        clarity_row("/", "Mobile", 9, 10, 10.0),
        clarity_row("/", "PC", 9, 5, 40.0),
        clarity_row("/", "Email", 9, 99, 90.0),  # not a device the page shows
        clarity_row("/collections/quilts", "Mobile", 9, 500, 80.0),
    ]
    got = hi.clarity_home(rows)
    assert got is not None
    assert (got["from"], got["to"], got["days"]) == ("2026-12-08", "2026-12-09", 2)
    assert got["devices"]["mobile"]["visits"] == 40
    assert got["devices"]["mobile"]["scroll"] == pytest.approx(17.5)
    assert got["devices"]["desktop"]["visits"] == 5
    assert got["devices"]["tablet"]["visits"] == 0


def test_no_homepage_rows_give_no_clarity_figures() -> None:
    assert hi.clarity_home([clarity_row("/x", "Mobile", 8, 3, 9.0)]) is None
    assert hi.clarity_home([]) is None


# ----------------------------------------------------------------------------- sites due, the view
def test_only_unread_and_failed_sites_are_read_again() -> None:
    listed = ["ours.example", "a.example", "b.example", "c.example", "d.example"]
    stored = {
        "ours.example": "read",
        "a.example": "failed",
        "b.example": "refused",
        "c.example": "not_readable",
    }
    assert hi.sites_due(listed, stored) == ["a.example", "d.example"]
    assert hi.sites_due([], {}) == []


def stored_read(week: str, status: str, *sections: dict[str, Any]) -> dict[str, Any]:
    return {
        "site": "a.example",
        "week_start": week,
        "url": "https://a.example/",
        "status": status,
        "message": "",
        "sections": list(sections),
        "read_at": f"{week}T09:00:00+00:00",
    }


def s(sid: str, *heads: str) -> dict[str, Any]:
    return {"id": sid, "kind": sid, "role": "section", "headings": list(heads)}


def test_a_site_not_read_yet_says_so() -> None:
    got = hi.site_view("a.example", False, [])
    assert got["status"] == "not_read_yet"
    assert got["sections"] == []


def test_the_newest_read_is_compared_with_the_last_good_one() -> None:
    rows = [
        stored_read("2026-12-14", "read", s("hero", "Gifts"), s("new", "Bundles")),
        stored_read("2026-12-07", "failed"),  # skipped: nothing to compare with
        stored_read("2026-11-30", "read", s("hero", "Fall"), s("gone", "Old")),
    ]
    got = hi.site_view("a.example", False, rows)
    assert [x["mark"] for x in got["sections"]] == ["changed", "new"]
    assert got["removed"] == [{"kind": "gone", "headings": ["Old"]}]
    assert got["compared_with"] == "2026-11-30"


def test_a_read_site_carries_its_signals_and_an_unread_one_none() -> None:
    top = {**s("bar"), "role": "top_bar", "text": "Order by Dec 14 for Christmas delivery"}
    got = hi.site_view("a.example", False, [stored_read("2026-12-14", "read", top, s("hero"))])
    assert got["signals"]["order_by"]["words"] == "Order by Dec 14 for Christmas delivery"
    assert got["signals"]["gift_card"] is None
    refused = hi.site_view("a.example", False, [stored_read("2026-12-14", "refused", top)])
    assert refused["signals"] == {}
    assert hi.site_view("a.example", False, [])["signals"] == {}


def test_a_failed_newest_read_shows_its_status_and_no_marks() -> None:
    got = hi.site_view("a.example", True, [stored_read("2026-12-14", "refused")])
    assert (got["status"], got["is_ours"], got["sections"], got["compared_with"]) == (
        "refused",
        True,
        [],
        None,
    )


def test_the_notes_say_what_is_missing() -> None:
    few = {"ga4": None, "ga4_state": "refused", "clarity": {"days": 5}}
    got = hi.notes(False, False, few, 0)
    assert set(got) == {"switch", "brands", "ga4", "clarity"}
    assert "switched off" in got["switch"]
    assert "refused" in got["ga4"]
    assert "5 days" in got["clarity"]
    assert hi.notes(True, False, None, 3) == {"switch": got_nothing()}
    full = {"ga4": {}, "ga4_state": "ok", "clarity": {"days": hi.CLARITY_FULL_DAYS}}
    assert hi.notes(True, True, full, 3) == {}
    assert "1 day " in hi.notes(True, True, {"ga4": {}, "clarity": {"days": 1}}, 1)["clarity"]


def got_nothing() -> str:
    return "Nothing is stored yet: the homepages are read once a week."


# ----------------------------------------------------------------------------- the weekly read
OURS = "ridhiblockprint.com"


class Sites:
    """A fake read_home: each site's status, and which sites were asked for."""

    def __init__(self, status: dict[str, str] | None = None) -> None:
        self.status = status or {}
        self.asked: list[str] = []

    def __call__(self, site: str) -> hr.HomeRead:
        self.asked.append(site)
        st = self.status.get(site, "read")
        return hr.HomeRead(
            st,
            f"https://{site}/",
            "" if st == "read" else "why",
            [{**s("hero"), "links": ["/collections/quilts"]}] if st == "read" else [],
        )


@pytest.fixture
def figures(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    def fake(store: str, local_now: datetime, c: Any, hooks: Any) -> dict[str, Any]:
        calls.append(store)
        return {"period": {}, "ga4": {"next": {}, "visits": {}}, "ga4_state": "ok", "clarity": None}

    monkeypatch.setattr(hi, "read_figures", fake)
    monkeypatch.setattr(hi.clarity, "web_address", lambda b: "www." + OURS)
    # Offers are tested in test_homepage_offers.py; here the table has no offers column yet.
    monkeypatch.setattr(hi.homepage_offers, "column_ready", lambda c, store_id: False)
    return calls


def week_run(db: FakeDb, sites: Sites, now: datetime = SUNDAY_LATE) -> dict[str, Any]:
    conn = behaviour.Connections(SupabaseClient(CFG, httpx.MockTransport(db)), None, lambda x: None)
    return hi.run_if_due("RBP", now, conn, sites)


def test_the_week_reads_our_homepage_first_then_each_brand(figures: list[str]) -> None:
    hr.set_sites("ridhi", ["a.example", "b.example"], frozenset(), "x")
    db, sites = FakeDb(), Sites({"b.example": "refused"})
    got = week_run(db, sites)
    assert sites.asked == [OURS, "a.example", "b.example"]
    saved = [w[3][0] for w in db.posted(hi.READ_TABLE)]
    assert [(r["site"], r["is_ours"], r["status"], r["week_start"]) for r in saved] == [
        (OURS, True, "read", "2026-12-07"),
        ("a.example", False, "read", "2026-12-07"),
        ("b.example", False, "refused", "2026-12-07"),
    ]
    assert saved[0]["store_id"] == STORE["id"]
    # only our own homepage keeps its links ("Where our homepage visitors go")
    assert saved[0]["sections"][0]["links"] == ["/collections/quilts"]
    assert "links" not in saved[1]["sections"][0]
    assert figures == ["RBP"]
    assert [w[3][0]["week_start"] for w in db.posted(hi.IDEA_TABLE)] == ["2026-12-07"]
    assert got["complete"] is True
    deletes = [w for w in db.writes if w[0] == "DELETE"]
    assert {w[2]["week_start"] for w in deletes} == {"lt.2025-11-02"}  # 400 days before the week
    assert week_run(db, sites)["state"] == "not_due"  # done for this week
    assert len(sites.asked) == 3


def test_a_new_week_is_read_from_tuesday_noon(figures: list[str]) -> None:
    hr.set_sites("ridhi", [], frozenset(), "x")
    db, sites = FakeDb(), Sites()
    week_run(db, sites, SUNDAY_LATE)
    assert week_run(db, sites, SUNDAY_LATE + timedelta(seconds=59))["state"] == "not_due"
    assert week_run(db, sites, MONDAY_MIDNIGHT)["state"] == "not_due"  # Sunday's figures not in yet
    assert week_run(db, sites, TUESDAY_NOON - timedelta(seconds=1))["state"] == "not_due"
    got = week_run(db, sites, TUESDAY_NOON)
    assert got["week"] == "2026-12-14"
    assert sites.asked == [OURS, OURS]


def test_sites_already_read_this_week_are_not_read_again(figures: list[str]) -> None:
    hr.set_sites("ridhi", ["a.example", "b.example"], frozenset(), "x")
    db = FakeDb()
    db.tables[hi.READ_TABLE] = [
        {"site": OURS, "status": "read"},
        {"site": "a.example", "status": "failed"},
        {"site": "b.example", "status": "not_readable"},
    ]
    db.tables[hi.IDEA_TABLE] = [{"figures": {"ga4_state": "ok"}}]
    sites = Sites()
    week_run(db, sites)
    assert sites.asked == ["a.example"]
    assert figures == []  # this week's figures are stored already


def test_a_failed_site_or_ga4_makes_the_week_run_again_later(
    figures: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    hr.set_sites("ridhi", ["a.example"], frozenset(), "x")
    db, sites = FakeDb(), Sites({"a.example": "failed"})
    assert week_run(db, sites, SATURDAY_NOON)["complete"] is False
    assert hi._state["RBP"] == {"wait_until": SATURDAY_NOON + hi.RETRY_AFTER}
    assert week_run(db, sites, SATURDAY_NOON + timedelta(hours=1))["state"] == "not_due"
    db.tables[hi.READ_TABLE] = [
        {"site": OURS, "status": "read"},
        {"site": "a.example", "status": "failed"},
    ]
    db.tables[hi.IDEA_TABLE] = [{"figures": {"ga4_state": "refused"}}]  # GA4 failed earlier
    week_run(db, Sites(), SATURDAY_NOON + hi.RETRY_AFTER)
    assert figures == ["RBP", "RBP"]  # read again, as GA4 failed
    assert hi._state["RBP"] == {"done": date(2026, 12, 7)}


def test_a_database_failure_is_logged_and_tried_again_later(figures: list[str]) -> None:
    got = week_run(FakeDb(fail=True), Sites())
    assert got["state"] == "failed"
    assert "wait_until" in hi._state["RBP"]


def test_the_switch_off_reads_nothing(monkeypatch: pytest.MonkeyPatch, figures: list[str]) -> None:
    monkeypatch.setenv("CRO_HOMEPAGE_READ", "false")
    sites = Sites()
    assert week_run(FakeDb(), sites) == {"state": "off"}
    assert sites.asked == []
    assert not hi.switched_on()
    monkeypatch.delenv("CRO_HOMEPAGE_READ")
    assert not hi.switched_on()  # off by default


# ----------------------------------------------------------------------------- the page
def test_the_page_lists_ours_first_then_the_watched_brands_in_order(
    monkeypatch: pytest.MonkeyPatch, figures: list[str]
) -> None:
    hr.set_sites("ridhi", ["b.example", "a.example"], frozenset(), "x")
    db = FakeDb()
    db.tables[hi.READ_TABLE] = [
        {**stored_read("2026-12-07", "read", s("hero")), "site": "a.example"},
        {**stored_read("2026-12-07", "read", s("hero")), "site": OURS},
    ]
    db.tables[hi.IDEA_TABLE] = [
        {"week_start": "2026-12-07", "figures": {"ga4": {}, "ga4_state": "ok", "clarity": None}}
    ]
    asked: list[str] = []

    def seen(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(hi.READ_TABLE):
            asked.append(str(request.url.params.get("site")))
        return db(request)

    monkeypatch.setattr(hi, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(seen)))
    got = hi.for_tab("ridhi")
    # only the sites on the page, so brands watched earlier cannot use up the row limit
    assert asked == [f'in.("{OURS}","b.example","a.example")']
    assert [(x["site"], x["is_ours"], x["status"]) for x in got["sites"]] == [
        (OURS, True, "read"),
        ("b.example", False, "not_read_yet"),
        ("a.example", False, "read"),
    ]
    assert got["figures_week"] == "2026-12-07"
    assert got["notes"] == {"clarity": "Clarity has no stored figures for the homepage yet."}
    assert got["gaps"]["read"] == 1 and got["gaps"]["ours_read"] is True  # b.example not read
    reads = [w for w in db.writes if w[0] != "GET"]
    assert reads == []  # the page writes nothing


def test_the_page_says_where_our_homepage_visitors_go(
    monkeypatch: pytest.MonkeyPatch, figures: list[str]
) -> None:
    hr.set_sites("ridhi", ["a.example"], frozenset(), "x")
    hero = {**s("hero", "Hand block printed"), "links": ["/collections/quilts"]}
    db = FakeDb()
    db.tables[hi.READ_TABLE] = [
        {**stored_read("2026-12-07", "read", {**s("hero"), "links": ["/x"]}), "site": "a.example"},
        {**stored_read("2026-12-07", "failed"), "site": OURS},  # newest, failed
        {**stored_read("2026-11-30", "read", hero), "site": OURS},  # newest good read
    ]
    nxt = {"mobile": {"views": 10, "pages": [{"path": "/collections/quilts", "share": 0.4}]}}
    db.tables[hi.IDEA_TABLE] = [
        {"week_start": "2026-12-07", "figures": {"ga4": {"next": nxt}, "clarity": None}}
    ]
    monkeypatch.setattr(hi, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(db)))
    monkeypatch.setattr(hi.attention, "project_links", lambda brand: {"heatmaps": "h"})
    got = hi.for_tab("ridhi")
    a = got["attention"]
    assert a["state"] == "ok" and a["clarity"] == {"heatmaps": "h"} and a["home"]
    page = a["devices"]["mobile"]["pages"][0]
    assert page["path"] == "/collections/quilts"
    assert page["parts"] == [{"at": 1, "top_bar": False, "name": "Hand block printed"}]
    # the links stay on the server: no column of the side-by-side view carries them
    assert all("links" not in sec for site in got["sites"] for sec in site["sections"])


def test_the_page_counts_what_they_show_and_we_dont(
    monkeypatch: pytest.MonkeyPatch, figures: list[str]
) -> None:
    hr.set_sites("ridhi", ["a.example"], frozenset(), "x")
    gift = {**s("promo"), "text": "Too late to ship? Give a gift card."}
    db = FakeDb()
    db.tables[hi.READ_TABLE] = [
        {**stored_read("2026-12-07", "read", s("hero"), gift), "site": "a.example"},
        {**stored_read("2026-12-07", "read", s("hero")), "site": OURS},
    ]
    db.tables[hi.IDEA_TABLE] = []
    monkeypatch.setattr(hi, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(db)))
    got = hi.for_tab("ridhi")
    assert "gaps" not in got["notes"]
    assert got["gaps"]["gaps"] == 1
    first = got["gaps"]["rows"][0]
    assert first["key"] == "gift_card" and first["gap"] is True
    assert first["brands"][0]["site"] == "a.example" and first["brands"][0]["at"] == 2


def test_the_page_says_when_no_watched_brand_was_read(
    monkeypatch: pytest.MonkeyPatch, figures: list[str]
) -> None:
    hr.set_sites("ridhi", ["a.example"], frozenset(), "x")
    db = FakeDb()
    db.tables[hi.READ_TABLE] = [
        {**stored_read("2026-12-07", "refused"), "site": "a.example"},
        {**stored_read("2026-12-07", "read", s("hero")), "site": OURS},
    ]
    db.tables[hi.IDEA_TABLE] = []
    monkeypatch.setattr(hi, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(db)))
    got = hi.for_tab("ridhi")
    assert got["gaps"]["read"] == 0
    assert "nothing to compare" in got["notes"]["gaps"]


def test_the_page_explains_missing_tables(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        if table == "store":
            return httpx.Response(200, json=[STORE], headers={"content-range": "*/1"})
        return httpx.Response(404, json={"code": "42P01", "message": "relation does not exist"})

    monkeypatch.setattr(hi, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(missing)))
    got = hi.for_tab("ridhi")
    assert got["sites"] == []
    assert got["gaps"] is None
    assert got["attention"] is None
    assert "could not be read" in got["notes"]["switch"]


# ---------------------------------------------------------------- from the competitor list
def competitor(name: str, website: str | None, **kw: Any) -> dict[str, Any]:
    return {
        "name": name,
        "website": website,
        "kind": "direct",
        "competes_with": "both",
        "active": True,
        **kw,
    }


def test_the_watch_list_can_take_direct_competitors_with_a_website() -> None:
    rows = [
        competitor("August Table", "https://www.augusttable.com"),
        competitor("Juliska", "https://juliska.com"),
        competitor("Juliska again", "https://www.juliska.com"),  # same site once
        competitor("Ya Living", None),
        competitor("Les Indiennes", ""),
        competitor("Brooklinen", "https://brooklinen.com", kind="inspiration"),
        competitor("Old", "https://old.example", active=False),
        competitor("CPC only", "https://cpc-rival.example", competes_with="cpc"),
        competitor("Us", "https://www.ridhiblockprint.com"),
    ]
    got = hi.suggest(rows, "ridhi", frozenset({"www.ridhiblockprint.com"}))
    assert got["brands"] == [
        {"name": "August Table", "site": "augusttable.com"},
        {"name": "Juliska", "site": "juliska.com"},
    ]
    assert got["no_website"] == 2
    cpc = hi.suggest(rows, "cpc", frozenset())
    assert {"name": "CPC only", "site": "cpc-rival.example"} in cpc["brands"]
    assert hi.suggest([], "ridhi", frozenset()) == {"brands": [], "no_website": 0}


def test_suggestions_refuse_an_unknown_brand() -> None:
    with pytest.raises(HttpError) as e:
        hi.suggested_sites("nobody")
    assert e.value.status == 400


def test_suggestions_read_nothing_while_competitors_are_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_db() -> SupabaseClient:
        raise AssertionError("the competitor list must not be read while switched off")

    monkeypatch.delenv("CRO_COMPETITORS", raising=False)
    monkeypatch.setattr(hi, "cro_client", no_db)
    got = hi.suggested_sites("ridhi")
    assert got["brands"] == [] and "CRO_COMPETITORS" in got["off"]


def test_suggestions_read_the_competitor_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CRO_COMPETITORS", "on")
    db = FakeDb()
    db.tables["competitor"] = [competitor("August Table", "https://augusttable.com")]
    monkeypatch.setattr(hi, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(db)))
    got = hi.suggested_sites("ridhi")
    assert got["brands"] == [{"name": "August Table", "site": "augusttable.com"}]
    assert got["off"] is None


def test_a_failed_newest_read_does_not_show_every_section_as_gone() -> None:
    rows = [
        stored_read("2026-12-14", "failed"),
        stored_read("2026-12-07", "read", s("hero", "Gifts")),
    ]
    got = hi.site_view("a.example", False, rows)
    assert (got["status"], got["sections"], got["removed"], got["compared_with"]) == (
        "failed",
        [],
        [],
        None,
    )


def test_the_figures_cover_the_four_whole_weeks_before_this_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(hi.google, "ga4_configured", lambda b: False)
    monkeypatch.setattr(hi.clarity, "web_address", lambda b: "www." + OURS)
    monkeypatch.setattr(hi.data, "store_row", lambda store, c: STORE)
    monkeypatch.setattr(hi.attention, "stored", lambda store_id, today, c: [])
    thursday = datetime(2026, 12, 10, 9, 0, tzinfo=NY)
    got = hi.read_figures("RBP", thursday, None, None)  # type: ignore[arg-type]
    assert got["period"] == {"from": "2026-11-09", "to": "2026-12-06"}  # Monday to Sunday
    assert (got["ga4_state"], got["clarity"]) == ("not_configured", None)

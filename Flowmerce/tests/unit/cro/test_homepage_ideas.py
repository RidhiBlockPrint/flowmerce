"""CRO Homepage ideas, phase 1 (cro/homepage_ideas.py, owner 11 Dec 2026): the store's week, GA4's
bodies and answers (US visitors, our homepage as the previous page), Clarity's homepage figures,
which sites are due, the side-by-side view, the notes, the weekly read and when it runs again. No
network: Supabase is a MockTransport, the sites and GA4 are faked.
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
from flowmerce.modules.cro import homepage_ideas as hi
from flowmerce.modules.cro import homepage_read as hr
from flowmerce.modules.seo.db import run
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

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
    hi._checked.clear()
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


class SitesWithText(Sites):
    """A fake read_home whose pages carry their HTML, as the real one does."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.text = text

    def __call__(self, site: str) -> hr.HomeRead:
        got = super().__call__(site)
        return hr.HomeRead(got.status, got.url, got.message, got.sections, self.text)


OUR_PAGE = "<script>fbq('init', '111111111111111');</script><script>var g = 'GTM-AAAAA';</script>"


def test_with_tap_checks_on_our_homepage_tools_are_kept_once(
    figures: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CRO_TAP_CHECKS", "on")
    monkeypatch.setattr(
        hi.tap_facts.homepage_read, "read_file", lambda url: hr.FileRead("failed", url, "x")
    )
    hr.set_sites("ridhi", ["a.example"], frozenset(), "x")
    db = FakeDb()
    week_run(db, SitesWithText(OUR_PAGE))
    ((_, _, _, rows),) = db.posted("cro_site_check")  # ours only, not the other brand's page
    home = rows[0]["home"]
    assert home["pixels"] == ["111111111111111"] and home["gtm"] == ["GTM-AAAAA"]
    assert home["pixel_settings"]["111111111111111"]["state"] == "not_read"
    assert rows[0]["home_day"] == "2026-12-13"


def test_with_tap_checks_off_the_week_saves_no_tools(
    figures: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CRO_TAP_CHECKS", raising=False)  # whatever this computer's .env says
    db = FakeDb()
    week_run(db, SitesWithText(OUR_PAGE))
    assert db.posted("cro_site_check") == []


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


# ----------------------------------------------------------------------------- check again now
CHECKED = datetime(2026, 12, 18, 6, 0, tzinfo=UTC)  # Friday, 1 am in New York


@pytest.fixture
def check_db(monkeypatch: pytest.MonkeyPatch, figures: list[str]) -> FakeDb:
    db = FakeDb()
    monkeypatch.setenv("CRO_TAP_CHECKS", "off")
    monkeypatch.setattr(hi, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(db)))
    return db


def test_check_again_reads_only_our_homepage_and_keeps_it_in_the_weeks_row(
    check_db: FakeDb, figures: list[str]
) -> None:
    hr.set_sites("ridhi", ["a.example"], frozenset(), "x")
    sites = Sites()
    got = hi.check_now("ridhi", CHECKED, sites)
    assert sites.asked == [OURS]
    ((_, _, params, rows),) = check_db.posted(hi.READ_TABLE)
    assert params["on_conflict"] == "store_id,week_start,site"  # over the week's row, no second
    [row] = rows
    assert (row["site"], row["is_ours"], row["status"]) == (OURS, True, "read")
    assert row["week_start"] == "2026-12-14" and row["store_id"] == STORE["id"]
    assert row["sections"][0]["links"] == ["/collections/quilts"]
    assert "offers" not in row  # the table has no offers column here
    assert got == {"site": OURS, "read_at": row["read_at"]}
    assert figures == [] and check_db.posted(hi.IDEA_TABLE) == []  # no figures, marks or ideas


def test_check_again_renews_the_offers_and_leaves_the_tap_checks_to_the_week(
    check_db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CRO_TAP_CHECKS", "on")
    monkeypatch.setattr(hi.homepage_offers, "column_ready", lambda c, store_id: True)
    monkeypatch.setattr(hi.homepage_offers, "offers", lambda sections: {"codes": ["XMAS15"]})
    hi.check_now("ridhi", CHECKED, SitesWithText(OUR_PAGE))
    assert check_db.posted(hi.READ_TABLE)[0][3][0]["offers"] == {"codes": ["XMAS15"]}
    assert check_db.posted("cro_site_check") == []  # its extra files would keep the person waiting


@pytest.mark.parametrize("status", ["refused", "not_readable", "failed"])
def test_a_check_that_does_not_work_keeps_the_stored_read(check_db: FakeDb, status: str) -> None:
    with pytest.raises(hi.CheckError, match="could not be checked. why Nothing was changed"):
        hi.check_now("ridhi", CHECKED, Sites({OURS: status}))
    assert check_db.writes == []


def test_check_again_waits_a_minute_per_store(check_db: FakeDb) -> None:
    sites = Sites()
    hi.check_now("ridhi", CHECKED, sites)
    with pytest.raises(hi.CheckError, match="Try again in a minute"):
        hi.check_now("ridhi", CHECKED + timedelta(seconds=59), sites)
    hi.check_now("cpc", CHECKED + timedelta(seconds=59), sites)  # the other store's own minute
    assert len(sites.asked) == 2
    hi.check_now("ridhi", CHECKED + timedelta(seconds=60), sites)
    assert len(sites.asked) == 3


def test_check_again_reads_nothing_when_it_cannot_run(
    check_db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    sites = Sites()
    monkeypatch.setattr(hi.clarity, "web_address", lambda b: "")
    with pytest.raises(hi.CheckError, match="no website address"):
        hi.check_now("ridhi", CHECKED, sites)
    monkeypatch.setenv("CRO_HOMEPAGE_READ", "false")
    with pytest.raises(hi.CheckError, match="switched off"):
        hi.check_now("ridhi", CHECKED, sites)
    assert sites.asked == [] and check_db.writes == []


def test_check_again_asks_the_database_before_the_website(check_db: FakeDb) -> None:
    check_db.fail = True
    sites = Sites()
    with pytest.raises(SupabaseError):
        hi.check_now("ridhi", CHECKED, sites)
    assert sites.asked == []


def test_a_check_belongs_to_the_stores_own_week(check_db: FakeDb) -> None:
    hi.check_now("ridhi", datetime(2026, 12, 14, 3, 0, tzinfo=UTC), Sites())  # Sunday in New York
    assert check_db.posted(hi.READ_TABLE)[0][3][0]["week_start"] == "2026-12-07"


OPENS = hi.round_opens(date(2026, 12, 14), NY)


def test_the_week_opens_on_tuesday_noon_in_the_stores_time() -> None:
    assert OPENS == TUESDAY_NOON
    assert hi.too_early({"read_at": "2026-12-15T16:59:59+00:00"}, OPENS)
    assert not hi.too_early({"read_at": "2026-12-15T17:00:00Z"}, OPENS)
    assert not hi.too_early({"read_at": None}, OPENS)


def our_row(read_at: str, status: str = "read") -> dict[str, Any]:
    return {"site": OURS, "status": status, "read_at": read_at}


def test_a_monday_check_does_not_stand_in_for_the_weeks_own_read(figures: list[str]) -> None:
    hr.set_sites("ridhi", [], frozenset(), "x")
    db, sites = FakeDb(), Sites()
    db.tables[hi.READ_TABLE] = [our_row("2026-12-14T15:00:00+00:00")]
    week_run(db, sites, TUESDAY_NOON)
    assert sites.asked == [OURS]
    assert db.posted(hi.READ_TABLE)[0][3][0]["week_start"] == "2026-12-14"  # over the check
    hi._state.clear()
    db.tables[hi.READ_TABLE] = [our_row("2026-12-15T17:00:00+00:00")]
    week_run(db, sites, TUESDAY_NOON + timedelta(hours=1))
    assert sites.asked == [OURS]  # checked after the week opened: not read again


def test_a_failed_weekly_read_keeps_a_good_check_and_is_tried_again(figures: list[str]) -> None:
    hr.set_sites("ridhi", [], frozenset(), "x")
    db = FakeDb()
    db.tables[hi.READ_TABLE] = [our_row("2026-12-14T15:00:00+00:00")]
    got = week_run(db, Sites({OURS: "failed"}), TUESDAY_NOON)
    assert db.posted(hi.READ_TABLE) == [] and got["complete"] is False
    # no good read to keep: the failure is stored, as before
    db.tables[hi.READ_TABLE] = [our_row("2026-12-14T15:00:00+00:00", "failed")]
    hi._state.clear()
    week_run(db, Sites({OURS: "failed"}), TUESDAY_NOON)
    assert db.posted(hi.READ_TABLE)[0][3][0]["status"] == "failed"


def test_a_failed_brand_is_stored_whatever_our_own_row_says(figures: list[str]) -> None:
    hr.set_sites("ridhi", ["a.example"], frozenset(), "x")
    db = FakeDb()
    db.tables[hi.READ_TABLE] = [our_row("2026-12-15T17:30:00+00:00")]
    week_run(db, Sites({"a.example": "failed"}), TUESDAY_NOON + timedelta(hours=1))
    assert [w[3][0]["site"] for w in db.posted(hi.READ_TABLE)] == ["a.example"]


def test_a_second_press_never_claims_a_check_that_did_not_happen(check_db: FakeDb) -> None:
    check_db.fail = True
    with pytest.raises(SupabaseError):
        hi.check_now("ridhi", CHECKED, Sites())
    with pytest.raises(hi.CheckError, match="A check was started less than a minute ago"):
        hi.check_now("ridhi", CHECKED + timedelta(seconds=10), Sites())


def test_the_check_route_needs_the_csrf_header_and_says_why_it_cannot_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.fixtures.seo import local_client

    from flowmerce.modules.seo.app import create_app

    monkeypatch.setenv("CRO_HOMEPAGE_READ", "false")
    c = local_client(create_app())
    url = "/api/cro/homepage-ideas/check?brand=ridhi"
    header = {"X-Requested-With": "blog-ops"}
    assert c.post(url).status_code == 403
    r = c.post(url, headers=header)
    assert r.status_code == 400 and "CRO_HOMEPAGE_READ" in r.json()["error"]
    assert c.post(url.replace("ridhi", "nope"), headers=header).status_code == 400
    done = {"site": OURS, "read_at": "2026-12-18T06:00:00+00:00"}
    monkeypatch.setattr(hi, "check_now", lambda brand, now: done)
    logged: list[str] = []
    monkeypatch.setattr("flowmerce.modules.cro.api.audit", lambda *a, **k: logged.append(a[1]))
    assert c.post(url, headers=header).json() == done
    assert logged == ["cro.homepage_check"]


class WeekDb(FakeDb):
    """FakeDb that answers a read of one week (`week_start=eq.`) with that week's rows only."""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        week = request.url.params.get("week_start", "")
        if request.method == "GET" and week.startswith("eq."):
            table = request.url.path.rsplit("/", 1)[-1]
            rows = [r for r in self.tables.get(table, []) if r.get("week_start") == week[3:]]
            return httpx.Response(200, json=rows, headers={"content-range": f"*/{len(rows)}"})
        return super().__call__(request)


def test_a_new_week_starts_with_the_teams_current_marks(figures: list[str]) -> None:
    hr.set_sites("ridhi", [], frozenset(), "x")
    db = WeekDb()
    done = {"state": "done", "at": "2026-11-20T10:00:00+00:00", "by": "x", "live": "2026-11-20"}
    db.tables[hi.IDEA_TABLE] = [
        {"week_start": "2026-11-30", "marks": {"press": {"state": "undone", "at": "2026-12-01"}}},
        {
            "week_start": "2026-11-16",
            "marks": {"gift_card": done, "press": {"state": "not_for_us", "at": "2026-11-17"}},
        },
    ]
    week_run(db, Sites({}))
    [row] = [w[3][0] for w in db.posted(hi.IDEA_TABLE)]
    assert row["week_start"] == "2026-12-07" and row["marks"] == {"gift_card": done}


def test_a_retried_week_keeps_marks_made_since(figures: list[str]) -> None:
    hr.set_sites("ridhi", [], frozenset(), "x")
    db = WeekDb()
    db.tables[hi.IDEA_TABLE] = [
        {"week_start": "2026-12-07", "figures": {"ga4_state": "error"}, "marks": {"press": {}}},
    ]
    week_run(db, Sites({}))
    [row] = [w[3][0] for w in db.posted(hi.IDEA_TABLE)]
    assert "marks" not in row  # the figures are read again; the row's marks are left alone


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


# ----------------------------------------------------------------------------- did it work
DONE_AT = datetime(2026, 12, 15, 3, 0, tzinfo=UTC)  # 22:00 on Monday 14 Dec in New York


def m(state: str, at: str, **more: Any) -> dict[str, Any]:
    return {"state": state, "at": at, "by": "x", "label": "L", **more}


def test_the_newest_mark_of_an_idea_wins_across_the_weeks() -> None:
    rows = [
        {
            "week_start": "2026-12-14",
            "marks": {"gift_guide": m("undone", "2026-12-14T09:00:00+00:00")},
        },
        {
            "week_start": "2026-12-07",
            "marks": {
                "gift_guide": m("done", "2026-12-08T09:00:00+00:00", live="2026-12-08"),
                "press": m("not_for_us", "2026-12-08T10:00:00+00:00"),
                "rating": "junk",
                "loyalty": m("maybe", "2026-12-09T10:00:00+00:00"),
            },
        },
        {"week_start": "2026-11-30", "marks": {"press": m("done", "2026-12-01T09:00:00+00:00")}},
        {"week_start": "2026-11-23", "marks": None},
    ]
    got = hi.merged_marks(rows)
    assert set(got) == {"press"}  # gift_guide was undone later; junk and unknown states left out
    assert got["press"]["state"] == "not_for_us"  # newer than the done of 1 Dec


@pytest.mark.parametrize(
    ("live", "today", "day", "ready", "ends"),
    [
        (date(2026, 12, 14), date(2026, 12, 14), 0, False, "2026-12-27"),  # the day itself
        (date(2026, 12, 14), date(2026, 12, 19), 5, False, "2026-12-27"),
        (date(2026, 12, 14), date(2026, 12, 27), 13, False, "2026-12-27"),  # last day not over
        (date(2026, 12, 14), date(2026, 12, 28), 14, True, "2026-12-27"),
        (date(2026, 12, 14), date(2027, 2, 1), 14, True, "2026-12-27"),  # never past 14
        (date(2026, 12, 25), date(2027, 1, 2), 8, False, "2027-01-07"),  # across the year end
        (date(2027, 2, 20), date(2027, 3, 1), 9, False, "2027-03-05"),  # across February's end
    ],
)
def test_a_check_counts_the_complete_days_up_to_yesterday(
    live: date, today: date, day: int, ready: bool, ends: str
) -> None:
    assert hi.check_state(live, today) == {"day": day, "days": 14, "ends": ends, "ready": ready}


def fig_row(
    week: str, first: str, last: str, mobile: float | None, ga4: bool = True
) -> dict[str, Any]:
    visits = {
        "mobile": {"home_rate": mobile, "home_visits": 3000},
        "desktop": {"home_rate": 0.08, "home_visits": 1500},
        "tablet": {"home_rate": 0.5, "home_visits": 9},
    }
    return {
        "week_start": week,
        "figures": {
            "period": {"from": first, "to": last},
            "ga4": {"visits": visits} if ga4 else None,
        },
    }


def test_before_and_after_use_only_weeks_wholly_before_or_after_the_change() -> None:
    rows = [
        fig_row("2027-01-18", "2026-12-21", "2027-01-17", 0.07),  # starts after: not the first
        fig_row("2027-01-11", "2026-12-14", "2027-01-10", 0.065),  # first wholly after
        fig_row("2027-01-04", "2026-12-07", "2027-01-03", 0.9),  # half and half: never used
        fig_row("2026-12-15", "2026-11-17", "2026-12-14", 0.3),  # ends on the day: not before
        fig_row("2026-12-14", "2026-11-16", "2026-12-13", 0.0557),  # newest wholly before
        fig_row("2026-12-07", "2026-11-09", "2026-12-06", 0.05),
        fig_row("2026-11-30", "2026-11-02", "2026-11-29", 0.04, ga4=False),
    ]
    got = hi.weekly_before_after(rows, date(2026, 12, 14))
    assert got["before"] is not None and got["after"] is not None
    assert got["before"]["devices"]["mobile"] == {"rate": 0.0557, "visits": 3000}
    assert got["after"]["devices"]["mobile"]["rate"] == 0.065
    assert set(got["before"]["devices"]) == {"mobile", "desktop"}  # tablets are too few to show
    assert got["after_from"] == "2027-01-12"  # Monday 11 Jan is 28 days on; read the Tuesday


def test_only_changes_marked_done_are_listed_newest_first() -> None:
    marks = {
        "press": m("not_for_us", "2026-12-09T08:00:00+00:00", live="2026-12-09"),
        "gift_guide": m("done", "2026-12-08T08:00:00+00:00", live="2026-12-08"),
        "gift_card": m("done", "2026-12-10T08:00:00+00:00", live="2026-12-10"),
        "rating": m("done", "2026-12-10T08:00:00+00:00"),  # no day: left out
    }
    got = hi.changes_made(marks, [], date(2026, 12, 14))
    assert [c["key"] for c in got] == ["gift_card", "gift_guide"]
    assert [c["check"]["day"] for c in got] == [4, 6]


def test_without_weeks_after_the_page_says_when_they_come() -> None:
    rows = [fig_row("2026-12-14", "2026-11-16", "2026-12-13", 0.0557)]
    tuesday = hi.weekly_before_after(rows, date(2026, 12, 15))  # a Tuesday change
    assert tuesday["after"] is None and tuesday["after_from"] == "2027-01-19"
    assert hi.weekly_before_after([], date(2026, 12, 15))["before"] is None


class Store:
    """The change log and Experiments as data.py sees them, in memory."""

    def __init__(self) -> None:
        self.lines: list[dict[str, Any]] = []
        self.checks: list[dict[str, Any]] = []

    def change_log(self, store: str, since: str, c: Any = None) -> list[dict[str, Any]]:
        return [x for x in self.lines if x["entry_date"] >= since]

    def add_change(self, row: dict[str, Any], c: Any = None) -> dict[str, Any]:
        self.lines.append({**row, "id": f"line-{len(self.lines) + 1}"})
        return self.lines[-1]

    def experiments(self, store: str, c: Any = None) -> list[dict[str, Any]]:
        return list(self.checks)

    def add_experiment(self, row: dict[str, Any], c: Any = None) -> dict[str, Any]:
        self.checks.append({**row, "id": f"check-{len(self.checks) + 1}"})
        return self.checks[-1]


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    got = Store()
    monkeypatch.setattr(hi.data, "store_row", lambda store, c=None: STORE)
    for name in ("change_log", "add_change", "experiments", "add_experiment"):
        monkeypatch.setattr(hi.data, name, getattr(got, name))
    return got


def marked(db: FakeDb, body: dict[str, Any], now: datetime = DONE_AT) -> dict[str, Any]:
    return hi.mark(
        "ridhi", body, "maya@ridhi.example", now, SupabaseClient(CFG, httpx.MockTransport(db))
    )


def idea_db(*rows: dict[str, Any]) -> FakeDb:
    db = FakeDb()
    db.tables[hi.IDEA_TABLE] = list(rows)
    return db


def test_we_did_this_logs_the_change_and_starts_one_14_day_check(store: Store) -> None:
    old = {"press": m("not_for_us", "2026-12-08T10:00:00+00:00")}
    db = idea_db(
        {"week_start": "2026-12-14", "marks": old}, {"week_start": "2026-12-07", "marks": {}}
    )
    got = marked(db, {"key": "gift_guide", "state": "done", "note": "  Gifts under $50  "})
    # no day given: today in the store's own time (still 14 Dec in New York, 15 Dec in UTC)
    assert got["created"] is True and got["mark"]["live"] == "2026-12-14"
    assert store.lines == [
        {
            "store": "RBP",
            "entry_date": "2026-12-14",
            "change": "Homepage: Gift guide (Gifts under $50)",
            "area": "theme",
            "owner": None,
            "created_by": "maya@ridhi.example",
            "id": "line-1",
        }
    ]
    [check] = store.checks
    assert (check["page_path"], check["metric"], check["start_date"], check["end_date"]) == (
        "/",
        "conversion_rate",
        "2026-12-14",
        "2026-12-27",
    )
    assert check["rec_key"] == "homepage:gift_guide" and check["name"] == "Homepage: Gift guide"
    [(method, table, params, body)] = [w for w in db.writes if w[0] != "GET"]
    assert (method, table) == ("PATCH", hi.IDEA_TABLE)
    assert params["week_start"] == "eq.2026-12-14"  # the newest stored week
    assert body["marks"]["press"] == old["press"]  # other marks kept
    saved = body["marks"]["gift_guide"]
    assert (
        saved["state"],
        saved["by"],
        saved["note"],
        saved["change_id"],
        saved["experiment_id"],
    ) == (
        "done",
        "maya@ridhi.example",
        "Gifts under $50",
        "line-1",
        "check-1",
    )
    assert saved["at"] == "2026-12-15T03:00:00+00:00"


def test_we_did_this_twice_keeps_the_first_mark_and_one_check(store: Store) -> None:
    first = m("done", "2026-12-10T10:00:00+00:00", live="2026-12-10")
    db = idea_db({"week_start": "2026-12-14", "marks": {"gift_guide": first}})
    got = marked(db, {"key": "gift_guide", "state": "done", "live": "2026-12-12"})
    assert got == {"key": "gift_guide", "mark": first, "created": False}
    assert store.lines == [] and store.checks == []
    assert [w for w in db.writes if w[0] != "GET"] == []


def test_a_retry_after_a_half_saved_try_reuses_the_line_and_the_check(store: Store) -> None:
    # another change the same day, and this idea's check from an earlier try at another day
    store.lines.append({"entry_date": "2026-12-12", "change": "New theme", "id": "line-8"})
    store.lines.append(
        {"entry_date": "2026-12-12", "change": "Homepage: Gift card", "id": "line-9"}
    )
    store.checks.append({"rec_key": "homepage:gift_card", "start_date": "2026-12-01", "id": "old"})
    store.checks.append(
        {"rec_key": "homepage:gift_card", "start_date": "2026-12-12", "id": "check-9"}
    )
    db = idea_db({"week_start": "2026-12-14", "marks": {}})
    got = marked(db, {"key": "gift_card", "state": "done", "live": "2026-12-12"})
    assert (got["mark"]["change_id"], got["mark"]["experiment_id"]) == ("line-9", "check-9")
    assert len(store.lines) == 2 and len(store.checks) == 2


def test_a_retry_with_the_note_changed_still_reuses_the_line(store: Store) -> None:
    store.lines.append(
        {"entry_date": "2026-12-12", "change": "Homepage: Gift card (old)", "id": "l"}
    )
    db = idea_db({"week_start": "2026-12-14", "marks": {}})
    got = marked(db, {"key": "gift_card", "state": "done", "live": "2026-12-12", "note": "new"})
    assert got["mark"]["change_id"] == "l" and len(store.lines) == 1


@pytest.mark.parametrize("zone", [None, "", "Mars/Olympus", "../etc/zone"])
def test_a_store_without_a_usable_time_zone_counts_days_in_utc(zone: str | None) -> None:
    assert hi.store_today({"timezone": zone}, DONE_AT) == date(2026, 12, 15)
    assert hi.store_today({"timezone": "America/New_York"}, DONE_AT) == date(2026, 12, 14)


def test_not_for_us_and_undo_only_save_the_mark(store: Store) -> None:
    db = idea_db({"week_start": "2026-12-14", "marks": {}})
    got = marked(db, {"key": "press", "state": "not_for_us"})
    assert got["mark"]["state"] == "not_for_us" and got["created"] is False
    undone = marked(db, {"key": "press", "state": "undone"})
    assert undone["mark"] is None
    assert store.lines == [] and store.checks == []
    states = [w[3]["marks"]["press"]["state"] for w in db.writes if w[0] == "PATCH"]
    assert states == ["not_for_us", "undone"]


@pytest.mark.parametrize(
    ("body", "words"),
    [
        ({"key": "nope", "state": "done"}, "Choose one of the ideas"),
        ({"key": "press", "state": "maybe"}, "'done', 'not_for_us' or 'undone'"),
        ({"key": "press", "state": "done", "live": "15/12/2026"}, "like 2026-12-14"),
        ({"key": "press", "state": "done", "live": "2026-12-15"}, "cannot be after today"),
        ({"key": "press", "state": "done", "live": "2026-10-14"}, "within the last 60 days"),
    ],
)
def test_a_mark_that_cannot_be_saved_says_what_to_do(
    store: Store, body: dict[str, Any], words: str
) -> None:
    db = idea_db({"week_start": "2026-12-14", "marks": {}})
    with pytest.raises(hi.MarkError, match=words):
        marked(db, body)
    assert store.lines == [] and store.checks == []
    assert [w for w in db.writes if w[0] != "GET"] == []


def test_the_oldest_day_allowed_is_60_days_back(store: Store) -> None:
    db = idea_db({"week_start": "2026-12-14", "marks": {}})
    got = marked(db, {"key": "press", "state": "done", "live": "2026-10-15"})
    assert got["mark"]["live"] == "2026-10-15"


def test_no_mark_before_the_first_weekly_read(store: Store) -> None:
    with pytest.raises(hi.MarkError, match="first weekly read"):
        marked(idea_db(), {"key": "press", "state": "not_for_us"})


def test_the_page_carries_the_marks_and_the_changes_made(
    monkeypatch: pytest.MonkeyPatch, figures: list[str]
) -> None:
    hr.set_sites("ridhi", ["a.example"], frozenset(), "x")
    db = FakeDb()
    db.tables[hi.READ_TABLE] = [{**stored_read("2026-12-14", "read", s("hero")), "site": OURS}]
    done = m("done", "2026-12-08T10:00:00+00:00", live="2026-12-08")
    db.tables[hi.IDEA_TABLE] = [
        {
            **fig_row("2026-12-14", "2026-11-16", "2026-12-13", 0.06),
            "marks": {"press": m("undone", "2026-12-14T08:00:00+00:00")},
        },
        {
            **fig_row("2026-12-07", "2026-11-09", "2026-12-06", 0.05),
            "marks": {"gift_guide": done, "press": m("not_for_us", "2026-12-07T08:00:00+00:00")},
        },
    ]
    monkeypatch.setattr(hi, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(db)))
    got = hi.for_tab("ridhi", DONE_AT)
    assert set(got["marks"]) == {"gift_guide"}
    [change] = got["changes"]
    assert change["key"] == "gift_guide" and change["check"]["day"] == 6  # 8 to 13 Dec measured
    assert change["weekly"]["before"]["devices"]["mobile"]["rate"] == 0.05  # ends 6 Dec
    assert got["figures_week"] == "2026-12-14"  # the figures still come from the newest week
    assert [w for w in db.writes if w[0] != "GET"] == []  # the page writes nothing


def test_the_mark_route_needs_the_csrf_header_and_a_known_idea(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.fixtures.seo import local_client

    from flowmerce.modules.cro.config import set_cro_client
    from flowmerce.modules.seo.app import create_app
    from flowmerce.modules.shipping.config import ShippingConfig

    set_cro_client(SupabaseClient(ShippingConfig("", "", "cro", 5, 0)))
    try:
        c = local_client(create_app())
        url = "/api/cro/homepage-ideas/mark?brand=ridhi"
        assert c.post(url, json={"key": "press", "state": "done"}).status_code == 403
        r = c.post(
            url, json={"key": "nope", "state": "done"}, headers={"X-Requested-With": "blog-ops"}
        )
        assert r.status_code == 400 and "Choose one of the ideas" in r.json()["error"]
        bad = c.post(
            url.replace("ridhi", "nope"), json={}, headers={"X-Requested-With": "blog-ops"}
        )
        assert bad.status_code == 400
    finally:
        set_cro_client(None)

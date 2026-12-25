"""CRO Page attention (cro/attention.py, owner 11 Dec 2026): each page's Clarity figures per device,
busiest first, the pages too quiet to judge, each beside the pages like it, the stored days read
and the Open in Clarity links. No network: Supabase is a MockTransport over FakeDb.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, timedelta
from typing import Any

import httpx
import pytest
from tests.unit.cro.test_behaviour import CFG, FakeDb

from flowmerce.modules.cro import attention, clarity, data
from flowmerce.modules.cro.service import RangeQuery
from flowmerce.modules.shipping.supabase import SupabaseClient

TODAY = date(2026, 12, 11)
LAST_WEEK = RangeQuery(last=7, last_includes_today=False)  # as the page opens


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.delenv("RIDHI_CLARITY_PROJECT_ID", raising=False)
    monkeypatch.delenv("CPC_CLARITY_PROJECT_ID", raising=False)
    monkeypatch.setattr(clarity, "web_address", lambda b: "ridhi.example")
    data._stores.clear()
    yield
    data._stores.clear()


def block(sessions: float, percent: float) -> dict[str, float]:
    return {"sessionsCount": sessions, "sessionsWithMetricPercentage": percent}


def row(
    path: str = "/a",
    device: str = "all",
    visits: float = 100,
    quick: float = 0,
    rage: float = 0,
    dead: float = 0,
    errors: float = 0,
    scroll: float | None = 50,
    time: float | None = 60,
    active: float | None = 20,
    day: date = date(2026, 12, 9),
) -> dict[str, Any]:
    """One stored Clarity row (as_row's shape) covering `day` (Clarity reads just after midnight
    New York time, 05:00 UTC)."""
    start = datetime(day.year, day.month, day.day, 5, tzinfo=None)
    engagement = {} if time is None else {"totalTime": time, "activeTime": active}
    return {
        "window_start": f"{start.isoformat()}+00:00",
        "window_end": f"{(start + timedelta(hours=24)).isoformat()}+00:00",
        "page_path": path,
        "device": device,
        "metrics": {
            "Traffic": {"totalSessionCount": visits},
            "ScrollDepth": {} if scroll is None else {"averageScrollDepth": scroll},
            "EngagementTime": engagement,
            "RageClickCount": block(visits, rage),
            "DeadClickCount": block(visits, dead),
            "QuickbackClick": block(visits, quick),
            "ScriptErrorCount": block(visits, errors),
        },
    }


# ----------------------------------------------------------------------------- figures
def test_the_figures_add_the_days_and_weight_scroll_and_time_by_visits() -> None:
    got = attention.figures(
        [
            row(visits=100, quick=10, scroll=40, time=30, active=10),
            row(visits=300, quick=20, scroll=80, time=90, active=50),
        ]
    )
    assert got["visits"] == 400
    assert got["problems"]["quick_backs"] == {"went": 70, "of": 400, "rate": 0.175}
    assert got["scroll"] == 70.0  # (40*100 + 80*300) / 400
    assert got["time_s"] == 75.0  # (30*100 + 90*300) / 400
    assert got["active_s"] == 40.0


def test_no_rows_give_no_visits_and_no_rates() -> None:
    got = attention.figures([])
    assert got["visits"] == 0
    assert got["problems"]["rage_clicks"] == {"went": 0, "of": 0, "rate": None}
    assert (got["scroll"], got["time_s"], got["active_s"]) == (None, None, None)


def test_a_day_without_a_time_does_not_pull_the_average_down() -> None:
    got = attention.figures([row(visits=100, time=60, active=30), row(visits=100, time=None)])
    assert got["visits"] == 200
    assert got["time_s"] == 60.0
    assert got["active_s"] == 30.0


def test_a_day_with_no_visits_has_no_say_in_the_time() -> None:
    got = attention.figures([row(visits=0, time=600), row(visits=50, time=40)])
    assert got["time_s"] == 40.0


# ----------------------------------------------------------------------------- ranking
@pytest.mark.parametrize(("visits", "ranked"), [(29, False), (30, True), (0, False)])
def test_pages_below_the_minimum_visits_are_only_counted(visits: int, ranked: bool) -> None:
    got = attention.rank([row("/a", visits=visits, quick=50), row("/b", visits=500)])
    assert [p["path"] for p in got["pages"]] == (["/b", "/a"] if ranked else ["/b"])
    assert got["too_few"] == (0 if ranked else 1)


def test_the_busiest_page_comes_first_whatever_its_problems() -> None:
    got = attention.rank(
        [row("/quick", quick=20), row("/busy", visits=900), row("/errors", errors=100)]
    )
    assert [p["path"] for p in got["pages"]] == ["/busy", "/errors", "/quick"]
    assert got["pages"][1]["devices"]["all"]["problems"]["script_errors"]["rate"] == 1.0


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("/", "home"),
        ("/collections/quilts", "list"),
        ("/collections", "other"),
        ("/search", "list"),
        ("/products/a", "product"),
        ("/collections/quilts/products/a", "product"),
        ("/pages/products", "other"),
        ("/blogs/news/a", "other"),
        ("/cart", "other"),
    ],
)
def test_a_page_knows_its_kind(path: str, kind: str) -> None:
    assert attention.page_kind(path) == kind


def like_pages(kind: str = "/collections", n: int = 3, **kw: Any) -> list[dict[str, Any]]:
    """`n` calm pages of a kind to set a page beside: 400 visits each, 10% quick backs."""
    return [row(f"{kind}/calm{i}", **{"visits": 400, "quick": 10, **kw}) for i in range(n)]


def beside(got: dict[str, Any], path: str, device: str = "all", k: str = "quick_backs") -> Any:
    return next(p for p in got["pages"] if p["path"] == path)["beside"][device][k]


def test_a_list_far_above_the_other_lists_stands_out() -> None:
    # the product pages' 90% must not count: lists are set beside lists
    other_kind = like_pages("/products", quick=90)
    got = attention.rank([row("/collections/x", visits=200, quick=30), *like_pages(), *other_kind])
    assert beside(got, "/collections/x") == {"went": 120, "of": 1200, "rate": 0.1, "clear": True}
    assert not beside(got, "/collections/calm0")["clear"]


def test_a_better_page_or_a_small_gap_does_not_stand_out() -> None:
    better = attention.rank([row("/collections/x", visits=900, quick=1), *like_pages()])
    assert not beside(better, "/collections/x")["clear"]
    # 14% against 10% of many visits is beyond chance, but not worth opening the page for
    near = attention.rank([row("/collections/x", visits=9000, quick=14), *like_pages(visits=9000)])
    assert not beside(near, "/collections/x")["clear"]


def test_a_page_needs_three_others_and_30_visits_to_be_set_beside_them() -> None:
    assert beside(attention.rank([row("/search", quick=60), *like_pages(n=2)]), "/search") is None
    assert beside(attention.rank([row("/search", quick=60), *like_pages(n=3)]), "/search")["clear"]
    quiet = row("/search", quick=60)
    quiet["metrics"]["QuickbackClick"] = block(29, 60)
    assert beside(attention.rank([quiet, *like_pages()]), "/search") is None


def test_home_and_other_pages_have_no_pages_like_them_for_quick_backs() -> None:
    got = attention.rank([row("/", quick=60), row("/pages/a", quick=60), *like_pages("/pages")])
    assert beside(got, "/") is None and beside(got, "/pages/a") is None


def test_dead_clicks_are_set_beside_all_pages_and_need_five_visits() -> None:
    calm = [*like_pages(), *like_pages("/products")]
    four = attention.rank([row("/pages/a", visits=40, dead=10), *calm])
    assert beside(four, "/pages/a", k="dead_clicks") == {
        "went": 0,
        "of": 2400,
        "rate": 0.0,
        "clear": False,
    }
    five = attention.rank([row("/pages/a", visits=50, dead=10), *calm])
    assert beside(five, "/pages/a", k="dead_clicks")["clear"]


def test_each_device_is_set_beside_its_own_figures() -> None:
    rows = [row("/search", quick=10, visits=400), row("/search", "Mobile", quick=50), *like_pages()]
    rows += like_pages(device="Mobile")
    got = attention.rank(rows)
    assert beside(got, "/search", "mobile")["clear"]
    assert not beside(got, "/search")["clear"]
    assert beside(got, "/search", "desktop") is None


def test_standing_out_is_corrected_for_the_tests_in_one_device_view() -> None:
    # 16% of 200 against 10%: about 0.5% by chance alone, not beyond it once corrected for 20 tests
    few = attention.rank([row("/search", visits=200, quick=16), *like_pages(visits=2000)])
    assert beside(few, "/search")["clear"]
    more = like_pages(n=19, visits=2000)
    many = attention.rank([row("/search", visits=200, quick=16), *more])
    assert not beside(many, "/search")["clear"]


def test_problems_nobody_had_do_not_hide_a_page_that_stands_out() -> None:
    # 31% against 20% of eight lists: 40 calm pages without rage or dead clicks add no test
    lists = [row(f"/collections/l{n}", visits=1000, quick=20) for n in range(8)]
    calm = [row(f"/pages/p{n}", visits=100) for n in range(40)]
    got = attention.rank([row("/search", visits=150, quick=31), *lists, *calm])
    assert beside(got, "/search")["clear"]
    assert beside(got, "/search", k="dead_clicks")["rate"] == 0.0  # still set beside


def test_one_busy_page_does_not_make_the_ordinary_ones_stand_out() -> None:
    alike = [row(f"/collections/l{n}", visits=800, quick=20) for n in range(5)]
    got = attention.rank([row("/collections/all", visits=5000, quick=10), *alike])
    assert beside(got, "/collections/l0")["rate"] < 0.15
    assert not any(beside(got, p["path"])["clear"] for p in got["pages"])


def test_a_page_that_stands_out_is_listed_past_the_first_50() -> None:
    busy = [row(f"/collections/p{n:02d}", visits=1000, quick=10) for n in range(52)]
    got = attention.rank([row("/search", visits=100, quick=60), *busy])
    assert got["pages"][-1]["path"] == "/search"
    assert len(got["pages"]) == 51 and got["more"] == 2


def test_the_totals_count_every_page_read_quiet_ones_too() -> None:
    now = [row("/a", quick=10), row("/quiet", visits=20, quick=50), row("/a", "Mobile", quick=30)]
    got = attention.rank(now, [row("/a", visits=50, quick=20)])
    assert got["totals"]["all"]["quick_backs"] == {"went": 20, "of": 120}
    assert got["totals"]["mobile"]["quick_backs"] == {"went": 30, "of": 100}
    assert got["totals_before"]["all"]["quick_backs"] == {"went": 10, "of": 50}
    assert attention.rank(now)["totals_before"] is None


def test_equal_pages_go_busiest_first_then_by_path() -> None:
    got = attention.rank([row("/b", visits=50), row("/c", visits=80), row("/a", visits=50)])
    assert [p["path"] for p in got["pages"]] == ["/c", "/a", "/b"]


def test_clarity_devices_are_ours_and_email_is_left_out() -> None:
    got = attention.rank(
        [
            row("/a", "all", visits=100),
            row("/a", "Mobile", visits=70, quick=10),
            row("/a", "PC", visits=25),
            row("/a", "Tablet", visits=5),
            row("/a", "Email", visits=999),
        ]
    )
    devices = got["pages"][0]["devices"]
    assert {d: devices[d]["visits"] for d in attention.DEVICES} == {
        "all": 100,
        "mobile": 70,
        "desktop": 25,
        "tablet": 5,
    }
    assert devices["mobile"]["problems"]["quick_backs"]["rate"] == 0.1


def test_a_device_split_does_not_rank_a_page_without_its_all_row() -> None:
    """The minimum is on the whole-page row: a page only in device rows is counted, not ranked."""
    got = attention.rank([row("/a", "Mobile", visits=500)])
    assert got["pages"] == []
    assert got["too_few"] == 1


def test_only_the_first_50_are_listed_and_the_rest_are_counted() -> None:
    got = attention.rank([row(f"/p{n:02d}", visits=100 + n) for n in range(53)])
    assert len(got["pages"]) == 50
    assert got["more"] == 3
    assert got["pages"][0]["path"] == "/p52"


# ----------------------------------------------------------------------------- stored rows
def stored_shape(r: dict[str, Any]) -> dict[str, Any]:
    """A row as PostgREST gives it for SELECT: each Clarity block under its own name."""
    return {**{k: v for k, v in r.items() if k != "metrics"}, **r["metrics"]}


def client(db: FakeDb) -> SupabaseClient:
    return SupabaseClient(CFG, httpx.MockTransport(db))


def test_the_read_keeps_the_seven_days_before_today_only() -> None:
    db = FakeDb()
    db.tables["cro_behaviour_daily"] = [
        stored_shape(row(day=TODAY - timedelta(days=n), path=f"/d{n}")) for n in range(0, 9)
    ]
    got = attention.stored("store-1", TODAY, client(db))
    assert sorted(r["page_path"] for r in got) == [f"/d{n}" for n in range(1, 8)]
    assert got[0]["metrics"]["Traffic"] == {"totalSessionCount": 100}


def test_the_read_asks_for_clarity_whole_page_rows_after_the_first_day() -> None:
    seen: list[httpx.Request] = []
    db = FakeDb()

    def spy(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return db(request)

    attention.stored("store-1", TODAY, SupabaseClient(CFG, httpx.MockTransport(spy)))
    params = dict(seen[0].url.params)
    assert params["source"] == "eq.clarity"
    assert params["channel"] == "eq.all"
    assert params["store_id"] == "eq.store-1"
    assert params["window_end"] == "gt.2026-12-04"
    assert params["order"] == "window_start.desc,page_url.asc,device.asc"  # unique, newest first
    assert "Traffic:metrics->Traffic" in params["select"]


def test_the_read_pages_through_a_full_thousand() -> None:
    asked: list[str] = []
    full = [stored_shape(row(path=f"/p{n}")) for n in range(1000)]

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.headers.get("range", request.url.params.get("offset", "")))
        rows = full if len(asked) == 1 else full[:5]
        return httpx.Response(200, json=rows, headers={"content-range": f"*/{len(rows)}"})

    got = attention.stored("s", TODAY, SupabaseClient(CFG, httpx.MockTransport(answer)))
    assert len(asked) == 2
    assert len(got) == 1005


# ----------------------------------------------------------------------------- links
@pytest.mark.parametrize(
    ("raw", "links"),
    [
        ("abc123xyz9", True),
        ("  ABC123XYZ9 ", True),
        ("", False),
        ("abc", False),
        ("abc/../evil", False),
        ("https://clarity.microsoft.com/projects/view/abc123", False),
    ],
)
def test_the_links_need_a_clarity_project_id(
    monkeypatch: pytest.MonkeyPatch, raw: str, links: bool
) -> None:
    monkeypatch.setenv("RIDHI_CLARITY_PROJECT_ID", raw)
    got = attention.project_links("ridhi")
    if not links:
        assert got is None
        return
    assert got == {
        "heatmaps": "https://clarity.microsoft.com/projects/view/abc123xyz9/heatmaps",
        "recordings": "https://clarity.microsoft.com/projects/view/abc123xyz9/impressions",
    }


def test_each_brand_has_its_own_project(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RIDHI_CLARITY_PROJECT_ID", "ridhi12345")
    assert attention.project_links("cpc") is None
    assert attention.project_links("nobrand") is None


# ----------------------------------------------------------------------------- the tab
@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> FakeDb:
    fake = FakeDb()
    monkeypatch.setattr(attention, "cro_client", lambda: client(fake))
    return fake


def test_the_tab_ranks_the_stored_days_and_names_them(db: FakeDb) -> None:
    db.tables["cro_behaviour_daily"] = [
        stored_shape(row("/a", day=date(2026, 12, 7), quick=10)),
        stored_shape(row("/a", day=date(2026, 12, 10), quick=30)),
    ]
    got = attention.for_tab("ridhi", "RBP", TODAY)
    assert (got["from"], got["to"]) == ("2026-12-07", "2026-12-10")
    assert got["pages"][0]["devices"]["all"]["problems"]["quick_backs"]["rate"] == 0.2
    assert got["home"] == "ridhi.example"
    assert got["clarity"] is None
    assert set(got["notes"]) == {"links"}


def test_with_a_project_id_there_is_no_links_note(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RIDHI_CLARITY_PROJECT_ID", "ridhi12345")
    db.tables["cro_behaviour_daily"] = [stored_shape(row())]
    got = attention.for_tab("ridhi", "RBP", TODAY)
    assert got["clarity"]["heatmaps"].endswith("/ridhi12345/heatmaps")
    assert got["notes"] == {}


def test_no_stored_rows_give_a_note_and_no_pages(db: FakeDb) -> None:
    got = attention.for_tab("ridhi", "RBP", TODAY)
    assert got["pages"] == []
    assert "no stored figures for the last 7 days" in got["notes"]["clarity"]


def test_a_failed_read_gives_a_note_and_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    broken = FakeDb(fail=True)
    monkeypatch.setattr(attention, "cro_client", lambda: client(broken))
    got = attention.for_tab("ridhi", "RBP", TODAY)
    assert got["pages"] == []
    assert got["notes"]["clarity"].startswith("Clarity's stored figures could not be read")


def test_the_old_database_gives_a_note(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(attention, "is_new_db", lambda c: False)
    monkeypatch.setattr(attention, "cro_client", lambda: client(FakeDb()))
    got = attention.for_tab("ridhi", "RBP", TODAY)
    assert got["notes"] == {"clarity": "Page attention needs the new database."}


# ----------------------------------------------------------------- got worse / got better
# The manager's request of 17 Dec 2026 (docs/plans/cro-attention-changes.md): the week before today
# against the week before that, per page and device, beyond chance.
@pytest.fixture(autouse=True)
def _nothing_kept() -> Iterator[None]:
    attention.forget_kept()
    yield
    attention.forget_kept()


def week(path: str, first: date, **kw: Any) -> list[dict[str, Any]]:
    """One row a day for the 7 days from `first`, each with the same figures."""
    return [row(path, day=first + timedelta(days=n), **kw) for n in range(7)]


NOW_WEEK, OLD_WEEK = date(2026, 12, 10), date(2026, 12, 3)  # today is 17 Dec


def test_the_weeks_are_the_7_calendar_days_before_today_and_the_7_before_those() -> None:
    assert attention.weeks(date(2026, 12, 17)) == (
        (date(2026, 12, 10), date(2026, 12, 16)),
        (date(2026, 12, 3), date(2026, 12, 9)),
    )
    # across a month and a year end
    assert attention.weeks(date(2027, 1, 3)) == (
        (date(2026, 12, 27), date(2027, 1, 2)),
        (date(2026, 12, 20), date(2026, 12, 26)),
    )


def test_a_week_names_its_missing_days() -> None:
    got = attention.week_info(
        {date(2026, 12, 10), date(2026, 12, 12)}, date(2026, 12, 10), date(2026, 12, 12)
    )
    assert got == {
        "from": "2026-12-10",
        "to": "2026-12-12",
        "days": 2,
        "missing": ["2026-12-11"],
    }


def test_the_comparison_starts_when_the_week_before_holds_5_stored_days() -> None:
    days = {date(2026, 12, 7) + timedelta(days=n) for n in range(10)}
    assert attention.starts_on(days, date(2026, 12, 17)) == "2026-12-19"
    assert attention.starts_on(days, date(2026, 12, 19)) is None  # due: a gap, not a late start
    assert attention.starts_on(set(), date(2026, 12, 17)) is None


def test_a_second_read_on_the_same_day_is_left_out_and_the_earlier_kept() -> None:
    early = row("/a", day=date(2026, 12, 8), quick=10)
    late = {
        **row("/a", day=date(2026, 12, 8), quick=90),
        "window_start": "2026-12-08T07:07:00+00:00",
    }
    other = row("/a", day=date(2026, 12, 9))
    assert attention.one_window_a_day([late, early, other]) == [early, other]


def test_a_cut_read_drops_its_half_read_oldest_day(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(attention, "READ_PAGES", 1)
    rows = [stored_shape(row(f"/p{n}", day=date(2026, 12, 10))) for n in range(990)]
    rows += [stored_shape(row(f"/q{n}", day=date(2026, 12, 9))) for n in range(10)]

    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=rows, headers={"content-range": "*/1000"})

    got = attention.stored("s", TODAY, SupabaseClient(CFG, httpx.MockTransport(answer)), 14)
    assert {r["page_path"][:2] for r in got} == {"/p"}


def test_the_two_week_read_asks_14_days_and_the_default_stays_7() -> None:
    seen: list[httpx.Request] = []
    db = FakeDb()

    def spy(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return db(request)

    attention.stored("s", TODAY, SupabaseClient(CFG, httpx.MockTransport(spy)), 14)
    assert dict(seen[0].url.params)["window_end"] == "gt.2026-11-27"


def compared(now: list[dict[str, Any]], old: list[dict[str, Any]]) -> dict[str, Any]:
    return attention.rank(now, old)


def change(got: dict[str, Any], path: str, device: str = "all") -> dict[str, Any]:
    page = next(p for p in got["pages"] if p["path"] == path)
    c: dict[str, Any] = page["change"][device]
    return c


def test_a_clear_rise_in_quick_backs_is_worse_and_a_fall_is_better() -> None:
    got = compared(
        week("/up", NOW_WEEK, quick=20) + week("/down", NOW_WEEK, quick=5),
        week("/up", OLD_WEEK, quick=10) + week("/down", OLD_WEEK, quick=15),
    )
    assert change(got, "/up") == {
        "verdict": "worse",
        "problems": {"rage_clicks": "same", "dead_clicks": "same", "quick_backs": "worse"},
    }
    assert change(got, "/down")["verdict"] == "better"
    assert got["counts"]["all"] == {"worse": 1, "better": 1}


def test_a_small_move_on_a_quiet_page_is_no_clear_change() -> None:
    got = compared(
        [row("/a", visits=60, quick=15, day=NOW_WEEK)],
        [row("/a", visits=60, quick=10, day=OLD_WEEK)],
    )
    assert change(got, "/a")["verdict"] == "same"
    assert got["counts"]["all"] == {"worse": 0, "better": 0}


def test_each_figure_needs_30_in_its_own_base_in_both_weeks() -> None:
    now = row("/a", visits=100, quick=50, day=NOW_WEEK)
    now["metrics"]["QuickbackClick"] = block(29, 90)  # Clarity counted 29 sessions for it
    got = compared([now], [row("/a", visits=100, quick=5, day=OLD_WEEK)])
    assert change(got, "/a")["problems"]["quick_backs"] == "too_few"
    assert change(got, "/a")["verdict"] == "same"  # the other two were tested


def test_a_page_with_no_sessions_the_week_before_is_new() -> None:
    got = compared(week("/fresh", NOW_WEEK, quick=40), week("/old", OLD_WEEK))
    assert change(got, "/fresh")["verdict"] == "new"


def test_a_page_too_quiet_in_both_weeks_is_too_few_on_that_device() -> None:
    got = compared(
        [row("/a", visits=100, day=NOW_WEEK), row("/a", device="Tablet", visits=5, day=NOW_WEEK)],
        [row("/a", visits=100, day=OLD_WEEK), row("/a", device="Tablet", visits=5, day=OLD_WEEK)],
    )
    assert change(got, "/a", "tablet")["verdict"] == "too_few"
    assert change(got, "/a", "all")["verdict"] == "same"


def test_a_page_whose_visits_collapsed_stays_listed_after_the_others() -> None:
    got = compared(
        [row("/busy", visits=100, day=NOW_WEEK), row("/gone", visits=5, quick=100, day=NOW_WEEK)],
        [row("/busy", visits=100, day=OLD_WEEK), row("/gone", visits=500, day=OLD_WEEK)],
    )
    assert [p["path"] for p in got["pages"]] == ["/busy", "/gone"]
    assert [p["fewer_now"] for p in got["pages"]] == [False, True]
    assert got["too_few"] == 0


def test_pages_quiet_in_both_weeks_are_only_counted() -> None:
    got = compared(
        [row("/a", visits=100, day=NOW_WEEK), row("/q", visits=10, day=NOW_WEEK)],
        [row("/a", visits=100, day=OLD_WEEK), row("/q", visits=10, day=OLD_WEEK)],
    )
    assert [p["path"] for p in got["pages"]] == ["/a"]
    assert got["too_few"] == 1


def test_each_device_is_judged_on_its_own() -> None:
    got = compared(
        [
            row("/a", visits=2000, quick=10, day=NOW_WEEK),
            row("/a", device="Mobile", visits=1000, quick=20, day=NOW_WEEK),
        ],
        [
            row("/a", visits=2000, quick=10, day=OLD_WEEK),
            row("/a", device="Mobile", visits=1000, quick=10, day=OLD_WEEK),
        ],
    )
    assert change(got, "/a", "mobile")["verdict"] == "worse"
    assert change(got, "/a", "all")["verdict"] == "same"
    assert got["counts"]["mobile"]["worse"] == 1 and got["counts"]["all"]["worse"] == 0


def test_the_chance_is_corrected_for_the_tests_in_one_device_view() -> None:
    # 10% -> 14% of 700 is beyond chance alone (about 2%), not once corrected for 30 tests
    alone = compared(
        [row("/a", visits=700, quick=14, day=NOW_WEEK)],
        [row("/a", visits=700, quick=10, day=OLD_WEEK)],
    )
    assert change(alone, "/a")["verdict"] == "worse"
    quiet_now = [row(f"/z{n}", visits=700, quick=10, day=NOW_WEEK) for n in range(9)]
    quiet_old = [row(f"/z{n}", visits=700, quick=10, day=OLD_WEEK) for n in range(9)]
    many = compared(
        [row("/a", visits=700, quick=14, day=NOW_WEEK), *quiet_now],
        [row("/a", visits=700, quick=10, day=OLD_WEEK), *quiet_old],
    )
    assert change(many, "/a")["verdict"] == "same"


def test_pages_that_changed_are_listed_even_past_the_first_50() -> None:
    now = [row(f"/p{n:02d}", visits=1000, rage=30, day=NOW_WEEK) for n in range(52)]
    old = [row(f"/p{n:02d}", visits=1000, rage=30, day=OLD_WEEK) for n in range(52)]
    now.append(row("/calm", visits=900, quick=8, day=NOW_WEEK))
    old.append(row("/calm", visits=900, quick=2, day=OLD_WEEK))
    got = compared(now, old)
    assert len(got["pages"]) == 51 and got["more"] == 2
    assert got["pages"][-1]["path"] == "/calm"
    assert got["counts"]["all"]["worse"] == 1


def test_without_the_week_before_nothing_is_judged() -> None:
    got = attention.rank(week("/a", NOW_WEEK))
    assert got["counts"] is None
    assert "change" not in got["pages"][0] and "before" not in got["pages"][0]


def both_reads(path: str, first: date, **kw: Any) -> list[list[dict[str, Any]]]:
    """Per day for the 7 days from `first`: the whole-page row and its phone row, as the two daily
    Clarity reads store them."""
    return [[r, {**r, "device": "Mobile"}] for r in week(path, first, **kw)]


def two_weeks(db: FakeDb, now_days: int = 7, old_days: int = 7) -> None:
    days = both_reads("/a", NOW_WEEK, quick=20)[:now_days]
    days += both_reads("/a", OLD_WEEK, quick=10)[7 - old_days :]
    db.tables["cro_behaviour_daily"] = [stored_shape(r) for pair in days for r in pair]


def test_the_tab_compares_the_two_weeks(db: FakeDb) -> None:
    two_weeks(db)
    got = attention.for_tab("ridhi", "RBP", date(2026, 12, 17))
    assert got["compare"]["on"] is True
    assert got["compare"]["this"] == {
        "from": "2026-12-10",
        "to": "2026-12-16",
        "days": 7,
        "missing": [],
    }
    assert got["compare"]["before"]["days"] == 7
    assert got["counts"]["all"]["worse"] == 1
    assert (got["from"], got["to"]) == ("2026-12-10", "2026-12-16")


def test_with_under_5_days_in_a_week_the_tab_shows_this_week_alone(db: FakeDb) -> None:
    two_weeks(db, old_days=4)
    got = attention.for_tab("ridhi", "RBP", date(2026, 12, 17))
    assert got["compare"]["on"] is False and got["counts"] is None
    assert "change" not in got["pages"][0]
    assert got["compare"]["starts"] == "2026-12-18"  # 6 Dec + 12: the week before then has 5
    two_weeks(db, now_days=4)
    assert attention.for_tab("ridhi", "RBP", date(2026, 12, 17))["compare"]["on"] is False
    two_weeks(db, old_days=5)
    assert attention.for_tab("ridhi", "RBP", date(2026, 12, 17))["compare"]["on"] is True


def test_the_morning_before_the_read_lands_names_the_missing_day(db: FakeDb) -> None:
    two_weeks(db, now_days=6)
    got = attention.for_tab("ridhi", "RBP", date(2026, 12, 17))
    assert got["compare"]["this"]["missing"] == ["2026-12-16"]
    assert got["compare"]["on"] is True


def test_the_weeks_split_on_store_days_across_the_clock_change(db: FakeDb) -> None:
    # 1 Nov 2026: New York's midnight moves from 04:00 to 05:00 UTC; each read is 24 hours from it
    def read_of(day: date, hour: int) -> dict[str, Any]:
        r = row("/a", day=day)
        start = datetime(day.year, day.month, day.day, hour)
        return {**r, "window_start": f"{start.isoformat()}+00:00"}

    rows = [read_of(date(2026, 10, 25) + timedelta(days=n), 4) for n in range(7)]
    rows += [read_of(date(2026, 11, 1) + timedelta(days=n), 5) for n in range(7)]
    rows += [{**r, "device": "PC"} for r in rows]
    db.tables["cro_behaviour_daily"] = [stored_shape(r) for r in rows]
    got = attention.for_tab("ridhi", "RBP", date(2026, 11, 8))
    assert got["compare"]["this"]["days"] == 7 and got["compare"]["before"]["days"] == 7


def test_an_answer_is_kept_for_the_day_once_yesterday_is_read() -> None:
    calls: list[date] = []
    now = [0.0]

    def build(brand: str, store: str, today: date) -> dict[str, Any]:
        calls.append(today)
        yesterday = (today - timedelta(days=1)).isoformat()
        return {"notes": {}, "to": yesterday, "compare": {"this": {"to": yesterday, "missing": []}}}

    def ask(store: str, today: date) -> None:
        attention.kept_for_tab("ridhi", store, today, clock=lambda: now[0], build=build)

    ask("RBP", date(2026, 12, 17))
    now[0] = 10 * 3600.0  # ten hours on, the same store day
    ask("RBP", date(2026, 12, 17))
    assert calls == [date(2026, 12, 17)]
    ask("RBP", date(2026, 12, 18))
    ask("CPC", date(2026, 12, 18))
    assert len(calls) == 3  # a new day and another store read again


def test_before_yesterday_is_read_an_answer_is_kept_one_hour() -> None:
    calls: list[float] = []
    now = [0.0]

    def build(brand: str, store: str, today: date) -> dict[str, Any]:
        calls.append(now[0])
        missing = {"to": "2026-12-16", "missing": ["2026-12-16"]}  # 16 Dec not read yet
        return {"notes": {}, "to": "2026-12-15", "compare": {"this": missing}}

    def ask() -> None:
        attention.kept_for_tab(
            "ridhi", "RBP", date(2026, 12, 17), clock=lambda: now[0], build=build
        )

    ask()
    now[0] = attention.KEEP_SECONDS - 1
    ask()
    now[0] = attention.KEEP_SECONDS + 1
    ask()
    assert calls == [0.0, attention.KEEP_SECONDS + 1]


def test_an_answer_with_a_failed_read_is_not_kept() -> None:
    calls: list[int] = []

    def build(brand: str, store: str, today: date) -> dict[str, Any]:
        calls.append(1)
        return {"notes": {"clarity": "could not be read"}, "to": None}

    for _ in range(2):
        attention.kept_for_tab("ridhi", "RBP", TODAY, clock=lambda: 0.0, build=build)
    assert len(calls) == 2


# ----------------------------------------------------------------- the service: changed pages
def test_the_service_marks_pages_the_team_changed_in_the_two_weeks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from flowmerce.modules.cro import service

    kept = {"notes": {"links": "x"}, "pages": [], "to": "2026-12-16"}
    monkeypatch.setattr(service.attention, "kept_for_tab", lambda brand, store, today: kept)
    monkeypatch.setattr(service, "_today", lambda tz, now: date(2026, 12, 17))
    asked: list[str] = []

    def log(store: str, since: str) -> list[dict[str, Any]]:
        asked.append(since)
        return [
            {"entry_date": "2026-12-12", "change": "[/collections/all] Sorted by best selling"},
            {"entry_date": "2026-12-14", "change": "[/collections/all] New banner"},
            {"entry_date": "2026-12-14", "change": "[/collections/all] Same day again"},
            {"entry_date": "2026-12-02", "change": "[/products/old] Before the two weeks"},
            {"entry_date": "2026-12-15", "change": "Theme updated"},  # names no page
        ]

    monkeypatch.setattr(service.data, "change_log", log)
    monkeypatch.setattr(service.data, "recent", lambda key, load, *a, **k: load())
    got = service.page_attention("ridhi", LAST_WEEK)
    assert asked == ["2026-12-03"]
    assert got["changed"] == {
        "/collections/all": [
            {"date": "2026-12-14", "change": "Same day again"},
            {"date": "2026-12-14", "change": "New banner"},
            {"date": "2026-12-12", "change": "Sorted by best selling"},
        ]
    }
    assert got["notes"] == {"links": "x"}
    assert kept["notes"] == {"links": "x"} and "changed" not in kept  # the kept answer untouched


def test_an_unreadable_change_log_only_adds_a_note(monkeypatch: pytest.MonkeyPatch) -> None:
    from flowmerce.modules.cro import service

    kept: dict[str, Any] = {"notes": {}, "pages": []}
    monkeypatch.setattr(service.attention, "kept_for_tab", lambda brand, store, today: kept)

    def broken(key: Any, load: Any, *a: Any, **k: Any) -> Any:
        raise RuntimeError("database down")

    monkeypatch.setattr(service.data, "recent", broken)
    got = service.page_attention("ridhi", LAST_WEEK)
    assert got["changed"] == {}
    assert got["notes"]["changes"].startswith("The change log could not be read")
    assert kept["notes"] == {}


def test_one_figure_worse_and_another_better_is_worse() -> None:
    got = compared(
        week("/a", NOW_WEEK, quick=20, rage=2),
        week("/a", OLD_WEEK, quick=10, rage=10),
    )
    assert change(got, "/a")["problems"]["quick_backs"] == "worse"
    assert change(got, "/a")["problems"]["rage_clicks"] == "better"
    assert change(got, "/a")["verdict"] == "worse"


def test_a_quiet_page_seen_only_the_week_before_is_not_counted() -> None:
    got = compared(
        [row("/a", visits=100, day=NOW_WEEK)],
        [row("/a", visits=100, day=OLD_WEEK), row("/gone", visits=10, day=OLD_WEEK)],
    )
    assert got["too_few"] == 0


# ----------------------------------------------------------------- the reviewer's cases, 17 Dec
def test_whole_page_and_device_reads_saved_at_different_times_are_both_kept() -> None:
    # CPC, 14 Dec 2026: the device read saved at 07:03 UTC, the whole-page read at 07:22
    devices = {
        **row("/a", device="Mobile", day=date(2026, 12, 14)),
        "window_start": "2026-12-14T07:03:00+00:00",
    }
    whole = {**row("/a", day=date(2026, 12, 14)), "window_start": "2026-12-14T07:22:00+00:00"}
    assert attention.one_window_a_day([devices, whole]) == [devices, whole]


def test_a_day_with_only_one_of_the_two_reads_is_not_read_yet() -> None:
    whole_only = row("/a", day=date(2026, 12, 15))
    devices_only = row("/a", device="PC", day=date(2026, 12, 6))  # the first, partial read
    full = [row("/a", day=date(2026, 12, 14)), row("/a", device="Mobile", day=date(2026, 12, 14))]
    assert attention.read_days([whole_only, devices_only, *full]) == {date(2026, 12, 14)}


def test_until_yesterdays_device_rows_are_stored_the_answer_is_kept_one_hour(db: FakeDb) -> None:
    two_weeks(db)
    db.tables["cro_behaviour_daily"] = [
        r
        for r in db.tables["cro_behaviour_daily"]
        if not (r["device"] == "Mobile" and r["window_start"].startswith("2026-12-16"))
    ]
    now = [0.0]
    first = attention.kept_for_tab("ridhi", "RBP", date(2026, 12, 17), clock=lambda: now[0])
    assert first["compare"]["this"]["missing"] == ["2026-12-16"]
    two_weeks(db)  # the device read is retried and saved
    now[0] = attention.KEEP_SECONDS + 1
    again = attention.kept_for_tab("ridhi", "RBP", date(2026, 12, 17), clock=lambda: now[0])
    assert again["compare"]["this"]["missing"] == []


def test_a_device_with_no_sessions_in_either_week_is_too_few_not_new() -> None:
    got = compared([row("/a", visits=100, day=NOW_WEEK)], [row("/a", visits=100, day=OLD_WEEK)])
    assert change(got, "/a", "tablet")["verdict"] == "too_few"
    assert change(got, "/a", "all")["verdict"] == "same"


def test_a_tested_change_is_not_hidden_by_a_missing_traffic_count() -> None:
    old = row("/a", visits=1000, quick=2, day=OLD_WEEK)
    old["metrics"]["Traffic"] = {}  # no session count, the problem figures still there
    got = compared([row("/a", visits=1000, quick=10, day=NOW_WEEK)], [old])
    assert change(got, "/a")["verdict"] == "worse"
    assert got["counts"]["all"]["worse"] == 1


def test_two_opens_at_once_read_once() -> None:
    import threading

    started, release = threading.Event(), threading.Event()
    calls: list[int] = []

    def build(brand: str, store: str, today: date) -> dict[str, Any]:
        calls.append(1)
        started.set()
        release.wait(5)
        return {
            "notes": {},
            "to": "2026-12-16",
            "compare": {"this": {"to": "2026-12-16", "missing": []}},
        }

    got: list[dict[str, Any]] = []

    def ask() -> None:
        got.append(attention.kept_for_tab("ridhi", "RBP", date(2026, 12, 17), build=build))

    first = threading.Thread(target=ask)
    first.start()
    started.wait(5)
    second = threading.Thread(target=ask)
    second.start()
    release.set()
    first.join(5)
    second.join(5)
    assert len(calls) == 1 and len(got) == 2 and got[0] is got[1]


def test_a_page_shows_its_3_newest_changes_once_each_with_the_words_cut(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from flowmerce.modules.cro import service

    kept: dict[str, Any] = {"notes": {}, "pages": []}
    monkeypatch.setattr(service.attention, "kept_for_tab", lambda brand, store, today: kept)
    monkeypatch.setattr(service, "_today", lambda tz, now: date(2026, 12, 17))
    long = "x" * 300
    rows = [
        {"entry_date": f"2026-12-{d:02d}", "change": f"[/collections/all] Change {d}"}
        for d in (10, 13, 11, 16)
    ]
    rows += [
        {"entry_date": "2026-12-16", "change": "[/collections/all] Change 16"},  # entered twice
        {"entry_date": "2026-12-15", "change": f"[/products/a] {long}"},
    ]
    monkeypatch.setattr(service.data, "change_log", lambda store, since: rows)
    monkeypatch.setattr(service.data, "recent", lambda key, load, *a, **k: load())
    got = service.page_attention("ridhi", LAST_WEEK)["changed"]
    assert [i["change"] for i in got["/collections/all"]] == ["Change 16", "Change 13", "Change 11"]
    assert got["/products/a"] == [{"date": "2026-12-15", "change": "x" * 200}]


# ----------------------------------------------------------------- any dates (owner, 25 Dec 2026)
@pytest.mark.parametrize(
    ("days", "need"), [(1, 1), (2, 2), (3, 3), (6, 5), (7, 5), (14, 10), (28, 20), (31, 23)]
)
def test_a_period_needs_the_weeks_share_of_its_days(days: int, need: int) -> None:
    assert attention.min_days(days) == need


def picked(db: FakeDb, cur: Any, base: Any) -> dict[str, Any]:
    return attention.for_tab("ridhi", "RBP", date(2026, 12, 25), (cur, base))


THREE = (date(2026, 12, 14), date(2026, 12, 16))


def test_picked_days_are_compared_with_the_picked_days(db: FakeDb) -> None:
    two_weeks(db)
    got = picked(db, THREE, (date(2026, 12, 3), date(2026, 12, 5)))
    assert (got["days"], got["from"], got["to"]) == (3, "2026-12-14", "2026-12-16")
    assert got["compare"]["on"] is True and got["compare"]["min_days"] == 3
    assert got["compare"]["before"]["from"] == "2026-12-03"
    assert got["pages"][0]["devices"]["all"]["visits"] == 3 * 100
    assert got["pages"][0]["before"]["all"]["visits"] == 3 * 100


def test_no_comparison_shows_the_picked_days_alone(db: FakeDb) -> None:
    two_weeks(db)
    got = picked(db, THREE, None)
    assert got["compare"]["on"] is False and got["compare"]["before"] is None
    assert got["counts"] is None and got["compare"]["starts"] is None


def test_days_clarity_never_had_say_which_days_they_are(db: FakeDb) -> None:
    two_weeks(db)
    got = picked(db, (date(2026, 11, 1), date(2026, 11, 7)), None)
    assert got["pages"] == []
    assert "for 2026-11-01 to 2026-11-07" in got["notes"]["clarity"]
    got = picked(db, THREE, (date(2025, 12, 14), date(2025, 12, 16)))
    assert got["compare"]["on"] is False and got["compare"]["before"]["days"] == 0
    assert got["compare"]["starts"] is None and got["pages"]


def windows_read(monkeypatch: pytest.MonkeyPatch, cur: Any, base: Any) -> list[Any]:
    read: list[Any] = []

    def stored(store_id: str, today: date, c: Any, days: int) -> list[Any]:
        read.append((today - timedelta(days=days), today - timedelta(days=1)))
        return []

    monkeypatch.setattr(attention, "stored", stored)
    attention._both(None, "s", cur, base)  # type: ignore[arg-type]
    return read


def test_periods_that_touch_are_one_read_and_others_two(monkeypatch: pytest.MonkeyPatch) -> None:
    next_to = (date(2026, 12, 11), date(2026, 12, 13))
    assert windows_read(monkeypatch, THREE, next_to) == [(next_to[0], THREE[1])]
    a_year_ago = (date(2025, 12, 14), date(2025, 12, 16))
    assert windows_read(monkeypatch, THREE, a_year_ago) == [THREE, a_year_ago]
    a_day_between = (date(2026, 12, 10), date(2026, 12, 12))
    assert windows_read(monkeypatch, THREE, a_day_between) == [THREE, a_day_between]
    assert windows_read(monkeypatch, THREE, None) == [THREE]


def test_a_long_period_may_read_more_rows() -> None:
    asked: list[int] = []

    def full(request: httpx.Request) -> httpx.Response:
        asked.append(1)
        r = stored_shape(row("/a", day=date(2026, 12, 9)))
        return httpx.Response(200, json=[r] * 1000, headers={"content-range": "*/99999"})

    c = SupabaseClient(CFG, httpx.MockTransport(full))
    attention.stored("s", TODAY, c, 14)
    assert len(asked) == 9
    asked.clear()
    attention.stored("s", TODAY, c, 31)
    assert len(asked) == 19


def test_picked_days_are_kept_an_hour_and_the_opening_view_as_before(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: list[Any] = []
    note: dict[str, str] = {}

    def build(brand: str, store: str, today: date, days: Any = None) -> dict[str, Any]:
        built.append(days)
        return {"notes": dict(note), "compare": None}

    today = date(2026, 12, 25)
    monkeypatch.setattr(attention, "for_tab", build)
    monkeypatch.setattr(attention, "kept_for_tab", lambda *a: {"opening": True})
    attention.forget_kept()
    assert attention.for_dates("ridhi", "RBP", today, *attention.weeks(today)) == {"opening": True}
    for _ in range(2):
        attention.for_dates("ridhi", "RBP", today, THREE, None)
    assert built == [(THREE, None)]
    attention.for_dates("cpc", "CPC", today, THREE, None)  # another store is another answer
    assert len(built) == 2
    note["clarity"] = "not read"
    for _ in range(2):  # a failed read is asked again
        attention.for_dates("ridhi", "RBP", today, THREE, THREE)
    assert len(built) == 4
    attention.forget_kept()


def test_the_service_passes_the_picked_days_and_their_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from flowmerce.modules.cro import service

    got: list[Any] = []

    def for_dates(brand: str, store: str, today: date, cur: Any, base: Any) -> dict[str, Any]:
        got.append((cur, base))
        return {"notes": {}, "pages": []}

    log = [
        {"entry_date": f"2026-12-{d}", "change": f"[/products/a] On {d}"}
        for d in ("10", "11", "17", "18")
    ]
    monkeypatch.setattr(service.attention, "for_dates", for_dates)
    monkeypatch.setattr(service, "_today", lambda tz, now: date(2026, 12, 25))
    monkeypatch.setattr(service.data, "change_log", lambda store, since: log)
    monkeypatch.setattr(service.data, "recent", lambda key, load, *a, **k: load())
    rq = RangeQuery(frm="2026-12-14", to="2026-12-16", compare="previous")
    marks = service.page_attention("ridhi", rq)["changed"]["/products/a"]
    assert got == [(THREE, (date(2026, 12, 11), date(2026, 12, 13)))]
    # from the first day compared with to the day after the last one shown
    assert [m["date"] for m in marks] == ["2026-12-17", "2026-12-11"]
    service.page_attention("ridhi", RangeQuery(frm="2026-12-14", to="2026-12-16", compare="none"))
    assert got[-1] == (THREE, None)
    with pytest.raises(service.InputError, match="at most 31 days"):
        service.page_attention("ridhi", RangeQuery(frm="2026-11-01", to="2026-12-02"))
    service.page_attention("ridhi", RangeQuery(frm="2026-11-01", to="2026-12-01"))

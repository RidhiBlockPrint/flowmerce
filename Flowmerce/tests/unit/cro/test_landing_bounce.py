"""CRO Overview › "Where visitors leave at once" (landing.bounce_summary, owner 14 Dec 2026): the
busiest landing pages' bounce against the comparison, the pages whose bounce rose 5 points or more,
and the bounce of the busiest pages together. No network: Shopify is faked."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from flowmerce.modules.cro import conversion, landing, shopify

FOUR_WEEKS = (date(2026, 11, 16), date(2026, 12, 13))
BEFORE = (date(2026, 10, 19), date(2026, 11, 15))


@pytest.fixture(autouse=True)
def _clean_cache() -> Any:
    conversion.clear_cache()
    yield
    conversion.clear_cache()


def page(
    path: str, sessions: int, bounce: float, kind: str | None = "Collection"
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "landing_page_path": path,
        "sessions": sessions,
        "bounce_rate": bounce,  # ShopifyQL gives rates as decimals
        "added_to_cart_rate": 0.05,
        "conversion_rate": 0.01,
    }
    if kind is not None:
        row["landing_page_type"] = kind
    return row


NOW = [
    page("/collections/quilts", 11000, 0.588),
    page("/collections/quilts/", 224, 0.588),  # the same page with a trailing slash
    page("/collections/rectangle-tablecloths", 7691, 0.511),
    page("/", 5702, 0.309, "Homepage"),
    page("/collections/round-tablecloths", 2327, 0.541),
    page("/collections/napkins", 900, 0.40),
    page("/products/tiny", 50, 0.90, "Product"),  # too few visits for a change
    {"landing_page_path": None, "sessions": 99999, "bounce_rate": 0.5},  # a totals row
]
BEFORE_ROWS = [
    page("/collections/quilts", 10000, 0.5113, None),  # +7.67 points
    page("/collections/rectangle-tablecloths", 7000, 0.4924, None),
    page("/", 6000, 0.347, None),
    page("/collections/round-tablecloths", 2000, 0.491, None),  # +5.0 points exactly
    page("/collections/napkins", 800, 0.3501, None),  # +4.99 points: not flagged
    page("/products/tiny", 40, 0.10, None),
    page("/collections/gone", 9000, 0.90, None),  # only before: not in the together figure
]


def shopify_answering(
    now: list[dict[str, Any]], before: list[dict[str, Any]] | Exception, seen: list[str]
) -> Any:
    def gql(_q: str, v: dict[str, Any] | None = None) -> dict[str, Any]:
        q = str((v or {}).get("q"))
        seen.append(q)
        out = now if "landing_page_type" in q else before
        if isinstance(out, Exception):
            return {"shopifyqlQuery": {"parseErrors": [str(out)], "tableData": None}}
        return {"shopifyqlQuery": {"parseErrors": None, "tableData": {"columns": [], "rows": out}}}

    return gql


def test_the_busiest_five_with_their_change() -> None:
    seen: list[str] = []
    d = landing.bounce_summary("RBP", FOUR_WEEKS, BEFORE, shopify_answering(NOW, BEFORE_ROWS, seen))
    assert [p["path"] for p in d["top"]] == [
        "/collections/quilts",
        "/collections/rectangle-tablecloths",
        "/",
        "/collections/round-tablecloths",
        "/collections/napkins",
    ]
    quilts = d["top"][0]
    assert quilts["sessions"] == 11224  # the trailing-slash row is the same page
    assert quilts["bounce_rate"] == pytest.approx(58.8)
    assert quilts["previous_bounce_rate"] == pytest.approx(51.13)
    assert quilts["bounce_change_pts"] == pytest.approx(7.67)
    assert d["top"][2]["page_type"] == "Homepage"
    assert len(seen) == 2


def test_a_rise_of_five_points_is_flagged_and_just_under_is_not() -> None:
    d = landing.bounce_summary("RBP", FOUR_WEEKS, BEFORE, shopify_answering(NOW, BEFORE_ROWS, []))
    flags = {p["path"]: p["bounce_flag"] for p in d["top"]}
    assert flags["/collections/round-tablecloths"] is True  # +5.00
    assert flags["/collections/napkins"] is False  # +4.99
    assert [p["path"] for p in d["rose"]] == [
        "/collections/quilts",
        "/collections/round-tablecloths",
    ]
    assert d["rose_count"] == 2


def test_a_page_with_too_few_visits_gets_no_change() -> None:
    now = [page("/collections/quilts", 11000, 0.588), page("/products/tiny", 99, 0.90, "Product")]
    before = [
        page("/collections/quilts", 10000, 0.40, None),
        page("/products/tiny", 500, 0.10, None),
    ]
    d = landing.bounce_summary("RBP", FOUR_WEEKS, BEFORE, shopify_answering(now, before, []))
    tiny = d["top"][1]
    assert tiny["path"] == "/products/tiny" and tiny["sessions"] == 99
    assert (
        tiny["bounce_change_pts"] is None and tiny["bounce_flag"] is False
    )  # 80 points, 99 visits
    assert d["min_sessions"] == 100
    assert d["top"][0]["bounce_flag"] is True


def test_only_three_rising_pages_are_named_but_all_are_counted() -> None:
    now = [page(f"/p{i}", 1000 - i, 0.60) for i in range(6)]
    before = [page(f"/p{i}", 1000, 0.40, None) for i in range(6)]
    d = landing.bounce_summary("RBP", FOUR_WEEKS, BEFORE, shopify_answering(now, before, []))
    assert [p["path"] for p in d["rose"]] == ["/p0", "/p1", "/p2"]
    assert d["rose_count"] == 6


def test_the_pages_together_are_the_same_pages_both_times() -> None:
    d = landing.bounce_summary("RBP", FOUR_WEEKS, BEFORE, shopify_answering(NOW, BEFORE_ROWS, []))
    a = d["all"]
    pages = [(11224, 58.8), (7691, 51.1), (5702, 30.9), (2327, 54.1), (900, 40.0), (50, 90.0)]
    assert a["sessions"] == sum(s for s, _ in pages)
    assert a["bounce_rate"] == pytest.approx(sum(s * b for s, b in pages) / a["sessions"], abs=0.01)
    # "/collections/gone" (before only, 90% bounce) is left out, so it cannot pull the change down
    olds = [(10000, 51.13), (7000, 49.24), (6000, 34.7), (2000, 49.1), (800, 35.01), (40, 10.0)]
    assert a["previous_bounce_rate"] == pytest.approx(
        sum(s * b for s, b in olds) / sum(s for s, _ in olds), abs=0.01
    )
    assert a["bounce_change_pts"] == pytest.approx(
        a["bounce_rate"] - a["previous_bounce_rate"], abs=0.01
    )


def test_without_a_comparison_there_is_one_read_and_no_change() -> None:
    seen: list[str] = []
    d = landing.bounce_summary("RBP", FOUR_WEEKS, None, shopify_answering(NOW, BEFORE_ROWS, seen))
    assert len(seen) == 1
    assert d["all"]["previous_bounce_rate"] is None and d["all"]["bounce_change_pts"] is None
    assert all(p["bounce_change_pts"] is None and not p["bounce_flag"] for p in d["top"])
    assert d["rose_count"] == 0


def test_the_comparison_failing_still_shows_the_pages_and_says_so(
    caplog: pytest.LogCaptureFixture,
) -> None:
    gql = shopify_answering(NOW, RuntimeError("Shopify timed out"), [])
    d = landing.bounce_summary("RBP", FOUR_WEEKS, BEFORE, gql)
    assert d["top"][0]["path"] == "/collections/quilts"
    assert all(p["bounce_change_pts"] is None and not p["bounce_flag"] for p in d["top"])
    assert d["all"]["previous_bounce_rate"] is None and d["all"]["bounce_change_pts"] is None
    assert set(d["errors"]) == {"pages_prev"}
    assert "comparison was not read" in caplog.text


def test_a_page_new_this_time_does_not_change_the_store() -> None:
    # a Black Friday page only now: "/" did not change, so neither does the bounce together
    now = [page("/", 1000, 0.50, "Homepage"), page("/pages/black-friday", 1000, 0.90, "Page")]
    before = [page("/", 1000, 0.50, None)]
    d = landing.bounce_summary("RBP", FOUR_WEEKS, BEFORE, shopify_answering(now, before, []))
    assert d["all"]["bounce_rate"] == pytest.approx(50.0)
    assert d["all"]["previous_bounce_rate"] == pytest.approx(50.0)
    assert d["all"]["bounce_change_pts"] == pytest.approx(0.0)
    assert d["errors"] == {}


def test_the_pages_failing_says_shopify_did_not_answer() -> None:
    def gql(_q: str, v: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"shopifyqlQuery": {"parseErrors": ["busy"], "tableData": None}}

    with pytest.raises(shopify.AnalyticsError):
        landing.bounce_summary("RBP", FOUR_WEEKS, BEFORE, gql)


def test_the_card_reads_exactly_what_the_landing_pages_tab_reads() -> None:
    # the same query text, so either one reuses the other's cached Shopify answer
    card: list[str] = []
    landing.bounce_summary("RBP", FOUR_WEEKS, BEFORE, shopify_answering(NOW, BEFORE_ROWS, card))
    conversion.clear_cache()
    tab: list[str] = []
    landing.landing_pages("RBP", FOUR_WEEKS, BEFORE, shopify_answering(NOW, BEFORE_ROWS, tab))
    assert set(card) <= set(tab)


def test_too_few_visits_together_give_no_change() -> None:
    # one day needs 30 visits a side before a change is given
    day = (date(2026, 12, 13), date(2026, 12, 13))
    day_before = (date(2026, 12, 6), date(2026, 12, 6))
    now = [page("/", 29, 0.60, "Homepage")]
    before = [page("/", 500, 0.20, None)]
    d = landing.bounce_summary("RBP", day, day_before, shopify_answering(now, before, []))
    assert d["min_sessions"] == 30
    assert d["all"]["bounce_rate"] == pytest.approx(60.0)
    assert d["all"]["bounce_change_pts"] is None
    now = [page("/", 30, 0.60, "Homepage")]
    conversion.clear_cache()
    d = landing.bounce_summary("RBP", day, day_before, shopify_answering(now, before, []))
    assert d["all"]["bounce_change_pts"] == pytest.approx(40.0)


def test_it_reads_the_200_busiest_landing_pages_without_bots() -> None:
    seen: list[str] = []
    landing.bounce_summary("RBP", FOUR_WEEKS, BEFORE, shopify_answering(NOW, BEFORE_ROWS, seen))
    pages = next(q for q in seen if "landing_page_type" in q)
    assert "FROM sessions" in pages and "human_or_bot_session = 'Human'" in pages
    assert "SINCE 2026-11-16 UNTIL 2026-12-13" in pages
    assert pages.endswith("ORDER BY sessions DESC LIMIT 200")

"""Creative > Google (modules/creative/google_page.py; owner, 31 Dec 2026): which lines sell best,
which are worth replacing, and what the page says while there is nothing to show. Made-up lines."""

from __future__ import annotations

from typing import Any

import pytest
import tests.fixtures.seo  # noqa: F401 - the tests' own database

from flowmerce.modules.ads import data
from flowmerce.modules.creative import google_page, google_words, versions
from flowmerce.modules.creative.service import InputError
from flowmerce.modules.shipping.supabase import SupabaseError


def line(words: str, views: int = 1000, clicks: int = 100, sold: float | None = 5, **more: Any):  # type: ignore[no-untyped-def]
    return {
        "window_from": "2026-10-02",
        "window_to": "2026-12-30",
        "campaign_id": "1",
        "campaign_name": "Round",
        "channel": "pmax",
        "group_id": "7",
        "group_name": "Round group",
        "strength": "AVERAGE",
        "slot": "HEADLINE",
        "asset_id": words,
        "words": words,
        "link": None,
        "by_google": False,
        "spend": 10.0,
        "impressions": views,
        "clicks": clicks,
        "purchases": sold,
        "purchase_value": None if sold is None else sold * 80,
        **more,
    }


def verdict(one: dict[str, Any], *others: dict[str, Any]) -> str | None:
    return next(x["verdict"] for x in google_page.judged([one, *others]) if x["words"] == "one")


OTHERS = [line("a"), line("b"), line("c"), line("d")]  # 5 purchases in 100 clicks


# ------------------------------------------------------------------ sells less, sells best
def test_a_line_whose_clicks_seldom_buy_sells_less() -> None:
    assert verdict(line("one", clicks=200, sold=4), *OTHERS) == "less"
    assert verdict(line("one", clicks=1000, sold=25), *OTHERS) == "less"
    assert verdict(line("one", clicks=1000, sold=26), *OTHERS) is None, "more than half"
    assert verdict(line("one", clicks=120, sold=3), *OTHERS) is None, "chance explains it"


def test_a_line_whose_clicks_often_buy_sells_best() -> None:
    assert verdict(line("one", clicks=200, sold=18), *OTHERS) == "best"
    assert verdict(line("one", clicks=200, sold=17), *OTHERS) is None, "chance explains it"
    many = line("a", clicks=2000, sold=100)
    assert verdict(line("one", clicks=2000, sold=150), many) == "best"
    assert verdict(line("one", clicks=2000, sold=149), many) is None, "under one and a half"


def test_a_line_is_judged_only_once_its_clicks_should_have_sold_three() -> None:
    assert verdict(line("one", clicks=71, sold=0), *OTHERS) == "less"
    assert verdict(line("one", clicks=70, sold=0), *OTHERS) is None


@pytest.mark.parametrize(
    ("clicks", "sold", "other_clicks", "other_sold"),
    [(300, 8, 30, 2), (500, 20, 10, 1), (400, 10, 100, 1), (980, 90, 20, 10)],
)
def test_a_few_clicks_on_the_other_lines_decide_nothing(
    clicks: int, sold: float, other_clicks: int, other_sold: float
) -> None:
    main = line("one", clicks=clicks, sold=sold)
    assert verdict(main, line("a", clicks=other_clicks, sold=other_sold)) is None


def test_the_only_seller_among_well_clicked_lines_sells_best() -> None:
    silent = [line(w, clicks=400, sold=0) for w in ("a", "b")]
    assert verdict(line("one", clicks=400, sold=30), *silent) == "best"


def test_a_line_is_measured_against_the_others_not_itself() -> None:
    [one, *_] = google_page.judged([line("one", views=9000, clicks=200, sold=4), *OTHERS])
    assert one["expected"] == 10


def test_a_line_is_compared_with_its_own_kind_only() -> None:
    long = [line(w, slot="LONG_HEADLINE", clicks=200, sold=0) for w in ("one", "e", "f")]
    assert verdict(long[0], *long[1:], *OTHERS) is None


def test_the_only_line_of_its_kind_has_nothing_to_be_compared_with() -> None:
    [one] = google_page.judged([line("one", clicks=500, sold=0)])
    assert (one["verdict"], one["expected"]) == (None, None)


# ------------------------------------------------------------------ hardly shown
def test_a_line_google_hardly_shows_is_worth_replacing() -> None:
    assert verdict(line("one", views=249, clicks=2, sold=0), *OTHERS) == "hardly"
    assert verdict(line("one", views=250, clicks=2, sold=0), *OTHERS) is None


def test_a_never_shown_line_is_hardly_shown() -> None:
    assert verdict(line("one", views=0, clicks=0, sold=0), *OTHERS) == "hardly"


def test_a_hardly_shown_line_that_sold_more_than_its_share_is_spared() -> None:
    assert verdict(line("one", views=100, clicks=10, sold=1), *OTHERS) is None


def test_few_views_say_nothing_yet() -> None:
    few = [line(w, views=240, clicks=1, sold=0) for w in ("a", "b", "c", "d")]
    assert verdict(line("one", views=39, clicks=0, sold=0), *few) is None
    assert verdict(line("one", views=40, clicks=0, sold=0), *few) == "hardly"


def test_a_search_line_is_judged_by_its_views_alone() -> None:
    others = [line(w, sold=None) for w in ("a", "b", "c")]
    hardly = line("one", views=30, clicks=5, sold=None)
    assert verdict(hardly, *others) == "hardly"
    assert verdict(line("one", clicks=900, sold=None), *others) is None


def test_googles_own_lines_are_never_worth_replacing_and_do_not_move_the_middle() -> None:
    assert verdict(line("one", views=1, clicks=0, sold=0, by_google=True), *OTHERS) is None
    assert verdict(line("one", clicks=200, sold=1, by_google=True), *OTHERS) is None
    assert verdict(line("one", clicks=200, sold=20, by_google=True), *OTHERS) == "best"
    google = [line(f"g{i}", views=1, clicks=0, sold=0, by_google=True) for i in range(9)]
    assert verdict(line("one", views=100, clicks=1, sold=0), *OTHERS, *google) == "hardly"


# ------------------------------------------------------------------ the page
@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A brand with a Google account; the test sets its lines."""
    kept: dict[str, Any] = {"account": {"currency": "USD"}, "lines": []}
    monkeypatch.setenv("CREATIVE_DEMO", "false")
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("RIDHI_META_AD_ACCOUNT_ID", "act_1")
    monkeypatch.setenv("RIDHI_META_ACCESS_TOKEN", "t")
    monkeypatch.setenv("ADS_GOOGLE_ASSETS", "on")
    monkeypatch.setattr(google_page, "google_account", lambda brand: None)
    monkeypatch.setattr(data, "account", lambda key, c=None: kept["account"])
    monkeypatch.setattr(data, "google_lines", lambda key, c=None: kept["lines"])
    return kept


def test_the_page_has_the_most_shown_ad_first_and_media_apart(live: dict[str, Any]) -> None:
    live["lines"] = [
        line("small", views=10, group_id="1", group_name="Small"),
        line("big", views=900),
        line("bigger", views=950),
        line("", views=700, slot="MARKETING_IMAGE", asset_id="p", link="https://example.com/a"),
        line("", views=1, slot="YOUTUBE_VIDEO", asset_id="v"),
    ]
    page = google_page.page("ridhi")
    assert (page["note"], page["from"], page["to"], page["currency"]) == (
        None,
        "2026-10-02",
        "2026-12-30",
        "USD",
    )
    assert [a["name"] for a in page["ads"]] == ["Round group", "Small"]
    assert [x["words"] for x in page["ads"][0]["lines"]] == ["bigger", "big"]
    assert [m["video"] for m in page["media"]] == [False, True]
    assert [m["url"] for m in page["media"]] == ["https://example.com/a", None]


def test_saved_lines_show_only_under_a_line_that_is_still_weak(
    live: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(versions, "_live_offer_quietly", lambda _brand: None)
    monkeypatch.setattr(versions, "_confirmed_claims", lambda _brand: frozenset())
    saved = {"7|Headline|one": ["New one"], "7|Headline|a": ["New a"]}
    monkeypatch.setattr(google_words, "_saved", lambda _brand: saved)
    live["lines"] = [line("one", clicks=200, sold=4), *OTHERS]
    page = google_page.page("ridhi")
    lines = {x["words"]: x for x in page["ads"][0]["lines"]}
    assert lines["one"]["choices"] == [{"words": "New one", "problems": []}]
    assert "choices" not in lines["a"]
    assert set(page["writing"]) == {"ready", "weekUsd", "limitUsd"}


def test_writing_asks_for_the_ad_pressed_and_answers_with_the_page(
    live: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[Any] = []
    monkeypatch.setattr(google_words, "write", lambda *given: asked.append(given))
    live["lines"] = [line("a", views=9), line("b", group_id="8", views=8)]
    assert len(google_page.write_lines("ridhi", "8")["ads"]) == 2
    brand, ad, all_ads = asked[0]
    assert (brand, ad["id"], len(all_ads)) == ("ridhi", "8", 2)
    with pytest.raises(InputError, match="not on the page"):
        google_page.write_lines("ridhi", "99")
    assert len(asked) == 1


def test_an_ad_says_whether_its_sales_are_known(live: dict[str, Any]) -> None:
    live["lines"] = [line("a"), line("b", sold=None, group_id="8", views=5)]
    known, unknown = google_page.page("ridhi")["ads"]
    assert (known["salesKnown"], unknown["salesKnown"]) == (True, False)
    assert (unknown["lines"][0]["purchases"], unknown["lines"][0]["sales"]) == (None, None)


def test_two_ads_of_one_name_can_be_told_apart(live: dict[str, Any]) -> None:
    live["lines"] = [
        line("a", views=9),
        line("b", group_id="8", views=8),
        line("c", group_id="9", group_name="Other", views=7),
    ]
    names = [a["name"] for a in google_page.page("ridhi")["ads"]]
    assert names == ["Round group (1)", "Round group (2)", "Other"]


def test_the_page_says_why_there_is_nothing(
    live: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "next daily read" in google_page.page("ridhi")["note"]
    monkeypatch.setenv("ADS_GOOGLE_ASSETS", "")
    assert "switched off" in google_page.page("ridhi")["note"]
    live["account"] = None
    said = google_page.page("cpc")["note"]
    assert said == "Cotton Print Club has no Google Ads account in Flowmerce."


def test_a_missing_table_is_said_and_another_problem_is_raised(
    live: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(state: str) -> None:
        def read(key: str, c: Any = None) -> None:
            raise SupabaseError(state, "x")

        monkeypatch.setattr(data, "google_lines", read)

    failing("schema_missing")
    assert "ads_google_assets.sql" in google_page.page("ridhi")["note"]
    failing("connection_failed")
    with pytest.raises(SupabaseError):
        google_page.page("ridhi")


def test_demo_mode_shows_no_real_line(
    live: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    live["lines"] = [line("a")]
    monkeypatch.setenv("CREATIVE_DEMO", "true")
    page = google_page.page("ridhi")
    assert page["demo"] and page["ads"] == []

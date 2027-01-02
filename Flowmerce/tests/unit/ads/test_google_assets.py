"""The daily read of the Google ads' lines (modules/ads/google_assets.py; owner, 31 Dec 2026). No
network: Google and Supabase are httpx.MockTransport fakes, and the lines are made up."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import httpx
import pytest
from tests.unit.ads.test_google import ACC, GOOGLE_ENV
from tests.unit.ads.test_new_database import ACCOUNT_ID, CFG, STORE_ID, WORKSPACE_ID, FakeDb

from flowmerce.modules.ads import data, google_assets
from flowmerce.modules.ads.google_ads import GoogleAdsClient
from flowmerce.modules.shipping.supabase import SupabaseClient

FROM, TO = date(2026, 10, 2), date(2026, 12, 30)
NOW = datetime(2026, 12, 31, 6, tzinfo=UTC)
ACCOUNT = {"id": ACCOUNT_ID, "external_id": "1234567890", "currency": "USD", "timezone": "UTC"}
TABLE = "ads_google_line"
CAMPAIGN = {"id": "1", "name": "Round", "advertisingChannelType": "PERFORMANCE_MAX"}
GROUP = {"id": "7", "name": "Round group", "adStrength": "AVERAGE"}


def pmax(asset: dict[str, Any], slot: str = "HEADLINE", **more: Any) -> dict[str, Any]:
    link = {"fieldType": slot, "source": more.pop("source", "ADVERTISER")}
    return {
        "campaign": CAMPAIGN,
        "assetGroup": GROUP,
        "assetGroupAsset": link,
        "asset": asset,
        **more,
    }


def words(asset_id: str, text: str) -> dict[str, Any]:
    return {"id": asset_id, "type": "TEXT", "textAsset": {"text": text}}


def figures(cost: float, views: int, clicks: int) -> dict[str, Any]:
    return {"costMicros": str(int(cost * 1e6)), "impressions": str(views), "clicks": str(clicks)}


def bought(asset_id: str, action: str, count: float, value: float) -> dict[str, Any]:
    by = {"conversionActionName": action, "conversionActionCategory": "PURCHASE"}
    sold = {"conversions": count, "conversionsValue": value}
    return pmax({"id": asset_id}, segments=by, metrics=sold)


def search_line(asset: dict[str, Any], source: str, metrics: dict[str, Any]) -> dict[str, Any]:
    own = {"headlines": [{"text": "Ridhi quilts"}, {"text": "Ridhi napkins"}]}
    return {
        "campaign": {"id": "2", "name": "Brand", "advertisingChannelType": "SEARCH"},
        "adGroup": {"name": "Brand group"},
        "adGroupAd": {"ad": {"id": "9", "responsiveSearchAd": own}, "adStrength": "EXCELLENT"},
        "adGroupAdAssetView": {"fieldType": "HEADLINE"},
        "asset": {**asset, "source": source},
        "metrics": metrics,
    }


class FakeGoogle:
    """Google Ads: answers each question by what it asks for."""

    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.asked: list[str] = []
        self.listed = [
            pmax(words("11", "Round tablecloths")),
            pmax(words("12", "Never shown")),
            pmax(words("13", "Made by Google"), source="AUTOMATICALLY_CREATED"),
        ]
        self.shown = [pmax({"id": "11"}, metrics=figures(12.5, 900, 30))]
        self.sold = [
            bought("11", "Shop Purchase", 1.25, 100),
            bought("11", "App Purchase", 1, 50.5),
            bought("11", "Web click", 9, 9),
        ]
        self.search: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 3600})
        question = json.loads(request.content)["query"]
        self.asked.append(question)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "no"}})
        return httpx.Response(200, json={"results": self._answer(question)})

    def _answer(self, question: str) -> list[dict[str, Any]]:
        if "ad_group_ad_asset_view" in question:
            return self.search
        if "segments.conversion_action_name" in question:
            return self.sold
        return self.shown if "metrics.cost_micros" in question else self.listed

    def client(self) -> GoogleAdsClient:
        return GoogleAdsClient(ACC, transport=httpx.MockTransport(self), sleep=lambda s: None)


@pytest.fixture(autouse=True)
def _switched_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for k, v in GOOGLE_ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("CPC_GOOGLE_ADS_CUSTOMER_ID", raising=False)
    monkeypatch.setenv("ADS_GOOGLE_ASSETS", "on")
    google_assets._NOTHING_ON.clear()
    data.forget()
    yield
    google_assets._NOTHING_ON.clear()
    data.forget()


def lines_of(google: FakeGoogle) -> dict[str, dict[str, Any]]:
    return {r["words"]: r for r in google_assets.lines(google.client(), FROM, TO)}


def read(db: FakeDb, google: FakeGoogle, brand: str = "ridhi", now: datetime = NOW) -> str:
    return google_assets.read_once_a_day(brand, db.client(), google.client(), now)


# ------------------------------------------------------------------ what Google is asked and says
def test_a_performance_max_line_has_its_figures_and_real_purchases() -> None:
    line = lines_of(FakeGoogle())["Round tablecloths"]
    assert (line["impressions"], line["clicks"], line["spend"]) == (900, 30, 12.5)
    assert (line["purchases"], line["purchase_value"]) == (2.25, 150.5), "no $1 clicks"
    assert (line["channel"], line["group_name"], line["strength"]) == (
        "pmax",
        "Round group",
        "AVERAGE",
    )


def test_a_line_google_never_showed_is_there_with_zeros() -> None:
    line = lines_of(FakeGoogle())["Never shown"]
    assert (line["impressions"], line["purchases"]) == (0, 0)


def test_google_marks_its_own_performance_max_lines() -> None:
    found = lines_of(FakeGoogle())
    assert found["Made by Google"]["by_google"] and not found["Round tablecloths"]["by_google"]


def test_only_ads_that_are_on_are_asked_for_and_only_read() -> None:
    google = FakeGoogle()
    lines_of(google)
    assert len(google.asked) == 4
    for question in google.asked:
        assert question.startswith("SELECT ") and "campaign.status = 'ENABLED'" in question
    assert sum("BETWEEN '2026-10-02' AND '2026-12-30'" in q for q in google.asked) == 3


def test_a_search_lines_purchases_are_unknown_not_zero() -> None:
    google = FakeGoogle()
    google.search = [search_line(words("21", "Ridhi quilts"), "ADVERTISER", figures(5, 100, 40))]
    line = lines_of(google)["Ridhi quilts"]
    assert (line["impressions"], line["channel"]) == (100, "search")
    assert line["purchases"] is None and line["purchase_value"] is None


def test_a_search_line_is_the_teams_when_the_ad_lists_it() -> None:
    google = FakeGoogle()
    some = figures(1, 10, 1)
    google.search = [
        search_line(words("21", "Ridhi napkins"), "AUTOMATICALLY_CREATED", some),
        search_line(words("22", "Shop home decor"), "ADVERTISER", some),
    ]
    found = lines_of(google)
    assert not found["Ridhi napkins"]["by_google"], "Google's idea, taken into the ad"
    assert found["Shop home decor"]["by_google"], "the ad does not list it"


def test_a_kind_of_ad_without_a_list_goes_by_googles_mark() -> None:
    google = FakeGoogle()
    row = search_line(words("21", "Display words"), "AUTOMATICALLY_CREATED", figures(1, 10, 1))
    del row["adGroupAd"]["ad"]["responsiveSearchAd"]
    google.search = [row]
    assert lines_of(google)["Display words"]["by_google"]
    row["asset"]["source"] = "ADVERTISER"
    assert not lines_of(google)["Display words"]["by_google"]


def test_pictures_and_videos_have_a_safe_address_and_logos_are_left_out() -> None:
    def picture(asset_id: str, url: str) -> dict[str, Any]:
        size = {"widthPixels": "1200", "heightPixels": "628", "url": url}
        return {"id": asset_id, "type": "IMAGE", "imageAsset": {"fullSize": size}}

    def video(asset_id: str, youtube: str) -> dict[str, Any]:
        return {
            "id": asset_id,
            "type": "YOUTUBE_VIDEO",
            "youtubeVideoAsset": {"youtubeVideoId": youtube},
        }

    google = FakeGoogle()
    google.listed = [
        pmax(picture("31", "https://example.com/a.jpg"), "MARKETING_IMAGE"),
        pmax(picture("32", "javascript:alert(1)"), "MARKETING_IMAGE"),
        pmax(picture("33", "https://example.com/logo.png"), "LOGO"),
        pmax(video("34", "b1xA_IPOdQs"), "YOUTUBE_VIDEO"),
        pmax(video("35", "x&list=1"), "YOUTUBE_VIDEO"),
        pmax(words("36", "Ridhi"), "BUSINESS_NAME"),
    ]
    found = {r["asset_id"]: r for r in google_assets.lines(google.client(), FROM, TO)}
    assert set(found) == {"31", "32", "34", "35"}
    assert (found["31"]["words"], found["31"]["link"]) == ("1200×628", "https://example.com/a.jpg")
    assert found["32"]["link"] is None and found["35"]["link"] is None
    assert found["34"]["link"] == "https://www.youtube.com/watch?v=b1xA_IPOdQs"


# ------------------------------------------------------------------ once a day
def test_the_read_covers_90_full_days_and_replaces_the_one_before() -> None:
    db = FakeDb({"ads_account": [ACCOUNT]})
    assert read(db, FakeGoogle()) == "saved"
    [(where, rows)] = db.sent("POST", TABLE)
    assert ("on_conflict", "ad_account_id,window_to,campaign_id,group_id,slot,asset_id") in where
    assert len(rows) == 3
    for row in rows:
        assert (row["window_from"], row["window_to"]) == ("2026-10-02", "2026-12-30")
        assert (row["store_id"], row["workspace_id"], row["ad_account_id"]) == (
            STORE_ID,
            WORKSPACE_ID,
            ACCOUNT_ID,
        )
    [(dropped, _)] = db.sent("DELETE", TABLE)
    assert ("window_to", "lt.2026-12-30") in dropped
    assert ("ad_account_id", f"eq.{ACCOUNT_ID}") in dropped


def test_yesterday_is_the_ad_accounts_own() -> None:
    db = FakeDb({"ads_account": [ACCOUNT | {"timezone": "America/New_York"}]})
    assert read(db, FakeGoogle(), now=datetime(2027, 1, 1, 3, tzinfo=UTC)) == "saved"
    assert db.sent("POST", TABLE)[0][1][0]["window_to"] == "2026-12-30", "still 31 Dec there"


def test_a_second_round_the_same_day_asks_google_nothing() -> None:
    db, google = FakeDb({"ads_account": [ACCOUNT], TABLE: [{"slot": "HEADLINE"}]}), FakeGoogle()
    assert read(db, google) == "kept"
    assert google.asked == [] and db.writes() == []


def test_an_account_with_no_ads_on_is_asked_once_a_day_and_keeps_the_last_read() -> None:
    db, google = FakeDb({"ads_account": [ACCOUNT]}), FakeGoogle()
    google.listed = []
    assert [read(db, google), read(db, google)] == ["empty", "empty"]
    assert len(google.asked) == 4 and db.writes() == []
    assert read(db, google, now=datetime(2027, 1, 1, 6, tzinfo=UTC)) == "empty"
    assert len(google.asked) == 8, "the next day it is asked again"


def test_nothing_is_asked_while_it_is_off_not_set_up_or_never_synced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    google = FakeGoogle()
    assert read(FakeDb({"ads_account": []}), google) == "waiting"
    assert read(FakeDb(), google, "cpc") == "not_configured"
    monkeypatch.setenv("ADS_GOOGLE_ASSETS", "")
    assert read(FakeDb({"ads_account": [ACCOUNT]}), google) == "off"
    assert google.asked == []


def test_before_the_table_is_made_google_is_not_asked() -> None:
    db, google = FakeDb({"ads_account": [ACCOUNT]}), FakeGoogle()

    def no_table(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(TABLE):
            return httpx.Response(404, json={"code": "PGRST205", "message": "no table"})
        return db(request)

    client = SupabaseClient(CFG, transport=httpx.MockTransport(no_table))
    assert google_assets.read_once_a_day("ridhi", client, google.client(), NOW) == "waiting"
    assert google.asked == []


def test_a_refusal_by_google_saves_nothing_and_raises_nothing() -> None:
    db = FakeDb({"ads_account": [ACCOUNT]})
    assert read(db, FakeGoogle(status=403)) == "failed"
    assert db.writes() == []


# ------------------------------------------------------------------ reading them back
def test_only_the_newest_read_is_handed_on() -> None:
    rows = [{"window_to": "2026-12-30", "words": "new"}, {"window_to": "2026-12-29", "words": "x"}]
    db = FakeDb({TABLE: rows})
    assert [r["words"] for r in data.google_lines("google:ridhi", db.client())] == ["new"]
    order = dict(db.sent("GET", TABLE)[0][0])["order"]
    assert order.startswith("window_to.desc,impressions.desc")
    assert data.google_lines("google:ridhi", FakeDb({TABLE: []}).client()) == []


def test_the_old_database_is_never_read_for() -> None:
    old = FakeDb(schema="ads")
    assert data.google_lines_saved("google:ridhi", TO, old.client())
    assert data.google_lines("google:ridhi", old.client()) == []
    assert data.save_google_lines("google:ridhi", FROM, TO, [{"slot": "x"}], old.client()) == 0
    assert old.calls == []

"""Who made each ad (creative/makers.py) and the My creatives routes: one maker per ad, picked from
Settings → Team, saved in flowmerce.creative_ad_maker; the routes stay shut while the switch is off
and carry no money. No network: Supabase is an httpx.MockTransport."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from tests.fixtures.accounts import H
from tests.fixtures.seo import local_client
from tests.unit.creative.test_creators import money_keys
from tests.unit.creative.test_new_database_tags import CFG, STORE_ID, WORKSPACE_ID, FakeDb
from tests.unit.creative.test_routes import ENV_KEYS

from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.ads.config import set_ads_client
from flowmerce.modules.creative import creators, makers
from flowmerce.modules.creative.config import set_creative_client
from flowmerce.modules.creative.makers import MakerError
from flowmerce.modules.creative.newdb import NewDbCreative
from flowmerce.modules.seo import accounts_store
from flowmerce.modules.seo.config import config as seo_config
from flowmerce.modules.shipping.supabase import SupabaseClient

ASHA, OLD = "a0000000-0000-4000-8000-000000000001", "b0000000-0000-4000-8000-000000000002"
PEOPLE = [
    {"id": ASHA, "name": "Asha", "active": True},
    {"id": OLD, "name": "Old editor", "active": False},
]
AD = {"external_id": "120210", "name": "Quilt reel", "ads_creative": {"format": "video"}}


class NoMakerTable(FakeDb):
    """The database before creative_makers.sql has run."""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/creative_ad_maker"):
            self.calls.append((request.method, "creative_ad_maker", [], None))
            body = {"code": "PGRST205", "message": "Could not find the table"}
            return httpx.Response(404, json=body)
        return super().__call__(request)


def connect(db: FakeDb, monkeypatch: pytest.MonkeyPatch) -> FakeDb:
    monkeypatch.setenv("CREATIVE_DEMO", "false")
    monkeypatch.setenv("DEMO_MODE", "false")
    db.tables["ads_ad"] = [AD]
    transport = httpx.MockTransport(db)
    set_ads_client(SupabaseClient(CFG, transport=transport))
    set_creative_client(NewDbCreative(CFG, transport=transport))
    ads_data.forget()
    return db


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeDb]:
    yield connect(FakeDb(), monkeypatch)
    set_ads_client(None)
    set_creative_client(None)
    ads_data.forget()


@pytest.fixture
def no_table(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeDb]:
    yield connect(NoMakerTable(), monkeypatch)
    set_ads_client(None)
    set_creative_client(None)
    ads_data.forget()


# ---------------- saving ----------------


def test_a_maker_is_one_row_per_ad_keyed_by_the_store(fake: FakeDb) -> None:
    out = makers.save("ridhi", ["120210", "120210"], ASHA, PEOPLE, "owner@ridhi.test")
    assert out == {"adIds": ["120210"], "madeBy": ASHA}
    [(params, rows)] = fake.sent("POST", "creative_ad_maker")
    assert ("on_conflict", "ad_id") in params  # saving again replaces, never adds a second maker
    assert rows == [
        {
            "ad_id": "120210",
            "made_by": ASHA,
            "updated_by": "owner@ridhi.test",
            "store_id": STORE_ID,
            "workspace_id": WORKSPACE_ID,
        }
    ]


def test_not_set_removes_the_row(fake: FakeDb) -> None:
    assert makers.save("ridhi", ["120210"], None, PEOPLE, "owner") == {
        "adIds": ["120210"],
        "madeBy": None,
    }
    [(params, _)] = fake.sent("DELETE", "creative_ad_maker")
    assert ("ad_id", "in.(120210)") in params and ("store_id", f"eq.{STORE_ID}") in params
    assert fake.sent("POST", "creative_ad_maker") == []


@pytest.mark.parametrize(
    ("person", "message"),
    [
        ("c0000000-0000-4000-8000-000000000003", "not in Settings → Team"),
        (OLD, "Old editor is switched off"),
    ],
)
def test_only_an_active_team_member_can_be_the_maker(
    fake: FakeDb, person: str, message: str
) -> None:
    with pytest.raises(MakerError, match=message):
        makers.save("ridhi", ["120210"], person, PEOPLE, "owner")
    assert fake.sent("POST", "creative_ad_maker") == []


def test_an_ad_of_another_store_is_refused_and_nothing_is_saved(fake: FakeDb) -> None:
    with pytest.raises(MakerError, match="Ad 999 is not one of ridhi's ads"):
        makers.save("ridhi", ["120210", "999"], ASHA, PEOPLE, "owner")
    assert fake.sent("POST", "creative_ad_maker") == []


@pytest.mark.parametrize(
    ("ad_ids", "message"),
    [
        ([], "at least one ad"),
        ("120210", "as a list"),
        (None, "as a list"),
        (["12a"], "not an ad id"),
        ([str(i) for i in range(makers.MAX_ADS + 1)], "at most 200"),
    ],
)
def test_the_ads_sent_are_checked(ad_ids: Any, message: str) -> None:
    with pytest.raises(MakerError, match=message):
        makers.checked_ads(ad_ids)


def test_two_hundred_ads_is_allowed() -> None:
    assert len(makers.checked_ads([str(i) for i in range(makers.MAX_ADS)])) == makers.MAX_ADS


def test_before_the_sql_has_run_a_save_says_which_file_to_run(no_table: FakeDb) -> None:
    with pytest.raises(MakerError, match="creative_makers.sql"):
        makers.save("ridhi", ["120210"], ASHA, PEOPLE, "owner")


def test_before_the_sql_has_run_every_ad_is_not_set(no_table: FakeDb) -> None:
    assert makers.by_ad("ridhi") == {}


def test_makers_are_read_by_ad(fake: FakeDb) -> None:
    fake.tables["creative_ad_maker"] = [
        {"ad_id": "120210", "made_by": ASHA, "store_id": STORE_ID},
        {"ad_id": "120211", "made_by": None, "store_id": STORE_ID},
    ]
    assert makers.by_ad("ridhi") == {"120210": ASHA}


# ---------------- the team list ----------------


def test_no_team_list_where_the_sign_in_table_is_not_set_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(seo_config, "identity_url", "")
    asked: list[Any] = []
    monkeypatch.setattr(accounts_store, "read_rows", lambda *a: asked.append(a) or [])
    assert makers.team(None) == [] and asked == []


def test_the_team_list_comes_from_the_sign_in_table_of_the_workspace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(seo_config, "identity_url", "https://id.test")
    monkeypatch.setattr(seo_config, "identity_secret_key", "sb_secret_x")
    asked: list[Any] = []
    rows = [
        {"id": ASHA, "name": "Asha", "is_active": True, "email": "never@shown.test"},
        {"id": OLD, "name": "Gone", "is_active": False, "email": f"deleted+{OLD}@deleted.invalid"},
    ]
    monkeypatch.setattr(accounts_store, "read_rows", lambda t, p: asked.append((t, p)) or rows)
    assert makers.team("w-1") == [
        {"id": ASHA, "name": "Asha", "active": True, "deleted": False},
        {"id": OLD, "name": "Gone", "active": False, "deleted": True},
    ]
    assert asked == [
        (
            "auth",
            {
                "select": "id,name,email,is_active",
                "order": "name.asc",
                "workspace_id": "eq.w-1",
            },
        )
    ]


def test_a_team_list_that_cannot_be_read_is_empty_not_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(seo_config, "identity_url", "https://id.test")
    monkeypatch.setattr(seo_config, "identity_secret_key", "sb_secret_x")

    def down(*_: Any) -> list[dict[str, Any]]:
        raise accounts_store.SignInTableError("no answer")

    monkeypatch.setattr(accounts_store, "read_rows", down)
    assert makers.team(None) == []


def test_a_deleted_person_cannot_be_given_an_ad() -> None:
    gone = [{"id": OLD, "name": "Gone", "active": False, "deleted": True}]
    with pytest.raises(makers.MakerError, match="not in Settings → Team"):
        makers.checked_person(OLD, gone)


def test_a_deleted_person_is_a_filter_choice_only_while_they_have_ads() -> None:
    gone = [{"id": OLD, "name": "Gone", "active": False, "deleted": True}]
    theirs = [{"madeBy": {"id": OLD}}]
    assert [m["name"] for m in creators.maker_counts(theirs, gone)] == ["Gone", "Not set"]
    assert [m["name"] for m in creators.maker_counts([], gone)] == ["Not set"]


# ---------------- the routes ----------------


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> Any:
    """The real application in demo mode (no ad account)."""
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    from flowmerce.modules.seo.app import create_app

    return create_app()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/creative/creators?brand=ridhi"),
        ("GET", "/api/creative/creators/ad?brand=ridhi&ad=1"),
        ("GET", "/api/creative/makers?brand=ridhi"),
        ("PUT", "/api/creative/makers?brand=ridhi"),
    ],
)
def test_every_route_is_shut_while_the_switch_is_off(
    app: Any, monkeypatch: pytest.MonkeyPatch, method: str, path: str
) -> None:
    monkeypatch.delenv("CREATIVE_CREATORS", raising=False)
    r = local_client(app).request(method, path, json={}, headers=H)
    assert r.status_code == 404 and "CREATIVE_CREATORS" in r.text


def test_my_creatives_answers_without_money(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CREATIVE_CREATORS", "on")
    r = local_client(app).get("/api/creative/creators?brand=ridhi&sort=hook&format=video")
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "demo" and body["total"] == 2  # the two sample videos
    assert money_keys(body) == []


def test_an_ad_id_that_is_not_one_is_a_400(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CREATIVE_CREATORS", "on")
    r = local_client(app).get("/api/creative/creators/ad?brand=ridhi&ad=abc")
    assert r.status_code == 400


# ---------------- the reads behind the page ----------------


def test_an_ads_whole_life_is_read_from_its_own_days_only(fake: FakeDb) -> None:
    from flowmerce.modules.creative import service

    fake.tables["ads_ad"] = [{"id": "ad-key-1"}]
    fake.tables["ads_daily"] = [
        {"day": "2026-09-02", "impressions": 40},
        {"day": "2026-12-12", "impressions": 3},
    ]
    assert service.creator_ad_dates("ridhi", "120210") == {
        "adId": "120210",
        "firstShown": "2026-09-02",
        "lastShown": "2026-12-12",
    }
    [(params, _)] = fake.sent("GET", "ads_daily")
    assert ("entity_id", "eq.ad-key-1") in params and ("impressions", "gt.0") in params
    assert ("select", "day,impressions") in params


def test_an_ad_the_store_does_not_have_is_not_found(fake: FakeDb) -> None:
    from flowmerce.modules.creative import products, service

    fake.tables["ads_ad"] = []
    with pytest.raises(products.NotFoundError, match="No ad 120210"):
        service.creator_ad_dates("ridhi", "120210")


def test_the_ad_day_read_brings_the_creators_counts_and_no_extra_request(fake: FakeDb) -> None:
    from flowmerce.modules.creative import service

    fake.tables["ads_account"] = [{"id": "acc", "platform": "meta", "currency": "INR"}]
    fake.tables["ads_ad"] = [
        {
            "id": "k1",
            "external_id": "120210",
            "name": "Quilt reel",
            "src_created_at": "2026-12-01T09:00:00Z",
            "ads_creative": {"format": "video", "video_seconds": 18},
        }
    ]
    fake.tables["ads_daily"] = [
        {
            "entity_id": "k1",
            "day": "2026-12-10",
            "link_clicks": 9,
            "add_to_cart": 2,
            "video_watch_seconds": 120,
        }
    ]
    from datetime import date

    rows, _, _ = service._read_rows("ridhi", date(2026, 12, 1), date(2026, 12, 13))
    [row] = rows
    assert (row["link_clicks"], row["add_to_cart"], row["video_watch_seconds"]) == (9, 2, 120)
    assert (row["video_seconds"], row["created_at"]) == (18, "2026-12-01T09:00:00Z")
    [(params, _)] = fake.sent("GET", "ads_daily")
    assert "link_clicks,add_to_cart,video_watch_seconds" in dict(params)["select"]

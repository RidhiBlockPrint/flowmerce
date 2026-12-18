"""Ads > Checks' "Mark fixed", "Not fixed" and "Read again now" (owner, 17 Dec 2026;
ADS_CHECK_FIX), on the Ads test fake: no network, no database. In the fake ad a2 opens a
tablecloth page while its name says quilt, so Checks lists one wrong-page problem on it."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from tests.fixtures.seo import local_client
from tests.unit.ads.test_checks_service import (
    SHOP,
    SQUARE,
    shop,  # noqa: F401 - the Checks fixture
    text,
)
from tests.unit.ads.test_sync_service import (
    CSRF,
    FakeData,
    app,  # noqa: F401 - the app fixture
)

from flowmerce.modules.ads import check_fix_service, data, service, sync, today_service
from flowmerce.modules.ads.meta import MetaError
from flowmerce.modules.shipping.supabase import SupabaseError

WRONG_PAGE = f"{SHOP}/products/red-round-tablecloth"
RIGHT_PAGE = f"{SHOP}/products/indigo-quilt"
PROBLEM = "page:a2:0"
CARD = f"setup:{PROBLEM}"
BUYER = "buyer@example.com"


@pytest.fixture
def marks(
    monkeypatch: pytest.MonkeyPatch,
    fake: FakeData,
    shop: dict[str, Any],  # noqa: F811
) -> dict[str, dict[str, Any]]:
    """ADS_CHECK_FIX on, a2 on the wrong page, and the saved marks in this dict (card id: mark).
    No Meta read has finished since the marks unless a test says so."""
    monkeypatch.setenv("ADS_CHECK_FIX", "on")
    shop["links"]["a2"] = WRONG_PAGE
    saved: dict[str, dict[str, Any]] = {}
    fake.account_row = {**(fake.account_row or {}), "last_read_from": None}

    def set_status(brand: str, action: dict[str, Any], status: str, by: str, c: Any = None) -> None:
        if status == "open":
            saved.pop(action["id"], None)
        else:
            now = datetime.now(UTC).isoformat()
            saved[action["id"]] = {"status": status, "updated_at": now, "updated_by": by}

    def read_marks(brand: str, c: Any = None) -> dict[str, dict[str, Any]]:
        return {k: {"reason": None, "look_again": None, **v} for k, v in saved.items()}

    monkeypatch.setattr(data, "set_action_status", set_status)
    monkeypatch.setattr(data, "action_marks", read_marks)
    return saved


def a_meta_read_started(fake: FakeData, when: datetime) -> None:
    fake.account_row = {**(fake.account_row or {}), "last_read_from": when.isoformat()}


def checks() -> dict[str, Any]:
    return service.checks("ridhi")


@pytest.fixture
def live_copy(monkeypatch: pytest.MonkeyPatch, shop: dict[str, Any]) -> list[str]:  # noqa: F811
    """This copy reads Meta; reading an ad again "reads" it by fixing or keeping its link (the
    test sets shop["fixed_in_meta"]). Returns the ads read."""
    monkeypatch.setattr(service, "reads_meta_here", lambda brand: True)
    monkeypatch.setattr(check_fix_service, "_last_read", {})
    read: list[str] = []

    def read_one(brand: str, ad_id: str, *args: Any, **kwargs: Any) -> bool:
        read.append(ad_id)
        if shop.get("fixed_in_meta"):
            shop["links"][ad_id] = RIGHT_PAGE
        return True

    monkeypatch.setattr(sync, "read_one_ad", read_one)
    return read


# ------------------------------------------------------------------ the switch
def test_with_the_switch_off_every_problem_shows_and_no_buttons(
    monkeypatch: pytest.MonkeyPatch, marks: dict[str, Any]
) -> None:
    marks[CARD] = {"status": "done", "updated_at": "2026-12-17T10:00:00+00:00"}
    monkeypatch.setenv("ADS_CHECK_FIX", "")
    out = checks()
    assert [p["id"] for p in out["problems"]] == [PROBLEM]
    assert out["marked"] == [] and out["fix"]["on"] is False and out["fix"]["reread"] is False


def test_with_the_switch_off_nothing_can_be_marked(
    monkeypatch: pytest.MonkeyPatch, marks: dict[str, Any]
) -> None:
    monkeypatch.setenv("ADS_CHECK_FIX", "")
    with pytest.raises(service.NotReadyError, match="ADS_CHECK_FIX"):
        check_fix_service.mark_fixed("ridhi", PROBLEM, BUYER)
    assert marks == {}


# ------------------------------------------------------------------ Mark fixed and Not fixed
def test_marking_fixed_moves_the_problem_to_waiting(marks: dict[str, Any]) -> None:
    out = check_fix_service.mark_fixed("ridhi", PROBLEM, BUYER)
    assert (out["id"], out["state"]) == (PROBLEM, "marked")
    assert marks[CARD]["status"] == "done"
    after = checks()
    assert after["problems"] == []
    assert [p["id"] for p in after["marked"]] == [PROBLEM]
    assert after["marked"][0]["marked"]["by"] == BUYER


def test_a_meta_read_after_the_mark_that_still_finds_it_brings_it_back(
    fake: FakeData, marks: dict[str, Any]
) -> None:
    check_fix_service.mark_fixed("ridhi", PROBLEM, BUYER)
    a_meta_read_started(fake, datetime.now(UTC) + timedelta(minutes=1))
    after = checks()
    assert after["marked"] == []
    assert after["problems"][0]["still_found"]["by"] == BUYER


def test_a_meta_read_that_started_before_the_mark_keeps_it_waiting(
    fake: FakeData, marks: dict[str, Any]
) -> None:
    a_meta_read_started(fake, datetime.now(UTC) - timedelta(minutes=1))
    check_fix_service.mark_fixed("ridhi", PROBLEM, BUYER)
    assert [p["id"] for p in checks()["marked"]] == [PROBLEM]


def test_a_mark_whose_ad_was_fixed_leaves_both_lists(
    shop: dict[str, Any],  # noqa: F811
    marks: dict[str, Any],
) -> None:
    check_fix_service.mark_fixed("ridhi", PROBLEM, BUYER)
    shop["links"]["a2"] = RIGHT_PAGE
    after = checks()
    assert after["problems"] == [] and after["marked"] == []
    assert "a2" in {a["id"] for a in after["clear"]}


def test_not_fixed_puts_it_back_on_the_list(marks: dict[str, Any]) -> None:
    check_fix_service.mark_fixed("ridhi", PROBLEM, BUYER)
    out = check_fix_service.mark_not_fixed("ridhi", PROBLEM, BUYER)
    assert out["state"] == "open" and marks == {}
    assert [p["id"] for p in checks()["problems"]] == [PROBLEM]


def test_a_problem_no_longer_found_cannot_be_marked(marks: dict[str, Any]) -> None:
    with pytest.raises(LookupError, match="reload"):
        check_fix_service.mark_fixed("ridhi", "page:a9:0", BUYER)
    assert marks == {}


def test_marks_that_cannot_be_read_show_every_problem_and_say_so(
    monkeypatch: pytest.MonkeyPatch, marks: dict[str, Any]
) -> None:
    def broken(brand: str, c: Any = None) -> Any:
        raise SupabaseError("unavailable", "the database is down")

    monkeypatch.setattr(data, "action_marks", broken)
    out = checks()
    assert [p["id"] for p in out["problems"]] == [PROBLEM]
    assert any("marks could not be read" in n for n in out["notes"])


# ------------------------------------------------------------------ steady problem ids
def ids_on(ad_id: str) -> list[str]:
    return sorted(p["id"] for p in checks()["problems"] if p.get("ad_id") == ad_id)


def test_a_problem_keeps_its_id_when_another_on_the_ad_is_fixed(
    shop: dict[str, Any],  # noqa: F811
    marks: dict[str, Any],
) -> None:
    shop["media"]["a2"] = list(SQUARE)
    assert ids_on("a2") == [PROBLEM, "vertical:a2:0"]
    shop["links"]["a2"] = RIGHT_PAGE
    assert ids_on("a2") == ["vertical:a2:0"]


def test_two_code_problems_on_one_ad_keep_their_ids_when_one_goes(
    fake: FakeData,
    shop: dict[str, Any],  # noqa: F811
    marks: dict[str, Any],
) -> None:
    shop["links"]["a2"] = RIGHT_PAGE
    text(fake, "a3", "Use code OLD40 or code GONE15 at checkout")
    both = ids_on("a3")
    assert len(both) == 2 and all(i.startswith("offer:a3:") for i in both)
    text(fake, "a3", "Use code GONE15 at checkout")
    (left,) = ids_on("a3")
    assert left in both


def test_a_mark_stays_on_its_problem_when_another_on_the_ad_is_fixed(
    shop: dict[str, Any],  # noqa: F811
    marks: dict[str, Any],
) -> None:
    shop["media"]["a2"] = list(SQUARE)
    check_fix_service.mark_fixed("ridhi", "vertical:a2:0", BUYER)
    shop["links"]["a2"] = RIGHT_PAGE
    out = checks()
    assert out["problems"] == [] and [p["id"] for p in out["marked"]] == ["vertical:a2:0"]


def test_a_picture_mark_is_not_brought_back_by_the_hourly_read(
    fake: FakeData,
    shop: dict[str, Any],  # noqa: F811
    marks: dict[str, Any],
) -> None:
    shop["media"]["a2"] = list(SQUARE)
    check_fix_service.mark_fixed("ridhi", "vertical:a2:0", BUYER)
    a_meta_read_started(fake, datetime.now(UTC) + timedelta(minutes=1))
    assert "vertical:a2:0" in {p["id"] for p in checks()["marked"]}
    assert "setup:vertical:a2:0" not in {c["id"] for c in today_service.today("ridhi")["cards"]}


# ------------------------------------------------------------------ the same mark on Today
def test_marking_fixed_on_checks_marks_the_today_card_done(marks: dict[str, Any]) -> None:
    check_fix_service.mark_fixed("ridhi", PROBLEM, BUYER)
    answer = today_service.today("ridhi")
    assert CARD not in {c["id"] for c in answer["cards"]}
    assert CARD in {c["id"] for c in answer["marked"]}


def test_a_later_read_that_still_finds_it_reopens_the_today_card(
    fake: FakeData, marks: dict[str, Any]
) -> None:
    check_fix_service.mark_fixed("ridhi", PROBLEM, BUYER)
    a_meta_read_started(fake, datetime.now(UTC) + timedelta(minutes=1))
    assert CARD in {c["id"] for c in today_service.today("ridhi")["cards"]}


def test_other_today_marks_are_not_reopened_by_a_read(
    fake: FakeData, marks: dict[str, Any]
) -> None:
    marks["stop:a4"] = {"status": "done", "updated_at": datetime.now(UTC).isoformat()}
    a_meta_read_started(fake, datetime.now(UTC) + timedelta(minutes=1))
    answer = today_service.today("ridhi")
    assert "stop:a4" not in {c["id"] for c in answer["cards"]}


# ------------------------------------------------------------------ Read again now
def test_read_again_on_a_copy_that_does_not_read_meta_is_refused(
    monkeypatch: pytest.MonkeyPatch, marks: dict[str, Any]
) -> None:
    monkeypatch.setattr(service, "reads_meta_here", lambda brand: False)
    with pytest.raises(service.NotReadyError, match="live Flowmerce"):
        check_fix_service.read_again("ridhi", "a2", BUYER)


def test_read_again_of_a_fixed_ad_clears_it(
    shop: dict[str, Any],  # noqa: F811
    marks: dict[str, Any],
    live_copy: list[str],
) -> None:
    shop["fixed_in_meta"] = True
    out = check_fix_service.read_again("ridhi", "a2", BUYER, clock=lambda: 1000.0)
    assert live_copy == ["a2"]
    assert out["still"] == [] and out["cleared"] == 1
    assert checks()["problems"] == []


def test_read_again_that_still_finds_a_marked_problem_takes_the_mark_back(
    marks: dict[str, Any], live_copy: list[str]
) -> None:
    check_fix_service.mark_fixed("ridhi", PROBLEM, BUYER)
    out = check_fix_service.read_again("ridhi", "a2", BUYER, clock=lambda: 2000.0)
    assert [p["id"] for p in out["still"]] == [PROBLEM] and out["cleared"] == 0
    assert marks == {}
    assert [p["id"] for p in checks()["problems"]] == [PROBLEM]


def test_read_again_that_fixes_one_of_two_problems_reports_the_other(
    shop: dict[str, Any],  # noqa: F811
    marks: dict[str, Any],
    live_copy: list[str],
) -> None:
    shop["media"]["a2"] = list(SQUARE)
    shop["fixed_in_meta"] = True  # the page is fixed, the pictures are still square
    out = check_fix_service.read_again("ridhi", "a2", BUYER, clock=lambda: 2500.0)
    assert [p["id"] for p in out["still"]] == ["vertical:a2:0"] and out["cleared"] == 1


def test_read_again_waits_five_minutes_per_ad(marks: dict[str, Any], live_copy: list[str]) -> None:
    check_fix_service.read_again("ridhi", "a2", BUYER, clock=lambda: 3000.0)
    with pytest.raises(service.InputError, match="try again in 5 min"):
        check_fix_service.read_again("ridhi", "a2", BUYER, clock=lambda: 3000.0 + 1)
    with pytest.raises(service.InputError, match="try again in 1 min"):
        check_fix_service.read_again("ridhi", "a2", BUYER, clock=lambda: 3000.0 + 299)
    check_fix_service.read_again("ridhi", "a2", BUYER, clock=lambda: 3000.0 + 300)
    assert live_copy == ["a2", "a2"]


def test_meta_refusing_names_the_ad_and_saves_nothing(
    monkeypatch: pytest.MonkeyPatch, marks: dict[str, Any], live_copy: list[str]
) -> None:
    def refused(brand: str, ad_id: str, *args: Any, **kwargs: Any) -> bool:
        raise MetaError("rate_limited", "Meta asks to slow down")

    monkeypatch.setattr(sync, "read_one_ad", refused)
    with pytest.raises(service.NotReadyError, match="Meta did not give .* slow down.*in 5 min"):
        check_fix_service.read_again("ridhi", "a2", BUYER, clock=lambda: 4000.0)
    assert [p["id"] for p in checks()["problems"]] == [PROBLEM]


def test_an_ad_meta_no_longer_has_is_explained(
    monkeypatch: pytest.MonkeyPatch, marks: dict[str, Any], live_copy: list[str]
) -> None:
    monkeypatch.setattr(sync, "read_one_ad", lambda brand, ad_id, *a, **k: False)
    with pytest.raises(LookupError, match="Meta no longer has"):
        check_fix_service.read_again("ridhi", "a2", BUYER, clock=lambda: 5000.0)


def test_an_ad_with_nothing_read_again_can_settle_is_refused(
    marks: dict[str, Any], live_copy: list[str]
) -> None:
    with pytest.raises(LookupError, match="nothing Read again can check"):
        check_fix_service.read_again("ridhi", "a1", BUYER, clock=lambda: 6000.0)
    assert live_copy == []


# ------------------------------------------------------------------ the one-ad read from Meta
class OneAdMeta:
    """Meta for one ad: a2 with a new vertical video; `gone` when Meta no longer has it."""

    def __init__(self, gone: bool = False) -> None:
        self.gone = gone
        self.asked: list[list[str]] = []
        self.closed = False

    def ads(self, ids: list[str] | None = None) -> list[dict[str, Any]]:
        self.asked.append(list(ids or []))
        if self.gone:
            return []
        creative = {"id": "cr9", "video_id": "v9", "object_story_spec": {}}
        return [
            {"id": "a2", "name": "V62 | Hook", "effective_status": "ACTIVE", "creative": creative}
        ]

    def image_sizes(self, hashes: list[str]) -> dict[str, tuple[int, int]]:
        return {}

    def video_sizes(self, ids: set[str]) -> dict[str, tuple[int, int]]:
        return {k: (1080, 1920) for k in ids}

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def saves(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """The Ridhi Meta account set; what the one-ad read saves and clears, kept here."""
    monkeypatch.setenv("RIDHI_META_AD_ACCOUNT_ID", "123")
    monkeypatch.setenv("RIDHI_META_ACCESS_TOKEN", "test-token")
    out: dict[str, Any] = {"ads": [], "media": None, "forgot": []}
    monkeypatch.setattr(data, "save_ads", lambda rows, c=None: out["ads"].extend(rows))
    monkeypatch.setattr(data, "keeps_ad_media", lambda c=None: True)
    monkeypatch.setattr(data, "ad_media", lambda key, c=None: {"a2": [{"media_key": "old"}]})

    def replace(key: str, ad_id: str, rows: list[dict[str, Any]], c: Any = None) -> int:
        out["media"] = (ad_id, rows)
        return len(rows)

    monkeypatch.setattr(data, "replace_ad_media", replace)
    monkeypatch.setattr(data, "forget", lambda key=None: out["forgot"].append(key))
    return out


def test_reading_one_ad_saves_it_and_its_new_pictures(saves: dict[str, Any]) -> None:
    meta = OneAdMeta()
    assert sync.read_one_ad("ridhi", "a2", meta=meta) is True  # type: ignore[arg-type]
    assert meta.asked == [["a2"]]
    assert [r["id"] for r in saves["ads"]] == ["a2"]
    ad_id, media = saves["media"]
    assert ad_id == "a2" and [(m["media_key"], m["height"]) for m in media] == [("v9", 1920)]
    assert saves["forgot"] == ["meta:ridhi"]
    assert meta.closed is False  # a client passed in is the caller's to close


def test_a_picture_read_that_fails_saves_nothing(
    monkeypatch: pytest.MonkeyPatch, saves: dict[str, Any]
) -> None:
    meta = OneAdMeta()

    def refused(ids: set[str]) -> dict[str, tuple[int, int]]:
        raise MetaError("error", "Meta error 500")

    monkeypatch.setattr(meta, "video_sizes", refused)
    with pytest.raises(MetaError):
        sync.read_one_ad("ridhi", "a2", meta=meta)  # type: ignore[arg-type]
    assert saves["ads"] == [] and saves["media"] is None


def test_an_ad_meta_no_longer_has_saves_nothing(saves: dict[str, Any]) -> None:
    assert sync.read_one_ad("ridhi", "a2", meta=OneAdMeta(gone=True)) is False  # type: ignore[arg-type]
    assert saves["ads"] == [] and saves["media"] is None


def test_reading_one_ad_needs_the_brands_meta_account(
    monkeypatch: pytest.MonkeyPatch, saves: dict[str, Any]
) -> None:
    monkeypatch.delenv("RIDHI_META_AD_ACCOUNT_ID")
    with pytest.raises(MetaError, match="not set up"):
        sync.read_one_ad("ridhi", "a2", meta=OneAdMeta())  # type: ignore[arg-type]


def test_only_the_copy_that_fills_the_ads_reads_meta_again(
    monkeypatch: pytest.MonkeyPatch, saves: dict[str, Any]
) -> None:
    monkeypatch.delenv("CPC_META_AD_ACCOUNT_ID", raising=False)  # whatever the local .env says
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "dhl,fedex")
    assert service.reads_meta_here("ridhi") is False
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "ads,dhl")
    assert service.reads_meta_here("ridhi") is True
    assert service.reads_meta_here("cpc") is False  # no CPC account in the test


# ------------------------------------------------------------------ the routes
def test_the_mark_route_marks_and_takes_back(app: Any, marks: dict[str, Any]) -> None:  # noqa: F811
    c = local_client(app)
    r = c.post("/api/ads/checks/fixed?brand=ridhi", json={"id": PROBLEM}, headers=CSRF)
    assert r.status_code == 200 and r.json()["state"] == "marked" and CARD in marks
    r = c.post(
        "/api/ads/checks/fixed?brand=ridhi", json={"id": PROBLEM, "fixed": False}, headers=CSRF
    )
    assert r.status_code == 200 and r.json()["state"] == "open" and marks == {}
    r = c.post("/api/ads/checks/fixed?brand=ridhi", json={"id": "page:a9:0"}, headers=CSRF)
    assert r.status_code == 404 and "reload" in r.json()["error"]


def test_the_read_again_route_refuses_a_bad_ad_and_another_copy(
    app: Any,  # noqa: F811
    marks: dict[str, Any],
) -> None:
    c = local_client(app)
    r = c.post("/api/ads/checks/read-again?brand=ridhi", json={"ad_id": "a2;x"}, headers=CSRF)
    assert r.status_code == 400 and "Unknown ad" in r.json()["error"]
    r = c.post("/api/ads/checks/read-again?brand=ridhi", json={"ad_id": "120"}, headers=CSRF)
    assert r.status_code == 503 and r.json()["code"] == "reads_meta_elsewhere"

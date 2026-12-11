"""Creative Strategist > Competitor ads (creative/competitor_ads.py): what a logged ad must carry,
the playbook's new hook types, the same ad logged twice, and ours-vs-theirs shares. No network."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest

from flowmerce.modules.creative import competitor_ads as ads
from flowmerce.modules.creative.competitor_ads import CompetitorAdError
from flowmerce.modules.shipping.supabase import Page, SupabaseError

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
COMPETITOR = "0b8f6a52-3c1e-4c3a-9b1d-2f9a8e7d6c5b"
LINK = "https://www.facebook.com/ads/library/?id=123"
SHOT = "rbp/" + "a" * 32 + ".jpg"


@pytest.fixture(autouse=True)
def _no_kept_store_ids() -> Iterator[None]:
    ads._ids.clear()
    yield
    ads._ids.clear()


def _ad(**kw: Any) -> dict[str, Any]:
    return {"competitor_id": COMPETITOR, "ad_link": LINK, **kw}


class FakeLog:
    """The store row, our tags, the log, and the error the next insert answers with."""

    def __init__(self, error_code: str = "") -> None:
        self.error_code = error_code
        self.inserted: list[dict[str, Any]] = []
        self.theirs: list[dict[str, Any]] = []
        self.ours: list[dict[str, Any]] = []

    def select(self, table: str, params: Any = None, **_: Any) -> Page:
        if table == "store":
            return Page([{"id": "s-rbp", "workspace_id": "w1"}], None)
        rows = self.ours if table == ads.OUR_TAGS else self.theirs
        return Page(list(rows), len(rows))

    def insert_returning(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        if self.error_code:
            raise SupabaseError("conflict", "refused", 409, self.error_code)
        self.inserted.append(row)
        return row


# ------------------------------------------------------------------------------------ fields
def test_an_ad_needs_its_competitor_and_its_link() -> None:
    with pytest.raises(CompetitorAdError, match="competitor"):
        ads.new_ad({"ad_link": LINK}, "RBP", NOW)
    with pytest.raises(CompetitorAdError, match="link"):
        ads.new_ad({"competitor_id": COMPETITOR}, "RBP", NOW)


@pytest.mark.parametrize(
    "link", ["http://example.com/ad", "www.example.com", "https://a b", "https://" + "x" * 993]
)
def test_a_link_must_be_one_https_address_of_at_most_1000_characters(link: str) -> None:
    with pytest.raises(CompetitorAdError, match="https://"):
        ads.new_ad(_ad(ad_link=link), "RBP", NOW)


def test_a_link_of_exactly_1000_characters_is_kept() -> None:
    link = "https://" + "x" * 992
    assert ads.new_ad(_ad(ad_link=link), "RBP", NOW)["ad_link"] == link


def test_an_empty_landing_page_tag_or_date_is_stored_as_nothing() -> None:
    got = ads.new_ad(_ad(landing_page=" ", hook_type="", first_seen=""), "RBP", NOW)
    assert (got["landing_page"], got["hook_type"], got["first_seen"]) == (None, None, None)


@pytest.mark.parametrize("hook", ["price_and_value", "table_hosting", "mix_and_match"])
def test_the_playbooks_new_hook_types_are_accepted(hook: str) -> None:
    assert ads.new_ad(_ad(hook_type=hook), "RBP", NOW)["hook_type"] == hook


def test_a_tag_outside_the_word_list_is_refused() -> None:
    with pytest.raises(CompetitorAdError, match="offer"):
        ads.new_ad(_ad(offer="half_price"), "RBP", NOW)


def test_a_screenshot_must_be_one_saved_for_this_brand() -> None:
    assert ads.new_ad(_ad(screenshot_path=SHOT), "RBP", NOW)["screenshot_path"] == SHOT
    with pytest.raises(CompetitorAdError, match="screenshot"):
        ads.new_ad(_ad(screenshot_path=SHOT), "CPC", NOW)
    with pytest.raises(CompetitorAdError, match="screenshot"):
        ads.new_ad(_ad(screenshot_path="rbp/../secret.jpg"), "RBP", NOW)


@pytest.mark.parametrize("day", ["2026-12-11", "2026-12-10", "2024-02-29"])
def test_first_seen_may_be_today_or_one_day_ahead_for_time_zones(day: str) -> None:
    assert ads.new_ad(_ad(first_seen=day), "RBP", NOW)["first_seen"] == day


@pytest.mark.parametrize("day", ["2026-12-12", "2026-02-30", "2026-11-31", "10/12/2026"])
def test_a_future_or_impossible_first_seen_day_is_refused(day: str) -> None:
    with pytest.raises(CompetitorAdError, match="date|future"):
        ads.new_ad(_ad(first_seen=day), "RBP", NOW)


def test_a_note_over_1000_characters_is_refused() -> None:
    assert len(ads.new_ad(_ad(note="x" * 1000), "RBP", NOW)["note"]) == 1000
    with pytest.raises(CompetitorAdError, match="note"):
        ads.new_ad(_ad(note="x" * 1001), "RBP", NOW)


# ------------------------------------------------------------------------------------ saving
def test_logging_an_ad_stamps_the_store_who_and_when() -> None:
    db = FakeLog()
    ads.add("ridhi", _ad(), "asha", db, NOW)  # type: ignore[arg-type]
    row = db.inserted[0]
    assert (row["store_id"], row["workspace_id"], row["added_by"]) == ("s-rbp", "w1", "asha")
    assert row["added_at"] == "2026-12-10T09:00:00+00:00"


def test_the_same_link_twice_is_refused_with_the_link() -> None:
    with pytest.raises(CompetitorAdError, match="already in the log .*facebook"):
        ads.add("ridhi", _ad(), "asha", FakeLog("23505"), NOW)  # type: ignore[arg-type]


def test_a_competitor_taken_off_the_list_meanwhile_is_explained() -> None:
    with pytest.raises(CompetitorAdError, match="not on the list"):
        ads.add("ridhi", _ad(), "asha", FakeLog("23503"), NOW)  # type: ignore[arg-type]


def test_an_unknown_brand_is_refused() -> None:
    with pytest.raises(ValueError, match="Unknown brand"):
        ads.add("acme", _ad(), "asha", FakeLog(), NOW)  # type: ignore[arg-type]


def test_changing_a_malformed_id_reaches_no_table() -> None:
    with pytest.raises(SupabaseError) as bad:
        ads.change("ridhi", "1 or 1=1", {"note": "x"}, "asha", FakeLog(), NOW)  # type: ignore[arg-type]
    assert bad.value.state == "not_found"


# ------------------------------------------------------------------------------------ shares
def test_shares_compare_ours_and_theirs_and_leave_out_untagged_ads() -> None:
    theirs = [
        {"hook_type": "table_hosting"},
        {"hook_type": "table_hosting"},
        {"hook_type": "craft_story"},
        {},
    ]
    ours = [{"hook_type": "craft_story"}, {"hook_type": None}]
    got = ads.tag_shares(ours, theirs, "hook_type")
    assert got == [
        {"value": "craft_story", "theirs": 1, "theirs_share": 0.333, "ours": 1, "ours_share": 1.0},
        {
            "value": "table_hosting",
            "theirs": 2,
            "theirs_share": 0.667,
            "ours": 0,
            "ours_share": 0.0,
        },
    ]


def test_offer_has_no_ours_because_our_tags_hold_no_offer() -> None:
    got = ads.tag_shares([{"offer": "x"}], [{"offer": "percent_off"}], "offer")
    assert got == [
        {"value": "percent_off", "theirs": 1, "theirs_share": 1.0, "ours": None, "ours_share": None}
    ]


def test_with_nothing_logged_the_shares_are_zero_not_an_error() -> None:
    assert ads.tag_shares([{"hook_type": "gift_idea"}], [], "hook_type") == [
        {"value": "gift_idea", "theirs": 0, "theirs_share": 0.0, "ours": 1, "ours_share": 1.0},
    ]


def test_the_tab_answer_holds_one_page_and_the_counts() -> None:
    db = FakeLog()
    db.theirs = [{"hook_type": "table_hosting", "offer": "no_offer"}]
    db.ours = [{"hook_type": "craft_story", "category": "quilts"}]
    view = ads.ads_view("ridhi", 0, db)  # type: ignore[arg-type]
    assert (view["total"], view["page_size"], view["counts"]) == (1, 15, {"ours": 1, "theirs": 1})
    assert set(view["shares"]) == {"hook_type", "offer", "format", "category"}

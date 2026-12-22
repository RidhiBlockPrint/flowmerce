"""Creative > To make: starting, changing and showing cards (owner, 22 Dec 2026), against a table
kept in memory. Made-up ads and people; no network."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from flowmerce.modules.creative import agent, board, cards, config, products, service, versions
from flowmerce.modules.shipping.supabase import Page, SupabaseError

PEOPLE = [
    {"id": "p1", "name": "Asha", "active": True},
    {"id": "p2", "name": "Old", "active": False},
]
OWNERS = [{"id": "p1", "name": "Asha"}]
CONCEPT = {"id": "c1", "title": "Stripes for winter", "hook": "Guests?", "angle": "Hosting"}


class Table:
    """creative_card and its history as PostgREST answers them; `missing`: not created yet."""

    def __init__(self) -> None:
        self.rows: dict[str, list[dict[str, Any]]] = {"card": [], "card_history": []}
        self.missing = False
        self.history_fails = False
        self.history_unread = False
        self.clock = 0

    def _check(self) -> None:
        if self.missing:
            raise SupabaseError("schema_missing", "no such table")

    def _hits(self, table: str, params: list[tuple[str, str]]) -> list[dict[str, Any]]:
        wanted = [(k, v[3:]) for k, v in params if v.startswith("eq.")]
        return [r for r in self.rows[table] if all(str(r.get(k)) == v for k, v in wanted)]

    def select(self, table: str, params: Any, *, limit: int = 1000, **_: Any) -> Page:
        self._check()
        if table == "card_history" and self.history_unread:
            raise SupabaseError("connection_failed", "gone")
        found = self._hits(table, params)
        return Page(rows=[dict(r) for r in reversed(found)][:limit], total=None)

    def insert_returning(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        self._check()
        same = ("store", "source", "source_id")
        if any(all(r[k] == row[k] for k in same) for r in self.rows[table]):
            raise SupabaseError("conflict", "already there")
        n = len(self.rows[table]) + 1
        at = datetime.now(UTC).isoformat()
        new = {
            "id": f"00000000-0000-4000-8000-{n:012d}",
            "owner_id": None,
            "owner_name": None,
            "due_date": None,
            "note": None,
            "live_ad_id": None,
            "created_at": at,
            "updated_at": at,
            **row,
        }
        self.rows[table].append(new)
        return dict(new)

    def insert(self, table: str, row: dict[str, Any]) -> None:
        self._check()
        if self.history_fails:
            raise SupabaseError("connection_failed", "gone")
        self.rows[table].append({**row, "at": len(self.rows[table])})

    def update_returning(
        self, table: str, filters: list[tuple[str, str]], values: dict[str, Any]
    ) -> list[dict[str, Any]]:
        self._check()
        hit = self._hits(table, filters)
        for r in hit:
            r.update(values)
        return [dict(r) for r in hit]


@pytest.fixture
def table(monkeypatch: pytest.MonkeyPatch) -> Iterator[Table]:
    monkeypatch.setenv("CREATIVE_DEMO", "false")
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("ADS_CLAIMS_GUARD", "on")
    t = Table()
    monkeypatch.setattr(products, "client", lambda: t)
    monkeypatch.setattr(service, "concept_row", lambda _b, i: {**CONCEPT, "id": i})
    monkeypatch.setattr(service, "concepts", lambda _b: {"concepts": [CONCEPT]})
    monkeypatch.setattr(agent, "state", lambda _b: {"items": []})
    monkeypatch.setattr(cards.tracking, "_saved", lambda _b: {"links": {}, "dropped": {}})
    monkeypatch.setattr(
        cards.tagging, "store_ads", lambda _b, since=None, ad_ids=None: ads(since, ad_ids)
    )
    monkeypatch.setattr(versions, "_confirmed_claims", lambda _b: frozenset())
    monkeypatch.setattr(versions, "_live_offer_quietly", lambda _b: None)
    monkeypatch.setattr(versions, "_today", lambda _b: date(2026, 12, 22))
    return t


META = {
    "11": {"name": "CR396 | Tablecloth", "thumbnail_url": "https://x/11.jpg"},
    "99": {"name": "New ad", "thumbnail_url": "https://x/99.jpg"},
}


def ads(since: date | None, ad_ids: list[str] | None) -> dict[str, dict[str, Any]]:
    return {i: a for i, a in META.items() if ad_ids is None or i in ad_ids}


def started(body: dict[str, Any] | None = None) -> str:
    return str(cards.start("ridhi", body or {"source": "concept", "id": "c1"}, "ravi")["id"])


def change(card_id: str, **asked: Any) -> dict[str, Any]:
    seen = cards.one("ridhi", card_id)["updatedAt"]
    return cards.change("ridhi", card_id, {"seen": seen, **asked}, OWNERS, "ravi")


def ready(card_id: str) -> None:
    change(card_id, owner="p1")
    change(card_id, due="2026-12-28")
    change(card_id, approve=True)


def ready_and_making(card_id: str) -> None:
    ready(card_id)
    change(card_id, move="making")


# ------------------------------------------------------------------------------------- starting
def test_starting_twice_opens_the_same_card(table: Table) -> None:
    assert started() == started()
    assert len(table.rows["card"]) == 1
    assert [h["what"] for h in table.rows["card_history"]] == ["Started"]


def test_a_dropped_idea_comes_back_with_its_work(table: Table) -> None:
    first = started()
    change(first, note="Use the red one")
    change(first, move="dropped")
    assert started() == first
    page = cards.one("ridhi", first)
    assert (page["stage"], page["note"]) == ("brief", "Use the red one")


def test_a_started_idea_leaves_the_idea_column(table: Table) -> None:
    assert [i["id"] for i in cards.page("ridhi")["ideas"]] == ["c1"]
    started()
    page = cards.page("ridhi")
    assert page["ideas"] == [] and [c["stage"] for c in page["cards"]] == ["brief"]


def test_each_store_has_its_own_board(table: Table) -> None:
    card_id = started()
    assert cards.page("cpc")["cards"] == []
    with pytest.raises(products.NotFoundError):
        cards.one("cpc", card_id)


@pytest.mark.parametrize("bad", ["", "x", "eq.1", "00000000-0000-4000-8000-00000000000g"])
def test_an_unknown_card_is_refused(table: Table, bad: str) -> None:
    with pytest.raises(products.NotFoundError):
        cards.one("ridhi", bad)


def test_an_approved_weekly_idea_becomes_a_card_once(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = {"items": [{"id": "w1", "status": "approved", "conceptId": "c1"}]}
    asked: list[Any] = []
    monkeypatch.setattr(agent, "decide", lambda *a: asked.append(a) or plan)
    first = started({"source": "plan", "id": "w1"})
    assert asked == [("ridhi", "w1", "approve", "", "ravi")]
    assert started({"source": "concept", "id": "c1"}) == first


def test_weekly_work_that_is_not_a_new_ad_is_refused_before_it_is_approved(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent, "decide", lambda *_a: pytest.fail("approved"))
    monkeypatch.setattr(agent, "state", lambda _b: {"items": [{"id": "w2", "status": "open"}]})
    with pytest.raises(board.BoardError, match="not a new ad"):
        started({"source": "plan", "id": "w2"})


def test_a_weekly_idea_is_not_approved_while_cards_cannot_be_kept(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent, "decide", lambda *_a: pytest.fail("approved with no card"))
    table.missing = True
    with pytest.raises(versions.NotReadyError, match=r"creative_cards\.sql"):
        started({"source": "plan", "id": "w1"})


def test_the_packs_idea_keeps_its_shots(table: Table) -> None:
    concept = {
        "title": "Table for ten",
        "hook": "Guests?",
        "formats": {"reel": {"shots": [{"visual": "Hands lay the cloth"}]}},
        "test": {"success_metric": "ROAS"},
    }
    body = {"source": "pack", "concept": concept}
    page = cards.one("ridhi", started(body))
    assert page["brief"]["production"]["formats"] == concept["formats"]
    assert (page["kind"], page["words"], page["wordsStatus"]) == ("video", "Guests?", "draft")
    assert started(body) == page["id"], "the same idea is the same card"
    with pytest.raises(board.BoardError, match="too long"):
        started({"source": "pack", "concept": {**concept, "formats": {"x": "y" * 60_001}}})


def test_the_packs_title_names_no_result_and_only_text_is_kept(table: Table) -> None:
    concept = {"title": "Repeat the 6.2 ROAS winner", "hook": "Guests?", "offer": {"x": 1}}
    page = cards.one("ridhi", started({"source": "pack", "concept": concept}))
    assert (page["title"], page["brief"]["offer"]) == ("Guests?", None)
    page = cards.one("ridhi", started({"source": "pack", "concept": concept | {"hook": {"x": 1}}}))
    assert (page["title"], page["words"], page["wordsStatus"]) == ("New ad", None, "none")


BLOCK = {
    "creative": "CR396",
    "ad_id": "11",
    "name": "CR396 | Tablecloth",
    "priority": 1,
    "weak": [],
    "won": True,
    "leave": None,
    "product_handle": "floral",
    "live_offer": None,
    "results": {"last_30": {"roas": 987.65}},
}


def version(**more: Any) -> dict[str, Any]:
    return {
        "item_id": "video:CR396-C",
        "version_id": "CR396-C",
        "type": "hook_text",
        "label": "Hook",
        "cells": {},
        "needs": "Edit",
        "sizes": "9:16",
        "file_name": "x.mp4",
        "in_meta": False,
        "words_by": "claude",
        "words": "Guests on Sunday?",
        "words_status": "approved",
        "words_from": "claude",
        "approved_by": "asha",
        "approved_at": "2026-12-20T10:00:00+00:00",
        **more,
    }


def start_version(monkeypatch: pytest.MonkeyPatch, **more: Any) -> str:
    monkeypatch.setattr(versions, "one_version", lambda *_a: (BLOCK, version(**more)))
    photo = {"title": "Floral", "image_url": "https://x/p.jpg", "url": "https://shop/p"}
    other = {"title": "Stripe", "image_url": "https://x/s.jpg", "url": "https://shop/s"}
    monkeypatch.setattr(products, "by_handle", lambda _b: {"floral": photo, "stripe": other})
    return started({"source": "version", "id": "video:CR396-C", "adId": "11"})


def test_a_version_brings_its_approved_words_and_the_product_photo(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = cards.one("ridhi", start_version(monkeypatch))
    assert (page["words"], page["wordsStatus"]) == ("Guests on Sunday?", "approved")
    assert [p["title"] for p in page["brief"]["photos"]] == ["Floral"]
    assert page["picture"] == "https://x/11.jpg", "the original ad's, read again as Meta's expire"
    ready_and_making(page["id"])
    live = change(page["id"], liveAd="99")
    assert (live["picture"], live["adPicture"]) == ("https://x/99.jpg", "https://x/11.jpg")


def test_a_print_swap_shows_the_other_print_first(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    swap = {
        "type": "print_swap",
        "words_by": "rule",
        "words": "Print to use: Stripe",
        "approved_by": None,
        "approved_at": None,
    }
    page = cards.one("ridhi", start_version(monkeypatch, **swap))
    assert [p["title"] for p in page["brief"]["photos"]] == ["Stripe", "Floral"]
    assert page["approvedBy"] == "Flowmerce", "fixed words wait for nobody"


def test_a_version_already_in_meta_is_not_started(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(board.BoardError, match="already in Meta"):
        start_version(monkeypatch, in_meta=True)


# ------------------------------------------------------------------------------------- changing
def test_from_brief_to_live(table: Table) -> None:
    card_id = started()
    with pytest.raises(board.BoardError, match="an owner, a due date and approved words"):
        change(card_id, move="making")
    ready(card_id)
    assert change(card_id, move="making")["stage"] == "making"
    assert change(card_id, move="review")["stage"] == "review"
    live = change(card_id, liveAd="99")
    assert (live["stage"], live["liveAdName"], live["moves"]) == ("live", "New ad", [])
    with pytest.raises(board.BoardError, match="is live"):
        change(card_id, move="making")
    assert change(card_id, liveAd=None)["stage"] == "review", "a wrong link comes off again"
    assert table.rows["card_history"][-2]["what"] == "Live: ad 99 linked"


def test_a_new_ad_found_by_its_code_makes_the_card_live(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    card_id = start_version(monkeypatch)
    assert cards.page("ridhi")["cards"][0]["stage"] == "brief"
    monkeypatch.setitem(META, "77", {"name": "CR396-C | Tablecloth", "thumbnail_url": None})
    [found] = cards.page("ridhi")["cards"]
    assert (found["id"], found["stage"], found["liveAdId"]) == (card_id, "live", "77")


def test_a_winner_gets_its_next_version_once_the_last_one_is_live(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    def suggested() -> list[str]:
        return [i["id"] for i in cards.suggestions("ridhi")["ideas"]]

    card_id = start_version(monkeypatch)
    rows = [version(in_meta=True), version(item_id="video:CR396-D", version_id="CR396-D")]
    monkeypatch.setattr(versions, "winners_to_version", lambda _b: [{**BLOCK, "rows": rows}])
    monkeypatch.setattr(versions, "_saved_quietly", lambda *_a: ({}, None))
    ready_and_making(card_id)
    assert suggested() == [], "one at a time"
    change(card_id, liveAd="99")
    assert suggested() == ["video:CR396-D"], "linked by a person"
    change(card_id, liveAd="")
    assert suggested() == []
    monkeypatch.setitem(META, "55", {"name": "CR396-C | Hook"})
    assert suggested() == ["video:CR396-D"], "found by its code"


@pytest.mark.parametrize(("ad", "said"), [("12345", "not in this brand"), ("abc", "numbers only")])
def test_only_an_ad_of_the_store_can_be_linked(table: Table, ad: str, said: str) -> None:
    card_id = started()
    ready(card_id)
    change(card_id, move="making")
    with pytest.raises(board.BoardError, match=said):
        change(card_id, liveAd=ad)


def test_an_ad_is_linked_only_to_work_that_was_started(table: Table) -> None:
    with pytest.raises(board.BoardError, match="Making before linking"):
        change(started(), liveAd="99")


def test_two_people_cannot_overwrite_each_other(table: Table) -> None:
    card_id = started()
    seen = cards.one("ridhi", card_id)["updatedAt"]
    cards.change("ridhi", card_id, {"seen": seen, "note": "Asha's"}, OWNERS, "asha")
    with pytest.raises(board.BoardError, match="somebody else"):
        cards.change("ridhi", card_id, {"seen": seen, "note": "Ravi's"}, OWNERS, "ravi")
    assert cards.one("ridhi", card_id)["note"] == "Asha's"


def test_the_save_itself_checks_for_somebody_elses_change(table: Table) -> None:
    card_id = started()
    read = dict(table.rows["card"][0])
    change(card_id, note="first")
    with pytest.raises(board.BoardError, match="somebody else"):
        cards._store("ridhi", read, {"note": "second"}, "Note changed", "ravi")


def test_one_change_at_a_time(table: Table) -> None:
    card_id = started()
    for asked in ({}, {"note": "a", "due": "2026-12-28"}):
        with pytest.raises(board.BoardError, match="one change"):
            change(card_id, **asked)


def test_changed_words_wait_for_approval_again(table: Table) -> None:
    card_id = started()
    ready(card_id)
    page = change(card_id, words="Family on Sunday?")
    assert (page["wordsStatus"], page["approvedBy"]) == ("draft", None)
    assert change(card_id, words=" ")["wordsStatus"] == "none"
    with pytest.raises(board.BoardError, match="no words to approve"):
        change(card_id, approve=True)


def test_words_with_an_unconfirmed_claim_are_not_approved(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    card_id = started()
    page = change(card_id, words="Rated 5 stars by 10,000 customers. Free shipping.")
    assert page["problems"]
    with pytest.raises(board.BoardError, match="cannot be approved yet"):
        change(card_id, approve=True)
    monkeypatch.setenv("ADS_CLAIMS_GUARD", "off")
    assert change(card_id, approve=True)["wordsStatus"] == "approved"


@pytest.mark.parametrize("asked", [{"owner": None}, {"due": None}])
def test_work_being_made_keeps_its_owner_and_date(table: Table, asked: dict[str, Any]) -> None:
    card_id = started()
    ready(card_id)
    change(card_id, move="making")
    with pytest.raises(board.BoardError, match="choose another"):
        change(card_id, **asked)


@pytest.mark.parametrize("asked", [{"owner": "p2"}, {"due": "28/12/2026"}, {"note": "x" * 2001}])
def test_a_wrong_value_is_not_saved(table: Table, asked: dict[str, Any]) -> None:
    card_id = started()
    before = dict(table.rows["card"][0])
    with pytest.raises(board.BoardError):
        change(card_id, **asked)
    assert table.rows["card"][0] == before


def test_video_or_static_is_chosen_before_the_work_starts(table: Table) -> None:
    card_id = started()
    assert change(card_id, kind="static")["kind"] == "static"
    ready(card_id)
    change(card_id, move="making")
    with pytest.raises(board.BoardError, match="before the work starts"):
        change(card_id, kind="video")


# ------------------------------------------------------------------------------------- the page
def test_before_the_sql_has_run_the_ideas_show_and_the_page_says_why(table: Table) -> None:
    table.missing = True
    page = cards.page("ridhi")
    assert page["ready"] is False and "creative_cards.sql" in page["note"]
    assert [i["id"] for i in page["ideas"]] == ["c1"]
    with pytest.raises(versions.NotReadyError, match=r"creative_cards\.sql"):
        started()


def test_a_lost_history_line_does_not_undo_the_change(table: Table) -> None:
    card_id = started()
    table.history_fails = True
    assert change(card_id, note="kept")["note"] == "kept"


def test_a_history_that_cannot_be_read_hides_no_brief_and_no_save(table: Table) -> None:
    card_id = started()
    table.history_unread = True
    page = change(card_id, note="kept")
    assert (page["note"], page["history"]) == ("kept", [])


def test_a_save_is_not_begun_when_its_answer_could_not_be_given(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    card_id = started()
    seen = cards.one("ridhi", card_id)["updatedAt"]

    def gone(_b: str) -> frozenset[str]:
        raise SupabaseError("connection_failed", "gone")

    monkeypatch.setattr(versions, "_confirmed_claims", gone)
    with pytest.raises(SupabaseError):
        cards.change("ridhi", card_id, {"seen": seen, "note": "x"}, OWNERS, "ravi")
    assert table.rows["card"][0]["note"] is None


@pytest.mark.parametrize(("days", "shown"), [(60, True), (61, False)])
def test_dropped_work_leaves_the_board_after_sixty_days(
    table: Table, days: int, shown: bool
) -> None:
    card_id = started()
    change(card_id, move="dropped")
    when = datetime.now(UTC) - timedelta(days=days) + timedelta(minutes=1)
    table.rows["card"][0]["updated_at"] = when.isoformat()
    assert bool(cards.page("ridhi")["cards"]) is shown


def test_nothing_on_the_board_names_money(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    card_id = start_version(monkeypatch)
    words = json.dumps([cards.page("ridhi"), cards.one("ridhi", card_id)]).lower()
    # 987.65 is the ad's ROAS above: a figure no save time ("10:15:04.4") can look like.
    for name in ("roas", "spend", "purchases", "revenue", "987.65"):
        assert name not in words


def test_work_goes_to_active_people_or_to_the_one_at_this_computer() -> None:
    signed_in = {"access": {"auth_id": "p9"}, "name": "Ravi"}
    assert cards.owners(PEOPLE, signed_in) == OWNERS
    assert cards.owners([], signed_in) == [], "a team list that did not answer is not made up"
    assert cards.owners([], {"name": "Ravi"}) == [{"id": "local", "name": "Ravi"}]


@pytest.mark.parametrize(("value", "on"), [("", False), ("off", False), (" ON ", True)])
def test_the_switch_is_off_until_it_says_on(
    monkeypatch: pytest.MonkeyPatch, value: str, on: bool
) -> None:
    monkeypatch.setenv("CREATIVE_TO_MAKE", value)
    assert config.to_make_on() is on

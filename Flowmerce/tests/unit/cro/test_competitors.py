"""CRO > Competitors, the list (cro/competitors.py): websites as Google knows them, required fields,
strict ticks, a brand named twice, and which brands a store is compared with. No network."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from flowmerce.modules.cro import competitors
from flowmerce.modules.cro.competitors import CompetitorError
from flowmerce.modules.shipping.supabase import Page, SupabaseError

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
ID = "0b8f6a52-3c1e-4c3a-9b1d-2f9a8e7d6c5b"


class FakeList:
    """The competitor table and the owner's store row, in memory."""

    def __init__(self, conflict: bool = False) -> None:
        self.conflict = conflict
        self.inserted: list[dict[str, Any]] = []
        self.updated: list[tuple[list[tuple[str, str]], dict[str, Any]]] = []

    def select(self, table: str, params: Any = None, **_: Any) -> Page:
        assert table == "store"
        return Page([{"id": "s1", "workspace_id": "w1", "code": "RBP"}], None)

    def insert_returning(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        if self.conflict:
            raise SupabaseError("conflict", "duplicate key", 409, "23505")
        self.inserted.append(row)
        return {"id": ID, **row}

    def update_returning(
        self, table: str, filters: list[tuple[str, str]], values: dict[str, Any]
    ) -> list[dict[str, Any]]:
        self.updated.append((filters, values))
        return [] if filters[0][1] != f"eq.{ID}" else [{"id": ID, **values}]


# ------------------------------------------------------------------------------------ websites
@pytest.mark.parametrize(
    ("typed", "origin"),
    [
        ("www.Example.com/shop?x=1", "https://www.example.com"),
        ("https://shop.example.co.uk/", "https://shop.example.co.uk"),
        ("http://example.com", "https://example.com"),
        ("  example.com  ", "https://example.com"),
    ],
)
def test_a_website_becomes_the_address_google_reports_on(typed: str, origin: str) -> None:
    assert competitors.origin_of(typed) == origin


def test_an_empty_website_is_none_not_an_error() -> None:
    assert competitors.origin_of("   ") is None


@pytest.mark.parametrize("typed", ["not a site", "localhost", "ftp://example.com", "example"])
def test_something_that_is_not_a_website_is_refused_naming_the_brand(typed: str) -> None:
    with pytest.raises(CompetitorError, match="Indigo Table"):
        competitors.origin_of(typed, "Indigo Table")


# ------------------------------------------------------------------------------------ fields
def test_a_new_brand_needs_a_name_and_a_group() -> None:
    with pytest.raises(CompetitorError, match="name"):
        competitors.new_competitor({"playbook_group": "block_print"})
    with pytest.raises(CompetitorError, match="group Indigo"):
        competitors.new_competitor({"name": "Indigo"})


def test_only_the_given_fields_change_and_spaces_are_tidied() -> None:
    got = competitors.changes({"name": "  Indigo   Table ", "compare_speed": True})
    assert got == {"name": "Indigo Table", "compare_speed": True}


def test_a_group_kind_or_brand_outside_the_lists_is_refused() -> None:
    for field, value in (("playbook_group", "shoes"), ("kind", "rival"), ("competes_with", "x")):
        with pytest.raises(CompetitorError, match="choose"):
            competitors.changes({"name": "Indigo", field: value})


@pytest.mark.parametrize("value", ["false", "true", 0, 1, None])
def test_a_tick_must_be_true_or_false_so_text_never_flips_it(value: object) -> None:
    # bool("false") is True: the word must not tick "compare speed".
    with pytest.raises(CompetitorError, match="true or false"):
        competitors.changes({"compare_speed": value})


def test_a_name_of_100_characters_is_kept_and_101_refused() -> None:
    assert competitors.changes({"name": "x" * 100})["name"] == "x" * 100
    with pytest.raises(CompetitorError):
        competitors.changes({"name": "x" * 101})


# ------------------------------------------------------------------------------------ saving
def test_adding_a_brand_stamps_the_workspace_who_and_when_in_utc() -> None:
    db = FakeList()
    competitors.add({"name": "Indigo", "playbook_group": "block_print"}, "asha", db, NOW)  # type: ignore[arg-type]
    assert db.inserted[0]["workspace_id"] == "w1"
    assert db.inserted[0]["updated_by"] == "asha"
    assert db.inserted[0]["updated_at"] == "2026-12-10T09:00:00+00:00"


def test_a_brand_already_on_the_list_is_refused_by_name() -> None:
    db = FakeList(conflict=True)
    with pytest.raises(CompetitorError, match="Indigo is already on the list"):
        competitors.add({"name": "Indigo", "playbook_group": "block_print"}, "asha", db, NOW)  # type: ignore[arg-type]


def test_changing_an_unknown_or_malformed_id_is_not_found() -> None:
    db = FakeList()
    with pytest.raises(SupabaseError) as bad:
        competitors.change("1; drop", {"name": "x"}, "asha", db, NOW)  # type: ignore[arg-type]
    assert bad.value.state == "not_found" and db.updated == []
    with pytest.raises(SupabaseError):
        competitors.change(ID.replace("0", "1"), {"name": "x"}, "asha", db, NOW)  # type: ignore[arg-type]


def test_a_change_with_nothing_in_it_is_refused() -> None:
    with pytest.raises(CompetitorError, match="Nothing to change"):
        competitors.change(ID, {}, "asha", FakeList(), NOW)  # type: ignore[arg-type]


# ------------------------------------------------------------------------------------ choosing
ROWS = [
    {"name": "A", "competes_with": "ridhi", "active": True, "compare_speed": True},
    {"name": "B", "competes_with": "cpc", "active": True, "compare_speed": True},
    {"name": "C", "competes_with": "both", "active": True, "compare_speed": False},
    {"name": "D", "competes_with": "both", "active": False, "compare_speed": True},
]


def test_a_store_sees_its_own_competitors_and_those_of_both() -> None:
    assert [r["name"] for r in competitors.for_brand(ROWS, "ridhi")] == ["A", "C", "D"]
    assert [r["name"] for r in competitors.for_brand(ROWS, "cpc")] == ["B", "C", "D"]
    assert len(competitors.for_brand(ROWS, "all")) == 4


def test_only_active_ticked_brands_are_compared_on_speed() -> None:
    assert [r["name"] for r in competitors.compared_on_speed(ROWS)] == ["A", "B"]

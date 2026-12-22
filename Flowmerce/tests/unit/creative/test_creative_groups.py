"""Copies of a creative share their tags, and the creatives to check first (creative_groups.py and
the saving in tagging.py, behind CREATIVE_TAG_DETAILS). No network: small fakes, made-up ads."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.creative import (
    creative_groups,
    patterns,
    products,
    prompts,
    service,
    tagging,
    taxonomy,
)
from flowmerce.modules.shipping.supabase import SupabaseError

RULE = {"min_spend": 100.0, "min_impressions": 1000.0, "target_roas": 2.0, "breakeven_roas": 1.0}
SETTLED = {
    "hook_type": "craft_story",
    "visual_style": "lifestyle_room",
    "print": "floral",
    "color": "red",
    "category": "quilts",
    "offer": "no_offer",
    "audience": "host",
}


def claude(**tags: Any) -> dict[str, Any]:
    return {"source": "ai", "confirmed": False, **tags}


def person(**tags: Any) -> dict[str, Any]:
    return {"source": "manual", "confirmed": True, **tags}


def ad_day(ad_id: str, name: str = "CR1 | Quilt", **more: Any) -> dict[str, Any]:
    return {
        "ad_id": ad_id, "ad_name": name, "ad_format": "image", "headline": "Slow made",
        "day": "2026-12-01", "spend": 200, "impressions": 5000, "clicks": 50, "purchases": 12,
        "purchase_value": 600, "created_at": "2026-10-05T10:00:00Z", **more,
    }


# ---------------------------------------------------------------------------- which ads are copies
def creative(name: str, ad_format: str = "image", headline: str | None = "Slow made") -> str:
    return creative_groups.creative_of(name, ad_format, headline)


def test_the_same_ad_run_again_is_a_copy() -> None:
    assert creative("CR73 | Ruffle Tablecloth | 24-Sep-26") == creative(
        "CR73 | Ruffle Tablecloth | 15004 | 25-Nov-26", headline=" slow  MADE "
    )


def test_a_version_run_again_is_a_copy_of_that_version() -> None:
    assert creative("CR396-C | Quilt | 22-Oct-26") == creative("CR396-C | Quilt | 01-Dec-26")


@pytest.mark.parametrize(
    "other",
    [
        ("CR492 | XMAS | Quilts",),
        ("CR491 | XMAS | RS Tablecloth",),  # the code is reused for another product
        ("CR491 | XMAS | Quilts", "video"),
        ("CR491 | XMAS | Quilts", "image", "Up to 70% off"),
        ("CR491 | XMAS | Quilts", "image", None),
        ("CR491-A | XMAS | Quilts",),  # a version changes something: it is a creative of its own
    ],
)
def test_an_ad_that_differs_is_not_a_copy(other: tuple[Any, ...]) -> None:
    assert creative("CR491 | XMAS | Quilts") != creative(*other)


def test_ads_without_a_code_are_copies_only_by_their_whole_name() -> None:
    assert creative("Bestseller Cloth Table") == creative("Bestseller Cloth Table")
    assert creative("Bestseller Cloth Table") != creative("Bestseller Cloth Runner")


# ------------------------------------------------------------------------------- shared tags
def share(**tags: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return creative_groups.share_tags({"a": "CR1", "b": "CR1", "c": "CR2"}, tags)


def test_a_real_answer_replaces_other_on_the_copies() -> None:
    out = share(a=claude(hook_type="other"), b=claude(hook_type="question"))
    assert out["a"]["hook_type"] == out["b"]["hook_type"] == "question"
    assert "c" not in out


def test_a_copy_without_tags_takes_them_and_their_source() -> None:
    out = share(a=claude(hook_type="question", hook_text="Guests?"))
    assert out["b"]["hook_type"] == "question" and out["b"]["hook_text"] == "Guests?"
    assert out["b"]["source"] == "ai" and out["b"]["confirmed"] is False


def test_what_a_person_chose_wins_over_claude_even_other() -> None:
    out = share(a=person(print="other"), b=claude(print="floral"))
    assert out["b"]["print"] == "other" and out["b"]["confirmed"] is True


def test_confirming_claudes_other_does_not_hide_a_real_answer() -> None:
    out = share(a={**claude(print="other"), "confirmed": True}, b=claude(print="floral"))
    assert out["a"]["print"] == "floral"


def test_copies_that_disagree_keep_their_own_tag() -> None:
    out = share(a=claude(print="floral"), b=claude(print="paisley"))
    assert (out["a"]["print"], out["b"]["print"]) == ("floral", "paisley")


def test_a_person_who_settled_a_range_is_not_overruled_by_claudes_product() -> None:
    out = share(a=person(**SETTLED, product_handle=None), b=claude(product_handle="oak"))
    assert out["b"]["product_handle"] is None
    # A person who only set one tag said nothing about the product.
    out = share(a=person(print="floral", product_handle=None), b=claude(product_handle="oak"))
    assert out["a"]["product_handle"] == "oak"


def test_sharing_changes_no_stored_row() -> None:
    row = claude(hook_type="other")
    share(a=row, b=claude(hook_type="question"))
    assert row == claude(hook_type="other")


# ------------------------------------------------------------------ product type and season
@pytest.mark.parametrize(
    ("ad", "expected"),
    [
        ({"name": "CR1 | Reel", "linkUrl": "https://x.com/collections/round-tablecloths?page=1"},
         "Round tablecloth"),
        ({"name": "CR1 | Quilt Video", "linkUrl": None}, "Quilt"),
        ({"name": "CR1", "productTitle": "Indigo Table Runner"}, "Table runner"),
        ({"name": "CR446 | BFS | Home Page", "linkUrl": "https://x.com/"}, None),
        ({"name": "CR1", "linkUrl": "https://x.com/pages/sale?ref=quilt"}, None),
    ],
)
def test_product_type_uses_the_words_of_ads(ad: dict[str, Any], expected: str | None) -> None:
    assert creative_groups.product_type(ad) == expected


def details(rows: list[dict[str, Any]], tags: dict[str, Any]) -> list[dict[str, Any]]:
    ads = patterns.ad_performance(rows, tags, {}, patterns.DEFAULT_SEASONS, RULE)
    return creative_groups.add_details(ads, rows, tags, patterns.DEFAULT_SEASONS)


def test_the_season_is_when_the_ad_was_made_not_the_dates_viewed() -> None:
    [ad] = details([ad_day("a")], {})
    assert ad["tags"]["season"] == "fall"
    [ad] = details([ad_day("a", created_at=None)], {})
    assert ad["tags"]["season"] == "holiday"  # not known: the first day shown, as before


# --------------------------------------------------------------------------- what wins
def test_other_and_untagged_come_last_without_a_verdict() -> None:
    rows = [ad_day("a", spend=900, purchase_value=9000), ad_day("b"), ad_day("c", spend=500)]
    tags = {"a": claude(print="other"), "b": claude(print="floral")}
    prints = creative_groups.what_wins(details(rows, tags), RULE)["print"]
    assert [(g["value"], g["verdict"]) for g in prints] == [
        ("floral", "winner"), ("other", "unclear"), ("untagged", "unclear"),
    ]


# ---------------------------------------------------------------------------------- fix first
def to_fix(rows: list[dict[str, Any]], tags: dict[str, Any]) -> dict[str, Any]:
    creatives = creative_groups.creative_by_ad(rows)
    shared = creative_groups.share_tags(creatives, tags)
    return creative_groups.fix_first(details(rows, shared), creatives, tags, shared)


def test_copies_are_one_line_with_their_figures_added_up() -> None:
    rows = [ad_day("a"), ad_day("b", spend=300, purchase_value=900), ad_day("c", "CR2 | Quilt")]
    out = to_fix(rows, {"a": claude(print="other", color="red")})
    first = out["creatives"][0]
    assert (out["top"], out["done"], len(out["creatives"])) == (2, 0, 2)
    assert first["adId"] == "b" and len(first["names"]) == first["copies"] == 2
    assert (first["spend"], first["purchases"], first["roas"]) == (500, 24, 3.0)
    assert first["tags"]["color"] == "red" and first["tags"]["print"] is None


def test_a_settled_creative_leaves_the_list_and_counts_as_done() -> None:
    out = to_fix([ad_day("a"), ad_day("b")], {"a": person(**SETTLED)})
    assert out == {"top": 1, "done": 1, "creatives": []}
    # One tag still missing, or only Claude's word for it: still to do.
    assert to_fix([ad_day("a")], {"a": person(**{**SETTLED, "audience": None})})["done"] == 0
    assert to_fix([ad_day("a")], {"a": claude(**SETTLED)})["done"] == 0


def test_an_other_of_claudes_that_was_only_confirmed_is_still_to_do() -> None:
    confirmed = {**claude(**SETTLED), "confirmed": True}
    assert to_fix([ad_day("a")], {"a": confirmed})["done"] == 1
    assert to_fix([ad_day("a")], {"a": {**confirmed, "print": "other"}})["done"] == 0
    assert to_fix([ad_day("a")], {"a": person(**{**SETTLED, "print": "other"})})["done"] == 1


def test_copies_that_disagree_are_named_and_not_guessed() -> None:
    [one] = to_fix(
        [ad_day("a"), ad_day("b")],
        {"a": person(**SETTLED), "b": person(**{**SETTLED, "print": "paisley"})},
    )["creatives"]
    assert one["disagree"] == {"print": ["floral", "paisley"]} and one["tags"]["print"] is None


def test_below_the_top_only_creatives_that_disagree_are_listed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(creative_groups, "TOP_CREATIVES", 1)
    rows = [ad_day("a", spend=900), ad_day("b", "CR2"), ad_day("c", "CR3"), ad_day("d", "CR3")]
    out = to_fix(rows, {"c": claude(print="floral"), "d": claude(print="paisley")})
    assert out["top"] == 1 and [c["adId"] for c in out["creatives"]] == ["a", "c"]


def test_no_ads_and_no_spend_give_an_empty_list() -> None:
    assert to_fix([], {}) == {"top": 0, "done": 0, "creatives": []}
    assert to_fix([ad_day("a", spend=0)], {})["creatives"] == []


# ------------------------------------------------------------------------------ the switch
@pytest.fixture
def on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CREATIVE_TAG_DETAILS", "on")


def period(
    monkeypatch: pytest.MonkeyPatch, tags: dict[str, Any] | None = None
) -> dict[str, Any]:
    """The page for dates in which "a" and "b" ran; "old" is a copy that did not."""
    monkeypatch.setenv("CREATIVE_DEMO", "false")  # live rows, whatever this computer's keys are
    monkeypatch.setenv("DEMO_MODE", "false")
    rows = [ad_day("a"), ad_day("b")]
    store = {i: {**ad, "name": "CR1 | Quilt"} for i, ad in STORE_ADS.items() if i != "c"}
    monkeypatch.setattr(tagging, "store_ads", lambda _: {**store, "old": store["a"]})
    monkeypatch.setattr(service, "_rows", lambda *_: (rows, "live", "USD"))
    monkeypatch.setattr(
        service, "rules", lambda _: {"rule": RULE, "seasons": patterns.DEFAULT_SEASONS}
    )
    kept = tags or {"a": claude(hook_type="question")}
    monkeypatch.setattr(tagging, "tags_by_ad", lambda _: kept)
    monkeypatch.setattr(products, "by_handle", lambda _: {})
    monkeypatch.setattr(service, "_collections_or_empty", lambda _: {})
    return service.creative_patterns("ridhi")


def test_switched_off_the_answer_is_as_before(monkeypatch: pytest.MonkeyPatch) -> None:
    out = period(monkeypatch)
    assert "fixFirst" not in out and set(out["dimensions"]) == set(patterns.DIMENSIONS)
    assert [a["tags"]["hook_type"] for a in out["ads"]] == ["question", None]
    assert not {"product_type", "offer", "audience"} & set(out["ads"][0]["tags"])


def test_switched_on_the_answer_has_the_list_and_the_new_groups(
    monkeypatch: pytest.MonkeyPatch, on: None
) -> None:
    out = period(monkeypatch)
    assert out["fixFirst"]["top"] == 1 and out["untagged"] == 0
    assert set(out["dimensions"]) == {*patterns.DIMENSIONS, *patterns.DETAIL_DIMENSIONS}
    assert [a["tags"]["hook_type"] for a in out["ads"]] == ["question", "question"]
    brief = prompts._ad_brief(out["ads"][0])
    assert brief["tags"]["product_type"] == "Quilt"


def test_a_persons_choice_counts_when_that_copy_did_not_run_in_these_dates(
    monkeypatch: pytest.MonkeyPatch, on: None
) -> None:
    out = period(monkeypatch, {"a": claude(print="paisley"), "old": person(**SETTLED)})
    assert [a["tags"]["print"] for a in out["ads"]] == ["floral", "floral"]
    assert (out["fixFirst"]["done"], out["fixFirst"]["creatives"]) == (1, [])


def test_one_save_says_how_many_copies_it_covers(
    monkeypatch: pytest.MonkeyPatch, on: None
) -> None:
    [one] = period(monkeypatch)["fixFirst"]["creatives"]
    assert (len(one["names"]), one["copies"]) == (2, 3)


def test_the_edit_box_gets_the_tagged_product_not_the_one_of_the_link(
    monkeypatch: pytest.MonkeyPatch, on: None
) -> None:
    [a, _b] = period(monkeypatch, {"a": person(**SETTLED, product_handle=None)})["ads"]
    assert "product_handle" in a["tags"] and a["tags"]["product_handle"] is None
    [a, _b] = period(monkeypatch, {"a": person(**SETTLED, product_handle="oak")})["ads"]
    assert a["tags"]["product_handle"] == "oak"


@pytest.mark.parametrize(("switch", "untagged"), [("on", 0), ("", 1)])
def test_a_new_copy_of_a_tagged_ad_is_not_a_new_ad_to_tag(
    monkeypatch: pytest.MonkeyPatch, switch: str, untagged: int
) -> None:
    monkeypatch.setenv("CREATIVE_TAG_DETAILS", switch)
    old = {"old": person(**SETTLED, hook_text="Guests?")}
    new = {"b": {**STORE_ADS["b"], "created_time": "2026-12-21T10:00:00Z"}}
    store = {**new, "old": STORE_ADS["a"]}
    monkeypatch.setattr(tagging, "store_ads", lambda _brand, since=None: new if since else store)
    monkeypatch.setattr(
        tagging,
        "tags_by_ad",
        lambda _brand, ids=None: {i: t for i, t in old.items() if ids is None or i in ids},
    )
    monkeypatch.setattr(ads_data, "account", lambda _: None)
    monkeypatch.setattr(service, "creative_config", lambda: SimpleNamespace(demo=False))
    out = service.new_ads("ridhi")
    assert out["untagged"] == untagged and len(out["ads"]) == 1
    if switch:
        tags = out["ads"][0]["tags"]
        assert (tags["audience"], tags["hook_text"]) == ("host", "Guests?")


def test_claude_is_told_what_unclear_means_only_when_a_group_is(
    monkeypatch: pytest.MonkeyPatch, on: None
) -> None:
    told = prompts.patterns_for_prompt(period(monkeypatch))
    assert told and "unclear" in told["note"]
    monkeypatch.delenv("CREATIVE_TAG_DETAILS")
    told = prompts.patterns_for_prompt(period(monkeypatch))
    assert told and "note" not in told
    assert "unclear" not in prompts.PACK_SYSTEM


# ------------------------------------------------------------------------------------- saving
STORE_ADS = {
    i: {"id": i, "name": name, "format": "image", "headline": "Slow made", "primary_text": "x"}
    for i, name in (("a", "CR1 | Quilt"), ("b", "CR1 | Quilt | copy"), ("c", "CR2 | Quilt"))
}


class SavedTags:
    """The ad_tag table, by ad id, and the rows of every upsert."""

    def __init__(self) -> None:
        self.writes: list[list[dict[str, Any]]] = []
        self.rows: dict[str, dict[str, Any]] = {}
        self.error: SupabaseError | None = None

    def update(self, table: str, filters: list[tuple[str, str]], values: dict[str, Any]) -> None:
        wanted = dict(filters)
        ids = wanted["ad_id"].removeprefix("in.(").removesuffix(")").split(",")
        for i in ids:
            row = self.rows.get(i)
            if (
                row
                and wanted.get("source") in (None, f"eq.{row['source']}")
                and wanted.get("confirmed") in (None, f"eq.{str(row['confirmed']).lower()}")
            ):
                row.update(values)

    def insert(self, table: str, row: dict[str, Any]) -> None:
        if row["ad_id"] in self.rows:
            raise SupabaseError("conflict", "exists", 409, "23505")
        self.rows[row["ad_id"]] = dict(row)

    def upsert(self, table: str, rows: list[dict[str, Any]], on_conflict: str) -> None:
        assert (table, on_conflict) == ("ad_tag", "ad_id")
        if self.error:
            raise self.error
        self.writes.append(rows)
        for row in rows:
            self.rows[row["ad_id"]] = {**self.rows.get(row["ad_id"], {}), **row}


@pytest.fixture
def saved(monkeypatch: pytest.MonkeyPatch, on: None) -> SavedTags:
    table = SavedTags()
    monkeypatch.setattr(products, "client", lambda: table)
    monkeypatch.setattr(products, "require_live", lambda _: None)
    monkeypatch.setattr(products, "by_handle", lambda _: {"oak": {"title": "Oak Quilt"}})
    monkeypatch.setattr(products, "collections", lambda _: {})
    monkeypatch.setattr(tagging, "store_ads", lambda _: STORE_ADS)
    monkeypatch.setattr(
        tagging, "tags_by_ad", lambda _: {i: dict(row) for i, row in table.rows.items()}
    )
    return table


def test_one_save_settles_every_copy_in_one_write(saved: SavedTags) -> None:
    ids = tagging.settle_creative("ridhi", "b", {**SETTLED, "product_handle": "oak"})
    [rows] = saved.writes
    assert ids == ["a", "b"] == [r["ad_id"] for r in rows]
    for row in rows:
        assert row["source"] == "manual" and row["confirmed"] is True
        assert row["product_handle"] == "oak" and row["audience"] == "host"
        assert "hook_text" not in row  # not sent, so the saved opening line stays


def test_a_range_saves_no_product(saved: SavedTags) -> None:
    tagging.settle_creative("ridhi", "c", {**SETTLED, "product_handle": ""})
    assert saved.writes[0][0]["product_handle"] is None


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"audience": ""}, "Choose these too, then save: audience"),
        ({"offer": "half price"}, "offer"),
        ({"product_handle": "gone"}, "gone"),
    ],
)
def test_a_save_that_is_not_complete_saves_nothing(
    saved: SavedTags, change: dict[str, str], words: str
) -> None:
    with pytest.raises(taxonomy.InvalidTagError, match=words):
        tagging.settle_creative("ridhi", "a", {**SETTLED, **change})
    assert saved.writes == []


def test_an_unknown_ad_is_named(saved: SavedTags) -> None:
    with pytest.raises(products.NotFoundError, match="zzz"):
        tagging.settle_creative("ridhi", "zzz", SETTLED)


def test_without_the_columns_the_message_names_the_file(saved: SavedTags) -> None:
    saved.error = SupabaseError("bad_request", "no column", code="PGRST204")
    with pytest.raises(products.NotConfiguredError, match=r"creative_tag_details\.sql"):
        tagging.settle_creative("ridhi", "a", SETTLED)


# ----------------------------------------------------------------------------- asking Claude
@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch, saved: SavedTags) -> list[str]:
    prompts_sent: list[str] = []

    def ask(prompt: str, _image: Any, schema: dict[str, Any], *_: Any) -> tuple[Any, str]:
        assert {"offer", "audience"} <= set(schema["required"])
        prompts_sent.append(prompt)
        return {**SETTLED, "product_handle": "none", "hook_text": "Hi", "note": ""}, "stub"

    monkeypatch.setattr(tagging, "_ask", ask)
    return prompts_sent


def test_claude_is_asked_once_per_creative(saved: SavedTags, asked: list[str]) -> None:
    out = tagging.tag_ads("ridhi", 50)
    assert len(asked) == 2 and out["tagged"] == 2
    assert sorted(out["taggedIds"]) == ["a", "b", "c"] and out["untaggedLeft"] == 0
    assert "audience is who" in asked[0]


def test_the_limit_counts_creatives(saved: SavedTags, asked: list[str]) -> None:
    out = tagging.tag_ads("ridhi", 1)
    assert len(asked) == 1 and out["untaggedLeft"] in (1, 2)


def test_a_new_copy_of_a_tagged_creative_costs_nothing(
    saved: SavedTags, asked: list[str]
) -> None:
    saved.rows = {"a": person(**SETTLED), "c": claude(**SETTLED)}
    out = tagging.tag_ads("ridhi", 50)
    assert asked == [] and out["untaggedLeft"] == 0 and out["taggedIds"] == ["b"]
    row = saved.rows["b"]
    assert row["source"] == "manual" and row["audience"] == "host"


def test_looking_again_adds_what_is_missing_but_never_touches_a_person(
    saved: SavedTags, asked: list[str]
) -> None:
    fresh = "2026-12-20T00:00:00+00:00"
    saved.rows = {i: claude(print="paisley", updated_at=fresh) for i in ("a", "b")}
    assert tagging.retag_ads("ridhi", ["b", "a"], 20)["tagged"] == 1
    assert [saved.rows[i]["audience"] for i in ("a", "b")] == ["host", "host"]

    saved.rows = {"a": person(print="paisley"), "b": claude(print="solid", updated_at=fresh)}
    assert tagging.retag_ads("ridhi", ["b", "a"], 20)["tagged"] == 0
    assert (saved.rows["a"]["print"], saved.rows["b"]["print"]) == ("paisley", "solid")
    assert len(asked) == 1


@pytest.mark.parametrize("had_tags", [True, False])
def test_a_person_who_saves_while_claude_answers_keeps_their_tags(
    monkeypatch: pytest.MonkeyPatch, saved: SavedTags, had_tags: bool
) -> None:
    if had_tags:
        saved.rows = {i: claude(print="solid") for i in ("a", "b")}

    def ask(*_: Any) -> tuple[Any, str]:
        tagging.settle_creative("ridhi", "a", {**SETTLED, "print": "paisley"})
        return {**SETTLED, "product_handle": "none", "hook_text": "Hi", "note": ""}, "stub"

    monkeypatch.setattr(tagging, "_ask", ask)
    tagging.tag_ads("ridhi", 1, only=["a", "b"])
    for i in ("a", "b"):
        assert saved.rows[i]["print"] == "paisley" and saved.rows[i]["source"] == "manual"


def test_a_failed_save_that_is_not_a_conflict_is_not_hidden(
    monkeypatch: pytest.MonkeyPatch, saved: SavedTags, asked: list[str]
) -> None:
    def refuse(*_: Any) -> None:
        raise SupabaseError("error", "down", 500)

    monkeypatch.setattr(saved, "insert", refuse)
    with pytest.raises(SupabaseError, match="down"):
        tagging.tag_ads("ridhi", 50)


def test_confirming_an_ad_confirms_its_copies_and_counts_only_what_changed(
    saved: SavedTags,
) -> None:
    saved.rows = {"a": claude(**SETTLED), "c": claude(**SETTLED)}
    assert tagging.confirm_creatives("ridhi", ["b"])["confirmed"] == 1  # b borrows a's tags
    assert saved.rows["a"]["confirmed"] is True and saved.rows["c"]["confirmed"] is False
    assert tagging.confirm_creatives("ridhi", ["b"])["confirmed"] == 0


def test_the_sql_allows_exactly_the_words_of_the_lists() -> None:
    from pathlib import Path

    sql = (
        Path(__file__).parents[4] / "new-database-sql" / "creative_tag_details.sql"
    ).read_text(encoding="utf-8")
    for field in ("offer", "audience"):
        words = sql.split(f"{field} in (")[1].split("))")[0]
        allowed = {w.strip().strip("'") for w in words.replace("\n", "").split(",")}
        assert allowed == set(taxonomy.OWN_AD_FIELDS[field])

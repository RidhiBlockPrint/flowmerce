"""Less hand review: the free rule check on product tags, auto-confirm, apply-rules and bulk
confirm. No network: the fake creative schema and the stub Claude from test_tags_patterns."""

from __future__ import annotations

from typing import Any

import pytest
from tests.unit.creative.test_tags_patterns import FakeCreative, StubClaude, live  # noqa: F401

from flowmerce.modules.creative import review, tagging


def _p(handle: str, title: str, ptype: str = "", **tags: Any) -> dict[str, Any]:
    return {"store": "RBP", "handle": handle, "title": title, "product_type": ptype,
            "active": True, "confirmed": False, **tags}


# ------------------------------------------------------------------------------ the rules
@pytest.mark.parametrize(
    ("title", "ptype", "category"),
    [
        ("Amber Marigold Round Tablecloth", "Tablecloth", "table_linen"),
        ("Oak Brown Embroidery Napkins", "", "table_linen"),
        ("Coastal Blue Tree Skirt", "", "accessories"),
        ("Goldenrod Yellow Christmas Stocking", "", "accessories"),
        ("Oak Brown Quilt", "Quilt", "quilts"),
        ("Oak Brown Hand Block Print Cotton Kitchen Towels", "Kitchen Towel", "kitchen_linen"),
        ("Chocolate Cosmos Red Bed Pillow Cover", "", "cushion_covers"),
        ("Block Print Desk Organizer Set of 3", "Desk Organizer", "accessories"),
        ("Indigo Scallop Curtain", "", "curtains"),
        ("Custom Listing for Ratna", "", None),
    ],
)
def test_rule_category_reads_type_then_title(title: str, ptype: str, category: str | None) -> None:
    assert review.rule_category({"title": title, "product_type": ptype}) == category


def test_check_agrees_only_when_category_and_holiday_season_match() -> None:
    quilt = {"title": "Oak Brown Quilt", "product_type": "Quilt", "category": "quilts",
             "season_fit": "fall"}
    assert review.check(quilt)["ok"]
    assert not review.check({**quilt, "category": "bedding"})["ok"]
    stocking = {"title": "Red Christmas Stocking", "category": "accessories",
                "season_fit": "winter"}
    verdict = review.check(stocking)
    assert not verdict["ok"] and "season: rules say holiday" in verdict["reasons"]
    assert review.check({**stocking, "season_fit": "holiday"})["ok"]
    unknown = review.check({"title": "Custom Listing for Ratna", "category": "bedding"})
    assert not unknown["ok"] and unknown["category"] is None


# ------------------------------------------------------------------------------ actions
def test_auto_confirm_confirms_only_products_the_rules_agree_with(
    live: FakeCreative,  # noqa: F811
) -> None:
    live.tables["product"] = [
        _p("oak-quilt", "Oak Brown Quilt", "Quilt", source="ai", category="quilts"),
        _p("red-stocking", "Red Christmas Stocking", source="ai", category="other",
           season_fit="holiday"),
        _p("ratna", "Custom Listing for Ratna", source="ai", category="bedding"),
        _p("hand-set", "Blue Tablecloth", source="manual", category="bedding", confirmed=True),
    ]
    out = review.auto_confirm("ridhi")
    assert out == {**out, "checked": 3, "confirmed": 1, "needReview": 2}
    state = {p["handle"]: p["confirmed"] for p in live.tables["product"]}
    assert state == {"oak-quilt": True, "red-stocking": False, "ratna": False, "hand-set": True}


def test_apply_rules_takes_the_rule_category_and_leaves_unknown_products(
    live: FakeCreative,  # noqa: F811
) -> None:
    live.tables["product"] = [
        _p("red-stocking", "Red Christmas Stocking", source="ai", category="other",
           season_fit="winter"),
        _p("ratna", "Custom Listing for Ratna", source="ai", category="bedding"),
    ]
    assert review.apply_rules("ridhi")["changed"] == 1
    rows = {p["handle"]: p for p in live.tables["product"]}
    assert rows["red-stocking"]["category"] == "accessories"
    assert rows["red-stocking"]["season_fit"] == "holiday"
    assert rows["red-stocking"]["source"] == "manual" and rows["red-stocking"]["confirmed"]
    assert rows["ratna"]["confirmed"] is False


def test_tagging_confirms_a_product_at_once_when_the_rules_agree(
    live: FakeCreative,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    live.tables["product"] = [  # the stub always answers category=quilts
        _p("oak-quilt", "Oak Brown Quilt", "Quilt"),
        _p("blue-runner", "Blue Table Runner", "Table Runner"),
    ]
    monkeypatch.setattr(tagging, "_ask", StubClaude())
    assert tagging.tag_products("ridhi", 10)["tagged"] == 2
    state = {p["handle"]: p["confirmed"] for p in live.tables["product"]}
    assert state == {"oak-quilt": True, "blue-runner": False}


def test_bulk_confirm_products_and_ads(live: FakeCreative) -> None:  # noqa: F811
    live.tables["product"] = [
        _p("a", "A", source="ai"), _p("b", "B", source="ai"), _p("c", "C", source="ai"),
    ]
    assert review.confirm_products("ridhi", ["a", "b", "a"])["confirmed"] == 2
    assert [p["confirmed"] for p in live.tables["product"]] == [True, True, False]
    live.tables["ad_tag"] = [
        {"ad_id": "a1", "store": "RBP", "source": "ai", "confirmed": False},
        {"ad_id": "a2", "store": "RBP", "source": "manual", "confirmed": False},
    ]
    review.confirm_ads("ridhi", ["a1", "a2"])
    assert [t["confirmed"] for t in live.tables["ad_tag"]] == [True, False]  # only Claude's


def test_bulk_confirm_refuses_bad_input(live: FakeCreative) -> None:  # noqa: F811
    with pytest.raises(ValueError):
        review.confirm_products("ridhi", [])
    with pytest.raises(ValueError):
        review.confirm_products("ridhi", ["ok-handle", "bad,handle"])
    with pytest.raises(ValueError):
        review.confirm_ads("ridhi", "a1")

"""The plain checks between Claude and the team (instagram/engine_checks.py): each rule with one
idea that breaks it, next to the same idea that passes. The faults are the ones the sample of
22 Dec 2026 really had."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from flowmerce.modules.instagram import engine_checks as ec

TREND = {
    "name": "Smaller suppers",
    "what": "42 percent of hosts plan smaller suppers",
    "quote": "42 percent of hosts plan a smaller supper",
}
FIRST = date(2027, 1, 11)


def idea(**changes: Any) -> dict[str, Any]:
    return {
        "title": "Three suppers on one cloth",
        "format": "reel",
        "purpose": "inspirational",
        "who_for": "A US home cook",
        "why_now": "Hosts plan smaller suppers.",
        "trend_ids": ["T1"],
        "pattern_id": "",
        "figure_id": "",
        "what_happens": "The table is laid, eaten at and cleared, cut on the edge.",
        "difference": "The crumbs stay in the shot.",
        "product_codes": ["P1"],
        **changes,
    }


def known(**changes: Any) -> ec.Known:
    return ec.Known(
        **{
            "findings": {"T1": TREND, "B1": TREND},
            "figures": {
                "F1": "Marigold Vine Tablecloth: 41 sold in the last 90 days",
                "F2": '"quilts": our store was shown 1,204 times in US Google searches in 90 days',
                "F3": "Vine Napkins: 3 sold in the last 90 days",
                "F4": "Vine 60x120 Tablecloth: 57 sold in the last 90 days",
            },
            "products": {
                "P1": {"id": "a"},
                "P2": {"id": "b"},
                "P3": {"id": "c"},
                "P4": {"id": "d"},
            },
            "formats": ["reel", "image", "story"],
            "purposes": ["inspirational"],
            "used": [],
            "other_brands": ["Garnet Hill"],
            "confirmed_claims": frozenset(),
            **changes,
        }
    )


def days(first: date = FIRST, taken: tuple[str, ...] = ()) -> ec.Days:
    return ec.Days(first, lambda day, fmt: True, set(taken))


def why_left_out(one: dict[str, Any], **changes: Any) -> str:
    kept, dropped = ec.checked_ideas([one], known(**changes), days())
    assert len(kept) + len(dropped) == 1
    return str(dropped[0]["why"]) if dropped else ""


# ------------------------------------------------------------------------------ pages and findings
PAGE = "Hosts say so: 42\npercent of hosts plan a smaller supper this “winter”, our survey found."


def test_a_finding_counts_when_its_quote_and_figures_are_on_the_page() -> None:
    assert ec.supported(TREND, PAGE)


@pytest.mark.parametrize(
    "wrong",
    [
        {"quote": "hosts everywhere love a smaller supper"},  # not what the page says
        {"quote": "a smaller supper"},  # too short to prove anything
        {"what": "47 percent of hosts plan smaller suppers"},  # a figure the page does not have
        {"name": "Smaller suppers of 2027"},
    ],
)
def test_a_finding_the_page_does_not_carry_is_refused(wrong: dict[str, str]) -> None:
    assert not ec.supported({**TREND, **wrong}, PAGE)


def test_figures_are_the_same_with_or_without_thousands_commas() -> None:
    assert ec.unknown_numbers("shown 1,200 times", ["1200 views"]) == []
    assert ec.unknown_numbers("shown 1,200 times, 3 a day", ["1200 views"]) == ["3"]


# ------------------------------------------------------------------------------------------- ideas
def test_a_good_idea_is_kept_with_its_day() -> None:
    kept, dropped = ec.checked_ideas([idea()], known(), days())
    assert dropped == [] and kept[0]["day"] == "2027-01-11"


@pytest.mark.parametrize(
    ("wrong", "reason"),
    [
        ({"title": " "}, "title"),
        ({"format": "carousel"}, "format"),
        ({"trend_ids": []}, "no confirmed source"),
        ({"trend_ids": ["T1", "T9"]}, "not confirmed"),
        ({"trend_ids": ["B1"]}, "not confirmed"),  # a brand's pattern is no reason why now
        ({"trend_ids": ["T9"], "figure_id": "F1"}, "not confirmed"),
        ({"figure_id": "F9"}, "not confirmed"),
        ({"title": "41 of these in ninety days"}, "our own sales"),
        ({"what_happens": "On screen: 1,204 looks."}, "our own sales"),
        ({"difference": "It is our best-seller."}, "our own sales"),
        ({"title": "The cloth that sold out"}, "our own sales"),
        ({"why_now": "Hosts are up 60 percent."}, "without a source (60)"),
        ({"product_codes": []}, "products"),
        ({"product_codes": ["P9"]}, "products"),
        ({"product_codes": ["P1", "P2", "P3", "P4"]}, "products"),
        ({"what_happens": "A luxury table is laid."}, "luxury"),
        ({"title": "The heirloom quilt"}, "heirloom"),
        ({"what_happens": "Wine runs off the stain-resistant cloth."}, "stain-resistant"),
        ({"why_now": "The Super Bowl is near."}, "protected"),
        ({"title": "Our cloth against Garnet Hill"}, "another brand"),
        ({"title": "The easter table"}, "does not fit a post on 2027-01-11"),
        ({"title": "A fall table"}, "does not fit"),
    ],
)
def test_an_idea_that_breaks_a_rule_is_left_out_with_the_reason(
    wrong: dict[str, Any], reason: str
) -> None:
    assert why_left_out(idea()) == ""
    assert reason in why_left_out(idea(**wrong))


def test_our_own_figure_is_proof_enough_and_its_numbers_may_be_used() -> None:
    ours = idea(trend_ids=[], figure_id="F1", why_now="41 went out in 90 days.")
    assert why_left_out(ours) == ""


def test_small_numbers_and_the_period_of_a_figure_are_not_our_figures() -> None:
    fold = idea(title="3 ways to fold a napkin in 90 seconds", figure_id="F3")
    assert why_left_out(fold) == ""
    assert why_left_out(idea(title="A 60x120 cloth on a small table")) == ""  # a size, not a count


def test_a_cloth_may_fall_over_the_table_edge_in_january() -> None:
    assert why_left_out(idea(what_happens="The cloth falls; watch it fall over the edge.")) == ""


def test_an_unconfirmed_claim_is_left_out() -> None:
    quilt = idea(what_happens="A hand-quilted corner is turned back.")
    assert "unconfirmed claim" in why_left_out(quilt)
    assert why_left_out(quilt, confirmed_claims={"hand_quilted"}) == ""


def test_a_repeat_of_a_used_idea_or_of_the_same_list_is_left_out() -> None:
    assert "nearly the same" in why_left_out(idea(), used=["Three suppers, one cloth"])
    kept, dropped = ec.checked_ideas([idea(), idea()], known(), days())
    assert len(kept) == 1 and "nearly the same" in dropped[0]["why"]


UNLIKE = (
    "Napkins folded wrong", "Quilt corner turned back", "Pillow swap before guests",
    "Runner over bare wood", "Towels drying outside", "Apron pockets emptied",
    "Placemats stacked by colour", "Ironing tricks nobody taught", "Breakfast tray upstairs",
    "Printing block pressed twice",
)  # fmt: skip


def unlike(**changes: Any) -> list[dict[str, Any]]:
    return [idea(title=t, what_happens=f"{t} on camera", **changes) for t in UNLIKE]


def test_at_most_eight_ideas_and_only_two_quick_ones() -> None:
    kept, dropped = ec.checked_ideas(unlike(), known(), days())
    assert len(kept) == 8 and dropped == []
    kept, dropped = ec.checked_ideas(unlike(format="image"), known(), days())
    assert len(kept) == 2 and {d["why"] for d in dropped} == {"more than two quick ideas"}


def test_each_idea_gets_its_own_free_day_and_a_left_out_one_uses_none() -> None:
    calendar = days(taken=("2027-01-11", "2027-01-13"))
    first, bad, second = unlike()[:3]
    kept, _ = ec.checked_ideas([first, {**bad, "product_codes": []}, second], known(), calendar)
    assert [k["day"] for k in kept] == ["2027-01-12", "2027-01-14"]


def test_a_day_without_time_for_the_steps_is_passed_over() -> None:
    ready = FIRST + timedelta(days=9)
    late = ec.Days(FIRST, lambda day, fmt: day >= ready)
    assert late.free_day("reel") == ready
    never = ec.Days(FIRST, lambda day, fmt: False)
    kept, dropped = ec.checked_ideas([idea()], known(), never)
    assert kept == [] and "no free day" in dropped[0]["why"]

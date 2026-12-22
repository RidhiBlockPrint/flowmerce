"""The plain checks between Claude and the team (instagram/engine_checks.py): each rule with one
idea that breaks it, next to the same idea that passes. The faults are the ones the sample of
22 Dec 2026 really had."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from flowmerce.modules.instagram import engine_checks as ec
from flowmerce.modules.instagram.week_plan import IdeaDay

TREND = {
    "name": "Smaller suppers",
    "what": "42 percent of hosts plan smaller suppers",
    "quote": "42 percent of hosts plan a smaller supper",
}
FIRST = date(2027, 1, 11)


def idea(**changes: Any) -> dict[str, Any]:
    return {
        "day_id": "D1",
        "title": "Three suppers on one cloth",
        "format": "reel",
        "purpose": "inspirational",
        "who_for": "A US home cook",
        "why_now": "Hosts plan smaller suppers.",
        "trend_ids": ["T1"],
        "pattern_id": "",
        "figure_id": "",
        "from_plan": False,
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
            "used": [],
            "other_brands": ["Garnet Hill"],
            "confirmed_claims": frozenset(),
            **changes,
        }
    )


def days(*formats: str) -> dict[str, IdeaDay]:
    """One day after the other from Monday 11 January, each needing an inspirational post."""
    return {
        f"D{n}": IdeaDay(FIRST + timedelta(days=n - 1), fmt, "inspirational")
        for n, fmt in enumerate(formats or ("reel",), 1)
    }


def why_left_out(one: dict[str, Any], **changes: Any) -> str:
    out = ec.checked_ideas([one], known(**changes), days())
    assert len(out.kept) + len(out.dropped) == 1 and len(out.kept) + len(out.without) == 1
    return str(out.dropped[0]["why"]) if out.dropped else ""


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
    out = ec.checked_ideas([idea()], known(), days())
    assert out.dropped == [] and out.kept[0]["day"] == "2027-01-11"


@pytest.mark.parametrize(
    ("wrong", "reason"),
    [
        ({"title": " "}, "title"),
        ({"format": "carousel"}, "its day needs a reel"),
        ({"purpose": "product"}, "with the purpose inspirational"),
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
        ({"what_happens": "The $89 cloth is laid."}, "$89"),
        ({"title": "A table for 40 dollars"}, "40 dollars"),
        ({"title": "Napkins at 20% off"}, "20% off"),
        ({"title": "Twenty percent off napkins"}, "percent off"),
        ({"what_happens": "Quilts are half price."}, "half price"),
        ({"title": "Half off runners"}, "Half off"),
        ({"what_happens": "Buy one, get one free."}, "Buy one, get"),
        ({"title": "Our coupon table"}, "coupon"),
        ({"from_plan": True}, "none of that month's products"),  # there is no plan
    ],
)
def test_an_idea_that_breaks_a_rule_is_left_out_with_the_reason(
    wrong: dict[str, Any], reason: str
) -> None:
    assert why_left_out(idea()) == ""
    assert why_left_out(idea(what_happens="The runner hangs half off the table.")) == ""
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
    twice = [idea(), idea(day_id="D2")]
    out = ec.checked_ideas(twice, known(), days("reel", "reel"))
    assert len(out.kept) == 1 and "nearly the same" in out.dropped[0]["why"]


# ----------------------------------------------------------------------------- an idea for each day
def test_each_idea_gets_the_day_it_was_written_for() -> None:
    napkin = idea(day_id="D2", title="Napkins folded wrong", what_happens="Hands fold one.",
                  format="image")  # fmt: skip
    out = ec.checked_ideas([napkin, idea()], known(), days("reel", "image"))
    assert [(k["format"], k["day"]) for k in out.kept] == [
        ("reel", "2027-01-11"), ("image", "2027-01-12"),
    ]  # fmt: skip


def second_choice(**changes: Any) -> dict[str, Any]:
    return idea(title="Quilt corner turned back", what_happens="A quilt lies open.", **changes)


def test_a_second_choice_is_used_only_where_the_first_one_fails() -> None:
    good = ec.checked_ideas([idea(), second_choice()], known(), days())
    assert [k["title"] for k in good.kept] == ["Three suppers on one cloth"]
    assert good.dropped == []  # not needed is not a fault
    bad = idea(product_codes=[])
    saved = ec.checked_ideas([bad, second_choice()], known(), days())
    assert [k["title"] for k in saved.kept] == ["Quilt corner turned back"]
    assert [d["what"] for d in saved.dropped] == ["Three suppers on one cloth"]
    assert saved.without == []


def test_a_second_choice_written_for_another_day_helps_out_if_it_fits() -> None:
    bad, spare = idea(product_codes=[]), second_choice(day_id="D2")
    first_of_two = idea(day_id="D2", title="Pillow swap", what_happens="Pillows change.")
    out = ec.checked_ideas([bad, first_of_two, spare], known(), days("reel", "reel"))
    assert {k["title"]: k["day"] for k in out.kept} == {
        "Quilt corner turned back": "2027-01-11", "Pillow swap": "2027-01-12",
    }  # fmt: skip
    wrong_format = ec.checked_ideas([bad, first_of_two, spare], known(), days("image", "reel"))
    assert [d.format for d in wrong_format.without] == ["image"]


def test_a_day_no_idea_was_good_enough_for_is_named() -> None:
    out = ec.checked_ideas([idea()], known(), days("reel", "story"))
    assert [d.day for d in out.without] == [FIRST + timedelta(days=1)]
    assert ec.checked_ideas([], known(), days()).without == [days()["D1"]]


# --------------------------------------------------------------------------------- the team's plan
PLAN = ec.MonthPlan("January", "New quilts, 12 prints, on 15 January", frozenset({"P2"}))


def on_the_plan(**changes: Any) -> dict[str, Any]:
    return idea(**{"trend_ids": [], "from_plan": True, "product_codes": ["P2"], **changes})


def test_an_idea_may_rest_on_the_teams_plan_alone_if_it_shows_a_product_to_push() -> None:
    plans = {"2027-01": PLAN}
    planned = on_the_plan(why_now="12 new prints arrive.")
    assert why_left_out(planned, plans=plans) == ""
    assert "none of that month's" in why_left_out(on_the_plan(product_codes=["P1"]), plans=plans)
    assert "without a source (30)" in why_left_out(
        on_the_plan(why_now="30 new prints arrive."), plans=plans
    )


def test_a_plan_counts_only_for_a_day_in_its_own_month() -> None:
    assert "none of that month's" in why_left_out(on_the_plan(), plans={"2027-02": PLAN})


def test_a_plan_the_idea_does_not_name_is_no_reason() -> None:
    silent = on_the_plan(from_plan=False)
    assert "not the team's plan" in why_left_out(silent, plans={"2027-01": PLAN})

"""What the Monday ideas are written from (instagram/engine_inputs.py): which products get a turn,
our own figures, US searches without our name, and a missing source that is noted, not fatal."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from flowmerce.modules.instagram import engine_inputs
from flowmerce.modules.shipping.supabase import SupabaseError

WEEK = date(2026, 12, 21)
NOW = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)


def cloth(n: int, kind: str = "Tablecloth", **changes: Any) -> dict[str, Any]:
    picture = f"https://cdn.shopify.com/{kind}-{n}.jpg"
    return {
        "handle": f"{kind}-{n}".lower(),
        "title": f"Vine {n} {kind}",
        "image_url": picture,
        **changes,
    }


@pytest.fixture
def shop(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    monkeypatch.setattr(engine_inputs, "products_for", lambda brand: rows)
    return rows


def handles(best: list[dict[str, Any]], week: date = WEEK) -> list[str]:
    return [p["id"] for p in engine_inputs.products("ridhi", best, week).values()]


def test_best_sellers_come_first_and_every_kind_gets_a_place(shop: list[dict[str, Any]]) -> None:
    shop += [cloth(n) for n in range(60)] + [cloth(1, "Napkins"), cloth(1, "Quilt")]
    chosen = handles([{"id": "tablecloth-59"}, {"id": "no-longer-sold"}])
    assert chosen[0] == "tablecloth-59" and {"napkins-1", "quilt-1"} <= set(chosen)
    assert len(chosen) == len(set(chosen)) == engine_inputs.PRODUCTS_SHOWN


def test_the_next_week_shows_other_products(shop: list[dict[str, Any]]) -> None:
    shop += [cloth(n) for n in range(60)]
    assert handles([])[0] != handles([], WEEK + timedelta(days=7))[0]
    assert handles([]) == handles([], WEEK)  # the same week always the same


def test_samples_and_products_without_a_photo_are_never_used(shop: list[dict[str, Any]]) -> None:
    shop += [cloth(1), cloth(2, title="Tablecloth Sample"), cloth(3, image_url=None)]
    assert handles([{"id": "tablecloth-3"}]) == ["tablecloth-1"]
    shop.clear()
    assert handles([]) == []


def test_products_to_push_come_before_the_best_sellers(shop: list[dict[str, Any]]) -> None:
    shop += [cloth(n) for n in range(60)] + [cloth(1, "Quilt")]
    best = [{"id": "tablecloth-59"}, {"id": "quilt-1"}]
    pushed = ["quilt-1", "left-the-shop", "tablecloth-40"]
    chosen = [p["id"] for p in engine_inputs.products("ridhi", best, WEEK, pushed).values()]
    assert chosen[:3] == ["quilt-1", "tablecloth-40", "tablecloth-59"]
    assert len(chosen) == len(set(chosen))


def test_a_plan_keeps_only_products_that_are_shown_and_names_the_others() -> None:
    shown = {"P1": {"id": "a", "title": "Vine"}, "P2": {"id": "b", "title": "Fern"}}
    saved = {
        "2027-01": {"coming": "New range", "products": [{"id": "b", "title": "Fern"},
                                                        {"id": "x", "title": "Old Runner"}]},
        "2027-02": {"coming": "Launch", "products": [{"id": "x", "title": "Old Runner"}]},
    }  # fmt: skip
    notes: list[str] = []
    plans = engine_inputs.month_plans("ridhi", saved, shown, notes)
    assert list(plans) == ["2027-01"]
    assert (plans["2027-01"].name, plans["2027-01"].products) == ("January", frozenset({"P2"}))
    assert notes == [
        "Ridhi Block Print: not in the shop with a photo, so not used: Old Runner."
    ]


def test_our_figures_are_whole_sentences_and_leave_our_own_name_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: dict[str, Any] = {}
    best = [
        {"id": "a", "title": "Vine Cloth", "units": 41},
        {"id": "b", "title": "Old", "units": 0},
    ]
    monkeypatch.setattr(
        engine_inputs.best_sellers,
        "best_sellers_page",
        lambda *a: {"available": True, "products": best},
    )
    name = engine_inputs.seo_config.brands["ridhi"].name.lower()

    def searches(brand: Any, body: dict[str, Any]) -> dict[str, Any]:
        asked.update(body)
        return {"rows": [
            {"keys": [name], "impressions": 9000},
            {"keys": ["block print quilt"], "impressions": 1200},
            {"keys": ["block print napkins"], "impressions": 3400},
        ]}  # fmt: skip

    monkeypatch.setattr(engine_inputs.google, "gsc_configured", lambda b: True)
    monkeypatch.setattr(engine_inputs.google, "gsc_search_analytics", searches)
    figures, sold = engine_inputs.figures("ridhi", NOW, [])
    assert figures["F1"] == "Vine Cloth: 41 sold in the last 90 days" and [
        p["id"] for p in sold
    ] == ["a"]
    assert figures["F2"].startswith('"block print napkins"') and "3,400" in figures["F2"]
    assert len(figures) == 3 and name not in str(figures).lower()
    assert asked["dimensionFilterGroups"][0]["filters"][0]["expression"] == "usa"
    assert (asked["startDate"], asked["endDate"]) == ("2026-11-21", "2026-12-18")  # 28 days


def test_sources_that_cannot_be_read_are_noted_not_fatal(monkeypatch: pytest.MonkeyPatch) -> None:
    def down(*_: Any) -> Any:
        raise SupabaseError("connection_failed", "no answer")

    monkeypatch.setattr(engine_inputs.best_sellers, "best_sellers_page", down)
    monkeypatch.setattr(engine_inputs.google, "gsc_configured", lambda b: False)
    monkeypatch.setattr(engine_inputs.competitors, "competitor_list", down)
    monkeypatch.setattr(engine_inputs, "cro_client", SimpleNamespace)
    notes: list[str] = []
    assert engine_inputs.figures("cpc", NOW, notes) == ({}, [])
    assert engine_inputs.similar_brands(notes) == []
    assert len(notes) == 3 and "best-sellers" in notes[0] and "similar brands" in notes[2]

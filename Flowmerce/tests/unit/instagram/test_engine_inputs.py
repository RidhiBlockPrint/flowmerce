"""What the Monday ideas are written from (instagram/engine_inputs.py): which products get a turn,
our own figures, US searches without our name, and a missing source that is noted, not fatal."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from flowmerce.modules.creative.prompts import brand_voice
from flowmerce.modules.instagram import engine_inputs
from flowmerce.modules.seo.services import knowledge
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


# ------------------------------------------------------------------------------- the brand guides
@pytest.fixture
def shared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The guides SEO & Blog and Creative read, here for Ridhi only."""
    folder = tmp_path / "shared"
    save_guide(folder, "ridhi", "Shared voice")
    monkeypatch.setattr(knowledge, "KNOWLEDGE_DIR", folder)
    return folder


def save_guide(folder: Path, brand: str, words: str, name: str = "02-brand-voice.md") -> None:
    (folder / brand).mkdir(parents=True, exist_ok=True)
    (folder / brand / name).write_text(words, encoding="utf-8")


def test_without_a_folder_of_its_own_instagram_reads_the_shared_guides(shared: Path) -> None:
    assert "Shared voice" in engine_inputs.guide("ridhi")


def test_its_own_folder_is_read_by_instagram_and_by_nobody_else(
    shared: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    own = tmp_path / "own"
    save_guide(own, "ridhi", "Instagram voice")
    save_guide(own, "cpc", "CPC voice")
    save_guide(own, "cpc", "CPC claims", "03-claims-register.md")
    save_guide(own, "cpc", "Sales figures", "04-content-plan.md")
    monkeypatch.setenv("INSTAGRAM_GUIDES_DIR", f" {own} ")

    ridhi, cpc = engine_inputs.guide("ridhi"), engine_inputs.guide("cpc")

    assert "Instagram voice" in ridhi and "Shared voice" not in ridhi
    assert cpc.index("CPC voice") < cpc.index("CPC claims") and "Sales figures" not in cpc
    assert "Shared voice" in brand_voice("ridhi") and brand_voice("cpc") == ""
    knowledge.brand_knowledge.cache_clear()
    assert knowledge.brand_knowledge("cpc") == ""  # what the blogs send


@pytest.mark.parametrize("made", [True, False])
def test_a_brand_missing_in_its_own_folder_is_missing_not_taken_from_the_shared_guides(
    shared: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    made: bool,
    caplog: pytest.LogCaptureFixture,
) -> None:
    own = tmp_path / "own"
    if made:
        save_guide(own, "cpc", "CPC voice")
    monkeypatch.setenv("INSTAGRAM_GUIDES_DIR", str(own))

    assert engine_inputs.guide("ridhi") == ""
    assert "no brand guide of ridhi" in caplog.text


def test_a_guide_that_cannot_be_read_counts_as_missing_and_is_logged(
    shared: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "own" / "ridhi" / "brand-voice.md").mkdir(parents=True)  # not a file
    monkeypatch.setenv("INSTAGRAM_GUIDES_DIR", str(tmp_path / "own"))

    assert engine_inputs.guide("ridhi") == ""
    assert "brand guide of ridhi" in caplog.text


def test_a_guide_saved_in_another_text_format_counts_as_missing(
    shared: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    save_guide(tmp_path / "own", "ridhi", "")
    in_windows_text = b"Warm \x96 plain"
    (tmp_path / "own" / "ridhi" / "02-brand-voice.md").write_bytes(in_windows_text)
    monkeypatch.setenv("INSTAGRAM_GUIDES_DIR", str(tmp_path / "own"))

    assert engine_inputs.guide("ridhi") == ""
    assert "brand guide of ridhi" in caplog.text

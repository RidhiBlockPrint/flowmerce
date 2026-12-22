"""Creative > Winners: one card per creative, copies added up, and where viewers left (owner, 22 Dec
2026). Figures are made up; nothing here reads a database."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from flowmerce.modules.ads import data as ads_data
from flowmerce.modules.creative import (
    config,
    creative_groups,
    newdb,
    patterns,
    service,
    watch,
    winners,
)
from flowmerce.modules.shipping.supabase import Page, SupabaseClient

RULE = {"min_spend": 100.0, "min_impressions": 1000.0, "target_roas": 2.0, "breakeven_roas": 1.0}


def ad(ad_id: str, spend: float, purchases: float, value: float, **more: Any) -> dict[str, Any]:
    """One ad as `patterns.ad_performance` gives it."""
    sums = dict.fromkeys(patterns.SUM_FIELDS, 0.0)
    sums.update(spend=spend, purchases=purchases, value=value, impressions=5000.0, clicks=50.0)
    tags = {
        "format": "static",
        "hook_type": "gift_idea",
        "source": "claude",
        **more.pop("tags", {}),
    }
    return {
        "adId": ad_id,
        "name": f"Ad {ad_id}",
        "thumbnailUrl": None,
        "headline": None,
        "primaryText": None,
        "productTitle": None,
        "linkUrl": None,
        "tags": tags,
        "sums": sums,
        **more,
    }


def day(
    ad_id: str, on: str = "2026-12-20", left: tuple[int, ...] = (), **more: Any
) -> dict[str, Any]:
    keys = ("video_plays", "video_p25", "video_p50", "video_p75", "video_p95")
    kind = "video" if left else "image"
    return {
        "ad_id": ad_id,
        "day": on,
        "ad_format": kind,
        "impressions": 5000,
        **dict(zip(keys, left, strict=False)),
        **more,
    }


def cards(ads: list[dict[str, Any]], creatives: dict[str, str] | None = None) -> dict[str, Any]:
    rows = [day(a["adId"]) for a in ads]
    return winners.build(ads, rows, creatives or {a["adId"]: a["adId"] for a in ads}, RULE)


def test_copies_are_judged_together_not_one_by_one() -> None:
    copies = [ad("1", 150, 6, 450), ad("2", 100, 5, 250)]
    out = cards(copies, {"1": "CR1", "2": "CR1"})
    [card] = out["cards"]
    assert (card["copies"], card["purchases"], card["spend"], card["roas"]) == (2, 11, 250, 2.8)
    assert card["cpa"] == pytest.approx(22.73)
    assert card["verdict"] == "winner"
    assert {c["verdict"] for c in cards(copies)["cards"]} == {"average"}, "neither wins alone"


@pytest.mark.parametrize(("purchases", "verdict"), [(9, "average"), (10, "winner")])
def test_ten_purchases_make_a_winner(purchases: int, verdict: str) -> None:
    assert cards([ad("1", 100, purchases, 300)])["cards"][0]["verdict"] == verdict


def test_too_little_spend_is_counted_not_shown() -> None:
    out = cards([ad("1", 99.99, 20, 900), ad("2", 100, 0, 0)])
    assert [c["adId"] for c in out["cards"]] == ["2"] and out["tooEarly"] == 1
    assert out["cards"][0]["cpa"] is None, "no purchase has no cost per purchase"


def test_no_ads_is_an_empty_page() -> None:
    assert cards([]) == {
        "cards": [],
        "tooEarly": 0,
        "usual": dict.fromkeys(("p1", "p2", "p3", "p4")),
    }


def test_winners_by_what_they_sold_the_others_by_what_they_cost() -> None:
    out = cards(
        [
            ad("loser", 5000, 1, 50),
            ad("small-winner", 900, 10, 2700),
            ad("average-cheap", 200, 5, 250),
            ad("average-dear", 800, 2, 1000),
            ad("big-winner", 500, 30, 1500),
        ]
    )
    order = ["big-winner", "small-winner", "average-dear", "average-cheap", "loser"]
    assert [c["adId"] for c in out["cards"]] == order


def test_the_card_speaks_for_the_copy_most_was_spent_on() -> None:
    lead = ad("2", 300, 10, 900, tags={"hook_text": "Guests?"})
    other = ad("1", 100, 1, 90, thumbnailUrl="https://x/1.jpg", tags={"hook_text": "No"})
    [card] = cards([other, lead], {"1": "a", "2": "a"})["cards"]
    assert (card["adId"], card["tags"]["hook_text"]) == ("2", "Guests?")
    assert card["thumbnailUrl"] == "https://x/1.jpg", "a copy's picture when the lead has none"


def test_a_range_stays_a_range_beside_the_product_its_link_guesses() -> None:
    tags = {"product_handle": None, "product": "floral-cloth"}
    [card] = cards([ad("1", 200, 1, 210, tags=tags)])["cards"]
    assert card["tags"]["product_handle"] is None, "saving the box must not store the guess"
    assert card["tags"]["product"] == "floral-cloth"


def test_ads_without_a_name_are_not_copies_of_each_other() -> None:
    rows = [day("1"), day("2"), day("3", ad_name="CR9 | Quilt"), day("4", ad_name="CR9 | Quilt")]
    creatives = service._alone_when_nameless(creative_groups.creative_by_ad(rows))
    assert (creatives["1"], creatives["2"]) == ("1", "2")
    assert creatives["3"] == creatives["4"], "named copies are still one creative"


def test_why_leaves_out_what_nobody_knows() -> None:
    [card] = cards([ad("1", 200, 1, 210, tags={"print": "other", "offer": None})])["cards"]
    assert card["why"] == {"hook_type": "gift_idea"}
    assert card["tags"]["print"] == "other", "the edit box still gets the stored tag"


@pytest.mark.parametrize(
    ("tags", "checked", "tagged"),
    [
        ({"source": None}, False, False),
        ({"source": "claude"}, False, True),
        ({"source": "claude", "confirmed": True}, True, True),
        ({"source": "manual"}, True, True),
    ],
)
def test_a_card_says_who_the_tags_are_from(
    tags: dict[str, Any], checked: bool, tagged: bool
) -> None:
    [card] = cards([ad("1", 200, 1, 210, tags=tags)])["cards"]
    assert (card["checked"], card["tagged"]) == (checked, tagged)


def test_running_when_any_copy_was_shown_in_the_last_days() -> None:
    rows = [day("old", "2026-12-01"), day("new", "2026-12-20"), day("gone", "2026-12-16")]
    ads = [ad(i, 200, 1, 210) for i in ("old", "new", "gone")]
    out = winners.build(ads, rows, {"old": "a", "new": "a", "gone": "b"}, RULE)
    assert {c["name"]: c["running"] for c in out["cards"]} == {"Ad old": True, "Ad gone": False}


def videos(weak: tuple[int, ...]) -> dict[str, Any]:
    """Two copies of one video among ten ordinary ones that spent too little to be shown."""
    plain = [day(f"p{n}", left=(1000, 300 + n, 150, 90, 63)) for n in range(10)]
    ads = [ad("1", 200, 1, 210), ad("2", 200, 1, 210)]
    rows = [*plain, day("1", left=weak), day("2", left=weak)]
    creatives = {**{f"p{n}": f"p{n}" for n in range(10)}, "1": "v", "2": "v"}
    [card] = winners.build(ads, rows, creatives, RULE)["cards"]
    return card


def test_a_video_says_where_its_viewers_left() -> None:
    card = videos((10_000, 3000, 600, 360, 252))
    assert card["video"]["parts"]["p2"]["share"] == 20 and card["video"]["gap"]["part"] == "p2"
    assert card["video"]["parts"]["p1"]["level"] != "weak"


def test_copies_add_up_to_enough_viewers() -> None:
    assert videos((60, 20, 10, 6, 4))["video"]["parts"]["p1"]["share"] == 33.3
    assert videos((49, 20, 10, 6, 4))["video"] is None, "98 people together are too few"


def test_winners_and_video_hooks_compare_with_the_same_usual_video() -> None:
    rows = [day(f"p{n}", left=(1000, 300 + n, 150, 90, 63)) for n in range(10)]
    one_creative = {f"p{n}": "same" for n in range(10)}
    apart = {f"p{n}": f"p{n}" for n in range(10)}
    assert watch.by_creative(rows, one_creative)["usual"] == watch.by_creative(rows, apart)["usual"]


# ------------------------------------------------------------------------------ reading it
class Pages:
    """A table of `n` rows, given 1,000 at a time; `counted` False: it never says how many."""

    def __init__(self, n: int, counted: bool = True) -> None:
        self.n, self.counted = n, counted

    def select(
        self,
        table: str,
        params: Any = None,
        *,
        count: bool = False,
        offset: int = 0,
        limit: int = 1000,
    ) -> Page:
        rows = [{"n": i} for i in range(offset, min(self.n, offset + limit))]
        return Page(rows=rows, total=self.n if count and self.counted else None)


@pytest.mark.parametrize("n", [0, 1, 999, 1000, 1001, 5000, 5001])
@pytest.mark.parametrize("counted", [True, False])
def test_a_long_read_has_every_row_once_and_in_order(n: int, counted: bool) -> None:
    rows = service._every_page(Pages(n, counted), "ads_daily", [])
    assert [r["n"] for r in rows] == list(range(n))


def test_a_read_that_fails_beside_others_is_not_hidden() -> None:
    def fails() -> None:
        raise ValueError("no figures")

    with pytest.raises(ValueError, match="no figures"):
        service._side_by_side(lambda: 1, fails, lambda: 2)
    assert service._side_by_side(lambda: 1, lambda: 2) == [1, 2]


def saving_client(monkeypatch: pytest.MonkeyPatch) -> newdb.NewDbCreative:
    """Creative's own client, whose saves go nowhere."""
    for name in ("insert", "upsert", "update"):
        monkeypatch.setattr(SupabaseClient, name, lambda *_a, **_k: None)
    for name in ("insert_returning", "upsert_returning", "update_returning", "delete_returning"):
        empty: Any = {} if name == "insert_returning" else []
        monkeypatch.setattr(SupabaseClient, name, lambda *_a, _e=empty, **_k: _e)
    return newdb.NewDbCreative.__new__(newdb.NewDbCreative)


def test_every_kind_of_save_of_a_tag_is_counted(monkeypatch: pytest.MonkeyPatch) -> None:
    db = saving_client(monkeypatch)
    saves: list[Callable[[str], Any]] = [
        lambda t: db.insert(t, {}),
        lambda t: db.insert_returning(t, {}),
        lambda t: db.upsert(t, [{}], "ad_id"),
        lambda t: db.upsert_returning(t, [{}], "ad_id"),
        lambda t: db.update(t, [], {}),
        lambda t: db.update_returning(t, [], {}),
        lambda t: db.delete_returning(t, []),
    ]
    for save in saves:
        before = newdb.judging_saves()
        save("ad_tag")
        assert newdb.judging_saves() == before + 1
        save("version")
        assert newdb.judging_saves() == before + 1, "a brief's words change no card"


@pytest.mark.parametrize("table", ["ad_tag", "rule", "season", "product", "collection"])
def test_the_page_is_kept_until_an_ads_save_or_a_creative_save(
    monkeypatch: pytest.MonkeyPatch, table: str
) -> None:
    built: list[str] = []
    monkeypatch.setattr(
        service, "_build_winners", lambda b, *_: built.append(b) or {"n": len(built)}
    )
    assert [service.winners_page("ridhi")["n"] for _ in range(2)] == [1, 1]
    assert service.winners_page("cpc")["n"] == 2, "each brand has its own"
    saving_client(monkeypatch).upsert(table, [{}], "ad_id")
    assert [service.winners_page("ridhi")["n"] for _ in range(2)] == [3, 3]
    ads_data._changed()
    assert service.winners_page("ridhi")["n"] == 4


@pytest.mark.parametrize(
    ("value", "on"), [("", False), ("off", False), ("on", True), (" ON ", True)]
)
def test_the_switch_is_off_until_it_says_on(
    monkeypatch: pytest.MonkeyPatch, value: str, on: bool
) -> None:
    monkeypatch.setenv("CREATIVE_WINNERS", value)
    assert config.winners_on() is on


# --------------------------------------------------- a loser that sold well before (CREATIVE_FADED)
START = "2026-11-22"


def sold(ad_id: str, purchases: float, value: float, on: str = "2026-11-21") -> dict[str, Any]:
    return {
        "ad_id": ad_id,
        "day": on,
        "spend": 100.0,
        "purchases": purchases,
        "purchase_value": value,
    }


def lost(*ad_ids: str) -> dict[str, Any]:
    """The card of one losing creative with these copies."""
    return {"adId": ad_ids[0], "adIds": list(ad_ids), "verdict": "loser"}


def marks(history: list[dict[str, Any]], *cards_: dict[str, Any]) -> dict[str, Any]:
    return winners.faded(cards_ or (lost("1"),), history, START, RULE)


@pytest.mark.parametrize(
    ("purchases", "value", "faded"),
    [(10, 100, True), (9, 900, False), (10, 99, False), (0, 0, False)],
)
def test_faded_needs_ten_purchases_at_break_even(
    purchases: int, value: float, faded: bool
) -> None:
    expected = {"1": {"purchases": purchases, "roas": 1.0}} if faded else {}
    assert marks([sold("1", purchases, value)]) == expected


def test_only_the_days_before_the_chosen_dates_count() -> None:
    assert marks([sold("1", 12, 300, on=START)]) == {}
    assert marks([sold("1", 5, 300), sold("1", 5, 300, on=START)]) == {}
    assert marks([sold("1", 12, 300, on="2026-11-21")])["1"]["roas"] == 3.0


def test_what_every_copy_sold_before_is_added_up() -> None:
    history = [sold("old", 6, 150), sold("1", 5, 150), sold("other", 50, 900)]
    assert marks(history, lost("1", "old")) == {"1": {"purchases": 11, "roas": 1.5}}


def test_only_losers_fade_and_no_history_is_no_mark() -> None:
    average = {**lost("1"), "verdict": "average"}
    assert marks([sold("1", 50, 900)], average) == {}
    assert marks([]) == {}
    # The list of the ads themselves comes with the figures, without a day or an amount.
    assert marks([{"ad_id": "1", "ad_name": "Ad 1"}]) == {}
    free = {**sold("1", 50, 900), "spend": None}
    assert marks([free]) == {}, "no spend has no ROAS"


@pytest.fixture
def losing_page(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    from flowmerce.modules.creative import tracking

    page = {
        "brand": "ridhi",
        "source": "live",
        "from": START,
        "to": "2026-12-21",
        "rule": RULE,
        "cards": [lost("1", "copy"), {**lost("2"), "verdict": "winner"}, lost("3")],
        "asked": [],
    }

    def figures(brand: str, ad_ids: list[str]) -> list[dict[str, Any]]:
        page["asked"].append((brand, ad_ids))
        return [sold("copy", 20, 200), sold("3", 1, 5)]

    monkeypatch.setattr(service, "winners_page", lambda *_: page)
    monkeypatch.setattr(tracking, "_figures", figures)
    return page


def test_only_the_history_of_the_losers_is_read(losing_page: dict[str, Any]) -> None:
    assert service.faded_page("ridhi") == {
        "brand": "ridhi",
        "from": START,
        "to": "2026-12-21",
        "faded": {"1": {"purchases": 20, "roas": 2.0}},
    }
    assert losing_page["asked"] == [("ridhi", ["1", "3", "copy"])]


def test_sample_ads_and_a_page_without_losers_read_nothing(losing_page: dict[str, Any]) -> None:
    losing_page["source"] = "demo"
    assert service.faded_page("ridhi")["faded"] == {}
    losing_page.update(source="live", cards=[])
    assert service.faded_page("ridhi")["faded"] == {}
    assert losing_page["asked"] == []


def test_claude_hears_of_a_faded_ad_under_every_copy(
    monkeypatch: pytest.MonkeyPatch, losing_page: dict[str, Any]
) -> None:
    from flowmerce.modules.creative import tracking

    monkeypatch.setenv("CREATIVE_DEMO", "true")
    monkeypatch.setenv("CREATIVE_FADED", "on")
    known = {"purchases": 20, "roas": 2.0, "lead": "1"}
    assert service.creative_patterns("ridhi")["faded"] == {"1": known, "copy": known}
    assert "faded" not in service.creative_patterns("ridhi", 28), "the page does not wait for it"
    monkeypatch.setenv("CREATIVE_FADED", "")
    assert "faded" not in service.creative_patterns("ridhi")

    def fails(*_: Any) -> None:
        raise ValueError("no figures")

    monkeypatch.setenv("CREATIVE_FADED", "on")
    monkeypatch.setattr(tracking, "_figures", fails)
    assert service.creative_patterns("ridhi")["faded"] == {}, "Claude's work goes on without it"
    with pytest.raises(ValueError, match="no figures"):
        service.faded_page("ridhi")

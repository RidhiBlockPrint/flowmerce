"""Creative > Winners: keep, fix or stop remaking an ad (diagnosis.py; owner, 31 Dec 2026). Every
verdict at its edges and the order of the rows. Figures are made up; nothing reads a database."""

from __future__ import annotations

from typing import Any

import pytest

from flowmerce.modules.creative import diagnosis as d

USUAL = {"p1": 24.0, "p2": 50.0, "p3": 60.0, "p4": 70.0}


def viewers(**levels: str) -> dict[str, Any]:
    """A video's parts at the usual share, those named weak or strong away from it."""
    move = {"weak": 0.5, "normal": 1.0, "strong": 1.3}
    parts = {
        k: {"share": round(u * move[levels.get(k, "normal")], 1), "level": levels.get(k, "normal")}
        for k, u in USUAL.items()
    }
    return {"parts": parts, "gap": None}


def card(ad_id: str = "1", verdict: str = "loser", **more: Any) -> dict[str, Any]:
    """A judged card of Winners: a video everybody watches, clicks and buys from as usual."""
    click, buy = more.pop("click", "normal"), more.pop("buy", "normal")
    tags = {"category": "quilts", "hook_type": f"hook {ad_id}", "product": None}
    return {
        "adId": ad_id,
        "name": f"CR{ad_id}",
        "format": "video",
        "marketplace": None,
        "running": True,
        "verdict": verdict,
        "spend": 100.0,
        "purchases": 3,
        "video": viewers(),
        "measured": {
            "clicks": 100,
            "click": {"share": 1.0, "usual": 2.0, "level": click},
            "buy": {"share": 1.0, "usual": 2.0, "level": buy},
        },
        **more,
        "tags": tags | more.get("tags", {}),
    }


def fix(of: dict[str, Any], *others: dict[str, Any], faded: tuple[str, ...] = ()) -> dict[str, Any]:
    return d.fixes([of, *others], USUAL, faded)[of["adId"]]


def verdict(of: dict[str, Any], *others: dict[str, Any], faded: tuple[str, ...] = ()) -> str:
    return str(fix(of, *others, faded=faded)["verdict"])


def same_kind(n: int, verdict_: str = "loser", **more: Any) -> list[dict[str, Any]]:
    """n more ads of one kind (quilts, a gift hook)."""
    return [card(f"k{i}", verdict_, tags={"hook_type": "gift_idea"}, **more) for i in range(n)]


GIFT = {"hook_type": "gift_idea"}


# ---------------- each verdict ----------------
def test_a_winner_is_kept_whatever_is_weak() -> None:
    assert fix(card(verdict="winner", video=viewers(p1="weak"), buy="weak")) == {"verdict": d.KEEP}


def test_an_average_ad_without_a_weak_point_is_kept_and_a_loser_has_no_clear_reason() -> None:
    assert verdict(card(verdict="average")) == d.KEEP
    assert verdict(card(verdict="loser")) == d.NO_REASON


@pytest.mark.parametrize("result", ["average", "loser"])
@pytest.mark.parametrize(
    ("weak", "expected"),
    [("p1", d.FIX_OPENING), ("p2", d.FIX_LATER), ("p3", d.FIX_LATER), ("p4", d.FIX_LATER)],
)
def test_a_weak_quarter_is_the_thing_to_fix(result: str, weak: str, expected: str) -> None:
    found = fix(card(verdict=result, video=viewers(**{weak: "weak"})))
    assert (found["verdict"], found["point"]) == (expected, weak)
    assert found["lacking"] == {"share": USUAL[weak] / 2, "usual": USUAL[weak]}


def test_few_clicks_are_the_thing_to_fix() -> None:
    found = fix(card(click="weak"))
    assert (found["verdict"], found["point"]) == (d.FIX_CLICK, "click")
    assert found["lacking"] == {"share": 1.0, "usual": 2.0}


def test_the_earliest_weak_point_is_mended_first() -> None:
    both = card(video=viewers(p2="weak", p4="weak"), click="weak")
    assert fix(both)["point"] == "p2"
    assert fix(card(video=viewers(p1="weak", p2="weak")))["point"] == "p1"


@pytest.mark.parametrize("click", ["normal", "strong"])
def test_clicked_and_not_bought_is_not_the_ad(click: str) -> None:
    assert verdict(card(click=click, buy="weak", video=viewers(p1="weak"))) == d.NOT_THE_AD
    assert verdict(card(verdict="average", click=click, buy="weak")) == d.NOT_THE_AD


def test_not_the_ad_needs_a_known_click_rate_and_a_known_buying_rate() -> None:
    assert verdict(card(click="weak", buy="weak")) == d.FIX_CLICK
    assert verdict(card(click=None, buy="weak")) == d.NO_REASON
    assert verdict(card(click="normal", buy=None)) == d.NO_REASON


# ---------------- stop ----------------
def test_sold_nothing_with_two_weak_points_is_stopped() -> None:
    two = viewers(p1="weak", p3="weak")
    assert verdict(card(purchases=0, video=two)) == d.STOP
    assert fix(card(purchases=0, video=two))["kindLosses"] is None
    assert verdict(card(purchases=1, video=two)) == d.FIX_OPENING, "it sold one"
    assert verdict(card(purchases=0, video=viewers(p1="weak"))) == d.FIX_OPENING, "one weak point"
    assert verdict(card(purchases=0, video=viewers(p1="weak"), click="weak")) == d.STOP


def test_a_kind_loses_here_from_three_lost_ads() -> None:
    mine = card(tags=GIFT)
    assert verdict(mine, *same_kind(1)) == d.NO_REASON
    assert fix(mine, *same_kind(2)) == {"verdict": d.STOP, "kindLosses": 3}
    assert verdict(card(verdict="average", tags=GIFT), *same_kind(3)) == d.KEEP, "it did not lose"


def test_one_winner_or_one_faded_ad_shows_that_the_kind_can_sell() -> None:
    mine = card(tags=GIFT)
    assert verdict(mine, *same_kind(3), card("w", "winner", tags=GIFT)) == d.NO_REASON
    assert verdict(mine, *same_kind(3), faded=("k0",)) == d.NO_REASON
    assert verdict(mine, *same_kind(3), card("a", "average", tags=GIFT)) == d.STOP


def test_a_kind_is_the_format_the_category_and_the_hook() -> None:
    mine = card(tags=GIFT)
    assert verdict(mine, *same_kind(3, format="image")) == d.NO_REASON
    assert d.kind_of(card(tags={"hook_type": "other"})) is None
    assert d.kind_of(card(tags={"category": None})) is None
    unknown = [card(str(i), tags={"hook_type": None}) for i in range(5)]
    assert {f["verdict"] for f in d.fixes(unknown, USUAL).values()} == {d.NO_REASON}


# ---------------- faded, and ads that sell elsewhere ----------------
def test_a_faded_ad_comes_back_before_anything_else() -> None:
    worn = card(purchases=0, video=viewers(p1="weak", p2="weak"), buy="weak", tags=GIFT)
    found = fix(worn, *same_kind(3), faded=("1",))
    assert (found["verdict"], found["point"]) == (d.BRING_BACK, "p1")
    assert fix(card(), faded=("1",))["lacking"] is None, "nothing is weak: it is only worn out"
    static = fix(card(format="image", video=None), faded=("1",))
    assert (static["point"], static["changes"][0]) == ("click", "headline")


@pytest.mark.parametrize("shop", ["Amazon", "Etsy"])
def test_an_ad_that_sells_elsewhere_is_never_stopped_or_blamed(shop: str) -> None:
    sold_nothing = {"purchases": 0, "marketplace": shop}
    assert verdict(card(**sold_nothing, buy="weak")) == d.ELSEWHERE
    assert verdict(card(**sold_nothing, verdict="average")) == d.ELSEWHERE
    assert verdict(card(**sold_nothing, tags=GIFT), *same_kind(3)) == d.ELSEWHERE
    two = viewers(p1="weak", p2="weak")
    assert verdict(card(**sold_nothing, video=two)) == d.FIX_OPENING


def test_a_loss_elsewhere_is_not_a_loss_of_the_kind() -> None:
    assert verdict(card(tags=GIFT), *same_kind(5, marketplace="Amazon")) == d.NO_REASON


def test_a_video_too_few_people_watched_and_a_static_have_no_weak_part() -> None:
    assert verdict(card(video=None)) == d.NO_REASON
    few = {"parts": {"p1": {"share": 5.0, "level": "normal"}}, "gap": None}
    assert verdict(card(video=few)) == d.NO_REASON


# ---------------- the winner to learn from ----------------
def winner(ad_id: str, purchases: int = 20, **more: Any) -> dict[str, Any]:
    return card(ad_id, "winner", purchases=purchases, **more)


def lesson(of: dict[str, Any], *winners: dict[str, Any]) -> tuple[str, str] | None:
    found = fix(of, *winners)["learnFrom"]
    return (found["adId"], found["match"]) if found else None


def test_the_same_product_teaches_before_its_type_and_its_category() -> None:
    mine = card(video=viewers(p1="weak"), tags={"product": "rose", "product_type": "quilt"})
    category = winner("c", 90, video=viewers(p1="strong"))
    type_ = winner("t", 50, tags={"product_type": "quilt", "category": "bedding"})
    product = winner("p", 10, tags={"product": "rose", "category": "bedding"})
    assert lesson(mine, category, type_, product) == ("p", "product")
    assert lesson(mine, category, type_) == ("t", "product_type")
    assert lesson(mine, category) == ("c", "category")


def test_strong_where_this_ad_is_weak_comes_before_more_purchases() -> None:
    mine = card(video=viewers(p1="weak"))
    strong, seller = winner("s", 10, video=viewers(p1="strong")), winner("b", 99)
    assert lesson(mine, seller, strong) == ("s", "category")
    assert lesson(mine, winner("few", 10), seller) == ("b", "category")
    assert lesson(mine, winner("x", 99, video=viewers(p1="weak"))) is None, "weak there itself"


def test_only_a_winner_of_the_same_format_and_the_nearest_is_called_so() -> None:
    mine = card(video=viewers(p1="weak"))
    assert lesson(mine) is None
    assert lesson(mine, winner("i", format="image")) is None
    assert lesson(mine, winner("far", tags={"category": "bath"})) == ("far", "other")
    blank = card(video=viewers(p1="weak"), tags={"category": "other"})
    assert lesson(blank, winner("o", tags={"category": "other"})) == ("o", "other")


def test_how_the_winner_differs_and_what_to_try_first() -> None:
    flat = {"visual_style": "product_flatlay", "offer": "no_offer", "hook_type": None}
    mine = card(format="image", video=None, click="weak", tags=flat)
    room = {"visual_style": "lifestyle_room", "offer": "no_offer", "hook_type": "gift_idea"}
    found = fix(mine, winner("w", format="image", video=None, tags=room))
    assert found["differs"] == [
        {"what": "visual_style", "this": "product_flatlay", "winner": "lifestyle_room"}
    ]
    assert found["changes"] == ["lifestyle", "headline", "carousel"]
    assert fix(mine)["changes"][0] == "headline"
    pair = (mine, winner("w", format="image", video=None, tags=room))
    faded = d.fixes(pair, USUAL, (mine["adId"],))[mine["adId"]]
    assert (faded["verdict"], faded["changes"][0]) == ("bring_back", "headline"), "the same ad"
    far = fix(mine, winner("w", format="image", video=None, tags=room | {"category": "bath"}))
    assert far["differs"] == [], "a winner of another product says nothing about the look"


def test_every_change_is_a_version_the_briefs_know() -> None:
    from flowmerce.modules.creative import version_briefs as v

    video = {x["type"] for x in v.VIDEO_VERSIONS}
    assert {*d.OPENING_CHANGES, *d.LATER_CHANGES, *d.VIDEO_CLICK_CHANGES} <= video
    assert set(d.STATIC_CHANGES) <= {x["type"] for x in v.STATIC_VERSIONS}


# ---------------- clicks and buying ----------------
def row(ad_id: str, clicks: float, sales: float = 0, **more: Any) -> dict[str, Any]:
    return {
        "ad_id": ad_id,
        "ad_format": "image",
        "impressions": 10_000,
        "link_clicks": clicks,
        "purchases": sales,
        **more,
    }


def store(n: int = 8) -> list[dict[str, Any]]:
    """n statics with 100 to 170 clicks that each sell to 10 in 100 of them or more."""
    return [row(f"s{i}", 100 + 10 * i, 10 + 2 * i) for i in range(n)]


def level_of(rows: list[dict[str, Any]], *mine: str) -> tuple[Any, Any]:
    usual = d.usual_rates(rows, ())
    found = d.measured(rows, dict.fromkeys(mine, "one creative"), usual)["one creative"]
    return found["click"]["level"], found["buy"]["level"]


def test_eight_ads_of_the_format_make_a_usual() -> None:
    assert level_of([*store(7), row("me", 10)], "me")[0] == "weak", "with this one there are 8"
    assert level_of([*store(6), row("me", 10)], "me")[0] is None
    assert level_of([*store(8), row("me", 10, ad_format="video")], "me")[0] is None


@pytest.mark.parametrize(("clicks", "level"), [(20, "normal"), (500, "weak")])
def test_few_sales_are_weak_only_when_chance_does_not_explain_them(
    monkeypatch: pytest.MonkeyPatch, clicks: int, level: str
) -> None:
    # The usual here is about 3 sales in 100 clicks: with 20 clicks nothing sold is only luck.
    monkeypatch.setattr(d.creators, "MIN_CLICKS", 1)
    rows = [*(row(f"s{i}", 1000, 24 + 2 * i) for i in range(8)), row("me", clicks)]
    assert level_of(rows, "me")[1] == level


def test_the_line_chance_explains_is_the_viewers_one() -> None:
    usual = {"low": 2.0, "mid": 3.0, "high": 4.0}
    # 1.64 standard errors: nothing sold is weak from 87 clicks when 3 in 100 is usual.
    assert d._bought(0.0, 86, usual)["level"] == "normal"
    assert d._bought(0.0, 88, usual)["level"] == "weak"
    assert d._bought(2.5, 10**6, usual)["level"] == "normal", "not in the lowest quarter"


@pytest.mark.parametrize(("clicks", "level"), [(29, None), (30, "weak")])
def test_buying_is_judged_from_thirty_clicks(clicks: int, level: str | None) -> None:
    assert level_of([*store(), row("me", clicks)], "me")[1] == level


def test_copies_are_measured_together() -> None:
    rows = [*store(), row("a", 20), row("b", 20)]
    assert level_of(rows, "a")[1] is None
    assert level_of(rows, "a", "b")[1] == "weak"


def test_an_ad_nobody_saw_has_no_rate_and_no_level() -> None:
    assert level_of([*store(), row("me", 0, impressions=0)], "me") == (None, None)


def test_selling_nothing_is_not_low_where_selling_nothing_is_usual() -> None:
    rows = [row(f"s{i}", 100, 0) for i in range(9)]
    assert level_of(rows, "s1")[1] == "normal"


def test_ads_that_sell_elsewhere_do_not_pull_the_usual_buying_rate_down() -> None:
    rows = [*store(), *(row(f"amazon{i}", 100, 0) for i in range(8))]
    elsewhere = {f"amazon{i}" for i in range(8)}
    with_them, without = d.usual_rates(rows, ()), d.usual_rates(rows, elsewhere)
    assert without["image"]["buy"]["mid"] > with_them["image"]["buy"]["mid"]
    assert without["image"]["click"] == with_them["image"]["click"]


# ---------------- the ads worth fixing ----------------
def fixed(*cards: dict[str, Any], faded: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    found = d.fixes(cards, USUAL, faded)
    return [{**c, "adIds": [c["adId"]], "fix": found[c["adId"]]} for c in cards]


def test_running_ads_are_fixed_first_then_those_more_was_spent_on() -> None:
    weak = {"video": viewers(p1="weak")}
    cards = fixed(
        card("off", spend=900.0, running=False, **weak),
        card("small", spend=100.0, **weak),
        card("big", spend=500.0, **weak),
        card("fine", spend=999.0),
        winner("won"),
    )
    assert [c["adId"] for c in d.most_urgent(cards)] == ["big", "small", "off"]


def test_the_weekly_plan_hears_what_is_lacking_and_who_does_it_better() -> None:
    mine, better = card(video=viewers(p1="weak")), winner("w", video=viewers(p1="strong"))
    (told,) = d.told(fixed(mine, better))
    assert (told["adId"], told["adIds"]) == ("1", ["1"])
    assert told["text"] == (
        "Lacking: the opening. 12.0% of viewers stay through it, 24.0% is usual here. Learn from "
        'the winning ad "CRw" (31.2% there). Change one thing first: a new opening shot'
    )
    (click,) = d.told(fixed(card(click="weak")))
    assert click["text"].startswith("Lacking: the click. 1.0% of the people shown it click, 2.0%")


def test_the_weekly_plan_hears_of_eight_and_of_no_faded_ad() -> None:
    many = [card(str(i), video=viewers(p1="weak")) for i in range(9)]
    assert len(d.told(fixed(*many))) == 8
    assert d.told(fixed(many[0], faded=("0",))) == [], "told as a faded ad already"


def test_every_first_change_has_words() -> None:
    first = {c[0] for c in (d.OPENING_CHANGES, d.LATER_CHANGES, d.VIDEO_CLICK_CHANGES)}
    assert first | {"headline", "lifestyle"} == set(d.CHANGE_WORDS)


def test_a_quarter_is_named_with_its_seconds_when_the_length_is_known() -> None:
    assert d.quarter("p3", 20) == "10–15 sec: the middle (50-75% of the video)"
    assert d.quarter("p4", None) == "the ending (75-95% of the video)"

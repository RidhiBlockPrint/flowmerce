"""New lines for a Google ad's weak ones (modules/creative/google_words.py; owner, 31 Dec 2026):
which lines are kept, which may not be copied and why, and what is never paid for twice. A made-up
Claude answers; nothing is sent and nothing is stored outside the test."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from flowmerce.modules.ads.service import NotReadyError
from flowmerce.modules.creative import agent_budget, generate, google_words, version_words, versions
from flowmerce.modules.creative.service import InputError
from flowmerce.modules.seo.integrations import claude
from flowmerce.modules.seo.services import ai_budget
from flowmerce.modules.seo.util import HttpError

SETTING = "creative_google_lines:ridhi"


def line(words: str, verdict: str | None = "less", kind: str = "Headline", longest: int = 30):  # type: ignore[no-untyped-def]
    return {"id": words, "kind": kind, "longest": longest, "words": words, "verdict": verdict}


def an_ad(*lines: dict[str, Any], ad_id: str = "7") -> dict[str, Any]:
    return {"id": ad_id, "name": f"Ad {ad_id}", "campaign": "Round", "lines": list(lines)}


def _meta_not_read_yet(_brand: str) -> date:
    raise NotReadyError("not_ready", "The first read of the Meta ad account has not finished yet.")


class Desk:
    """The made-up Claude, the saved lines, the offer, and what was asked and recorded."""

    def __init__(self) -> None:
        self.answers: list[Any] = []
        self.asked: list[tuple[str, str]] = []
        self.recorded: list[tuple[str, str]] = []
        self.saved: dict[str, Any] = {}
        self.offer: str | None = None
        self.confirmed: frozenset[str] = frozenset()

    def ask(self, system: str, prompt: str, *_: Any, **__: Any) -> tuple[dict[str, Any], str]:
        self.asked.append((system, prompt))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return {"lines": [{"number": n, "words": w} for n, w in answer.items()]}, "model"

    def shown(self, *ads: dict[str, Any]) -> list[dict[str, Any]]:
        return google_words.with_choices("ridhi", list(ads))

    def write(self, *ads: dict[str, Any]) -> list[dict[str, Any]]:
        """Press the first ad's button; the ads as the page shows them afterwards."""
        now = self.shown(*ads)
        google_words.write("ridhi", now[0], now)
        return self.shown(*ads)


@pytest.fixture
def desk(monkeypatch: pytest.MonkeyPatch) -> Desk:
    d = Desk()
    monkeypatch.setattr(claude, "_structured", d.ask)
    monkeypatch.setattr(claude, "configured", lambda: True)
    monkeypatch.setattr(claude, "take_usage", lambda: {})
    monkeypatch.setattr(
        ai_budget, "record", lambda _u, brand, kind: d.recorded.append((brand, kind))
    )
    monkeypatch.setattr(ai_budget, "check", lambda _kind: None)
    monkeypatch.setattr(agent_budget, "spent", lambda *_a, **_k: 0.0)
    monkeypatch.setattr(generate, "_read", lambda key: d.saved.get(key, {}))
    monkeypatch.setattr(generate, "_write", lambda key, value: d.saved.update({key: value}))
    monkeypatch.setattr(google_words, "_today", lambda: date(2027, 1, 12))
    monkeypatch.setattr(versions, "_today", _meta_not_read_yet)
    monkeypatch.setattr(versions, "_live_offer_quietly", lambda _brand: d.offer)
    monkeypatch.setattr(versions, "_confirmed_claims", lambda _brand: d.confirmed)
    return d


def choices(ad: dict[str, Any], n: int = 0) -> list[str]:
    return [c["words"] for c in ad["lines"][n]["choices"]]


# ------------------------------------------------------------------ which lines are kept
def test_a_line_longer_than_google_takes_is_thrown_away(desk: Desk) -> None:
    desk.answers = [{1: ["x" * 31, "y" * 30, "Printed by Hand in Jaipur"]}]
    ad = desk.write(an_ad(line("Old line")))[0]
    assert choices(ad) == ["y" * 30, "Printed by Hand in Jaipur"]


def test_a_description_may_be_longer_than_a_headline(desk: Desk) -> None:
    desk.answers = [{1: ["z" * 90, "z" * 91]}]
    ad = desk.write(an_ad(line("Old text", kind="Description", longest=90)))[0]
    assert choices(ad) == ["z" * 90]


def test_a_line_the_ad_already_has_is_thrown_away(desk: Desk) -> None:
    desk.answers = [{1: ["round  TABLECLOTHS.", "New Prints", "new prints", " "]}]
    ad = desk.write(an_ad(line("Old line"), line("Round Tablecloths", "best")))[0]
    assert choices(ad) == ["New Prints"]


def test_two_choices_are_kept_those_that_may_be_used_first(desk: Desk) -> None:
    desk.answers = [{1: ["Only $19 Today", "Soft Cotton Cloths", "Block Print Rounds", "Fourth"]}]
    ad = desk.write(an_ad(line("Old line")))[0]
    assert choices(ad) == ["Soft Cotton Cloths", "Block Print Rounds"]


def test_an_answer_for_a_line_nobody_asked_about_is_ignored(desk: Desk) -> None:
    desk.answers = [{1: ["First"], 2: ["Second"], 3: ["Third"], 0: ["Zero"]}]
    ad = desk.write(an_ad(line("a"), line("fine", None), line("b", "hardly")))[0]
    assert choices(ad) == ["First"] and choices(ad, 2) == ["Second"]
    assert "choices" not in ad["lines"][1]


# ------------------------------------------------------------------ what may be copied
@pytest.mark.parametrize(
    ("words", "offer", "why"),
    [
        ("Free Shipping on Rounds", None, "free shipping"),
        ("38% Off Round Cloths", None, "38% is not in the live offer"),
        ("Save 38 percent", "25% off", "38% is not in the live offer"),
        ("Tablecloths from $49", "Now $59", "$49 is not in the live offer"),
        ("Black Friday Tablecloths", None, "Black Friday"),
        ("Round Tablecloth Sale", None, "no live offer is saved"),
        ("Special Offer on Rounds", None, "no live offer is saved"),
        ("Save Big on Tablecloths", None, "no live offer is saved"),
        ("Holiday Savings Are Here", None, "no live offer is saved"),
        ("Half Off Round Tablecloths", None, "Half Off"),
        ("Half-Price Quilts", "25% off quilts", "Half-Price"),
        ("Twenty Percent Off", None, "Twenty Percent"),
        ("Thirty-Five Percent Off", "25% off", "Thirty-Five Percent"),
        ("100% Off Tablecloths", None, "100% is not in the live offer"),
        ("Buy One Get One Free", None, "Buy One Get"),
        ("Buy 2, Get 1 on Napkins", "25% off", "Buy 2, Get"),
        ("Free Gift With Every Order", None, "Free"),
        ("Block Prints Delivered Free", None, "Free"),
        ("Limited Time Offer", "25% off", "Limited Time"),
        ("Use Code SAVE20", "25% off", "Code"),
        ("Use Code SAVE50", "Save with code SAVE20", "Code SAVE50"),
        ("2 for 1 Napkins", None, "2 for 1"),
        ("USD 49 Tablecloths", None, "$49 is not in the live offer"),
        ("Rounds Under 50 Dollars", None, "$50 is not in the live offer"),
        ("Rounds at $49.50", "Now $49", "$49.50 is not in the live offer"),
    ],
)
def test_a_line_that_may_not_be_said_names_its_problem(
    desk: Desk, words: str, offer: str | None, why: str
) -> None:
    desk.offer = offer
    desk.answers = [{1: [words]}]
    ad = desk.write(an_ad(line("Old line")))[0]
    assert why in " ".join(ad["lines"][0]["choices"][0]["problems"])
    assert ad["lines"][0]["needsWords"] is True, "nothing to copy yet"


@pytest.mark.parametrize(
    ("words", "offer"),
    [
        ("38% Off Round Cloths", "38% off tablecloths"),
        ("Tablecloths from $1,059", "Sets now $1059.00"),
        ("Tablecloth Sale On Now", "38% off tablecloths"),
        ("100% Cotton Tablecloths", None),
        ("100% Pure Cotton Rounds", None),
        ("Buy 2, Get 1 Free Napkins", "Buy 2 get 1 free on napkins"),
        ("Half-Price Quilts", "Quilts half price"),
        ("Use Code SAVE20", "Save with code SAVE20"),
        ("Lint-Free Cotton Napkins", None),
    ],
)
def test_the_live_offer_and_the_cotton_may_be_said(
    desk: Desk, words: str, offer: str | None
) -> None:
    desk.offer = offer
    desk.answers = [{1: [words]}]
    line_now = desk.write(an_ad(line("Old line")))[0]["lines"][0]
    assert line_now["choices"] == [{"words": words, "problems": []}]
    assert line_now["needsWords"] is False


def test_a_claim_the_owner_confirmed_may_be_said(desk: Desk) -> None:
    desk.confirmed = frozenset({"free_shipping"})
    desk.answers = [{1: ["Free Shipping on Rounds"]}]
    assert desk.write(an_ad(line("Old line")))[0]["lines"][0]["choices"][0]["problems"] == []


def test_a_saved_line_may_not_be_copied_once_its_offer_has_ended(desk: Desk) -> None:
    ad, desk.offer = an_ad(line("Old line")), "38% off"
    desk.answers = [{1: ["38% Off Round Cloths"]}]
    assert desk.write(ad)[0]["lines"][0]["needsWords"] is False
    desk.offer = None
    assert desk.shown(ad)[0]["lines"][0]["needsWords"] is True


# ------------------------------------------------------------------ what Claude is asked
def test_claude_is_given_the_ad_the_offer_and_only_the_weak_lines_to_replace(desk: Desk) -> None:
    desk.offer = "25% off quilts"
    desk.answers = [{1: ["New"]}]
    desk.write(an_ad(line("Old line"), line("Loved line", "best"), line("Plain line", None)))
    system, prompt = desk.asked[0]
    assert "Headline [sells best]: Loved line" in prompt and "- Headline: Plain line" in prompt
    assert "Live offer: 25% off quilts." in prompt
    assert "1. Headline, at most 30 characters: Old line" in prompt and "\n2. " not in prompt
    assert "Free shipping" in system.split("Never write any of these")[1]


# ------------------------------------------------------------------ nothing is paid for twice
def test_a_line_with_a_choice_is_not_asked_for_again(desk: Desk) -> None:
    ad = an_ad(line("a"), line("b"))
    desk.answers = [{1: ["For a"]}, {1: ["For b"]}]
    desk.write(ad)
    after = desk.write(ad)[0]
    assert "characters: a" not in desk.asked[1][1] and "characters: b" in desk.asked[1][1]
    assert (choices(after), choices(after, 1)) == (["For a"], ["For b"])
    with pytest.raises(InputError, match="has new lines already"):
        desk.write(ad)
    assert len(desk.asked) == 2


def test_a_press_from_a_page_read_before_the_lines_came_pays_nothing(desk: Desk) -> None:
    seen_by_both = desk.shown(an_ad(line("Old line")))
    desk.answers = [{1: ["New"]}, {1: ["Paid twice"]}]
    google_words.write("ridhi", seen_by_both[0], seen_by_both)
    with pytest.raises(InputError, match="has new lines already"):
        google_words.write("ridhi", seen_by_both[0], seen_by_both)
    assert len(desk.asked) == 1


def test_a_line_offered_for_another_weak_line_of_the_ad_is_not_offered_again(desk: Desk) -> None:
    ad = an_ad(line("a"), line("b"))
    desk.answers = [{1: ["For a"]}, {1: ["For a", "For b"]}]
    desk.write(ad)
    assert choices(desk.write(ad)[0], 1) == ["For b"]


def test_a_second_press_while_claude_writes_is_refused(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    ad = an_ad(line("Old line"))

    def pressed_again(*_: Any, **__: Any) -> tuple[dict[str, Any], str]:
        with pytest.raises(InputError, match="writing these lines already"):
            desk.write(ad)
        return {"lines": [{"number": 1, "words": ["New"]}]}, "model"

    monkeypatch.setattr(claude, "_structured", pressed_again)
    assert choices(desk.write(ad)[0]) == ["New"]


def test_another_ads_lines_stay_and_those_that_left_the_ads_go(desk: Desk) -> None:
    desk.saved[SETTING] = {"lines": {"8|Headline|old": ["Kept"], "8|Headline|gone": ["Dropped"]}}
    desk.answers = [{1: ["New"]}]
    ads = desk.write(an_ad(line("Old line")), an_ad(line("old", None), ad_id="8"))
    assert choices(ads[0]) == ["New"]
    assert set(desk.saved[SETTING]["lines"]) == {"7|Headline|Old line", "8|Headline|old"}


def test_an_answer_without_one_usable_line_saves_nothing_and_can_be_pressed_again(
    desk: Desk,
) -> None:
    ad = an_ad(line("Old line"))
    desk.answers = [{1: ["x" * 31]}, {1: ["New"]}]
    with pytest.raises(HttpError, match="nothing was saved"):
        desk.write(ad)
    assert desk.saved == {}
    assert choices(desk.write(ad)[0]) == ["New"]


# ------------------------------------------------------------------ the money
def test_a_call_is_recorded_with_the_brief_words_even_when_it_fails(desk: Desk) -> None:
    desk.answers = [HttpError(502, "Claude is overloaded.", "claude_error")]
    with pytest.raises(HttpError, match="overloaded"):
        desk.write(an_ad(line("Old line")))
    assert desk.recorded == [("ridhi", version_words.WORDS_KIND)]


def test_nothing_is_asked_once_the_weeks_limit_is_used(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent_budget, "spent", lambda *_a, **_k: 3.0)
    with pytest.raises(HttpError) as refused:
        desk.write(an_ad(line("Old line")))
    assert refused.value.status == 429 and desk.asked == []
    assert "$3.00 of $3.00" in str(refused.value)
    assert google_words.allowance("ridhi") == {"ready": True, "weekUsd": 3.0, "limitUsd": 3.0}


def test_without_a_key_nothing_is_asked(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claude, "configured", lambda: False)
    with pytest.raises(HttpError, match="ANTHROPIC_API_KEY"):
        desk.write(an_ad(line("Old line")))
    assert desk.asked == []

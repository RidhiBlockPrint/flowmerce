"""The sources of fresh ideas (CREATIVE_FRESH_IDEAS): when an occasion may be briefed, which
products sell most, what is left out when it cannot be read. No network and no database."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from flowmerce.modules.creative import fresh_facts, products, trend_study
from flowmerce.modules.seo.services import calendar_plan

EASTER = date(2027, 3, 28)
NOW = datetime(2027, 3, 2, 12, tzinfo=UTC)  # Easter is the one occasion in its window
SEASONS = [
    {"season": "spring", "start": "03-01", "end": "05-31"},
    {"season": "holiday", "start": "01-15", "end": "03-31"},
]
LISTING = [
    {"handle": "runner", "title": "Blue Runner", "season_fit": "all_season", "source": "ai"},
    {"handle": "quilt", "title": "Rose Quilt", "season_fit": "spring", "source": "ai"},
    {"handle": "cloth", "title": "Fig Cloth", "season_fit": "fall", "source": "ai"},
]


def sold(handle: str | None, units: int) -> dict[str, Any]:
    return {"handle": handle, "title": f"Sold {handle}", "units": units, "orders": 1}


def told_on(day: date, name: str = "Easter") -> list[str]:
    """What is said on a day about the built-in occasions, of those with this name."""
    events = calendar_plan.builtin_events(day.year)
    return [t for t in fresh_facts.occasions(events, day) if t.startswith(name)]


# --------------------------------------------------------------------------------------- occasions
@pytest.mark.parametrize(
    ("before", "offered"),
    [(36, False), (35, True), (34, True), (21, True), (20, False), (1, False), (0, False)],
)
def test_an_occasion_is_offered_only_while_its_ad_can_be_briefed_and_live_in_time(
    before: int, offered: bool
) -> None:
    assert bool(told_on(EASTER - timedelta(days=before))) is offered


def test_a_past_occasion_is_not_offered() -> None:
    assert not told_on(EASTER + timedelta(days=25))


@pytest.mark.parametrize(
    ("name", "day"), [("Christmas", date(2027, 12, 25)), ("Black Friday", date(2027, 11, 26))]
)
def test_christmas_and_black_friday_keep_the_same_window(name: str, day: date) -> None:
    days = [n for n in range(60) if told_on(day - timedelta(days=n), name)]
    assert days == list(range(21, 36))


def test_an_occasion_says_its_day_and_the_day_its_ad_is_live() -> None:
    [text] = told_on(date(2027, 2, 28))  # the last day of a month
    assert text == (
        "Easter is on 28 Mar 2027: the ad is live by 07 Mar 2027. "
        "Good for: Easter brunch tables, pastel and floral linens."
    )


def test_a_team_occasion_without_a_note_is_told_on_one_line() -> None:
    event = {"name": "Block\nprint day", "date": "2027-03-28", "note": ""}
    [text] = fresh_facts.occasions([event], date(2027, 3, 1))
    assert text == "Block print day is on 28 Mar 2027: the ad is live by 07 Mar 2027."


# ------------------------------------------------------------------------------------ best-sellers
def test_best_sellers_are_products_the_store_still_has_with_the_units_before() -> None:
    now_sold = [sold(None, 90), sold("gone", 80), sold("cloth", 34), sold("runner", 9)]
    found = fresh_facts.best_sellers(now_sold, [sold("cloth", 21)], LISTING)
    assert [(s["title"], s["units"], s["before"]) for s in found] == [
        ("Fig Cloth", 34, 21),
        ("Blue Runner", 9, None),
    ]
    assert fresh_facts.best_sellers([], [], LISTING) == []
    assert fresh_facts.best_sellers([sold("cloth", 0)], [], LISTING) == []


def test_at_most_five_best_sellers_are_told() -> None:
    many = [{"handle": f"p{n}", "title": f"P{n}"} for n in range(8)]
    assert len(fresh_facts.best_sellers([sold(p["handle"], 5) for p in many], [], many)) == 5


def test_a_best_seller_never_claims_more_than_the_tags_say() -> None:
    seller = {"handle": "cloth", "title": "Fig Cloth", "units": 34, "before": 21}
    ads = [{"tags": {"product_handle": h}} for h in ("cloth", "quilt", "cloth")] + [{"tags": None}]
    patterns = {"from": "2027-01-28", "to": "2027-02-24", "ads": ads}
    told = fresh_facts.seller_text(seller, patterns)
    assert "34 units in the last 28 days, 21 in the 28 days before." in told
    assert told.endswith("2 ads shown from 28 Jan 2027 to 24 Feb 2027 are tagged with it.")
    one = fresh_facts.seller_text(seller, {**patterns, "ads": ads[:2]})
    assert one.endswith("1 ad shown from 28 Jan 2027 to 24 Feb 2027 is tagged with it.")
    none = fresh_facts.seller_text(seller | {"before": None}, {**patterns, "ads": []})
    assert none.endswith("No ad shown from 28 Jan 2027 to 24 Feb 2027 is tagged with it.")
    assert "before" not in none
    assert "ad" not in fresh_facts.seller_text(seller, None).split("days before.")[1]


def test_products_to_show_start_with_the_best_sellers_then_the_season() -> None:
    first = fresh_facts.products_first(LISTING, ["cloth"], "spring")
    assert [p["handle"] for p in first] == ["cloth", "quilt", "runner"]
    assert [p["handle"] for p in LISTING] == ["runner", "quilt", "cloth"], "the list is not changed"


# -------------------------------------------------------------------------------------- all of it
class Database:
    """The store's row and the database's count of units sold, with what was asked."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []

    def select(self, table: str, params: Any, limit: int) -> Any:
        assert table == "store"
        return SimpleNamespace(rows=[{"id": "s1", "timezone": "America/New_York"}])

    def rpc(self, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        assert (name, args["p_store"]) == ("ig_best_sellers", "s1")
        self.asked.append((args["p_first"], args["p_last"]))
        return [sold("cloth", 34 if len(self.asked) == 1 else 21)]


@pytest.fixture
def database(monkeypatch: pytest.MonkeyPatch) -> Database:
    found = Database()
    monkeypatch.setattr(products, "client", lambda: found)
    monkeypatch.setattr(calendar_plan, "_custom", lambda brand: [])  # the team's own occasions
    return found


def test_every_source_is_numbered_and_the_holiday_season_is_left_to_its_occasions(
    database: Database,
) -> None:
    given = fresh_facts.gather("ridhi", NOW, SEASONS, LISTING, None)
    assert [(s["id"], s["kind"]) for s in given.sources] == [
        ("S1", "occasion"),
        ("S2", "best_seller"),
        ("S3", "season"),
    ]
    assert "Easter" in given.sources[0]["text"] and "Fig Cloth" in given.sources[1]["text"]
    assert "spring" in given.sources[2]["text"]
    assert [p["handle"] for p in given.products] == ["cloth", "quilt", "runner"]
    assert given.kept()["catalogue"] == 3 and given.left_out == []


def test_units_are_counted_on_whole_days_of_the_store(database: Database) -> None:
    just_after_midnight_utc = datetime(2027, 3, 1, 1, tzinfo=UTC)  # still 28 February in New York
    fresh_facts.gather("ridhi", just_after_midnight_utc, [], LISTING, None)
    assert database.asked == [("2027-01-31", "2027-02-27"), ("2027-01-03", "2027-01-30")]


FINDING = {
    "kind": "trend",
    "text": "Current in US homes: Weeknight tables.",
    "link": {"url": "https://homes.example/a", "site": "homes.example", "quote": "lay a cloth"},
}


def test_the_findings_of_the_month_come_last_with_their_link(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(trend_study, "told", lambda today: ([FINDING], "Half a study."))
    usual = ["occasion", "best_seller", "season"]
    monkeypatch.setenv("CREATIVE_TREND_STUDY", "on")
    off = fresh_facts.gather("ridhi", NOW, SEASONS, LISTING, None)
    assert [s["kind"] for s in off.sources] == usual and off.left_out == [], "needs fresh ideas"
    monkeypatch.setenv("CREATIVE_FRESH_IDEAS", "on")
    given = fresh_facts.gather("ridhi", NOW, SEASONS, LISTING, None)
    assert [s["kind"] for s in given.sources[:-1]] == usual
    assert given.sources[-1] == {"id": "S4", **FINDING}
    assert given.left_out == ["Half a study."]

    def broken(today: date) -> Any:
        raise RuntimeError("no record")

    monkeypatch.setattr(trend_study, "told", broken)
    given = fresh_facts.gather("ridhi", NOW, SEASONS, LISTING, None)
    assert [s["kind"] for s in given.sources] == usual
    assert given.left_out == ["The study of outside trends could not be read."]


def test_a_source_that_cannot_be_read_is_left_out_and_named(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*a: Any, **k: Any) -> Any:
        raise RuntimeError("down")

    monkeypatch.setattr(database, "rpc", broken)
    given = fresh_facts.gather("ridhi", NOW, SEASONS, LISTING, None)
    assert [s["kind"] for s in given.sources] == ["occasion", "season"]
    assert given.left_out == ["The best-seller count could not be read."]
    monkeypatch.setattr(calendar_plan, "events_between", broken)
    given = fresh_facts.gather("ridhi", NOW, [], [], None)
    assert given.sources == [] and len(given.left_out) == 2


def test_the_pack_is_given_what_is_left_when_the_products_cannot_be_read(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(brand: str) -> Any:
        raise RuntimeError("down")

    monkeypatch.setattr(products, "listing", broken)
    monkeypatch.setattr("flowmerce.modules.creative.service.rules", lambda b: {"seasons": SEASONS})
    given = fresh_facts.for_pack("ridhi", None)
    assert "The product list could not be read." in given.left_out
    assert given.products == [] and not any(s["kind"] == "best_seller" for s in given.sources)

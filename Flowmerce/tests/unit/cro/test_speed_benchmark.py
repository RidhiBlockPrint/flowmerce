"""CRO > Site health, "Us against the benchmark" (cro/speed_benchmark.py): the best competitor, our
place, how many figures are good and which to fix first. No database and no Google: the figures are
test inputs."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import service
from flowmerce.modules.cro import speed_benchmark as bench
from flowmerce.modules.shipping.supabase import SupabaseError

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


def report(**p75: float | None) -> dict[str, Any]:
    """Our stored visitor report for one device."""
    return {
        "status": "ok",
        "period": {"from": "2026-11-18", "to": "2026-12-15"},
        **{m: {"p75": v, "good_share": 80.0} for m, v in p75.items() if v is not None},
    }


def rival(
    name: str,
    phone: tuple[float | None, float | None, float | None] = (None, None, None),
    desktop: tuple[float | None, float | None, float | None] = (None, None, None),
    to: str | None = "2026-12-12",
) -> dict[str, Any]:
    def three(v: tuple[float | None, ...]) -> dict[str, float | None]:
        return dict(zip(("lcp", "inp", "cls"), v, strict=True))

    return {"name": name, "to": to, "phone": three(phone), "desktop": three(desktop)}


GOOD = {"lcp": 1300, "inp": 150, "cls": 0.01, "fcp": 1000, "ttfb": 430}


def row(got: dict[str, Any] | None, device: str, key: str) -> dict[str, Any]:
    assert got is not None
    (found,) = [r for r in got["rows"] if (r["device"], r["key"]) == (device, key)]
    return dict(found)


def test_ridhis_real_figures_of_18_dec_2026() -> None:
    field = {
        "mobile": report(lcp=1300, inp=228, cls=0.01, fcp=1028, ttfb=430),
        "desktop": report(lcp=1203, inp=137, cls=0.03, fcp=844, ttfb=321),
    }
    theirs = [
        rival("Heather Taylor Home", (962, 108, 0.01), (941, 78, 0.46)),
        rival("John Robshaw", (1134, 121, 0), (883, 78, 0.06)),
        rival("Les Indiennes", (2876, None, 0), (2334, 45, 0.07)),
        rival("Pomegranate", (890, 179, 0.01), (1145, 120, 0.03)),
        rival("Saffron Marigold", (1067, 97, 0), (1061, 61, 0.24)),
    ]
    got = bench.compare(field, theirs)
    assert got is not None
    assert (got["good"], got["of"]) == (5, 6)
    assert got["fix"] == {"device": "mobile", "key": "inp"}
    tap = row(got, "mobile", "inp")
    assert (tap["us"], tap["rating"], tap["best"]) == (228, "needs_improvement", 97)
    assert (tap["best_names"], tap["place"], tap["place_of"]) == (["Saffron Marigold"], 5, 5)
    shows = row(got, "mobile", "lcp")
    assert (shows["place"], shows["place_of"], shows["best"]) == (5, 6, 890)
    computer = row(got, "desktop", "lcp")  # desktop is set beside desktop, never beside phones
    assert (computer["best"], computer["best_names"], computer["place"]) == (
        883,
        ["John Robshaw"],
        5,
    )
    assert row(got, "desktop", "inp")["place"] == 6
    jumps = row(got, "mobile", "cls")
    assert jumps["best_names"] == ["John Robshaw", "Les Indiennes", "Saffron Marigold"]
    assert (jumps["best"], jumps["place"], jumps["place_of"]) == (0, None, None)
    assert (got["competitors"], got["competitors_to"]) == (5, "2026-12-12")
    assert got["period"] == {"from": "2026-11-18", "to": "2026-12-15"} and got["no_data"] == []


def test_main_figures_come_first_phones_before_computers_then_the_two_without_competitors() -> None:
    got = bench.compare({"desktop": report(**GOOD), "mobile": report(**GOOD)}, [])
    assert got is not None
    assert [(r["device"], r["key"]) for r in got["rows"]] == [
        *(("mobile", k) for k in ("lcp", "inp", "cls")),
        *(("desktop", k) for k in ("lcp", "inp", "cls")),
        *(("mobile", k) for k in ("fcp", "ttfb")),
        *(("desktop", k) for k in ("fcp", "ttfb")),
    ]


@pytest.mark.parametrize(("ms", "rated", "good"), [(200, "good", 3), (201, "needs_improvement", 2)])
def test_exactly_googles_limit_is_good_and_just_over_it_is_not(
    ms: int, rated: str, good: int
) -> None:
    got = bench.compare({"mobile": report(**{**GOOD, "inp": ms})}, None)
    assert got is not None
    assert row(got, "mobile", "inp")["rating"] == rated and got["good"] == good
    assert (got["fix"] is None) == (rated == "good")


def test_a_tie_shares_the_better_place() -> None:
    theirs = [rival("A", (1000, 150, 0)), rival("B", (1300, 150, 0)), rival("C", (1400, 90, 0))]
    got = bench.compare({"mobile": report(**GOOD)}, theirs)  # ours: 1300 and 150
    assert (row(got, "mobile", "lcp")["place"], row(got, "mobile", "lcp")["place_of"]) == (2, 4)
    assert row(got, "mobile", "inp")["place"] == 2  # two level with us, one faster


def test_being_the_fastest_is_first_place_and_the_best_competitor_is_still_named() -> None:
    got = bench.compare({"mobile": report(**GOOD)}, [rival("A", (2000, 300, 0.2))])
    shows = row(got, "mobile", "lcp")
    assert (shows["place"], shows["place_of"], shows["best_names"]) == (1, 2, ["A"])


def test_without_a_competitors_figure_there_is_no_best_and_no_place() -> None:
    got = bench.compare({"mobile": report(**GOOD)}, [rival("A", (900, None, None), to=None)])
    tap = row(got, "mobile", "inp")
    assert (tap["best"], tap["best_names"], tap["place"], tap["place_of"]) == (None, [], None, None)
    assert got is not None and got["competitors"] == 1 and got["competitors_to"] is None


def test_a_figure_google_has_not_for_us_is_not_judged_or_placed() -> None:
    got = bench.compare({"mobile": report(**{**GOOD, "inp": None})}, [rival("A", (900, 90, 0))])
    tap = row(got, "mobile", "inp")
    assert (tap["us"], tap["rating"], tap["place"], tap["best"]) == (None, None, None, 90)
    assert got is not None and (got["good"], got["of"], got["fix"]) == (2, 2, None)


def test_our_zero_is_a_figure_not_a_missing_one() -> None:
    got = bench.compare({"mobile": report(**{**GOOD, "cls": 0.0})}, [])
    assert got is not None and (got["good"], got["of"]) == (3, 3)


def test_a_device_google_has_no_data_for_is_named_and_has_no_rows() -> None:
    field = {"mobile": report(**GOOD), "desktop": {"status": "no_data", "period": None}}
    got = bench.compare(field, [])
    assert got is not None and got["no_data"] == ["desktop"] and got["of"] == 3
    assert {r["device"] for r in got["rows"]} == {"mobile"}
    nothing = bench.compare({"mobile": {"status": "no_data"}}, [])
    assert nothing is not None
    assert (nothing["of"], nothing["rows"], nothing["period"]) == (0, [], None)
    assert nothing["no_data"] == ["mobile", "desktop"]
    only_computers = bench.compare({"desktop": report(**GOOD)}, [])
    assert only_computers is not None and only_computers["period"] is not None


@pytest.mark.parametrize("field", [None, {}])
def test_no_visitor_report_no_card(field: dict[str, Any] | None) -> None:
    assert bench.compare(field, [rival("A", (900, 90, 0))]) is None


def test_the_extra_figures_are_rated_but_not_counted_or_set_beside_competitors() -> None:
    got = bench.compare({"mobile": report(**{**GOOD, "ttfb": 1900})}, [rival("A", (900, 90, 0))])
    wait = row(got, "mobile", "ttfb")
    assert (wait["rating"], wait["main"], wait["best"], wait["place"]) == (
        "poor",
        False,
        None,
        None,
    )
    assert got is not None and (got["good"], got["of"], got["fix"]) == (3, 3, None)


@pytest.mark.parametrize(
    ("phone", "computer", "first"),
    [
        # a poor figure on computers comes before one that needs work on phones
        ({"inp": 210}, {"lcp": 4100}, ("desktop", "lcp")),
        # phones before computers when both need work, however far over the computer is
        ({"inp": 210}, {"inp": 480}, ("mobile", "inp")),
        # on one device the one furthest over its limit: 240 of 200 ms against 2.6 of 2.5 s
        ({"lcp": 2600, "inp": 240}, {}, ("mobile", "inp")),
        ({"lcp": 3900, "inp": 210}, {}, ("mobile", "lcp")),
    ],
)
def test_which_figure_to_fix_first(
    phone: dict[str, float], computer: dict[str, float], first: tuple[str, str]
) -> None:
    field = {"mobile": report(**{**GOOD, **phone}), "desktop": report(**{**GOOD, **computer})}
    got = bench.compare(field, [])
    assert got is not None and got["fix"] == {"device": first[0], "key": first[1]}


# ------------------------------------------------------------------------------- the competitors
def test_competitors_switched_off_reads_nothing_and_says_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(bench, "competitors_on", lambda: False)
    monkeypatch.setattr(bench.competitor_speed, "kept_figures", lambda *a: pytest.fail("read"))
    assert bench.rivals("ridhi", NOW) == (None, None)


def test_the_card_and_the_tap_checks_share_one_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """Plan section 6: the same stored figures are read once for the whole tab."""
    asked: list[str] = []

    def read(brand: str, now: datetime, **_: Any) -> list[dict[str, Any]]:
        asked.append(brand)
        return [rival(f"A {brand}", (900, 90, 0), (800, 40, 0))]

    monkeypatch.setattr(bench, "competitors_on", lambda: True)
    monkeypatch.setattr(service.tap_checks, "competitors_on", lambda: True)
    monkeypatch.setattr(bench.competitor_speed, "newest_figures", read)
    service.data.forget_reads()
    theirs, note = bench.rivals("cpc", NOW)
    taps = service.tap_checks._rival_figures("cpc", NOW, bench.competitor_speed.one_by_one)
    service.data.forget_reads()
    assert note is None and [t["name"] for t in theirs or []] == ["A cpc"]
    assert taps == [90] and asked == ["cpc"]


def test_not_read_and_none_ticked_are_told_apart() -> None:
    field = {"mobile": report(**GOOD)}
    unread, unticked = bench.compare(field, None), bench.compare(field, [])
    assert unread is not None and unread["competitors"] is None
    assert unticked is not None and unticked["competitors"] == 0


def test_a_failed_read_is_a_note_and_a_line_in_the_log(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(*_: Any) -> None:
        raise SupabaseError("unreachable", "timed out")

    monkeypatch.setattr(bench, "competitors_on", lambda: True)
    monkeypatch.setattr(bench.competitor_speed, "kept_figures", broken)
    assert bench.rivals("ridhi", NOW) == (None, bench.NOT_READ)
    assert "ridhi" in caplog.text and "timed out" in caplog.text


# ----------------------------------------------------------------------------- Site health's answer
@pytest.fixture
def page(monkeypatch: pytest.MonkeyPatch) -> Iterator[pytest.MonkeyPatch]:
    """Site health with a stored phone report; the tap checks are off."""
    monkeypatch.setattr(service, "_ctx", lambda b: ("RBP", ZoneInfo("America/New_York"), NOW))
    monkeypatch.setattr(service, "_session_report", lambda b, rq, build: {"brand": b})
    stored = {"speed": {"lab": None, "field": {"mobile": report(**GOOD)}}, "speed_notes": {}}
    monkeypatch.setattr(service.speed_tests, "for_tab", lambda store, today: stored)
    monkeypatch.setattr(service.tap_checks, "for_tab", lambda *a: {})
    service.data.forget_reads()
    yield monkeypatch
    service.data.forget_reads()


def test_site_health_carries_the_benchmark(page: pytest.MonkeyPatch) -> None:
    asked: list[Any] = []

    def rivals(brand: str, now: datetime, together: Any) -> tuple[list[dict[str, Any]], None]:
        asked.append((brand, now, together))
        return [rival("A", (900, 90, 0))], None

    page.setattr(service.speed_benchmark, "rivals", rivals)
    got = service.site_health("ridhi", None)  # type: ignore[arg-type]
    assert row(got["benchmark"], "mobile", "lcp")["best_names"] == ["A"]
    assert got["speed_notes"] == {} and asked == [("ridhi", NOW, service._together)]


def test_competitors_not_read_still_shows_us_against_google(page: pytest.MonkeyPatch) -> None:
    page.setattr(service.speed_benchmark, "rivals", lambda *a: (None, "not read"))
    got = service.site_health("ridhi", None)  # type: ignore[arg-type]
    assert got["benchmark"]["of"] == 3 and got["speed_notes"] == {"rivals": "not read"}


def test_no_card_no_note_about_its_competitors(page: pytest.MonkeyPatch) -> None:
    page.setattr(service.speed_benchmark, "rivals", lambda *a: (None, "not read"))
    none = {"speed": {"lab": None, "field": None}, "speed_notes": {"field": "nothing stored"}}
    page.setattr(service.speed_tests, "for_tab", lambda store, today: none)
    got = service.site_health("ridhi", None)  # type: ignore[arg-type]
    assert got["benchmark"] is None and got["speed_notes"] == {"field": "nothing stored"}

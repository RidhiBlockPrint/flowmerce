"""Drop points phase 4 (owner, 9 Dec 2026): the Why of one landing page put together from the
figures read for it (cro/drop_cards.py). Plain functions; no network."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from flowmerce.modules.cro import drop_cards as cards
from flowmerce.modules.cro.drop_cards import AverageOrder, PageInputs

USUAL = (date(2026, 11, 3), date(2026, 11, 30))
NOW = (date(2026, 12, 1), date(2026, 12, 7))
AVERAGE = AverageOrder(revenue_cents=1_000_000, orders=100)  # an order is 10,000 cents


def counts(visits: int, orders: int) -> dict[str, int]:
    return {"visits": visits, "completed_checkout": orders}


def days(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def at(day: date) -> str:
    """A stored row's window start: just after the store's midnight (New York)."""
    return (datetime.combine(day, time(5, 10), UTC)).isoformat()


def ga4_rows(now_carts: int, usual_carts: int) -> list[dict[str, Any]]:
    """GA4 rows with 1,000 sessions a day; carts per day now and usually."""

    def row(day: date, carts: int) -> dict[str, Any]:
        page = {"sessions": 1000, "engagedSessions": 500, "addToCarts": carts}
        return {"window_start": at(day), "metrics": {"Page": page}}

    return [row(d, now_carts) for d in days(*NOW)] + [row(d, usual_carts) for d in days(*USUAL)]


def clarity_rows(device: str, now_rage_pct: float, usual_rage_pct: float) -> list[dict[str, Any]]:
    def row(day: date, pct: float) -> dict[str, Any]:
        metrics = {
            "RageClickCount": {"sessionsCount": 1000, "sessionsWithMetricPercentage": pct},
            "Traffic": {"totalSessionCount": 1000},
        }
        return {"window_start": at(day), "device": device, "metrics": metrics}

    return [row(d, now_rage_pct) for d in days(*NOW)] + [
        row(d, usual_rage_pct) for d in days(*USUAL)
    ]


def page(
    shopify_now: dict[str, int],
    shopify_usual: dict[str, int] | None,
    **kw: Any,
) -> PageInputs:
    """A page whose Shopify counts are the same on every device unless `by_device` says."""
    pair = (shopify_now, shopify_usual)
    by_device = {d: pair for d in (cards.ALL, *cards.DEVICES)} | kw.pop("by_device", {})
    base: dict[str, Any] = {
        "device": "all",
        "shopify": by_device,
        "ga4": [],
        "clarity": [],
        "steps": {},
        "top_ad_visits": None,
        "orders_lost": 10,
    }
    return PageInputs(**(base | kw))


WORSE_SHOPIFY = (counts(1000, 5), counts(1000, 50))


def judged(p: PageInputs, average: AverageOrder | None = AVERAGE) -> dict[str, Any]:
    return cards.judge(p, NOW, USUAL, average)


# ----------------------------------------------------------------------------- the verdict
def test_shopify_and_ga4_both_worse_is_a_drop_point_with_a_cause() -> None:
    why = judged(page(*WORSE_SHOPIFY, ga4=ga4_rows(now_carts=10, usual_carts=100)))
    assert why["verdict"] == "drop_point"
    assert {n: w["vote"] for n, w in why["votes"].items()} == {
        "shopify": "worse",
        "ga4": "worse",
        "clarity": "too_little",
    }
    assert why["cause"] is not None


def test_only_shopify_worse_is_a_page_to_watch() -> None:
    why = judged(page(*WORSE_SHOPIFY, ga4=ga4_rows(now_carts=100, usual_carts=100)))
    assert why["verdict"] == "watch"


def test_one_worse_and_one_better_is_disagreement_with_no_cause() -> None:
    why = judged(page(*WORSE_SHOPIFY, ga4=ga4_rows(now_carts=300, usual_carts=100)))
    assert why["verdict"] == "disagree" and why["cause"] is None


def test_nobody_worse_is_no_drop_with_no_cause() -> None:
    why = judged(page(counts(1000, 50), counts(1000, 50)))
    assert why["verdict"] == "no_drop" and why["cause"] is None


def test_a_usual_shopify_did_not_answer_for_is_too_little_with_no_figures() -> None:
    vote = judged(page(counts(1000, 5), None))["votes"]["shopify"]
    assert vote == {"vote": "too_little", "days": 0, "need": 21, "measures": []}


def test_a_page_missing_from_shopifys_rows_now_counts_as_no_visits() -> None:
    why = judged(page(None, counts(1000, 50)))  # type: ignore[arg-type]
    assert why["votes"]["shopify"]["vote"] == "too_little"


# --- what each witness shows
def test_a_witness_shows_each_measure_now_and_usually_in_percent() -> None:
    shopify = judged(page(*WORSE_SHOPIFY))["votes"]["shopify"]
    assert shopify["days"] == 28
    assert shopify["measures"] == [
        {"key": "orders", "now": 0.5, "usual": 5.0, "vote": "worse", "votes": True}
    ]


def test_ga4_engaged_sessions_is_a_clue_that_does_not_vote() -> None:
    ga4 = judged(page(*WORSE_SHOPIFY, ga4=ga4_rows(10, 100)))["votes"]["ga4"]
    clue = next(m for m in ga4["measures"] if m["key"] == "engaged")
    assert clue["votes"] is False
    assert next(m for m in ga4["measures"] if m["key"] == "carts")["votes"] is True


# ----------------------------------------------------------------------------- money at stake
def test_money_is_the_orders_lost_times_the_average_order() -> None:
    assert judged(page(*WORSE_SHOPIFY, orders_lost=10))["money_cents"] == 100_000


def test_no_average_order_means_no_money_figure_not_zero() -> None:
    assert judged(page(*WORSE_SHOPIFY), average=None)["money_cents"] is None


def test_no_orders_lost_figure_means_no_money_figure() -> None:
    assert judged(page(*WORSE_SHOPIFY, orders_lost=None))["money_cents"] is None


def test_a_page_with_no_drop_has_no_money_at_stake_even_with_orders_lost() -> None:
    calm = judged(page(counts(1000, 50), counts(1000, 50), orders_lost=3))
    assert calm["verdict"] == "no_drop" and calm["money_cents"] is None


def test_selling_more_than_usual_puts_no_money_at_stake() -> None:
    assert judged(page(*WORSE_SHOPIFY, orders_lost=-4))["money_cents"] == 0


# ----------------------------------------------------------------------------- Clarity by device
def test_clarity_calls_a_desktop_pc_and_reads_the_asked_device() -> None:
    rows = clarity_rows("PC", now_rage_pct=10, usual_rage_pct=1)
    on_desktop = judged(page(*WORSE_SHOPIFY, device="desktop", clarity=rows))
    on_mobile = judged(page(*WORSE_SHOPIFY, device="mobile", clarity=rows))
    assert on_desktop["votes"]["clarity"]["vote"] == "worse"
    assert on_mobile["votes"]["clarity"]["vote"] == "too_little"


def test_clarity_rows_on_a_device_we_do_not_know_are_left_out() -> None:
    rows = clarity_rows("Email", 10, 1)
    assert cards._clarity_by_device(rows) == {}
    assert cards._clarity_by_device(clarity_rows("Mobile", 10, 1)).keys() == {"mobile"}


def test_rage_clicks_on_one_device_only_are_named_by_device() -> None:
    by_device = cards._clarity_by_device(clarity_rows("Mobile", 10, 1) + clarity_rows("PC", 1, 1))
    assert cards._clicks_worse_on(by_device, NOW, USUAL) == {"mobile"}


def test_no_clarity_rows_by_device_is_not_evidence_for_clicks() -> None:
    assert cards._clicks_worse_on({}, NOW, USUAL) is None


# --- the devices that dropped
def test_shopify_names_the_devices_where_orders_are_worse() -> None:
    shopify = {
        "mobile": WORSE_SHOPIFY,
        "desktop": (counts(1000, 50), counts(1000, 50)),
        "tablet": (counts(1000, 50), None),
    }
    assert cards._drop_on(shopify) == {"mobile"}


# ----------------------------------------------------------------------------- the ads' share
def test_the_biggest_ads_share_is_its_views_out_of_the_pages_visits() -> None:
    assert cards._one_source_share(page(counts(1000, 5), None, top_ad_visits=600)) == 0.6


def test_no_ad_figure_or_no_visits_is_no_share() -> None:
    assert cards._one_source_share(page(counts(1000, 5), None)) is None
    assert cards._one_source_share(page(counts(0, 0), None, top_ad_visits=5)) is None


def test_the_page_speed_is_passed_on() -> None:
    assert judged(page(*WORSE_SHOPIFY, speed="poor"))["speed"] == "poor"

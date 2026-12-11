"""CRO Visitor journey and checkout time (cro/journey.py, owner 11 Dec 2026): GA4's funnel answer,
Shopify's sessions rows, the checkout-time estimate, the stored rows, the daily read (Shopify must
answer, GA4 may fail quietly) and what the tab shows. No network: GA4 and Supabase are
MockTransports, Google sign-in and Shopify's reports are faked.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from tests.unit.cro.test_behaviour import CFG, JUST_AFTER_MIDNIGHT, STORE, FakeDb

from flowmerce.modules.cro import behaviour, data, journey
from flowmerce.modules.cro.shopify import AnalyticsError
from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.integrations import google
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient

RIDHI = config.brands["ridhi"]
W = (date(2026, 11, 10), date(2026, 12, 7))


@pytest.fixture(autouse=True)
def _journey(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CRO_JOURNEY_READ", "true")
    monkeypatch.setattr(google, "_token", lambda scope: "google-token")
    monkeypatch.setattr(google, "ga4_configured", lambda b: True)
    journey.JOURNEY.state.clear()
    data._stores.clear()
    yield
    journey.JOURNEY.state.clear()
    data._stores.clear()


# ----------------------------------------------------------------------------- GA4's funnel
def funnel_row(step: str, value: str, people: int) -> dict[str, Any]:
    return {
        "dimensionValues": [{"value": step}, {"value": value}],
        "metricValues": [{"value": str(people)}, {"value": "0.5"}],
    }


def funnel(*rows: dict[str, Any]) -> dict[str, Any]:
    return {"funnelTable": {"rows": list(rows)}}


def test_the_window_is_the_28_complete_days_before_today() -> None:
    assert journey.window(date(2026, 12, 8)) == W
    assert journey.window(date(2026, 3, 1)) == (date(2026, 2, 1), date(2026, 2, 28))


def test_the_funnel_is_closed_from_a_visit_to_a_product_view() -> None:
    body = journey.funnel_body(W, "deviceCategory")
    assert body["dateRanges"] == [{"startDate": "2026-11-10", "endDate": "2026-12-07"}]
    assert body["funnel"]["isOpenFunnel"] is False
    events = [
        s["filterExpression"]["funnelEventFilter"]["eventName"] for s in body["funnel"]["steps"]
    ]
    assert events == ["session_start", "view_item"]
    assert body["funnelBreakdown"]["breakdownDimension"] == {"name": "deviceCategory"}
    assert body["dimensionFilter"] == {
        "andGroup": {
            "expressions": [
                {"filter": {"fieldName": "country", "stringFilter": {"value": "United States"}}}
            ]
        }
    }


def test_landing_pages_are_asked_about_shopifys_own_list() -> None:
    body = journey.funnel_body(W, "landingPage", ["/", "/collections/quilts"])
    country, got = (f["filter"] for f in body["dimensionFilter"]["andGroup"]["expressions"])
    assert country["stringFilter"] == {"value": "United States"}  # bots from abroad left out
    assert got["fieldName"] == "landingPage"
    assert got["inListFilter"]["values"] == ["/", "/collections/quilts"]
    no_pages = journey.funnel_body(W, "landingPage", [])["dimensionFilter"]["andGroup"]
    assert [f["filter"]["fieldName"] for f in no_pages["expressions"]] == ["country"]


def test_ga4s_answer_is_counted_per_value_with_the_total_under_empty() -> None:
    got = journey.ga4_counts(
        funnel(
            funnel_row("1. Visit", "RESERVED_TOTAL", 1000),
            funnel_row("1. Visit", "mobile", 700),
            funnel_row("2. Product", "RESERVED_TOTAL", 400),
            funnel_row("2. Product", "mobile", 300),
        )
    )
    assert got == {"": {"visit": 1000, "product": 400}, "mobile": {"visit": 700, "product": 300}}


def test_a_step_ga4_left_out_is_not_known_never_zero() -> None:
    """GA4 picks each step's top values on its own (seen 11 Dec 2026 on CPC's homepage)."""
    got = journey.ga4_counts(funnel(funnel_row("1. Visit", "/", 2621)), paths=True)
    assert got == {"/": {"visit": 2621, "product": None}}
    row = journey.line("/", got["/"], None)
    assert row["people"] == 2621 and row["product_rate"] is None


def test_landing_pages_are_normalised_like_shopifys() -> None:
    got = journey.ga4_counts(
        funnel(
            funnel_row("1. Visit", "/Collections/Quilts/", 10),
            funnel_row("1. Visit", "/collections/quilts", 5),
        ),
        paths=True,
    )
    assert list(got) == ["/collections/quilts"]
    assert got["/collections/quilts"]["visit"] == 15


@pytest.mark.parametrize("bad", [{}, {"funnelTable": {}}, funnel(funnel_row("Visit", "/", 1))])
def test_an_empty_or_odd_answer_gives_nothing(bad: dict[str, Any]) -> None:
    assert journey.ga4_counts(bad) == {}


def test_the_funnel_helper_asks_ga4s_v1alpha_funnel_report() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=funnel(funnel_row("1. Visit", "RESERVED_TOTAL", 3)))

    body = journey.funnel_body(W, "deviceCategory")
    got = google.ga4_run_funnel_report(
        RIDHI, body, google.Hooks(httpx.MockTransport(handle), lambda s: None)
    )
    assert got["funnelTable"]["rows"][0]["metricValues"][0]["value"] == "3"
    assert seen[0].url.path.startswith("/v1alpha/properties/")
    assert seen[0].url.path.endswith(":runFunnelReport")
    assert json.loads(seen[0].content) == body


def test_the_funnel_helper_retries_a_server_error_then_names_the_brand() -> None:
    asked: list[int] = []

    def handle(request: httpx.Request) -> httpx.Response:
        asked.append(1)
        return httpx.Response(503)

    with pytest.raises(google.GoogleApiError) as e:
        google.ga4_run_funnel_report(
            RIDHI, {}, google.Hooks(httpx.MockTransport(handle), lambda s: None)
        )
    assert len(asked) == 3
    assert e.value.message.startswith("GA4 funnel answered 503 for ridhi")


# ----------------------------------------------------------------------------- Shopify's rows
def shop_row(**over: Any) -> dict[str, Any]:
    base = {
        "sessions": 1000,
        "sessions_with_cart_additions": 80,
        "sessions_that_reached_checkout": 40,
        "sessions_that_completed_checkout": 30,
        "time_to_first_cart": 120.04,
        "time_to_first_checkout": 300,
        "time_to_first_purchase": 468,
    }
    return {**base, **over}


def test_the_three_shopify_reports_leave_bots_out_and_split_as_named() -> None:
    got = journey.shopify_queries(W)
    assert set(got) == {"all", "device", "landing_page"}
    assert got["all"][1] is None
    assert "GROUP BY session_device_type" in got["device"][0]
    assert got["landing_page"][0].endswith("ORDER BY sessions DESC LIMIT 15")
    assert all(journey.HUMAN in q for q, _ in got.values())
    assert all("SINCE 2026-11-10 UNTIL 2026-12-07" in q for q, _ in got.values())


def test_shopifys_rows_become_our_counts_and_times() -> None:
    got = journey.shopify_counts([shop_row()], None)
    assert got == {
        "": {
            "visits": 1000,
            "cart": 80,
            "checkout": 40,
            "ordered": 30,
            "to_cart_s": 120.0,
            "to_checkout_s": 300.0,
            "to_purchase_s": 468.0,
        }
    }


def test_a_time_without_a_visit_reaching_its_step_is_not_known() -> None:
    got = journey.shopify_counts(
        [shop_row(sessions_that_completed_checkout=0, time_to_first_purchase=0)], None
    )
    assert got[""]["to_purchase_s"] is None
    assert got[""]["to_checkout_s"] == 300.0


def test_shopifys_totals_row_is_never_a_page_or_a_device() -> None:
    """A split report's row with no split value is Shopify's total (found in review, 11 Dec)."""
    pages = journey.shopify_counts(
        [shop_row(landing_page_path="/", sessions=100), shop_row(landing_page_path=None)],
        "landing_page_path",
    )
    assert pages["/"]["visits"] == 100 and list(pages) == ["/"]
    devices = journey.shopify_counts([shop_row(session_device_type=None)], "session_device_type")
    assert devices == {}


def test_devices_are_lower_case_like_ga4s() -> None:
    got = journey.shopify_counts([shop_row(session_device_type=" Mobile ")], "session_device_type")
    assert list(got) == ["mobile"]


def test_merged_spellings_weigh_each_time_by_the_visits_it_covers() -> None:
    got = journey.shopify_counts(
        [
            shop_row(
                landing_page_path="/a",
                sessions_that_completed_checkout=0,
                time_to_first_purchase=None,
                sessions_that_reached_checkout=10,
                time_to_first_checkout=100,
            ),
            shop_row(
                landing_page_path="/A/",
                sessions_that_completed_checkout=30,
                time_to_first_purchase=600,
                sessions_that_reached_checkout=30,
                time_to_first_checkout=300,
            ),
        ],
        "landing_page_path",
    )["/a"]
    assert got["ordered"] == 30 and got["to_purchase_s"] == 600.0  # not None from the first
    assert got["to_checkout_s"] == 250.0  # (100*10 + 300*30) / 40


def test_two_spellings_of_a_landing_page_add_their_counts() -> None:
    got = journey.shopify_counts(
        [
            shop_row(landing_page_path="/Collections/Quilts", sessions=10),
            shop_row(landing_page_path="/collections/quilts/", sessions=5),
        ],
        "landing_page_path",
    )
    assert list(got) == ["/collections/quilts"]
    assert got["/collections/quilts"]["visits"] == 15
    assert got["/collections/quilts"]["cart"] == 160


# ----------------------------------------------------------------------------- checkout time
@pytest.mark.parametrize(
    ("to_checkout", "to_purchase", "minutes"),
    [
        (300, 468, 2.8),
        (300, 300, 0.0),
        (300, 299, None),  # different visits: a negative gap says nothing
        (None, 468, None),
        (300, None, None),
    ],
)
def test_the_checkout_time_is_purchase_minus_checkout(
    to_checkout: float | None, to_purchase: float | None, minutes: float | None
) -> None:
    got = journey.checkout_minutes({"to_checkout_s": to_checkout, "to_purchase_s": to_purchase})
    assert got == minutes


def test_no_figures_give_no_checkout_time() -> None:
    assert journey.checkout_minutes(None) is None
    assert journey.checkout_minutes({}) is None


def test_a_line_joins_ga4s_people_and_shopifys_visits() -> None:
    shop = journey.shopify_counts([shop_row()], None)[""]
    got = journey.line("", {"visit": 900, "product": 450}, shop)
    assert got["people"] == 900 and got["product_rate"] == 0.5
    assert got["visits"] == 1000
    assert (got["cart_rate"], got["checkout_rate"], got["order_rate"]) == (0.08, 0.04, 0.03)
    assert (got["to_cart_min"], got["to_checkout_min"], got["to_purchase_min"]) == (2.0, 5.0, 7.8)
    assert got["checkout_min"] == 2.8


def test_a_line_with_no_visits_has_no_rates() -> None:
    got = journey.line("x", None, {"visits": 0, "cart": 0, "checkout": 0, "ordered": 0})
    assert got["cart_rate"] is None and got["people"] is None and got["product_rate"] is None


# ----------------------------------------------------------------------------- stored rows
def stored_row(
    source: str, split: str, value: str, metrics: dict[str, Any], to: str = "2026-12-07"
) -> dict[str, Any]:
    return {
        "period_from": "2026-11-10",
        "period_to": to,
        "source": source,
        "split": split,
        "split_value": value,
        "metrics": metrics,
        "read_at": f"{to}T09:00:00+00:00",
    }


def visits(n: int) -> dict[str, Any]:
    return {"visits": n, "cart": n // 10, "checkout": n // 20, "ordered": n // 40}


def test_the_screen_keeps_the_newest_read_phones_first_busiest_page_first() -> None:
    got = journey.shape(
        [
            stored_row("shopify", "all", "", visits(1000)),
            stored_row("shopify", "all", "", visits(5), to="2026-12-06"),
            stored_row("shopify", "device", "desktop", visits(300)),
            stored_row("shopify", "device", "mobile", visits(700)),
            stored_row("shopify", "landing_page", "/b", visits(100)),
            stored_row("shopify", "landing_page", "/a", visits(400)),
            stored_row("ga4", "all", "", {"visit": 800, "product": 400}),
            stored_row("ga4", "landing_page", "/a", {"visit": 350, "product": 70}),
        ]
    )
    assert got is not None
    assert got["period"] == {"from": "2026-11-10", "to": "2026-12-07"}
    assert got["all"]["visits"] == 1000 and got["all"]["product_rate"] == 0.5
    assert [d["name"] for d in got["devices"]] == ["mobile", "desktop"]
    assert [p["name"] for p in got["landing_pages"]] == ["/a", "/b"]
    assert got["landing_pages"][0]["product_rate"] == 0.2
    assert got["landing_pages"][1]["people"] is None
    assert got["ga4"] is True


def test_nothing_stored_is_no_journey() -> None:
    assert journey.shape([]) is None


@pytest.mark.parametrize(
    ("view", "on", "note"),
    [
        (None, False, "journey"),
        (None, True, "journey"),
        ({"ga4": False}, True, "ga4"),
        ({"ga4": True}, True, None),
    ],
)
def test_the_notes_say_why_something_is_missing(
    view: dict[str, Any] | None, on: bool, note: str | None
) -> None:
    got = journey.notes(view, on)
    assert list(got) == ([note] if note else [])
    if view is None:
        assert ("switched off" in got["journey"]) is (not on)


# ----------------------------------------------------------------------------- the daily read
@pytest.fixture
def shopify(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    asked: list[str] = []

    def run(store: str, query: str) -> list[dict[str, Any]]:
        asked.append(query)
        if "session_device_type" in query:
            return [shop_row(session_device_type="mobile"), shop_row(session_device_type="desktop")]
        if "landing_page_path" in query:
            return [shop_row(landing_page_path="/"), shop_row(landing_page_path="/a")]
        return [shop_row()]

    monkeypatch.setattr(journey, "run", run)
    return asked


def ga4_answering(
    *answers: httpx.Response,
) -> tuple[httpx.MockTransport, list[dict[str, Any]]]:
    seen: list[dict[str, Any]] = []
    queue = list(answers)

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return queue.pop(0)

    return httpx.MockTransport(handle), seen


def ok(*rows: dict[str, Any]) -> httpx.Response:
    return httpx.Response(200, json=funnel(*rows))


def connections(db: FakeDb, transport: httpx.MockTransport) -> behaviour.Connections:
    return behaviour.Connections(
        SupabaseClient(CFG, httpx.MockTransport(db)), google_transport=transport, sleep=lambda s: 0
    )


def saved(db: FakeDb) -> list[dict[str, Any]]:
    return [row for _, _, _, rows in db.posted("cro_journey") for row in rows]


def test_the_read_stores_shopify_and_ga4_for_the_28_days(shopify: list[str]) -> None:
    db = FakeDb()
    transport, seen = ga4_answering(
        ok(
            funnel_row("1. Visit", "RESERVED_TOTAL", 900),
            funnel_row("1. Visit", "mobile", 600),
            funnel_row("2. Product", "RESERVED_TOTAL", 450),
            funnel_row("2. Product", "mobile", 300),
        ),
        ok(funnel_row("1. Visit", "/a", 50), funnel_row("2. Product", "/a", 10)),
    )
    out = journey.read_journey_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out == {"state": "ok", "ga4": "ok", "rows": 8}
    assert len(shopify) == 3 and len(seen) == 2
    asked = [f["filter"] for f in seen[1]["dimensionFilter"]["andGroup"]["expressions"]]
    assert asked[1]["inListFilter"]["values"] == ["/", "/a"]
    assert all(
        b["dimensionFilter"]["andGroup"]["expressions"][0]["filter"]["fieldName"] == "country"
        for b in seen
    )
    rows = saved(db)
    assert {(r["source"], r["split"], r["split_value"]) for r in rows} == {
        ("shopify", "all", ""),
        ("shopify", "device", "mobile"),
        ("shopify", "device", "desktop"),
        ("shopify", "landing_page", "/"),
        ("shopify", "landing_page", "/a"),
        ("ga4", "all", ""),
        ("ga4", "device", "mobile"),
        ("ga4", "landing_page", "/a"),  # GA4 had no figure for "/": nothing stored for it
    }
    assert {(r["period_from"], r["period_to"]) for r in rows} == {("2026-11-10", "2026-12-07")}
    assert {r["store_id"] for r in rows} == {STORE["id"]}
    assert {p["on_conflict"] for _, _, p, _ in db.posted("cro_journey")} == {journey.CONFLICT}
    gone = [p for m, t, p, _ in db.writes if m == "DELETE" and t == "cro_journey"]
    assert {r["read_at"] for r in rows} == {"2026-12-08T05:10:42+00:00"}
    assert gone == [
        {
            "store_id": f"eq.{STORE['id']}",
            "period_to": "eq.2026-12-07",
            "read_at": "lt.2026-12-08T05:10:42+00:00",
            "select": "period_to",
        },
        {"store_id": f"eq.{STORE['id']}", "period_to": "lt.2026-09-08", "select": "period_to"},
    ]


def test_a_failed_ga4_still_stores_shopifys_journey(shopify: list[str]) -> None:
    db = FakeDb()
    transport, _ = ga4_answering(httpx.Response(403, json={"error": {"message": "no"}}))
    out = journey.read_journey_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out["state"] == "ok" and out["ga4"] != "ok"
    assert {r["source"] for r in saved(db)} == {"shopify"}
    assert journey.JOURNEY.state["RBP"] == {"done": JUST_AFTER_MIDNIGHT.date()}


@pytest.mark.parametrize(
    "error",
    [RuntimeError("Google token exchange failed"), HttpError(412, "no service account")],
)
def test_google_sign_in_failing_still_stores_shopifys_journey(
    shopify: list[str], monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    def no_token(scope: str) -> str:
        raise error

    monkeypatch.setattr(google, "_token", no_token)
    db = FakeDb()
    transport, _ = ga4_answering()
    out = journey.read_journey_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out["state"] == "ok" and out["ga4"] == "error"
    assert {r["source"] for r in saved(db)} == {"shopify"}


def test_ga4_not_set_up_is_not_asked(shopify: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(google, "ga4_configured", lambda b: False)
    transport, seen = ga4_answering()
    out = journey.read_journey_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(FakeDb(), transport))
    assert out["ga4"] == "not_configured" and seen == []


def test_shopify_not_answering_fails_the_read_and_stores_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(store: str, query: str) -> list[dict[str, Any]]:
        raise AnalyticsError("Shopify did not answer")

    monkeypatch.setattr(journey, "run", broken)
    db = FakeDb()
    transport, seen = ga4_answering()
    out = journey.read_journey_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(db, transport))
    assert out["state"] == "failed"
    assert saved(db) == [] and seen == []
    assert "wait_until" in journey.JOURNEY.state["RBP"]


def test_switched_off_asks_nobody(shopify: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CRO_JOURNEY_READ")
    transport, seen = ga4_answering()
    out = journey.read_journey_if_due("RBP", JUST_AFTER_MIDNIGHT, connections(FakeDb(), transport))
    assert out == {"state": "off"} and shopify == [] and seen == []


def test_once_a_store_day(shopify: list[str]) -> None:
    db = FakeDb()
    transport, _ = ga4_answering(ok(), ok())
    conn = connections(db, transport)
    journey.read_journey_if_due("RBP", JUST_AFTER_MIDNIGHT, conn)
    later = journey.read_journey_if_due("RBP", JUST_AFTER_MIDNIGHT + timedelta(hours=20), conn)
    assert later == {"state": "not_due"} and len(shopify) == 3


# ----------------------------------------------------------------------------- the tab
def test_the_tab_shapes_the_stored_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    db = FakeDb()
    db.tables["cro_journey"] = [stored_row("shopify", "all", "", visits(1000))]
    monkeypatch.setattr(journey, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(db)))
    got = journey.for_tab("RBP")
    assert got["journey"]["all"]["visits"] == 1000
    assert set(got["notes"]) == {"ga4"}


def test_the_tab_without_the_table_says_which_sql_to_run(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/store"):
            return httpx.Response(200, json=[STORE], headers={"content-range": "*/1"})
        return httpx.Response(404, json={"code": "PGRST205", "message": "no table cro_journey"})

    monkeypatch.setattr(
        journey, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(missing))
    )
    got = journey.for_tab("RBP")
    assert got["journey"] is None
    assert "new-database-sql/cro_journey.sql" in got["notes"]["journey"]


def test_the_tab_on_the_old_database_gives_a_note(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(journey, "is_new_db", lambda c: False)
    monkeypatch.setattr(
        journey, "cro_client", lambda: SupabaseClient(CFG, httpx.MockTransport(FakeDb()))
    )
    assert journey.for_tab("RBP")["notes"] == {
        "journey": "The visitor journey needs the new database."
    }

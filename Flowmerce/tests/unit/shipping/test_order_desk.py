"""The Shipping order desk (owner, 12 Dec 2026), from made-up board rows. No network.

In production: stage filters, "Received, not started", Ready but not sent, and the team's Cancelled / Refunded / Moved /
On hold. Shipments > Delivered (last 60 days only). The Overview's order search. An order not dispatched yet opens the
shipped orders' panel and keeps the team's actions."""
from __future__ import annotations

import unittest
import unittest.mock
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from flowmerce.modules.seo.db import open_db, run
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping import api, board, production

NOW = datetime(2026, 12, 12, 6, 30, tzinfo=UTC)  # noon in India


def ago(days: float) -> str:
    return (NOW - timedelta(days=days)).isoformat()


def unsent(**kw: Any) -> dict[str, Any]:
    """A Shopify order with nothing dispatched (the snapshot's "order" row)."""
    base = {"row_kind": "order", "row_id": "o1", "tracking_id": None, "store": "RBP", "order_id": 1, "order_name": "#R1",
            "placed_at": ago(3), "kind": "india", "carrier_name": None, "tracking_number": None, "track_url": None,
            "status": None, "raw_status": None, "source": "shopify", "shipped_at": None, "last_scan_at": None,
            "last_scan_place": None, "last_scan_text": None, "delivered_at": None, "eta": None, "last_check_ok_at": None,
            "team_mark": None, "team_mark_at": None, "open_exceptions": 0, "total": 80.0, "currency": "USD",
            "financial_status": "PAID", "fulfillment_status": "UNFULFILLED", "cancelled_at": None, "note_done": False,
            "ship_city": "Austin", "ship_state": "TX"}
    return {**base, **kw}


def parcel(**kw: Any) -> dict[str, Any]:
    """A dispatched parcel, still moving."""
    base = unsent(row_kind="tracking", row_id="t1", fulfillment_status="FULFILLED", placed_at=ago(12), shipped_at=ago(10),
                  carrier_name="DHL Express", tracking_number="T1", track_url="u", status="in_transit",
                  raw_status="IN_TRANSIT", last_scan_at=ago(1), last_scan_text="Departed", last_scan_place="Delhi",
                  last_check_ok_at=ago(0.1))
    return {**base, **kw}


def delivered(days: float, **kw: Any) -> dict[str, Any]:
    """A parcel delivered `days` ago."""
    return parcel(status="delivered", raw_status="DELIVERED", delivered_at=ago(days), shipped_at=ago(days + 3),
                  last_scan_at=ago(days), last_scan_text="Delivered", **kw)


def dataset(rows: list[dict[str, Any]], brand: str = "all") -> board.Dataset:
    feeds = [{"source": "shopify", "kind": "import", "store": None, "last_ok_at": ago(0.05), "last_status": "ok"}]
    return board.build(brand, now=NOW, snap=board.Snapshot(rows, feeds, NOW))


def step(stage: str, days: float = 1, **kw: Any) -> dict[str, Any]:
    """One row of the ERP view flowmerce.order_production_stage for order 1."""
    base = {"store": "RBP", "order_id": 1, "erp_order_no": "SO-1", "stage": stage, "stage_rank": 3,
            "stage_at": ago(days), "lines": 2, "lines_ready": 1, "waiting_for_printer": False, "out_of_stock": False}
    return {**base, **kw}


def waiting(rows: list[dict[str, Any]], steps: list[dict[str, Any]] | None = None,
            marks: dict[tuple[str, int], dict[str, Any]] | None = None) -> dict[str, Any]:
    """The In production page for these rows, with the ERP's steps (None: not read) and the team's marks."""
    known = None if steps is None else production.steps_by_order(steps)
    return production.production_board(rows, NOW, None, known, marks)


def mark(outcome: str, ref: str | None = None, store: str = "RBP", order_id: int = 1) -> dict[tuple[str, int], dict[str, Any]]:
    """The team's marks row of one order with a production outcome."""
    return {(store, order_id): {"store": store, "order_id": order_id, "production_outcome": outcome,
                                "production_outcome_at": ago(0.5), "production_outcome_by": "Asha",
                                "production_outcome_ref": ref}}


class StageFilterTest(unittest.TestCase):
    def filters(self, steps: list[dict[str, Any]] | None, row: dict[str, Any] | None = None) -> list[str]:
        [order] = waiting([row or unsent()], steps)["orders"]
        return list(order["filters"])

    def test_an_order_in_cutting_is_under_cutting_only(self) -> None:
        self.assertEqual(self.filters([step("cutting")]), ["cutting"])

    def test_received_but_not_in_the_erp_is_not_started(self) -> None:
        self.assertEqual(self.filters([]), ["not_started"])

    def test_only_planned_counts_as_not_started(self) -> None:
        self.assertEqual(self.filters([step("planned")]), ["not_started"])
        self.assertEqual(self.filters([step("no_step", stage_at=None)]), ["not_started"])

    def test_fabric_ready_has_started(self) -> None:
        self.assertEqual(self.filters([step("fabric_ready")]), ["fabric_ready"])

    def test_without_the_erp_no_order_is_called_not_started(self) -> None:
        self.assertEqual(self.filters(None), [])

    def test_an_order_at_amazon_is_with_amazon_not_unstarted(self) -> None:
        at_amazon = unsent(row_kind="amazon", row_id="1:1", amazon_status="Received", amazon_at=ago(2))
        self.assertEqual(self.filters([], at_amazon), ["with_amazon"])

    def test_printer_and_out_of_stock_are_their_own_filters(self) -> None:
        got = self.filters([step("press", waiting_for_printer=True, out_of_stock=True)])
        self.assertEqual(got, ["press", "printer", "out_of_stock"])

    def test_counts_add_up_per_filter(self) -> None:
        rows = [unsent(), unsent(order_id=2, order_name="#R2", row_id="o2"), unsent(order_id=3, order_name="#R3", row_id="o3")]
        steps = [step("cutting"), step("cutting", order_id=2), step("planned", order_id=3)]
        counts = {f["key"]: f["count"] for f in waiting(rows, steps)["filters"]}
        self.assertEqual((counts["cutting"], counts["not_started"], counts["qc"]), (2, 1, 0))
        self.assertEqual([f["key"] for f in waiting(rows, steps)["filters"]], [k for k, _ in production.FILTERS])


class ReadyNotSentTest(unittest.TestCase):
    def late(self, stage_at: str) -> bool:
        [order] = waiting([unsent()], [step("ready", stage_at=stage_at)])["orders"]
        return "ready_late" in order["filters"]

    def test_ready_two_calendar_days_ago_is_late(self) -> None:
        self.assertTrue(self.late(ago(2)))

    def test_ready_yesterday_is_not_late_yet(self) -> None:
        self.assertFalse(self.late(ago(1)))

    def test_days_are_india_calendar_days(self) -> None:
        # 10 Dec 18:31 UTC is 11 Dec 00:01 in India: one day before noon on 12 Dec, not two
        self.assertFalse(self.late("2026-12-10T18:31:00+00:00"))
        self.assertTrue(self.late("2026-12-10T18:29:00+00:00"))  # 10 Dec 23:59 in India

    def test_other_steps_are_never_late(self) -> None:
        [order] = waiting([unsent()], [step("press", days=20)])["orders"]
        self.assertNotIn("ready_late", order["filters"])


class TeamOutcomeTest(unittest.TestCase):
    def test_cancelled_refunded_and_moved_leave_the_list_for_closed(self) -> None:
        for outcome in ("cancelled", "refunded", "moved"):
            with self.subTest(outcome=outcome):
                page = waiting([unsent()], [], mark(outcome, "sent from stock"))
                self.assertEqual(page["orders"], [])
                [closed] = page["closed"]
                self.assertEqual((closed["order"], closed["team"]["key"], closed["team"]["by"]), ("#R1", outcome, "Asha"))
                self.assertEqual(page["filters"][0]["count"], 0)  # a closed order counts nowhere

    def test_on_hold_stays_listed_with_its_reason(self) -> None:
        page = waiting([unsent()], [], mark("on_hold", "waiting for customer"))
        [order] = page["orders"]
        self.assertEqual((order["team"]["label"], order["team"]["ref"]), ("On hold", "waiting for customer"))
        self.assertIn("on_hold", order["filters"])
        self.assertEqual(page["closed"], [])

    def test_a_mark_of_the_other_brand_with_the_same_id_does_not_apply(self) -> None:
        page = waiting([unsent()], [], mark("cancelled", store="CPC"))
        self.assertEqual((len(page["orders"]), page["closed"]), (1, []))

    def test_unknown_or_empty_outcome_is_ignored(self) -> None:
        for outcome in ("", "lost", "delivered"):
            with self.subTest(outcome=outcome):
                [order] = waiting([unsent()], [], mark(outcome))["orders"]
                self.assertIsNone(order["team"])

    def test_without_marks_the_page_is_as_before(self) -> None:
        [order] = waiting([unsent()], [])["orders"]
        self.assertIsNone(order["team"])


class OrderStoryTest(unittest.TestCase):
    def test_an_order_still_waiting_ends_with_what_it_waits_for(self) -> None:
        story = production.order_story([unsent()], NOW, None, production.steps_by_order([step("qc")]))
        assert story is not None
        self.assertEqual([s["key"] for s in story["journey"]], ["placed", "step", "waiting"])
        self.assertEqual(story["stepLabel"], "QC")

    def test_a_delivered_order_ends_with_its_delivery(self) -> None:
        story = production.order_story([delivered(2)], NOW)
        assert story is not None
        keys = [s["key"] for s in story["journey"]]
        self.assertEqual((keys[0], keys[-1], story["stage"]), ("placed", "delivered", None))
        self.assertNotIn("waiting", keys)

    def test_a_dispatched_order_has_no_production_step(self) -> None:
        # owner, 12 Dec 2026: once fulfilled, the carrier follows it; the ERP's last step would only mislead
        story = production.order_story([parcel()], NOW, None, production.steps_by_order([step("press")]))
        assert story is not None
        self.assertNotIn("step", [s["key"] for s in story["journey"]])
        self.assertEqual((story["step"], story["stepLabel"]), (None, ""))

    def test_a_partly_sent_order_keeps_its_production_step(self) -> None:
        parts = [parcel(fulfillment_status="PARTIALLY_FULFILLED")]
        story = production.order_story(parts, NOW, None, production.steps_by_order([step("press")]))
        assert story is not None
        self.assertEqual((story["stage"], story["step"]), ("not_sent", "press"))

    def test_not_started_means_waiting_with_no_step_or_only_planned(self) -> None:
        self.assertTrue(production.not_started({"stage": "not_sent", "step": None}))
        self.assertTrue(production.not_started({"stage": "not_sent", "step": "no_step"}))
        self.assertTrue(production.not_started({"stage": "not_sent", "step": "planned"}))
        self.assertFalse(production.not_started({"stage": "not_sent", "step": "cutting"}))
        self.assertFalse(production.not_started({"stage": "with_amazon", "step": None}))
        self.assertFalse(production.not_started({"stage": None, "step": None}))  # dispatched

    def test_no_placed_date_has_no_story(self) -> None:
        self.assertIsNone(production.order_story([unsent(placed_at=None)], NOW))
        self.assertIsNone(production.order_story([], NOW))


def handed_to_fedex() -> list[dict[str, Any]]:
    """An Amazon MCF order Amazon handed to FedEx, as the raw rows have it: Amazon's own number with Amazon's last word,
    and the FedEx number Shopify holds with no delivery of its own."""
    return [parcel(row_kind="amazon", row_id="a1", carrier_name="Amazon Logistics US", tracking_number="TBA1",
                   shipped_at=ago(10), last_scan_at=ago(5), last_scan_text="Delivery date is currently unavailable",
                   last_scan_place="Edgewood"),
            parcel(carrier_name="FedEx", tracking_number="F1", shipped_at=ago(10), last_scan_at=None,
                   last_scan_text=None, last_scan_place=None)]


def fedex_package(**kw: Any) -> dict[str, Any]:
    """The one parcel the order panel settled on (board.order_detail): FedEx, delivered, with FedEx's scans."""
    base = {"carrier": "FedEx", "tracking": "F1", "amazonTracking": "TBA1", "dispatchedAt": ago(10), "lastScanAt": ago(5),
            "lastScan": "Delivery date is currently unavailable", "location": "Edgewood", "deliveredAt": ago(3),
            "events": [{"at": ago(4), "description": "FedEx: On FedEx vehicle for delivery", "location": "White Marsh, MD"},
                       {"at": ago(3), "description": "FedEx: Delivered", "location": "Phoenix, MD"}]}
    return {**base, **kw}


class JourneyFromPanelParcelsTest(unittest.TestCase):
    """Owner, 12 Dec 2026 (#8268 on the live site): the Journey listed Amazon's old number as a second dispatch, Amazon's
    stale scan as the latest one and no delivery, while the FedEx parcel below it said delivered."""

    def story(self, packages: list[dict[str, Any]], parts: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        story = production.with_parcels(production.order_story(parts or handed_to_fedex(), NOW), packages)
        assert story is not None
        return list(story["journey"])

    def test_a_hand_off_shows_one_dispatch_the_partners_latest_scan_and_the_delivery(self) -> None:
        lines = self.story([fedex_package()])
        by_key = {k: [s for s in lines if s["key"] == k] for k in production.PARCEL_KEYS}
        self.assertEqual([s["detail"] for s in by_key["dispatched"]], ["FedEx F1"])
        self.assertEqual([s["detail"] for s in by_key["scan"]], ["FedEx: Delivered, Phoenix, MD"])
        self.assertEqual([s["at"] for s in by_key["scan"]], [production.iso(production.ts(ago(3)))])
        self.assertEqual([s["detail"] for s in by_key["delivered"]], ["FedEx F1"])
        self.assertNotIn("TBA1", " ".join(s["detail"] for s in lines))
        self.assertEqual(lines[-1]["key"], "delivered")

    def test_the_parcels_own_last_scan_wins_when_it_is_newer_than_its_listed_scans(self) -> None:
        # # RBP8268: FedEx's stored list stopped at the local facility; the parcel itself already knew of the delivery
        lines = self.story([fedex_package(lastScanAt=ago(2), lastScan="Delivered", location="Phoenix, MD")])
        self.assertEqual([s["detail"] for s in lines if s["key"] == "scan"], ["Delivered, Phoenix, MD"])

    def test_without_scans_the_parcels_own_last_scan_is_used(self) -> None:
        lines = self.story([fedex_package(events=[], lastScanAt=ago(3), lastScan="Delivered", location="Phoenix, MD")])
        self.assertEqual([s["detail"] for s in lines if s["key"] == "scan"], ["Delivered, Phoenix, MD"])

    def test_the_order_lines_stay_and_waiting_stays_last(self) -> None:
        parts = [unsent(), parcel(fulfillment_status="PARTIALLY_FULFILLED", amazon_requested_at=ago(11))]
        story = production.order_story(parts, NOW, None, production.steps_by_order([step("press")]))
        assert story is not None
        before = [s["key"] for s in story["journey"] if s["key"] not in production.PARCEL_KEYS]
        after = production.with_parcels(story, [fedex_package(deliveredAt=None)])
        assert after is not None
        self.assertEqual([s["key"] for s in after["journey"] if s["key"] not in production.PARCEL_KEYS], before)
        self.assertEqual(after["journey"][-1]["key"], "waiting")
        self.assertEqual((after["stage"], after["step"]), (story["stage"], story["step"]))

    def test_an_old_parcel_the_panel_does_not_list_keeps_its_raw_lines(self) -> None:
        # reviewer, 12 Dec 2026: an Amazon box dispatched before the tracking window is not in the panel; its dispatch
        # stays in the journey beside the parcel the panel lists
        old = parcel(row_kind="amazon", row_id="a2", carrier_name="Amazon Logistics US", tracking_number="TBA9",
                     shipped_at=ago(50), last_scan_at=None, last_scan_text=None, last_scan_place=None)
        lines = self.story([fedex_package()], [*handed_to_fedex(), old])
        dispatched = [s["detail"] for s in lines if s["key"] == "dispatched"]
        self.assertEqual(sorted(dispatched), ["Amazon Logistics US TBA9", "FedEx F1"])  # never the taken-over TBA1

    def test_an_order_with_no_panel_parcels_keeps_the_raw_lines(self) -> None:
        # older than the tracking window: the panel has no parcels, the journey still tells what the rows know
        raw = self.story([])
        self.assertIn("Amazon Logistics US TBA1", [s["detail"] for s in raw if s["key"] == "dispatched"])
        self.assertIsNone(production.with_parcels(None, [fedex_package()]))

    def test_the_order_panel_builds_its_journey_from_its_parcels(self) -> None:
        d = {"order": "#R1", "brand": "ridhi", "packages": [fedex_package()], "annotation": None}
        with unittest.mock.patch.object(api, "order_journey_on", return_value=True), \
                unittest.mock.patch.object(api, "_production_steps", return_value={}), \
                unittest.mock.patch.object(api, "_order_story", return_value=production.order_story(handed_to_fedex(), NOW)):
            out = api._with_story(dataset([]), d)
        details = [s["detail"] for s in out["journey"]["journey"] if s["key"] == "dispatched"]
        self.assertEqual(details, ["FedEx F1"])


def delivered_at(when: datetime, **kw: Any) -> dict[str, Any]:
    """A parcel delivered at an exact moment."""
    return parcel(status="delivered", raw_status="DELIVERED", delivered_at=when.isoformat(),
                  shipped_at=(when - timedelta(days=3)).isoformat(), last_scan_at=when.isoformat(),
                  last_scan_text="Delivered", **kw)


def desk(on: bool) -> Any:
    """The setting SHIPPING_ORDER_JOURNEY, on or off, for one test."""
    return unittest.mock.patch.dict("os.environ", {"SHIPPING_ORDER_JOURNEY": "on" if on else ""})


class DeliveredSectionTest(unittest.TestCase):
    def setUp(self) -> None:
        open_db(":memory:")
        switch = desk(True)
        switch.start()
        self.addCleanup(switch.stop)

    def numbers(self, ds: board.Dataset, cat: str = "delivered") -> list[str]:
        return [r["order_number"] for r in board.select_rows(ds, cat=cat)]

    def test_lists_the_last_60_days_newest_first(self) -> None:
        ds = dataset([delivered(59.5, order_id=1, order_name="#1", row_id="a", tracking_number="A"),
                      delivered(1, order_id=2, order_name="#2", row_id="b", tracking_number="B"),
                      delivered(61, order_id=3, order_name="#3", row_id="c", tracking_number="C"),
                      parcel(order_id=4, order_name="#4", row_id="d", tracking_number="D")])
        self.assertEqual(self.numbers(ds), ["#2", "#1"])

    def test_the_60_days_are_india_calendar_days(self) -> None:
        # today is 12 Dec in India, so the window starts on 13 Oct (India): 20 minutes apart, either side of midnight
        first_day = datetime(2026, 10, 12, 18, 40, tzinfo=UTC)  # 13 Oct, 00:10 in India
        day_before = datetime(2026, 10, 12, 18, 20, tzinfo=UTC)  # 12 Oct, 23:50 in India
        ds = dataset([delivered_at(first_day, order_id=1, order_name="#1", row_id="a", tracking_number="A"),
                      delivered_at(day_before, order_id=2, order_name="#2", row_id="b", tracking_number="B")])
        self.assertEqual(self.numbers(ds), ["#1"])

    def test_switched_off_the_delivered_list_is_empty_as_before(self) -> None:
        ds = dataset([delivered(1, order_name="#2")])
        with desk(False):
            self.assertEqual(self.numbers(ds), [])

    def test_delivered_never_shows_in_the_active_list(self) -> None:
        ds = dataset([delivered(1, order_name="#2"), parcel(order_id=4, order_name="#4", row_id="d", tracking_number="D")])
        self.assertEqual(self.numbers(ds, ""), ["#4"])

    def test_the_search_box_filters_the_delivered_list(self) -> None:
        ds = dataset([delivered(1, order_id=1, order_name="#1", row_id="a", tracking_number="A"),
                      delivered(2, order_id=2, order_name="#2", row_id="b", tracking_number="B")])
        self.assertEqual([r["order_number"] for r in board.select_rows(ds, q="#2", cat="delivered")], ["#2"])

    def test_cancelled_orders_are_not_listed_as_delivered(self) -> None:
        ds = dataset([delivered(1, cancelled_at=ago(1), financial_status="REFUNDED")])
        self.assertEqual(self.numbers(ds), [])


class OrderSearchTest(unittest.TestCase):
    def setUp(self) -> None:
        open_db(":memory:")
        self.ds = dataset([
            unsent(order_id=1, order_name="#RBP10177", row_id="o1"),
            parcel(order_id=2, order_name="#RBP10200", row_id="t2", tracking_number="1Z999AA10123456784"),
            delivered(3, order_id=3, order_name="#RBP10300", row_id="t3", tracking_number="T3"),
            unsent(order_id=4, order_name="#RBP10178", row_id="o4", cancelled_at=ago(1)),
            unsent(store="CPC", order_id=5, order_name="#10177", row_id="o5"),
        ])

    def where(self, q: str) -> dict[str, str]:
        return {f["order"]: f["where"] for f in board.find_orders(self.ds, q)}

    def test_finds_an_order_not_dispatched_yet(self) -> None:
        self.assertEqual(self.where("RBP10177"), {"#RBP10177": "Not dispatched yet"})

    def test_finds_with_or_without_hash_and_case(self) -> None:
        self.assertEqual(self.where("#rbp10177"), self.where("RBP10177"))

    def test_finds_by_tracking_number(self) -> None:
        self.assertEqual(self.where("1z999aa1012"), {"#RBP10200": "Shipping: On track 0-3 days"})

    def test_says_delivered_and_cancelled(self) -> None:
        self.assertEqual(self.where("RBP10300"), {"#RBP10300": "Delivered"})
        self.assertEqual(self.where("RBP10178"), {"#RBP10178": "Cancelled"})

    def test_both_brands_on_all_one_brand_when_chosen(self) -> None:
        self.assertEqual(sorted(f["brand"] for f in board.find_orders(self.ds, "10177")), ["cpc", "ridhi"])
        cpc = dataset(self.ds.snap.rows, brand="cpc")
        self.assertEqual([f["order"] for f in board.find_orders(cpc, "10177")], ["#10177"])

    def test_fewer_than_three_characters_finds_nothing(self) -> None:
        self.assertEqual(board.find_orders(self.ds, "#1"), [])
        self.assertEqual(board.find_orders(self.ds, ""), [])

    def test_the_order_with_that_number_comes_before_tracking_matches(self) -> None:
        ds = dataset([unsent(order_id=1, order_name="#RBP8602", row_id="o1", placed_at=ago(30)),
                      *[parcel(order_id=10 + i, order_name=f"#RBP{900 + i}", row_id=f"t{i}", tracking_number=f"1Z8602{i:02d}",
                               placed_at=ago(5)) for i in range(12)],
                      unsent(order_id=2, order_name="#RBP18602", row_id="o2", placed_at=ago(40))])
        found = [f["order"] for f in board.find_orders(ds, "8602")]
        self.assertEqual(found[:2], ["#RBP8602", "#RBP18602"])
        self.assertEqual(len(found), board.FIND_LIMIT)

    def test_an_order_with_one_parcel_delivered_and_one_open_is_still_in_shipping(self) -> None:
        # #RBP8727 (12 Dec): one parcel delivered, the other only labelled at FedEx; it stays open (owner, 4 Dec)
        ds = dataset([delivered(5, order_id=8, order_name="#RBP8727", row_id="t1", tracking_number="DONE1", shipment_id="s1"),
                      parcel(order_id=8, order_name="#RBP8727", row_id="t2", tracking_number="OPEN2", shipment_id="s2")])
        where = {f["order"]: f["where"] for f in board.find_orders(ds, "8727")}["#RBP8727"]
        self.assertTrue(where.startswith("Shipping: "), where)
        self.assertTrue(where.endswith(" · 1 of 2 parcels delivered"), where)

    def test_a_partly_fulfilled_order_with_its_parcel_delivered_is_not_delivered(self) -> None:
        # #7157 (12 Dec): one FedEx parcel delivered, Shopify still partly fulfilled; the rest waits in production
        ds = dataset([delivered(5, order_id=8, order_name="#7157", fulfillment_status="PARTIALLY_FULFILLED")])
        where = {f["order"]: f["where"] for f in board.find_orders(ds, "7157")}["#7157"]
        self.assertEqual(where, board.PARTLY_SENT_LABEL)
        full = dataset([delivered(5, order_id=8, order_name="#7157")])
        self.assertEqual(board.find_orders(full, "7157")[0]["where"], "Delivered")

    def test_says_what_the_team_recorded_before_dispatch(self) -> None:
        board.annotate(self.ds, "#RBP10177", "production", "cancelled", "Asha")
        self.assertEqual(self.where("RBP10177"), {"#RBP10177": "Closed before dispatch: Cancelled"})
        board.annotate(self.ds, "#RBP10177", "production", "on_hold", "Asha", "customer")
        self.assertEqual(self.where("RBP10177"), {"#RBP10177": "Not dispatched yet, on hold"})

    def test_an_order_sent_before_the_tracking_window_is_never_called_not_dispatched(self) -> None:
        # the board follows parcels for TRACK_DAYS (120); this one left 130 days ago and never scanned as delivered
        old = parcel(order_id=7, order_name="#RBP7000", row_id="t7", tracking_number="OLD7", placed_at=ago(132),
                     shipped_at=ago(130))
        ds = dataset([old])
        self.assertEqual([f["where"] for f in board.find_orders(ds, "7000")], [board.UNTRACKED_LABEL])
        self.assertEqual(board.unsent_detail(ds, "#RBP7000")["sentUntracked"], board.UNTRACKED_LABEL)  # type: ignore[index]

    def test_an_order_not_sent_has_no_untracked_line(self) -> None:
        self.assertIsNone(board.unsent_detail(self.ds, "#RBP10177")["sentUntracked"])  # type: ignore[index]

    def test_at_most_five_orders(self) -> None:
        many = dataset([unsent(order_id=i, order_name=f"#R5{i:03d}", row_id=f"o{i}") for i in range(1, 15)])
        self.assertEqual(len(board.find_orders(many, "R5")), 0)  # two characters
        self.assertEqual(len(board.find_orders(many, "R50")), 5)  # owner, 12 Dec 2026


class UnsentOrderPanelTest(unittest.TestCase):
    def setUp(self) -> None:
        open_db(":memory:")

    def test_an_order_not_dispatched_opens_with_no_parcels_and_its_team_actions(self) -> None:
        d = board.unsent_detail(dataset([unsent()]), "#R1")
        assert d is not None
        self.assertEqual((d["packages"], d["brand"], d["check"]["fulfillment"]), ([], "ridhi", "UNFULFILLED"))
        self.assertEqual(d["annotation"]["notes"], [])
        self.assertNotIn("Austin", str(d))  # no address in the panel of an unsent order

    def test_an_unknown_order_has_no_panel(self) -> None:
        self.assertIsNone(board.unsent_detail(dataset([unsent()]), "#NOPE"))

    def test_a_number_both_brands_use_is_refused_on_all(self) -> None:
        ds = dataset([unsent(), unsent(store="CPC", row_id="o2")])
        with self.assertRaises(HttpError) as e:
            board.unsent_detail(ds, "#R1")
        self.assertEqual(e.exception.status, 409)
        d = board.unsent_detail(dataset([unsent(), unsent(store="CPC", row_id="o2")], brand="cpc"), "#R1")
        assert d is not None
        self.assertEqual(d["brand"], "cpc")

    def test_an_amazon_only_record_cannot_be_noted(self) -> None:
        d = board.unsent_detail(dataset([unsent(order_id=None, row_kind="amazon")]), "#R1")
        assert d is not None
        self.assertIsNone(d["annotation"])

    def test_cancelled_order_says_so(self) -> None:
        d = board.unsent_detail(dataset([unsent(cancelled_at=ago(1))]), "#R1")
        assert d is not None
        self.assertEqual(d["excluded"], "cancelled")


class ProductionActionTest(unittest.TestCase):
    def setUp(self) -> None:
        open_db(":memory:")
        self.ds = dataset([unsent()])

    def act(self, action: str, text: str = "", ref: str = "") -> dict[str, Any]:
        return board.annotate(self.ds, "#R1", action, text, "Asha", ref)

    def test_cancelled_is_saved_with_who_and_when(self) -> None:
        p = self.act("production", "cancelled")["annotation"]["production"]
        self.assertEqual((p["key"], p["label"], p["closes"], p["by"]), ("cancelled", "Cancelled", True, "Asha"))
        self.assertTrue(p["at"])

    def test_moved_and_on_hold_must_say_where_or_why(self) -> None:
        for outcome in ("moved", "on_hold"):
            with self.subTest(outcome=outcome):
                with self.assertRaises(HttpError) as e:
                    self.act("production", outcome, "   ")
                self.assertEqual(e.exception.status, 400)
        p = self.act("production", "on_hold", "  waiting   for customer ")["annotation"]["production"]
        self.assertEqual((p["ref"], p["closes"]), ("waiting for customer", False))

    def test_the_reason_is_cut_to_120_characters(self) -> None:
        p = self.act("production", "moved", "x" * 300)["annotation"]["production"]
        self.assertEqual(len(p["ref"]), 120)

    def test_unknown_outcome_is_refused(self) -> None:
        with self.assertRaises(HttpError) as e:
            self.act("production", "lost")
        self.assertEqual(e.exception.status, 400)

    def test_undo_clears_it(self) -> None:
        self.act("production", "refunded")
        self.assertIsNone(self.act("clear_production")["annotation"]["production"])

    def test_it_does_not_touch_the_shipping_outcome(self) -> None:
        a = self.act("production", "cancelled")["annotation"]
        self.assertIsNone(a["outcome"])

    def test_the_mark_reaches_the_in_production_page(self) -> None:
        self.act("production", "cancelled")
        page = production.production_board(production.board_rows(self.ds.snap, ("RBP",)), NOW, None, {},
                                           board._marks(("RBP",)))
        self.assertEqual(([o["order"] for o in page["closed"]], page["orders"]), (["#R1"], []))

    def test_an_order_not_in_shopify_cannot_be_marked(self) -> None:
        with self.assertRaises(HttpError) as e:
            board.annotate(self.ds, "#NOPE", "production", "cancelled", "Asha")
        self.assertEqual(e.exception.status, 404)

    def test_a_marks_row_from_before_has_no_outcome(self) -> None:
        run("INSERT INTO shipping_order_marks (store, order_id) VALUES ('RBP', 1)")
        self.assertIsNone(board.annotation("RBP", 1)["production"])


class RouteTest(unittest.TestCase):
    """The routes, with the setting SHIPPING_ORDER_JOURNEY off (as today) and on."""

    def setUp(self) -> None:
        open_db(":memory:")
        self.steps = [step("qc")]
        self.stock_asked: tuple[str, str] | None = None
        snap = board.Snapshot([unsent(), delivered(2, order_id=2, order_name="#R2", row_id="t2", tracking_number="TRK222")],
                              [], NOW)
        patches = [unittest.mock.patch.object(api, "_dataset", lambda brand, refresh=False: board.build(brand, NOW, snap)),
                   unittest.mock.patch.object(api, "_production_steps", lambda: production.steps_by_order(self.steps)),
                   unittest.mock.patch.object(api, "_read_order_stock", self.stock_read)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        app = FastAPI()

        @app.middleware("http")
        async def admin(request: Request, call_next):  # type: ignore[no-untyped-def]
            request.state.user = {"id": 1, "email": "a@b", "name": "Asha", "role": "admin"}
            return await call_next(request)

        @app.exception_handler(HttpError)
        async def refused(request: Request, e: HttpError) -> JSONResponse:
            return JSONResponse({"error": e.message}, status_code=e.status)

        app.include_router(api.shipping)
        self.client = TestClient(app)

    def stock_read(self, store: str, order: str) -> dict[str, Any]:
        """The view's answer, kept so a test can see which order of which store was asked for."""
        self.stock_asked = (store, order)
        return {"items": []}

    def call(self, switch: str, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        env = {"SHIPPING_ORDER_JOURNEY": switch, "SHIPPING_PRODUCTION_PAGE": "on"}
        with unittest.mock.patch.dict("os.environ", env), unittest.mock.patch.object(api, "audit"):
            return self.client.request(method, f"/api/shipping{path}", json=body)

    def test_switched_off_everything_is_as_before(self) -> None:
        self.assertEqual(self.call("", "GET", "/shipments/%23R1").status_code, 404)
        self.assertEqual(self.call("", "GET", "/shipments?cat=delivered").json()["rows"], [])
        csv = self.call("", "GET", "/export/shipments?cat=delivered").text
        self.assertEqual(len(csv.strip().splitlines()), 1)  # the header only
        self.assertEqual(self.call("", "GET", "/find?q=R1xx").json()["enabled"], False)
        page = self.call("", "GET", "/production").json()
        self.assertEqual((page["desk"], page["closed"]), (False, []))
        panel = self.call("", "GET", "/shipments/%23R2").json()
        self.assertNotIn("journey", panel)
        self.assertNotIn("stock", panel)
        self.assertIsNone(self.stock_asked)  # switched off, the stock view is never read

    def test_switched_off_the_save_route_takes_nothing_new(self) -> None:
        self.assertEqual(self.call("", "POST", "/shipments/%23R1/note", {"action": "check"}).status_code, 404)
        refused = self.call("", "POST", "/shipments/%23R2/note", {"action": "production", "text": "cancelled"})
        self.assertEqual((refused.status_code, refused.json()["error"]), (400, "Unknown action."))
        self.assertEqual(self.call("", "POST", "/shipments/%23R2/note", {"action": "check"}).status_code, 200)

    def test_switched_on_the_delivered_list_says_its_window(self) -> None:
        self.assertEqual(self.call("on", "GET", "/shipments?cat=delivered").json()["deliveredDays"],
                         board.DELIVERED_SHOWN_DAYS)

    def test_switched_on_an_unsent_order_opens_with_its_journey(self) -> None:
        d = self.call("on", "GET", "/shipments/%23R1").json()
        self.assertEqual(d["packages"], [])
        self.assertEqual([s["key"] for s in d["journey"]["journey"]], ["placed", "step", "waiting"])

    def test_a_not_started_order_shows_the_stock_of_its_own_store(self) -> None:
        self.steps = [step("planned")]
        self.assertEqual(self.call("on", "GET", "/shipments/%23R1").json()["stock"], {"items": []})
        self.assertEqual(self.stock_asked, ("RBP", "#R1"))

    def test_an_order_in_production_has_no_stock_card_and_no_stock_read(self) -> None:
        self.assertNotIn("stock", self.call("on", "GET", "/shipments/%23R1").json())  # at QC (owner, 12 Dec 2026)
        self.assertIsNone(self.stock_asked)

    def test_a_dispatched_order_has_no_stock_card(self) -> None:
        self.steps = []
        self.assertNotIn("stock", self.call("on", "GET", "/shipments/%23R2").json())
        self.assertIsNone(self.stock_asked)

    def test_no_stock_card_when_the_erp_steps_cannot_be_read(self) -> None:
        # every order would look "not started" (reviewer, 12 Dec 2026): none shows stock, the journey still shows
        with unittest.mock.patch.object(api, "_production_steps", lambda: None):
            d = self.call("on", "GET", "/shipments/%23R1").json()
        self.assertNotIn("stock", d)
        self.assertIn("journey", d)
        self.assertIsNone(self.stock_asked)

    def test_an_order_the_team_cancelled_has_no_stock_card(self) -> None:
        self.steps = []
        d = self.call("on", "POST", "/shipments/%23R1/note", {"action": "production", "text": "cancelled"}).json()
        self.assertNotIn("stock", d)
        self.assertIn("stock", self.call("on", "POST", "/shipments/%23R1/note", {"action": "clear_production"}).json())

    def test_a_save_answers_with_the_journey_too(self) -> None:
        d = self.call("on", "POST", "/shipments/%23R1/note", {"action": "production", "text": "on_hold", "ref": "customer"}).json()
        self.assertEqual(d["annotation"]["production"]["key"], "on_hold")
        self.assertIn("journey", d)

    def test_switched_on_the_search_and_delivered_answer(self) -> None:
        self.assertEqual(self.call("on", "GET", "/find?q=%23R2").json()["orders"], [])  # 2 characters
        self.assertEqual([o["where"] for o in self.call("on", "GET", "/find?q=trk22").json()["orders"]], ["Delivered"])
        self.assertEqual(self.call("on", "GET", "/find?q=R2TRK").json()["orders"], [])  # never across number and tracking
        self.assertEqual([r["order"] for r in self.call("on", "GET", "/shipments?cat=delivered").json()["rows"]], ["#R2"])

    def test_cancelled_on_the_panel_moves_the_order_to_closed(self) -> None:
        self.call("on", "POST", "/shipments/%23R1/note", {"action": "production", "text": "cancelled"})
        page = self.call("on", "GET", "/production").json()
        self.assertEqual(([o["order"] for o in page["closed"]], page["orders"]), (["#R1"], []))


if __name__ == "__main__":
    unittest.main()

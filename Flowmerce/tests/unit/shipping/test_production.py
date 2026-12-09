"""The Shipping "In production" page (production.py), from made-up flow_board rows. No network.

Owner's rules of 7 Dec 2026: orders not dispatched yet, by calendar days waiting in India time (0-4, 5-8, 9-12, 13+);
Amazon requests not shipped are "With Amazon"; partly fulfilled orders are tagged and listed; cancelled and refunded
orders are not."""
from __future__ import annotations

import unittest
import unittest.mock
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from flowmerce.modules.seo.db import open_db
from flowmerce.modules.shipping import api, board, production
from flowmerce.modules.shipping.supabase import SupabaseError

NOW = datetime(2026, 12, 7, 6, 30, tzinfo=UTC)          # 12:00 noon in India


def ago(days: float) -> str:
    return (NOW - timedelta(days=days)).isoformat()


def unsent_order(**kw: Any) -> dict[str, Any]:
    """A Shopify order with nothing dispatched (the board's "order" row)."""
    base = {"row_kind": "order", "row_id": "1", "store": "RBP", "order_id": 1, "order_name": "#R1", "placed_at": ago(3),
            "shipped_at": None, "status": None, "financial_status": "PAID", "fulfillment_status": "UNFULFILLED",
            "cancelled_at": None, "total": 80.0, "currency": "USD", "note_done": False,
            "ship_city": "Austin", "ship_state": "TX"}
    return {**base, **kw}


def amazon_request(**kw: Any) -> dict[str, Any]:
    """An order sent to Amazon (MCF): shipped_at stays empty until Amazon ships it."""
    return unsent_order(row_kind="amazon", row_id="1:1", amazon_status="Received", amazon_at=ago(2), **kw)


def sent_parcel(**kw: Any) -> dict[str, Any]:
    """A dispatched parcel of a fully fulfilled order."""
    base = unsent_order(row_kind="tracking", row_id="t1", fulfillment_status="FULFILLED", shipped_at=ago(1),
                        carrier_name="DHL Express", tracking_number="123", last_scan_at=ago(0.5),
                        last_scan_text="Departed", last_scan_place="Delhi")
    return {**base, **kw}


def listed(rows: list[dict[str, Any]], now: datetime = NOW) -> list[dict[str, Any]]:
    orders: list[dict[str, Any]] = production.production_board(rows, now)["orders"]
    return orders


class DaysWaitingTest(unittest.TestCase):
    def days(self, placed: str, now: str) -> int:
        return production.days_waiting(datetime.fromisoformat(placed), datetime.fromisoformat(now))

    def test_placed_today_is_day_zero(self) -> None:
        self.assertEqual(self.days("2026-12-07T00:01:00+05:30", "2026-12-07T23:59:00+05:30"), 0)

    def test_counts_calendar_days_not_24_hour_periods(self) -> None:
        # placed at 11:30 pm, looked at 40 minutes later: the next day, so 1
        self.assertEqual(self.days("2026-12-06T23:30:00+05:30", "2026-12-07T00:10:00+05:30"), 1)

    def test_counts_in_india_time_not_utc(self) -> None:
        # 19:00 UTC on 6 Dec is 00:30 on 7 Dec in India: placed today
        self.assertEqual(self.days("2026-12-06T19:00:00+00:00", "2026-12-07T10:00:00+00:00"), 0)

    def test_month_end(self) -> None:
        self.assertEqual(self.days("2026-11-30T22:00:00+05:30", "2026-12-01T09:00:00+05:30"), 1)

    def test_never_negative(self) -> None:
        self.assertEqual(self.days("2026-12-08T10:00:00+05:30", "2026-12-07T10:00:00+05:30"), 0)


class GroupTest(unittest.TestCase):
    def test_group_edges(self) -> None:
        expected = {0: "0_4", 4: "0_4", 5: "5_8", 8: "5_8", 9: "9_12", 12: "9_12", 13: "13_plus", 60: "13_plus"}
        for days, group in expected.items():
            with self.subTest(days=days):
                self.assertEqual(production.group_of(days), group)


class WhoIsListedTest(unittest.TestCase):
    def test_unsent_order_is_listed_as_not_dispatched(self) -> None:
        [row] = listed([unsent_order()])
        self.assertEqual((row["order"], row["brand"], row["days"], row["group"]), ("#R1", "ridhi", 3, "0_4"))
        self.assertEqual((row["stage"], row["stageLabel"], row["partial"]), ("not_sent", "Not dispatched", False))

    def test_amazon_request_not_shipped_is_with_amazon(self) -> None:
        [row] = listed([amazon_request()])
        self.assertEqual((row["stage"], row["stageLabel"], row["amazonStatus"]), ("with_amazon", "With Amazon", "Received"))

    def test_amazon_shipped_is_not_in_production(self) -> None:
        self.assertEqual(listed([amazon_request(shipped_at=ago(1))]), [])

    def test_fully_fulfilled_order_is_not_listed(self) -> None:
        self.assertEqual(listed([sent_parcel()]), [])

    def test_partly_fulfilled_order_is_listed_and_tagged(self) -> None:
        for status in ("PARTIALLY_FULFILLED", "partial"):
            with self.subTest(status=status):
                [row] = listed([sent_parcel(fulfillment_status=status)])
                self.assertTrue(row["partial"])
                self.assertEqual(row["stage"], "not_sent")

    def test_cancelled_refunded_and_partly_refunded_are_left_out(self) -> None:
        for kw in ({"cancelled_at": ago(1)}, {"financial_status": "REFUNDED"},
                   {"financial_status": "PARTIALLY_REFUNDED"}):
            with self.subTest(**kw):
                self.assertEqual(listed([unsent_order(**kw)]), [])

    def test_partly_shipped_order_is_listed_at_any_age(self) -> None:
        # the database keeps orders with nothing sent for 60 days; a partly shipped order is never dropped silently
        [row] = listed([sent_parcel(fulfillment_status="PARTIALLY_FULFILLED", placed_at=ago(75))])
        self.assertEqual((row["days"], row["group"]), (75, "13_plus"))

    def test_order_the_board_counts_as_sent_is_left_out(self) -> None:
        # out-of-stock note or Amazon MCF location: the board counts it as sent from Amazon (owner, 2 Dec)
        parcel = sent_parcel(fulfillment_status="PARTIALLY_FULFILLED")
        for why in ("note", "amazon|tiktok"):
            with self.subTest(why=why):
                sent = production.sent_by_board({1: why})
                self.assertEqual(production.production_board([parcel], NOW, sent)["orders"], [])

    def test_part_sent_by_hand_from_shop_location_keeps_the_rest_listed(self) -> None:
        # Ridhi's usual location: the hand-sent part says nothing about the items still being made
        parcel = sent_parcel(fulfillment_status="PARTIALLY_FULFILLED")
        for why in ("shop", "shop_tracked"):
            with self.subTest(why=why):
                board = production.production_board([parcel], NOW, production.sent_by_board({1: why}))
                self.assertEqual(len(board["orders"]), 1)

    def test_split_order_with_its_other_part_at_amazon_is_with_amazon(self) -> None:
        # India sent one parcel; the team's MCF note says Amazon has the rest and has not shipped it (owner, 5 Dec)
        [row] = listed([sent_parcel(fulfillment_status="PARTIALLY_FULFILLED", amazon_status="Received", amazon_at=ago(2))])
        self.assertEqual((row["stage"], row["partial"]), ("with_amazon", True))
        self.assertIn("amazon", [s["key"] for s in row["journey"]])

    def test_split_order_whose_amazon_part_shipped_is_not_waiting(self) -> None:
        for note in ("Shipped", "Complete"):
            with self.subTest(note=note):
                self.assertEqual(listed([sent_parcel(fulfillment_status="PARTIALLY_FULFILLED", amazon_status=note)]), [])

    def test_partly_sent_order_whose_sent_parcel_is_amazons_waits_here(self) -> None:
        # live, 7 Dec 2026: the sent parcel is Amazon's own (its words say delivered); the rest is not at Amazon
        amazon_parcel = sent_parcel(fulfillment_status="PARTIALLY_FULFILLED", tracking_number="TBA335", amazon_tracking="TBA335",
                                    amazon_status="Package delivered near the front door or porch.", amazon_at=ago(1))
        [row] = listed([amazon_parcel])
        self.assertEqual((row["stage"], row["amazonStatus"]), ("not_sent", ""))
        self.assertNotIn("amazon", [s["key"] for s in row["journey"]])

    def test_fully_fulfilled_order_with_an_amazon_note_is_not_listed(self) -> None:
        self.assertEqual(listed([sent_parcel(amazon_status="Processing", amazon_at=ago(2))]), [])

    def test_split_order_whose_amazon_part_was_cancelled_waits_here(self) -> None:
        [row] = listed([sent_parcel(fulfillment_status="PARTIALLY_FULFILLED", amazon_status="Cancelled")])
        self.assertEqual(row["stage"], "not_sent")

    def test_order_without_placed_date_is_counted_not_shown_as_day_zero(self) -> None:
        board = production.production_board([unsent_order(placed_at=None)], NOW)
        self.assertEqual((board["orders"], board["undated"]), ([], 1))

    def test_same_order_number_in_both_brands_is_two_orders(self) -> None:
        rows = listed([unsent_order(store="RBP", order_id=5798, order_name="#5798"),
                       unsent_order(store="CPC", order_id=9001, order_name="#5798")])
        self.assertEqual(sorted(r["brand"] for r in rows), ["cpc", "ridhi"])


def amazon_package(**kw: Any) -> dict[str, Any]:
    """One package of Amazon's own MCF data (amazon_mcf.load) for order #R1 of Ridhi."""
    base = {"store": "RBP", "displayable_order_id": "R1", "sfo_id": "S1", "package_number": 1, "order_status": "Complete",
            "shipment_status": "SHIPPED", "tracking_number": "TBA123", "carrier_code": "AMZN_US", "shipped_at": ago(1),
            "received_at": ago(2), "tracking_status": "IN_TRANSIT", "last_event_at": ago(0.5)}
    return {**base, **kw}


class AmazonOwnDataTest(unittest.TestCase):
    """Amazon's own MCF data wins over the team's note, as on the Shipping board (board_rows = board.build's first step)."""

    def board(self, rows: list[dict[str, Any]], packages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        snap = board.Snapshot(rows, [], NOW, mcf=packages)
        return listed(production.board_rows(snap, ("RBP",)))

    def test_amazon_shipped_it_although_the_note_says_nothing(self) -> None:
        self.assertEqual(self.board([unsent_order()], [amazon_package()]), [])

    def test_amazon_shipped_it_although_the_note_says_received(self) -> None:
        self.assertEqual(self.board([amazon_request()], [amazon_package()]), [])

    def test_amazon_has_it_but_has_not_shipped(self) -> None:
        pending = amazon_package(order_status="Received", shipment_status="", tracking_number=None, shipped_at=None)
        [row] = self.board([unsent_order()], [pending])
        self.assertEqual(row["stage"], "with_amazon")
        self.assertEqual([s["key"] for s in row["journey"]].count("amazon"), 1)

    def test_one_package_delivered_one_still_at_amazon_shows_the_waiting_word(self) -> None:
        delivered = amazon_package(tracking_status="DELIVERED", tracking_status_text="Package delivered.")
        pending = amazon_package(sfo_id="S2", package_number=1, order_status="Planning", shipment_status="",
                                 tracking_number=None, shipped_at=None)
        [row] = self.board([unsent_order()], [delivered, pending])
        self.assertEqual((row["stage"], row["amazonStatus"]), ("with_amazon", "Planning"))

    def test_amazon_delivered_it_without_a_ship_date(self) -> None:
        # live data, 7 Dec 2026: tracking number and "Package delivered", but no ship date
        delivered = amazon_package(shipped_at=None, shipment_status="", tracking_status="DELIVERED",
                                   tracking_status_text="Package delivered near the front door or porch.")
        self.assertEqual(self.board([unsent_order()], [delivered]), [])

    def test_amazon_cancelled_it_so_it_is_back_to_not_dispatched(self) -> None:
        cancelled = amazon_package(order_status="Cancelled", shipment_status="", tracking_number=None, shipped_at=None)
        [row] = self.board([amazon_request()], [cancelled])
        self.assertEqual((row["stage"], row["amazonStatus"]), ("not_sent", "Amazon order cancelled"))

    def test_only_the_chosen_store(self) -> None:
        snap = board.Snapshot([unsent_order(store="CPC")], [], NOW)
        self.assertEqual(production.board_rows(snap, ("RBP",)), [])


class BoardTest(unittest.TestCase):
    def test_groups_count_every_order_once_and_longest_wait_comes_first(self) -> None:
        rows = [unsent_order(order_id=i, order_name=f"#R{i}", placed_at=ago(d)) for i, d in enumerate((0, 4, 5, 9, 13, 20))]
        board = production.production_board(rows, NOW)
        self.assertEqual({g["key"]: g["count"] for g in board["groups"]}, {"0_4": 2, "5_8": 1, "9_12": 1, "13_plus": 2})
        self.assertEqual(board["total"], 6)
        self.assertEqual([r["days"] for r in board["orders"]], [20, 13, 9, 5, 4, 0])

    def test_empty_board(self) -> None:
        board = production.production_board([], NOW)
        self.assertEqual((board["total"], board["orders"]), (0, []))
        self.assertEqual([g["count"] for g in board["groups"]], [0, 0, 0, 0])

    def test_no_customer_address_reaches_the_page(self) -> None:
        [row] = listed([unsent_order()])
        self.assertNotIn("Austin", str(row))


class JourneyTest(unittest.TestCase):
    def test_partly_sent_order_shows_its_parcel_then_waits(self) -> None:
        [row] = listed([sent_parcel(fulfillment_status="PARTIALLY_FULFILLED", placed_at=ago(6))])
        self.assertEqual([s["key"] for s in row["journey"]], ["placed", "dispatched", "scan", "waiting"])
        self.assertEqual(row["journey"][1]["detail"], "DHL Express 123")
        self.assertEqual(row["journey"][2]["detail"], "Departed, Delhi")
        self.assertEqual(row["journey"][-1]["label"], "Waiting to be dispatched")

    def test_amazon_order_shows_when_it_went_to_amazon(self) -> None:
        [row] = listed([amazon_request()])
        self.assertEqual([s["key"] for s in row["journey"]], ["placed", "amazon", "waiting"])
        self.assertEqual(row["journey"][-1]["label"], "Waiting for Amazon to ship it")

    def test_steps_are_in_time_order(self) -> None:
        parcel = sent_parcel(fulfillment_status="PARTIALLY_FULFILLED", shipped_at=ago(2), last_scan_at=ago(1),
                             delivered_at=ago(0.2))
        [row] = listed([parcel])
        times = [s["at"] for s in row["journey"] if s["at"]]
        self.assertEqual(times, sorted(times))
        self.assertIn("delivered", [s["key"] for s in row["journey"]])


def erp_step(**kw: Any) -> dict[str, Any]:
    """One row of the ERP view flowmerce.order_production_stage."""
    base = {"store": "RBP", "order_id": 1, "erp_order_no": "SO-1", "stage": "cutting", "stage_rank": 3, "stage_at": ago(1), "lines": 2, "lines_ready": 1,
            "waiting_for_printer": False, "out_of_stock": False}
    return {**base, **kw}


def with_steps(rows: list[dict[str, Any]], steps: list[dict[str, Any]] | None) -> dict[str, Any]:
    known = None if steps is None else production.steps_by_order(steps)
    return production.production_board(rows, NOW, None, known)


class ProductionStepTest(unittest.TestCase):
    """Phase 2 (owner, 7 Dec 2026): where each waiting order is in making, from the ERP."""

    def test_order_shows_its_erp_step_and_when_it_got_there(self) -> None:
        [row] = with_steps([unsent_order()], [erp_step()])["orders"]
        self.assertEqual((row["step"], row["stepLabel"], row["stepAt"]), ("cutting", "Cutting", board.iso(NOW - timedelta(days=1))))

    def test_step_sits_in_the_journey_in_time_order_and_waiting_stays_last(self) -> None:
        [row] = with_steps([unsent_order()], [erp_step()])["orders"]
        self.assertEqual([s["key"] for s in row["journey"]], ["placed", "step", "waiting"])
        self.assertEqual(row["journey"][1]["detail"], "1 of 2 items ready")

    def test_step_before_a_parcel_already_sent_comes_before_it_in_the_journey(self) -> None:
        [row] = with_steps([sent_parcel(fulfillment_status="PARTIALLY_FULFILLED", last_scan_at=None)],
                           [erp_step(stage_at=ago(2))])["orders"]
        self.assertEqual([s["key"] for s in row["journey"]], ["placed", "step", "dispatched", "waiting"])

    def test_nothing_recorded_yet_has_no_time_so_it_is_not_in_the_journey(self) -> None:
        [row] = with_steps([unsent_order()], [erp_step(stage="no_step", stage_at=None)])["orders"]
        self.assertEqual(row["stepLabel"], "Nothing recorded yet")
        self.assertEqual([s["key"] for s in row["journey"]], ["placed", "waiting"])

    def test_order_with_two_erp_rows_is_at_its_slowest_with_every_item_and_flag(self) -> None:
        rows = [erp_step(erp_order_no="A", stage="press", stage_rank=6, lines=1, lines_ready=0, out_of_stock=True),
                erp_step(erp_order_no="B", stage="planned", stage_rank=1, lines=2, lines_ready=1, stage_at=ago(2))]
        for steps in (rows, rows[::-1]):
            with self.subTest(first=steps[0]["erp_order_no"]):
                [row] = with_steps([unsent_order()], steps)["orders"]
                self.assertEqual((row["step"], row["outOfStock"]), ("planned", True))
                self.assertEqual(row["journey"][1]["detail"], "1 of 3 items ready")

    def test_two_erp_rows_at_the_same_step_show_the_earlier_time(self) -> None:
        rows = [erp_step(erp_order_no="A", stage_at=ago(1)), erp_step(erp_order_no="B", stage_at=ago(4))]
        for steps in (rows, rows[::-1]):
            with self.subTest(first=steps[0]["erp_order_no"]):
                [row] = with_steps([unsent_order()], steps)["orders"]
                self.assertEqual(row["stepAt"], board.iso(NOW - timedelta(days=4)))

    def test_flags_for_printer_and_out_of_stock(self) -> None:
        [row] = with_steps([unsent_order()], [erp_step(waiting_for_printer=True, out_of_stock=True)])["orders"]
        self.assertEqual((row["printer"], row["outOfStock"]), (True, True))

    def test_order_the_erp_does_not_know_shows_no_step(self) -> None:
        [row] = with_steps([unsent_order()], [erp_step(order_id=5)])["orders"]
        self.assertEqual((row["step"], row["printer"], row["outOfStock"]), (None, False, False))
        self.assertNotIn("step", [s["key"] for s in row["journey"]])

    def test_same_order_id_in_the_other_store_is_not_matched(self) -> None:
        [row] = with_steps([unsent_order()], [erp_step(store="CPC")])["orders"]
        self.assertIsNone(row["step"])

    def test_a_step_word_the_page_does_not_know_shows_no_step(self) -> None:
        [row] = with_steps([unsent_order()], [erp_step(stage="painting")])["orders"]
        self.assertIsNone(row["step"])

    def test_page_says_whether_the_steps_could_be_read(self) -> None:
        self.assertTrue(with_steps([unsent_order()], [])["stepsShown"])
        self.assertFalse(with_steps([unsent_order()], None)["stepsShown"])

    def test_the_order_row_it_was_given_is_not_changed(self) -> None:
        [row] = with_steps([unsent_order()], None)["orders"]
        before = dict(row)
        production.with_step(row, erp_step())
        self.assertEqual(row, before)


class FakeErp:
    """Stands in for the Supabase client: answers the ERP view, or fails as Supabase can."""

    def __init__(self, rows: list[dict[str, Any]], fail: bool = False) -> None:
        self.rows, self.fail = rows, fail
        self.asked: list[tuple[str, list[tuple[str, str]]]] = []

    def select(self, table: str, params: list[tuple[str, str]], *, offset: int = 0, limit: int = 1000) -> Any:
        self.asked.append((table, params))
        if self.fail:
            raise SupabaseError("connection_failed", "Could not reach Supabase (ConnectError).")
        return unittest.mock.Mock(rows=self.rows[offset:offset + limit])


class RouteTest(unittest.TestCase):
    """GET /api/shipping/production: off by default, and shows only the brand asked for."""

    @classmethod
    def setUpClass(cls) -> None:
        open_db(":memory:")

    def setUp(self) -> None:
        # #R9 has nothing sent in Shopify, but Amazon's own data says Amazon shipped it: not in production
        rows = [unsent_order(store="RBP", order_id=1, order_name="#R1"),
                unsent_order(store="CPC", order_id=2, order_name="#C2"),
                unsent_order(store="RBP", order_id=9, order_name="#R9")]
        snap = board.Snapshot(rows, [], NOW, mcf=[amazon_package(displayable_order_id="R9")])
        self.built: list[str] = []

        def dataset(brand: str, refresh: bool = False) -> board.Dataset:
            self.built.append(brand)
            return board.build(brand, NOW, snap)

        self.patch = unittest.mock.patch.object(api, "_dataset", dataset)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.erp = FakeErp([erp_step(store="RBP", order_id=1, stage="press")])
        erp = unittest.mock.patch.object(api, "client", lambda: self.erp)
        erp.start()
        self.addCleanup(erp.stop)
        api.forget_production_steps()
        self.addCleanup(api.forget_production_steps)
        app = FastAPI()

        @app.middleware("http")
        async def admin(request: Request, call_next):  # type: ignore[no-untyped-def]
            request.state.user = {"id": 1, "email": "a@b", "name": "Admin", "role": "admin"}
            return await call_next(request)

        app.include_router(api.shipping)
        self.client = TestClient(app)

    def get(self, switch: str, brand: str) -> dict[str, Any]:
        with unittest.mock.patch.dict("os.environ", {"SHIPPING_PRODUCTION_PAGE": switch}):
            return self.client.get(f"/api/shipping/production?brand={brand}").json()  # type: ignore[no-any-return]

    def test_switched_off_reads_nothing(self) -> None:
        got = self.get("", "all")
        self.assertEqual(got["enabled"], False)
        self.assertNotIn("orders", got)
        self.assertEqual(self.built, [])

    def test_switched_on_shows_only_the_chosen_brand(self) -> None:
        got = self.get("on", "ridhi")
        self.assertEqual((got["enabled"], got["source"]["state"]), (True, "ok"))
        self.assertEqual([o["order"] for o in got["orders"]], ["#R1"])
        self.assertEqual(sorted(o["brand"] for o in self.get("on", "all")["orders"]), ["cpc", "ridhi"])

    def test_steps_come_from_the_erp_view_and_match_the_chosen_brand_only(self) -> None:
        self.erp.rows.append(erp_step(store="CPC", order_id=1, stage="qc"))      # same id in the other brand
        got = self.get("on", "ridhi")
        self.assertEqual((got["stepsShown"], [o["step"] for o in got["orders"]]), (True, ["press"]))
        self.assertEqual(self.erp.asked[0][0], "order_production_stage")

    def test_erp_not_readable_still_shows_the_orders_without_steps(self) -> None:
        self.erp.fail = True
        with self.assertLogs("flowmerce.modules.shipping.api", "WARNING"):
            got = self.get("on", "all")
        self.assertEqual((got["stepsShown"], len(got["orders"])), (False, 2))
        self.assertTrue(all(o["step"] is None for o in got["orders"]))

    def test_steps_are_read_once_for_five_minutes_whatever_the_brand(self) -> None:
        self.get("on", "ridhi")
        self.get("on", "cpc")
        self.get("on", "all")
        self.assertEqual(len(self.erp.asked), 1)

    def test_refresh_now_reads_the_steps_again(self) -> None:
        self.get("on", "ridhi")
        with unittest.mock.patch.object(api.service, "refresh", return_value={"result": {}}),                 unittest.mock.patch.object(api.board, "snapshot"):
            self.assertEqual(self.client.post("/api/shipping/refresh").status_code, 200)
        self.get("on", "ridhi")
        self.assertEqual(len(self.erp.asked), 2)

    def test_more_than_one_page_of_steps_is_read_in_full(self) -> None:
        self.erp.rows = [erp_step(order_id=1000 + i) for i in range(1000)] + [erp_step(order_id=1, stage="qc")]
        got = self.get("on", "ridhi")
        self.assertEqual((len(self.erp.asked), got["orders"][0]["step"]), (2, "qc"))


class KeptStepsTest(unittest.TestCase):
    """The ERP's production steps are kept for STEPS_KEEP_SECONDS (owner, 7 Dec 2026)."""

    def setUp(self) -> None:
        self.erp = FakeErp([erp_step()])
        erp = unittest.mock.patch.object(api, "client", lambda: self.erp)
        erp.start()
        self.addCleanup(erp.stop)
        api.forget_production_steps()
        self.addCleanup(api.forget_production_steps)
        self.now = 1000.0

    def steps(self, after: float) -> Any:
        return api._production_steps(lambda: self.now + after)

    def test_kept_until_just_before_five_minutes(self) -> None:
        self.steps(0)
        self.assertIsNotNone(self.steps(api.STEPS_KEEP_SECONDS - 1))
        self.assertEqual(len(self.erp.asked), 1)

    def test_read_again_at_five_minutes(self) -> None:
        self.steps(0)
        self.steps(api.STEPS_KEEP_SECONDS)
        self.assertEqual(len(self.erp.asked), 2)

    def test_a_failed_read_is_not_kept(self) -> None:
        self.erp.fail = True
        with self.assertLogs("flowmerce.modules.shipping.api", "WARNING"):
            self.assertIsNone(self.steps(0))
        self.erp.fail = False
        self.assertIsNotNone(self.steps(1))
        self.assertEqual(len(self.erp.asked), 2)

    def test_forgetting_makes_the_next_request_read_again(self) -> None:
        self.steps(0)
        api.forget_production_steps()
        self.steps(1)
        self.assertEqual(len(self.erp.asked), 2)


if __name__ == "__main__":
    unittest.main()

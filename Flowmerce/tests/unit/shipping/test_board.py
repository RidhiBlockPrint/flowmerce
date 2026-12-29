"""The Shipping page figures (board.py), from synthetic flow_board rows. No network: the snapshot is built by hand."""
from __future__ import annotations

import csv
import io
import unittest
import unittest.mock
from datetime import UTC, datetime, timedelta

from flowmerce.modules.seo.db import open_db
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping import board

NOW = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)


def ago(days: float) -> str:
    return (NOW - timedelta(days=days)).isoformat()


def row(**kw):
    base = {"row_kind": "tracking", "row_id": kw.get("row_id", kw.get("tracking_number", "x")), "tracking_id": None,
            "store": "RBP", "order_id": 1, "order_name": "#R1", "placed_at": ago(12), "kind": "india",
            "carrier_name": "DHL Express", "tracking_number": "T1", "track_url": "u", "status": "in_transit",
            "raw_status": "IN_TRANSIT", "source": "shopify", "shipped_at": ago(10), "last_scan_at": ago(1),
            "last_scan_place": "X", "last_scan_text": "Departed", "delivered_at": None, "eta": None,
            "last_check_ok_at": ago(0.1), "team_mark": None, "team_mark_at": None, "open_exceptions": 0,
            "total": 50.0, "currency": "USD", "financial_status": "PAID", "fulfillment_status": "FULFILLED",
            "cancelled_at": None, "ship_city": "Austin", "ship_state": "TX", "note_done": False}
    base.update(kw)
    return base


def snap(rows, feeds=None):
    return board.Snapshot(rows, feeds if feeds is not None else
                          [{"source": "shopify", "kind": "import", "store": None, "last_ok_at": ago(0.05), "last_status": "ok"}], NOW)


class BoardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        open_db(":memory:")

    def ds(self, rows, brand="all", feeds=None):
        return board.build(brand, now=NOW, snap=snap(rows, feeds))

    def test_clock_runs_from_the_last_carrier_scan(self):
        d = self.ds([
            row(row_id="a", tracking_number="A", order_name="#1", shipped_at=ago(10), last_scan_at=ago(1)),   # scanned yesterday
            row(row_id="b", tracking_number="B", order_name="#2", shipped_at=ago(12), last_scan_at=ago(5)),   # yellow
            row(row_id="c", tracking_number="C", order_name="#3", shipped_at=ago(20), last_scan_at=ago(7)),   # orange
            row(row_id="e", tracking_number="E", order_name="#6", shipped_at=ago(15), last_scan_at=ago(10)),  # critical
            row(row_id="f", tracking_number="F", order_name="#7", shipped_at=ago(2), last_scan_at=None),      # no scan: from dispatch
            row(row_id="o", row_kind="order", order_name="#4", placed_at=ago(3), tracking_number=None,        # not sent: not tracked
                carrier_name=None, status=None, shipped_at=None, last_scan_at=None),
            row(row_id="d", tracking_number="D", order_name="#5", status="delivered", delivered_at=ago(2)),
        ])
        cats = {r["order_number"]: r["cat"] for r in d.rows}
        self.assertEqual(cats, {"#1": "on_track", "#2": "yellow", "#3": "orange", "#6": "red", "#7": "on_track", "#5": "delivered"})
        self.assertNotIn("#4", {r["order_number"] for r in d.everything})
        s = board.summary(d)
        self.assertEqual(s["activeTotal"], 5)
        self.assertEqual((s["stage"]["dispatched"], s["delivered"]), (5, 1))
        self.assertIn("1 shipment(s) have had no carrier update for 9+ days", s["banner"])

    def test_amazon_parcels_older_than_45_days_are_not_shown(self):
        d = self.ds([
            row(row_id="a", tracking_number="A", order_name="#1", carrier_name="Amazon Logistics US", shipped_at=ago(50),
                last_scan_at=ago(46)),                                                  # Amazon, 50 days: hidden
            row(row_id="b", tracking_number="B", order_name="#2", carrier_name="Amazon Logistics US", shipped_at=ago(40),
                last_scan_at=ago(30)),                                                  # Amazon, 40 days: shown
            row(row_id="c", tracking_number="C", order_name="#3", carrier_name="USPS", shipped_at=ago(50), last_scan_at=ago(46),
                amazon_ref="SFO1", amazon_tracking="C"),                                # sent by Amazon via USPS: hidden
            row(row_id="e", tracking_number="E", order_name="#4", shipped_at=ago(50), last_scan_at=ago(46)),  # DHL: shown
            row(row_id="f", tracking_number="F", order_name="#5", carrier_name="USPS", shipped_at=ago(50), last_scan_at=ago(46),
                amazon_ref="SFO2", amazon_tracking="Z"),                                # the team's own USPS parcel: shown
        ])
        self.assertEqual(sorted(r["order_number"] for r in d.everything), ["#2", "#4", "#5"])

    def test_out_of_stock_orders_sent_from_amazon_are_delivered(self):
        rows = [
            row(row_id="a", tracking_number="A", order_id=11, order_name="#1", shipped_at=ago(30), last_scan_at=ago(20)),
            row(row_id="b", tracking_number="B", order_id=12, order_name="#2", shipped_at=ago(30), last_scan_at=ago(20)),
            row(row_id="c", tracking_number="C", order_id=13, order_name="#3", shipped_at=ago(30), last_scan_at=ago(20)),
            row(row_id="e", tracking_number="E", order_id=14, order_name="#4", carrier_name="Unknown carrier",
                status="pending", shipped_at=ago(30), last_scan_at=None),
            # Shop location with real tracking: delivered once the carrier's scans stopped 30+ days ago
            row(row_id="f", tracking_number="F", order_id=15, order_name="#5", carrier_name="FedEx", shipped_at=ago(90),
                last_scan_at=ago(31)),
            row(row_id="g", tracking_number="G", order_id=16, order_name="#6", carrier_name="FedEx", shipped_at=ago(40),
                last_scan_at=ago(20)),                                                   # moved 20 days ago: tracked
        ]
        sn = snap(rows)
        sn.stock_orders = {11: "note", 12: "amazon", 14: "shop", 15: "shop_tracked", 16: "shop_tracked"}
        d = board.build("all", now=NOW, snap=sn)
        self.assertEqual(sorted(r["order_number"] for r in d.active), ["#3", "#6"])
        done = {r["order_number"]: r for r in d.everything if r["cat"] == "delivered"}
        self.assertEqual(sorted(done), ["#1", "#2", "#4", "#5"])
        self.assertIn("Shop location", done["#4"]["deliveredBy"]["detail"])
        self.assertIn("30+ days", done["#5"]["deliveredBy"]["detail"])
        self.assertIn("out of stock", done["#1"]["deliveredBy"]["detail"])
        self.assertIn("Amazon MCF", done["#2"]["deliveredBy"]["detail"])
        self.assertTrue(board.OUT_OF_STOCK_RE.search("1 PENDING OUT OF STOCK"))
        self.assertFalse(board.OUT_OF_STOCK_RE.search("IN STOCK"))

    def test_aftn_parcels_are_named_and_delivered(self):
        rows = [
            row(row_id="a", tracking_number="AFTN5491446251", order_id=21, order_name="#21", carrier_name="Unknown carrier",
                status="pending", shipped_at=ago(40), last_scan_at=None),             # a TikTok order
            row(row_id="b", tracking_number="AFTN5739560721", order_id=22, order_name="#22", carrier_name="UPS",
                status="pending", shipped_at=ago(30), last_scan_at=None),             # a web order
            row(row_id="c", tracking_number="C", order_id=23, order_name="#23", shipped_at=ago(5), last_scan_at=ago(1)),
        ]
        sn = snap(rows)
        sn.stock_orders = {21: "tiktok", 23: "tiktok"}                             # TikTok alone closes nothing
        d = board.build("all", now=NOW, snap=sn)
        self.assertEqual([r["order_number"] for r in d.active], ["#23"])
        by = {r["order_number"]: r for r in d.everything}
        self.assertEqual((by["#21"]["carrier_name"], by["#22"]["carrier_name"]), ("TikTok (Amazon shipping)", "Amazon shipping"))
        self.assertIn("AFTN", by["#21"]["deliveredBy"]["detail"])
        d2 = board.build("all", now=NOW, snap=snap(rows))                         # Shopify not read: still closed
        self.assertEqual([r["order_number"] for r in d2.active], ["#23"])

    def test_dhl_numbers_dhl_never_reported_on_are_delivered(self):
        d = self.ds([
            row(row_id="a", tracking_number="8695920940", order_id=31, order_name="#31", carrier_name="DHL Express",
                status="pending", shipped_at=ago(20), last_scan_at=None),             # no word from DHL: delivered
            row(row_id="b", tracking_number="2375773153", order_id=32, order_name="#32", carrier_name="DHL Express",
                status="pending", shipped_at=ago(1), last_scan_at=None),              # inside the grace days: open
            row(row_id="c", tracking_number="5984331684", order_id=33, order_name="#33", carrier_name="DHL Express",
                shipped_at=ago(20), last_scan_at=ago(12)),                            # DHL scanned it: on the clock
            row(row_id="e", tracking_number="E1", order_id=34, order_name="#34", carrier_name="Unknown carrier",
                status="pending", shipped_at=ago(20), last_scan_at=None),             # not DHL: still Invalid
        ])
        self.assertEqual(sorted(r["order_number"] for r in d.active), ["#32", "#33", "#34"])
        by = {r["order_number"]: r for r in d.everything}
        self.assertIn("DHL", by["#31"]["deliveredBy"]["detail"])
        self.assertEqual((by["#33"]["cat"], by["#34"]["cat"]), ("red", "invalid"))

    def test_journey_splits_active_parcels_by_tracking_status(self):
        d = self.ds([
            row(row_id="a", tracking_number="A", order_name="#1", status="pending", last_scan_at=None, shipped_at=ago(1)),
            row(row_id="b", tracking_number="B", order_name="#2", status="in_transit", shipped_at=ago(2)),
            row(row_id="c", tracking_number="C", order_name="#3", status="in_transit", shipped_at=ago(12), last_scan_at=ago(10)),
            row(row_id="e", tracking_number="E", order_name="#4", status="out_for_delivery", shipped_at=ago(3)),
            row(row_id="o", row_kind="order", order_name="#5", placed_at=ago(11), tracking_number=None,
                carrier_name=None, status=None, shipped_at=None, last_scan_at=None),
            row(row_id="d", tracking_number="D", order_name="#6", status="delivered", delivered_at=ago(2)),
        ])
        s = board.summary(d)
        j = {x["key"]: x for x in s["journey"]}
        self.assertEqual([x["key"] for x in s["journey"]], ["dispatched", "in_transit", "out_for_delivery", "delivered"])
        self.assertEqual({k: v["value"] for k, v in j.items()},
                         {"dispatched": 1, "in_transit": 2, "out_for_delivery": 1, "delivered": 1})
        # the three parcel stages add up to the active total
        self.assertEqual(j["dispatched"]["value"] + j["in_transit"]["value"] + j["out_for_delivery"]["value"], s["activeTotal"])
        self.assertEqual(j["in_transit"]["flags"], [{"label": "critical", "value": 1, "tone": "crit", "cat": "red"}])
        self.assertEqual(s["delivery30"]["delivered"], 1)

    def test_home_figures_match_the_board(self):
        d = self.ds([
            row(row_id="a", tracking_number="A", order_name="#1", shipped_at=ago(20), last_scan_at=ago(12)),
            row(row_id="b", tracking_number="B", order_name="#2", shipped_at=ago(2)),
            row(row_id="c", tracking_number="C", order_name="#3", store="CPC", shipped_at=ago(1)),
            row(row_id="d", tracking_number="D", order_name="#4", status="delivered", delivered_at=ago(2)),
            row(row_id="u", tracking_number="U", order_name="#5", carrier_name="Amazon Logistics US", status="pending",
                last_scan_at=None, shipped_at=ago(20)),
        ])
        brand_of = {r["order_number"]: r["brand"] for r in d.rows}
        ridhi, cpc = brand_of["#1"], brand_of["#3"]
        h = board.home_figures(d, [ridhi, cpc])
        s = board.summary(d)
        self.assertEqual(h["all"]["active"], s["activeTotal"])           # Home and Shipping agree
        self.assertEqual((h["all"]["problems"], h["all"]["critical"], h["all"]["handChecks"], h["all"]["delivered30d"]),
                         (2, 1, 1, 1))
        self.assertEqual((h["byBrand"][ridhi]["active"], h["byBrand"][cpc]["active"]), (3, 1))
        self.assertEqual([(t["order"], t["label"]) for t in h["all"]["top"]], [("#5", "Invalid tracking"), ("#1", "Critical 9+ days")])
        only_cpc = board.home_figures(d, [cpc])
        self.assertEqual((only_cpc["all"]["active"], only_cpc["all"]["top"], list(only_cpc["byBrand"])), (1, [], [cpc]))

    def test_a_number_no_carrier_ever_reported_on_is_invalid_tracking(self):
        d = self.ds([
            row(row_id="a", tracking_number="A", order_name="#1", carrier_name="Amazon Logistics US", status="pending",
                last_scan_at=None, shipped_at=ago(20)),
            # Amazon WITH carrier updates follows the clock (from its last scan)
            row(row_id="b", tracking_number="B", order_name="#2", carrier_name="Amazon Logistics US", status="in_transit",
                shipped_at=ago(20), last_scan_at=ago(1)),
            # a named carrier that never reported anything (e.g. # RBP7437): also invalid
            row(row_id="u", tracking_number="U26", order_name="#3", carrier_name="USPS", status="pending", last_scan_at=None,
                shipped_at=ago(26)),
            # shipped yesterday: no first scan yet is normal, the clock runs from dispatch
            row(row_id="v", tracking_number="U1", order_name="#4", carrier_name="USPS", status="pending", last_scan_at=None,
                shipped_at=ago(1)),
            # the carrier knows the label (a status, no scan yet): a real number, on the clock from dispatch
            row(row_id="i", tracking_number="I", order_name="#5", status="info_received", last_scan_at=None, shipped_at=ago(10)),
        ])
        by = {r["tracking_number"]: r for r in d.rows}
        self.assertEqual({t: by[t]["cat"] for t in by}, {"A": "invalid", "B": "on_track", "U26": "invalid", "U1": "on_track",
                                                         "I": "red"})
        self.assertEqual(board.checks(d)["counts"]["invalid"], 2)
        self.assertEqual({(e["order"], e["type"]) for e in board.exception_rows(d)}, {("#1", "invalid_tracking"), ("#3", "invalid_tracking")})
        self.assertEqual(board.list_rows(d, cat="invalid")["total"], 2)

    def test_a_carrier_delay_or_problem_is_a_hand_check(self):
        # owner, 4 Dec 2026: any carrier's problem word, delays included, goes straight to the hand checks; since
        # 28 Dec 2026 its section is Critical once it is 9+ days old, with the problem still named
        d = self.ds([
            # a delay WITH carrier events, 10 days old: Critical; the status word is kept for display
            row(row_id="b", tracking_number="E", order_name="#2", status="exception", raw_status="DELAYED",
                shipped_at=ago(20), last_scan_at=ago(10), last_scan_text="Package delayed", carrier_name="Canada Post"),
            # the hub's one status word is still a word from the carrier: a problem, not invalid tracking
            row(row_id="a", tracking_number="H", status="exception", raw_status="failure", shipped_at=ago(41),
                last_scan_at=ago(23), last_scan_text="Shopify shipment status: failure", carrier_name="Canada Post"),
            # the team checked the carrier and marked the parcel delivered
            row(row_id="c", tracking_number="M", order_name="#3", status="exception", raw_status="failure", shipped_at=ago(41),
                last_scan_at=ago(23), last_scan_text="Shopify shipment status: failure", team_mark="delivered"),
        ])
        by = {r["tracking_number"]: r for r in d.everything}
        self.assertEqual((by["E"]["cat"], by["E"]["exc"]), ("red", "delayed"))
        self.assertEqual(by["H"]["cat"], "red")
        self.assertEqual(by["M"]["resolved"]["outcome"], "delivered")           # the team's mark: under Resolved
        got = {x["tracking"]: x for x in board.exception_rows(d)}
        self.assertEqual({k: (x["type"], x["label"]) for k, x in got.items()},
                         {"E": ("carrier_problem", "Carrier reports a problem"),
                          "H": ("carrier_problem", "Carrier reports a problem")})
        self.assertIn("Canada Post reports a delay", got["E"]["detail"])
        self.assertIn("Canada Post reports a problem", got["H"]["detail"])
        self.assertEqual(board.summary(d)["critical"], 2)

    def test_team_marks_apply_to_any_parcel(self):
        d = self.ds([
            row(row_id="a", tracking_number="A", carrier_name="Unknown carrier", status="pending", last_scan_at=None, team_mark="lost"),
            row(row_id="b", tracking_number="B", order_name="#2", team_mark="lost"),
            row(row_id="c", tracking_number="C", order_name="#3", team_mark="failed"),
            row(row_id="e", tracking_number="E", order_name="#4", team_mark="delivered"),
            row(row_id="f", tracking_number="F", order_name="#5", team_mark="in_transit", last_scan_at=ago(10)),
        ])
        by = {r["tracking_number"]: r for r in d.everything}
        self.assertEqual({t: by[t]["resolved"]["outcome"] for t in ("A", "B", "C")}, {"A": "lost", "B": "lost", "C": "failed"})
        self.assertEqual(by["C"]["resolved"]["label"], "Couldn't deliver")
        self.assertEqual((by["E"]["resolved"]["outcome"], by["E"]["resolved"]["by"]), ("delivered", "team"))
        self.assertEqual(by["F"]["cat"], "red")                         # "still in transit" changes nothing
        self.assertEqual({r["tracking_number"] for r in d.active}, {"F"})
        self.assertEqual(board.list_rows(d, cat="resolved")["total"], 4)      # a team "delivered" goes to Resolved too
        # the Lost filter: only the lost ones (owner, 5 Dec 2026)
        lost = board.list_rows(d, cat="lost")
        self.assertEqual(sorted(r["tracking"] for r in lost["rows"]), ["A", "B"])

    def test_cancelled_and_refunded_are_left_out(self):
        d = self.ds([row(row_id="a", tracking_number="A", cancelled_at=ago(1)),
                     row(row_id="b", tracking_number="B", order_name="#2", financial_status="REFUNDED"),
                     row(row_id="c", tracking_number="C", order_name="#3")])
        self.assertEqual([r["order_number"] for r in d.rows], ["#3"])
        self.assertEqual(board.order_detail(d, "#R1")["excluded"], "cancelled")
        res = {r["order_number"]: r["resolved"] for r in d.resolved}   # refunded: shown under Resolved, cancelled: nowhere
        self.assertEqual(list(res), ["#2"])
        self.assertEqual((res["#2"]["label"], res["#2"]["by"]), ("Refunded", "shopify"))

    def test_partly_refunded_orders_leave_every_list(self):
        """Owner, 5 Dec 2026: # RBP9718, $10.16 of $52.99 refunded, was still a hand check."""
        d = self.ds([row(row_id="a", tracking_number="A", order_name="#1", financial_status="PARTIALLY_REFUNDED",
                         status="pending", last_scan_at=None, shipped_at=ago(20)),
                     row(row_id="c", tracking_number="C", order_name="#3")])
        self.assertEqual([r["order_number"] for r in d.rows], ["#3"])
        self.assertEqual(board.exception_rows(d), [])
        res = {r["order_number"]: r["resolved"] for r in d.resolved}
        self.assertEqual((res["#1"]["label"], res["#1"]["by"]), ("Refunded (partly)", "shopify"))

    def test_each_order_is_in_one_section_only(self):
        d = self.ds([
            row(row_id="a", tracking_number="A", last_scan_at=ago(10), last_scan_text="Arrived at hub"),          # critical
            row(row_id="s", row_kind="shipment", tracking_number=None, order_name="#3", status="pending", last_scan_at=None),
            row(row_id="c", tracking_number="DUP", order_name="#4"), row(row_id="e", tracking_number="DUP", order_name="#5"),
            # past its promised date but scanned yesterday: on track, no "overdue" check any more
            row(row_id="f", tracking_number="F", order_name="#6", shipped_at=ago(3), eta=(NOW - timedelta(days=2)).date().isoformat()),
            # one order, two parcels: a critical one and one without tracking -> the whole order is under Tracking missing
            row(row_id="g", tracking_number="G", order_id=7, order_name="#7", last_scan_at=ago(12)),
            row(row_id="h", row_kind="shipment", tracking_number=None, order_id=7, order_name="#7", status="pending", last_scan_at=None),
        ])
        types = {(x["order"], x["type"]) for x in board.exception_rows(d)}
        self.assertEqual(types, {("#3", "missing_tracking"), ("#4", "duplicate_tracking"), ("#5", "duplicate_tracking"),
                                 ("#7", "missing_tracking")})
        k = {x["key"]: x["value"] for x in board.kpis(d)}
        self.assertEqual((k[""], k["red"], k["tracking_missing"], k["checks"], k["on_track"]), (7, 1, 3, 2, 1))
        self.assertEqual([r["order"] for r in board.list_rows(d, cat="red")["rows"]], ["#R1"])    # #7 is not also in Critical
        g = next(r for r in d.rows if r["tracking_number"] == "G")
        self.assertEqual((g["cat"], g["ownCat"]), ("tracking_missing", "red"))
        self.assertIn("this parcel: Critical", board.public_row(d, g, {})["label"])
        # each order once in the hand checks, with every issue as a tag
        self.assertEqual(sorted(r["order"] for r in board.checks(d)["exceptions"]["rows"]), ["#3", "#4", "#5", "#7"])

    def test_one_parcel_split_over_two_fulfilments_is_one_row(self):
        # RBP9564: an own FedEx parcel, plus one Amazon box Shopify recorded as two fulfilments (two locations), same number
        d = self.ds([
            row(row_id="fx", tracking_number="385854567698", carrier_name="FedEx", order_id=9, order_name="#RBP9564"),
            row(row_id="m1", tracking_number="TBA337015638408", carrier_name="Amazon Logistics", order_id=9,
                order_name="#RBP9564", last_scan_at=ago(0.5)),
            row(row_id="m2", row_kind="shipment", tracking_number="tba337015638408", carrier_name="Amazon Logistics", order_id=9,
                order_name="#RBP9564", last_scan_at=ago(2)),
            row(row_id="x1", tracking_number="SHARED", order_id=10, order_name="#10"),     # two orders, one number:
            row(row_id="x2", tracking_number="SHARED", order_id=11, order_name="#11"),     # still a duplicate to fix
        ])
        mine = [r for r in d.rows if r["order_number"] == "#RBP9564"]
        self.assertEqual(sorted(r["row_id"] for r in mine), ["fx", "m1"])          # the copy with the latest scan stays
        self.assertEqual({r["cat"] for r in mine}, {"on_track"})                   # not sent to Needs checks
        self.assertEqual(board.public_row(d, mine[0], board._packages(d.rows))["packages"], 2)
        types = {(x["order"], x["type"]) for x in board.exception_rows(d)}
        self.assertEqual(types, {("#10", "duplicate_tracking"), ("#11", "duplicate_tracking")})

    def test_open_parcels_older_than_120_days_are_not_tracked(self):
        d = self.ds([
            row(row_id="a", tracking_number="OLD", order_name="#1", shipped_at=ago(130), last_scan_at=ago(125)),
            row(row_id="b", tracking_number="EDGE", order_name="#2", shipped_at=ago(119), last_scan_at=ago(100)),
            row(row_id="c", tracking_number="DONE", order_name="#3", shipped_at=ago(130), status="delivered", delivered_at=ago(90)),
        ])
        self.assertEqual({r["tracking_number"]: r["cat"] for r in d.everything}, {"EDGE": "red", "DONE": "delivered"})

    def test_orders_not_sent_yet_are_not_tracked(self):
        d = self.ds([
            row(row_id="o1", row_kind="order", order_name="#9", placed_at=ago(11), note_done=True, fulfillment_status="UNFULFILLED",
                tracking_number=None, status=None, shipped_at=None, last_scan_at=None),
            row(row_id="o2", row_kind="amazon", order_name="#10", kind="mcf", carrier_name="Amazon Logistics US", tracking_number=None,
                status="pending", shipped_at=None, last_scan_at=None, placed_at=ago(12), amazon_status="Amazon accepted",
                amazon_requested_at=ago(1)),         # Amazon got it yesterday: not a hand check yet
            row(row_id="a", tracking_number="A", note_done=True),
        ])
        self.assertEqual([r["order_number"] for r in d.everything], ["#R1"])
        self.assertEqual(board.list_rows(d)["total"], 1)
        self.assertIsNone(board.order_detail(d, "#9"))

    def test_amazon_word_on_the_order_delivers_it(self):
        d = self.ds([
            # Amazon's own word on the order is delivered, Shopify never updated
            row(row_id="b", tracking_number="B", order_id=4640, order_name="#4640", placed_at=ago(70),
                fulfillment_status="PARTIALLY_FULFILLED", amazon_status="Package delivered near the front door or porch."),
            # out for delivery is not delivered: still listed
            row(row_id="c", tracking_number="C", order_id=8447, order_name="#8447", placed_at=ago(12),
                fulfillment_status="PARTIALLY_FULFILLED", amazon_status="Package is out for delivery."),
        ])
        self.assertEqual([r["order_number"] for r in d.active], ["#8447"])
        b = next(r for r in d.everything if r["order_number"] == "#4640")
        self.assertEqual(b["cat"], "delivered")
        self.assertIn("Amazon says", b["deliveredBy"]["detail"])
        self.assertEqual(board.delivered_orders(d), {("RBP", "4640")})

    def test_amazon_word_shows_only_on_the_amazon_parcel(self):
        common = dict(order_id=8183, order_name="#R8183", amazon_status="Shipped by Amazon",
                      amazon_tracking="9361289715870156749864")
        d = self.ds([row(row_id="u", carrier_name="USPS", tracking_number="9361289715870156749864", **common),
                     row(row_id="f", carrier_name="FedEx", tracking_number="385114394936", **common)])
        by = {r["row_id"]: board.public_row(d, r, {}) for r in d.everything}
        self.assertEqual(by["u"]["amazonStatus"], "Shipped by Amazon")
        self.assertIsNone(by["f"]["amazonStatus"])

    def test_team_in_transit_mark_does_not_count_once_the_order_is_delivered(self):
        d = self.ds([
            # # RBP7010: the team marked the Amazon parcel "still in transit"; another parcel of the order was delivered later
            row(row_id="a", tracking_number="A", order_id=7010, order_name="#R7010", carrier_name="Unknown carrier",
                status="pending", last_scan_at=None, team_mark="in_transit", team_mark_at=ago(0.3)),
            row(row_id="b", tracking_number="B", order_id=7010, order_name="#R7010", status="delivered", delivered_at=ago(0.1)),
        ])
        self.assertEqual(d.active, [])
        self.assertEqual({r["cat"] for r in d.everything}, {"delivered"})

    def test_checked_number_leaves_invalid_tracking_for_a_few_days(self):
        silent = {"carrier_name": "FedEx", "status": "pending", "last_scan_at": None, "shipped_at": ago(6)}
        d = self.ds([
            # # RBP10056: the team checked the number on FedEx and it is correct; FedEx just has not scanned it yet
            row(row_id="a", tracking_number="A", order_name="#1", team_mark="checked", team_mark_at=ago(1), **silent),
            # checked longer ago than the hold and FedEx is still silent: listed again
            row(row_id="b", tracking_number="B", order_name="#2", team_mark="checked",
                team_mark_at=ago(board.CHECKED_HOLD_DAYS + 0.5), **silent),
            # not checked: still a hand check
            row(row_id="c", tracking_number="C", order_name="#3", **silent),
        ])
        by = {r["tracking_number"]: r for r in d.rows}
        self.assertEqual({t: by[t]["cat"] for t in by}, {"A": "orange", "B": "invalid", "C": "invalid"})
        self.assertEqual({e["order"] for e in board.exception_rows(d)}, {"#2", "#3"})
        self.assertEqual(by["A"]["checkedUntil"], NOW - timedelta(days=1) + timedelta(days=board.CHECKED_HOLD_DAYS))
        self.assertIsNone(by["B"]["checkedUntil"])
        self.assertEqual(by["A"]["manual"]["status"], "checked")

    def test_value_at_risk_counts_each_order_once(self):
        d = self.ds([row(row_id="a", tracking_number="A", total=40.0, last_scan_at=ago(10)),
                     row(row_id="b", tracking_number="B", total=40.0, last_scan_at=ago(10)),
                     row(row_id="c", tracking_number="C", order_name="#2", total=10.0, last_scan_at=ago(10))])
        self.assertEqual(board.value_at_risk(d), {"available": True, "orders": 2, "total": 50.0, "currency": "USD", "note": ""})

    def test_brands_are_kept_apart(self):
        rows = [row(row_id="a", tracking_number="A"), row(row_id="b", tracking_number="B", store="CPC", order_name="#7")]
        self.assertEqual([r["brand"] for r in self.ds(rows, "ridhi").rows], ["ridhi"])
        self.assertEqual([r["brand"] for r in self.ds(rows, "cpc").rows], ["cpc"])
        self.assertEqual(len(self.ds(rows, "all").rows), 2)

    def test_delivery_performance_on_time_uses_promised_date_only(self):
        d = self.ds([
            row(row_id="a", tracking_number="A", status="delivered", shipped_at=ago(6), delivered_at=ago(2),
                eta=(NOW - timedelta(days=3)).date().isoformat()),                     # late
            row(row_id="b", tracking_number="B", order_name="#2", status="delivered", shipped_at=ago(6), delivered_at=ago(4),
                eta=(NOW - timedelta(days=3)).date().isoformat()),                     # on time
            row(row_id="c", tracking_number="C", order_name="#3", status="delivered", shipped_at=ago(5), delivered_at=ago(3)),  # no ETA
        ])
        p = board.delivery_report(d, 30)
        self.assertEqual((p["delivered"], p["onTimePct"], p["withPromisedDate"]), (3, 50, 2))
        self.assertEqual(p["byRegion"][0]["region"], "TX")

    def test_list_filters_and_sort(self):
        d = self.ds([row(row_id="a", tracking_number="A", shipped_at=ago(12), last_scan_at=ago(10)),
                     row(row_id="b", tracking_number="B", order_name="#2", shipped_at=ago(1)),
                     row(row_id="c", tracking_number="C", order_name="#3", shipped_at=ago(8), last_scan_at=ago(5))])
        out = board.list_rows(d, cat="")
        self.assertEqual([r["order"] for r in out["rows"]], ["#R1", "#3", "#2"])     # critical, yellow, on track
        self.assertEqual(board.list_rows(d, cat="red")["total"], 1)
        self.assertEqual(board.list_rows(d, cat="nomove")["total"], 0)              # an old filter lists nothing
        self.assertEqual(board.list_rows(d, q="c")["rows"][0]["order"], "#3")

    def test_order_marks_and_notes_are_saved_locally(self):
        d = self.ds([row(row_id="a", tracking_number="A", order_id=4242, order_name="#M1")])
        r = board.annotate(d, "#M1", "flag", "", "Ops")
        self.assertTrue(r["annotation"]["flagged"])
        r = board.annotate(d, "#M1", "note", "Called the carrier", "Ops")
        self.assertEqual(r["annotation"]["notes"][0]["text"], "Called the carrier")
        self.assertEqual(board.list_rows(d, cat="flagged")["total"], 1)
        with self.assertRaises(HttpError):
            board.annotate(d, "#M1", "note", "   ", "Ops")

    def test_team_outcome_takes_an_order_out_of_critical(self):
        parcel = row(row_id="a", tracking_number="A", order_id=5151, order_name="#U1", last_scan_at=ago(10))
        d = self.ds([parcel])
        self.assertEqual(board.list_rows(d, cat="red")["total"], 1)
        r = board.annotate(d, "#U1", "outcome", "Refunded", "Ops")
        self.assertEqual((r["annotation"]["outcome"], r["annotation"]["outcomeBy"]), ("refunded", "Ops"))
        self.assertIn("Resolved as refunded", r["packages"][0]["action"])
        self.assertEqual(board.list_rows(d, cat="red")["total"], 0)               # gone from Critical
        self.assertEqual(next(k for k in board.kpis(d) if k["key"] == "")["value"], 0)   # and from the active total
        res = board.list_rows(d, cat="resolved")
        self.assertEqual((res["total"], res["rows"][0]["cat"], res["rows"][0]["resolved"]["label"]), (1, "resolved", "Refunded"))
        d2 = self.ds([parcel])                                                     # a fresh read keeps it resolved
        self.assertEqual(board.list_rows(d2, cat="red")["total"], 0)
        board.annotate(d, "#U1", "clear_outcome", "", "Ops")                        # undo: back in Critical
        self.assertEqual(board.list_rows(d, cat="red")["total"], 1)
        board.annotate(d, "#U1", "outcome", "Delivered", "Ops")                     # the team's delivered: under Resolved
        self.assertEqual((board.list_rows(d, cat="red")["total"], board.list_rows(d, cat="resolved")["total"]), (0, 1))
        self.assertEqual(board.list_rows(d, cat="resolved")["rows"][0]["resolved"]["label"], "Delivered")
        with self.assertRaises(HttpError):
            board.annotate(d, "#U1", "outcome", "sold", "Ops")
        with self.assertRaises(HttpError):
            board.annotate(d, "#U1", "outcome", "failed", "Ops")                  # a parcel mark, not an order outcome
        board.annotate(d, "#U1", "clear_outcome", "", "Ops")

    def test_reshipped_and_claim_filed_keep_their_reference(self):
        d = self.ds([row(row_id="a", tracking_number="A", order_id=5252, order_name="#U2", last_scan_at=ago(10))])
        r = board.annotate(d, "#U2", "outcome", "reshipped", "Ops", ref="  1Z999AA10123456784 ")
        self.assertEqual((r["annotation"]["outcome"], r["annotation"]["outcomeRef"]), ("reshipped", "1Z999AA10123456784"))
        res = board.list_rows(d, cat="resolved")["rows"][0]["resolved"]
        self.assertEqual(res["label"], "Reshipped (new tracking 1Z999AA10123456784)")
        r = board.annotate(d, "#U2", "outcome", "claim_filed", "Ops", ref="CLM-55<script>")
        self.assertEqual(r["annotation"]["outcomeRef"], "CLM-55script")                 # only plain reference characters
        r = board.annotate(d, "#U2", "outcome", "lost", "Ops", ref="ignored")
        self.assertIsNone(r["annotation"]["outcomeRef"])                                # no reference for other outcomes
        board.annotate(d, "#U2", "clear_outcome", "", "Ops")

    def test_order_tags_read_with_the_out_of_stock_check(self):
        self.assertEqual(board.order_tags("IN STICHING", True, ["Faire", "TikTokOrderID:577597674110947350"]),
                         ["archived", "not_ready:in stitching", "tiktok_id:577597674110947350"])
        self.assertEqual(board.order_tags("1 PENDING OUT OF STOCK", False, []), [])    # out of stock: the 2 Dec rule
        self.assertEqual(board.order_tags("CPC014-72 PENDING", False, None), ["not_ready:pending"])
        self.assertEqual(board.order_tags("DONE/ 23-10-2026", False, ["Wholesale"]), [])

    def test_a_parcel_that_cleared_customs_is_not_a_customs_hold(self):
        base = {"cat": "red", "fedex": {}}
        self.assertEqual(board.customs_text({**base, "last_scan_text": "Cleared Customs at FedEx Facility"}), "")
        self.assertEqual(board.customs_text({**base, "last_scan_text": "International shipment release - Import"}), "")
        self.assertTrue(board.customs_text({**base, "last_scan_text": "Manufacturer name and address or MID required."}))

    def delayed(self, order, days, **kw):
        """A parcel its carrier calls delayed, last scanned `days` ago."""
        return row(**{"row_id": order, "tracking_number": f"T{order}", "order_name": order, "carrier_name": "USPS",
                      "status": "exception", "raw_status": "DELAYED", "shipped_at": ago(days + 1),
                      "last_scan_at": ago(days), "last_scan_text": "Package delayed in transit", **kw})

    def test_from_day_four_a_known_problem_is_listed_by_its_age(self):
        # owner, 28 Dec 2026 (Critical: orders 11-25 days old sat in Needs checks) and 29 Dec (Yellow and Orange)
        ages = {"#0": 0, "#1": 3.9, "#2": 4, "#3": 5.9, "#4": 6, "#5": 8.9, "#6": 9, "#7": 25}
        d = self.ds([self.delayed(order, days) for order, days in ages.items()])
        self.assertEqual({r["order_number"]: r["cat"] for r in d.rows},
                         {"#0": "checks", "#1": "checks", "#2": "yellow", "#3": "yellow", "#4": "orange", "#5": "orange",
                          "#6": "red", "#7": "red"})
        for cat in ("checks", "yellow", "orange", "red"):
            self.assertEqual(board.list_rows(d, cat=cat)["total"], 2, cat)
        self.assertEqual(board.summary(d)["critical"], 2)
        self.assertEqual(board.checks(d)["counts"]["checks"], 2)

    def test_every_kind_of_known_problem_follows_its_age(self):
        # not only the carrier's word: the owner chose all of them (29 Dec 2026)
        amazon = {"row_kind": "amazon", "kind": "mcf", "carrier_name": "Amazon Logistics US", "last_scan_at": None}
        d = self.ds([
            row(row_id="a", order_name="#1", order_id=1, tracking_number=None, status="pending", raw_status="Planning",
                shipped_at=None, amazon_status="Planning", amazon_requested_at=ago(6), **amazon),
            row(row_id="b", order_name="#2", order_id=2, tracking_number="TBA2", shipped_at=ago(4), **amazon),
            row(row_id="c", order_name="#3", order_id=3, tracking_number="SAME", last_scan_at=ago(5)),
            row(row_id="d", order_name="#4", order_id=4, tracking_number="SAME", last_scan_at=ago(1)),
            self.delayed("#5", 7, last_scan_text="Package available for pickup."),
        ])
        self.assertEqual({r["order_number"]: (r["cat"], [k for k, _ in r["issues"]]) for r in d.rows}, {
            "#1": ("orange", ["amazon_not_shipped"]), "#2": ("yellow", ["amazon_not_in_shopify"]),
            "#3": ("yellow", ["duplicate_tracking"]), "#4": ("checks", ["duplicate_tracking"]),
            "#5": ("orange", ["carrier_pickup"])})

    def test_a_late_order_keeps_its_reason(self):
        for days, section in ((4, "yellow"), (6, "orange"), (25, "red")):
            d = self.ds([self.delayed("#1", days, last_scan_text="Package available for pickup.")])
            late = board.list_rows(d, cat=section)["rows"][0]
            self.assertEqual([i["type"] for i in late["issues"]], ["carrier_pickup"])
            todo = board.checks(d)["exceptions"]["rows"]                           # Today's triage and Hand checks
            self.assertEqual([(x["order"], x["type"], x["section"]) for x in todo], [("#1", "carrier_pickup", section)])

    def test_home_still_counts_a_late_order_with_a_problem(self):
        # Yellow and Orange are no problem on their own; one with a known problem was counted while it was in Needs checks
        d = self.ds([self.delayed("#1", 5), self.delayed("#2", 7), self.delayed("#3", 1),
                     row(row_id="d", tracking_number="D", order_name="#4", carrier_name="USPS", last_scan_at=ago(7))])
        home = board.home_figures(d, ["ridhi"])["all"]
        self.assertEqual((home["problems"], home["critical"], home["handChecks"]), (3, 0, 1))
        self.assertEqual([(t["order"], t["label"]) for t in home["top"]],
                         [(o, "USPS reports a problem") for o in ("#2", "#1", "#3")])

    CUSTOMS = "Manufacturer name and address or MID required"

    def test_a_fresh_customs_hold_is_counted_everywhere_and_home_says_why(self):
        # it stays On track, so "Delivery problem ... (On track 0-3 days)" would contradict itself
        d = self.ds([row(row_id="a", tracking_number="A", order_name="#1", carrier_name="FedEx", last_scan_at=ago(1),
                         last_scan_text=self.CUSTOMS)])
        home = board.home_figures(d, ["ridhi"])["all"]
        self.assertEqual(d.rows[0]["cat"], "on_track")
        self.assertEqual((home["problems"], board.analytics(d, 30)["kpis"]["handChecks"],
                          board.checks(d)["exceptions"]["total"]), (1, 1, 1))
        self.assertEqual([(t["days"], t["label"]) for t in home["top"]], [(1, "Customs paperwork needed")])

    def test_the_analytics_tips_keep_late_problems(self):
        amazon = {"row_kind": "amazon", "kind": "mcf", "carrier_name": "Amazon Logistics US", "last_scan_at": None}
        d = self.ds([
            *(row(row_id=f"m{n}", order_name=f"#{n}", order_id=n, tracking_number=f"TBA{n}", shipped_at=ago(n), **amazon)
              for n in (2, 5, 7, 10)),
            self.delayed("#20", 1), self.delayed("#21", 7),
            row(row_id="x", order_name="#22", order_id=22, tracking_number=None, last_scan_at=None),   # has its own tip
        ])
        tips = board.analytics(d, 30)["insights"]
        self.assertEqual([t.split(" (")[0] for t in tips if "fix in Shopify" in t], ["4 parcels need a fix in Shopify"])
        self.assertEqual([t.split(".")[0] for t in tips if "pickup problem" in t],
                         ["2 parcels have a carrier, Amazon, customs or pickup problem"])
        healthy = self.ds([row(row_id="h", tracking_number="H", order_name="#1", last_scan_at=ago(1))])
        self.assertEqual(board.analytics(healthy, 30)["insights"], [])

    def test_the_shipments_file_names_the_problem_of_a_late_order(self):
        d = self.ds([self.delayed("#1", 5), row(row_id="b", tracking_number="B", order_name="#2", last_scan_at=ago(5))])
        lines = list(csv.DictReader(io.StringIO(board.csv_shipments(board.select_rows(d)))))
        self.assertEqual({x["order_number"]: (x["section"], x["known_problem"]) for x in lines},
                         {"#1": ("yellow", "USPS reports a problem"), "#2": ("yellow", "")})

    def test_the_hand_check_figures_count_late_orders_with_a_problem(self):
        d = self.ds([
            self.delayed("#1", 25), self.delayed("#2", 5),
            row(row_id="c", tracking_number="C", order_name="#3", carrier_name="USPS", shipped_at=ago(13),
                last_scan_at=ago(12)),                                              # late, no known problem: not a check
        ])
        a = board.analytics(d, 30)
        self.assertEqual(board.checks(d)["exceptions"]["total"], 2)
        self.assertEqual((a["kpis"]["handChecks"], a["kpis"]["critical"]), (2, 2))
        self.assertEqual([c["handChecks"] for c in a["carriersReport"]["scorecard"]], [2])

    def test_an_order_with_two_late_parcels_is_listed_by_the_older_one(self):
        for older, younger, section in ((10, 7, "red"), (7, 5, "orange")):
            d = self.ds([row(row_id="a", tracking_number="A", order_name="#1", last_scan_at=ago(older)),
                         row(row_id="b", tracking_number="B", order_name="#1", last_scan_at=ago(younger))])
            self.assertEqual({r["cat"] for r in d.rows}, {section})

    def test_an_order_with_one_late_parcel_is_listed_whole_by_that_parcel(self):
        d = self.ds([
            self.delayed("#1", 2, row_id="a", tracking_number="NEW"),
            row(row_id="b", tracking_number="OLD", order_name="#1", shipped_at=ago(6), last_scan_at=ago(5)),
        ])
        self.assertEqual({r["tracking_number"]: (r["cat"], r["ownCat"]) for r in d.rows},
                         {"NEW": ("yellow", "checks"), "OLD": ("yellow", "yellow")})

    def test_an_order_with_one_critical_parcel_is_critical_whole(self):
        d = self.ds([
            self.delayed("#1", 2, row_id="a", tracking_number="NEW"),
            row(row_id="b", tracking_number="OLD", order_name="#1", shipped_at=ago(13), last_scan_at=ago(12)),
        ])
        self.assertEqual({r["tracking_number"]: (r["cat"], r["ownCat"]) for r in d.rows},
                         {"NEW": ("red", "checks"), "OLD": ("red", "red")})

    def test_an_old_parcel_with_a_wrong_or_missing_number_stays_a_number_problem(self):
        d = self.ds([
            row(row_id="a", tracking_number=None, order_name="#1", shipped_at=ago(20), last_scan_at=None),
            row(row_id="b", tracking_number="X9", order_name="#2", carrier_name="USPS", status="pending",
                shipped_at=ago(20), last_scan_at=None),
        ])
        self.assertEqual({r["order_number"]: r["cat"] for r in d.rows}, {"#1": "tracking_missing", "#2": "invalid"})

    def test_a_carrier_problem_goes_straight_to_the_hand_checks(self):
        from flowmerce.modules.shipping import dhl

        def answer(number, code, text):   # fedex_tracking and dhl_tracking rows have the same columns
            e = {"timestamp": ago(1), "statusCode": code, "description": text,
                 "location": {"address": {"addressLocality": "LEIPZIG - GERMANY", "countryCode": "DE"}}}
            return dhl.parse(number, {"shipments": [{"id": number, "service": "express", "events": [e],
                                                     "status": {**e, "status": text.upper()}}]}, NOW)
        rows = [row(row_id="a", tracking_number="1234567890", order_id=41, order_name="#41"),
                row(row_id="b", tracking_number="1234567891", order_id=42, order_name="#42"),
                row(row_id="c", tracking_number="885512345678", order_id=43, order_name="#43", carrier_name="FedEx"),
                # the new database: FedEx's word filled straight into the tracking row, no separate FedEx answer
                row(row_id="d", tracking_number="885512345679", order_id=44, order_name="#44", carrier_name="FedEx",
                    status="exception", raw_status="EXCEPTION", last_scan_text="Delivery exception"),
                # UPS: its word in the tracking row, like FedEx on the new database
                row(row_id="e", tracking_number="1Z999", order_id=45, order_name="#45", carrier_name="UPS SurePost",
                    status="exception", raw_status="EXCEPTION", last_scan_text="The receiver was not available"),
                # USPS is its own carrier, not UPS
                row(row_id="f", tracking_number="9400100", order_id=46, order_name="#46", carrier_name="USPS",
                    status="exception", raw_status="EXCEPTION", last_scan_text="Notice left (no authorized recipient)"),
                # Amazon: by carrier name, and Amazon's own feed on a parcel Amazon handed to USPS
                row(row_id="h", tracking_number="TBA1", order_id=48, order_name="#48", carrier_name="Amazon Logistics US",
                    status="exception", raw_status="EXCEPTION", last_scan_text="Delivery attempted"),
                row(row_id="i", tracking_number="9300120", order_id=49, order_name="#49", carrier_name="USPS",
                    source="amazon", status="exception", raw_status="CUSTOMER_ACTION",
                    last_scan_text="Customer action required"),
                # a delay too (owner, 4 Dec 2026)
                row(row_id="j", tracking_number="TBA2", order_id=50, order_name="#50", carrier_name="Amazon Logistics",
                    source="amazon", status="exception", raw_status="DELAYED", last_scan_text="Package delayed in transit"),
                # any other carrier: the general "carrier reports a problem"
                row(row_id="g", tracking_number="CP1", order_id=47, order_name="#47", carrier_name="Canada Post",
                    status="exception", raw_status="EXCEPTION", last_scan_text="Delivery exception")]
        sn = snap(rows)
        sn.dhl = {"1234567890": answer("1234567890", "failure", "Shipment is on hold"),
                  "1234567891": answer("1234567891", "transit", "Arrived at DHL Sort Facility")}
        sn.fedex = {"885512345678": answer("885512345678", "failure", "Customer not available or business closed")}
        d = board.build("all", now=NOW, snap=sn)
        self.assertEqual({r["order_number"]: r["cat"] for r in d.rows},
                         {"#41": "checks", "#42": "on_track", "#43": "checks", "#44": "checks", "#45": "checks",
                          "#46": "checks", "#47": "checks", "#48": "checks", "#49": "checks", "#50": "checks"})
        got = {x["order"]: x for x in board.exception_rows(d) if x["type"].endswith("_problem")}
        self.assertEqual({o: x["type"] for o, x in got.items()},
                         {"#41": "dhl_problem", "#43": "fedex_problem", "#44": "fedex_problem", "#45": "ups_problem",
                          "#46": "usps_problem", "#47": "carrier_problem", "#48": "amazon_problem",
                          "#49": "amazon_problem", "#50": "amazon_problem"})
        self.assertIn("Canada Post reports a problem", got["#47"]["detail"])
        self.assertIn("Amazon reports a delay", got["#50"]["detail"])
        self.assertIn("Customer action required", got["#49"]["detail"])
        self.assertIn("Shipment is on hold", got["#41"]["detail"])
        self.assertIn("Check it with FedEx", got["#43"]["detail"])
        self.assertIn("Delivery exception", got["#44"]["detail"])
        self.assertIn("Check it with UPS", got["#45"]["detail"])
        self.assertIn("Check it with USPS", got["#46"]["detail"])
        self.assertEqual({h["key"]: h["orders"] for h in board.health(d)["items"]}["carrier_problem"], 9)

    def test_a_cancelled_fulfilment_the_carrier_moves_and_an_unshipped_amazon_request_are_hand_checks(self):
        # owner, 4 Dec 2026: two kinds of order the page used to leave out
        rows = [
            # cancelled in Shopify, but FedEx has it in transit
            row(row_id="a", tracking_number="386024934368", order_id=51, order_name="#51", carrier_name="FedEx",
                status="expired", raw_status="CANCELED", shipped_at=ago(1), last_scan_at=ago(0.2),
                last_scan_text="In transit."),
            # a voided label that never moved: still left out
            row(row_id="b", tracking_number="920559", order_id=52, order_name="#52", carrier_name="USPS",
                status="expired", raw_status="LABEL_VOIDED", shipped_at=ago(5), last_scan_at=ago(5),
                last_scan_text="Shipping label printed"),
            # Amazon got the request 5 days ago and has not shipped it
            row(row_id="c", row_kind="amazon", kind="mcf", tracking_number=None, order_id=53, order_name="#53",
                carrier_name="Amazon Logistics US", status="pending", raw_status="Processing", shipped_at=None,
                last_scan_at=None, last_scan_text="Amazon: Processing", amazon_status="Processing",
                amazon_ref="SHOP-53", amazon_requested_at=ago(5)),
            # a request from yesterday: not yet
            row(row_id="d", row_kind="amazon", kind="mcf", tracking_number=None, order_id=54, order_name="#54",
                carrier_name="Amazon Logistics US", status="pending", raw_status="Planning", shipped_at=None,
                last_scan_at=None, last_scan_text="Amazon: Planning", amazon_status="Planning", amazon_requested_at=ago(1)),
        ]
        d = self.ds(rows)
        self.assertEqual({r["order_number"]: r["cat"] for r in d.rows}, {"#51": "checks", "#53": "yellow"})   # by age (29 Dec)
        got = {x["order"]: x for x in board.exception_rows(d)}
        self.assertEqual({o: x["type"] for o, x in got.items()}, {"#51": "fulfilment_cancelled", "#53": "amazon_not_shipped"})
        self.assertIn("In transit.", got["#51"]["detail"])
        self.assertIn("5 days ago", got["#53"]["detail"])
        self.assertIn("SHOP-53", got["#53"]["detail"])
        self.assertEqual(got["#53"]["tracking"], "")                  # no "Tracking missing" for a request not shipped
        h = {x["key"]: x["orders"] for x in board.health(d)["items"]}
        self.assertEqual((h["fulfilment_cancelled"], h["amazon_not_shipped"], h["missing_tracking"]), (1, 1, 0))
        self.assertEqual(board.summary(d)["activeTotal"], 2)

    def test_archived_note_and_customs_are_flagged_without_moving_the_order(self):
        rows = [
            # archived in Shopify and critical
            row(row_id="a", tracking_number="A", order_id=31, order_name="#31", last_scan_at=ago(12)),
            # note still says in stitching, parcel moving normally
            row(row_id="b", tracking_number="B", order_id=32, order_name="#32", last_scan_at=ago(1)),
            # FedEx holds it for the MID
            row(row_id="c", tracking_number="C", order_id=33, order_name="#33", carrier_name="FedEx", status="exception",
                last_scan_at=ago(1), last_scan_text="Manufacturer name and address or MID required"),
            row(row_id="e", tracking_number="E", order_id=34, order_name="#34", last_scan_at=ago(1)),
            # FedEx's routine customs step for every international parcel: not a hold (5 Dec 2026)
            row(row_id="f", tracking_number="F", order_id=35, order_name="#35", carrier_name="FedEx",
                last_scan_at=ago(0.2), last_scan_text="Package available for clearance"),
        ]
        sn = snap(rows)
        sn.stock_orders = {31: "archived", 32: "not_ready:in stitching", 34: "archived"}
        d = board.build("all", now=NOW, snap=sn)
        cats = {r["order_number"]: r["cat"] for r in d.rows}
        self.assertEqual(cats, {"#31": "red", "#32": "on_track", "#33": "on_track", "#34": "on_track", "#35": "on_track"})
        types = {(x["order"], x["type"]) for x in board.exception_rows(d)}
        # the note ("in stitching") is the team's own reminder: never a hand check (owner, 5 Dec 2026)
        self.assertEqual(types, {("#33", "customs_hold")})
        pub = {r["order"]: r for r in board.list_rows(d)["rows"]}
        self.assertTrue(pub["#31"]["archived"])
        self.assertFalse(pub["#32"]["archived"])
        h = {x["key"]: x["orders"] for x in board.health(d)["items"]}
        self.assertEqual((h["archived_problem"], h["critical"], h["customs"]), (1, 1, 1))
        self.assertNotIn("note_not_ready", h)
        self.assertEqual(board.health(d)["needAction"], 2)                    # #31 and #33
        body, n = board.csv_health(d)
        self.assertEqual(n, 3)                                                # #32 (only its note) is not a problem order
        self.assertIn("Customs paperwork needed", body)

    def test_aftn_parcels_follow_amazon_through_the_tiktok_order_id(self):
        rows = [
            row(row_id="a", tracking_number="AFTN1001", order_id=41, order_name="#41", carrier_name="Other",
                status="pending", shipped_at=ago(10), last_scan_at=None),
            row(row_id="b", tracking_number="AFTN1002", order_id=42, order_name="#42", carrier_name="Other",
                status="pending", shipped_at=ago(10), last_scan_at=None),
            row(row_id="c", tracking_number="AFTN1003", order_id=43, order_name="#43", carrier_name="Other",
                status="pending", shipped_at=ago(10), last_scan_at=None),      # no Amazon match: the 2 Dec fallback
        ]
        mcf = [{"sfo_id": "577000000000000041", "store": "CPC", "displayable_order_id": None, "order_status": "Complete",
                "tracking_number": "TBA41", "carrier_code": "Amazon", "tracking_status": "DELIVERED",
                "delivered_at": ago(3), "last_event_at": ago(3), "last_event_text": "Delivered", "package_number": "1"},
               {"sfo_id": "577000000000000042", "store": "CPC", "displayable_order_id": None, "order_status": "Complete",
                "tracking_number": "TBA42", "carrier_code": "Amazon", "tracking_status": "IN_TRANSIT",
                "last_event_at": ago(1), "last_event_text": "Departed facility", "package_number": "1"}]
        sn = snap(rows)
        sn.mcf = mcf
        sn.stock_orders = {41: "tiktok|tiktok_id:577000000000000041", 42: "tiktok|tiktok_id:577000000000000042",
                           43: "tiktok|tiktok_id:577000000000000043"}
        d = board.build("all", now=NOW, snap=sn)
        byo = {r["order_number"]: r for r in d.everything}
        self.assertEqual(byo["#41"]["cat"], "delivered")                          # Amazon delivered it
        self.assertEqual(byo["#42"]["normalized_tracking_status"], "in_transit")   # Amazon: still moving, stays open
        self.assertIn("#42", {r["order_number"] for r in d.active})
        self.assertIn("AFTN", byo["#43"]["deliveredBy"]["detail"])                 # nothing from Amazon: fallback
        h = {x["key"]: x["orders"] for x in board.health(d)["items"]}
        self.assertEqual(h["aftn_unchecked"], 1)

    # ---- AFTN orders with no TikTok id: linked by brand + order number (owner, 12 Dec 2026)
    @staticmethod
    def mcf_package(sfo_id, store, number, received_days_ago, status="DELIVERED", tracking="TBA1"):
        return {"sfo_id": sfo_id, "store": store, "displayable_order_id": number, "order_status": "Complete",
                "received_at": ago(received_days_ago), "tracking_number": tracking, "carrier_code": "Amazon",
                "tracking_status": status, "delivered_at": ago(1) if status == "DELIVERED" else None,
                "last_event_at": ago(1), "last_event_text": "Departed facility", "package_number": "1"}

    def aftn_row(self, number, store="CPC", placed_days_ago=12, order_id=71):
        return row(row_id=f"r{number}", tracking_number=f"AFTN{number}", store=store, order_id=order_id,
                   order_name=f"#{number}", placed_at=ago(placed_days_ago), carrier_name="Other", status="pending",
                   shipped_at=ago(10), last_scan_at=None)

    def linked_aftn(self, rows, packages, facts=None):
        return {p["sfo_id"]: p.get("aftn") for p in board.link_aftn(packages, rows, facts or {})}

    def test_aftn_order_without_tiktok_id_follows_amazon_by_order_number(self):
        rows = [self.aftn_row("7001", order_id=71)]
        sn = snap(rows)
        sn.mcf = [self.mcf_package("CPC-7001", "CPC", "7001", 11, status="IN_TRANSIT")]
        sn.stock_orders = {71: ""}                                                # a website order: no TikTok id
        d = board.build("all", now=NOW, snap=sn)
        by = {r["order_number"]: r for r in d.everything}
        self.assertEqual(by["#7001"]["normalized_tracking_status"], "in_transit")  # Amazon: still moving
        self.assertIn("#7001", {r["order_number"] for r in d.active})

    def test_aftn_order_number_never_links_the_other_brand(self):
        rows = [self.aftn_row("7002", store="CPC")]
        links = self.linked_aftn(rows, [self.mcf_package("RBP-7002", "RBP", "RBP7002", 11)])
        self.assertEqual(links, {"RBP-7002": None})

    def test_aftn_order_number_links_only_inside_the_order_window(self):
        rows = [self.aftn_row("7003", placed_days_ago=100)]
        cases = {101: True, 102: False, 100 - 60: True, 100 - 61: False}  # one day before .. 60 days after the order
        for received, expected in cases.items():
            with self.subTest(received_days_ago=received):
                links = self.linked_aftn(rows, [self.mcf_package("CPC-7003", "CPC", "7003", received)])
                self.assertEqual(links["CPC-7003"] == "AFTN7003", expected)

    def test_aftn_order_without_placed_date_is_not_linked_by_number(self):
        rows = [self.aftn_row("7004") | {"placed_at": None}]
        self.assertEqual(self.linked_aftn(rows, [self.mcf_package("CPC-7004", "CPC", "7004", 11)]),
                         {"CPC-7004": None})

    def test_tiktok_id_wins_over_the_order_number(self):
        rows = [self.aftn_row("7005", order_id=75)]
        packages = [self.mcf_package("577000000000000075", "CPC", None, 11, tracking="TBA75"),
                    self.mcf_package("CPC-7005", "CPC", "7005", 11, tracking="TBA7005")]
        links = self.linked_aftn(rows, packages, {75: {"tiktok_id": "577000000000000075"}})
        self.assertEqual(links, {"577000000000000075": "AFTN7005", "CPC-7005": None})

    def test_aftn_order_with_no_amazon_match_keeps_the_2_dec_fallback(self):
        rows = [self.aftn_row("7006", order_id=76)]
        sn = snap(rows)
        sn.mcf = [self.mcf_package("CPC-9999", "CPC", "9999", 11)]
        sn.stock_orders = {76: ""}
        d = board.build("all", now=NOW, snap=sn)
        self.assertIn("AFTN", d.everything[0]["deliveredBy"]["detail"])

    def test_new_aftn_parcels_wait_for_amazon_then_become_a_hand_check(self):
        now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
        at = lambda d: (now - timedelta(days=d)).isoformat()   # noqa: E731
        rows = [
            row(row_id="a", tracking_number="AFTN2001", order_id=51, order_name="#51", carrier_name="Other",
                status="pending", shipped_at=at(3), last_scan_at=None),      # 3 days, no Amazon record: waiting
            row(row_id="b", tracking_number="AFTN2002", order_id=52, order_name="#52", carrier_name="Other",
                status="pending", shipped_at=at(15), last_scan_at=None),     # 15 days, still nothing: hand check
            row(row_id="c", tracking_number="AFTN2003", order_id=53, order_name="#53", carrier_name="Other",
                status="pending", shipped_at=at(25), last_scan_at=None),     # before 1 Dec: the 2 Dec rule
            row(row_id="d", tracking_number="C54", order_id=54, order_name="#54", shipped_at=at(2), last_scan_at=at(1)),
        ]
        sn = board.Snapshot(rows, [{"source": "shopify", "kind": "import", "store": None, "last_ok_at": at(0.05),
                                    "last_status": "ok"}], now)
        sn.stock_orders = {51: "tiktok|tiktok_id:577000000000000051|archived", 52: "tiktok", 53: "tiktok"}
        d = board.build("all", now=now, snap=sn)
        by = {r["order_number"]: r for r in d.everything}
        self.assertEqual({r["order_number"] for r in d.active}, {"#51", "#52", "#54"})
        self.assertIn("AFTN", by["#53"]["deliveredBy"]["detail"])
        self.assertTrue(by["#51"]["aftnWaiting"])
        self.assertFalse(by["#51"]["archived"])                                # the TikTok app archives them all
        self.assertNotEqual(by["#51"]["cat"], "invalid")                       # waiting is not invalid tracking
        self.assertEqual([k for k, _ in by["#51"]["issues"]], [])
        self.assertEqual(by["#52"]["cat"], "invalid")
        self.assertEqual([k for k, _ in by["#52"]["issues"]], ["aftn_no_amazon"])
        pub = board.list_rows(d, channel="tiktok")
        self.assertEqual({r["order"] for r in pub["rows"]}, {"#51", "#52"})
        self.assertEqual(pub["facets"]["tiktok"], 2)
        self.assertTrue(next(r for r in pub["rows"] if r["order"] == "#51")["waitingAmazon"])
        h = {x["key"]: x["orders"] for x in board.health(d)["items"]}
        self.assertEqual((h["aftn_no_amazon"], h["aftn_unchecked"]), (1, 1))

    def test_carrier_lost_or_returned_is_resolved(self):
        d = self.ds([
            row(row_id="a", tracking_number="DISP", order_id=61, order_name="#L1", shipped_at=ago(30), status="exception",
                raw_status="FAILURE", last_scan_at=ago(20),
                last_scan_text="An authorized request has been received to dispose of the shipment"),
            row(row_id="b", tracking_number="UNDL", order_id=62, order_name="#L2", shipped_at=ago(16), status="exception",
                raw_status="UNDELIVERABLE", last_scan_at=ago(10), last_scan_text="Delivery date is currently unavailable"),
            row(row_id="c", tracking_number="DLY", order_id=63, order_name="#L3", shipped_at=ago(20), status="exception",
                raw_status="DELAYED", last_scan_at=ago(10), last_scan_text="Package delayed in transit"),
        ])
        by = {r["tracking_number"]: r for r in d.everything}
        self.assertEqual((by["DISP"]["resolved"]["outcome"], by["DISP"]["resolved"]["by"]), ("lost", "carrier"))
        self.assertEqual(by["UNDL"]["resolved"]["outcome"], "returned")
        self.assertIsNone(by["DLY"].get("resolved"))                              # a delay is still a delay
        self.assertEqual([(r["tracking_number"], r["cat"]) for r in d.rows], [("DLY", "red")])   # 10 days: Critical (owner, 28 Dec)
        self.assertEqual([x["tracking"] for x in board.exception_rows(d)], ["DLY"])

    def test_import_preview_writes_nothing_and_checks_rows(self):
        d = self.ds([row(row_id="s", row_kind="shipment", tracking_number=None, order_name="#S1", status="pending", last_scan_at=None),
                     row(row_id="a", tracking_number="A", order_name="#S2")])
        res = board.preview_import(d, "order_number,tracking_number,carrier\n#S1,ABC123456,DHL Express\n#S2,ABC999999,DHL Express\n#S3,ABC123457,DHL Express\n#S1,12,DHL Express")
        self.assertEqual([r["outcome"] for r in res["rows"]], ["will_update", "skip_has_tracking", "error", "error"])
        self.assertTrue(res["previewOnly"])

    def test_amazon_rows(self):
        d = self.ds([
            # Amazon shipped it, Shopify shows the order unfulfilled, and no carrier word yet: Invalid tracking, both issues
            row(row_id="9:1", row_kind="amazon", order_name="#A1", kind="mcf", carrier_name="USPS", tracking_number="9361289715570003153164",
                status="pending", source="amazon", shipped_at=ago(4), last_scan_at=None, last_scan_text="Amazon: Shipped by Amazon",
                fulfillment_status="UNFULFILLED", note_done=True, placed_at=ago(6), amazon_status="Shipped by Amazon"),
            # with Amazon since yesterday, not shipped yet: not tracked (a hand check after AMAZON_ANSWER_DAYS)
            row(row_id="9:2", row_kind="amazon", order_name="#A2", order_id=2, kind="mcf", carrier_name="Amazon Logistics US",
                tracking_number=None, status="pending", source="amazon", shipped_at=None, last_scan_at=None, placed_at=ago(11),
                fulfillment_status="UNFULFILLED", amazon_status="Amazon accepted", amazon_requested_at=ago(1)),
            # moving with the carrier but Shopify does not know: Needs checks
            row(row_id="9:5", row_kind="amazon", order_name="#A5", order_id=5, kind="mcf", carrier_name="USPS", tracking_number="9400111",
                status="in_transit", source="amazon", shipped_at=ago(4), last_scan_at=ago(1), fulfillment_status="UNFULFILLED"),
            row(row_id="t", tracking_number="DHLX", order_name="#A4", order_id=4, kind="mcf", carrier_name="DHL Express",
                status="pending", last_scan_at=None, shipped_at=ago(12)),
        ])
        by = {r["order_number"]: r for r in d.rows}
        self.assertEqual(set(by), {"#A1", "#A4", "#A5"})
        # #A4: a DHL number DHL never reported on counts as delivered (owner, 2 Dec)
        self.assertEqual({o: by[o]["cat"] for o in by}, {"#A1": "invalid", "#A4": "delivered", "#A5": "checks"})
        exc = {(x["order"], x["type"]) for x in board.exception_rows(d)}
        self.assertIn(("#A1", "amazon_not_in_shopify"), exc)
        self.assertIn(("#A5", "amazon_not_in_shopify"), exc)
        self.assertIn("Mark it fulfilled in Shopify", board.order_detail(d, "#A1")["packages"][0]["action"])

    def test_shipped_by_amazon_unfulfilled_waits_two_days(self):
        """Marking an Amazon-shipped order fulfilled in Shopify takes the team a day or two (owner, 5 Dec 2026)."""
        def amz(n, days):
            return row(row_id=f"9:{n}", row_kind="amazon", order_name=f"#A{n}", order_id=n, kind="mcf", carrier_name="USPS",
                       tracking_number=f"94001{n}", status="in_transit", source="amazon", shipped_at=ago(days),
                       last_scan_at=ago(0.2), fulfillment_status="UNFULFILLED")
        d = self.ds([amz(1, 0.3), amz(2, 1.5), amz(3, board.AMAZON_FULFIL_DAYS + 0.1)])
        exc = {(x["order"], x["type"]) for x in board.exception_rows(d)}
        self.assertEqual(exc, {("#A3", "amazon_not_in_shopify")})
        by = {r["order_number"]: r["cat"] for r in d.rows}
        self.assertEqual(by, {"#A1": "on_track", "#A2": "on_track", "#A3": "checks"})

    def test_reshipped_parcels_leave_the_delay_figures(self):
        rows = [
            # 1. stuck parcel of #R100, and a later replacement order #R200 that names it
            row(row_id="a", tracking_number="OLD1", order_id=100, order_name="#R100", shipment_id="s1", status="pending",
                last_scan_at=None, shipped_at=ago(30), placed_at=ago(31)),
            row(row_id="b", tracking_number="NEW1", order_id=200, order_name="#R200", shipment_id="s2", status="delivered",
                delivered_at=ago(1), shipped_at=ago(5), placed_at=ago(6)),
            # 2. same items sent again in the same order
            row(row_id="c", tracking_number="OLD2", order_id=300, order_name="#R300", shipment_id="s3", shipped_at=ago(20),
                last_scan_at=ago(15), last_scan_text="USPS Awaiting Item", placed_at=ago(21)),
            row(row_id="d", tracking_number="NEW2", order_id=300, order_name="#R300", shipment_id="s4", shipped_at=ago(4), placed_at=ago(21)),
            # 3. a split shipment (different items) is NOT a reship
            row(row_id="e", tracking_number="SPL1", order_id=400, order_name="#R400", shipment_id="s5", shipped_at=ago(20), placed_at=ago(21)),
            row(row_id="f", tracking_number="SPL2", order_id=400, order_name="#R400", shipment_id="s6", shipped_at=ago(4), placed_at=ago(21)),
        ]
        sn = board.Snapshot(rows, [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.05), "last_status": "ok"}], NOW,
                            items={"s1": {"1"}, "s2": {"9"}, "s3": {"7"}, "s4": {"7"}, "s5": {"5"}, "s6": {"6"}},
                            replacements=[{"id": 200, "name": "#R200", "store": "RBP", "placed_at": ago(6), "refs": ["100"]}],
                            reship_notes=set())
        d = board.build("all", now=NOW, snap=sn)
        rr = {x["tracking"]: x for x in board.reshipped_report(d)["rows"]}
        self.assertEqual(set(rr), {"OLD1", "OLD2"})
        self.assertEqual((rr["OLD1"]["how"], rr["OLD1"]["newOrder"], rr["OLD1"]["newStatus"]), ("replacement_order", "#R200", "delivered"))
        self.assertEqual((rr["OLD2"]["how"], rr["OLD2"]["newTracking"]), ("sent_again", "NEW2"))
        active = {r["tracking_number"] for r in d.active}
        self.assertFalse({"OLD1", "OLD2"} & active)                 # out of every delay figure
        self.assertIn("SPL1", active)                                # split shipment stays
        self.assertEqual(board.list_rows(d, cat="reshipped")["total"], 2)
        self.assertEqual(board.list_rows(d, cat="reshipped")["rows"][0]["cat"], "reshipped")
        self.assertEqual(next(k for k in board.kpis(d) if k["key"] == "reshipped")["value"], 2)
        self.assertIsNotNone(board.order_detail(d, "#R100")["packages"][0]["reshipped"])

    def test_parcel_delivered_by_another_carrier_leaves_the_delay_figures(self):
        rows = [
            # #5680: a USPS label that never moved (critical) while UPS delivered the same order
            row(row_id="a", tracking_number="USPS1", order_id=5680, order_name="#5680", shipment_id="s1", carrier_name="USPS",
                status="in_transit", last_scan_at=ago(58), last_scan_text="USPS Awaiting Item", shipped_at=ago(58), placed_at=ago(60)),
            row(row_id="b", tracking_number="UPS1", order_id=5680, order_name="#5680", shipment_id="s2", carrier_name="UPS",
                status="delivered", delivered_at=ago(54), shipped_at=ago(59), placed_at=ago(60)),
            # same carrier, one delivered and one open: may be a split shipment, stays on the board
            row(row_id="c", tracking_number="SPL1", order_id=700, order_name="#700", shipment_id="s3", carrier_name="USPS",
                status="in_transit", last_scan_at=ago(15), shipped_at=ago(20), placed_at=ago(21)),
            row(row_id="d", tracking_number="SPL2", order_id=700, order_name="#700", shipment_id="s4", carrier_name="USPS",
                status="delivered", delivered_at=ago(16), shipped_at=ago(20), placed_at=ago(21)),
            # sent AFTER the other carrier delivered (an exchange / more items): stays on the board
            row(row_id="e", tracking_number="LATER1", order_id=800, order_name="#800", shipment_id="s5", carrier_name="FedEx",
                status="pending", last_scan_at=None, shipped_at=ago(12), placed_at=ago(40)),
            row(row_id="f", tracking_number="DONE1", order_id=800, order_name="#800", shipment_id="s6", carrier_name="UPS",
                status="delivered", delivered_at=ago(30), shipped_at=ago(35), placed_at=ago(40)),
            # still scanning after the other carrier delivered (a split still moving): stays on the board
            row(row_id="g", tracking_number="MOVING1", order_id=900, order_name="#900", shipment_id="s7", carrier_name="DHL Express",
                status="in_transit", last_scan_at=ago(2), shipped_at=ago(15), placed_at=ago(16)),
            row(row_id="h", tracking_number="DONE2", order_id=900, order_name="#900", shipment_id="s8", carrier_name="UPS",
                status="delivered", delivered_at=ago(10), shipped_at=ago(14), placed_at=ago(16)),
        ]
        sn = board.Snapshot(rows, [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.05), "last_status": "ok"}], NOW,
                            items={}, replacements=[], reship_notes=set())
        d = board.build("all", now=NOW, snap=sn)
        old = {r["tracking_number"]: r for r in d.everything}
        self.assertEqual((old["USPS1"]["reshipped"]["how"], old["USPS1"]["reshipped"]["newCarrier"],
                          old["USPS1"]["reshipped"]["newTracking"]), ("delivered_by_other_carrier", "UPS", "UPS1"))
        self.assertEqual((old["USPS1"]["cat"], old["USPS1"]["deliveredBy"]["by"]), ("delivered", "order"))   # UPS delivered it
        # a parcel with its own carrier scans is a split still on its way: the order is only partly delivered, so it
        # stays open (owner, 4 Dec 2026). So does a tracked parcel sent after the order was delivered, even one the
        # carrier never scanned: a later shipment, not a leftover (owner, 9 Dec 2026; before, LATER1 closed)
        self.assertEqual(old["LATER1"]["cat"], "invalid")
        for t in ("SPL1", "MOVING1", "LATER1"):
            self.assertNotEqual(old[t]["cat"], "delivered", t)
            self.assertEqual(old[t]["partial"], {"delivered": 1, "of": 2}, t)
        self.assertEqual({r["tracking_number"] for r in d.active}, {"SPL1", "MOVING1", "LATER1"})
        pub = {r["tracking"]: r for r in board.list_rows(d)["rows"]}
        self.assertEqual(pub["MOVING1"]["partial"], {"delivered": 1, "of": 2})
        self.assertEqual({x["key"]: x["orders"] for x in board.health(d)["items"]}["partly_delivered"], 3)
        self.assertEqual(board.list_rows(d, cat="reshipped")["total"], 0)
        self.assertEqual(board.list_rows(d, cat="resolved")["total"], 0)          # delivered is never "resolved"

    def test_scans_missing_when_shopify_has_a_newer_scan_than_the_database(self):
        # CPC #7583: the shared sync kept 20 scans ending 14 Nov in the UK; Shopify's newest scan is DHL's 17 Nov hold
        rows = [row(row_id="cut", tracking_number="1874012103", order_id=11, order_name="#7583", last_scan_at=ago(3)),
                row(row_id="ok", tracking_number="OK1", order_id=12, order_name="#2", last_scan_at=ago(2)),
                row(row_id="lag", tracking_number="LAG1", order_id=13, order_name="#3", last_scan_at=ago(2)),
                row(row_id="none", tracking_number="NONE1", order_id=14, order_name="#4", last_scan_at=None),
                row(row_id="dl", tracking_number="DL1", order_id=15, order_name="#5", status="delivered",
                    delivered_at=ago(1), last_scan_at=ago(1))]
        fulfilments = {
            11: [{"trackingInfo": [{"number": "1874012103"}],
                  "events": {"nodes": [{"happenedAt": ago(0.5), "message": "Shipment is on hold"}]}}],
            12: [{"trackingInfo": [{"number": "ok1"}],                                  # same scan as stored: fine
                  "events": {"nodes": [{"happenedAt": ago(2), "message": "Departed"}]}}],
            13: [{"trackingInfo": [{"number": "LAG1"}],                    # newer, but only an hour old: sync lag
                  "events": {"nodes": [{"happenedAt": ago(1 / 24), "message": "Arrived"}]}}],
            14: [{"trackingInfo": [{"number": "NONE1"}],                  # Shopify has scans, the database none
                  "events": {"nodes": [{"happenedAt": ago(1), "message": "Picked up"}]}}],
            15: [{"trackingInfo": [{"number": "DL1"}],                    # delivered: not an open problem
                  "events": {"nodes": [{"happenedAt": ago(0.5), "message": "Delivered"}]}}],
        }
        sn = snap(rows)
        sn.stock_orders = {oid: "|".join(board.scan_tags(fs)) for oid, fs in fulfilments.items()}
        d = board.build("all", now=NOW, snap=sn)
        h = {x["key"]: x for x in board.health(d)["items"]}
        self.assertEqual(h["scans_missing"]["tone"], "warn")
        self.assertEqual(sorted(r["order_number"] for k, r in board.health_rows(d) if k == "scans_missing"),
                         ["#4", "#7583"])
        body, _ = board.csv_health(d)
        self.assertIn("Shipment is on hold", body)
        # nothing read from Shopify (it could not be reached): nothing is flagged
        self.assertEqual({x["key"]: x["orders"] for x in board.health(self.ds(rows))["items"]}["scans_missing"], 0)

    def test_newer_shopify_scan_replaces_the_stored_one_and_shows_the_hold(self):
        # #7583 stored: 14 Nov, in transit in the UK (17 days ago here = critical). Shopify: on hold in Jersey City.
        r = row(row_id="cut", tracking_number="1874012103", order_id=11, order_name="#7583", last_scan_at=ago(17),
                shipped_at=ago(18), last_scan_text="Arrived at DHL Sort Facility EAST MIDLANDS-GBR", last_scan_place="GB")
        sn = snap([r])
        sn.stock_orders = {11: "|".join(board.scan_tags([{
            "trackingInfo": [{"number": "1874012103"}],
            "events": {"nodes": [{"happenedAt": ago(14), "message": "Shipment is on hold", "status": "IN_TRANSIT",
                                  "city": "JERSEY CITY", "province": None, "country": "US"}]}}]))}
        d = board.build("all", now=NOW, snap=sn)
        p = next(x for x in d.everything if x["order_number"] == "#7583")
        self.assertEqual(p["lastScan"], NOW - timedelta(days=14))
        self.assertEqual((p["last_scan_text"], p["last_scan_place"]), ("Shipment is on hold", "JERSEY CITY, US"))
        self.assertEqual(p["stored_last_scan_at"], ago(17))
        self.assertEqual([k for k, _ in p["issues"]], ["carrier_hold"])
        self.assertIn("Shipment is on hold", p["issues"][0][1])
        h = {x["key"]: x["orders"] for x in board.health(d)["items"]}
        self.assertEqual((h["held"], h["scans_missing"]), (1, 1))          # held, and the sync lost the scans
        self.assertEqual(board.health(d)["needAction"], 1)
        # the snapshot's own row is never changed: other brands / later builds still see what was stored
        self.assertEqual(sn.rows[0]["last_scan_at"], ago(17))
        # an older Shopify scan never replaces a newer stored one
        sn.stock_orders = {11: "|".join(board.scan_tags([{"trackingInfo": [{"number": "1874012103"}],
                                                          "events": {"nodes": [{"happenedAt": ago(20), "message": "x"}]}}]))}
        p = board.build("all", now=NOW, snap=sn).everything[0]
        self.assertEqual((p["lastScan"], "stored_last_scan_at" in p), (NOW - timedelta(days=17), False))

    def test_carrier_hold_words(self):
        for text, held in (("Delayed: Bad Address", True), ("Shipment is on hold", True), ("Incorrect address", True),
                           ("Recipient not available", True), ("Delivery refused by recipient", True),
                           ("Held at FedEx location for pickup", True), ("In transit", False),
                           ("Held at Post Office, At Customer Request", False),     # the customer asked for it ("Departed facility", False),
                           ("Customs clearance status updated", False)):     # customs is its own check
            d = self.ds([row(row_id="h", tracking_number="H1", order_name="#H", last_scan_text=text)])
            self.assertEqual(bool(board.hold_text(d.everything[0])), held, text)

    def test_order_detail_reads_scan_history_from_shopify_when_none_is_stored(self):
        from unittest import mock
        d = self.ds([row(row_id="cut", tracking_number="1874012103", order_id=11, order_name="#7583", tracking_id=None)])
        hist = {"1874012103": [{"at": ago(3), "status": "in_transit", "description": "Departed", "location": "GB"},
                               {"at": ago(1), "status": "in_transit", "description": "Shipment is on hold",
                                "location": "JERSEY CITY, US"}]}
        with mock.patch.object(board, "_shopify_events", return_value=hist) as asked:
            out = board.order_detail(d, "#7583")
        asked.assert_called_once_with("RBP", 11)
        self.assertEqual([e["description"] for e in out["packages"][0]["events"]], ["Departed", "Shipment is on hold"])

    def test_shopify_events_are_oldest_first_by_tracking_number(self):
        from unittest import mock
        answer = {"order": {"fulfillments": [{"trackingInfo": [{"number": " t1 "}], "events": {"nodes": [
            {"happenedAt": "2026-11-17T16:53:51Z", "status": "IN_TRANSIT", "message": "Shipment is on hold",
             "city": "JERSEY CITY", "province": None, "country": "US"},
            {"happenedAt": "2026-11-13T13:02:54Z", "status": "IN_TRANSIT", "message": None, "city": None,
             "province": None, "country": None}]}}]}}
        with mock.patch("flowmerce.modules.seo.integrations.shopify.configured", return_value=True), \
             mock.patch("flowmerce.modules.seo.integrations.shopify._gql", return_value=answer):
            out = board._shopify_events("CPC", 12292308730015)
        self.assertEqual([e["description"] for e in out["T1"]], ["In transit", "Shipment is on hold"])
        self.assertEqual(out["T1"][1]["location"], "JERSEY CITY, US")
        with mock.patch("flowmerce.modules.seo.integrations.shopify.configured", return_value=True), \
             mock.patch("flowmerce.modules.seo.integrations.shopify._gql", side_effect=RuntimeError("down")):
            self.assertEqual(board._shopify_events("CPC", 1), {})         # Shopify down: the panel still works

    def test_scan_tags_survive_odd_carrier_text(self):
        tags = board.scan_tags([{"trackingInfo": [{"number": " ab 12 "}, {"number": ""}],
                                 "events": {"nodes": [{"happenedAt": "2026-11-17T16:53:51Z",
                                                       "message": "On hold |\taddress\nneeded"}]}},
                                {"trackingInfo": [{"number": "X"}], "events": {"nodes": []}}])
        self.assertEqual(tags, ["scan:AB12\t2026-11-17T16:53:51Z\tOn hold address needed\t\t"])
        facts = board.order_facts({7: "archived|" + tags[0]})
        self.assertTrue(facts[7]["archived"])
        self.assertEqual(facts[7]["scans"]["AB12"][1], "On hold address needed")

    def test_delivered_order_hides_its_no_tracking_fulfilment_and_scan_says_delivered(self):
        rows = [
            # # RBP6462: DHL parcel delivered; a later Shopify fulfilment with no tracking number
            row(row_id="a", tracking_number="2375772626", order_id=6462, order_name="#R6462", shipment_id="s1",
                status="delivered", delivered_at=ago(30), shipped_at=ago(33), placed_at=ago(47)),
            row(row_id="b", row_kind="shipment", tracking_number=None, order_id=6462, order_name="#R6462",
                shipment_id="s2", status="pending", last_scan_at=None, shipped_at=ago(2), placed_at=ago(47)),
            # the carrier's last scan says delivered, the status never caught up
            row(row_id="c", tracking_number="DLV1", order_id=6500, order_name="#R6500", status="in_transit",
                last_scan_at=ago(3), last_scan_text="Delivered, Front Door/Porch", shipped_at=ago(12), placed_at=ago(13)),
            # dispatched without tracking and nothing delivered: still a problem
            row(row_id="d", row_kind="shipment", tracking_number=None, order_id=6600, order_name="#R6600",
                shipment_id="s3", status="pending", last_scan_at=None, shipped_at=ago(4), placed_at=ago(6)),
        ]
        sn = board.Snapshot(rows, [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.05), "last_status": "ok"}], NOW,
                            items={}, replacements=[], reship_notes=set())
        d = board.build("all", now=NOW, snap=sn)
        orders = {e["order"] for e in board.exception_rows(d)}
        self.assertEqual(orders, {"#R6600"})
        self.assertEqual({r["order_number"] for r in d.active}, {"#R6600"})
        nt = next(r for r in d.everything if r["row_id"] == "b")
        self.assertIn("no tracking number", nt["deliveredBy"]["detail"])
        self.assertEqual(next(r for r in d.everything if r["row_id"] == "c")["cat"], "delivered")   # scan says delivered
        self.assertEqual(board.public_row(d, nt, {})["cat"], "delivered")

    def test_two_orders_in_one_parcel_are_both_delivered(self):
        rows = [
            # CPC #6949 owns the tracking row of DHL 4503128464 and it is delivered
            row(row_id="a", store="CPC", tracking_number="4503128464", order_id=6949, order_name="#6949",
                shipment_id="s1", status="delivered", delivered_at=ago(1), shipped_at=ago(6), placed_at=ago(60)),
            # #6948 went in the same box: a fulfilment row that only reads the shared number (still "in transit")
            row(row_id="b", row_kind="shipment", store="CPC", tracking_number="4503128464", order_id=6948,
                order_name="#6948", shipment_id="s2", status="in_transit", shipped_at=ago(6), placed_at=ago(60)),
            # same number in the other store is a different parcel
            row(row_id="c", row_kind="shipment", store="RBP", tracking_number="4503128464", order_id=7000,
                order_name="#R7000", shipment_id="s3", status="in_transit", shipped_at=ago(6), placed_at=ago(8)),
        ]
        sn = board.Snapshot(rows, [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.05), "last_status": "ok"}], NOW,
                            items={}, replacements=[], reship_notes=set())
        d = board.build("all", now=NOW, snap=sn)
        b = next(r for r in d.everything if r["row_id"] == "b")
        self.assertFalse(b["missingTracking"])                     # the shared number counts as its tracking
        self.assertEqual((b["cat"], b["deliveredBy"]["outcome"]), ("delivered", "delivered"))
        self.assertIn("#6949", b["deliveredBy"]["detail"])
        self.assertEqual({r["order_number"] for r in d.active}, {"#R7000"})
        self.assertNotIn("#6948", {e["order"] for e in board.exception_rows(d)})
        self.assertEqual(board.public_row(d, b, {})["cat"], "delivered")

    def test_any_number_on_the_fulfilment_counts_when_another_order_owns_its_row(self):
        rows = [
            # CPC #8426 owns the tracking row of TBA336415473219, delivered by Amazon
            row(row_id="a", store="CPC", carrier_name="Amazon Logistics US", tracking_number="TBA336415473219",
                order_id=8426, order_name="#8426", shipment_id="s1", status="delivered", delivered_at=ago(1),
                shipped_at=ago(5), placed_at=ago(10)),
            # #8446's fulfilment lists TBA336415473219 AND a USPS number; its row shows only the USPS one
            row(row_id="b", store="CPC", carrier_name="USPS", tracking_number="9361289704070543546395", order_id=8446,
                order_name="#8446", shipment_id="s2", status="pending", last_scan_at=None, shipped_at=ago(5),
                placed_at=ago(10)),
            # a parcel whose fulfilment lists only its own number stays open
            row(row_id="c", store="CPC", tracking_number="OPEN1", order_id=8500, order_name="#8500", shipment_id="s3",
                shipped_at=ago(3), placed_at=ago(4)),
        ]
        sn = board.Snapshot(rows, [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.05), "last_status": "ok"}], NOW,
                            items={}, replacements=[], reship_notes=set(),
                            numbers={"s1": {"TBA336415473219"}, "s2": {"TBA336415473219", "9361289704070543546395"},
                                     "s3": {"OPEN1"}})
        d = board.build("all", now=NOW, snap=sn)
        b = next(r for r in d.everything if r["row_id"] == "b")
        self.assertEqual(b["cat"], "delivered")
        self.assertIn("#8426", b["deliveredBy"]["detail"])
        self.assertEqual({r["order_number"] for r in d.active}, {"#8500"})

    def test_fulfilment_without_any_number_is_still_missing_tracking(self):
        d = self.ds([row(row_id="d", row_kind="shipment", tracking_number=None, order_name="#R1", status="pending",
                         last_scan_at=None, shipped_at=ago(4), placed_at=ago(6))])
        self.assertTrue(d.everything[0]["missingTracking"])
        self.assertIn("missing_tracking", {e["type"] for e in board.exception_rows(d)})

    def test_amazon_extra_parcel_is_delivered_when_the_shopify_order_arrived(self):
        # #7254: Shopify lists two Amazon parcels, both delivered; Amazon's extra parcel said "delivery date unavailable"
        rows = [
            row(row_id="a", tracking_number="TBA1", order_id=7254, order_name="#7254", shipment_id="s1",
                carrier_name="Amazon Logistics US", status="delivered", delivered_at=ago(37), shipped_at=ago(40), placed_at=ago(42)),
            row(row_id="b", tracking_number="TBA2", order_id=7254, order_name="#7254", shipment_id="s1",
                carrier_name="Amazon Logistics US", status="delivered", delivered_at=ago(22), shipped_at=ago(40), placed_at=ago(42)),
            row(row_id="c", row_kind="amazon", tracking_number="TBA3", order_id=7254, order_name="#7254",
                carrier_name="Amazon Logistics US", status="exception", raw_status="DELAYED", last_scan_at=ago(32),
                last_scan_text="Delivery date is currently unavailable", shipped_at=ago(40), placed_at=ago(42),
                amazon_extra=["Amazon Logistics US TBA1", "Amazon Logistics US TBA2"]),
            # an extra Amazon parcel while a Shopify parcel is still on its way: stays open
            row(row_id="d", tracking_number="TBA4", order_id=7300, order_name="#7300", shipment_id="s2",
                carrier_name="Amazon Logistics US", status="in_transit", last_scan_at=ago(1), shipped_at=ago(3), placed_at=ago(4)),
            row(row_id="e", row_kind="amazon", tracking_number="TBA5", order_id=7300, order_name="#7300",
                carrier_name="Amazon Logistics US", status="exception", raw_status="DELAYED", last_scan_at=ago(1),
                shipped_at=ago(3), placed_at=ago(4), amazon_extra=["Amazon Logistics US TBA4"]),
        ]
        sn = board.Snapshot(rows, [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.05), "last_status": "ok"}], NOW,
                            items={}, replacements=[], reship_notes=set())
        d = board.build("all", now=NOW, snap=sn)
        active = {r["tracking_number"] for r in d.active}
        self.assertNotIn("TBA3", active)
        self.assertIn("TBA5", active)
        self.assertFalse([e for e in board.exception_rows(d) if e["order"] == "#7254"])
        p = {x["tracking"]: x for x in board.order_detail(d, "#7254")["packages"]}
        self.assertEqual((p["TBA3"]["cat"], p["TBA3"]["label"]), ("delivered", "Delivered"))
        self.assertIn("TBA1", p["TBA3"]["deliveredBy"]["detail"])

    def test_reshipped_parcel_is_delivered_when_its_replacement_arrived(self):
        rows = [
            row(row_id="a", tracking_number="OLDU", order_id=6127, order_name="#R6127", shipment_id="s1", carrier_name="USPS",
                status="in_transit", last_scan_at=ago(51), shipped_at=ago(50), placed_at=ago(52)),
            row(row_id="b", tracking_number="NEWU", order_id=6127, order_name="#R6127", shipment_id="s2", carrier_name="USPS",
                status="delivered", delivered_at=ago(43), shipped_at=ago(45), placed_at=ago(52)),
        ]
        sn = board.Snapshot(rows, [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.05), "last_status": "ok"}], NOW,
                            items={}, replacements=[], reship_notes=set())
        d = board.build("all", now=NOW, snap=sn)
        old = next(r for r in d.everything if r["tracking_number"] == "OLDU")
        self.assertEqual((old["cat"], old["deliveredBy"]["by"]), ("delivered", "order"))
        self.assertEqual(board.reshipped_report(d)["rows"], [])      # delivered, not waiting in Reshipped

    def test_same_carrier_parcel_sent_again_later_and_delivered(self):
        rows = [
            # # RBP6127: USPS label never moved; a second USPS parcel sent 5 days later was delivered
            row(row_id="a", tracking_number="OLDU", order_id=6127, order_name="#R6127", shipment_id="s1", carrier_name="USPS",
                status="in_transit", last_scan_at=ago(51), shipped_at=ago(50), placed_at=ago(52)),
            row(row_id="b", tracking_number="NEWU", order_id=6127, order_name="#R6127", shipment_id="s2", carrier_name="USPS",
                status="delivered", delivered_at=ago(43), shipped_at=ago(45), placed_at=ago(52)),
        ]
        sn = board.Snapshot(rows, [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.05), "last_status": "ok"}], NOW,
                            items={}, replacements=[], reship_notes=set())
        d = board.build("all", now=NOW, snap=sn)
        old = next(r for r in d.everything if r["tracking_number"] == "OLDU")
        self.assertEqual(old["reshipped"]["how"], "delivered_by_later_parcel")
        self.assertFalse(board.exception_rows(d))

    def test_one_checks_row_per_order_with_every_issue_as_a_tag(self):
        d = self.ds([
            row(row_id="a", row_kind="shipment", tracking_number=None, order_id=6927, order_name="#6927", status="pending",
                last_scan_at=None),
            row(row_id="b", row_kind="amazon", tracking_number="TBA7", order_id=6927, order_name="#6927", kind="mcf",
                carrier_name="Amazon Logistics US", status="in_transit", last_scan_at=ago(1), fulfillment_status="UNFULFILLED"),
        ])
        ex = board.checks(d)["exceptions"]
        self.assertEqual([r["order"] for r in ex["rows"]], ["#6927"])
        self.assertEqual(ex["rows"][0]["types"], ["missing_tracking", "amazon_not_in_shopify"])
        self.assertEqual((ex["total"], ex["counts"]["missing_tracking"], ex["counts"]["amazon_not_in_shopify"]), (1, 1, 1))
        self.assertEqual(board.checks(d)["counts"], {"tracking_missing": 1, "invalid": 0, "checks": 0})

    def test_parcel_sent_after_the_replacement_is_not_replaced_by_it(self):
        rows = [row(row_id="a", tracking_number="LATE1", order_id=100, order_name="#R100", status="in_transit",
                    last_scan_at=ago(1), shipped_at=ago(3), placed_at=ago(31))]
        sn = board.Snapshot(rows, [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.05), "last_status": "ok"}], NOW,
                            items={}, replacements=[{"id": 200, "name": "#R200", "store": "RBP", "placed_at": ago(10), "refs": ["100"]}],
                            reship_notes=set())
        d = board.build("all", now=NOW, snap=sn)
        self.assertEqual(board.reshipped_report(d)["rows"], [])

    def test_reference_pattern(self):
        self.assertEqual(board.REF_RE.findall("Replacement for #5378 damaged"), ["5378"])
        self.assertEqual(board.REF_RE.findall("replacement for order # RBP 7942"), ["7942"])
        self.assertEqual(board.REF_RE.findall("replacement, customer happy"), [])

    def _mcf(self, **kw):
        base = {"sfo_id": "SHOP-RBP1-1", "store": "RBP", "displayable_order_id": "RBP1", "order_status": "Complete",
                "received_at": ago(8), "order_status_at": ago(2), "amazon_shipment_id": "S1", "shipment_status": "SHIPPED",
                "shipped_at": ago(7), "package_number": "1", "tracking_number": "TBA111", "carrier_code": "AMZL",
                "estimated_arrival": ago(3), "tracking_status": "DELIVERED", "tracking_status_text": "Delivered",
                "delivered_at": ago(2), "last_event_at": ago(2), "last_event_text": "Delivered", "last_event_city": "Austin",
                "last_event_state": "TX", "events": [{"at": ago(2), "code": "EVENT_301", "text": "Delivered", "city": "Austin", "state": "TX"}],
                "fetched_at": ago(0.1)}
        if kw.get("tracking_status", "DELIVERED") != "DELIVERED":   # Amazon's text follows its status, as in real data
            text = str(kw["tracking_status"] or "Shipped").replace("_", " ").capitalize()
            base.update(tracking_status_text=text, last_event_text=text,
                        events=[{"at": ago(1), "code": "EVENT_101", "text": text, "city": "Austin", "state": "TX"}])
        base.update(kw)
        return base

    def mds(self, rows, mcf):
        sn = board.Snapshot(rows, [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.05), "last_status": "ok"}], NOW, mcf=mcf)
        return board.build("all", now=NOW, snap=sn)

    def test_amazon_delivery_marks_a_shopify_parcel_delivered(self):
        d = self.mds([row(row_id="a", order_name="# RBP1", carrier_name="Amazon Logistics US", tracking_number="TBA111",
                          status="pending", last_scan_at=None, kind="mcf", shipped_at=ago(7))], [self._mcf()])
        r = d.rows[0]
        self.assertEqual((r["cat"], r["source"], r["deliveredAt"].date()), ("delivered", "amazon", (NOW - board.timedelta(days=2)).date()))
        self.assertEqual(board.order_detail(d, "# RBP1")["packages"][0]["events"][0]["description"], "Amazon: Delivered")

    def test_unfulfilled_order_becomes_amazon_parcels(self):
        order = row(row_id="o", row_kind="order", order_name="# RBP1", tracking_number=None, carrier_name=None, status=None,
                    shipped_at=None, last_scan_at=None, placed_at=ago(9), fulfillment_status="UNFULFILLED")
        d = self.mds([order], [self._mcf(tracking_status="IN_TRANSIT", delivered_at=None, last_event_text="Departed facility")])
        r = d.rows[0]
        self.assertEqual((r["row_kind"], r["stage"], r["normalized_tracking_status"]), ("amazon", "dispatched", "in_transit"))
        self.assertTrue(r["track_url"].startswith("https://track.amazon.com/"))
        # Amazon got it yesterday and has not shipped yet: not dispatched, so not tracked
        d = self.mds([order], [self._mcf(order_status="Received", shipment_status=None, shipped_at=None, package_number=None,
                                         tracking_number=None, tracking_status=None, delivered_at=None, last_event_at=None,
                                         events=[], received_at=ago(1))])
        self.assertEqual((d.rows, d.everything), ([], []))
        # three days on and still not shipped: Needs checks (owner, 4 Dec 2026)
        d = self.mds([order], [self._mcf(order_status="Received", shipment_status=None, shipped_at=None, package_number=None,
                                         tracking_number=None, tracking_status=None, delivered_at=None, last_event_at=None,
                                         events=[], received_at=ago(3))])
        self.assertEqual([(r["cat"], r["amazonUnshipped"]) for r in d.rows], [("checks", 3)])

    UNSHIPPED = {"order_status": "Planning", "shipment_status": None, "shipped_at": None, "package_number": None,
                 "tracking_number": None, "tracking_status": None, "delivered_at": None, "last_event_at": None, "events": [],
                 "estimated_arrival": None}

    def test_stuck_amazon_part_of_an_order_sent_another_way_is_a_hand_check(self):
        # RBP9829 (5 Dec 2026): FedEx from India on its way, Amazon's part still "Planning" 5 days on
        fedex = row(row_id="f", order_name="# RBP1", carrier_name="FedEx", tracking_number="FX1", shipped_at=ago(2),
                    last_scan_at=ago(0.5), placed_at=ago(6))
        d = self.mds([fedex], [self._mcf(**self.UNSHIPPED, received_at=ago(5))])
        got = {r["tracking_number"] or "amazon": r for r in d.rows}
        self.assertEqual((got["amazon"]["cat"], got["amazon"]["amazonUnshipped"]), ("yellow", 5))   # by age (29 Dec)
        text = dict(got["amazon"]["issues"])["amazon_not_shipped"]
        self.assertIn("FedEx FX1", text)
        self.assertIn("cancel it in Seller Central", text)
        # requested yesterday: not late yet, so not listed
        d = self.mds([fedex], [self._mcf(**self.UNSHIPPED, received_at=ago(1))])
        self.assertEqual([r["tracking_number"] for r in d.rows], ["FX1"])
        # a request that shipped is not added a second time as "not shipped"
        d = self.mds([fedex], [self._mcf(tracking_status="IN_TRANSIT", delivered_at=None),
                               self._mcf(**{**self.UNSHIPPED, "package_number": "2"}, received_at=ago(5))])
        self.assertFalse(any(r.get("amazonUnshipped") for r in d.everything))

    def test_stuck_amazon_request_stays_open_when_the_order_was_delivered(self):
        # CPC #9143: one Amazon box delivered, a second MCF order still "Planning" 3 days later
        order = row(row_id="o", row_kind="order", order_name="# RBP1", tracking_number=None, carrier_name=None, status=None,
                    shipped_at=None, last_scan_at=None, placed_at=ago(4), fulfillment_status="UNFULFILLED")
        d = self.mds([order], [self._mcf(received_at=ago(3.5)),
                               self._mcf(**self.UNSHIPPED, sfo_id="SHOP-RBP1-2", received_at=ago(3.2))])
        open_ = [r for r in d.rows if r["cat"] != "delivered"]
        self.assertEqual([(r["cat"], r["amazonUnshipped"]) for r in open_], [("checks", 3)])

    def test_second_amazon_box_still_moving_is_not_closed_by_the_first(self):
        # CPC #9268: Amazon shipped an order in two boxes; one arrived, the other is still scanning
        order = row(row_id="o", row_kind="order", order_name="# RBP1", tracking_number=None, carrier_name=None, status=None,
                    shipped_at=None, last_scan_at=None, placed_at=ago(4), fulfillment_status="UNFULFILLED")
        moving = self._mcf(package_number="2", tracking_number="TBA222", tracking_status="IN_TRANSIT", delivered_at=None,
                           last_event_at=ago(0.2), estimated_arrival=ago(-1))
        d = self.mds([order], [self._mcf(), moving])
        r = next(x for x in d.everything if x["tracking_number"] == "TBA222")
        self.assertNotEqual(r["cat"], "delivered")
        self.assertEqual(r["partial"], {"delivered": 1, "of": 2})
        # RBP9734: both boxes on one Shopify fulfilment; the delivered one must not close the moving one
        rows = [row(row_id="a", order_name="# RBP1", carrier_name="Amazon Logistics US", tracking_number="TBA111", status="pending",
                    last_scan_at=None, kind="mcf", shipped_at=ago(7), shipment_id="s1"),
                row(row_id="b", order_name="# RBP1", carrier_name="Amazon Logistics US", tracking_number="TBA222", status="pending",
                    last_scan_at=None, kind="mcf", shipped_at=ago(7), shipment_id="s1")]
        sn = board.Snapshot(rows, [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.05), "last_status": "ok"}], NOW,
                            mcf=[self._mcf(), moving], numbers={"s1": {"TBA111", "TBA222"}})
        d = board.build("all", now=NOW, snap=sn)
        r = next(x for x in d.everything if x["tracking_number"] == "TBA222")
        self.assertNotEqual(r["cat"], "delivered")

    def test_amazon_delay_is_a_hand_check_only_after_the_expected_date(self):
        shop = row(row_id="a", order_name="# RBP1", carrier_name="Amazon Logistics US", tracking_number="TBA111", status="pending",
                   last_scan_at=None, kind="mcf", shipped_at=ago(1))
        delayed = {"tracking_status": "DELAYED", "delivered_at": None, "shipped_at": ago(1), "last_event_at": ago(0.2),
                   "last_event_text": "Package delayed in transit"}
        # due today: Amazon's "delayed" is not a hand check yet
        d = self.mds([shop], [self._mcf(**delayed, estimated_arrival=NOW.date().isoformat())])
        self.assertNotIn("amazon_problem", dict(d.rows[0]["issues"]))
        self.assertNotIn(d.rows[0]["cat"], board.HAND_CHECKS)
        # due yesterday: it is
        d = self.mds([shop], [self._mcf(**delayed, estimated_arrival=(NOW - timedelta(days=1)).date().isoformat())])
        self.assertIn("amazon_problem", dict(d.rows[0]["issues"]))
        self.assertEqual(d.rows[0]["cat"], "checks")

    def test_amazon_failed_attempt_and_pickup_are_named_for_what_they_are(self):
        shop = row(row_id="a", order_name="# RBP1", carrier_name="Amazon Logistics US", tracking_number="TBA111", status="pending",
                   last_scan_at=None, kind="mcf", shipped_at=ago(4))
        # RBP8489: a failed attempt was ignored (Amazon's DELIVERY_ATTEMPTED had no meaning on the board)
        d = self.mds([shop], [self._mcf(tracking_status="DELIVERY_ATTEMPTED", delivered_at=None, last_event_at=ago(0.5),
                                        last_event_text="Delivery attempted, but security access code is required")])
        self.assertIn("failed delivery attempt", dict(d.rows[0]["issues"])["amazon_problem"])
        # RBP9854: Amazon's code says DELAYED, its words say the post office holds it for the customer
        d = self.mds([shop], [self._mcf(tracking_status="DELAYED", delivered_at=None, last_event_at=ago(3),
                                        estimated_arrival=ago(2), last_event_text="Package available for pickup.")])
        issues = dict(d.rows[0]["issues"])
        self.assertEqual(list(issues), ["carrier_pickup"])
        self.assertIn("customer to collect", issues["carrier_pickup"])
        self.assertEqual(d.rows[0]["cat"], "checks")       # a hand check: someone must tell the customer (owner, 5 Dec)

    def test_cancelled_amazon_order_is_shown_nowhere(self):
        order = row(row_id="o", row_kind="order", order_name="# RBP1", tracking_number=None, carrier_name=None, status=None,
                    shipped_at=None, last_scan_at=None, placed_at=ago(3))
        self.assertEqual(self.mds([order], [self._mcf(order_status="Cancelled")]).everything, [])

    def test_second_amazon_order_is_a_reship(self):
        order = row(row_id="o", row_kind="order", order_name="# RBP1", tracking_number=None, carrier_name=None, status=None,
                    shipped_at=None, last_scan_at=None, placed_at=ago(30))
        first = self._mcf(sfo_id="SHOP-RBP1-1", received_at=ago(29), shipped_at=ago(28), tracking_number="TBA1",
                          tracking_status="IN_TRANSIT", delivered_at=None, last_event_at=ago(20))
        second = self._mcf(sfo_id="SHOP-RBP1-2", received_at=ago(6), shipped_at=ago(5), tracking_number="TBA2")
        d = self.mds([order], [first, second])
        old = next(r for r in d.everything if r["tracking_number"] == "TBA1")
        self.assertEqual(old["reshipped"]["how"], "second_amazon_order")
        self.assertEqual(old["cat"], "delivered")                    # the second order was delivered: order delivered
        self.assertEqual([r["tracking_number"] for r in d.rows], ["TBA2"])
        # while the second Amazon order is still on its way, the first waits in Reshipped
        second_moving = self._mcf(sfo_id="SHOP-RBP1-2", received_at=ago(6), shipped_at=ago(5), tracking_number="TBA2",
                                  tracking_status="IN_TRANSIT", delivered_at=None, last_event_at=ago(1))
        d = self.mds([order], [first, second_moving])
        rr = board.reshipped_report(d)["rows"]
        self.assertEqual([(x["tracking"], x["how"]) for x in rr], [("TBA1", "second_amazon_order")])

    def test_same_day_amazon_orders_are_a_split_not_a_reship(self):
        order = row(row_id="o", row_kind="order", order_name="# RBP1", tracking_number=None, carrier_name=None, status=None,
                    shipped_at=None, last_scan_at=None, placed_at=ago(6))
        a = self._mcf(sfo_id="SHOP-RBP1-1", received_at=ago(5), tracking_number="TBA1", tracking_status="IN_TRANSIT", delivered_at=None)
        b = self._mcf(sfo_id="SHOP-RBP1-2", received_at=ago(4.9), tracking_number="TBA2", tracking_status="IN_TRANSIT", delivered_at=None)
        d = self.mds([order], [a, b])
        self.assertEqual(board.reshipped_report(d)["rows"], [])
        self.assertEqual(sorted(r["tracking_number"] for r in d.rows), ["TBA1", "TBA2"])

    def test_amazon_parcel_missing_from_a_fulfilled_shopify_order(self):
        shop = row(row_id="s", order_name="# RBP1", carrier_name="FedEx", tracking_number="FX1", status="in_transit",
                   shipped_at=ago(3), last_scan_at=ago(1), fulfillment_status="FULFILLED")
        d = self.mds([shop], [self._mcf(tracking_number="TBA9", tracking_status="IN_TRANSIT", delivered_at=None, last_event_at=ago(1))])
        extra = next(r for r in d.rows if r["tracking_number"] == "TBA9")
        self.assertEqual((extra["row_kind"], extra["amazon_extra"]), ("amazon", ["FedEx FX1"]))
        # a split order (part from India with FedEx, part from Amazon's US stock): both parcels are tracked, so it is
        # not a hand check (owner, 5 Dec 2026)
        self.assertEqual(board.exception_rows(d), [])
        self.assertEqual(extra["cat"], "on_track")
        # the same Amazon parcel already on the Shopify order is not an extra
        d = self.mds([shop], [self._mcf(tracking_number="FX1")])
        self.assertEqual(len(d.everything), 1)

    def test_amazon_box_under_another_number_is_the_same_parcel(self):
        # RBP8023: Shopify typed 9361...488 (no scans), Amazon shipped the same box as 9361...506 and delivered it
        shop = row(row_id="s", order_name="# RBP1", carrier_name="USPS", tracking_number="9361289739070460026488",
                   status="in_transit", kind="mcf", shipped_at=ago(19), last_scan_at=ago(18), fulfillment_status="FULFILLED")
        amz = self._mcf(tracking_number="9361289739070506789506", carrier_code="USPS",
                        shipped_at=(NOW - board.timedelta(days=19, minutes=5)).isoformat())
        d = self.mds([shop], [amz])
        self.assertEqual(len(d.everything), 1)
        r = d.everything[0]
        self.assertEqual((r["tracking_number"], r["cat"], r["amazon_tracking"]),
                         ("9361289739070460026488", "delivered", "9361289739070506789506"))
        self.assertIn("9361289739070506789506", r["track_url"])
        self.assertEqual(board.public_row(d, r, {})["amazonTracking"], "9361289739070506789506")
        # days apart: a reship, still its own parcel
        later = self._mcf(tracking_number="9361289739070506789506", carrier_code="USPS", shipped_at=ago(10))
        self.assertEqual(len(self.mds([shop], [later]).everything), 2)
        # another carrier the same day: a split, still its own parcel
        other = self._mcf(tracking_number="TBA9", shipped_at=(NOW - board.timedelta(days=19)).isoformat())
        self.assertEqual(len(self.one_tracking([shop], [other], on=False).everything), 2)  # whatever .env says

    def one_tracking(self, rows, mcf, on=True):
        """The board with SHIPPING_MCF_ONE_TRACKING on (or off) for one build."""
        with unittest.mock.patch.dict("os.environ", {"SHIPPING_MCF_ONE_TRACKING": "on" if on else ""}):
            return self.mds(rows, mcf)

    def handed_to_fedex(self, **kw):
        """Sent from Amazon's location (kind "mcf"), Shopify names FedEx, Amazon's record says Amazon Logistics, 23 hours
        apart (12 Dec 2026)."""
        base = dict(row_id="s", order_name="# RBP1", carrier_name="FedEx", tracking_number="FX1", status="in_transit",
                    kind="mcf", amazon_ref="SHOP-RBP1-1", shipped_at=ago(8), last_scan_at=ago(1),
                    last_scan_text="Departed FedEx hub", fulfillment_status="FULFILLED")
        return row(**{**base, **kw})

    def amazon_tba(self, **kw):
        base = dict(tracking_number="TBA9", carrier_code="AMZL", tracking_status="IN_TRANSIT", delivered_at=None,
                    shipped_at=(NOW - board.timedelta(days=8, hours=-23)).isoformat(), last_event_at=ago(0.5))
        return self._mcf(**{**base, **kw})

    def test_a_box_amazon_handed_to_fedex_is_one_parcel_with_fedex_tracking(self):
        d = self.one_tracking([self.handed_to_fedex()], [self.amazon_tba()])
        self.assertEqual(len(d.everything), 1)
        r = d.everything[0]
        self.assertEqual((r["tracking_number"], r["carrier_name"], r["amazon_tracking"]), ("FX1", "FedEx", "TBA9"))
        self.assertEqual((r["source"], r["last_scan_text"]), ("shopify", "Departed FedEx hub"))  # FedEx's own word
        self.assertEqual(r["track_url"], "u")                                        # not Amazon's page
        self.assertEqual(board.order_detail(d, "# RBP1")["packages"][0]["amazonTracking"], "TBA9")

    def test_switched_off_the_hand_off_stays_two_parcels(self):
        d = self.one_tracking([self.handed_to_fedex()], [self.amazon_tba()], on=False)
        self.assertEqual(sorted(r["tracking_number"] for r in d.everything), ["FX1", "TBA9"])

    def test_amazon_saying_delivered_closes_the_handed_off_parcel(self):
        d = self.one_tracking([self.handed_to_fedex()], [self.amazon_tba(tracking_status="DELIVERED", delivered_at=ago(0.5))])
        self.assertEqual([(r["tracking_number"], r["cat"], r["status"], r["source"]) for r in d.everything],
                         [("FX1", "delivered", "delivered", "amazon")])

    def test_amazon_naming_the_partner_gives_the_parcel_the_partners_number(self):
        shop = row(row_id="s", tracking_id="tid5", order_name="# RBP1", carrier_name="Amazon Logistics", tracking_number="TBA5",
                   status="in_transit", kind="mcf", shipped_at=ago(8), last_scan_at=ago(2), fulfillment_status="FULFILLED")
        usps = self.amazon_tba(tracking_number="9361289739070500000001", carrier_code="USPS")
        d = self.one_tracking([shop], [usps])
        self.assertEqual(len(d.everything), 1)
        r = d.everything[0]
        self.assertEqual((r["tracking_number"], r["carrier_name"], r["amazon_tracking"], r["source"]),
                         ("9361289739070500000001", "USPS", "TBA5", "amazon"))
        self.assertIn("9361289739070500000001", r["track_url"])
        # the history under that number is Amazon's, not the old Amazon number's own scans (reviewer, 12 Dec 2026)
        tba_scans = {r["tracking_id"]: [{"at": ago(3), "status": "in_transit", "description": "TBA scan", "location": ""}]}
        with unittest.mock.patch.object(board, "_events", lambda ids: tba_scans):
            events = board.order_detail(d, "# RBP1")["packages"][0]["events"]
        self.assertTrue(events and all(e["description"].startswith("Amazon: ") for e in events), events)

    def test_two_different_partners_are_never_one_parcel(self):
        shop = row(row_id="s", order_name="# RBP1", carrier_name="USPS", tracking_number="9361289739070500000002",
                   status="in_transit", kind="mcf", shipped_at=ago(8), last_scan_at=ago(2), fulfillment_status="FULFILLED")
        d = self.one_tracking([shop], [self.amazon_tba(tracking_number="1Z999", carrier_code="UPS")])
        self.assertEqual(len(d.everything), 2)

    def test_a_partner_parcel_sent_from_india_is_not_paired(self):
        # DHL sent from India the same day as Amazon's part is a split order, even though the hub puts the order's
        # Amazon link (amazon_ref) on every parcel of the order (reviewer, 12 Dec 2026)
        india = row(row_id="s", order_name="# RBP1", carrier_name="DHL Express", tracking_number="DHL1", status="in_transit",
                    kind="own", amazon_ref="SHOP-RBP1-1", shipped_at=ago(8), last_scan_at=ago(1),
                    fulfillment_status="FULFILLED")
        self.assertEqual(sorted(r["tracking_number"] for r in self.one_tracking([india], [self.amazon_tba()]).everything),
                         ["DHL1", "TBA9"])

    def test_a_parcel_with_no_named_carrier_is_not_a_partner(self):
        for blank in ("", "Other"):
            d = self.one_tracking([self.handed_to_fedex(carrier_name=blank)], [self.amazon_tba()])
            self.assertEqual(len(d.everything), 2, blank)

    def test_a_hand_off_days_apart_is_a_reship_not_the_same_box(self):
        d = self.one_tracking([self.handed_to_fedex()], [self.amazon_tba(shipped_at=ago(3))])
        self.assertEqual(len(d.everything), 2)

    def test_unfulfillable_amazon_order_is_not_tracked(self):
        order = row(row_id="o", row_kind="order", order_name="# RBP1", tracking_number=None, carrier_name=None, status=None,
                    shipped_at=None, last_scan_at=None, placed_at=ago(3))
        self.assertEqual(self.mds([order], [self._mcf(order_status="Unfulfillable", tracking_number=None)]).everything, [])

    def test_out_for_delivery_from_amazon(self):
        d = self.mds([row(row_id="a", order_name="# RBP1", carrier_name="Amazon Logistics US", tracking_number="TBA111",
                          status="pending", last_scan_at=None, shipped_at=ago(2))],
                     [self._mcf(tracking_status="OUT_FOR_DELIVERY", delivered_at=None, last_event_at=ago(0.1))])
        self.assertEqual(d.rows[0]["normalized_tracking_status"], "out_for_delivery")

    def test_amazon_order_without_store_matches_only_a_unique_order_number(self):
        rows = [row(row_id="a", order_name="#7", store="CPC", tracking_number="X1", status="pending", last_scan_at=None),
                row(row_id="b", order_name="# RBP7", store="RBP", tracking_number="X2", status="pending", last_scan_at=None)]
        d = self.mds(rows, [self._mcf(store=None, sfo_id="MCF-7", displayable_order_id="7", tracking_number="ZZZ")])
        self.assertTrue(all(r["source"] != "amazon" for r in d.rows))      # ambiguous: left alone

    def test_freshness(self):
        self.assertEqual(board.freshness(snap([], [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.5), "last_status": "ok"}]), NOW)["state"], "stale")
        self.assertEqual(board.freshness(snap([], []), NOW)["state"], "unknown")
        f = board.freshness(snap([], [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.01), "last_status": "ok"},
                                      {"source": "shopify", "kind": "poll", "store": "CPC", "last_ok_at": ago(0.01), "last_status": "failed", "last_error": "boom"}]), NOW)
        self.assertEqual(f["state"], "failed")
        self.assertIn("CPC", f["message"])

    def test_csv_neutralises_formulas_and_has_brand(self):
        d = self.ds([row(row_id="a", tracking_number="=HYPERLINK(1)")])
        body = board.csv_shipments(board.select_rows(d))
        self.assertIn("\"'=HYPERLINK(1)\"", body)
        self.assertTrue(body.startswith('"brand"'))

    def test_public_row_has_no_note_text_or_address(self):
        d = self.ds([row(row_id="a", tracking_number="A", note_done=True)])
        pub = board.list_rows(d)["rows"][0]
        self.assertNotIn("note_done", pub)
        self.assertEqual((pub["city"], pub["state"]), ("Austin", "TX"))
        self.assertFalse({"ship_address1", "email", "phone", "note"} & set(pub))

    @staticmethod
    def shared_number():
        """One order number used by both brands: one Ridhi parcel, two Cotton Print Club parcels."""
        return [
            row(row_id="r1", tracking_number="R1", store="RBP", order_id=1, order_name="#9100"),
            row(row_id="c1", tracking_number="C1", store="CPC", order_id=2, order_name="#9100"),
            row(row_id="c2", tracking_number="C2", store="CPC", order_id=2, order_name="#9100"),
        ]

    def test_the_two_brands_orders_with_one_number_count_their_own_parcels(self):
        # Ridhi and Cotton Print Club share order numbers: each order counts only its own brand's parcels (11 Dec 2026)
        rows = self.shared_number()
        d = self.ds(rows)
        pk = board._packages(d.rows)
        by = {r["row_id"]: board.public_row(d, r, pk)["packages"] for r in d.rows}
        self.assertEqual(by, {"r1": 1, "c1": 2, "c2": 2})
        panel = {p["tracking"]: p["packages"] for p in board.order_detail(self.ds(rows, brand="cpc"), "#9100")["packages"]}
        self.assertEqual(panel, {"C1": 2, "C2": 2})  # the order panel counts its own brand's parcels

    def test_an_order_number_both_brands_use_is_never_opened_as_one_order(self):
        d = self.ds(self.shared_number())
        for open_it in (lambda: board.order_detail(d, "#9100"), lambda: board.annotate(d, "#9100", "note", "x", "team")):
            with self.subTest(open_it=open_it), self.assertRaises(HttpError) as e:
                open_it()
            self.assertEqual(e.exception.status, 409)
            self.assertIn("Order #9100 exists in both Ridhi Block Print and Cotton Print Club", e.exception.message)
        self.assertEqual({p["brand"] for p in board.order_detail(self.ds(self.shared_number(), brand="ridhi"), "#9100")["packages"]}, {"ridhi"})

    def test_an_order_not_in_the_count_is_one_parcel(self):
        d = self.ds([row(row_id="r1", tracking_number="R1", order_id=1, order_name="#9101")])
        self.assertEqual(board.public_row(d, d.rows[0], {})["packages"], 1)


if __name__ == "__main__":
    unittest.main()


class HealthListCheckedTest(unittest.TestCase):
    """The owner's check of the health list, 9 Dec 2026 (285 Ridhi rows): four rules that listed parcels wrongly."""

    @classmethod
    def setUpClass(cls):
        open_db(":memory:")

    @staticmethod
    def with_shopify_scan(rows, scans):
        """A board whose Shopify orders carry one newest scan per order id: {order_id: (number, days ago, words)}."""
        sn = snap(rows)
        sn.stock_orders = {
            oid: "|".join(board.scan_tags([{"trackingInfo": [{"number": number}],
                                            "events": {"nodes": [{"happenedAt": ago(days), "message": words}]}}]))
            for oid, (number, days, words) in scans.items()}
        return board.build("all", now=NOW, snap=sn)

    @staticmethod
    def listed(d, key):
        return sorted(r["tracking_number"] for k, r in board.health_rows(d) if k == key)

    def test_fedex_paperwork_hold_named_only_in_shopify_is_customs(self):
        # FedEx's own word is "Shipment exception"; Shopify keeps why (72 parcels in New Delhi, 5-8 Dec 2026)
        held = row(row_id="a", tracking_number="386176477621", order_id=31, order_name="#31", carrier_name="FedEx",
                   status="exception", raw_status="EXCEPTION", last_scan_at=ago(1), last_scan_text="Shipment exception")
        moved_on = row(row_id="b", tracking_number="386176477622", order_id=32, order_name="#32", carrier_name="FedEx",
                       last_scan_at=ago(1), last_scan_text="Departed FedEx location")
        paperwork = "Improper or missing paperwork, contact Customer Service."
        d = self.with_shopify_scan([held, moved_on], {31: ("386176477621", 2, paperwork),
                                                      32: ("386176477622", 2, paperwork)})
        p = next(r for r in d.rows if r["order_number"] == "#31")
        self.assertEqual([k for k, _ in p["issues"]], ["customs_hold"])
        self.assertIn("missing paperwork", p["issues"][0][1])
        self.assertEqual(self.listed(d, "customs"), ["386176477621"])
        self.assertEqual(self.listed(d, "carrier_problem"), [])
        # the carrier moved it on since: Shopify's old paperwork word no longer holds it
        self.assertEqual(next(r for r in d.rows if r["order_number"] == "#32")["issues"], [])

    def test_archived_lists_only_the_parcel_with_the_problem(self):
        # # RBP9855: one parcel of the archived order in a hand check, the other moving normally
        rows = [row(row_id="a", tracking_number="PROB", order_id=41, order_name="#41", carrier_name="FedEx",
                    status="exception", raw_status="EXCEPTION", last_scan_at=ago(1), last_scan_text="Delivery exception"),
                row(row_id="b", tracking_number="FINE", order_id=41, order_name="#41", carrier_name="FedEx",
                    last_scan_at=ago(1), last_scan_text="On FedEx vehicle for delivery"),
                row(row_id="c", tracking_number="LATE", order_id=42, order_name="#42", last_scan_at=ago(7))]
        sn = snap(rows)
        sn.stock_orders = {41: "archived", 42: "archived"}
        d = board.build("all", now=NOW, snap=sn)
        self.assertEqual({r["tracking_number"]: r["cat"] for r in d.rows if r["order_number"] == "#41"},
                         {"PROB": "checks", "FINE": "checks"})       # the order still shows its worst parcel
        self.assertEqual(self.listed(d, "archived_problem"), ["LATE", "PROB"])   # an orange parcel counts on its own

    def test_lost_or_returned_parcel_already_sent_again_has_its_next_step(self):
        rows = [
            # # RBP9008: Amazon returned it; FedEx delivered the order later
            row(row_id="a", tracking_number="TBA1", order_id=51, order_name="#51", carrier_name="Amazon Logistics",
                shipped_at=ago(16), status="exception", raw_status="UNDELIVERABLE", last_scan_at=ago(10),
                last_scan_text="Package is returning to seller."),
            row(row_id="b", tracking_number="385854385110", order_id=51, order_name="#51", carrier_name="FedEx",
                shipped_at=ago(9), status="delivered", delivered_at=ago(5), last_scan_at=ago(5)),
            # # RBP10178: two Amazon parcels sent the same day, one delivered, one returning: a split, still open
            row(row_id="c", tracking_number="TBA2", order_id=52, order_name="#52", carrier_name="Amazon Logistics",
                shipped_at=ago(3), status="exception", raw_status="UNDELIVERABLE", last_scan_at=ago(1),
                last_scan_text="Package is undeliverable and returning to sender"),
            row(row_id="e", tracking_number="TBA3", order_id=52, order_name="#52", carrier_name="Amazon Logistics",
                shipped_at=ago(3), status="delivered", delivered_at=ago(2), last_scan_at=ago(2)),
            # nothing else sent
            row(row_id="f", tracking_number="TBA4", order_id=53, order_name="#53", carrier_name="Amazon Logistics",
                shipped_at=ago(16), status="exception", raw_status="UNDELIVERABLE", last_scan_at=ago(10),
                last_scan_text="Delivery date is currently unavailable"),
        ]
        d = board.build("all", now=NOW, snap=snap(rows))
        self.assertEqual(self.listed(d, "lost_no_step"), ["TBA2", "TBA4"])

    def test_a_label_only_shopify_scan_leaves_the_parcel_never_received(self):
        # # RBP6838: FedEx has only the label; Shopify's one "scan" says the same
        rows = [row(row_id="a", tracking_number="386025804119", order_id=61, order_name="#61", carrier_name="FedEx",
                    status="pending", raw_status="", shipped_at=ago(6), last_scan_at=None, last_scan_text=None),
                # a real scan Shopify has and the database lost: still "scans missing"
                row(row_id="b", tracking_number="386025804120", order_id=62, order_name="#62", carrier_name="FedEx",
                    status="pending", raw_status="", shipped_at=ago(6), last_scan_at=None, last_scan_text=None)]
        d = self.with_shopify_scan(rows, {61: ("386025804119", 6, "Shipment information sent to FedEx"),
                                          62: ("386025804120", 5, "Picked up")})
        label = next(r for r in d.everything if r["tracking_number"] == "386025804119")
        self.assertIsNone(label["lastScan"])
        self.assertEqual(label["cat"], "invalid")
        self.assertEqual(self.listed(d, "never_received"), ["386025804119"])
        self.assertEqual(self.listed(d, "scans_missing"), ["386025804120"])

    def test_a_tracked_parcel_sent_after_the_order_was_delivered_stays_open(self):
        # # RBP9689: USPS delivered part of the order, then the India-made part went to FedEx, which has only the label
        rows = [row(row_id="a", tracking_number="9361289720171080277723", order_id=71, order_name="#71",
                    carrier_name="USPS", shipped_at=ago(9), status="delivered", delivered_at=ago(7), last_scan_at=ago(7)),
                row(row_id="b", tracking_number="386176489956", order_id=71, order_name="#71", carrier_name="FedEx",
                    status="pending", raw_status="", shipped_at=ago(4), last_scan_at=None, last_scan_text=None),
                # sent BEFORE the delivery and never scanned: the leftover the delivered order closes, as before
                row(row_id="c", tracking_number="DLV", order_id=72, order_name="#72", carrier_name="USPS",
                    shipped_at=ago(9), status="delivered", delivered_at=ago(7), last_scan_at=ago(7)),
                row(row_id="e", tracking_number="386176489957", order_id=72, order_name="#72", carrier_name="FedEx",
                    status="pending", raw_status="", shipped_at=ago(10), last_scan_at=None, last_scan_text=None),
                # sent after the delivery with no tracking number: closes with the order (# RBP6462)
                row(row_id="f", tracking_number="DLV2", order_id=73, order_name="#73", carrier_name="USPS",
                    shipped_at=ago(9), status="delivered", delivered_at=ago(7), last_scan_at=ago(7)),
                row(row_id="g", row_kind="shipment", tracking_number=None, order_id=73, order_name="#73",
                    status="pending", shipped_at=ago(4), last_scan_at=None, last_scan_text=None)]
        d = self.with_shopify_scan(rows, {71: ("386176489956", 4, "Shipment information sent to FedEx")})
        by = {r["row_id"]: r for r in d.everything}
        self.assertEqual((by["b"]["cat"], by["b"]["partial"]), ("invalid", {"delivered": 1, "of": 2}))
        self.assertEqual(self.listed(d, "never_received"), ["386176489956"])
        self.assertEqual(self.listed(d, "partly_delivered"), ["386176489956"])
        self.assertEqual((by["e"]["cat"], by["g"]["cat"]), ("delivered", "delivered"))

    def test_a_carrier_reason_of_its_own_wins_over_older_shopify_customs_words(self):
        r = row(row_id="a", tracking_number="386108606436", order_id=81, order_name="#81", carrier_name="FedEx",
                status="exception", raw_status="EXCEPTION", last_scan_at=ago(1),
                last_scan_text="Recipient not available")
        d = self.with_shopify_scan([r], {81: ("386108606436", 3, "Clearance delay - Import, MID required")})
        p = next(x for x in d.rows if x["order_number"] == "#81")
        kinds = [k for k, _ in p["issues"]]
        self.assertIn("carrier_hold", kinds)
        self.assertNotIn("customs_hold", kinds)
        self.assertEqual(self.listed(d, "customs"), [])

    def test_sent_after_delivery_edges(self):
        t = NOW - timedelta(days=5)
        later = {"tracking_number": "L1", "shipped": t + timedelta(hours=1)}
        same_day_before = {"tracking_number": "L2", "shipped": t - timedelta(hours=1)}
        cases = [
            ("delivery time", [{"deliveredAt": t, "lastScan": t - timedelta(days=2)}], later, True),
            ("only a last scan", [{"deliveredAt": None, "lastScan": t}], later, True),
            ("no time at all: closes as before", [{"deliveredAt": None, "lastScan": None}], later, False),
            ("no dispatch time", [{"deliveredAt": t}], {"tracking_number": "L3", "shipped": None}, False),
            ("same day, before the delivery", [{"deliveredAt": t}], same_day_before, False),
            ("no tracking number", [{"deliveredAt": t}], {**later, "tracking_number": None}, False),
            ("the latest delivery counts", [{"deliveredAt": t}, {"deliveredAt": t + timedelta(hours=2)}], later, False),
        ]
        for name, done, parcel, expected in cases:
            with self.subTest(name):
                self.assertEqual(board._sent_after_delivery(parcel, done), expected)

    def test_label_only_words(self):
        self.assertTrue(board.is_label_only("Shipment information sent to FedEx"))
        self.assertTrue(board.is_label_only("Departed Shipping Partner Facility, USPS Awaiting Item"))
        self.assertFalse(board.is_label_only("Picked up"))
        self.assertFalse(board.is_label_only(None))


class BuiltBoardCacheTest(unittest.TestCase):
    """The built board is reused per brand until the data or a team mark changes (pages were ~2 s each)."""

    @classmethod
    def setUpClass(cls):
        open_db(":memory:")

    def setUp(self):
        self.snaps = [snap([row(row_id="a", tracking_number="A", order_name="#1", shipped_at=ago(10))])]
        self.builds = 0
        self._snapshot, self._build = board.snapshot, board.build
        board.snapshot = lambda force=False: self.snaps[-1]

        def counting_build(*a, **kw):
            self.builds += 1
            return self._build(*a, **kw)
        board.build = counting_build
        board.forget_built()

    def tearDown(self):
        board.snapshot, board.build = self._snapshot, self._build
        board.forget_built()

    @staticmethod
    def wait_for_background_builds():
        import threading
        for t in threading.enumerate():
            if t.name.startswith("shipping-board-build-"):
                t.join(5)

    def test_one_build_serves_every_request_until_something_changes(self):
        first = board.dataset("all")
        self.assertIs(board.dataset("all"), first)
        self.assertIs(board.dataset(None), first)                       # None is the "all" board
        self.assertEqual(self.builds, 1)
        board.dataset("ridhi")                                          # each brand has its own board
        self.assertEqual(self.builds, 2)
        self.snaps.append(snap([row(row_id="b", tracking_number="B", order_name="#2", shipped_at=ago(1))]))
        self.assertIs(board.dataset("all"), first)                      # a reloaded snapshot: the old board answers ...
        self.wait_for_background_builds()
        self.assertEqual(self.builds, 3)                                # ... while a new one is built in the background
        second = board.dataset("all")
        self.assertIsNot(second, first)
        self.assertIs(second.snap, self.snaps[-1])
        board.forget_built()                                            # a team mark or outcome: the page waits for it
        self.assertIsNot(board.dataset("all"), second)
        self.assertEqual(self.builds, 4)

    def test_an_old_build_is_not_reused_forever(self):
        first = board.dataset("all")
        key = "all"
        at, sn, ds = board._built[key]
        board._built[key] = (at - board.BUILT_SECONDS - 1, sn, ds)
        self.assertIs(board.dataset("all"), first)                      # answers at once, rebuilds in the background
        self.wait_for_background_builds()
        self.assertIsNot(board.dataset("all"), first)
        self.assertEqual(self.builds, 2)

    def test_a_build_started_before_a_team_mark_is_not_kept(self):
        def late_build(key, snap):
            board.forget_built()                                        # a team mark lands while this build runs
            return self._build(key, snap=snap)
        board.build = late_build
        self.assertIsNotNone(board.dataset("all"))                      # the request still gets an answer ...
        self.assertNotIn("all", board._built)                           # ... but the next one builds with the mark

    def test_reports_are_worked_out_once_per_board(self):
        ds = board.dataset("all")
        calls = []
        real = board.journey
        board.journey = lambda d: calls.append(1) or real(d)
        try:
            a = board.summary(ds)
            self.assertIs(board.summary(ds), a)
            self.assertEqual(len(calls), 1)
            self.assertIs(board.checks(ds), board.checks(ds))
            self.assertIsNot(board.analytics(ds, 30), board.analytics(ds, 90))   # each period has its own figures
            ds.memo.clear()                                             # what annotate() does after editing the board
            self.assertIsNot(board.summary(ds), a)
            self.assertEqual(len(calls), 2)
        finally:
            board.journey = real

    def test_parallel_requests_wait_for_one_build(self):
        import threading
        out = []
        threads = [threading.Thread(target=lambda: out.append(board.dataset("all"))) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(self.builds, 1)
        self.assertTrue(all(x is out[0] for x in out))


class ShopifyOrderLinkTest(unittest.TestCase):
    """Each order links to its page in Shopify admin, built from the store's .myshopify.com address and the order id."""

    def test_link_uses_the_store_and_order_id(self):
        from flowmerce.modules.seo.config import config
        for store, brand in (("RBP", "ridhi"), ("CPC", "cpc")):
            shop = config.brands[brand].shop_domain
            if not shop.endswith(".myshopify.com"):
                continue
            url = board.shopify_url({"store": store, "order_id": 5551234567})
            self.assertEqual(url, f"https://admin.shopify.com/store/{shop[:-len('.myshopify.com')]}/orders/5551234567")

    def test_no_link_without_a_known_store_or_order_id(self):
        self.assertEqual(board.shopify_url({"store": "RBP", "order_id": None}), "")
        self.assertEqual(board.shopify_url({"store": "RBP", "order_id": 0}), "")
        self.assertEqual(board.shopify_url({"store": "XYZ", "order_id": 123}), "")
        self.assertEqual(board.shopify_url({"store": "CPC", "order_id": "not-a-number"}), "")


class AnySourceDeliveredTest(unittest.TestCase):
    """Owner's rule (30 Nov 2026): a parcel any source calls delivered (Shopify, the carrier, Amazon's MCF data, an older
    parcel of the same order) is closed: no Critical, no check, whatever the carrier."""

    @classmethod
    def setUpClass(cls):
        open_db(":memory:")

    def test_any_wording_of_delivered_counts_but_not_the_lookalikes(self):
        for text in ("Delivered", "Delivered, Front Door/Porch", "Package delivered near the front door or porch.",
                     "Your package was delivered", "DELIVERED - Signed for by J"):
            self.assertTrue(board.says_delivered(text), text)
        for text in ("Not delivered", "Undeliverable address", "Out for delivery", "Delivery attempted",
                     "Will be delivered tomorrow", "Scheduled to be delivered on Monday", "Delivery exception",
                     "Delivered to sender", "Package delayed, delivered late", "Could not be delivered", "", None):
            self.assertFalse(board.says_delivered(text), text)

    def test_amazon_wording_on_the_scan_closes_the_parcel(self):
        d = board.build("all", now=NOW, snap=snap([row(row_id="a", carrier_name="Amazon Logistics", tracking_number="TBA9",
                                                      status="in_transit", last_scan_at=ago(20), shipped_at=ago(25),
                                                      last_scan_text="Package delivered near the front door or porch.")]))
        self.assertEqual(d.everything[0]["cat"], "delivered")
        self.assertEqual(d.active, [])

    def test_amazon_delivery_reaches_a_fulfilment_row_that_reads_a_shared_number(self):
        mcf = [{"sfo_id": "SHOP-RBP2-1", "store": "RBP", "displayable_order_id": "RBP2", "order_status": "Complete",
                "package_number": "1", "tracking_number": "TBA222", "carrier_code": "AMZL", "tracking_status": "DELIVERED",
                "tracking_status_text": "Delivered", "delivered_at": ago(2), "last_event_at": ago(2),
                "last_event_text": "Delivered", "events": []}]
        r = row(row_id="s", row_kind="shipment", order_name="# RBP2", carrier_name="Amazon Logistics", tracking_number="TBA222",
                status="pending", last_scan_at=None, shipped_at=ago(15))
        sn = board.Snapshot([r], [{"source": "shopify", "kind": "import", "last_ok_at": ago(0.05), "last_status": "ok"}], NOW,
                            mcf=mcf)
        d = board.build("all", now=NOW, snap=sn)
        self.assertEqual((d.everything[0]["cat"], d.everything[0]["source"]), ("delivered", "amazon"))

    def test_an_older_delivered_parcel_closes_its_order(self):
        """# 2761: one fulfilment was delivered in August (too old to be listed), the other is a FedEx label with no scan.
        The order arrived, so the label is not invalid tracking."""
        open_label = row(row_id="b", order_id=2761, order_name="#2761", carrier_name="FedEx", tracking_number="875146918891",
                         status="pending", raw_status="FULFILLED", last_scan_at=None, last_scan_text=None,
                         shipped_at=ago(105), placed_at=ago(106))
        old = row(row_id="a", order_id=2761, order_name="#2761", carrier_name="FedEx", tracking_number="875100000001",
                  status="delivered", delivered_at=ago(101), shipped_at=ago(105), placed_at=ago(106))
        without = board.build("all", now=NOW, snap=snap([open_label]))
        self.assertEqual(without.active[0]["cat"], "invalid")
        sn = snap([open_label])
        sn.old_delivered = [old]
        d = board.build("all", now=NOW, snap=sn)
        self.assertEqual(d.active, [])
        label = d.everything[0]
        self.assertEqual((label["cat"], label["deliveredBy"]["by"]), ("delivered", "order"))
        self.assertIn("875100000001", label["deliveredBy"]["detail"])
        self.assertEqual(len(d.rows), 1)            # the older parcel is evidence only: never listed or counted

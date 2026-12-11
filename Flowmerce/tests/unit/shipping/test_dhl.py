"""DHL's own tracking (shipping/dhl.py): reading DHL's answers, the API client, the daily allowance and the board
overlay. No network: DHL answers through an httpx.MockTransport. The tracking numbers are made up."""

import unittest
from datetime import UTC, datetime, timedelta

import httpx

from flowmerce.modules.shipping import dhl, fedex
from flowmerce.modules.shipping.config import DhlConfig

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
CFG = DhlConfig(api_key="test-key", timeout=5, check_minutes=120, daily_calls=200, pause=0)


def ago(days: float) -> str:
    return (NOW - timedelta(days=days)).isoformat().replace("+00:00", "Z")


def ev(at: str, code: str, text: str, city: str = "NEW DELHI - INDIA", country: str = "IN") -> dict:
    return {"timestamp": at, "statusCode": code, "status": text.upper(), "description": text,
            "location": {"address": {"addressLocality": city, "countryCode": country, "postalCode": "110037"}}}


def shipment(number: str, code: str, text: str, events: list, **extra) -> dict:
    return {"shipments": [{"id": number, "service": "express",
                           "status": {"timestamp": events[0]["timestamp"] if events else ago(1), "statusCode": code,
                                      "status": text.upper(), "description": text},
                           "events": events, **extra}]}


class ParseTest(unittest.TestCase):
    def test_in_transit(self):
        body = shipment("1234567890", "transit", "Arrived at DHL Sort Facility LEIPZIG - GERMANY", [
            ev(ago(1), "transit", "Arrived at DHL Sort Facility LEIPZIG - GERMANY", "LEIPZIG - GERMANY", "DE"),
            ev(ago(3), "transit", "Shipment picked up"),
            ev(ago(4), "pre-transit", "Shipment information received"),
        ], estimatedTimeOfDelivery="2026-12-08T23:59:00Z")
        row = dhl.parse("1234567890", body, NOW)
        self.assertEqual(row["status"], "in_transit")
        self.assertEqual(row["last_event_city"], "Leipzig")
        self.assertEqual(row["last_event_country"], "DE")
        self.assertEqual(row["received_place"], "New Delhi, IN")
        self.assertEqual(row["received_at"], ago(3))
        self.assertEqual(row["label_at"], ago(4))
        self.assertEqual(row["eta"], "2026-12-08")
        self.assertEqual(fedex.ack(row), "received")
        self.assertNotIn("110037", str(row))           # never a postcode

    def test_delivered_uses_proof_time_but_keeps_no_signature(self):
        body = shipment("1234567891", "delivered", "Delivered", [ev(ago(0.5), "delivered", "Delivered")],
                        details={"proofOfDelivery": {"timestamp": ago(0.6), "signed": {"name": "A PERSON"}}})
        row = dhl.parse("1234567891", body, NOW)
        self.assertEqual(row["status"], "delivered")
        self.assertEqual(row["delivered_at"], ago(0.6))
        self.assertIsNone(row["eta"])
        self.assertNotIn("A PERSON", str(row))

    def test_label_only(self):
        body = shipment("1234567892", "pre-transit", "Shipment information received",
                        [ev(ago(5), "pre-transit", "Shipment information received")])
        row = dhl.parse("1234567892", body, NOW)
        self.assertEqual(row["status"], "info_received")
        self.assertEqual(fedex.ack(row), "label_only")

    def test_failure_and_out_for_delivery(self):
        fail = dhl.parse("1", shipment("1", "failure", "Further consignee information needed",
                                       [ev(ago(1), "failure", "Further consignee information needed")]), NOW)
        self.assertEqual(fail["status"], "exception")
        self.assertIn("consignee", fail["exception_text"])
        out = dhl.parse("2", shipment("2", "transit", "With delivery courier",
                                      [ev(ago(0.2), "transit", "With delivery courier")]), NOW)
        self.assertEqual(out["status"], "out_for_delivery")

    def test_not_found(self):
        row = dhl.parse("999", None, NOW)
        self.assertFalse(row["found"])
        self.assertEqual(fedex.ack(row), "not_found")


class ClientTest(unittest.TestCase):
    def client(self, handler):
        return dhl.DhlClient(CFG, transport=httpx.MockTransport(handler))

    def test_sends_key_and_number(self):
        seen = {}

        def handler(req: httpx.Request) -> httpx.Response:
            seen["key"], seen["n"] = req.headers.get("DHL-API-Key"), req.url.params.get("trackingNumber")
            return httpx.Response(200, json=shipment("123", "transit", "x", [ev(ago(1), "transit", "x")]))
        self.assertTrue(self.client(handler).track("123")["shipments"])
        self.assertEqual(seen, {"key": "test-key", "n": "123"})

    def test_404_is_unknown_and_401_stops(self):
        self.assertIsNone(self.client(lambda r: httpx.Response(404, json={"title": "No result found"})).track("1"))
        with self.assertRaises(dhl.DhlError) as e:
            self.client(lambda r: httpx.Response(401, json={"detail": "Access to the resource is not allowed."})).track("1")
        self.assertEqual(e.exception.state, "auth_failed")
        self.assertNotIn("test-key", e.exception.message)
        with self.assertRaises(dhl.DhlError) as e:
            self.client(lambda r: httpx.Response(429)).track("1")
        self.assertEqual(e.exception.state, "rate_limited")


class AllowanceTest(unittest.TestCase):
    def test_pick_never_asked_first_then_oldest(self):
        known = {"B": {"checked_at": "2026-12-04T10:00:00Z"}, "C": {"checked_at": "2026-12-03T10:00:00Z"}}
        self.assertEqual(dhl.pick(["B", "C", "A"], known, 2), ["A", "C"])
        self.assertEqual(dhl.pick(["A"], known, 0), [])


class OverlayTest(unittest.TestCase):
    def row(self, carrier="DHL Express", status="pending"):
        return {"row_kind": "tracking", "carrier_name": carrier, "tracking_number": "1234 567 890", "status": status,
                "last_scan_at": None, "last_scan_text": None}

    def test_dhl_word_on_dhl_parcel_only(self):
        ans = dhl.parse("1234567890", shipment("1234567890", "transit", "Processed", [
            ev(ago(1), "transit", "Processed at NEW DELHI - INDIA")]), NOW)
        known = {"1234567890": ans}
        dhl_row, fedex_row = dhl.overlay([self.row(), self.row("FedEx")], known)
        self.assertEqual(dhl_row["status"], "in_transit")
        self.assertEqual(dhl_row["source"], "dhl")
        self.assertEqual(dhl_row["last_scan_place"], "New Delhi, IN")
        self.assertEqual(dhl_row["dhl"]["ack"], "received")
        self.assertNotIn("dhl", fedex_row)

    def test_delivery_is_never_undone(self):
        ans = dhl.parse("1234567890", shipment("1234567890", "transit", "x", [ev(ago(1), "transit", "x")]), NOW)
        (r,) = dhl.overlay([self.row(status="delivered")], {"1234567890": ans})
        self.assertEqual(r["status"], "delivered")


if __name__ == "__main__":
    unittest.main()

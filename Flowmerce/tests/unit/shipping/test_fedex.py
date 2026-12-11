"""FedEx's own tracking (shipping/fedex.py): reading FedEx's answers, the API client, the board
overlay and the FedEx rules on the Shipping board. No network: FedEx answers through an
httpx.MockTransport, Supabase is a mock. The tracking numbers are made up."""

import json
import os
import unittest
from datetime import UTC, datetime, timedelta
from unittest import mock

import httpx

from flowmerce.modules.seo.db import open_db
from flowmerce.modules.shipping import board, fedex
from flowmerce.modules.shipping.config import FedExConfig

NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
CFG = FedExConfig(
    api_key="test-key",
    secret="test-secret",
    base_url="https://apis.fedex.com",
    timeout=5,
    check_minutes=60,
)


def ago(days: float) -> str:
    return (NOW - timedelta(days=days)).isoformat()


def scan(
    at: str,
    code: str,
    text: str,
    city: str = "JAIPUR",
    state: str = "RJ",
    country: str = "IN",
    derived: str | None = None,
) -> dict:
    return {
        "date": at,
        "eventType": code,
        "eventDescription": text,
        "derivedStatusCode": derived or code,
        "exceptionDescription": "",
        "scanLocation": {
            "city": city,
            "stateOrProvinceCode": state,
            "countryCode": country,
            "streetLines": ["1 Secret Street"],
        },
    }


def answer(
    number: str,
    code: str,
    derived: str,
    label: str,
    events: list,
    times: list | None = None,
    **extra,
) -> dict:
    """One completeTrackResults entry, as the FedEx Track API v1 returns it."""
    result = {
        "trackingNumberInfo": {"trackingNumber": number, "carrierCode": "FDXE"},
        "latestStatusDetail": {
            "code": code,
            "derivedCode": derived,
            "statusByLocale": label,
            "description": label,
            "scanLocation": {"city": "AUSTIN"},
        },
        "dateAndTimes": times or [],
        "scanEvents": events,
        "serviceDetail": {"description": "FedEx International Priority"},
        "deliveryDetails": {
            "receivedByName": "J.SMITH",
            "actualDeliveryAddress": {"streetLines": ["9 Elm"]},
        },
        **extra,
    }
    return {"trackingNumber": number, "trackResults": [result]}


LABEL_ONLY = answer(
    "700000000001",
    "OC",
    "IN",
    "Label created",
    [scan("2026-11-20T09:00:00+05:30", "OC", "Shipment information sent to FedEx", derived="IN")],
)
IN_TRANSIT = answer(
    "700000000002",
    "IT",
    "IT",
    "In transit",
    [
        scan("2026-11-20T09:00:00+05:30", "OC", "Shipment information sent to FedEx", derived="IN"),
        scan("2026-11-21T18:30:00+05:30", "PU", "Picked up"),
        scan(
            "2026-11-23T07:10:00-06:00",
            "AR",
            "Arrived at FedEx location",
            "MEMPHIS",
            "TN",
            "US",
            derived="IT",
        ),
    ],
    times=[
        {"type": "ACTUAL_PICKUP", "dateTime": "2026-11-21T18:30:00+05:30"},
        {"type": "ESTIMATED_DELIVERY", "dateTime": "2026-11-29T00:00:00-06:00"},
    ],
)
DELIVERED = answer(
    "700000000003",
    "DL",
    "DL",
    "Delivered",
    [
        scan("2026-11-18T18:30:00+05:30", "PU", "Picked up"),
        scan("2026-11-25T14:02:00-06:00", "DL", "Delivered", "AUSTIN", "TX", "US"),
    ],
    times=[{"type": "ACTUAL_DELIVERY", "dateTime": "2026-11-25T14:02:00-06:00"}],
)
NOT_FOUND = {
    "trackingNumber": "700000000004",
    "trackResults": [
        {
            "trackingNumberInfo": {"trackingNumber": "700000000004"},
            "error": {
                "code": "TRACKING.TRACKINGNUMBER.NOTFOUND",
                "message": "Tracking number cannot be found.",
            },
        }
    ],
}
EXCEPTION = answer(
    "700000000005",
    "DE",
    "DE",
    "Delivery exception",
    [
        scan("2026-11-18T18:30:00+05:30", "PU", "Picked up"),
        scan(
            "2026-11-24T10:00:00-06:00",
            "DE",
            "Customer not available or business closed",
            "AUSTIN",
            "TX",
            "US",
        ),
    ],
)


class ParseTest(unittest.TestCase):
    def test_label_only_is_not_received_by_fedex(self):
        r = fedex.parse(LABEL_ONLY, NOW)
        self.assertEqual(
            (r["found"], r["status"], r["code"], r["received_at"], r["last_event_at"]),
            (True, "info_received", "OC", None, None),
        )
        self.assertEqual(r["label_at"], "2026-11-20T03:30:00Z")
        self.assertEqual(fedex.ack(r), "label_only")

    def test_label_only_has_no_received_place_even_with_an_origin_site(self):
        # live FedEx, 2026-11-30: a label-only number still carries FedEx's origin site
        a = dict(LABEL_ONLY)
        a["trackResults"] = [
            dict(
                LABEL_ONLY["trackResults"][0],
                originLocation={
                    "locationContactAndAddress": {
                        "address": {
                            "city": "JAIPUR",
                            "stateOrProvinceCode": "RJ",
                            "countryCode": "IN",
                        }
                    }
                },
            )
        ]
        r = fedex.parse(a, NOW)
        self.assertEqual((r["received_at"], r["received_place"]), (None, None))

    def test_live_shape_detailed_code_reason_and_commitment_date(self):
        # the shape FedEx's production server returned on 2026-11-30: the detailed code says
        # delivery exception while the summary code only says "Delivery updated"; no estimate
        # window, but a COMMITMENT time and a standard transit window
        a = answer(
            "700000000008",
            "DE",
            "DU",
            "Delivery updated",
            [
                scan("2026-11-17T18:02:00+05:30", "PU", "Picked up"),
                scan(
                    "2026-11-27T06:47:00-06:00",
                    "DE",
                    "Delivery exception",
                    "FORT WORTH",
                    "TX",
                    "US",
                ),
            ],
            times=[
                {"type": "COMMITMENT", "dateTime": "2026-11-30T17:00:00-06:00"},
                {"type": "ACTUAL_PICKUP", "dateTime": "2026-11-17T18:02:00+05:30"},
            ],
            estimatedDeliveryTimeWindow={"window": {}},
            standardTransitTimeWindow={"window": {"ends": "2026-11-30T17:00:00-06:00"}},
        )
        a["trackResults"][0]["latestStatusDetail"]["description"] = "Delivery exception"
        a["trackResults"][0]["latestStatusDetail"]["ancillaryDetails"] = [
            {"reason": "42", "reasonDescription": "Business closed - No delivery attempt"}
        ]
        r = fedex.parse(a, NOW)
        self.assertEqual((r["status"], r["code"]), ("exception", "DE"))
        self.assertEqual(r["exception_text"], "Business closed - No delivery attempt")
        self.assertEqual(r["eta"], "2026-11-30")
        self.assertEqual(fedex.ack(r), "received")

    def test_picked_up_is_the_acknowledgement(self):
        r = fedex.parse(IN_TRANSIT, NOW)
        self.assertEqual((r["status"], fedex.ack(r)), ("in_transit", "received"))
        self.assertEqual(
            (r["received_at"], r["received_place"]), ("2026-11-21T13:00:00Z", "Jaipur, RJ, IN")
        )
        self.assertEqual(
            (r["last_event_at"], r["last_event_city"], r["last_event_text"]),
            ("2026-11-23T13:10:00Z", "Memphis", "Arrived at FedEx location"),
        )
        self.assertEqual(r["eta"], "2026-11-29")
        self.assertEqual([e["code"] for e in r["events"]], ["AR", "PU", "OC"])  # newest first

    def test_delivered_with_fedex_time_and_no_personal_data(self):
        r = fedex.parse(DELIVERED, NOW)
        self.assertEqual(
            (r["status"], r["delivered_at"], r["eta"]), ("delivered", "2026-11-25T20:02:00Z", None)
        )
        self.assertEqual(set(r), set(fedex.COLUMNS))  # every column, nothing more
        text = json.dumps(r)
        for secret in ("J.SMITH", "Secret Street", "9 Elm"):  # no signer, no street
            self.assertNotIn(secret, text)

    def test_unknown_number_and_passing_errors(self):
        r = fedex.parse(NOT_FOUND, NOW)
        self.assertEqual((r["found"], r["code"], fedex.ack(r)), (False, "NOTFOUND", "not_found"))
        busy = {
            "trackingNumber": "700000000009",
            "trackResults": [
                {"error": {"code": "SYSTEM.UNAVAILABLE.EXCEPTION", "message": "Try later"}}
            ],
        }
        self.assertIsNone(fedex.parse(busy, NOW))  # keep the saved answer instead

    def test_exception_reason_and_pill_word(self):
        r = fedex.parse(EXCEPTION, NOW)
        self.assertEqual((r["status"], r["exception_text"]), ("exception", "Delivery exception"))
        row = {
            "row_kind": "tracking",
            "carrier_name": "FedEx",
            "tracking_number": "700000000005",
            "status": "in_transit",
            "raw_status": "IN_TRANSIT",
        }
        out = fedex.overlay([row], {"700000000005": r})[0]
        self.assertEqual((out["status"], out["raw_status"]), ("exception", "DELIVERY_EXCEPTION"))

    def test_several_shipments_on_one_number_takes_the_newest(self):
        old = answer(
            "700000000006",
            "DL",
            "DL",
            "Delivered",
            [scan("2023-01-05T10:00:00Z", "DL", "Delivered")],
            times=[{"type": "ACTUAL_DELIVERY", "dateTime": "2023-01-05T10:00:00Z"}],
        )
        new = answer(
            "700000000006",
            "PU",
            "PU",
            "Picked up",
            [scan("2026-11-25T10:00:00Z", "PU", "Picked up")],
        )
        both = {
            "trackingNumber": "700000000006",
            "trackResults": old["trackResults"] + new["trackResults"],
        }
        self.assertEqual(fedex.parse(both, NOW)["status"], "in_transit")

    def test_helpers(self):
        self.assertTrue(
            fedex.is_fedex("FedEx")
            and fedex.is_fedex("FEDEX")
            and fedex.is_fedex("Fed Ex International")
        )
        self.assertFalse(fedex.is_fedex("DHL Express") or fedex.is_fedex(None))
        self.assertEqual(fedex.norm(" 7000 0000-0001 "), "700000000001")

    def test_only_the_delivery_scan_takes_the_place_from_fedex_origin(self):
        # the shape FedEx's test server really returned on 2026-11-27: one scan (the delivery),
        # pickup and tender times in dateAndTimes, FedEx's origin site in originLocation
        a = answer(
            "700000000007",
            "DL",
            "DL",
            "Delivered",
            [scan("2023-07-05T11:03:00-06:00", "DL", "Delivered", "PINOTEPA", "OA", "MX")],
            times=[
                {"type": "ACTUAL_DELIVERY", "dateTime": "2023-07-05T11:03:00-06:00"},
                {"type": "ACTUAL_PICKUP", "dateTime": "2023-06-28T17:10:00-06:00"},
                {"type": "SHIP", "dateTime": "2023-06-28T00:00:00-06:00"},
            ],
            originLocation={
                "locationContactAndAddress": {
                    "address": {
                        "city": "CUAUTITLAN IZCALLI",
                        "stateOrProvinceCode": "EM",
                        "countryCode": "MX",
                    }
                }
            },
        )
        r = fedex.parse(a, NOW)
        self.assertEqual(
            (r["received_at"], r["delivered_at"]), ("2023-06-28T23:10:00Z", "2023-07-05T17:03:00Z")
        )
        self.assertEqual(r["received_place"], "Cuautitlan Izcalli, EM, MX")  # not the delivery city


class ClientTest(unittest.TestCase):
    def client(self, handler) -> fedex.FedExClient:
        return fedex.FedExClient(CFG, transport=httpx.MockTransport(handler))

    def test_signs_in_once_and_asks_30_numbers_per_request(self):
        calls: list[tuple[str, object]] = []

        def handler(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/oauth/token":
                calls.append(("token", dict(x.split("=") for x in req.content.decode().split("&"))))
                return httpx.Response(200, json={"access_token": "tok", "expires_in": 3599})
            body = json.loads(req.content)
            calls.append(("track", len(body["trackingInfo"])))
            self.assertEqual(req.headers["Authorization"], "Bearer tok")
            self.assertTrue(body["includeDetailedScans"])
            return httpx.Response(
                200,
                json={
                    "output": {
                        "completeTrackResults": [
                            {
                                "trackingNumber": i["trackingNumberInfo"]["trackingNumber"],
                                "trackResults": [],
                            }
                            for i in body["trackingInfo"]
                        ]
                    }
                },
            )

        c = self.client(handler)
        out = c.track([f"7{n:011d}" for n in range(31)] + ["700000000000"])  # 31 numbers, one twice
        self.assertEqual(len(out), 31)
        self.assertEqual([k for k, _ in calls], ["token", "track", "track"])
        self.assertEqual([v for k, v in calls if k == "track"], [30, 1])
        self.assertEqual(calls[0][1]["grant_type"], "client_credentials")

    def test_expired_token_signs_in_again_once(self):
        tokens = iter(["old", "new"])
        seen: list[str] = []

        def handler(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/oauth/token":
                return httpx.Response(200, json={"access_token": next(tokens), "expires_in": 3599})
            seen.append(req.headers["Authorization"])
            if req.headers["Authorization"] == "Bearer old":
                return httpx.Response(401, json={"errors": [{"code": "NOT.AUTHORIZED.ERROR"}]})
            return httpx.Response(200, json={"output": {"completeTrackResults": []}})

        self.client(handler).track(["700000000001"])
        self.assertEqual(seen, ["Bearer old", "Bearer new"])

    def test_refusals_are_plain_errors_without_the_keys(self):
        def bad_keys(req: httpx.Request) -> httpx.Response:
            return httpx.Response(401, json={"errors": [{"code": "NOT.AUTHORIZED.ERROR"}]})

        def no_track_api(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/oauth/token":
                return httpx.Response(200, json={"access_token": "tok", "expires_in": 3599})
            return httpx.Response(403, json={"errors": [{"code": "FORBIDDEN.ERROR"}]})

        for handler, state in ((bad_keys, "auth_failed"), (no_track_api, "forbidden")):
            with self.assertRaises(fedex.FedExError) as e:
                self.client(handler).track(["700000000001"])
            self.assertEqual(e.exception.state, state)
            self.assertNotIn("test-secret", e.exception.message)
            self.assertNotIn("test-key", e.exception.message)

    def test_test_keys_on_the_production_server_say_so(self):
        # FedEx's real answer on 2026-11-27 when sandbox keys were used against apis.fedex.com
        def sandbox_keys(req: httpx.Request) -> httpx.Response:
            return httpx.Response(
                403,
                json={
                    "errors": [
                        {
                            "code": "FORBIDDEN.ERROR",
                            "message": "Sandbox credentials not allowed in this environment. "
                            "Please "
                            "check your permissions and try again.",
                        }
                    ]
                },
            )

        with self.assertRaises(fedex.FedExError) as e:
            self.client(sandbox_keys).track(["700000000001"])
        self.assertEqual(e.exception.state, "auth_failed")
        self.assertIn("TEST (sandbox) keys", e.exception.message)

    def test_not_configured(self):
        c = fedex.FedExClient(FedExConfig("", "", "https://apis.fedex.com", 5, 60))
        with self.assertRaises(fedex.FedExError) as e:
            c.track(["700000000001"])
        self.assertEqual(e.exception.state, "not_configured")


def row(**kw):
    base = {
        "row_kind": "tracking",
        "row_id": kw.get("tracking_number", "x"),
        "tracking_id": None,
        "store": "RBP",
        "order_id": 1,
        "order_name": "#R1",
        "placed_at": ago(12),
        "kind": "india",
        "carrier_name": "FedEx",
        "tracking_number": "T1",
        "track_url": "u",
        "status": "in_transit",
        "raw_status": "IN_TRANSIT",
        "source": "shopify",
        "shipped_at": ago(6),
        "last_scan_at": None,
        "last_scan_place": None,
        "last_scan_text": "Shopify shipment status: IN_TRANSIT",
        "delivered_at": None,
        "eta": None,
        "last_check_ok_at": ago(0.1),
        "team_mark": None,
        "team_mark_at": None,
        "open_exceptions": 0,
        "total": 50.0,
        "currency": "USD",
        "financial_status": "PAID",
        "fulfillment_status": "FULFILLED",
        "cancelled_at": None,
        "ship_city": "Austin",
        "ship_state": "TX",
        "note_done": False,
    }
    base.update(kw)
    return base


class BoardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        open_db(":memory:")

    def build(self, rows, answers):
        known = {r["tracking_number"]: r for r in (fedex.parse(a, NOW) for a in answers) if r}
        feeds = [
            {
                "source": "shopify",
                "kind": "import",
                "store": None,
                "last_ok_at": ago(0.05),
                "last_status": "ok",
            },
            {
                "source": "fedex",
                "kind": "poll",
                "store": None,
                "last_ok_at": ago(0.2),
                "last_attempt_at": ago(0.2),
                "last_status": "ok",
            },
        ]
        return board.build("all", now=NOW, snap=board.Snapshot(rows, feeds, NOW, fedex=known))

    def test_fedex_answers_drive_the_sections(self):
        d = self.build(
            [
                row(order_name="#1", tracking_number="700000000001"),  # label only, sent 6 days ago
                row(
                    order_name="#2", tracking_number="700000000002", last_scan_at=ago(9)
                ),  # FedEx scanned it on the 23rd
                row(order_name="#3", tracking_number="700000000003"),  # FedEx delivered it
                row(
                    order_name="#4", tracking_number="700000000004", status="pending"
                ),  # FedEx does not know it
                row(
                    order_name="#5",
                    tracking_number="D1",
                    carrier_name="DHL Express",
                    last_scan_at=ago(1),
                ),
            ],
            [LABEL_ONLY, IN_TRANSIT, DELIVERED, NOT_FOUND],
        )
        by = {r["order_number"]: r for r in d.everything}
        self.assertEqual(
            {k: r["cat"] for k, r in by.items()},
            {
                "#1": "invalid",
                "#2": "on_track",
                "#3": "delivered",
                "#4": "invalid",
                "#5": "on_track",
            },
        )
        self.assertEqual([t for t, _ in by["#1"]["issues"]], ["fedex_not_received"])
        self.assertIn("has only the label for 700000000001", by["#1"]["issues"][0][1])
        self.assertEqual([t for t, _ in by["#4"]["issues"]], ["fedex_not_found"])
        self.assertEqual(by["#2"]["source"], "fedex")
        self.assertEqual(by["#2"]["days"], 3)  # the clock runs from FedEx's scan (23 Nov 13:10 UTC)
        self.assertEqual(by["#3"]["deliveredAt"], datetime(2026, 11, 25, 20, 2, tzinfo=UTC))
        self.assertNotIn("fedex", by["#5"])  # not a FedEx parcel
        # who FedEx should be asked about next time: open FedEx parcels only
        self.assertEqual(board.fedex_numbers(d), ["700000000001", "700000000002", "700000000004"])
        st = board.fedex_state(d)
        self.assertEqual(
            (st["open"], st["checked"], st["received"], st["labelOnly"], st["notFound"]),
            (3, 3, 1, 1, 1),
        )
        checks = board.checks(d)["exceptions"]
        self.assertEqual(
            (checks["counts"]["fedex_not_received"], checks["counts"]["fedex_not_found"]), (1, 1)
        )

    def test_grace_days_scans_and_deliveries_are_respected(self):
        d = self.build(
            [
                row(
                    order_name="#1", tracking_number="700000000001", shipped_at=ago(1)
                ),  # label only, just sent
                row(
                    order_name="#2", tracking_number="700000000004", last_scan_at=ago(2)
                ),  # unknown, but scanned
                row(
                    order_name="#3",
                    tracking_number="700000000002",
                    status="delivered",
                    delivered_at=ago(1),
                ),
            ],
            [LABEL_ONLY, NOT_FOUND, IN_TRANSIT],
        )
        by = {r["order_number"]: r for r in d.everything}
        self.assertEqual(by["#1"]["cat"], "on_track")  # FedEx gets NO_SCAN_GRACE_DAYS to scan it
        self.assertEqual(by["#2"]["cat"], "on_track")  # FedEx clears old history: scans still count
        self.assertEqual(by["#3"]["cat"], "delivered")  # FedEx's answer never undoes a delivery
        self.assertEqual(by["#3"]["source"], "shopify")

    def test_drawer_row_carries_fedex_acknowledgement(self):
        d = self.build(
            [row(order_name="#2", tracking_number="700000000002", last_scan_at=ago(9))],
            [IN_TRANSIT],
        )
        p = board.public_row(d, d.everything[0], {})
        self.assertEqual(
            (p["fedex"]["ack"], p["fedex"]["receivedAt"], p["fedex"]["receivedPlace"]),
            ("received", "2026-11-21T13:00:00Z", "Jaipur, RJ, IN"),
        )
        self.assertEqual(p["fedex"]["place"], "Memphis, TN, US")

    def test_without_fedex_data_the_board_is_unchanged(self):
        rows = [row(order_name="#1", tracking_number="700000000001", status="pending")]
        d = board.build("all", now=NOW, snap=board.Snapshot(rows, [], NOW))
        self.assertEqual(d.everything[0]["cat"], "invalid")
        self.assertEqual([t for t, _ in d.everything[0]["issues"]], ["invalid_tracking"])
        self.assertFalse(board.fedex_state(d)["loaded"])


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.db = mock.Mock()
        self.db.insert_returning.return_value = {"id": 11}
        api = mock.Mock()
        api.track.return_value = [LABEL_ONLY, IN_TRANSIT, NOT_FOUND]
        ds = mock.Mock()
        self.patches = [
            mock.patch.object(fedex, "client", return_value=self.db),
            mock.patch.object(fedex, "api", return_value=api),
            mock.patch.object(fedex, "fedex_config", return_value=CFG),
            mock.patch.object(board, "dataset", return_value=ds),
            mock.patch.object(
                board,
                "fedex_numbers",
                return_value=["700000000001", "700000000002", "700000000004"],
            ),
            mock.patch.object(fedex, "RETRY_PAUSE_SECONDS", 0),
        ]
        for p in self.patches:
            p.start()
        self.api = api

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_saves_answers_and_logs_the_run(self):
        res = fedex.check("job:x")
        self.assertEqual(
            (
                res["state"],
                res["asked"],
                res["saved"],
                res["received"],
                res["labelOnly"],
                res["notFound"],
            ),
            ("ok", 3, 3, 1, 1, 1),
        )
        table, rows, key = self.db.upsert.call_args[0]
        self.assertEqual((table, key, len(rows)), ("fedex_tracking", "tracking_number", 3))
        run = self.db.insert_returning.call_args[0][1]
        self.assertEqual((run["source"], run["kind"]), ("fedex", "poll"))
        self.assertEqual(self.db.update.call_args[0][2]["status"], "ok")
        self.assertEqual(self.api.track.call_count, 1)  # every number answered: no retry

    def test_the_hourly_job_skips_when_the_other_app_has_just_checked(self):
        # 30 Nov 09:20: the hosted and the local app both checked, 35 seconds apart
        just_now = datetime.now(UTC) - timedelta(seconds=35)
        with mock.patch.object(fedex, "_last_attempt", return_value=just_now):
            res = fedex.check("job:x", skip_if_checked_within=1800)
        self.assertEqual(res["state"], "skipped")
        self.api.track.assert_not_called()
        self.db.insert_returning.assert_not_called()  # no run logged, nothing asked

    def test_the_hourly_job_runs_when_the_last_check_is_old(self):
        an_hour_ago = datetime.now(UTC) - timedelta(minutes=61)
        with mock.patch.object(fedex, "_last_attempt", return_value=an_hour_ago):
            res = fedex.check("job:x", skip_if_checked_within=1800)
        self.assertEqual((res["state"], res["saved"]), ("ok", 3))

    def test_check_fedex_now_always_runs(self):
        just_now = datetime.now(UTC) - timedelta(seconds=5)
        with mock.patch.object(fedex, "_last_attempt", return_value=just_now) as last:
            res = fedex.check("someone@example.com")
        self.assertEqual(res["state"], "ok")
        last.assert_not_called()

    def test_a_one_off_fedex_error_is_asked_again_once(self):
        # FedEx's live answer on 2026-11-30: one number in a batch failed with its own error
        busy = {
            "trackingNumber": "700000000002",
            "trackResults": [
                {
                    "trackingNumberInfo": {"trackingNumber": "700000000002"},
                    "error": {
                        "code": "INTERNAL.SERVER.ERROR",
                        "message": "We encountered an unexpected error.",
                    },
                }
            ],
        }
        self.api.track.side_effect = [[LABEL_ONLY, busy, NOT_FOUND], [IN_TRANSIT]]
        res = fedex.check("job:x")
        self.assertEqual((res["state"], res["saved"], res["received"]), ("ok", 3, 1))
        self.assertEqual(self.api.track.call_args_list[1][0][0], ["700000000002"])  # only it
        self.assertEqual(self.db.update.call_args[0][2]["rows_failed"], 0)

    def test_a_failed_retry_keeps_the_first_answers(self):
        busy = {
            "trackingNumber": "700000000002",
            "trackResults": [{"error": {"code": "INTERNAL.SERVER.ERROR", "message": "Later."}}],
        }
        self.api.track.side_effect = [
            [LABEL_ONLY, busy, NOT_FOUND],
            fedex.FedExError("rate_limited", "Too many requests."),
        ]
        res = fedex.check("job:x")
        self.assertEqual((res["state"], res["saved"]), ("ok", 2))
        self.assertEqual(self.db.update.call_args[0][2]["rows_failed"], 1)

    def test_fedex_refusal_is_a_failed_run_not_a_crash(self):
        self.api.track.side_effect = fedex.FedExError("forbidden", "Turn on the Track API.")
        res = fedex.check("job:x")
        self.assertEqual((res["state"], res["error"]), ("failed", "Turn on the Track API."))
        self.db.upsert.assert_not_called()
        self.assertEqual(self.db.update.call_args[0][2]["status"], "failed")

    def test_missing_table_says_which_file_to_run(self):
        from flowmerce.modules.shipping.supabase import SupabaseError

        self.db.upsert.side_effect = SupabaseError("schema_missing", "missing")
        res = fedex.check("job:x")
        self.assertIn("118_fedex_tracking.sql", res["error"])

    def test_crash_never_leaves_the_run_running(self):
        self.db.upsert.side_effect = RuntimeError("boom")
        with self.assertRaises(RuntimeError):
            fedex.check("job:x")
        self.assertEqual(self.db.update.call_args[0][2]["status"], "failed")


class NewDatabaseOffTest(unittest.TestCase):
    """Owner's decision (30 Nov 2026): on the new database the database team fills carrier
    tracking, so Flowmerce asks FedEx nothing: the hourly check does not start, "Check FedEx now"
    answers "off", and the page says so."""

    def test_no_check_no_thread_and_the_page_says_who_fills_it(self):
        c = mock.Mock()
        c.cfg.schema = "flowmerce"
        keys = FedExConfig(api_key="k", secret="s", base_url="https://apis.fedex.com", timeout=5,
                           check_minutes=60)
        with (mock.patch.object(fedex, "client", return_value=c),
              mock.patch.object(fedex, "fedex_config", return_value=keys),
              mock.patch.dict(os.environ, {"NEW_DB_FLOWMERCE_FILLS": "ads,dhl"}),
              mock.patch.object(fedex, "shipping_config",
                                return_value=mock.Mock(configured=True))):
            res = fedex.check("person@example.com")
            started = fedex.start()
            st = fedex.state([], None)
        self.assertEqual(res["state"], "off")
        self.assertIn("database team", res["error"])
        self.assertFalse(started)
        self.assertEqual((st["byDatabaseTeam"], st["everyMinutes"], st["nextAt"], st["problem"]),
                         (True, 0, None, None))
        for write in (c.insert_returning, c.upsert, c.update, c.insert):
            write.assert_not_called()

    def test_listed_in_flowmerce_fills_it_checks_and_saves_on_the_new_database(self):
        """Owner, 5 Dec 2026: nothing filled flowmerce.fedex_tracking, so with "fedex" in NEW_DB_FLOWMERCE_FILLS
        Flowmerce asks FedEx and saves there itself (as DHL)."""
        c = mock.Mock()
        c.cfg.schema = "flowmerce"
        c.select.return_value = mock.Mock(rows=[])          # no check running
        c.insert_returning.return_value = {"id": "run-uuid"}
        keys = FedExConfig(api_key="k", secret="s", base_url="https://apis.fedex.com", timeout=5,
                           check_minutes=60)
        answer = {"tracking_number": "385182190560", "found": True, "status": "delivered", "code": "DL",
                  "received_at": "2026-11-05T00:00:00Z", "delivered_at": "2026-11-24T22:17:00Z"}
        with (mock.patch.object(fedex, "client", return_value=c),
              mock.patch.object(fedex, "fedex_config", return_value=keys),
              mock.patch.dict(os.environ, {"NEW_DB_FLOWMERCE_FILLS": "ads, dhl, FedEx"}),
              mock.patch.object(board, "dataset", return_value=None),
              mock.patch.object(board, "fedex_numbers", return_value=["385182190560"]),
              mock.patch.object(fedex, "_answers", return_value={"385182190560": answer})):
            res = fedex.check("person@example.com")
            st = fedex.state([], None)
        self.assertEqual((res["state"], res["asked"], res["saved"]), ("ok", 1, 1))
        c.upsert.assert_called_once_with("fedex_tracking", [answer], "tracking_number")
        self.assertFalse(st["byDatabaseTeam"])


if __name__ == "__main__":
    unittest.main()

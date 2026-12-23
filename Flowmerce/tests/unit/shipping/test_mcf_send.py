"""Shipping > Send to Amazon (MCF): the rules ported from Mcf.gs / McfTrack.gs and the R1 Shopify-orders screen, with
made-up rows and a fake Amazon and Shopify. No network, no real keys; the time is passed in."""

from __future__ import annotations

import unittest
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from unittest import mock

from flowmerce.modules.seo.integrations import shopify
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping import mcf_send as m
from flowmerce.modules.shipping.supabase import Page, SupabaseClient
from flowmerce.modules.sync.amazon_sp import AmazonError

NOW = datetime(2026, 12, 18, 15, 0, tzinfo=UTC)


def line(**kw: Any) -> m.Line:
    base: dict[str, Any] = {
        "line_id": "L1",
        "sku": "CC-1",
        "title": "Cushion",
        "variant": "",
        "need": 2,
    }
    return m.Line(**{**base, **kw})


class IdTest(unittest.TestCase):
    def test_id_keeps_letters_and_digits_in_capitals(self) -> None:
        self.assertEqual(m.mcf_id("#5798"), "SHOP-5798")
        self.assertEqual(m.mcf_id("#rbp-12"), "SHOP-RBP12")
        self.assertEqual(m.mcf_id("#5798", 2), "SHOP-5798-2")

    def test_an_order_without_a_number_is_refused(self) -> None:
        with self.assertRaises(HttpError):
            m.mcf_id("#--")

    def test_next_id_skips_ids_already_used(self) -> None:
        self.assertEqual(m.next_mcf_id("#5798", []), "SHOP-5798")
        self.assertEqual(m.next_mcf_id("#5798", ["shop-5798"]), "SHOP-5798-2")
        self.assertEqual(m.next_mcf_id("#5798", ["SHOP-5798", "SHOP-5798-2"]), "SHOP-5798-3")

    def test_an_mcf_row_matches_by_id_or_by_number_in_the_same_store(self) -> None:
        self.assertTrue(m.matches_order({"sfo_id": "SHOP-5798-2"}, "RBP", "#5798", 5798))
        self.assertTrue(m.matches_order({"sfo_id": "SHOP5798"}, "RBP", "#5798", 5798))
        self.assertFalse(m.matches_order({"sfo_id": "SHOP-57981"}, "RBP", "#5798", 5798))
        self.assertTrue(
            m.matches_order(
                {"sfo_id": "X1", "displayable_order_id": "5798", "store": "RBP"},
                "RBP",
                "#5798",
                5798,
            )
        )
        # Ridhi and CPC both have a #5798: the other store's MCF order is not this one
        self.assertFalse(
            m.matches_order(
                {"sfo_id": "X1", "displayable_order_id": "5798", "store": "CPC"},
                "RBP",
                "#5798",
                5798,
            )
        )
        # a grouped MCF order (group_packages) matches the same way
        self.assertTrue(m.matches_order({"sfoId": "SHOP-5798"}, "RBP", "#5798", 5798))
        self.assertTrue(
            m.matches_order({"sfoId": "X1", "shown": "5798", "store": "RBP"}, "RBP", "#5798", 5798)
        )


class MoneyAndAddressTest(unittest.TestCase):
    def test_amounts_become_whole_cents_rounded_once(self) -> None:
        self.assertEqual(m.cents("4.95"), 495)
        self.assertEqual(m.cents(0.125), 13)
        self.assertEqual(m.cents("0"), 0)
        self.assertIsNone(m.cents("n/a"))
        self.assertIsNone(m.cents(None))

    def test_address_fields_are_cut_to_amazons_limits(self) -> None:
        a = m.address_of(
            {
                "name": "N" * 80,
                "address1": "A" * 90,
                "address2": "flat 2",
                "city": "C" * 70,
                "provinceCode": "NY",
                "zip": "10001",
                "countryCodeV2": "US",
                "phone": "1" * 30,
            }
        )
        self.assertEqual(
            (len(a["name"]), len(a["addressLine1"]), len(a["city"]), len(a["phone"])),
            (50, 60, 50, 20),
        )
        self.assertEqual(
            (a["addressLine2"], a["stateOrRegion"], a["countryCode"]), ("flat 2", "NY", "US")
        )

    def test_no_street_or_no_name_is_refused(self) -> None:
        with self.assertRaises(HttpError) as e:
            m.address_of({"name": "A B", "city": "X"})
        self.assertEqual(e.exception.code, "no_address")
        with self.assertRaises(HttpError):
            m.address_of(None)

    def test_first_and_last_name_stand_in_for_a_missing_name(self) -> None:
        self.assertEqual(
            m.address_of({"firstName": "Ann", "lastName": "Lee", "address1": "1 St"})["name"],
            "Ann Lee",
        )


class StockTest(unittest.TestCase):
    def test_open_lines_leave_out_what_was_sent(self) -> None:
        rows = [
            {"external_id": "a", "quantity": 3, "fulfilled_quantity": 1},
            {"external_id": "b", "quantity": 1, "fulfilled_quantity": 1},
        ]
        self.assertEqual([(ln.line_id, ln.need) for ln in m.open_lines(rows)], [("a", 2)])

    def test_stock_matches_by_sku_or_by_variant_and_uses_amazons_sku(self) -> None:
        a, b = line(line_id="a", sku="CC-1"), line(line_id="b", sku="SHOPIFY-ONLY")
        stock = [
            {"seller_sku": "CC-1", "fulfillable": 5},
            {"seller_sku": "AMZ-9", "variant_id": "v2", "fulfillable": 2},
        ]
        m.match_stock([a, b], stock, {"b": "v2"})
        self.assertEqual((a.amazon_sku, a.fulfillable, a.ok), ("CC-1", 5, True))
        self.assertEqual((b.amazon_sku, b.fulfillable, b.ok), ("AMZ-9", 2, True))

    def test_stock_exactly_the_need_is_enough_one_less_is_not(self) -> None:
        self.assertTrue(line(amazon_sku="X", fulfillable=2).ok)
        self.assertFalse(line(amazon_sku="X", fulfillable=1).ok)
        self.assertFalse(line(amazon_sku="X", fulfillable=0).ok)
        self.assertFalse(line(amazon_sku=None, fulfillable=9).ok)

    def test_verdicts(self) -> None:
        ok, short = line(amazon_sku="X", fulfillable=9), line(amazon_sku="X", fulfillable=0)
        self.assertEqual(m.verdict([ok, ok], False), "ready")
        self.assertEqual(m.verdict([ok, short], False), "part")
        self.assertEqual(m.verdict([short], False), "no_stock")
        self.assertEqual(m.verdict([line(sku=None)], False), "no_sku")
        self.assertEqual(m.verdict([short], True), "sent")


class FlagTest(unittest.TestCase):
    def order(self, **kw: Any) -> dict[str, Any]:
        return {"status": "Processing", "receivedAt": "2026-12-17T10:00:00Z", "packages": [], **kw}

    def pkg(self, **kw: Any) -> dict[str, Any]:
        return {
            "status": "IN_TRANSIT",
            "trackingNumber": "TBA1",
            "shipped": "2026-12-17T20:00:00Z",
            "eta": None,
            "lastEventAt": "2026-12-18T09:00:00Z",
            "lastEventText": "",
            **kw,
        }

    def test_waiting_then_not_shipped_after_two_days(self) -> None:
        self.assertEqual(m.flag(self.order(), NOW), "waiting")
        self.assertEqual(m.flag(self.order(receivedAt="2026-12-16T14:00:00Z"), NOW), "not_shipped")

    def test_on_the_way_and_delivered(self) -> None:
        self.assertEqual(m.flag(self.order(packages=[self.pkg()]), NOW), "on_the_way")
        self.assertEqual(
            m.flag(self.order(packages=[self.pkg(status="DELIVERED")]), NOW), "delivered"
        )

    def test_a_problem_word_wins_over_late(self) -> None:
        p = self.pkg(eta="2026-12-01", lastEventText="Delivery attempted")
        self.assertEqual(m.flag(self.order(packages=[p]), NOW), "problem")

    def test_late_is_the_day_after_the_eta_on_the_us_calendar(self) -> None:
        self.assertEqual(
            m.flag(self.order(packages=[self.pkg(eta="2026-12-18")]), NOW), "on_the_way"
        )
        self.assertEqual(m.flag(self.order(packages=[self.pkg(eta="2026-12-17")]), NOW), "late")
        # 02:00 UTC on the 19th is still the 18th in New York: not late yet
        early = datetime(2026, 12, 19, 2, 0, tzinfo=UTC)
        self.assertEqual(
            m.flag(self.order(packages=[self.pkg(eta="2026-12-18")]), early), "on_the_way"
        )

    def test_no_scan_for_three_days_is_stuck(self) -> None:
        p = self.pkg(lastEventAt="2026-12-15T14:00:00Z")
        self.assertEqual(m.flag(self.order(packages=[p]), NOW), "stuck")

    def test_closed_states(self) -> None:
        self.assertEqual(m.flag(self.order(status="Cancelled"), NOW), "cancelled")
        self.assertEqual(m.flag(self.order(status="Unfulfillable"), NOW), "cannot_ship")

    def test_grouping_packages_by_mcf_order(self) -> None:
        rows = [
            {
                "sfo_id": "SHOP-1",
                "package_number": 1,
                "tracking_number": "T1",
                "tracking_status": "IN_TRANSIT",
            },
            {"sfo_id": "SHOP-1", "package_number": 2, "tracking_number": "T2"},
            {"sfo_id": "SHOP-2"},
        ]
        g = m.group_packages(rows)
        self.assertEqual((len(g["SHOP-1"]["packages"]), len(g["SHOP-2"]["packages"])), (2, 0))


class BodyAndAnswersTest(unittest.TestCase):
    order = {"name": "#5798", "createdAt": "2026-12-17T23:30:00Z"}
    address = {
        "name": "A",
        "addressLine1": "1 St",
        "city": "X",
        "stateOrRegion": "NY",
        "postalCode": "1",
        "countryCode": "US",
    }

    def test_the_body_sends_only_lines_amazon_can_ship_by_amazons_sku(self) -> None:
        lines = [
            line(line_id="a", amazon_sku="AMZ-1", fulfillable=5),
            line(line_id="b", amazon_sku="X", fulfillable=0),
        ]
        b = m.mcf_body(self.order, self.address, lines, "Expedited", "SHOP-5798", "")
        self.assertEqual(
            b["items"], [{"sellerSku": "AMZ-1", "sellerFulfillmentOrderItemId": "1", "quantity": 2}]
        )
        self.assertEqual(
            (b["displayableOrderId"], b["displayableOrderDate"], b["displayableOrderComment"]),
            ("5798", "2026-12-17T00:00:00Z", m.DEFAULT_COMMENT),
        )
        self.assertEqual(b["marketplaceId"], "ATVPDKIKX0DER")

    def test_no_stock_and_a_bad_speed_are_refused(self) -> None:
        with self.assertRaises(HttpError):
            m.mcf_body(self.order, self.address, [line()], "Standard", "S")
        with self.assertRaises(HttpError):
            m.mcf_body(
                self.order, self.address, [line(amazon_sku="A", fulfillable=9)], "Overnight", "S"
            )

    def test_preview_answer(self) -> None:
        answer = {
            "payload": {
                "fulfillmentPreviews": [
                    {
                        "shippingSpeedCategory": "Priority",
                        "isFulfillable": True,
                        "estimatedFees": [
                            {
                                "name": "FBAPerUnitFulfillmentFee",
                                "amount": {"currencyCode": "USD", "value": "9.10"},
                            },
                            {
                                "name": "FBAPerOrderFulfillmentFee",
                                "amount": {"currencyCode": "USD", "value": 1},
                            },
                        ],
                        "fulfillmentPreviewShipments": [
                            {"latestArrivalDate": "2026-12-20T00:00:00Z"}
                        ],
                    },
                    {
                        "shippingSpeedCategory": "Standard",
                        "isFulfillable": False,
                        "unfulfillablePreviewItems": [
                            {
                                "sellerSku": "A",
                                "quantity": 1,
                                "itemUnfulfillableReasons": ["NoStock"],
                            }
                        ],
                    },
                ]
            }
        }
        opts = m.read_preview(answer)
        self.assertEqual([o["speed"] for o in opts], ["Standard", "Priority"])
        self.assertEqual(
            (opts[1]["feeCents"], opts[1]["currency"], opts[1]["latestArrival"]),
            (1010, "USD", "2026-12-20T00:00:00Z"),
        )
        self.assertEqual(
            (opts[0]["fulfillable"], opts[0]["feeCents"], opts[0]["unfulfillable"][0]["reasons"]),
            (False, None, ["NoStock"]),
        )

    def test_tracking_answer_keeps_no_street_and_puts_newest_scan_first(self) -> None:
        t = m.read_tracking(
            {
                "payload": {
                    "currentStatus": "IN_TRANSIT",
                    "signedForBy": "Ann",
                    "trackingEvents": [
                        {
                            "eventDate": "2026-12-17T10:00:00Z",
                            "eventDescription": "a",
                            "eventAddress": {"city": "X"},
                        },
                        {"eventDate": "2026-12-18T10:00:00Z", "eventDescription": "b"},
                    ],
                }
            }
        )
        self.assertEqual([e["text"] for e in t["events"]], ["b", "a"])
        self.assertIs(t["signedBy"], True)  # yes/no only: the name is not passed on

    def test_duplicate_is_recognised(self) -> None:
        self.assertTrue(m.is_duplicate(AmazonError("x", 400, "DuplicateRequest - already exists")))
        self.assertFalse(m.is_duplicate(AmazonError("x", 400, "InvalidInput - bad zip")))


# ------------------------------------------------------------------------------------------------ with fakes
class FakeDb:
    """Answers the few reads mcf_send makes."""

    def __init__(self, packages: list[dict[str, Any]] | None = None) -> None:
        self.packages = packages or []

    def select(self, table: str, params: Any = None, **kw: Any) -> Any:
        rows: list[dict[str, Any]] = {
            "store": [{"id": "s1", "code": "RBP"}],
            "shop_order": [
                {
                    "id": "o1",
                    "order_line": [
                        {"external_id": "gid/L1", "variant_id": "v1"},
                        {"external_id": "gid/L2", "variant_id": "v2"},
                    ],
                }
            ],
            "fba_stock": [{"seller_sku": "AMZ-1", "variant_id": "v1", "fulfillable": 4}],
            "amazon_mcf_packages": self.packages,
        }[table]
        return type("Page", (), {"rows": rows})()


class FakeAmazon:
    def __init__(self, fail: Exception | None = None) -> None:
        self.posts: list[tuple[str, dict[str, Any]]] = []
        self.fail = fail

    def post(self, what: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
        self.posts.append((path, body))
        if self.fail:
            raise self.fail
        return {}


def fake_shopify(lines: list[tuple[str, str, int]]) -> Any:
    def ask(b: Any, q: str, v: dict[str, Any]) -> dict[str, Any]:
        return {
            "orders": {
                "nodes": [
                    {
                        "id": "gid/O1",
                        "name": "#5798",
                        "createdAt": "2026-12-17T10:00:00Z",
                        "shippingAddress": {
                            "name": "A B",
                            "address1": "1 St",
                            "city": "X",
                            "provinceCode": "NY",
                            "zip": "1",
                            "countryCodeV2": "US",
                        },
                        "lineItems": {
                            "nodes": [
                                {"id": i, "sku": s, "unfulfilledQuantity": n} for i, s, n in lines
                            ]
                        },
                    }
                ]
            }
        }

    return ask


class SendTest(unittest.TestCase):
    def setUp(self) -> None:
        m.just_sent.clear()
        self._order = m.shopify_order
        m.shopify_order = lambda store, name, ask=None: ask(None, "", {})["orders"]["nodes"][0]  # type: ignore[assignment,misc,index]

    def tearDown(self) -> None:
        m.shopify_order = self._order  # type: ignore[assignment]
        m.just_sent.clear()

    def test_send_creates_once_and_a_second_send_is_already_sent(self) -> None:
        amazon = FakeAmazon()
        ask = fake_shopify([("gid/L1", "CC-1", 2)])
        r = m.send(
            FakeDb(), "RBP", "#5798", "Standard", amazon=amazon, ask=ask, clock=lambda: 1000.0
        )
        self.assertEqual((r["state"], r["mcfId"], len(amazon.posts)), ("sent", "SHOP-5798", 1))
        self.assertEqual(amazon.posts[0][1]["items"][0]["sellerSku"], "AMZ-1")  # matched by variant
        r2 = m.send(
            FakeDb(), "RBP", "#5798", "Standard", amazon=amazon, ask=ask, clock=lambda: 1001.0
        )
        self.assertEqual((r2["state"], len(amazon.posts)), ("already_sent", 1))

    def test_an_open_mcf_order_at_amazon_stops_the_send(self) -> None:
        amazon = FakeAmazon()
        db = FakeDb([{"sfo_id": "SHOP-5798", "store": "RBP", "order_status": "Processing"}])
        r = m.send(
            db, "RBP", "#5798", "Standard", amazon=amazon, ask=fake_shopify([("gid/L1", "CC-1", 1)])
        )
        self.assertEqual((r["state"], amazon.posts), ("already_sent", []))

    def test_after_a_cancelled_mcf_order_the_next_id_is_used(self) -> None:
        amazon = FakeAmazon()
        db = FakeDb([{"sfo_id": "SHOP-5798", "store": "RBP", "order_status": "Cancelled"}])
        r = m.send(
            db, "RBP", "#5798", "Standard", amazon=amazon, ask=fake_shopify([("gid/L1", "CC-1", 1)])
        )
        self.assertEqual(r["mcfId"], "SHOP-5798-2")

    def test_a_part_order_needs_the_extra_confirm(self) -> None:
        amazon = FakeAmazon()
        ask = fake_shopify([("gid/L1", "CC-1", 1), ("gid/L2", "NOPE", 1)])
        with self.assertRaises(HttpError) as e:
            m.send(FakeDb(), "RBP", "#5798", "Standard", amazon=amazon, ask=ask)
        self.assertEqual((e.exception.code, amazon.posts), ("part_only", []))
        r = m.send(FakeDb(), "RBP", "#5798", "Standard", allow_part=True, amazon=amazon, ask=ask)
        self.assertEqual((r["items"], r["of"]), (1, 2))

    def test_amazons_duplicate_answer_counts_as_sent(self) -> None:
        amazon = FakeAmazon(AmazonError("create", 400, "DuplicateRequest"))
        r = m.send(
            FakeDb(),
            "RBP",
            "#5798",
            "Standard",
            amazon=amazon,
            ask=fake_shopify([("gid/L1", "CC-1", 1)]),
        )
        self.assertEqual(r["state"], "already_sent")

    def test_another_amazon_refusal_fails_loudly_and_marks_nothing(self) -> None:
        amazon = FakeAmazon(AmazonError("create", 400, "InvalidInput - bad zip"))
        with self.assertRaises(HttpError) as e:
            m.send(
                FakeDb(),
                "RBP",
                "#5798",
                "Standard",
                amazon=amazon,
                ask=fake_shopify([("gid/L1", "CC-1", 1)]),
            )
        self.assertEqual(e.exception.code, "amazon_error")
        self.assertEqual(m.just_sent, {})

    def test_without_the_stores_amazon_keys_nothing_is_sent(self) -> None:
        # This computer, previews and the tests have no Amazon keys, so none of them can place a real order
        # (22 Dec 2026). tests/fixtures/seo.py blanks any that a developer's .env holds.
        self.assertEqual(m.accounts(), {"RBP": False, "CPC": False})
        with self.assertRaises(HttpError) as e:
            m.send(FakeDb(), "RBP", "#5798", "Standard", ask=fake_shopify([("gid/L1", "CC-1", 1)]))
        self.assertEqual((e.exception.status, e.exception.code), (412, "amazon_not_connected"))
        self.assertEqual(m.just_sent, {})


class RefundedOrderTest(unittest.TestCase):
    """The Send asks Shopify again, since a page can be older than the refund (owner, 23 Dec 2026)."""

    def setUp(self) -> None:
        m.just_sent.clear()
        self.addCleanup(m.just_sent.clear)

    def send_order_paid_as(self, status: str | None) -> tuple[dict[str, Any], FakeAmazon]:
        amazon = FakeAmazon()
        order = fake_shopify([("gid/L1", "CC-1", 1)])

        def ask(b: Any, q: str, v: dict[str, Any]) -> dict[str, Any]:
            found: dict[str, Any] = order(b, q, v)
            if "displayFinancialStatus" in q:  # Shopify answers only what it is asked
                found["orders"]["nodes"][0]["displayFinancialStatus"] = status
            return found

        self.amazon = amazon
        with mock.patch.object(shopify, "configured", return_value=True):
            sent = m.send(FakeDb(), "RBP", "#5798", "Standard", amazon=amazon, ask=ask)
        return sent, amazon

    def test_a_refunded_partly_refunded_or_voided_order_never_reaches_amazon(self) -> None:
        for status in ("REFUNDED", "PARTIALLY_REFUNDED", "VOIDED", "partially_refunded"):
            with self.subTest(status), self.assertRaises(HttpError) as e:
                self.send_order_paid_as(status)
            self.assertEqual((e.exception.status, e.exception.code), (409, "refunded"))
            self.assertEqual((self.amazon.posts, m.just_sent), ([], {}))

    def test_other_payment_states_are_still_sent(self) -> None:
        for status in ("PAID", "PARTIALLY_PAID", "PENDING", None):
            m.just_sent.clear()
            with self.subTest(status):
                sent, amazon = self.send_order_paid_as(status)
                self.assertEqual((sent["state"], len(amazon.posts)), ("sent", 1))

    def test_the_list_leaves_out_every_refunded_or_voided_order(self) -> None:
        states = ("PAID", "PARTIALLY_REFUNDED", "REFUNDED", "VOIDED", "partially_refunded")
        orders = [
            {
                "id": s,
                "store_id": "s1",
                "name": f"#{n}",
                "src_created_at": "2026-12-16T10:00:00Z",
                "financial_status": s,
                "order_line": [
                    {"external_id": "a", "sku": "CC-1", "quantity": 1, "fulfilled_quantity": 0}
                ],
            }
            for n, s in enumerate(states)
        ]
        out = m.build_list(m.Sources({"RBP": "s1"}, orders, [], []), NOW, {})
        self.assertEqual([r["order"] for r in out["orders"]], ["#0"])


class AddressStaysOutOfTheLogTest(unittest.TestCase):
    def test_the_log_keeps_amazons_code_and_the_person_reads_the_reason(self) -> None:
        refusal = AmazonError("create", 400, "12 Private Road is not valid", "InvalidInput")
        with self.assertLogs(m.log, "WARNING") as logged:
            e = m._amazon_failed("order #5798", refusal)
        self.assertIn("12 Private Road", e.message)
        self.assertNotIn("Private Road", "".join(logged.output) + m.reason_to_store(e))
        self.assertEqual(m.reason_to_store(e), "Amazon 400 InvalidInput")
        self.assertIn("#5798", logged.output[0])

    def test_no_answer_and_an_unexpected_failure_are_named_without_their_text(self) -> None:
        with self.assertLogs(m.log, "WARNING"):
            silent = m._amazon_failed("order #1", AmazonError("create", 0, "12 Private Road"))
            broken = m._amazon_failed("order #1", ValueError("12 Private Road"))
        self.assertEqual(m.reason_to_store(silent), "Amazon no answer")
        self.assertEqual(m.reason_to_store(broken), "ValueError")

    def test_our_own_refusals_are_kept_in_words(self) -> None:
        self.assertEqual(m.reason_to_store(HttpError(409, "No stock.", "no_stock")), "No stock.")


class ListTest(unittest.TestCase):
    def test_list_gives_verdicts_counts_and_flags(self) -> None:
        orders = [
            {
                "id": "o1",
                "store_id": "s1",
                "name": "#1",
                "order_number": 1,
                "external_id": "gid://shopify/Order/11",
                "src_created_at": "2026-12-16T10:00:00Z",
                "total": "20.50",
                "order_line": [
                    {"external_id": "a", "sku": "CC-1", "quantity": 1, "fulfilled_quantity": 0}
                ],
            },
            {
                "id": "o2",
                "store_id": "s1",
                "name": "#2",
                "order_number": 2,
                "src_created_at": "2026-12-16T10:00:00Z",
                "order_line": [
                    {"external_id": "b", "sku": "ZZ", "quantity": 1, "fulfilled_quantity": 0}
                ],
            },
            {
                "id": "o3",
                "store_id": "s1",
                "name": "#3",
                "order_number": 3,
                "src_created_at": "2026-12-16T10:00:00Z",
                "financial_status": "REFUNDED",
                "order_line": [
                    {"external_id": "c", "sku": "CC-1", "quantity": 1, "fulfilled_quantity": 0}
                ],
            },
        ]
        packages = [
            {
                "sfo_id": "SHOP-2",
                "store": "RBP",
                "order_status": "Processing",
                "received_at": "2026-12-14T10:00:00Z",
            }
        ]
        src = m.Sources(
            {"RBP": "s1"},
            orders,
            [{"store_id": "s1", "seller_sku": "CC-1", "fulfillable": 3}],
            packages,
        )
        out = m.build_list(src, NOW, {"RBP": True})
        by = {r["order"]: r for r in out["orders"]}
        self.assertEqual(set(by), {"#1", "#2"})  # refunded left out
        self.assertEqual((by["#1"]["verdict"], by["#1"]["totalCents"]), ("ready", 2050))
        self.assertEqual(by["#2"]["verdict"], "sent")
        self.assertEqual(by["#2"]["mcf"][0]["flag"], "not_shipped")
        self.assertEqual(
            (out["counts"]["ready"], out["counts"]["sent"], out["counts"]["problems"]), (1, 1, 1)
        )

    def test_a_just_sent_order_shows_as_sent_before_the_sync_has_it(self) -> None:
        orders = [
            {
                "id": "o1",
                "store_id": "s1",
                "name": "#1",
                "src_created_at": "2026-12-16T10:00:00Z",
                "order_line": [
                    {"external_id": "a", "sku": "CC-1", "quantity": 1, "fulfilled_quantity": 0}
                ],
            }
        ]
        out = m.build_list(
            m.Sources({"RBP": "s1"}, orders, [], []),
            NOW,
            {},
            {("RBP", "#1"): ("SHOP-1", NOW.timestamp())},
        )
        self.assertEqual(
            (out["orders"][0]["verdict"], out["orders"][0]["mcf"][0]["sfoId"]), ("sent", "SHOP-1")
        )


class FindingAnOrdersMcfOrdersTest(unittest.TestCase):
    """A missed MCF order would show a sent order as ready to send again."""

    def packages(self) -> list[dict[str, Any]]:
        def package(sfo_id: str, shown: str | None = None, store: str | None = "RBP") -> Any:
            return {
                "sfo_id": sfo_id,
                "store": store,
                "displayable_order_id": shown,
                "order_status": "Processing",
                "received_at": "2026-12-14T10:00:00Z",
            }

        return [
            package("SHOP-5798-2"),
            package("X-1", "#5798"),
            package("SHOP-5798"),
            package("shop5798-3"),
            package("SHOP-57981"),
            package("X-2", "5798", store="CPC"),
            package("X-3", "5798", store=None),
            package("SHOP-RBP12"),
            package("X-4", "12"),
            package("SHOP-RBP12-2", "12"),
            package("A Customer Name"),
            package("SHOP-"),
        ]

    def orders(self) -> list[dict[str, Any]]:
        names = (
            ("#5798", 5798),
            ("#57981", 57981),
            ("#RBP-12", 12),
            ("#5799", 5799),
            ("#5798", None),
        )
        return [
            {
                "store_id": store_id,
                "name": name,
                "order_number": number,
                "order_line": [{"external_id": "a", "quantity": 1, "fulfilled_quantity": 0}],
            }
            for store_id in ("s1", "s2")
            for name, number in names
        ]

    def listed(self) -> list[dict[str, Any]]:
        src = m.Sources({"RBP": "s1", "CPC": "s2"}, self.orders(), [], self.packages())
        rows: list[dict[str, Any]] = m.build_list(src, NOW, {})["orders"]
        return rows

    def test_a_first_and_second_send_and_amazons_number_are_all_found(self) -> None:
        found = [mcf["sfoId"] for mcf in self.listed()[0]["mcf"]]
        self.assertEqual(found, ["SHOP-5798-2", "X-1", "SHOP-5798", "shop5798-3", "X-3"])

    def test_every_order_gets_what_comparing_it_with_every_mcf_order_gives(self) -> None:
        every = list(m.group_packages(self.packages()).values())
        for order, row in zip(self.orders(), self.listed(), strict=True):
            expected = [
                mcf["sfoId"]
                for mcf in every
                if m.matches_order(mcf, row["store"], order["name"], order["order_number"])
            ]
            with self.subTest(store=row["store"], order=order["name"]):
                self.assertEqual([mcf["sfoId"] for mcf in row["mcf"]], expected)
                self.assertEqual(row["verdict"], "sent" if expected else "no_sku")

    def test_an_order_is_not_compared_with_other_orders_mcf_orders(self) -> None:
        orders = [{**self.orders()[0], "name": f"#{n}", "order_number": n} for n in range(1, 101)]
        packages = [{"sfo_id": f"SHOP-{n}", "store": "RBP"} for n in range(1, 101)]
        src = m.Sources({"RBP": "s1"}, orders, [], packages)
        with mock.patch.object(m, "matches_order", wraps=m.matches_order) as compared:
            out = m.build_list(src, NOW, {})
        self.assertEqual(out["counts"]["sent"], 100)
        self.assertEqual(compared.call_count, 100)


class StoreTables:
    """The database with this many open Ridhi orders and Amazon rows, handing out at most one page a read, as the real
    one does."""

    def __init__(self, open_orders: int, mcf_orders: int = 0, stock_rows: int = 0) -> None:
        orders = [
            {
                "id": n,
                "store_id": "s1",
                "name": f"#{n}",
                "order_line": [{"external_id": "a", "quantity": 1, "fulfilled_quantity": 0}],
            }
            for n in range(open_orders)
        ]
        self.tables: dict[str, list[dict[str, Any]]] = {
            "store": [{"id": "s1", "code": "RBP"}],
            "shop_order": orders,
            "amazon_mcf_packages": [
                {"sfo_id": f"SHOP-{n}", "store": "RBP"} for n in range(mcf_orders)
            ],
            "fba_stock": [{"store_id": "s1", "seller_sku": f"S{n}"} for n in range(stock_rows)],
        }
        self.asked: dict[str, dict[str, str]] = {}

    def select(
        self, table: str, params: list[tuple[str, str]], *, offset: int = 0, limit: int = 1000
    ) -> Page:
        self.asked[table] = dict(params)
        rows = self.tables[table][offset : offset + min(limit, m.PAGE_ROWS)]
        return Page(rows=rows, total=None)


class EveryOpenOrderTest(unittest.TestCase):
    """The page read only the newest 400 of about 810 open orders (owner, 23 Dec 2026)."""

    def page(self, tables: StoreTables) -> dict[str, Any]:
        src = m.read_sources(cast(SupabaseClient, tables), "ridhi", NOW)
        return m.build_list(src, NOW, {})

    def test_every_open_order_is_listed_once(self) -> None:
        for open_orders in (0, 1, 401, m.PAGE_ROWS, m.PAGE_ROWS + 1):
            with self.subTest(open_orders=open_orders):
                out = self.page(StoreTables(open_orders))
                names = [r["order"] for r in out["orders"]]
                self.assertEqual(names, [f"#{n}" for n in range(open_orders)])
                self.assertFalse(out["capped"])

    def test_the_page_says_when_even_the_safety_limit_is_reached(self) -> None:
        out = self.page(StoreTables(m.MAX_ROWS + 1))
        self.assertEqual((len(out["orders"]), out["capped"]), (m.MAX_ROWS, True))

    def test_only_open_orders_of_the_last_60_days_are_read_in_a_fixed_order(self) -> None:
        tables = StoreTables(1)
        self.page(tables)
        asked = tables.asked["shop_order"]
        self.assertEqual(asked["src_created_at"], f"gte.{(NOW - timedelta(days=60)).isoformat()}")
        self.assertEqual((asked["cancelled_at"], asked["is_test"]), ("is.null", "is.false"))
        self.assertIn("not.in.(FULFILLED,RESTOCKED)", asked["or"])
        self.assertEqual(asked["order"], "src_created_at.desc,id")

    def test_amazons_rows_are_read_in_an_order_without_ties(self) -> None:
        tables = StoreTables(1)
        self.page(tables)
        self.assertEqual(
            tables.asked["amazon_mcf_packages"]["order"],
            "received_at.desc,store,sfo_id,package_number,tracking_number",
        )
        self.assertEqual(tables.asked["fba_stock"]["order"], "seller_sku,store_id")

    def test_every_amazon_order_is_read_without_a_warning(self) -> None:
        out = self.page(StoreTables(1, mcf_orders=m.MAX_ROWS - 1, stock_rows=m.MAX_ROWS - 1))
        self.assertEqual((out["counts"]["tracked"], out["unavailable"]), (m.MAX_ROWS - 1, []))

    def test_the_page_warns_when_amazons_rows_reach_the_safety_limit(self) -> None:
        for what, tables in (
            ("MCF orders", StoreTables(1, mcf_orders=m.MAX_ROWS + 1)),
            ("Amazon stock", StoreTables(1, stock_rows=m.MAX_ROWS + 1)),
        ):
            with self.subTest(what), self.assertLogs(m.log, "WARNING") as logged:
                out = self.page(tables)
                self.assertEqual(len(out["unavailable"]), 1)
                self.assertIn(what, out["unavailable"][0])
                self.assertIn(what, logged.output[0])


if __name__ == "__main__":
    unittest.main()

"""Sending gifts for real (modules/instagram/gift_send.py, gift_amazon.py, gift_hold.py,
gift_jobs.py) against a fake Amazon and an in-memory database. The rule every test guards: a gift
is never sent twice, and an address is never readable, logged or kept too long. Made-up data; no
network, no Amazon keys."""

from __future__ import annotations

import json
import logging
import traceback
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import httpx
import pytest
from cryptography.fernet import Fernet
from tests.unit.instagram.test_creator_work import date_stages
from tests.unit.instagram.test_gift_service import (
    ADDRESS,
    NOTE,
    PRIVATE_WORDS,
    GiftDb,
    gift_body,
    round_with_quilt,
)
from tests.unit.instagram.test_service import ALICE, BEN, CFG, NOW

from flowmerce.modules.instagram import (
    api,
    checks,
    creator_frame,
    creator_service,
    data,
    gift_amazon,
    gift_jobs,
    gift_send,
    gift_service,
    gifts,
    sales,
)
from flowmerce.modules.instagram import gift_data as gdata
from flowmerce.modules.instagram.config import set_instagram_client
from flowmerce.modules.instagram.service import InputError
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError
from flowmerce.modules.sync import amazon_sp
from flowmerce.modules.sync.amazon_sp import LWA_URL, AmazonLogin, SellingPartner

MINUTE = timedelta(minutes=1)
LIVE_BLANK = dict.fromkeys(gdata.LIVE_COLUMNS.split(","))


class SendDb(GiftDb):
    """The gift fake with instagram_gift_go_live.sql run: new columns empty, and the held table."""

    KEYS = {**GiftDb.KEYS, gdata.HELD: ("order_id",)}
    FILTERED = (
        *GiftDb.FILTERED,
        "mode",
        "state",
        "version",
        "order_id",
        "created_at",
        "posted_at",
        "accepted_at",
        "filled_sent_on",
        "delivered_at",
    )

    def _insert_gift(self, body: dict[str, Any]) -> httpx.Response:
        return super()._insert_gift({**LIVE_BLANK, **body})

    def held(self) -> list[dict[str, Any]]:
        return self.tables.get(gdata.HELD, [])


class FakeAmazon:
    """Amazon as Gift orders sees it: it keeps the orders it was given, refuses a number it already
    has, and can lose an answer after (or before) taking the order."""

    def __init__(self) -> None:
        self.stock = {"IQ-Q": 4}
        self.prices: dict[str, str] = {"IQ-Q": "129.99"}
        self.fees = {"Standard": "8.45", "Expedited": "14.10", "Priority": "22.00"}
        self.orders: dict[str, dict[str, Any]] = {}
        self.creates: list[dict[str, Any]] = []
        self.cancels: list[str] = []
        self.calls: list[str] = []
        self.create_answer: Any = None  # a refusal or lost answer instead of taking the order
        self.lose_answer = False  # takes the order, but the answer never arrives
        self.lookup_down = False
        self.cancel_answer: Any = None
        self.cancels_at_once = True

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if str(request.url) == LWA_URL:
            return httpx.Response(200, json={"access_token": "t", "expires_in": 3600})
        path = request.url.path
        self.calls.append(f"{request.method} {path}")
        if path.endswith("/summaries"):
            return self._stock(request)
        if path == gift_amazon.PRICES:
            return self._prices(request)
        if path == amazon_sp.MCF_PREVIEW:
            return self._preview()
        if request.method == "POST":
            return self._create(json.loads(request.content))
        if request.method == "PUT":
            return self._cancel(path.split("/")[-2])
        return self._lookup(path.split("/")[-1])

    def _stock(self, request: httpx.Request) -> httpx.Response:
        asked = request.url.params["sellerSkus"].split(",")
        rows = [
            {"sellerSku": s, "inventoryDetails": {"fulfillableQuantity": n}}
            for s, n in self.stock.items()
            if s in asked
        ]
        return httpx.Response(200, json={"payload": {"inventorySummaries": rows}})

    def _prices(self, request: httpx.Request) -> httpx.Response:
        rows = []
        for sku in request.url.params["Skus"].split(","):
            offers = []
            if sku in self.prices:
                listed = {"Amount": float(self.prices[sku]), "CurrencyCode": "USD"}
                offers = [{"SellerSKU": sku, "BuyingPrice": {"ListingPrice": listed}}]
            rows.append({"SellerSKU": sku, "status": "Success", "Product": {"Offers": offers}})
        return httpx.Response(200, json={"payload": rows})

    def _preview(self) -> httpx.Response:
        found = [
            {
                "shippingSpeedCategory": speed,
                "isFulfillable": True,
                "estimatedFees": [{"amount": {"currencyCode": "USD", "value": fee}}],
                "fulfillmentPreviewShipments": [
                    {
                        "earliestArrivalDate": "2026-12-21T08:00:00Z",
                        "latestArrivalDate": "2026-12-23T08:00:00Z",
                    }
                ],
            }
            for speed, fee in self.fees.items()
        ]
        return httpx.Response(200, json={"payload": {"fulfillmentPreviews": found}})

    def _create(self, body: dict[str, Any]) -> httpx.Response:
        self.creates.append(body)
        if isinstance(self.create_answer, Exception):
            raise self.create_answer
        if self.create_answer is not None:
            return self.create_answer
        number = body["sellerFulfillmentOrderId"]
        if number in self.orders:
            return refused(400, "InvalidInput", "already exists")
        self.take(number, {i["sellerSku"]: i["quantity"] for i in body["items"]})
        if self.lose_answer:
            raise httpx.ReadTimeout("lost")
        return httpx.Response(200, json={})

    def take(self, number: str, items: dict[str, int], status: str = "Received") -> None:
        self.orders[number] = {"status": status, "items": items}

    def _lookup(self, number: str) -> httpx.Response:
        if self.lookup_down:
            return httpx.Response(503)
        order = self.orders.get(number)
        if order is None:
            return refused(400, "InvalidInput", "no such order")
        items = [{"sellerSku": s, "quantity": n} for s, n in order["items"].items()]
        head = {"fulfillmentOrderStatus": order["status"]}
        payload = {"fulfillmentOrder": head, "fulfillmentOrderItems": items}
        return httpx.Response(200, json={"payload": payload})

    def _cancel(self, number: str) -> httpx.Response:
        self.cancels.append(number)
        if self.cancel_answer is not None:
            return self.cancel_answer
        if self.cancels_at_once:
            self.orders[number]["status"] = "Cancelled"
        return httpx.Response(200, json={})


def refused(status: int, code: str, message: str) -> httpx.Response:
    return httpx.Response(status, json={"errors": [{"code": code, "message": message}]})


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> Iterator[SendDb]:
    monkeypatch.setattr(checks, "confirmed_for", lambda brand: frozenset())
    monkeypatch.setattr(creator_frame, "confirmed_for", lambda brand: frozenset())
    for name in ("CALENDAR", "CREATOR_WORK", "GIFT_ORDERS", "GIFT_AMAZON", "GIFT_SEND"):
        monkeypatch.setenv(f"INSTAGRAM_{name}", "on")
    monkeypatch.setenv("GIFT_ADDRESS_KEY", Fernet.generate_key().decode())
    fake = SendDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


@pytest.fixture
def amazon(monkeypatch: pytest.MonkeyPatch) -> FakeAmazon:
    fake = FakeAmazon()
    web = httpx.Client(transport=httpx.MockTransport(fake))
    login = AmazonLogin("id", "secret", "refresh")

    def store_amazon(code: str) -> SellingPartner:
        return SellingPartner(login, web, sleep=lambda s: None, clock=lambda: 0.0, tries=2)

    monkeypatch.setattr(gift_amazon, "store_amazon", store_amazon)
    return fake


def send(r: dict[str, Any], now: datetime = NOW, by: str = ALICE, **changes: Any) -> dict[str, Any]:
    return gift_send.send_gift(gift_body(r, **{"shown_fee_cents": 845, **changes}), by, now)


def stored(db: SendDb) -> dict[str, Any]:
    assert len(db.orders()) == 1
    return db.orders()[0]


def round_row(db: SendDb) -> dict[str, Any]:
    return db.tables["ig_collab"][0]


def unclear_gift(db: SendDb, amazon: FakeAmazon) -> dict[str, Any]:
    """A gift Amazon never answered for and does not know: sent, then Not sent but locked."""
    amazon.create_answer = httpx.ReadTimeout("lost")
    send(round_with_quilt(db))
    amazon.create_answer = None
    gift_send.settle_open(NOW + 30 * MINUTE)
    return stored(db)


# ---------------------------------------------------------------------------------- a clean send
def test_a_gift_goes_to_amazon_once_with_its_costs_and_its_round_dated(
    db: SendDb, amazon: FakeAmazon
) -> None:
    out = send(round_with_quilt(db))

    assert out["sent"] and "is with Amazon" in out["message"]
    order = stored(db)
    assert (order["state"], order["mode"]) == ("with_amazon", "live")
    assert (order["fee_cents"], order["currency"]) == (845, "USD")
    assert (order["arrive_from"], order["arrive_by"]) == ("2026-12-21", "2026-12-23")
    assert order["items"][0]["price_cents"] == 12999 and not order["items"][0]["price_typed"]
    assert out["order"]["worth_cents"] == 12999 + 845
    assert round_row(db)["gift_sent_on"] == "2026-12-16"  # NOW is still 16 Dec in New York
    assert order["filled_sent_on"] == "2026-12-16"
    assert len(amazon.creates) == 1


def test_amazon_gets_the_gift_number_the_address_and_all_or_nothing(
    db: SendDb, amazon: FakeAmazon
) -> None:
    send(round_with_quilt(db))

    body = amazon.creates[0]
    assert body["sellerFulfillmentOrderId"] == body["displayableOrderId"] == "RBP-GIFT-20261216-01"
    assert body["fulfillmentPolicy"] == "FillOrKill" and body["shippingSpeedCategory"] == "Standard"
    assert body["displayableOrderComment"] == NOTE
    assert body["destinationAddress"] == {
        "name": "Testa Gifting",
        "addressLine1": "1 Sample Street",
        "city": "Exampleville",
        "stateOrRegion": "NY",
        "postalCode": "10001",
        "countryCode": "US",
        "phone": "212 555 0100",
    }
    assert [(i["sellerSku"], i["quantity"]) for i in body["items"]] == [("IQ-Q", 1)]


def test_the_same_click_twice_sends_one_gift(db: SendDb, amazon: FakeAmazon) -> None:
    r = round_with_quilt(db)
    body = gift_body(r, shown_fee_cents=845)
    gift_send.send_gift(body, ALICE, NOW)

    again = gift_send.send_gift(body, BEN, NOW)

    assert "already with Amazon" in again["message"] and not again["sent"]
    assert len(amazon.creates) == 1 and len(db.orders()) == 1


def test_a_second_click_while_the_first_is_still_going_sends_nothing(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = gift_body(round_with_quilt(db), shown_fee_cents=845)
    seconds: list[dict[str, Any]] = []
    real = gift_amazon.stock_now

    def meanwhile(*args: Any) -> dict[str, int]:
        if not seconds:
            seconds.append({})
            seconds.append(gift_send.send_gift(body, BEN, NOW))
        return real(*args)

    monkeypatch.setattr(gift_amazon, "stock_now", meanwhile)
    gift_send.send_gift(body, ALICE, NOW)

    assert "already being sent" in seconds[1]["message"]
    assert len(amazon.creates) == 1


def test_a_gift_sent_date_somebody_typed_is_kept(db: SendDb, amazon: FakeAmazon) -> None:
    r = date_stages(round_with_quilt(db), agreed="2026-12-10", gift_sent="2026-12-14")

    send(r)

    assert round_row(db)["gift_sent_on"] == "2026-12-14"
    assert stored(db)["filled_sent_on"] is None


# ------------------------------------------------------------------------- stopped before sending
def test_too_little_stock_now_sends_nothing_and_can_be_corrected_under_the_same_number(
    db: SendDb, amazon: FakeAmazon
) -> None:
    r = round_with_quilt(db)
    body = gift_body(r, shown_fee_cents=845)
    amazon.stock["IQ-Q"] = 0
    out = gift_send.send_gift(body, ALICE, NOW)
    assert "Amazon now has 0 of Queen of Indigo Quilt" in out["message"]
    assert stored(db)["state"] == "not_sent" and not out["order"]["locked"]
    assert amazon.creates == [] and db.held() == []

    amazon.stock["IQ-Q"] = 1
    assert gift_send.send_gift(body, ALICE, NOW)["sent"]
    assert stored(db)["order_ref"] == "RBP-GIFT-20261216-01"


def test_a_fee_above_the_one_shown_is_shown_again_not_paid(db: SendDb, amazon: FakeAmazon) -> None:
    out = send(round_with_quilt(db), shown_fee_cents=844)

    assert "Amazon's fee is now 8.45 USD" in out["message"]
    assert amazon.creates == [] and out["order"]["fee_cents"] == 845


def test_no_fee_from_amazon_means_no_send(db: SendDb, amazon: FakeAmazon) -> None:
    amazon.fees.pop("Standard")

    out = send(round_with_quilt(db))

    assert "does not offer this speed" in out["message"] and amazon.creates == []


@pytest.mark.parametrize("fee", [None, "845", -1, True, 8.45])
def test_a_send_without_a_seen_fee_is_refused_before_anything_is_saved(
    db: SendDb, amazon: FakeAmazon, fee: Any
) -> None:
    with pytest.raises(InputError, match="Compare speeds first"):
        send(round_with_quilt(db), shown_fee_cents=fee)
    assert db.orders() == [] and amazon.calls == []


def test_a_size_amazon_has_no_price_for_needs_a_typed_one(db: SendDb, amazon: FakeAmazon) -> None:
    amazon.prices.clear()
    body = gift_body(round_with_quilt(db), shown_fee_cents=845)
    assert "Type its price" in gift_send.send_gift(body, ALICE, NOW)["message"]
    assert amazon.creates == []

    out = gift_send.send_gift({**body, "typed_prices": {"IQ-Q": "119.50"}}, ALICE, NOW)

    line = stored(db)["items"][0]
    assert out["sent"] and line["price_cents"] == 11950 and line["price_typed"]


def test_amazons_price_wins_over_a_typed_one(db: SendDb, amazon: FakeAmazon) -> None:
    send(round_with_quilt(db), typed_prices={"IQ-Q": "1.00"})

    assert stored(db)["items"][0]["price_cents"] == 12999


def test_without_an_address_key_nothing_is_saved_or_asked(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = round_with_quilt(db)
    for key in ("", "too-short"):
        monkeypatch.setenv("GIFT_ADDRESS_KEY", key)
        with pytest.raises(InputError, match="GIFT_ADDRESS_KEY"):
            send(r)
    assert db.orders() == [] and amazon.calls == []


def test_with_the_send_switch_off_nothing_goes(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("INSTAGRAM_GIFT_SEND")

    with pytest.raises(InputError, match="switched off"):
        send(round_with_quilt(db))
    assert db.orders() == [] and amazon.calls == []


# --------------------------------------------------------------------------- answers that got lost
def test_a_lost_answer_for_an_order_amazon_took_is_found_at_once(
    db: SendDb, amazon: FakeAmazon
) -> None:
    amazon.lose_answer = True

    out = send(round_with_quilt(db))

    assert out["sent"] and stored(db)["state"] == "with_amazon"
    assert len(amazon.creates) == 1 and db.held() == []


def test_a_lost_answer_stays_checking_and_the_check_finds_the_order(
    db: SendDb, amazon: FakeAmazon
) -> None:
    amazon.lose_answer = amazon.lookup_down = True
    out = send(round_with_quilt(db))
    assert "Do not send this gift again" in out["message"]
    assert stored(db)["state"] == "checking" and len(db.held()) == 1

    amazon.lookup_down = False
    gift_send.settle_open(NOW + 5 * MINUTE)

    assert stored(db)["state"] == "with_amazon" and db.held() == []
    assert round_row(db)["gift_sent_on"] == "2026-12-16"
    assert len(amazon.creates) == 1


def test_not_found_counts_as_not_sent_only_after_thirty_minutes_and_stays_locked(
    db: SendDb, amazon: FakeAmazon
) -> None:
    amazon.create_answer = httpx.ReadTimeout("lost")
    body = gift_body(round_with_quilt(db), shown_fee_cents=845)
    gift_send.send_gift(body, ALICE, NOW)

    gift_send.settle_open(NOW + 29 * MINUTE)
    assert stored(db)["state"] == "checking"
    gift_send.settle_open(NOW + 30 * MINUTE)
    assert stored(db)["state"] == "not_sent" and len(db.held()) == 1

    amazon.create_answer = None  # other items or another address cannot go under this number
    gift_send.send_gift({**body, "address": {**ADDRESS, "zip": "10002"}}, ALICE, NOW)
    assert len(amazon.creates) == 1


def test_send_again_sends_the_identical_order_under_the_same_number(
    db: SendDb, amazon: FakeAmazon
) -> None:
    order = unclear_gift(db, amazon)

    out = gift_send.send_again(
        order["id"], {"version": order["version"], "shown_fee_cents": 845}, BEN, NOW + 40 * MINUTE
    )

    assert out["sent"] and amazon.creates[0] == amazon.creates[1]
    assert list(amazon.orders) == ["RBP-GIFT-20261216-01"] and db.held() == []


def test_send_again_first_looks_whether_the_first_one_arrived(
    db: SendDb, amazon: FakeAmazon
) -> None:
    order = unclear_gift(db, amazon)
    amazon.take(order["order_ref"], {"IQ-Q": 1})

    out = gift_send.send_again(
        order["id"], {"version": order["version"], "shown_fee_cents": 845}, BEN, NOW + 40 * MINUTE
    )

    assert out["sent"] and len(amazon.creates) == 1


def test_send_again_keeps_the_typed_price(db: SendDb, amazon: FakeAmazon) -> None:
    amazon.prices.clear()
    amazon.create_answer = httpx.ReadTimeout("lost")
    send(round_with_quilt(db), typed_prices={"IQ-Q": "119.50"})
    amazon.create_answer = None
    gift_send.settle_open(NOW + 30 * MINUTE)
    order = stored(db)

    out = gift_send.send_again(
        order["id"], {"version": order["version"], "shown_fee_cents": 845}, BEN, NOW + 40 * MINUTE
    )

    line = stored(db)["items"][0]
    assert out["sent"] and (line["price_cents"], line["price_typed"]) == (11950, True)


def test_a_refused_second_send_keeps_the_gift_locked(db: SendDb, amazon: FakeAmazon) -> None:
    order = unclear_gift(db, amazon)
    amazon.create_answer = refused(400, "InvalidInput", "bad")

    out = gift_send.send_again(
        order["id"], {"version": order["version"], "shown_fee_cents": 845}, BEN, NOW + 40 * MINUTE
    )

    assert out["order"]["locked"] and len(db.held()) == 1


def test_the_number_holding_other_items_at_amazon_needs_a_person(
    db: SendDb, amazon: FakeAmazon
) -> None:
    amazon.take("RBP-GIFT-20261216-01", {"OTHER": 2})

    out = send(round_with_quilt(db))

    assert stored(db)["state"] == "problem" and "Seller Central" in out["message"]
    assert not out["sent"] and round_row(db)["gift_sent_on"] is None


def test_stopping_before_the_order_left_frees_it_after_thirty_minutes(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stopped(*args: Any) -> None:
        raise RuntimeError("the server restarted")

    monkeypatch.setattr(gift_amazon, "stock_now", stopped)
    with pytest.raises(RuntimeError):
        send(round_with_quilt(db))
    calls = len(amazon.calls)

    gift_send.settle_open(NOW + 30 * MINUTE)

    assert stored(db)["state"] == "not_sent" and not gifts.may_be_at_amazon(stored(db))
    assert db.held() == [] and len(amazon.calls) == calls  # Amazon is not asked: nothing was sent


# ------------------------------------------------------------------------- refusals and the address
def test_a_clear_refusal_is_shown_but_its_text_is_never_stored_or_logged(
    db: SendDb, amazon: FakeAmazon, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    amazon.create_answer = refused(400, "InvalidInput", "bad address 1 Sample Street Exampleville")

    out = send(round_with_quilt(db))

    assert "1 Sample Street" in out["message"]  # the sender typed it and has to correct it
    assert stored(db)["reason"] == "Amazon refused it (InvalidInput)"
    assert not out["order"]["locked"] and db.held() == []
    everything = json.dumps(db.tables, default=str) + caplog.text
    assert not [w for w in PRIVATE_WORDS if w in everything]


def test_while_held_the_address_is_unreadable(db: SendDb, amazon: FakeAmazon) -> None:
    unclear_gift(db, amazon)

    held = json.dumps(db.held())
    assert not [w for w in PRIVATE_WORDS if w in held]


def test_a_held_address_older_than_thirty_days_is_refused_even_before_the_clean_up(
    db: SendDb, amazon: FakeAmazon
) -> None:
    order = unclear_gift(db, amazon)

    with pytest.raises(InputError, match="too old"):
        gift_send.send_again(
            order["id"],
            {"version": order["version"], "shown_fee_cents": 845},
            BEN,
            NOW + timedelta(days=30, seconds=1),
        )
    assert len(amazon.creates) == 1


def test_the_clean_up_deletes_old_and_unneeded_addresses_with_every_switch_off(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    unclear_gift(db, amazon)
    monkeypatch.delenv("INSTAGRAM_GIFT_ORDERS")
    monkeypatch.setattr(gift_jobs, "_cleaned_on", None)
    gift_jobs.run_round(NOW + timedelta(days=29))
    assert len(db.held()) == 1

    gift_jobs.run_round(NOW + timedelta(days=30, minutes=1))
    assert db.held() == []


def test_the_clean_up_deletes_an_address_left_behind_by_a_sent_gift(
    db: SendDb, amazon: FakeAmazon
) -> None:
    send(round_with_quilt(db))
    gdata.hold(stored(db)["id"], "left-behind", NOW.isoformat())

    assert gift_send.clean_held(NOW) == 1 and db.held() == []


def test_the_job_does_nothing_loud_before_the_sql_is_run(
    db: SendDb, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    db.missing = (gdata.HELD, gdata.GIFT)
    monkeypatch.setattr(gift_jobs, "_cleaned_on", None)

    gift_jobs.run_round(NOW)

    assert caplog.records == []


# -------------------------------------------------------------------------------------- cancelling
def cancel(order: dict[str, Any], now: datetime = NOW) -> dict[str, Any]:
    return gift_send.cancel(order["id"], {"version": order["version"]}, BEN, now)


def test_cancelling_asks_amazon_and_takes_back_the_round_date(
    db: SendDb, amazon: FakeAmazon
) -> None:
    send(round_with_quilt(db))

    out = cancel(stored(db))

    assert out["order"]["state"] == "cancelled" and amazon.cancels == ["RBP-GIFT-20261216-01"]
    assert round_row(db)["gift_sent_on"] is None


def test_a_cancel_amazon_has_not_confirmed_is_not_called_cancelled(
    db: SendDb, amazon: FakeAmazon
) -> None:
    amazon.cancels_at_once = False
    send(round_with_quilt(db))
    assert cancel(stored(db))["order"]["state"] == "cancelling"
    assert round_row(db)["gift_sent_on"] == "2026-12-16"

    amazon.orders["RBP-GIFT-20261216-01"]["status"] = "Cancelled"
    gift_send.settle_open(NOW + 5 * MINUTE)

    assert stored(db)["state"] == "cancelled" and round_row(db)["gift_sent_on"] is None


def test_a_cancel_that_came_too_late_goes_back_to_with_amazon(
    db: SendDb, amazon: FakeAmazon
) -> None:
    amazon.cancels_at_once = False
    send(round_with_quilt(db))
    cancel(stored(db))
    amazon.orders["RBP-GIFT-20261216-01"]["status"] = "Processing"

    gift_send.settle_open(NOW + 5 * MINUTE)

    assert stored(db)["state"] == "with_amazon" and "Too late" in stored(db)["reason"]


@pytest.mark.parametrize("status", ["Processing", "Complete"])
def test_a_gift_being_packed_cannot_be_cancelled(
    db: SendDb, amazon: FakeAmazon, status: str
) -> None:
    send(round_with_quilt(db))
    amazon.orders["RBP-GIFT-20261216-01"]["status"] = status

    with pytest.raises(InputError, match="too late"):
        cancel(stored(db))
    assert amazon.cancels == [] and stored(db)["state"] == "with_amazon"


def test_cancelling_still_works_with_sending_switched_off(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    send(round_with_quilt(db))
    monkeypatch.delenv("INSTAGRAM_GIFT_SEND")

    assert cancel(stored(db))["order"]["state"] == "cancelled"


def test_cancelling_keeps_a_date_somebody_changed_since(db: SendDb, amazon: FakeAmazon) -> None:
    send(round_with_quilt(db))
    date_stages(round_row(db), gift_sent="2026-12-15")

    cancel(stored(db))

    assert round_row(db)["gift_sent_on"] == "2026-12-15"


def test_cancelling_the_first_of_two_gifts_leaves_the_second_ones_date(
    db: SendDb, amazon: FakeAmazon
) -> None:
    r = round_with_quilt(db)
    send(r)
    send(r, now=NOW + timedelta(days=1), seen_gifts=["RBP-GIFT-20261216-01"])
    first = min(db.orders(), key=lambda o: o["order_ref"])

    cancel(first)

    assert round_row(db)["gift_sent_on"] == "2026-12-17"


def test_an_unclear_gift_amazon_does_not_have_cannot_just_be_dropped(
    db: SendDb, amazon: FakeAmazon
) -> None:
    order = unclear_gift(db, amazon)
    with pytest.raises(InputError, match="may still arrive"):
        cancel(order, NOW + timedelta(days=29))

    out = cancel(order, NOW + timedelta(days=30))

    assert out["order"]["state"] == "cancelled" and db.held() == []


def test_cancelling_a_not_sent_gift_never_asks_amazon(db: SendDb, amazon: FakeAmazon) -> None:
    amazon.stock["IQ-Q"] = 0
    send(round_with_quilt(db))
    calls = len(amazon.calls)

    assert cancel(stored(db))["order"]["state"] == "cancelled"
    assert len(amazon.calls) == calls


def test_a_cancel_amazon_never_answered_is_asked_again_by_the_check(
    db: SendDb, amazon: FakeAmazon
) -> None:
    send(round_with_quilt(db))
    amazon.cancel_answer = httpx.Response(503)
    assert cancel(stored(db))["order"]["state"] == "cancelling"
    amazon.cancel_answer = None

    gift_send.settle_open(NOW + 5 * MINUTE)

    assert amazon.orders["RBP-GIFT-20261216-01"]["status"] == "Cancelled"
    assert stored(db)["state"] == "cancelled" and round_row(db)["gift_sent_on"] is None


def test_a_cancel_that_worked_although_the_second_try_was_refused_is_cancelled(
    db: SendDb, amazon: FakeAmazon
) -> None:
    send(round_with_quilt(db))
    amazon.cancel_answer = refused(400, "InvalidInput", "already cancelled")
    order = stored(db)
    real = amazon._cancel

    def first_try_took_effect(number: str) -> httpx.Response:
        amazon.orders[number]["status"] = "Cancelled"
        return real(number)

    amazon._cancel = first_try_took_effect  # type: ignore[method-assign]

    assert cancel(order)["order"]["state"] == "cancelled"
    assert round_row(db)["gift_sent_on"] is None


def test_a_cancel_amazon_refuses_leaves_the_gift_with_amazon(
    db: SendDb, amazon: FakeAmazon
) -> None:
    send(round_with_quilt(db))
    amazon.cancel_answer = refused(403, "Unauthorized", "no")

    with pytest.raises(InputError, match="was not cancelled"):
        cancel(stored(db))
    assert stored(db)["state"] == "with_amazon" and round_row(db)["gift_sent_on"] == "2026-12-16"


# --------------------------------------------------------------------- late orders and second gifts
def test_an_order_that_turns_up_late_is_found_by_the_check(db: SendDb, amazon: FakeAmazon) -> None:
    order = unclear_gift(db, amazon)
    amazon.take(order["order_ref"], {"IQ-Q": 1})

    gift_send.settle_open(NOW + timedelta(hours=2))

    assert stored(db)["state"] == "with_amazon" and db.held() == []
    assert round_row(db)["gift_sent_on"] == "2026-12-16"


def test_cancelling_a_late_order_being_packed_records_that_amazon_has_it(
    db: SendDb, amazon: FakeAmazon
) -> None:
    order = unclear_gift(db, amazon)
    amazon.take(order["order_ref"], {"IQ-Q": 1}, "Processing")

    with pytest.raises(InputError, match="too late"):
        cancel(order)
    assert stored(db)["state"] == "with_amazon"


def test_two_people_cannot_each_send_the_round_a_gift_unseen(
    db: SendDb, amazon: FakeAmazon
) -> None:
    r = round_with_quilt(db)
    send(r)
    body = gift_body(r, shown_fee_cents=845)

    out = gift_send.send_gift(body, BEN, NOW)
    assert out["other_gifts"] == ["RBP-GIFT-20261216-01"] and out["order"]["state"] == "not_sent"
    assert "RBP-GIFT-20261216-01" in out["message"] and len(amazon.creates) == 1

    assert gift_send.send_gift({**body, "seen_gifts": out["other_gifts"]}, BEN, NOW)["sent"]
    assert len(amazon.creates) == 2


def test_of_two_sends_at_the_same_moment_one_at_most_goes(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = round_with_quilt(db)
    others: list[dict[str, Any]] = []
    real = gdata.live_orders_of_rounds

    def meanwhile(ids: list[str]) -> list[dict[str, Any]]:
        read = real(ids)
        if not others:
            others.append({})
            others.append(send(r, by=BEN))
        return read

    monkeypatch.setattr(gdata, "live_orders_of_rounds", meanwhile)
    send(r)

    assert not others[1]["sent"] and len(amazon.creates) == 1


def test_when_other_gifts_cannot_be_read_the_gift_can_be_sent_again_at_once(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(ids: list[str]) -> list[dict[str, Any]]:
        raise SupabaseError("error", "down")

    with monkeypatch.context() as m:
        m.setattr(gdata, "live_orders_of_rounds", down)
        with pytest.raises(SupabaseError):
            send(round_with_quilt(db))
    assert stored(db)["state"] == "not_sent" and amazon.creates == []


@pytest.mark.parametrize(
    ("status", "state"),
    [("Cancelled", "cancelled"), ("Unfulfillable", "problem"), ("Invalid", "problem")],
)
def test_a_late_order_amazon_will_not_ship_is_not_called_sent(
    db: SendDb, amazon: FakeAmazon, status: str, state: str
) -> None:
    order = unclear_gift(db, amazon)
    amazon.take(order["order_ref"], {"IQ-Q": 1}, status)

    gift_send.settle_open(NOW + timedelta(hours=1))

    assert stored(db)["state"] == state and round_row(db)["gift_sent_on"] is None
    assert db.held() == []


def test_an_unclear_gift_counts_as_an_earlier_one(db: SendDb, amazon: FakeAmazon) -> None:
    order = unclear_gift(db, amazon)
    r = round_row(db)

    assert gift_service.gift_choices(r["id"])["earlier"] == [order["order_ref"]]
    assert not send(r)["sent"]


def test_send_again_also_names_a_gift_sent_meanwhile(db: SendDb, amazon: FakeAmazon) -> None:
    first = unclear_gift(db, amazon)
    send(round_row(db), seen_gifts=[first["order_ref"]])
    sent = len(amazon.creates)

    out = gift_send.send_again(
        first["id"], {"version": first["version"], "shown_fee_cents": 845}, BEN, NOW + 40 * MINUTE
    )

    assert out["other_gifts"] == ["RBP-GIFT-20261216-02"] and out["order"]["locked"]
    assert len(amazon.creates) == sent


def test_a_restart_after_amazon_took_the_gift_still_dates_the_round(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stopped(*args: Any) -> None:
        raise RuntimeError("the server restarted")

    with monkeypatch.context() as m:
        m.setattr(gift_send, "_date_round", stopped)
        with pytest.raises(RuntimeError):
            send(round_with_quilt(db))
    assert round_row(db)["gift_sent_on"] is None

    gift_send.settle_open(NOW + 5 * MINUTE)

    assert round_row(db)["gift_sent_on"] == "2026-12-16"
    lines = [h for h in db.tables["ig_history"] if h["change"].get("sent")]
    gift_send.settle_open(NOW + 10 * MINUTE)
    assert len(lines) == len([h for h in db.tables["ig_history"] if h["change"].get("sent")]) == 1


def test_an_unclear_gift_that_cannot_be_sent_again_can_be_dropped_after_a_day(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    order = unclear_gift(db, amazon)
    monkeypatch.setenv("GIFT_ADDRESS_KEY", Fernet.generate_key().decode())
    with pytest.raises(InputError, match="again tomorrow"):
        cancel(order, NOW + timedelta(hours=23))

    assert cancel(order, NOW + timedelta(days=1))["order"]["state"] == "cancelled"


def test_a_second_fault_never_carries_amazons_text_into_a_traceback(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    amazon.create_answer = refused(400, "InvalidInput", "bad address 1 Sample Street")

    def broken(*args: Any, **kw: Any) -> None:
        raise KeyError("unexpected")

    monkeypatch.setattr(gift_send, "_not_sent", broken)
    with pytest.raises(KeyError) as e:
        send(round_with_quilt(db))
    assert "Sample Street" not in "".join(traceback.format_exception(e.value))


# ------------------------------------------------------------------------------ Forget, list, money
def forget(db: SendDb) -> None:
    row = db.tables["ig_creator"][0]
    creator_service.forget_creator(
        row["id"], {"version": row["version"], "handle": row["handle"]}, ALICE, NOW
    )


def test_forget_waits_for_a_gift_not_settled_with_amazon(db: SendDb, amazon: FakeAmazon) -> None:
    unclear_gift(db, amazon)

    with pytest.raises(InputError, match="not settled with Amazon"):
        forget(db)
    assert len(db.held()) == 1 and len(db.tables["ig_creator"]) == 1


def test_a_view_person_sees_the_gifts_without_any_money(db: SendDb, amazon: FakeAmazon) -> None:
    send(round_with_quilt(db))

    hidden = sales.without_money(gift_service.gift_orders_page("all", 0))["orders"][0]

    assert hidden["shown_state"] == "with_amazon" and hidden["units"] == 1
    assert [hidden[k] for k in ("fee_cents", "value_cents", "worth_cents")] == [None] * 3
    assert hidden["items"][0]["price_cents"] is None


def test_the_form_names_earlier_gifts_of_the_round(db: SendDb, amazon: FakeAmazon) -> None:
    r = round_with_quilt(db)
    send(r)

    assert gift_service.gift_choices(r["id"])["earlier"] == ["RBP-GIFT-20261216-01"]


def test_an_answer_from_the_send_route_and_its_audit_line_hold_no_address(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines: list[Any] = []
    monkeypatch.setattr(api, "require_perm", lambda request, perm: {"email": ALICE})
    monkeypatch.setattr(api, "audit", lambda *a, **k: lines.append((a, k)))
    monkeypatch.setattr(api, "_now", lambda: NOW)
    body = gift_body(round_with_quilt(db), shown_fee_cents=845)

    out = api.send_gift(None, body)  # type: ignore[arg-type]

    text = json.dumps([out, lines], default=str)
    assert "RBP-GIFT-20261216-01" in text
    assert not [w for w in PRIVATE_WORDS if w in text]


def test_with_asking_amazon_off_the_new_routes_are_closed(
    db: SendDb, amazon: FakeAmazon, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api, "require_perm", lambda request, perm: {"email": ALICE})
    monkeypatch.delenv("INSTAGRAM_GIFT_AMAZON")
    for call in (lambda: api.gift_stock(None, ""), lambda: api.gift_speeds(None, {})):  # type: ignore[arg-type]
        with pytest.raises(HttpError) as e:
            call()
        assert e.value.status == 404
    assert amazon.calls == []


def test_test_orders_stop_once_gifts_are_real(db: SendDb) -> None:
    with pytest.raises(InputError, match="sent for real now"):
        gift_service.create_gift_order(gift_body(round_with_quilt(db)), ALICE, NOW)


# --------------------------------------------------------------------------------- asking Amazon
def test_compare_speeds_gives_fee_and_arrival_per_speed_and_saves_nothing(
    db: SendDb, amazon: FakeAmazon
) -> None:
    out = gift_send.speeds_for_gift(gift_body(round_with_quilt(db)))

    assert [(s["speed"], s["fee_cents"]) for s in out["speeds"]] == [
        ("Standard", 845),
        ("Expedited", 1410),
        ("Priority", 2200),
    ]
    assert out["prices"] == {"IQ-Q": {"price_cents": 12999, "currency": "USD"}}
    assert db.orders() == [] and amazon.creates == []


def test_stock_that_cannot_be_read_falls_back_quietly(
    db: SendDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(amazon_sp, "amazon_login", lambda code: None)
    monkeypatch.setattr(gift_amazon, "amazon_login", lambda code: None)

    out = gift_send.stock_for_round(round_with_quilt(db)["id"])

    assert out["stock"] is None and "no Amazon login" in out["why"]


@pytest.mark.parametrize(
    ("fees", "cents"),
    [
        ([("USD", "8.45"), ("USD", "1.005")], 946),
        ([], None),
        ([("USD", "8.45"), ("CAD", "1")], None),
        ([("USD", "NaN")], None),
        ([("USD", "0")], 0),
    ],
)
def test_fees_are_added_and_rounded_once_and_a_doubtful_fee_is_no_fee(
    fees: list[tuple[str, str]], cents: int | None
) -> None:
    rows = [{"amount": {"currencyCode": c, "value": v}} for c, v in fees]
    assert gift_amazon._fee(rows)[0] == cents


# ------------------------------------------------------------------------------- the shown state
def parcel(**changes: Any) -> dict[str, Any]:
    return {"order_status": "PROCESSING", "tracking_number": None, **changes}


@pytest.mark.parametrize(
    ("parcels", "shown"),
    [
        ([], "with_amazon"),
        ([parcel()], "with_amazon"),
        ([parcel(tracking_number="TBA1")], "shipped"),
        ([parcel(tracking_number="TBA1", tracking_status="DELAYED")], "shipped"),
        ([parcel(order_status="COMPLETE", tracking_status="DELIVERED")], "delivered"),
        (
            [
                parcel(order_status="COMPLETE", tracking_status="DELIVERED"),
                parcel(order_status="COMPLETE", tracking_number="TBA2"),
            ],
            "shipped",
        ),
        ([parcel(order_status="COMPLETE", tracking_status="UNDELIVERABLE")], "problem"),
        ([parcel(order_status="UNFULFILLABLE")], "problem"),
        ([parcel(order_status="COMPLETEPARTIALLED")], "problem"),
        ([parcel(order_status="CANCELLED")], "cancelled"),
    ],
)
def test_the_state_moves_on_with_amazons_parcels(parcels: list[dict[str, Any]], shown: str) -> None:
    assert gifts.shown_state({"state": "with_amazon"}, parcels) == shown

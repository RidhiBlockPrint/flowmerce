"""Gifts in Shipping (modules/instagram/gift_shipping.py; the /api/shipping/gifts and /find routes):
the Gift items list and the order search, against an in-memory database. The rule guarded here: a
gift is never lost from its own list while it is on its way, and no price or address ever reaches
Shipping. Made-up data; no network."""

from __future__ import annotations

import json
import logging
from typing import Any
from unittest import mock

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from tests.unit.instagram.test_gift_send import SendDb, db  # noqa: F401
from tests.unit.instagram.test_gift_service import round_with_quilt

from flowmerce.modules.instagram import gift_data as gdata
from flowmerce.modules.instagram import gift_shipping
from flowmerce.modules.instagram.gift_shipping import find_gifts, gift_items_page
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping import api, board
from flowmerce.modules.shipping.supabase import SupabaseError

SENT = "2026-12-20T05:00:00+00:00"


def gift(
    db: SendDb,  # noqa: F811
    n: int,
    *parcels: dict[str, Any],
    brand: str = "ridhi",
    **changes: Any,
) -> str:
    """A real gift with Amazon, with what the view says of its parcels; its number."""
    code = "RBP" if brand == "ridhi" else "CPC"
    r = round_with_quilt(db, brand, f"home.{brand}.{n}")
    row = {
        "id": f"gift-{brand}-{n}",
        "store_id": next(c for c in db.tables["ig_collab"] if c["id"] == r["id"])["store_id"],
        "order_ref": f"{code}-GIFT-20261220-{n:02d}",
        "collab_id": r["id"],
        "mode": "live",
        "state": "with_amazon",
        "items": [{"product": "Indigo Quilt", "size": "Queen", "quantity": 1, "price_cents": 9900}],
        "reason": None,
        "fee_cents": 845,
        "accepted_at": SENT,
        "created_at": f"2026-12-20T05:{n // 60:02d}:{n % 60:02d}+00:00",
        **changes,
    }
    db.tables.setdefault(gdata.GIFT, []).append(row)
    for i, p in enumerate(parcels):
        db.tables.setdefault(gdata.PARCEL, []).append(
            {"order_id": row["id"], "order_status": "PROCESSING", "package_number": i, **p}
        )
    return str(row["order_ref"])


def moving(number: str, **changes: Any) -> dict[str, Any]:
    return {"tracking_number": number, "carrier_code": "USPS", "shipped_at": SENT, **changes}


ARRIVED = {"order_status": "COMPLETE", "tracking_status": "DELIVERED", "delivered_at": SENT}


def numbers(brand: str = "all", typed: str = "", page: int = 0) -> list[str]:
    return [g["number"] for g in gift_items_page(brand, typed, page)["gifts"]]


# --------------------------------------------------------------------------------------- the list
def test_a_gift_is_listed_until_it_is_delivered_or_cancelled(db: SendDb) -> None:  # noqa: F811
    waiting = gift(db, 1)
    shipped = gift(db, 2, moving("9400A"))
    gift(db, 3, moving("9400B", **ARRIVED))
    gift(db, 4, state="cancelled")
    may_still_come = gift(db, 9, state="cancelling")
    gift(db, 5, {"order_status": "CANCELLED"})
    gift(db, 6, state="checking", accepted_at=None)
    gift(db, 7, state="not_sent", accepted_at=None)
    gift(db, 8, mode="test", state="test")

    assert numbers() == [waiting, shipped, may_still_come]


def test_two_parcels_with_one_delivered_stay_on_the_list(db: SendDb) -> None:  # noqa: F811
    one_left = moving("9400C", order_status="COMPLETE")
    number = gift(db, 1, moving("9400B", **ARRIVED), one_left)

    [shown] = gift_items_page("all", "", 0)["gifts"]

    assert (shown["number"], shown["state"]) == (number, "shipped")
    assert [bool(p["delivered_at"]) for p in shown["parcels"]] == [True, False]


def test_a_parcel_sent_without_a_tracking_number_is_shown(db: SendDb) -> None:  # noqa: F811
    gift(db, 1, {"shipped_at": SENT, "carrier_code": "UPS", "last_scan_at": SENT}, {})

    [shown] = gift_items_page("all", "", 0)["gifts"]

    assert shown["state"] == "shipped"
    [parcel] = shown["parcels"]
    assert (parcel["carrier"], parcel["tracking_number"], parcel["url"]) == ("UPS", "", "")


def test_problems_come_first_then_the_gift_sent_longest_ago(db: SendDb) -> None:  # noqa: F811
    newer = gift(db, 1, accepted_at="2026-12-21T05:00:00+00:00")
    older = gift(db, 2, accepted_at="2026-12-19T05:00:00+00:00")
    lost = gift(db, 3, moving("9400A", tracking_status="UNDELIVERABLE"))

    assert numbers() == [lost, older, newer]


def test_each_brand_sees_its_own_gifts_and_all_sees_both(db: SendDb) -> None:  # noqa: F811
    ridhi, cpc = gift(db, 1), gift(db, 1, brand="cpc")

    assert (numbers("ridhi"), numbers("cpc")) == ([ridhi], [cpc])
    assert sorted(numbers("all")) == sorted([ridhi, cpc])


def test_the_list_holds_what_shipping_needs_and_no_money_or_address(db: SendDb) -> None:  # noqa: F811
    number = gift(db, 1, moving("9400A", tracking_status="IN_TRANSIT", last_scan_at=SENT))

    [shown] = gift_items_page("ridhi", "", 0)["gifts"]

    assert (shown["number"], shown["brand"], shown["handle"]) == (number, "ridhi", "home.ridhi.1")
    assert shown["items"] == [{"product": "Indigo Quilt", "size": "Queen", "quantity": 1}]
    [parcel] = shown["parcels"]
    assert (parcel["carrier"], parcel["tracking_number"]) == ("USPS", "9400A")
    assert (parcel["status"], parcel["last_scan_at"]) == ("in transit", SENT)
    assert not [w for w in ("cents", "fee", "address", "worth") if w in json.dumps(shown)]


def test_the_list_comes_fifteen_to_a_page_and_a_page_past_the_end_is_the_last(
    db: SendDb,  # noqa: F811
) -> None:
    for n in range(16):
        gift(db, n)

    first, last, past = (gift_items_page("all", "", p) for p in (0, 1, 9))

    assert (len(first["gifts"]), len(last["gifts"]), first["total"]) == (15, 1, 16)
    assert past["page"] == 1 and past["gifts"] == last["gifts"]


def test_an_empty_list_reads_no_parcels(db: SendDb) -> None:  # noqa: F811
    assert gift_items_page("all", "", 0)["gifts"] == []
    assert ("GET", gdata.PARCEL) not in db.calls


def test_no_row_is_cut_when_the_database_answers_in_pages(
    db: SendDb,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gdata, "PAGE_ROWS", 2)
    for n in range(5):
        gift(db, n, moving(f"9400{n}"))

    shown = gift_items_page("all", "", 0)["gifts"]

    assert len(shown) == 5
    assert all(g["parcels"] for g in shown)


# ------------------------------------------------------------------------------------- the search
@pytest.mark.parametrize("typed", ["20261220-01", "rbp gift", "9400 a", "9400A"])
def test_a_gift_is_found_by_its_number_or_its_tracking(db: SendDb, typed: str) -> None:  # noqa: F811
    number = gift(db, 1, moving("9400A"))
    gift(db, 2, moving("1Z77"), brand="cpc")

    assert numbers(typed=typed) == [number]
    assert [g["number"] for g in find_gifts("all", typed, 5)] == [number]


def test_the_order_search_finds_a_delivered_gift_but_says_it_is_not_listed(
    db: SendDb,  # noqa: F811
) -> None:
    gift(db, 1, moving("9400B", **ARRIVED))

    [found] = find_gifts("all", "9400B", 5)

    assert (found["state"], found["listed"]) == ("delivered", False)


def test_the_order_search_never_finds_a_test_order(db: SendDb) -> None:  # noqa: F811
    gift(db, 1, mode="test", state="test", accepted_at=None)

    assert find_gifts("all", "gift", 5) == []


def test_the_order_search_gives_the_newest_gifts_first(db: SendDb) -> None:  # noqa: F811
    made = [gift(db, n) for n in range(4)]

    assert [g["number"] for g in find_gifts("all", "gift", 2)] == [made[3], made[2]]


# ------------------------------------------------------------------------------------- the routes
@pytest.fixture
def shipping(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Shipping's routes for an admin, with an empty customer board and the order search on."""
    monkeypatch.setenv("SHIPPING_ORDER_JOURNEY", "on")
    found = [{"order": "#R9", "brand": "ridhi", "where": "Shipping", "placedAt": None}]
    monkeypatch.setattr(api, "_dataset", lambda brand, refresh=False: None)
    monkeypatch.setattr(board, "envelope", lambda ds, **more: more)
    monkeypatch.setattr(board, "find_orders", lambda ds, q: found)
    app = FastAPI()

    @app.middleware("http")
    async def admin(request: Request, call_next: Any) -> Any:
        request.state.user = {"id": 1, "email": "a@b", "name": "Asha", "role": "admin"}
        return await call_next(request)

    @app.exception_handler(HttpError)
    async def refused(request: Request, e: Exception) -> Any:
        from fastapi.responses import JSONResponse

        assert isinstance(e, HttpError)
        return JSONResponse({"error": e.message}, status_code=e.status)

    app.include_router(api.shipping)
    return TestClient(app)


def test_the_gifts_route_answers_the_list(db: SendDb, shipping: TestClient) -> None:  # noqa: F811
    number = gift(db, 1)

    page = shipping.get("/api/shipping/gifts?brand=ridhi").json()

    assert page["enabled"] is True
    assert [g["number"] for g in page["gifts"]] == [number]
    assert shipping.get("/api/shipping/gifts?brand=other").status_code == 400


def test_the_search_answers_gifts_apart_from_customers_orders(
    db: SendDb,  # noqa: F811
    shipping: TestClient,
) -> None:
    number = gift(db, 1)

    answer = shipping.get("/api/shipping/find?q=gift").json()

    assert [o["order"] for o in answer["orders"]] == ["#R9"]
    assert [g["number"] for g in answer["gifts"]] == [number]


@pytest.mark.parametrize("typed", ["", "gi", "g-i-!"])
def test_a_short_search_reads_no_gifts(db: SendDb, shipping: TestClient, typed: str) -> None:  # noqa: F811
    db.calls.clear()

    assert shipping.get("/api/shipping/find", params={"q": typed}).json()["gifts"] == []
    assert db.calls == []


def test_switched_off_no_gift_is_read_or_shown(
    db: SendDb,  # noqa: F811
    shipping: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gift(db, 1)
    monkeypatch.setenv("INSTAGRAM_GIFT_AMAZON", "off")
    db.calls.clear()

    assert shipping.get("/api/shipping/gifts").json()["enabled"] is False
    assert shipping.get("/api/shipping/find?q=gift").json()["gifts"] == []
    assert db.calls == []


def test_a_failed_read_is_an_error_on_the_list_and_keeps_the_customers_orders_in_the_search(
    db: SendDb,  # noqa: F811
    shipping: TestClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    gift(db, 1)
    db.missing = (gdata.PARCEL,)  # the gifts are there, their tracking cannot be read

    assert shipping.get("/api/shipping/gifts").status_code >= 500
    with caplog.at_level(logging.WARNING):
        answer = shipping.get("/api/shipping/find?q=gift").json()

    assert [o["order"] for o in answer["orders"]] == ["#R9"]
    assert answer["gifts"] is None
    assert "gifts not searched" in caplog.text


def test_a_read_that_never_answers_is_not_an_empty_list() -> None:
    lost = mock.Mock(side_effect=SupabaseError("unreachable", "no answer"))
    with mock.patch.object(gift_shipping.gdata, "real_gifts", lost):
        with pytest.raises(SupabaseError):
            gift_items_page("all", "", 0)

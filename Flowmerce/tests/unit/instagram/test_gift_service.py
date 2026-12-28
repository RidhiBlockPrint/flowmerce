"""Instagram > Gift orders, TEST ONLY (modules/instagram/gift_service.py, gift_data.py and the
routes in api.py) against an in-memory PostgREST: the order number on the store's own date, the
same click saved twice, a number taken meanwhile, the address and note never stored or logged, the
round left as it was (decision M1) with one history line, rounds that cannot get a gift, sizes and
Amazon stock, cancelling, the handle search, the list, the switch and the audit line. Made-up data;
no network."""

from __future__ import annotations

import fnmatch
import json
import logging
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from tests.unit.instagram.test_creator_work import (
    CreatorDb,
    add_creator,
    change_creator,
    change_round,
    date_stages,
    start_round,
)
from tests.unit.instagram.test_service import ALICE, BEN, CFG, CPC, NOW, RIDHI

from flowmerce.modules.instagram import api, checks, creator_frame, data, gift_service, service
from flowmerce.modules.instagram import gift_data as gdata
from flowmerce.modules.instagram.config import set_instagram_client
from flowmerce.modules.seo import section_access as sa
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

# A made-up address and note (no real person or place): the tests look for these words everywhere.
ADDRESS = {
    "name": "Testa Gifting",
    "line1": "1 Sample Street",
    "city": "Exampleville",
    "state": "NY",
    "zip": "10001",
    "phone": "212 555 0100",
}
NOTE = "Dear Testa, enjoy the quilt"
PRIVATE_WORDS = ("Testa", "Sample Street", "Exampleville", "10001", "555 0100", "enjoy the quilt")


class GiftDb(CreatorDb):
    """The creator fake, also knowing the gift-order table (a repeated id or order number refused,
    409), the stock view, like./not.in./quoted in. filters and filters on a round's creator."""

    FILTERED = (
        *CreatorDb.FILTERED,
        "order_ref",
        "collab_id",
        "creator.handle",
        "creator.do_not_work",
    )

    def __call__(self, request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        if request.method == "POST" and table == gdata.GIFT and table not in self.missing:
            return self._insert_gift(json.loads(request.content))
        return super().__call__(request)

    def _insert_gift(self, body: dict[str, Any]) -> httpx.Response:
        rows = self.tables.setdefault(gdata.GIFT, [])
        if any(r["id"] == body["id"] or r["order_ref"] == body["order_ref"] for r in rows):
            return httpx.Response(409, json={"code": "23505", "message": "duplicate"})
        made = f"2026-12-17T04:30:{len(rows):02d}+00:00"
        rows.append(
            {"version": 1, "cancelled_by": None, "cancelled_at": None, "created_at": made, **body}
        )
        self.calls.append(("POST", gdata.GIFT))
        return httpx.Response(201)

    def _holds(self, row: dict[str, Any], key: str, value: str) -> bool:
        op, _, wanted = value.partition(".")
        if key.startswith("creator."):
            creator = self.creator(row.get("creator_id") or "") or {}
            return super()._holds(creator, key.split(".", 1)[1], value)
        if op == "like":
            return fnmatch.fnmatchcase(str(row.get(key) or ""), wanted)
        if value.startswith("not.in."):
            return str(row.get(key)) not in value[len("not.in.") :].strip("()").split(",")
        if op == "in" and wanted.startswith('("'):
            return str(row.get(key)) in [w.strip('"') for w in wanted.strip("()").split(",")]
        return super()._holds(row, key, value)

    def _page(self, rows: list[dict[str, Any]], params: Any, request: httpx.Request) -> Any:
        """Sorted by the first column the read asks for (created_at.desc,id.desc → created_at)."""
        first = [(k, v.split(",")[0]) if k == "order" else (k, v) for k, v in params]
        return super()._page(rows, first, request)

    def _shaped(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        if table != gdata.GIFT:
            return super()._shaped(table, row)
        r = next((c for c in self.tables.get("ig_collab", []) if c["id"] == row["collab_id"]), None)
        creator = self.creator(r["creator_id"]) if r and r.get("creator_id") else None
        collab = {
            "round": r["round"],
            "creator": {"handle": creator["handle"]} if creator else None,
        }
        if r and "ig_collab(stages)" in self.select:
            collab = {"stages": r["stages"]}
        return {**row, "collab": collab if r else None}

    def orders(self) -> list[dict[str, Any]]:
        return self.tables.get(gdata.GIFT, [])


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> Iterator[GiftDb]:
    monkeypatch.setattr(checks, "confirmed_for", lambda brand: frozenset())
    monkeypatch.setattr(creator_frame, "confirmed_for", lambda brand: frozenset())
    fake = GiftDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


def at_amazon(db: GiftDb, store: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """One size of the Indigo Quilt in the stock view, with Amazon stock."""
    row = {
        "store_id": store["id"],
        "handle": "indigo-quilt",
        "product_title": "Indigo Quilt",
        "variant_id": "v-queen",
        "size": "Queen",
        "sku": "IQ-Q",
        "seller_sku": "IQ-Q",
        "fulfillable": 4,
        "as_of": "2026-12-16T18:00:00+00:00",
        **changes,
    }
    db.tables.setdefault(gdata.STOCK, []).append(row)
    return row


def round_with_quilt(
    db: GiftDb, brand: str = "ridhi", handle: str = "linen.home"
) -> dict[str, Any]:
    """An agreed round whose Prints sent hold the Indigo Quilt, stocked at Amazon."""
    store = RIDHI if brand == "ridhi" else CPC
    if not any(r["store_id"] == store["id"] for r in db.tables.get(gdata.STOCK, [])):
        at_amazon(db, store)
    c = add_creator(handle=handle)
    r = start_round(c, brand)
    r = change_round(r, products=[{"id": "indigo-quilt", "title": "Indigo Quilt"}])
    return date_stages(r, agreed="2026-12-10")


def gift_body(r: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """What the page sends for one Queen Indigo Quilt to a made-up address."""
    return {
        "id": str(uuid.uuid4()),
        "collab_id": r["id"],
        "items": [{"variant_id": "v-queen", "seller_sku": "IQ-Q", "quantity": 1}],
        "speed": "Standard",
        "note": NOTE,
        "address": dict(ADDRESS),
        **changes,
    }


def make_gift(r: dict[str, Any], now: datetime = NOW, **changes: Any) -> dict[str, Any]:
    return gift_service.create_gift_order(gift_body(r, **changes), ALICE, now)["order"]


# ------------------------------------------------------------------------------- the order number
def test_a_ridhi_order_takes_new_yorks_date_while_utc_is_already_the_next_day(db: GiftDb) -> None:
    # NOW is 17 Dec 04:30 UTC: still 16 Dec, 23:30 in New York.
    order = make_gift(round_with_quilt(db))

    assert order["order_ref"] == "RBP-GIFT-20261216-01"
    assert order["state"] == "test" and order["mode"] == "test"
    assert order["handle"] == "linen.home" and order["round"] == 1


def test_the_days_second_order_counts_on_and_the_next_day_starts_again(db: GiftDb) -> None:
    r = round_with_quilt(db)
    make_gift(r)

    assert make_gift(r)["order_ref"] == "RBP-GIFT-20261216-02"
    next_day = datetime(2026, 12, 17, 6, 0, tzinfo=UTC)  # 01:00 in New York
    assert make_gift(r, now=next_day)["order_ref"] == "RBP-GIFT-20261217-01"


def test_each_store_counts_its_own_orders(db: GiftDb) -> None:
    make_gift(round_with_quilt(db))

    cpc = make_gift(round_with_quilt(db, "cpc", handle="cotton.nook"))

    assert cpc["order_ref"] == "CPC-GIFT-20261216-01"


def test_a_number_taken_meanwhile_takes_the_next(
    db: GiftDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = round_with_quilt(db)
    make_gift(r)
    real = gdata.refs_starting
    reads = iter([[]])  # the first read misses the order just made by someone else
    monkeypatch.setattr(gdata, "refs_starting", lambda prefix: next(reads, None) or real(prefix))

    assert make_gift(r)["order_ref"] == "RBP-GIFT-20261216-02"


def test_three_numbers_taken_in_a_row_fail_loudly_naming_the_store(
    db: GiftDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = round_with_quilt(db)
    make_gift(r)
    monkeypatch.setattr(gdata, "refs_starting", lambda prefix: [])

    with pytest.raises(SupabaseError, match="RBP: another gift order took the next number"):
        make_gift(r)
    assert len(db.orders()) == 1


def test_the_number_never_holds_the_creators_handle(db: GiftDb) -> None:
    order = make_gift(round_with_quilt(db))

    assert "linen" not in order["order_ref"].lower()


# --------------------------------------------------------------------------- saving and the round
def test_the_same_click_saved_twice_makes_one_order_and_one_history_line(db: GiftDb) -> None:
    r = round_with_quilt(db)
    body = gift_body(r)
    gift_service.create_gift_order(body, ALICE, NOW)

    again = gift_service.create_gift_order(body, ALICE, NOW)["order"]

    assert len(db.orders()) == 1 and again["id"] == body["id"]
    assert [h["change"] for h in db.lines(r["id"]) if "gift_order" in h["change"]] == [
        {"gift_order": "RBP-GIFT-20261216-01", "test": True}
    ]


def test_two_saves_of_one_order_that_cross_write_one_history_line(
    db: GiftDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Two tabs press Make test order together: both find no order yet; the second save then hits
    # the first one's id and must return it without a second history line.
    r = round_with_quilt(db)
    body = gift_body(r)
    gift_service.create_gift_order(body, ALICE, NOW)
    real = gdata.gift_order
    reads = iter([None])
    monkeypatch.setattr(gdata, "gift_order", lambda order_id: next(reads, real(order_id)))

    again = gift_service.create_gift_order(body, ALICE, NOW)

    assert len(db.orders()) == 1 and again["order"]["id"] == body["id"]
    assert "history_written" not in again
    assert len([h for h in db.lines(r["id"]) if "gift_order" in h["change"]]) == 1


def test_a_test_order_leaves_the_rounds_stages_and_gift_sent_untouched(db: GiftDb) -> None:
    r = round_with_quilt(db)

    make_gift(r)

    after = db.round(r["id"])
    assert after["stages"] == r["stages"] and after["stage"] == "agreed"
    assert after["gift_sent_on"] is None and after["version"] == r["version"]


def test_the_order_keeps_the_seller_sku_speed_and_who_made_it(db: GiftDb) -> None:
    order = make_gift(round_with_quilt(db), speed="Expedited")

    stored = db.orders()[0]
    assert stored["items"][0]["seller_sku"] == "IQ-Q" and stored["items"][0]["quantity"] == 1
    assert stored["speed"] == "Expedited" and stored["created_by"] == ALICE
    assert stored["checked"] is True and order["units"] == 1


def test_the_address_and_note_are_never_stored_in_any_table(db: GiftDb) -> None:
    make_gift(round_with_quilt(db))

    everything = json.dumps(db.tables)
    assert not [w for w in PRIVATE_WORDS if w in everything]
    assert not ({"address", "note", "name", "zip"} & set(db.orders()[0]))


def test_the_address_and_note_never_reach_the_log(
    db: GiftDb, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    caplog.set_level(logging.DEBUG)
    r = round_with_quilt(db)

    def history_fails(*args: Any, **kwargs: Any) -> None:
        raise SupabaseError("connection_failed", "history write failed")

    monkeypatch.setattr(data, "add_history", history_fails)  # so the service logs
    caplog.clear()  # setting up the creator logs its handle; the gift order must not

    answer = gift_service.create_gift_order(gift_body(r), ALICE, NOW)

    assert answer["history_written"] is False and len(db.orders()) == 1
    assert "RBP-GIFT-20261216-01" in caplog.text
    assert not [w for w in (*PRIVATE_WORDS, "linen.home") if w in caplog.text]


def test_a_bad_address_is_refused_before_anything_is_saved(db: GiftDb) -> None:
    r = round_with_quilt(db)

    with pytest.raises(service.InputError, match="ZIP code") as e:
        make_gift(r, address={**ADDRESS, "zip": "1000"})

    assert "1000" not in str(e.value) and "Testa" not in str(e.value)
    assert db.orders() == []


def test_a_missing_note_is_refused(db: GiftDb) -> None:
    with pytest.raises(service.InputError, match="packing slip"):
        make_gift(round_with_quilt(db), note="")


# ------------------------------------------------------------------- rounds that cannot get a gift
def test_an_archived_round_is_refused_naming_the_round(db: GiftDb) -> None:
    r = change_round(round_with_quilt(db), archived=True)

    with pytest.raises(service.InputError, match="Round 1 with @linen.home: .* archived"):
        make_gift(r)


def test_a_closed_round_is_refused(db: GiftDb) -> None:
    r = date_stages(round_with_quilt(db), closed="2026-12-15")

    with pytest.raises(service.InputError, match="has ended"):
        make_gift(r)


def test_a_round_whose_creator_is_do_not_work_with_is_refused(db: GiftDb) -> None:
    r = round_with_quilt(db)
    c = db.creator(r["creator_id"])
    assert c is not None
    change_creator({**c}, do_not_work=True, do_not_work_reason="Asked for a fee")

    with pytest.raises(service.InputError, match="Do not work with"):
        make_gift(r)


def test_a_round_whose_creator_was_forgotten_is_refused(db: GiftDb) -> None:
    r = round_with_quilt(db)
    db.round(r["id"])["creator_id"] = None

    with pytest.raises(service.InputError, match="forgotten"):
        make_gift(r)


def test_a_round_still_shortlisted_can_get_a_gift(db: GiftDb) -> None:
    c = add_creator()
    r = change_round(start_round(c), products=[{"id": "indigo-quilt", "title": "Indigo Quilt"}])
    at_amazon(db, RIDHI)

    assert make_gift(r)["state"] == "test"


# ------------------------------------------------------------------------------ sizes and stock
def test_each_size_comes_once_per_amazon_seller_sku_with_its_date(db: GiftDb) -> None:
    r = round_with_quilt(db)
    at_amazon(db, RIDHI, seller_sku="IQ-Q-OLD", fulfillable=0)
    at_amazon(
        db,
        RIDHI,
        variant_id="v-king",
        size="King",
        sku="IQ-K",
        seller_sku=None,
        fulfillable=None,
        as_of=None,
    )

    choices = gift_service.gift_choices(r["id"])["choices"]

    assert sorted((c["size"], c["seller_sku"] or "", c["at_amazon"]) for c in choices) == [
        ("King", "", False),
        ("Queen", "IQ-Q", True),
        ("Queen", "IQ-Q-OLD", True),
    ]
    queen = next(c for c in choices if c["seller_sku"] == "IQ-Q")
    assert queen["as_of"] == "2026-12-16T18:00:00+00:00"


def test_a_print_no_longer_in_the_store_is_shown_as_gone(db: GiftDb) -> None:
    r = round_with_quilt(db)
    r = change_round(r, products=[*r["products"], {"id": "old-runner", "title": "Old Runner"}])

    choices = gift_service.gift_choices(r["id"])["choices"]

    assert {"handle": "old-runner", "product_title": "Old Runner", "gone": True} in choices


def test_stock_of_the_other_brand_is_never_offered(db: GiftDb) -> None:
    at_amazon(db, CPC, seller_sku="CPC-IQ-Q")
    r = round_with_quilt(db)

    skus = {c["seller_sku"] for c in gift_service.gift_choices(r["id"])["choices"]}

    assert skus == {"IQ-Q"}
    with pytest.raises(service.InputError, match="not at Amazon"):
        make_gift(r, items=[{"variant_id": "v-queen", "seller_sku": "CPC-IQ-Q", "quantity": 1}])


def test_more_than_amazon_holds_is_refused(db: GiftDb) -> None:
    r = round_with_quilt(db)
    db.tables[gdata.STOCK][0]["fulfillable"] = 2
    three = [{"variant_id": "v-queen", "seller_sku": "IQ-Q", "quantity": 3}]

    with pytest.raises(service.InputError, match="Amazon has 2 of Queen"):
        make_gift(r, items=three)


def test_choices_for_a_round_that_cannot_get_a_gift_say_why(db: GiftDb) -> None:
    r = change_round(round_with_quilt(db), archived=True)

    with pytest.raises(service.InputError, match="archived"):
        gift_service.gift_choices(r["id"])


# ------------------------------------------------------------------------------------ cancelling
def test_cancelling_marks_the_order_and_adds_a_history_line(db: GiftDb) -> None:
    r = round_with_quilt(db)
    order = make_gift(r)

    done = gift_service.cancel_gift_order(order["id"], {"version": order["version"]}, BEN)["order"]

    assert done["state"] == "cancelled" and done["cancelled_by"] == BEN
    assert {"gift_order": order["order_ref"], "cancelled": True} in [
        h["change"] for h in db.lines(r["id"])
    ]


def test_cancelling_twice_changes_nothing_more(db: GiftDb) -> None:
    r = round_with_quilt(db)
    order = make_gift(r)
    gift_service.cancel_gift_order(order["id"], {"version": 1}, BEN)
    lines = len(db.lines(r["id"]))

    again = gift_service.cancel_gift_order(order["id"], {"version": 1}, ALICE)["order"]

    assert again["cancelled_by"] == BEN and len(db.lines(r["id"])) == lines


def test_cancelling_from_an_older_copy_is_refused_naming_the_order(db: GiftDb) -> None:
    order = make_gift(round_with_quilt(db))
    db.orders()[0]["version"] = 2  # someone else changed it meanwhile

    with pytest.raises(SupabaseError, match="RBP-GIFT-20261216-01"):
        gift_service.cancel_gift_order(order["id"], {"version": 1}, BEN)


# ------------------------------------------------------------------------- the list and search
def test_the_list_shows_15_orders_a_page_newest_first(db: GiftDb) -> None:
    r = round_with_quilt(db)
    for _ in range(16):
        make_gift(r)

    first = gift_service.gift_orders_page("ridhi", 0)
    second = gift_service.gift_orders_page("all", 1)

    assert len(first["orders"]) == 15 and first["total"] == 16 and first["page_size"] == 15
    assert first["orders"][0]["order_ref"] == "RBP-GIFT-20261216-16"
    assert [o["order_ref"] for o in second["orders"]] == ["RBP-GIFT-20261216-01"]
    assert first["test_mode"] is True and first["max_each"] == 3


def test_the_list_of_one_brand_leaves_the_other_out(db: GiftDb) -> None:
    make_gift(round_with_quilt(db))
    make_gift(round_with_quilt(db, "cpc", handle="cotton.nook"))

    assert [o["brand"] for o in gift_service.gift_orders_page("cpc", 0)["orders"]] == ["cpc"]
    assert gift_service.gift_orders_page("all", 0)["total"] == 2


def test_the_search_finds_open_rounds_by_part_of_the_handle(db: GiftDb) -> None:
    open_one = round_with_quilt(db)
    ended = date_stages(round_with_quilt(db, handle="linen.loft"), declined="2026-12-12")
    round_with_quilt(db, "cpc", handle="linen.cpc")

    found = gift_service.rounds_for_gift("ridhi", "@LINEN")["rounds"]

    assert [x["id"] for x in found] == [open_one["id"]]
    assert ended["stage"] == "declined"
    assert found[0]["handle"] == "linen.home" and found[0]["stage"] == "Agreed"


@pytest.mark.parametrize("typed", ["", "a", "@", "linen home", "x" * 31])
def test_the_search_needs_two_handle_letters(db: GiftDb, typed: str) -> None:
    with pytest.raises(service.InputError, match="at least 2 letters"):
        gift_service.rounds_for_gift("ridhi", typed)


# ------------------------------------------------------------------------- switch, table, audit
def test_the_routes_answer_switched_off_while_the_switch_is_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")
    monkeypatch.setenv("INSTAGRAM_GIFT_ORDERS", "")

    with pytest.raises(HttpError, match="INSTAGRAM_GIFT_ORDERS") as e:
        api._gift_call(lambda: "never")

    assert e.value.status == 404


def test_view_only_on_instagram_can_list_gift_orders_but_not_make_or_cancel_one() -> None:
    def person(role: str, level: str) -> dict[str, Any]:
        row = {"section_levels": {"instagram": level}}
        return {"role": role, "levels": sa.levels_from_access_row(row, role)}

    reader, full = person("viewer", "view"), person("editor", "full")
    make, cancel = "/api/instagram/gift-orders", "/api/instagram/gift-orders/1/cancel"

    assert sa.refusal(reader, "GET", make) is None
    assert sa.refusal(reader, "POST", make) is not None
    assert sa.refusal(reader, "POST", cancel) is not None
    assert sa.refusal(full, "POST", make) is None and sa.refusal(full, "POST", cancel) is None


def test_the_switch_needs_creator_work_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "")
    monkeypatch.setenv("INSTAGRAM_GIFT_ORDERS", "on")

    with pytest.raises(HttpError, match="INSTAGRAM_CREATOR_WORK"):
        api._gift_call(lambda: "never")


def test_a_missing_table_names_its_sql_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")
    monkeypatch.setenv("INSTAGRAM_GIFT_ORDERS", "on")

    def missing() -> None:
        raise SupabaseError("schema_missing", "no table")

    with pytest.raises(HttpError, match="instagram_gift_orders.sql") as e:
        api._gift_call(missing)

    assert e.value.status == 503


def test_the_audit_line_holds_the_order_number_only(
    db: GiftDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")
    monkeypatch.setenv("INSTAGRAM_GIFT_ORDERS", "on")
    lines: list[tuple[Any, ...]] = []
    monkeypatch.setattr(api, "require_perm", lambda request, perm: {"email": ALICE})
    monkeypatch.setattr(api, "audit", lambda *a, **k: lines.append((*a, *k.values())))
    r = round_with_quilt(db)

    out = api.create_gift_order(None, gift_body(r))  # type: ignore[arg-type]

    assert lines and lines[0][-1] == out["order"]["order_ref"]
    assert not [w for w in (*PRIVATE_WORDS, "linen.home") if w in json.dumps(lines, default=str)]

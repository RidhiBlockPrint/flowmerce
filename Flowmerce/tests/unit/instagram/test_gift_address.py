"""A creator's private address link (modules/instagram/gift_address.py) against an in-memory
database. The rules every test guards: a link works once, for its round, for 14 days; every bad link
looks the same; and an address is never readable, logged or kept too long. Made-up data; no network,
no Amazon keys."""

from __future__ import annotations

import json
import logging
import traceback
from datetime import datetime, timedelta
from typing import Any

import httpx
import pytest
from cryptography.fernet import Fernet
from tests.unit.instagram.test_gift_send import FakeAmazon, SendDb, amazon, db, send  # noqa: F401
from tests.unit.instagram.test_gift_service import (
    ADDRESS,
    PRIVATE_WORDS,
    gift_body,
    round_with_quilt,
)
from tests.unit.instagram.test_service import ALICE, NOW

from flowmerce.modules.instagram import (
    collab_service,
    creator_service,
    gift_address,
    gift_amazon,
    gift_jobs,
    gift_send,
)
from flowmerce.modules.instagram import gift_data as gdata
from flowmerce.modules.instagram.gift_address import LinkClosedError
from flowmerce.modules.instagram.service import InputError

SECOND = timedelta(seconds=1)
DAY = timedelta(days=1)


class LinkDb(SendDb):
    """The gift fake with instagram_gift_address.sql run: one link per round."""

    FILTERED = (*SendDb.FILTERED, "fingerprint", "used_at", "expires_at", "created_at")

    def __call__(self, request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        if request.method == "POST" and table == gdata.ADDRESS and table not in self.missing:
            row = json.loads(request.content)
            if any(r["collab_id"] == row["collab_id"] for r in self.links()):
                return httpx.Response(409, json={"code": "23505", "message": "duplicate"})
            self.tables.setdefault(table, []).append(row)
            return httpx.Response(201)
        return super().__call__(request)

    def _holds(self, row: dict[str, Any], key: str, value: str) -> bool:
        op, _, wanted = value.partition(".")
        if key in ("used_at", "expires_at", "created_at") and op in ("gt", "lt", "lte"):
            if row.get(key) is None:
                return False
            have, limit = datetime.fromisoformat(row[key]), datetime.fromisoformat(wanted)
            return {"gt": have > limit, "lt": have < limit, "lte": have <= limit}[op]
        if value == "is.null":
            return row.get(key) is None
        return super()._holds(row, key, value)

    def links(self) -> list[dict[str, Any]]:
        return self.tables.get(gdata.ADDRESS, [])


@pytest.fixture
def links(db: SendDb, monkeypatch: pytest.MonkeyPatch) -> LinkDb:  # noqa: F811
    """The same fake database, now with address links switched on."""
    monkeypatch.setenv("INSTAGRAM_GIFT_ADDRESS_LINK", "on")
    db.__class__ = LinkDb
    assert isinstance(db, LinkDb)
    return db


def new_link(r: dict[str, Any], now: datetime = NOW, **more: Any) -> str:
    out = gift_address.make_link({"collab_id": r["id"], **more}, ALICE, now)
    return str(out["secret"])


def closed(secret: Any, now: datetime = NOW) -> None:
    """The link neither opens nor takes an address."""
    with pytest.raises(LinkClosedError):
        gift_address.brand_of_link(secret, now)
    with pytest.raises(LinkClosedError):
        gift_address.receive(secret, ADDRESS, now)


def state(r: dict[str, Any], now: datetime = NOW) -> str:
    view = gift_address.link_view(r["id"], now)
    assert view is not None and "address" not in view
    return str(view["state"])


# ------------------------------------------------------------------------------------ the whole way
def test_a_creators_address_fills_the_gift_form_and_the_link_stops(links: LinkDb) -> None:
    r = round_with_quilt(links)
    secret = new_link(r)
    assert state(r) == "waiting"
    assert gift_address.brand_of_link(secret, NOW) == "Ridhi Block Print"

    gift_address.receive(secret, ADDRESS, NOW)

    received = gift_address.received_for(r["id"], NOW)
    assert received is not None and received["state"] == "received"
    assert received["address"]["line1"] == ADDRESS["line1"]
    assert state(r) == "received"
    closed(secret)


def test_neither_the_secret_nor_the_address_can_be_read_in_the_database(links: LinkDb) -> None:
    r = round_with_quilt(links)
    secret = new_link(r)
    gift_address.receive(secret, ADDRESS, NOW)

    kept = json.dumps([links.links(), links.tables["ig_history"]])
    assert secret not in kept
    assert not [w for w in PRIVATE_WORDS if w in kept]


# ------------------------------------------------------------------------------- links that fail
@pytest.mark.parametrize("secret", ["", None, 7, ["a"], "short", "x" * 43, "x" * 5000, "../" * 15])
def test_a_wrong_link_is_closed(links: LinkDb, secret: Any) -> None:
    new_link(round_with_quilt(links))
    closed(secret)


def test_a_link_works_until_the_exact_moment_it_runs_out(links: LinkDb) -> None:
    r = round_with_quilt(links)
    secret = new_link(r)
    end = NOW + 14 * DAY
    assert gift_address.brand_of_link(secret, end - SECOND)
    closed(secret, end)
    assert state(r, end - SECOND) == "waiting" and state(r, end) == "expired"


def test_a_new_link_stops_the_earlier_one(links: LinkDb) -> None:
    r = round_with_quilt(links)
    first = new_link(r)
    second = new_link(r)
    closed(first)
    assert gift_address.brand_of_link(second, NOW)


def test_a_received_address_is_replaced_only_when_the_person_said_so(links: LinkDb) -> None:
    r = round_with_quilt(links)
    gift_address.receive(new_link(r), ADDRESS, NOW)
    with pytest.raises(InputError, match="address has just arrived"):
        new_link(r)
    assert state(r) == "received"

    new_link(r, replace_received=True)
    assert state(r) == "waiting" and links.links()[0]["secret"] is None


def test_of_two_sends_at_once_one_is_kept(links: LinkDb, monkeypatch: pytest.MonkeyPatch) -> None:
    r = round_with_quilt(links)
    secret = new_link(r)
    real, first = gdata.fill_address_link, {**ADDRESS, "city": "Firstville"}

    def someone_was_quicker(*args: Any) -> bool:
        monkeypatch.setattr(gdata, "fill_address_link", real)
        gift_address.receive(secret, first, NOW)
        return real(*args)

    monkeypatch.setattr(gdata, "fill_address_link", someone_was_quicker)
    with pytest.raises(LinkClosedError):
        gift_address.receive(secret, ADDRESS, NOW)
    received = gift_address.received_for(r["id"], NOW)
    assert received is not None and received["address"]["city"] == "Firstville"


@pytest.mark.parametrize("change", ["archived", "closed", "do_not_work"])
def test_a_link_stops_when_its_round_can_get_no_gift(links: LinkDb, change: str) -> None:
    r = round_with_quilt(links)
    secret = new_link(r)
    row = links.tables["ig_collab"][0]
    if change == "archived":
        row["archived"] = True
    elif change == "closed":
        row["stage"] = "closed"
    else:
        links.tables["ig_creator"][0]["do_not_work"] = True
    closed(secret)
    with pytest.raises(InputError):
        new_link(r)


def test_a_field_that_is_not_right_is_named_never_repeated_and_the_link_stays_open(
    links: LinkDb,
) -> None:
    secret = new_link(round_with_quilt(links))
    with pytest.raises(InputError) as refused:
        gift_address.receive(secret, {**ADDRESS, "zip": "SECRET-ZIP"}, NOW)
    assert "ZIP code" in str(refused.value) and "SECRET-ZIP" not in str(refused.value)
    gift_address.receive(secret, ADDRESS, NOW)


@pytest.mark.parametrize("field", ["name", "line2", "phone"])
def test_half_a_character_is_refused_by_field(links: LinkDb, field: str) -> None:
    secret = new_link(round_with_quilt(links))
    with pytest.raises(InputError, match="did not arrive properly"):
        gift_address.receive(secret, {**ADDRESS, field: "\ud800x"}, NOW)
    gift_address.receive(secret, {**ADDRESS, "name": "Zoë 🌿 Testa"}, NOW)


# ------------------------------------------------------------------------------------ deleting
def test_the_address_goes_when_amazon_has_the_gift(
    links: LinkDb,
    amazon: FakeAmazon,  # noqa: F811
) -> None:
    r = round_with_quilt(links)
    gift_address.receive(new_link(r, NOW - DAY), ADDRESS, NOW - DAY)
    assert send(r)["sent"]
    assert links.links() == []


def test_the_address_goes_too_when_amazon_has_the_order_but_cannot_ship_it_all(
    links: LinkDb,
    amazon: FakeAmazon,  # noqa: F811
) -> None:
    r = round_with_quilt(links)
    gift_address.receive(new_link(r, NOW - DAY), ADDRESS, NOW - DAY)
    amazon.create_answer = httpx.ReadTimeout("lost")
    send(r)
    amazon.take(links.orders()[0]["order_ref"], {"IQ-Q": 1}, status="Unfulfillable")
    gift_send.settle_open(NOW + timedelta(minutes=30))
    assert links.orders()[0]["state"] == "problem" and links.links() == []


def test_the_address_stays_when_the_gift_was_not_sent(
    links: LinkDb,
    amazon: FakeAmazon,  # noqa: F811
) -> None:
    r = round_with_quilt(links)
    gift_address.receive(new_link(r, NOW - DAY), ADDRESS, NOW - DAY)
    amazon.stock["IQ-Q"] = 0
    gift_send.send_gift(gift_body(r, shown_fee_cents=845), ALICE, NOW)
    assert state(r) == "received"


def test_the_daily_clean_up_deletes_what_a_failed_delete_left(
    links: LinkDb,
    amazon: FakeAmazon,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = round_with_quilt(links)
    gift_address.receive(new_link(r, NOW - DAY), ADDRESS, NOW - DAY)
    with monkeypatch.context() as m:
        m.setattr(gdata, "drop_address_link_made_before", lambda *a: None)
        send(r)
    assert state(r) == "received"
    assert gift_address.clean(NOW) == 1 and links.links() == []


def test_a_link_for_the_next_gift_stays_after_an_earlier_gift(
    links: LinkDb,
    amazon: FakeAmazon,  # noqa: F811
) -> None:
    r = round_with_quilt(links)
    send(r)
    new_link(r, NOW + DAY)
    assert gift_address.clean(NOW + DAY) == 0
    assert state(r, NOW + DAY) == "waiting"


def test_an_address_goes_within_30_days_with_amazon_and_the_switches_off(
    links: LinkDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = round_with_quilt(links)
    gift_address.receive(new_link(r), ADDRESS, NOW)
    monkeypatch.setattr(gift_amazon, "store_amazon", lambda code: pytest.fail("Amazon was asked"))
    for name in ("GIFT_ADDRESS_LINK", "GIFT_AMAZON", "GIFT_SEND"):
        monkeypatch.setenv(f"INSTAGRAM_{name}", "off")
    monkeypatch.setattr(gift_jobs, "_cleaned_on", None)

    assert gift_address.clean(NOW + 29 * DAY) == 0
    gift_jobs.run_round(NOW + 29 * DAY + SECOND)  # a day early: the page says within 30 days
    assert links.links() == []


def test_past_30_days_the_address_is_refused_even_before_the_clean_up(links: LinkDb) -> None:
    r = round_with_quilt(links)
    gift_address.receive(new_link(r), ADDRESS, NOW)
    late = gift_address.received_for(r["id"], NOW + 30 * DAY + 61 * SECOND)
    assert late is not None and late["state"] == "unreadable" and "address" not in late


def test_an_unused_link_that_ran_out_is_deleted(links: LinkDb) -> None:
    new_link(round_with_quilt(links))
    assert gift_address.clean(NOW + 14 * DAY - SECOND) == 0
    assert gift_address.clean(NOW + 14 * DAY) == 1 and links.links() == []


def test_forget_deletes_the_link_and_the_address(links: LinkDb) -> None:
    r = round_with_quilt(links)
    secret = new_link(r)
    gift_address.receive(secret, ADDRESS, NOW)
    creator = links.tables["ig_creator"][0]
    creator_service.forget_creator(creator["id"], {"handle": creator["handle"]}, ALICE, NOW)
    assert links.links() == []


def test_without_the_table_nothing_breaks(links: LinkDb) -> None:
    r = round_with_quilt(links)
    links.missing = (gdata.ADDRESS,)
    assert gift_address.link_view(r["id"], NOW) == {"state": "no_table"}
    gift_address.forget([r["id"]])
    page = collab_service.collab_page(r["id"], NOW)
    assert page["address_link"] == {"state": "no_table"}


# -------------------------------------------------------------------------------- keys and leaks
@pytest.mark.parametrize("key", [Fernet.generate_key().decode(), "", "not-a-key"])
def test_without_its_own_key_the_address_is_unreadable_and_the_log_says_so(
    links: LinkDb, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, key: str
) -> None:
    r = round_with_quilt(links)
    gift_address.receive(new_link(r), ADDRESS, NOW)
    monkeypatch.setenv("GIFT_ADDRESS_KEY", key)
    read = gift_address.received_for(r["id"], NOW)
    assert read is not None and read["state"] == "unreadable" and "address" not in read
    assert "was not read" in caplog.text


@pytest.mark.parametrize("key", ["", "not-a-key"])
def test_no_link_is_made_without_a_key(
    links: LinkDb, monkeypatch: pytest.MonkeyPatch, key: str
) -> None:
    r = round_with_quilt(links)
    monkeypatch.setenv("GIFT_ADDRESS_KEY", key)
    with pytest.raises(InputError, match="GIFT_ADDRESS_KEY"):
        new_link(r)
    assert links.links() == []


def test_switched_off_no_link_is_made_or_shown(
    links: LinkDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = round_with_quilt(links)
    new_link(r)
    monkeypatch.setenv("INSTAGRAM_GIFT_ADDRESS_LINK", "off")
    with pytest.raises(InputError, match="switched off"):
        new_link(r)
    assert gift_address.link_view(r["id"], NOW) is None
    assert gift_address.received_for(r["id"], NOW) is None


def test_a_database_failure_while_saving_shows_no_address(
    links: LinkDb, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    secret = new_link(round_with_quilt(links))
    links.failing = (gdata.ADDRESS,)
    with pytest.raises(Exception) as failure:  # noqa: PT011 - whatever it is, it must not leak
        gift_address.receive(secret, ADDRESS, NOW)
    said = caplog.text + "".join(traceback.format_exception(failure.value))
    assert secret not in said and not [w for w in PRIVATE_WORDS if w in said]

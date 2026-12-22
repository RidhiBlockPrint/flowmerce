"""A creator's private address link through the real HTTP stack: hosted, only the frontend's own
gate may make its two calls, nothing next to them opens, and no answer, log line or audit line holds
an address or a secret. The database is a stand-in; made-up data; no network."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from tests.fixtures.accounts import FRONTEND, INTERNAL, H
from tests.fixtures.seo import local_client, remote_client
from tests.unit.instagram.test_gift_address import LinkDb, links, new_link  # noqa: F401
from tests.unit.instagram.test_gift_send import db  # noqa: F401
from tests.unit.instagram.test_gift_service import ADDRESS, PRIVATE_WORDS, round_with_quilt

from flowmerce.modules.instagram import gift_address, gift_address_api
from flowmerce.modules.seo import auth
from flowmerce.modules.seo.app import create_app
from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.db import all_rows
from flowmerce.modules.shipping.supabase import SupabaseError

SEND, CHECK = "/api/gift-address", "/api/gift-address/check"
WRONG = "x" * 43


@pytest.fixture(scope="module")
def app() -> Any:
    return create_app()


@pytest.fixture(autouse=True)
def results_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests are about the address, whatever this computer's own .env switches on."""
    monkeypatch.setenv("INSTAGRAM_GIFT_RESULTS", "")


@pytest.fixture
def hosted(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(config, "hosted", True)
    monkeypatch.setattr(config, "internal_secret", INTERNAL)
    gift_address_api._bad_tries.clear()
    yield
    gift_address_api._bad_tries.clear()


@pytest.fixture
def secret(links: LinkDb) -> str:  # noqa: F811
    return new_link(round_with_quilt(links), datetime.now(UTC))


def post(app: Any, path: str, **body: Any) -> Any:
    return local_client(app).post(path, json={"network": "203.0.113.7", **body}, headers=FRONTEND)


def test_the_gate_checks_a_link_and_sends_an_address_without_a_session(
    app: Any, hosted: None, secret: str
) -> None:
    seen = post(app, CHECK, secret=secret)
    assert seen.status_code == 200
    assert set(seen.json()) == {"brand", "field_limits", "states"}  # nothing about the gift
    assert seen.json()["brand"] == "Ridhi Block Print"

    assert post(app, SEND, secret=secret, address=ADDRESS).json() == {"ok": True}
    assert post(app, SEND, secret=secret, address=ADDRESS).status_code == 404


@pytest.mark.parametrize("path", [SEND, CHECK])
def test_only_the_gate_itself_may_call(app: Any, hosted: None, secret: str, path: str) -> None:
    body = {"secret": secret, "address": ADDRESS}
    for headers in (H, {**H, "X-Flowmerce-Internal": "guess"}):
        assert local_client(app).post(path, json=body, headers=headers).status_code == 403
    assert remote_client(app).post(path, json=body, headers=FRONTEND).status_code == 403


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", SEND),
        ("PUT", SEND),
        ("GET", CHECK),
        ("POST", SEND + "/"),
        ("POST", CHECK + "/x"),
        ("POST", SEND + "es"),
        ("POST", "/api/instagram/gift-orders/address-link"),
        ("GET", "/api/instagram/gift-orders"),
    ],
)
def test_every_address_next_to_them_still_needs_a_session(
    app: Any, hosted: None, secret: str, method: str, path: str
) -> None:
    r = local_client(app).request(method, path, headers=FRONTEND)
    assert r.status_code == 401 and r.json()["code"] == "signed_out"


def test_every_bad_link_gets_the_same_answer_also_when_switched_off(
    app: Any, hosted: None, secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    post(app, SEND, secret=secret, address=ADDRESS)
    answers = [post(app, CHECK, secret=s) for s in (secret, WRONG, None, 5)]
    monkeypatch.setenv("INSTAGRAM_GIFT_ADDRESS_LINK", "off")
    answers.append(post(app, CHECK, secret=WRONG))
    assert {(a.status_code, a.text) for a in answers} == {(404, answers[0].text)}


def test_wrong_tries_are_limited_for_each_network_address(
    app: Any, hosted: None, secret: str
) -> None:
    tries = [post(app, CHECK, secret=WRONG).status_code for _ in range(11)]
    assert tries == [404] * 10 + [429]
    assert post(app, CHECK, secret=secret).status_code == 429
    assert post(app, CHECK, secret=secret, network="203.0.113.8").status_code == 200
    assert not [k for k in auth._failures if "203.0.113" in k]  # sign-in keeps its own count


def test_a_field_that_is_not_right_is_named_and_never_repeated(
    app: Any, hosted: None, secret: str
) -> None:
    r = post(app, SEND, secret=secret, address={**ADDRESS, "zip": "SECRET-ZIP"})
    assert r.status_code == 400 and "ZIP code" in r.json()["error"]
    assert "SECRET-ZIP" not in r.text


@pytest.mark.parametrize(
    "failure", [RuntimeError("1 Sample Street"), SupabaseError("down", "1 Sample Street")]
)
def test_a_failure_says_only_try_again_and_logs_no_address(
    app: Any,
    hosted: None,
    secret: str,
    failure: Exception,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def broken(*args: Any) -> None:
        raise failure

    monkeypatch.setattr(gift_address, "receive", broken)
    r = post(app, SEND, secret=secret, address=ADDRESS)
    assert r.status_code == 503 and r.json()["error"] == gift_address_api.UNAVAILABLE
    said = r.text + caplog.text + "".join(capsys.readouterr())
    assert type(failure).__name__ in caplog.text
    assert secret not in said and not [w for w in PRIVATE_WORDS if w in said]


def test_no_audit_line_holds_the_secret_or_the_address(
    app: Any,
    links: LinkDb,  # noqa: F811
) -> None:
    r = round_with_quilt(links)
    c = local_client(app)
    made = c.post("/api/instagram/gift-orders/address-link", json={"collab_id": r["id"]}, headers=H)
    assert made.status_code == 200
    secret = made.json()["secret"]
    assert c.post(SEND, json={"secret": secret, "address": ADDRESS}, headers=H).status_code == 200

    audit = json.dumps(all_rows("SELECT * FROM audit_log"), default=str)
    assert "instagram.gift_address_link" in audit
    assert secret not in audit and not [w for w in PRIVATE_WORDS if w in audit]


def test_the_received_address_is_given_only_to_a_person_who_may_send(
    app: Any,
    links: LinkDb,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    r = round_with_quilt(links)
    gift_address.receive(new_link(r, now), ADDRESS, now)
    choices = f"/api/instagram/gift-orders/choices?round={r['id']}"
    full = local_client(app).get(choices).json()
    assert full["address_link"]["address"]["line1"] == ADDRESS["line1"]

    monkeypatch.setattr("flowmerce.modules.instagram.api.refusal", lambda *a: "View only")
    looking = local_client(app).get(choices)
    assert "address_link" not in looking.json()
    assert not [w for w in PRIVATE_WORDS if w in looking.text]
    page = local_client(app).get(f"/api/instagram/creator-work/collabs/{r['id']}")
    assert page.json()["address_link"]["state"] == "received"
    assert not [w for w in PRIVATE_WORDS if w in page.text]


def test_the_gift_form_still_opens_when_the_servers_key_is_lost(
    app: Any,
    links: LinkDb,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    r = round_with_quilt(links)
    gift_address.receive(new_link(r, now), ADDRESS, now)
    monkeypatch.setenv("GIFT_ADDRESS_KEY", "")
    form = local_client(app).get(f"/api/instagram/gift-orders/choices?round={r['id']}")
    assert form.status_code == 200 and form.json()["address_link"]["state"] == "unreadable"

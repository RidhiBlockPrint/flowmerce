"""Hosted mode with Flowmerce's own sign-in (accounts.py): signing in, the pause, the owner key's
first sign-in, choosing a password, re-reads and what turns it on, through the real HTTP stack.

The table is played by `FakeAuthTable` (tests/fixtures/accounts.py). No test reaches the network.
"""

from datetime import UTC, datetime

import pytest
from tests.fixtures.accounts import FRONTEND, OWNER_KEY, age_checks, login, signed_in
from tests.fixtures.seo import PASSWORD, local_client

from flowmerce.modules.seo import accounts, auth
from flowmerce.modules.seo.app import create_app
from flowmerce.modules.seo.config import config, own_sign_in_on
from flowmerce.modules.seo.db import get

NEW = "a brand new password 42"


@pytest.fixture(scope="module")
def app():
    return create_app()


def shipping_desk(table):
    return table.role("Shipping desk", {"shipping": "full", "home": "view"})


# ---------------- what turns it on ----------------


def test_it_is_on_with_the_url_and_the_secret_key_on_the_hosted_copy_only(own_sign_in, monkeypatch):
    assert own_sign_in_on() and accounts.enabled()
    monkeypatch.setattr(config, "identity_secret_key", "")
    assert not own_sign_in_on()  # both are needed
    monkeypatch.setattr(config, "identity_secret_key", "sb_secret_test_key")
    monkeypatch.setattr(config, "identity_url", "")
    assert not own_sign_in_on()
    monkeypatch.setattr(config, "identity_url", "https://project.supabase.test")
    monkeypatch.setattr(config, "hosted", False)
    assert not own_sign_in_on()  # never on your own computer


def test_without_the_table_settings_the_owner_key_signs_in_as_before(app, own_sign_in, monkeypatch):
    monkeypatch.setattr(config, "identity_secret_key", "")
    before = len(own_sign_in.calls)
    me = signed_in(app, *OWNER_KEY).get("/api/auth/me").json()
    assert me["identity"] == "local" and me["access"] is None
    assert len(own_sign_in.calls) == before  # the table is not asked


# ---------------- signing in ----------------


def test_the_table_checks_the_password_and_gives_the_access(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner")
    own_sign_in.person("ravi@ridhi.test", access_role=shipping_desk(own_sign_in))
    owner = signed_in(app, "asha@ridhi.test").get("/api/auth/me").json()
    assert owner["identity"] == "flowmerce" and owner["user"]["roleLabel"] == "Owner"
    assert owner["access"]["role"] == "owner" and "users:manage" in owner["permissions"]
    member = signed_in(app, "ravi@ridhi.test").get("/api/auth/me").json()
    assert member["user"]["roleLabel"] == "Member" and member["access"]["sections"] == [
        "home",
        "shipping",
    ]
    assert member["access"]["hasPassword"] is True and "mustChangePassword" not in member["access"]


def test_every_call_to_the_table_uses_the_secret_key_and_names_the_person(app, own_sign_in):
    person = own_sign_in.person("asha@ridhi.test", "owner")
    signed_in(app, "asha@ridhi.test")
    changes = [c for c in own_sign_in.calls if c[0] == "PATCH"]
    assert changes and all(c[2] == person["id"] for c in changes)
    assert own_sign_in.by_email("asha@ridhi.test")["last_sign_in_at"]


def test_a_wrong_password_and_an_unknown_email_get_the_same_answer(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner")
    wrong, unknown = (
        login(app, "asha@ridhi.test", "not the password"),
        login(app, "nobody@ridhi.test", "whatever 123"),
    )
    assert wrong.status_code == unknown.status_code == 401
    assert (
        wrong.json()["error"] == unknown.json()["error"] == "That email and password do not match."
    )
    assert own_sign_in.by_email("asha@ridhi.test")["failed_sign_ins"] == 1


def test_the_eighth_wrong_password_pauses_the_account_in_the_table(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner", failed=7)
    assert login(app, "asha@ridhi.test", "not the password").status_code == 401
    row = own_sign_in.by_email("asha@ridhi.test")
    assert row["failed_sign_ins"] == 0 and row["locked_until"]
    auth._failures.clear()  # as after a restart: only the table remembers
    paused = login(app, "asha@ridhi.test")  # even the right password waits
    assert paused.status_code == 429 and paused.json()["code"] == "throttled"


def test_a_finished_pause_lets_the_right_password_in_and_clears_the_count(app, own_sign_in):
    own_sign_in.person(
        "asha@ridhi.test", "owner", failed=3, locked_until="2026-01-01T00:00:00+00:00"
    )
    assert login(app, "asha@ridhi.test").status_code == 200
    row = own_sign_in.by_email("asha@ridhi.test")
    assert (row["failed_sign_ins"], row["locked_until"]) == (0, None)


def test_a_count_changed_at_the_same_moment_is_read_again(own_sign_in):
    # This sign-in read a count of 2; another wrong password moved it to 3 in the meantime.
    person = dict(own_sign_in.person("asha@ridhi.test", "owner", failed=2))
    own_sign_in.by_email("asha@ridhi.test")["failed_sign_ins"] = 3
    accounts.count_wrong_password(person, datetime.now(UTC))
    assert own_sign_in.by_email("asha@ridhi.test")["failed_sign_ins"] == 4


def test_a_count_that_cannot_be_saved_is_still_a_wrong_password(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner")
    own_sign_in.refuse_writes = True
    r = login(app, "asha@ridhi.test", "not the password")
    assert r.status_code == 401
    assert auth._failures.get("asha@ridhi.test|203.0.113.7")  # the in-memory pause counted it


def test_no_password_yet_and_an_unknown_email_cost_a_password_check(own_sign_in, monkeypatch):
    checks = []
    monkeypatch.setattr(accounts, "_spend_a_check", lambda password: checks.append(password))
    own_sign_in.person("new@ridhi.test", "owner", password=None)
    for email in ("new@ridhi.test", "nobody@ridhi.test"):
        with pytest.raises(accounts.SignInRefusedError):
            accounts.check_password(email, "guess 123456", datetime.now(UTC))
    assert checks == ["guess 123456", "guess 123456"]


def test_switched_off_or_without_sections_is_refused_after_the_right_password(app, own_sign_in):
    own_sign_in.person("off@ridhi.test", "owner", active=False)
    own_sign_in.person("none@ridhi.test")
    for email in ("off@ridhi.test", "none@ridhi.test"):
        r = login(app, email)
        assert r.status_code == 403 and r.json()["code"] == "no_access"


def test_supabase_not_answering_says_try_again(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner")
    own_sign_in.down = True
    r = login(app, "asha@ridhi.test")
    assert r.status_code == 503 and "Try again" in r.json()["error"]


def test_a_busy_answer_is_tried_again(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner")
    own_sign_in.failures_left = 2
    assert login(app, "asha@ridhi.test").status_code == 200


# ---------------- the owner key ----------------


def test_the_owner_key_signs_in_as_the_oldest_owner_until_one_has_a_password(app, own_sign_in):
    first = own_sign_in.person("asha@ridhi.test", "owner", password=None, must_change=True)
    own_sign_in.person("second@ridhi.test", "owner", password=None, must_change=True)
    c = signed_in(app, *OWNER_KEY)
    me = c.get("/api/auth/me").json()
    assert me["user"]["email"] == first["email"]
    assert me["access"]["hasPassword"] is False
    assert c.get("/api/brands").status_code == 200  # nothing is held back until a password is set
    assert (
        c.post(
            "/api/auth/password", headers=FRONTEND, json={"current": "", "next": NEW}
        ).status_code
        == 200
    )
    retired = login(app, *OWNER_KEY)
    assert retired.status_code == 401 and retired.json()["code"] == "owner_key_retired"
    assert login(app, "asha@ridhi.test", NEW).status_code == 200


def test_the_owner_key_signs_nobody_in_before_any_owner_exists(app, own_sign_in):
    assert login(app, *OWNER_KEY).json()["code"] == "owner_key_retired"


def test_a_wrong_owner_key_is_a_wrong_password(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner", password=None)
    assert login(app, OWNER_KEY[0], "not-the-owner-key-0000").json()["code"] == "invalid"


# ---------------- choosing a password ----------------


def test_nobody_is_made_to_change_their_password_and_may_change_it_when_they_want(app, own_sign_in):
    # Owner, 12 Dec 2026: no forced change. The two people moved across on 12 Dec still carry the
    # old flag (must_change_password); it holds nothing back.
    own_sign_in.person("ravi@ridhi.test", access_role=shipping_desk(own_sign_in), must_change=True)
    c = signed_in(app, "ravi@ridhi.test")
    assert c.get("/api/brands").status_code == 200
    wrong = c.post(
        "/api/auth/password", headers=FRONTEND, json={"current": "not it at all", "next": NEW}
    )
    assert wrong.status_code == 400 and wrong.json()["code"] == "wrong_password"
    assert (
        c.post(
            "/api/auth/password", headers=FRONTEND, json={"current": PASSWORD, "next": NEW}
        ).status_code
        == 200
    )
    assert c.get("/api/brands").status_code == 200  # this session goes on, with the new password
    assert own_sign_in.by_email("ravi@ridhi.test")["must_change_password"] is False


def test_a_too_short_password_is_refused_before_anything_is_read(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner")
    c = signed_in(app, "asha@ridhi.test")
    before = len(own_sign_in.calls)
    r = c.post("/api/auth/password", headers=FRONTEND, json={"current": PASSWORD, "next": "short"})
    assert r.status_code == 400 and len(own_sign_in.calls) == before


def test_changing_the_password_signs_out_the_other_devices(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner")
    phone, laptop = signed_in(app, "asha@ridhi.test"), signed_in(app, "asha@ridhi.test")
    assert (
        laptop.post(
            "/api/auth/password", headers=FRONTEND, json={"current": PASSWORD, "next": NEW}
        ).status_code
        == 200
    )
    assert phone.get("/api/auth/me").status_code == 401
    assert laptop.get("/api/auth/me").status_code == 200


# ---------------- reading the person again ----------------


def test_a_password_reset_elsewhere_signs_the_session_out_at_the_next_read(app, own_sign_in):
    own_sign_in.person("ravi@ridhi.test", access_role=shipping_desk(own_sign_in))
    c = signed_in(app, "ravi@ridhi.test")
    own_sign_in.by_email("ravi@ridhi.test")["password_changed_at"] = "2026-12-12T09:00:00+00:00"
    assert c.get("/api/auth/me").status_code == 200  # within the minute: not read again yet
    age_checks()
    assert c.get("/api/auth/me").status_code == 401


def test_switching_someone_off_signs_them_out_at_the_next_read(app, own_sign_in):
    own_sign_in.person("ravi@ridhi.test", access_role=shipping_desk(own_sign_in))
    c = signed_in(app, "ravi@ridhi.test")
    own_sign_in.by_email("ravi@ridhi.test")["is_active"] = False
    age_checks()
    assert c.get("/api/auth/me").status_code == 401
    assert get("SELECT active FROM users WHERE email = 'ravi@ridhi.test'")["active"] == 0


def test_a_changed_role_applies_at_the_next_read(app, own_sign_in):
    person = own_sign_in.person("ravi@ridhi.test", access_role=shipping_desk(own_sign_in))
    c = signed_in(app, "ravi@ridhi.test")
    person["access_role_id"] = own_sign_in.role("SEO", {"seo": "full"})
    age_checks()
    assert c.get("/api/auth/me").json()["access"]["sections"] == ["seo"]


def test_supabase_down_keeps_the_last_access_for_15_minutes_then_signs_out(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner")
    c = signed_in(app, "asha@ridhi.test")
    own_sign_in.down = True
    age_checks()
    assert c.get("/api/auth/me").status_code == 200
    age_checks(accounts.OUTAGE_GRACE_SECONDS)
    assert c.get("/api/auth/me").status_code == 401


def test_an_outage_is_tried_once_a_minute_not_on_every_page(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner")
    c = signed_in(app, "asha@ridhi.test")
    own_sign_in.down = True
    age_checks()
    before = len(own_sign_in.calls)
    for _ in range(3):
        assert c.get("/api/auth/me").status_code == 200
    assert len(own_sign_in.calls) - before == 1  # one try, no retries, then a minute's wait


def test_signing_out_ends_the_session(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner")
    c = signed_in(app, "asha@ridhi.test")
    assert c.post("/api/auth/logout", headers=FRONTEND).status_code == 200
    assert c.get("/api/auth/me").status_code == 401


def test_local_people_cannot_be_added_while_the_table_holds_them(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner")
    c = signed_in(app, "asha@ridhi.test")
    r = c.post(
        "/api/users",
        headers=FRONTEND,
        json={"email": "x@ridhi.test", "name": "X", "role": "viewer"},
    )
    assert r.status_code == 409


def test_a_local_records_password_does_not_sign_in_while_the_table_is_used(app, own_sign_in):
    # tests/fixtures/seo.py's admin has a real local password; the own table does not know them.
    local = get(
        "SELECT email, password_hash FROM users WHERE password_hash NOT IN (?, ?) AND active = 1"
        " LIMIT 1",
        "",
        accounts.MIRROR_PASSWORD_HASH,
    )
    assert auth.verify_password(PASSWORD, local["password_hash"])  # a real local password
    r = login(app, local["email"])
    assert r.status_code == 401 and r.json()["code"] == "invalid"


def test_a_session_of_the_local_records_is_not_accepted(app, own_sign_in, users):
    token = auth.issue_session(users["admin"]["id"], 3600)
    c = local_client(app)
    c.cookies.set("fm_session", f"v2.4102444800.{token}.x")
    assert c.get("/api/auth/me").status_code == 401

"""The rules of Flowmerce's own sign-in (accounts.py) that need no server: the pause after wrong
passwords, what a person may open, and what a person who must choose a password may still call."""

from datetime import UTC, datetime, timedelta

from flowmerce.modules.seo import accounts

NOON = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)
MIDNIGHT = datetime(2026, 12, 31, 23, 59, tzinfo=UTC)


def a_person(**changes):
    person = {
        "id": "p1",
        "role": "member",
        "is_active": True,
        "password_hash": "scrypt$16384$c2FsdA==$aGFzaA==",
        "must_change_password": False,
        "all_stores": True,
        "workspace_id": "ws-1",
        "workspace": {"name": "Ridhi Home", "store": [{"code": "RBP"}, {"code": "CPC"}]},
        "access_role": {
            "name": "Shipping desk",
            "section_levels": {"shipping": "full", "home": "view"},
        },
        "auth_store": [],
    }
    return {**person, **changes}


# ---------------- the pause ----------------


def test_the_seventh_wrong_password_only_counts():
    assert accounts.after_wrong_password(6, NOON) == {"failed_sign_ins": 7}


def test_the_eighth_wrong_password_pauses_for_15_minutes_and_starts_the_count_again():
    changes = accounts.after_wrong_password(7, NOON)
    assert changes["failed_sign_ins"] == 0
    assert accounts.moment(changes["locked_until"]) == NOON + timedelta(minutes=15)


def test_a_pause_that_crosses_midnight_and_the_year_end():
    changes = accounts.after_wrong_password(7, MIDNIGHT)
    assert accounts.moment(changes["locked_until"]) == datetime(2027, 1, 1, 0, 14, tzinfo=UTC)


def test_a_pause_ends_exactly_on_time():
    paused = a_person(locked_until=accounts.stamp(NOON))
    assert accounts.is_paused(paused, NOON - timedelta(seconds=1))
    assert not accounts.is_paused(paused, NOON)


def test_no_pause_or_an_unreadable_one_does_not_pause():
    assert not accounts.is_paused(a_person(locked_until=None), NOON)
    assert not accounts.is_paused(a_person(locked_until="not a time"), NOON)


def test_a_pause_stored_in_another_time_zone_is_read_as_the_same_moment():
    paused = a_person(locked_until="2026-12-31T17:45:00+05:30")  # 12:15 UTC
    assert accounts.is_paused(paused, NOON + timedelta(minutes=14))
    assert not accounts.is_paused(paused, NOON + timedelta(minutes=15))


# ---------------- what a person may open ----------------


def test_a_member_gets_their_named_roles_sections():
    access = accounts.access_of(a_person())
    assert access["sections"] == ["home", "shipping"]
    assert access["levels"]["shipping"] == "full" and access["levels"]["seo"] == "hidden"
    assert (
        access["role"] == "viewer"
        and access["db_role"] == "member"
        and access["access_role"] == "Shipping desk"
    )
    assert access["can_see_costs"] is False and access["stores"] == ["CPC", "RBP"]


def test_owners_and_admins_open_everything_and_see_costs():
    for role in ("owner", "admin"):
        access = accounts.access_of(a_person(role=role, access_role=None))
        assert access["role"] == "admin" and access["can_see_costs"] is True
        assert all(level == "full" for level in access["levels"].values())


def test_a_member_without_a_named_role_opens_nothing():
    assert accounts.access_of(a_person(access_role=None)) is None
    assert accounts.access_of(a_person(access_role={"name": "Empty", "section_levels": {}})) is None


def test_switched_off_or_an_unknown_role_opens_nothing():
    assert accounts.access_of(a_person(is_active=False)) is None
    assert accounts.access_of(a_person(role="editor")) is None


def test_only_the_picked_stores_when_all_stores_is_off():
    person = a_person(all_stores=False, auth_store=[{"store": {"code": "CPC"}}])
    assert accounts.access_of(person)["stores"] == ["CPC"]
    assert accounts.stores_of(a_person(all_stores=False)) == []


def test_no_password_yet_means_it_must_be_chosen():
    access = accounts.access_of(a_person(password_hash=None, must_change_password=False))
    assert access["must_change_password"] is True and access["has_password"] is False
    reset = accounts.access_of(a_person(must_change_password=True))
    assert reset["must_change_password"] is True and reset["has_password"] is True


# ---------------- before a new password is chosen ----------------


def test_only_me_password_and_sign_out_open_before_a_new_password():
    waiting = {"access": accounts.access_of(a_person(must_change_password=True))}
    for path in ("/api/auth/me", "/api/auth/password", "/api/auth/logout"):
        assert accounts.refusal_before_new_password(waiting, path) is None
    for path in ("/api/shipping/overview", "/api/brands", "/api/auth/mee"):
        assert (
            accounts.refusal_before_new_password(waiting, path) == "Choose your own password first."
        )


def test_everyone_else_is_not_held_back():
    assert (
        accounts.refusal_before_new_password(
            {"access": accounts.access_of(a_person())}, "/api/brands"
        )
        is None
    )
    assert accounts.refusal_before_new_password({"access": None}, "/api/brands") is None
    assert accounts.refusal_before_new_password({}, "/api/brands") is None

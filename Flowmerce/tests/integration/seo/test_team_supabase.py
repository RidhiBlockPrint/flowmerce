"""Settings → Team with Supabase sign-in (owner, 11 Dec 2026): roles with a level per section,
people, their stores, switching off and passwords, through the real HTTP stack against
FakeSupabase."""

import logging

import pytest
from tests.fixtures.supabase import SECRET, WS, H, login, signed_in

from flowmerce.modules.seo import team_supabase
from flowmerce.modules.seo.app import create_app
from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.db import get

ADS_TEAM = {"ads": "full", "shipping": "view"}
SHIPPING_TEAM = {"shipping": "full"}
NEW_PASSWORD = "a generated password 1234"


@pytest.fixture(scope="module")
def app():
    return create_app()


@pytest.fixture
def owner(app, supabase, monkeypatch):
    """The owner signed in, with an Ads team role and one person in it."""
    monkeypatch.setattr(team_supabase, "READ_FIRST_WAIT_SECONDS", 0)
    supabase.person("owner@ridhi.test", "owner", name="Asha")
    ads = supabase.role("Ads team", ADS_TEAM)
    supabase.person(
        "meta@ridhi.test", "viewer", name="Meta", access_role_id=ads, sections=("shipping", "ads")
    )
    return signed_in(app, "owner@ridhi.test")


def role_id(supabase, name):
    return next(r["id"] for r in supabase.roles.values() if r["name"] == name)


def made_in_flowmerce(supabase, email):
    """Mark a sign-in as one Flowmerce made, as POST /api/users/team/people does."""
    supabase.people[email]["app_metadata"]["made_by"] = "flowmerce"
    return supabase.people[email]["id"]


def reset(client, user_id):
    return client.post(
        f"/api/users/team/people/{user_id}/password", json={"password": NEW_PASSWORD}, headers=H
    )


# ---------------- the page ----------------


def test_the_team_page_shows_people_roles_and_stores_in_one_request(owner, supabase):
    before = len(supabase.calls)
    page = owner.get("/api/users/team").json()
    assert (
        len([c for c in supabase.calls[before:] if c[1].startswith("/rest/")]) == 4
    )  # one read per table
    assert [(p["name"], p["accessLabel"], p["you"]) for p in page["people"]] == [
        ("Asha", "Owner", True),
        ("Meta", "Ads team", False),
    ]
    assert page["roles"] == [
        {
            "id": role_id(supabase, "Ads team"),
            "name": "Ads team",
            "people": 1,
            "levels": {
                "home": "hidden",
                "seo": "hidden",
                "shipping": "view",
                "cro": "hidden",
                "ads": "full",
                "creative": "hidden",
            },
        }
    ]
    assert [s["code"] for s in page["stores"]] == ["CPC", "RBP"] and page["canAddPeople"] is True
    assert [s["key"] for s in page["sections"]] == [
        "home",
        "seo",
        "shipping",
        "cro",
        "ads",
        "creative",
    ]


def test_only_owners_and_admins_open_the_team_page(app, owner, supabase):
    meta = signed_in(app, "meta@ridhi.test")
    r = meta.get("/api/users/team")
    assert r.status_code == 403 and r.json()["error"] == "Only owners and admins can open Settings."


def test_a_supabase_outage_says_so_and_names_what_failed(owner, supabase):
    supabase.broken.add(("GET", "store"))
    r = owner.get("/api/users/team")
    assert r.status_code == 503 and r.json()["error"].startswith(
        "Supabase did not answer, so Flowmerce could not read the team"
    )
    assert (
        sum(1 for m, p, _ in supabase.calls if (m, p) == ("GET", "/rest/v1/store"))
        == team_supabase.READ_TRIES
    )


# ---------------- roles ----------------


def test_a_new_role_gets_a_level_for_every_section(owner, supabase):
    r = owner.post(
        "/api/users/team/roles",
        json={"name": "  Shipping team ", "levels": SHIPPING_TEAM},
        headers=H,
    )
    assert r.status_code == 200
    assert supabase.roles[r.json()["id"]]["section_levels"] == {
        "home": "hidden",
        "seo": "hidden",
        "shipping": "full",
        "cro": "hidden",
        "ads": "hidden",
        "creative": "hidden",
    }
    assert supabase.roles[r.json()["id"]]["name"] == "Shipping team"
    assert (
        get("SELECT summary FROM audit_log WHERE action = 'team.role.add'")["summary"]
        == "Shipping team: Shipping full"
    )


@pytest.mark.parametrize("levels", [{"settings": "full"}, {"ads": "edit"}, ["ads"], None])
def test_a_role_only_takes_known_sections_and_levels(owner, levels):
    r = owner.post("/api/users/team/roles", json={"name": "Odd", "levels": levels}, headers=H)
    assert (
        r.status_code == 400 and r.json()["error"] == "Give each section Hidden, View only or Full."
    )


def test_two_roles_cannot_share_a_name(owner):
    r = owner.post("/api/users/team/roles", json={"name": "ads TEAM", "levels": {}}, headers=H)
    assert (
        r.status_code == 409
        and r.json()["error"] == "There is already a role called ads TEAM. Choose another name."
    )


def test_changing_a_role_applies_to_its_people_at_their_next_request(app, owner, supabase):
    meta = signed_in(app, "meta@ridhi.test")
    note = {"note": "x"}
    assert meta.post("/api/shipping/shipments/1001/note", json=note, headers=H).status_code == 403
    rid = role_id(supabase, "Ads team")
    assert (
        owner.patch(
            f"/api/users/team/roles/{rid}",
            json={"levels": {"ads": "full", "shipping": "full"}},
            headers=H,
        ).status_code
        == 200
    )
    assert supabase.people["meta@ridhi.test"]["sections"] == ["shipping", "ads"]
    after = meta.post("/api/shipping/shipments/1001/note", json=note, headers=H)  # no minute's wait
    assert not (
        after.status_code == 403 and "can look at Shipping" in after.json().get("error", "")
    )


def test_a_role_still_given_to_someone_cannot_be_deleted(owner, supabase):
    rid = role_id(supabase, "Ads team")
    r = owner.delete(f"/api/users/team/roles/{rid}", headers=H)
    assert (
        r.status_code == 409
        and r.json()["error"] == "1 person still has this role. Give them another role first."
    )
    spare = supabase.role("Spare", {})
    assert (
        owner.delete(f"/api/users/team/roles/{spare}", headers=H).status_code == 200
        and spare not in supabase.roles
    )


# ---------------- adding people ----------------


def add(owner, supabase, **extra):
    body = {
        "name": "Ravi",
        "email": "Ravi@Ridhi.test",
        "password": NEW_PASSWORD,
        "access": role_id(supabase, "Ads team"),
        **extra,
    }
    return owner.post("/api/users/team/people", json=body, headers=H)


def test_a_new_person_signs_in_with_the_password_and_gets_the_roles_levels(app, owner, supabase):
    r = add(owner, supabase)
    assert r.status_code == 200 and r.json()["email"] == "ravi@ridhi.test"
    p = supabase.people["ravi@ridhi.test"]
    assert (p["role"], p["access_role_id"], p["sections"], p["all_stores"]) == (
        "viewer",
        role_id(supabase, "Ads team"),
        ["shipping", "ads"],
        True,
    )
    me = signed_in(app, "ravi@ridhi.test", NEW_PASSWORD).get("/api/auth/me").json()
    assert me["access"]["levels"]["ads"] == "full" and me["access"]["accessRole"] == "Ads team"
    assert (
        "a generated password"
        not in (get("SELECT summary FROM audit_log WHERE action = 'team.person.add'")["summary"])
    )


def test_a_new_person_can_be_given_one_store_only(app, owner, supabase):
    assert add(owner, supabase, stores=["store-CPC"]).status_code == 200
    assert supabase.people["ravi@ridhi.test"]["stores"] == ["CPC"]
    me = signed_in(app, "ravi@ridhi.test", NEW_PASSWORD).get("/api/auth/me").json()
    assert [b["id"] for b in me["brands"]] == ["cpc"]


@pytest.mark.parametrize("stores", [[], ["store-XX"], "some"])
def test_a_store_choice_must_be_all_or_known_stores(owner, supabase, stores):
    r = add(owner, supabase, stores=stores)
    assert r.status_code == 400 and r.json()["error"] == "Choose at least one store, or All stores."
    assert "ravi@ridhi.test" not in supabase.people


def test_without_the_secret_key_nobody_is_added(owner, supabase, monkeypatch):
    monkeypatch.setattr(config, "identity_secret_key", "")
    r = add(owner, supabase)
    assert r.status_code == 409 and "FLOWMERCE_SUPABASE_SECRET_KEY" in r.json()["error"]
    assert (
        "ravi@ridhi.test" not in supabase.people
        and owner.get("/api/users/team").json()["canAddPeople"] is False
    )


def test_an_email_with_a_sign_in_already_is_not_taken_over(owner, supabase):
    supabase.person("ravi@ridhi.test", "viewer", member=False, password="their own password")
    r = add(owner, supabase)
    assert (
        r.status_code == 409
        and "already has a sign-in on the shared Supabase project" in r.json()["error"]
    )
    assert supabase.people["ravi@ridhi.test"]["password"] == "their own password"  # untouched
    assert supabase.people["ravi@ridhi.test"]["member"] is False


def test_a_sign_in_made_for_a_person_who_could_not_be_added_is_removed(owner, supabase):
    supabase.broken.add(("POST", "member"))
    r = add(owner, supabase)
    assert r.status_code == 503 and "could not add Ravi to the workspace" in r.json()["error"]
    assert "ravi@ridhi.test" not in supabase.people


def test_a_short_password_is_turned_down_before_anything_is_made(owner, supabase):
    r = add(owner, supabase, password="short")
    assert r.status_code == 400 and "ravi@ridhi.test" not in supabase.people


# ---------------- changing people ----------------


def test_switching_someone_off_ends_their_flowmerce_session_at_once(app, owner, supabase):
    meta = signed_in(app, "meta@ridhi.test")
    uid = supabase.people["meta@ridhi.test"]["id"]
    assert (
        owner.patch(f"/api/users/team/people/{uid}", json={"active": False}, headers=H).status_code
        == 200
    )
    assert meta.get("/api/auth/me").status_code == 401
    assert login(app, "meta@ridhi.test").status_code != 200


def test_making_someone_an_admin_clears_their_named_role(app, owner, supabase):
    uid = supabase.people["meta@ridhi.test"]["id"]
    assert (
        owner.patch(
            f"/api/users/team/people/{uid}", json={"access": "admin"}, headers=H
        ).status_code
        == 200
    )
    p = supabase.people["meta@ridhi.test"]
    assert (p["role"], p["access_role_id"]) == ("admin", None)
    assert signed_in(app, "meta@ridhi.test").get("/api/users/team").status_code == 200


def test_the_owner_row_and_your_own_access_are_not_changed_here(app, owner, supabase):
    me = supabase.people["owner@ridhi.test"]["id"]
    for body in ({"access": "admin"}, {"active": False}, {"stores": ["store-CPC"]}):
        r = owner.patch(f"/api/users/team/people/{me}", json=body, headers=H)
        assert (
            r.status_code == 409
            and r.json()["error"] == "Asha is the owner: their access is changed in Supabase only."
        )
    supabase.person("boss@ridhi.test", "admin", name="Boss")
    boss = signed_in(app, "boss@ridhi.test")
    own = supabase.people["boss@ridhi.test"]["id"]
    assert (
        boss.patch(f"/api/users/team/people/{own}", json={"active": False}, headers=H).json()[
            "error"
        ]
        == "You cannot switch yourself off."
    )
    to_role = boss.patch(
        f"/api/users/team/people/{own}", json={"access": role_id(supabase, "Ads team")}, headers=H
    )
    assert (
        to_role.json()["error"] == "You cannot change your own access. Ask another owner or admin."
    )
    assert supabase.people["boss@ridhi.test"]["role"] == "admin"
    assert (
        boss.patch(
            f"/api/users/team/people/{own}", json={"name": "The Boss"}, headers=H
        ).status_code
        == 200
    )


def test_a_name_change_needs_a_name(owner, supabase):
    uid = supabase.people["meta@ridhi.test"]["id"]
    r = owner.patch(f"/api/users/team/people/{uid}", json={"name": "  "}, headers=H)
    assert r.status_code == 400 and r.json()["error"] == "Enter a name."


# ---------------- passwords ----------------


def test_a_reset_password_works_the_old_one_does_not_and_they_are_signed_out(app, owner, supabase):
    meta = signed_in(app, "meta@ridhi.test")
    uid = made_in_flowmerce(supabase, "meta@ridhi.test")
    r = reset(owner, uid)
    assert r.status_code == 200 and r.json() == {"email": "meta@ridhi.test"}
    assert meta.get("/api/auth/me").status_code == 401
    assert login(app, "meta@ridhi.test").status_code != 200
    assert login(app, "meta@ridhi.test", NEW_PASSWORD).status_code == 200


def test_owners_and_you_change_your_own_password_yourselves(owner, supabase):
    me = supabase.people["owner@ridhi.test"]["id"]
    r = owner.post(
        f"/api/users/team/people/{me}/password", json={"password": NEW_PASSWORD}, headers=H
    )
    assert r.status_code == 409 and "account menu" in r.json()["error"]


def test_a_reset_needs_the_secret_key(owner, supabase, monkeypatch):
    monkeypatch.setattr(config, "identity_secret_key", "")
    uid = supabase.people["meta@ridhi.test"]["id"]
    r = owner.post(
        f"/api/users/team/people/{uid}/password", json={"password": NEW_PASSWORD}, headers=H
    )
    assert r.status_code == 409 and r.json()["code"] == "no_secret_key"


def test_a_sign_in_not_made_in_flowmerce_keeps_its_password(app, owner, supabase):
    """The ERP project is shared: an older sign-in may open other apps, so it is not reset here."""
    meta = signed_in(app, "meta@ridhi.test")
    r = reset(owner, supabase.people["meta@ridhi.test"]["id"])
    assert r.status_code == 409 and r.json()["code"] == "not_made_here"
    assert "changed in Supabase only" in r.json()["error"]
    assert supabase.people["meta@ridhi.test"]["password"] != NEW_PASSWORD
    assert meta.get("/api/auth/me").status_code == 200


def test_people_added_here_are_marked_so_their_password_can_be_reset(owner, supabase):
    assert add(owner, supabase).status_code == 200
    r = reset(owner, supabase.people["ravi@ridhi.test"]["id"])
    assert r.status_code == 200 and supabase.people["ravi@ridhi.test"]["password"] == NEW_PASSWORD


def test_only_the_owner_resets_an_admins_password(app, owner, supabase):
    supabase.person("boss@ridhi.test", "admin", name="Boss")
    supabase.person("deputy@ridhi.test", "admin", name="Deputy")
    deputy = made_in_flowmerce(supabase, "deputy@ridhi.test")
    r = reset(signed_in(app, "boss@ridhi.test"), deputy)
    assert r.status_code == 409 and r.json()["code"] == "admin_password"
    assert supabase.people["deputy@ridhi.test"]["password"] != NEW_PASSWORD
    assert reset(owner, deputy).status_code == 200


def test_a_reset_that_cannot_read_the_sign_in_changes_nothing(app, owner, supabase):
    meta = signed_in(app, "meta@ridhi.test")
    uid = made_in_flowmerce(supabase, "meta@ridhi.test")
    supabase.broken.add(("GET", "admin/users"))
    r = reset(owner, uid)
    assert r.status_code == 503 and "reset Meta's password" in r.json()["error"]
    assert supabase.people["meta@ridhi.test"]["password"] != NEW_PASSWORD
    assert meta.get("/api/auth/me").status_code == 200


def test_a_store_that_cannot_be_saved_removes_the_half_added_person(owner, supabase):
    supabase.broken.add(("POST", "member_store"))
    r = add(owner, supabase, stores=["store-CPC"])
    assert r.status_code == 503 and "ravi@ridhi.test" not in supabase.people
    assert any(c[0] == "DELETE" and c[1] == "/rest/v1/member" for c in supabase.calls)


def test_an_add_whose_sign_in_answer_is_lost_says_to_check_before_trying_again(owner, supabase):
    supabase.broken.add(("POST", "admin/users"))
    r = add(owner, supabase)
    assert r.status_code == 503
    assert "may or may not exist" in r.json()["error"] and "ravi@ridhi.test" in r.json()["error"]


def test_an_admin_may_switch_off_another_admin_while_they_themself_remain(app, owner, supabase):
    """The last-admin rule never blocks this: the admin making the change still remains (the rule
    itself is tested in tests/unit/seo/test_team_rules.py)."""
    supabase.person("boss@ridhi.test", "admin", name="Boss")
    supabase.people["owner@ridhi.test"]["active"] = False  # the owner is away
    supabase.person("deputy@ridhi.test", "admin", name="Deputy")
    boss = signed_in(app, "boss@ridhi.test")
    deputy = supabase.people["deputy@ridhi.test"]["id"]
    assert (
        boss.patch(
            f"/api/users/team/people/{deputy}", json={"active": False}, headers=H
        ).status_code
        == 200
    )
    assert supabase.people["deputy@ridhi.test"]["active"] is False


def test_a_run_out_sign_in_is_told_to_sign_in_again(owner, supabase):
    owner.get("/api/users/team")
    supabase.token_expired = True
    r = owner.get("/api/users/team")
    assert r.status_code == 401 and r.json()["error"].startswith("Your sign-in has run out.")


def test_a_change_the_database_refuses_is_reported_and_nothing_moves(owner, supabase):
    supabase.refuse_changes = True
    uid = supabase.people["meta@ridhi.test"]["id"]
    r = owner.patch(f"/api/users/team/people/{uid}", json={"name": "Someone"}, headers=H)
    assert r.status_code == 404 and "the database did not allow it" in r.json()["error"]
    assert supabase.people["meta@ridhi.test"]["name"] == "Meta"


def test_every_read_asks_for_this_workspace_only(owner, supabase):
    before = len(supabase.calls)
    owner.get("/api/users/team")
    reads = [c for c in supabase.calls[before:] if c[1].startswith("/rest/")]
    assert len(reads) == 4 and all(c[2].get("workspace_id") == f"eq.{WS}" for c in reads)


def test_the_secret_key_never_reaches_the_page_or_the_log(owner, supabase, caplog):
    caplog.set_level(logging.DEBUG)
    page = owner.get("/api/users/team").text
    supabase.broken.add(("POST", "member"))
    failed = add(owner, supabase).text
    assert SECRET not in page and SECRET not in failed and SECRET not in caplog.text

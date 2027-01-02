"""Settings → Team (owner, 12 Dec 2026; ADR 0014): roles, people, their stores, switching off and
password resets in `flowmerce.auth`, through the real HTTP stack against the FakeAuthTable
stand-in. The rules themselves are also tested as plain functions in tests/unit/seo/test_team_rules.py."""

import logging

import pytest
from tests.fixtures.accounts import SECRET, H, login, signed_in

from flowmerce.modules.seo import accounts_store, auth, team_accounts
from flowmerce.modules.seo.app import create_app
from flowmerce.modules.seo.db import get, run

ADS_TEAM = {"ads": "full", "shipping": "view"}
SHIPPING_TEAM = {"shipping": "full"}
NEW_PASSWORD = "a generated password 1234"


@pytest.fixture(scope="module")
def app():
    return create_app()


@pytest.fixture
def team(own_sign_in):
    """The workspace: Asha the owner, and Meta with the Ads team role."""
    own_sign_in.ads = own_sign_in.role("Ads team", ADS_TEAM)
    own_sign_in.asha = own_sign_in.person("asha@ridhi.test", "owner")
    own_sign_in.meta = own_sign_in.person("meta@ridhi.test", access_role=own_sign_in.ads)
    return own_sign_in


@pytest.fixture
def owner(app, team):
    return signed_in(app, "asha@ridhi.test")


def add(client, email="kiran@ridhi.test", **extra):
    body = {"name": "Kiran", "email": email, "password": NEW_PASSWORD, "access": "admin", **extra}
    return client.post("/api/users/team/people", json=body, headers=H)


def change(client, person_id, **body):
    return client.patch(f"/api/users/team/people/{person_id}", json=body, headers=H)


def reset(client, person_id):
    return client.post(
        f"/api/users/team/people/{person_id}/password", json={"password": NEW_PASSWORD}, headers=H
    )


def writes(table_fake, since=0):
    return [c for c in table_fake.calls[since:] if c[0] != "GET"]


# ---------------- the page ----------------


def test_the_team_page_reads_the_own_table_and_says_so(owner, team):
    page = owner.get("/api/users/team").json()
    by_name = {p["name"]: p for p in page["people"]}
    assert by_name["Asha"]["access"] == "owner" and by_name["Asha"]["you"] is True
    assert by_name["Meta"]["accessLabel"] == "Ads team" and by_name["Meta"]["you"] is False
    assert [r["name"] for r in page["roles"]] == ["Ads team"]
    assert page["roles"][0]["people"] == 1
    assert {s["code"] for s in page["stores"]} == {"RBP", "CPC"}


def test_only_owners_and_admins_open_the_team_page(app, team):
    assert signed_in(app, "meta@ridhi.test").get("/api/users/team").status_code == 403


def test_a_table_outage_says_so_and_changes_nothing(owner, team):
    team.down = True
    r = owner.get("/api/users/team")
    assert r.status_code == 503 and "could not read the team" in r.json()["error"]


# ---------------- people ----------------


def test_a_new_person_is_one_row_and_their_password_works_straight_away(app, owner, team):
    before = len(team.calls)
    r = add(owner)
    assert r.status_code == 200 and r.json()["email"] == "kiran@ridhi.test"
    row = team.by_email("kiran@ridhi.test")
    assert row["role"] == "admin" and row["must_change_password"] is False
    assert row["password_hash"] != NEW_PASSWORD and auth.verify_password(
        NEW_PASSWORD, row["password_hash"]
    )
    made = writes(team, before)
    assert [(c[0], c[3]) for c in made] == [("POST", "auth")]
    assert made[0][2] == team.asha["id"]  # the history names Asha as the one who added Kiran
    assert signed_in(app, "kiran@ridhi.test", NEW_PASSWORD).get("/api/brands").status_code == 200


def test_a_person_with_a_named_role_gets_its_sections_and_is_stored_as_member(app, owner, team):
    assert add(owner, access=team.ads).status_code == 200
    row = team.by_email("kiran@ridhi.test")
    assert row["role"] == "member" and row["access_role_id"] == team.ads
    assert "sections" not in row  # a person's sections come from their role, never a copy
    me = signed_in(app, "kiran@ridhi.test", NEW_PASSWORD).get("/api/auth/me").json()
    assert set(me["access"]["sections"]) == {"shipping", "ads"}


def test_a_new_person_can_be_given_one_store_only(app, owner, team):
    assert add(owner, stores=["store-cpc"]).status_code == 200
    row = team.by_email("kiran@ridhi.test")
    assert row["all_stores"] is False and row["stores"] == ["CPC"]
    page = owner.get("/api/users/team").json()
    kiran = next(p for p in page["people"] if p["name"] == "Kiran")
    assert kiran["storeIds"] == ["store-cpc"]


def test_an_email_already_on_the_team_is_turned_down(owner, team):
    r = add(owner, email="meta@ridhi.test")
    assert r.status_code == 409 and r.json()["error"] == (
        "meta@ridhi.test is already on the team. Look for them in the list."
    )


def test_a_short_password_is_turned_down_before_anything_is_saved(owner, team):
    before = len(team.calls)
    r = owner.post(
        "/api/users/team/people",
        json={"name": "Kiran", "email": "kiran@ridhi.test", "password": "short", "access": "admin"},
        headers=H,
    )
    assert r.status_code == 400 and not writes(team, before)


def test_stores_that_cannot_be_saved_say_the_person_was_added_without_one(owner, team, monkeypatch):
    def no_answer(*_args):
        raise team_accounts.TeamError("unavailable", "no answer")

    monkeypatch.setattr(team_accounts, "set_person_stores", no_answer)
    r = add(owner, stores=["store-cpc"])
    assert r.status_code == 503 and "they were added, with no store yet" in r.json()["error"]
    assert team.by_email("kiran@ridhi.test")["stores"] == []  # sees no store, never more


def test_switching_someone_off_signs_them_out_at_their_next_click(app, owner, team):
    meta = signed_in(app, "meta@ridhi.test")
    assert meta.get("/api/auth/me").status_code == 200
    assert change(owner, team.meta["id"], active=False).status_code == 200
    assert team.meta["is_active"] is False  # kept, never deleted
    assert meta.get("/api/auth/me").status_code == 401


def test_a_role_change_applies_at_the_next_click_not_a_minute_later(app, owner, team):
    meta = signed_in(app, "meta@ridhi.test")
    assert "ads" in meta.get("/api/auth/me").json()["access"]["sections"]
    r = owner.patch(f"/api/users/team/roles/{team.ads}", json={"levels": SHIPPING_TEAM}, headers=H)
    assert r.status_code == 200
    assert meta.get("/api/auth/me").json()["access"]["sections"] == ["shipping"]


def test_making_someone_an_admin_clears_their_named_role(owner, team):
    assert change(owner, team.meta["id"], access="admin").status_code == 200
    assert team.meta["role"] == "admin" and team.meta["access_role_id"] is None


def test_the_owner_row_is_not_changed_on_this_page(owner, team):
    r = change(owner, team.asha["id"], active=False)
    assert r.status_code == 409
    assert r.json()["error"] == "Asha is the owner: their access is not changed on this page."


def test_an_admin_cannot_switch_themself_off_or_change_their_own_access(app, owner, team):
    admin = team.person("ravi@ridhi.test", "admin")
    ravi = signed_in(app, "ravi@ridhi.test")
    r = change(ravi, admin["id"], active=False)
    assert r.status_code == 409 and r.json()["error"] == "You cannot switch yourself off."
    r = change(ravi, admin["id"], access=team.ads)
    assert r.json()["error"] == "You cannot change your own access. Ask another owner or admin."
    assert team.by_email("ravi@ridhi.test")["role"] == "admin"
    assert change(ravi, admin["id"], name="Ravi K").status_code == 200  # their own name is fine


def test_an_admin_may_switch_off_another_admin_while_they_themself_remain(app, owner, team):
    team.person("ravi@ridhi.test", "admin")
    deputy = team.person("deputy@ridhi.test", "admin")
    team.asha["is_active"] = False  # the owner is away
    assert change(signed_in(app, "ravi@ridhi.test"), deputy["id"], active=False).status_code == 200
    assert team.by_email("deputy@ridhi.test")["is_active"] is False


def test_a_name_change_needs_a_name(owner, team):
    r = change(owner, team.meta["id"], name="  ")
    assert r.status_code == 400 and r.json()["error"] == "Enter a name."


@pytest.mark.parametrize("stores", [[], ["store-nowhere"], "RBP"])
def test_a_store_choice_must_be_all_or_known_stores(owner, team, stores):
    r = add(owner, stores=stores)
    assert r.status_code == 400 and r.json()["error"] == "Choose at least one store, or All stores."
    assert all(row["email"] != "kiran@ridhi.test" for row in team.rows.values())


def test_a_change_the_table_refuses_is_reported_and_nothing_moves(owner, team):
    team.refuse_writes = True
    r = change(owner, team.meta["id"], name="Someone")
    assert r.status_code == 503 and "could not save Meta" in r.json()["error"]
    assert team.meta["name"] == "Meta"


def test_a_session_without_its_sign_in_id_is_told_to_sign_in_again(owner, team):
    run("UPDATE account_sessions SET access_json = json_remove(access_json, '$.auth_id')")
    r = owner.get("/api/users/team")
    assert r.status_code == 401 and r.json()["error"].startswith("Your sign-in has run out.")


def test_every_read_asks_for_this_workspace_only(owner, team):
    before = len(team.calls)
    owner.get("/api/users/team")
    reads = [c for c in team.calls[before:] if c[0] == "GET" and c[3] != "auth_store"]
    assert {c[3] for c in reads} == {"auth", "access_role", "store"}
    assert all(c[1].get("workspace_id") == "eq.ws-1" for c in reads)


def test_the_secret_key_never_reaches_the_page_or_the_log(owner, team, caplog):
    caplog.set_level(logging.DEBUG)
    page = owner.get("/api/users/team").text
    team.down = True
    failed = add(owner).text
    assert SECRET not in page and SECRET not in failed and SECRET not in caplog.text


# ---------------- deleting people (owner, 31 Dec 2026) ----------------


def delete(client, person_id):
    return client.delete(f"/api/users/team/people/{person_id}", headers=H)


def names_on_the_page(client):
    return [p["name"] for p in client.get("/api/users/team").json()["people"]]


def test_an_admin_adds_and_deletes_people(app, team):
    team.person("ravi@ridhi.test", "admin")
    ravi = signed_in(app, "ravi@ridhi.test")
    kiran = add(ravi, access=team.ads).json()["id"]
    assert names_on_the_page(ravi) == ["Asha", "Meta", "Ravi", "Kiran"]
    assert delete(ravi, kiran).status_code == 200
    assert names_on_the_page(ravi) == ["Asha", "Meta", "Ravi"]


def test_a_deleted_person_is_signed_out_and_cannot_sign_in_again(app, owner, team):
    meta = signed_in(app, "meta@ridhi.test")
    assert delete(owner, team.meta["id"]).status_code == 200
    assert get("SELECT COUNT(*) n FROM account_sessions WHERE auth_id = ?", team.meta["id"])["n"] == 0
    assert get("SELECT COUNT(*) n FROM users WHERE name = 'Meta' AND active = 1")["n"] == 0
    assert meta.get("/api/auth/me").status_code == 401
    assert login(app, "meta@ridhi.test").status_code == 401
    assert login(app, team.meta["email"]).status_code == 401  # nor with the address left behind


def test_a_deleted_persons_row_keeps_only_their_name(owner, team):
    before = len(team.calls)
    delete(owner, team.meta["id"])
    row = team.meta
    assert row["name"] == "Meta"  # past ads still say who made them
    assert row["is_active"] is False and row["password_hash"] is None
    assert row["role"] == "member" and row["access_role_id"] is None and row["all_stores"] is False
    assert "meta@ridhi.test" not in row["email"]
    assert [(c[0], c[2], c[3]) for c in writes(team, before)] == [("PATCH", team.asha["id"], "auth")]


def test_a_deleted_persons_email_can_be_added_again(app, owner, team):
    delete(owner, team.meta["id"])
    again = add(owner, email="meta@ridhi.test", access=team.ads)
    assert again.status_code == 200 and again.json()["id"] != team.meta["id"]
    assert signed_in(app, "meta@ridhi.test", NEW_PASSWORD).get("/api/auth/me").status_code == 200


def test_a_new_person_on_the_same_email_never_takes_over_past_work(app, owner, team):
    signed_in(app, "meta@ridhi.test")
    old = get("SELECT id FROM users WHERE email = 'meta@ridhi.test'")["id"]
    delete(owner, team.meta["id"])
    assert get("SELECT name, active FROM users WHERE id = ?", old) == {"name": "Meta", "active": 0}
    add(owner, name="Priya", email="meta@ridhi.test", access=team.ads)
    signed_in(app, "meta@ridhi.test", NEW_PASSWORD)
    assert get("SELECT name, active FROM users WHERE id = ?", old) == {"name": "Meta", "active": 0}
    assert get("SELECT id FROM users WHERE email = 'meta@ridhi.test'")["id"] != old


def test_a_delete_whose_answer_is_lost_is_still_finished(app, owner, team, monkeypatch):
    signed_in(app, "meta@ridhi.test")
    really_change = accounts_store.change_rows

    def answer_lost(*args, **kw):
        really_change(*args, **kw)
        raise accounts_store.SignInTableError("no answer")

    monkeypatch.setattr(accounts_store, "change_rows", answer_lost)
    assert delete(owner, team.meta["id"]).status_code == 200
    assert get("SELECT COUNT(*) n FROM users WHERE name = 'Meta' AND active = 1")["n"] == 0
    line = get("SELECT action FROM audit_log ORDER BY id DESC LIMIT 1")
    assert line["action"] == "team.person.delete"


def test_the_role_of_a_deleted_person_can_be_deleted(owner, team):
    delete(owner, team.meta["id"])
    assert owner.get("/api/users/team").json()["roles"][0]["people"] == 0
    assert owner.delete(f"/api/users/team/roles/{team.ads}", headers=H).status_code == 200


def test_a_deleted_person_cannot_be_switched_on_reset_or_deleted_again(owner, team):
    delete(owner, team.meta["id"])
    assert change(owner, team.meta["id"], active=True).status_code == 404
    assert reset(owner, team.meta["id"]).status_code == 404
    assert delete(owner, team.meta["id"]).status_code == 404


def test_the_owner_and_yourself_are_never_deleted(app, owner, team):
    admin = team.person("ravi@ridhi.test", "admin")
    ravi = signed_in(app, "ravi@ridhi.test")
    before = len(team.calls)
    r = delete(ravi, team.asha["id"])
    assert r.status_code == 409 and r.json()["error"] == "Asha is the owner and cannot be deleted."
    r = delete(ravi, admin["id"])
    assert r.status_code == 409 and "cannot delete yourself" in r.json()["error"]
    assert not writes(team, before)


def test_only_owners_and_admins_delete_people(app, team):
    kiran = team.person("kiran@ridhi.test")
    assert delete(signed_in(app, "meta@ridhi.test"), kiran["id"]).status_code == 403
    assert kiran["is_active"] is True


def test_a_delete_the_table_refuses_changes_nothing(app, owner, team):
    meta = signed_in(app, "meta@ridhi.test")
    team.refuse_writes = True
    r = delete(owner, team.meta["id"])
    assert r.status_code == 503 and "could not delete Meta" in r.json()["error"]
    team.refuse_writes = False
    assert meta.get("/api/auth/me").status_code == 200 and "Meta" in names_on_the_page(owner)


# ---------------- passwords ----------------


def test_a_reset_password_works_the_old_one_does_not_and_they_are_signed_out(app, owner, team):
    meta = signed_in(app, "meta@ridhi.test")
    team.meta.update(failed_sign_ins=5)
    r = reset(owner, team.meta["id"])
    assert r.status_code == 200 and r.json() == {"email": "meta@ridhi.test"}
    assert meta.get("/api/auth/me").status_code == 401
    assert team.meta["must_change_password"] is False and team.meta["failed_sign_ins"] == 0
    assert team.meta["password_changed_at"] != "2026-12-01T00:00:00+00:00"  # ends other sessions
    assert signed_in(app, "meta@ridhi.test", NEW_PASSWORD).get("/api/brands").status_code == 200
    assert login(app, "meta@ridhi.test").status_code == 401  # the old password


def test_the_owner_and_you_change_your_own_password_yourselves(owner, team):
    r = reset(owner, team.asha["id"])
    assert r.status_code == 409 and "from the account menu" in r.json()["error"]


def test_only_the_owner_resets_an_admins_password(app, owner, team):
    team.person("ravi@ridhi.test", "admin")
    other = team.person("nina@ridhi.test", "admin")
    r = reset(signed_in(app, "ravi@ridhi.test"), other["id"])
    assert r.status_code == 409 and "only the owner resets" in r.json()["error"]
    assert reset(owner, other["id"]).status_code == 200


# ---------------- roles ----------------


def test_a_new_role_is_saved_with_a_level_for_every_section(owner, team):
    r = owner.post(
        "/api/users/team/roles", json={"name": "Shipping", "levels": SHIPPING_TEAM}, headers=H
    )
    assert r.status_code == 200
    saved = team.roles[r.json()["id"]]["section_levels"]
    assert saved["shipping"] == "full" and saved["ads"] == "hidden"


def test_my_creatives_is_listed_and_saved_only_while_its_switch_is_on(owner, team, monkeypatch):
    """Before access_creators_section.sql has run the database refuses a level for "creators", so
    with the switch off a role is saved without one (owner, 14 Dec 2026)."""
    monkeypatch.delenv("CREATIVE_CREATORS", raising=False)
    page = owner.get("/api/users/team", headers=H).json()
    assert "creators" not in [x["key"] for x in page["sections"]]
    r = owner.post("/api/users/team/roles", json={"name": "Off", "levels": {}}, headers=H)
    assert "creators" not in team.roles[r.json()["id"]]["section_levels"]

    monkeypatch.setenv("CREATIVE_CREATORS", "on")
    page = owner.get("/api/users/team", headers=H).json()
    assert {"key": "creators", "label": "Creative · My creatives"} in page["sections"]
    levels = {"creators": "view"}
    r = owner.post("/api/users/team/roles", json={"name": "Designers", "levels": levels}, headers=H)
    saved = team.roles[r.json()["id"]]["section_levels"]
    assert saved["creators"] == "view" and saved["creative"] == "hidden"


def test_instagram_is_listed_and_saved_only_while_its_switch_is_on(owner, team, monkeypatch):
    """Before access_instagram_section.sql has run the database refuses a level for "instagram",
    so with the switch off a role is saved without one (owner, 17 Dec 2026)."""
    monkeypatch.delenv("INSTAGRAM_CALENDAR", raising=False)
    page = owner.get("/api/users/team", headers=H).json()
    assert "instagram" not in [x["key"] for x in page["sections"]]
    r = owner.post("/api/users/team/roles", json={"name": "Off", "levels": {}}, headers=H)
    assert "instagram" not in team.roles[r.json()["id"]]["section_levels"]

    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    page = owner.get("/api/users/team", headers=H).json()
    assert {"key": "instagram", "label": "Instagram"} in page["sections"]
    r = owner.post("/api/users/team/roles", json={"name": "IG team", "levels": {"instagram": "full"}},
                   headers=H)
    assert team.roles[r.json()["id"]]["section_levels"]["instagram"] == "full"


@pytest.mark.parametrize("levels", [{"settings": "full"}, {"ads": "edit"}, ["ads"], None])
def test_a_role_only_takes_known_sections_and_levels(owner, team, levels):
    r = owner.post("/api/users/team/roles", json={"name": "Odd", "levels": levels}, headers=H)
    assert r.status_code == 400
    assert r.json()["error"] == "Give each section Hidden, View only or Full."
    assert [r["name"] for r in team.roles.values()] == ["Ads team"]


def test_two_roles_cannot_share_a_name(owner, team):
    r = owner.post("/api/users/team/roles", json={"name": "Ads team", "levels": {}}, headers=H)
    assert r.status_code == 409 and "already a role called Ads team" in r.json()["error"]


def test_a_role_still_given_to_someone_is_kept_and_an_unused_one_goes(owner, team):
    r = owner.delete(f"/api/users/team/roles/{team.ads}", headers=H)
    assert r.status_code == 409 and team.ads in team.roles
    unused = team.role("Old role", SHIPPING_TEAM)
    assert owner.delete(f"/api/users/team/roles/{unused}", headers=H).status_code == 200
    assert unused not in team.roles


def test_every_change_names_who_made_it(owner, team):
    before = len(team.calls)
    change(owner, team.meta["id"], name="Meta Ads")
    reset(owner, team.meta["id"])
    made = writes(team, before)
    assert made and all(c[2] == team.asha["id"] for c in made)


def test_a_role_from_another_workspace_cannot_be_changed_or_deleted(owner, team):
    theirs = team.role("Their team", ADS_TEAM, workspace="ws-2")
    changed = owner.patch(
        f"/api/users/team/roles/{theirs}", json={"levels": SHIPPING_TEAM}, headers=H
    )
    removed = owner.delete(f"/api/users/team/roles/{theirs}", headers=H)
    assert changed.status_code == 404 and removed.status_code == 404
    assert team.roles[theirs]["section_levels"] == ADS_TEAM  # left as it was

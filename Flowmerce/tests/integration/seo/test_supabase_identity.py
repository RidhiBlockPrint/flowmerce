"""Hosted mode with people from Supabase (identity.py): sign-in, access, re-checks, sign-out and passwords,
through the real HTTP stack.

Supabase itself is played by `FakeSupabase` (tests/fixtures/supabase.py). No test reaches the network.
"""
import pytest
from tests.fixtures.seo import PASSWORD, local_client
from tests.fixtures.supabase import KEY, H, age_checks, login, signed_in

from flowmerce.modules.seo import auth, identity
from flowmerce.modules.seo.app import create_app
from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.db import get, now, run


@pytest.fixture(scope="module")
def app():
    return create_app()


# ---------------- signing in ----------------

def test_supabase_checks_the_password_and_gives_the_role(app, supabase):
    supabase.person("owner@ridhi.test", "owner", name="Asha")
    supabase.person("editor@ridhi.test", "editor")
    supabase.person("viewer@ridhi.test", "viewer")
    expected = {"owner@ridhi.test": ("admin", "Owner"), "editor@ridhi.test": ("seo_manager", "Editor"), "viewer@ridhi.test": ("viewer", "Viewer")}
    for email, (role, label) in expected.items():
        me = signed_in(app, email).get("/api/auth/me").json()
        assert (me["user"]["email"], me["user"]["role"], me["user"]["roleLabel"]) == (email, role, label)
        assert me["identity"] == "supabase" and me["localOperator"] is False
        assert me["access"]["role"] == label.lower() and me["access"]["stores"] == ["CPC", "RBP"]
    owner = signed_in(app, "owner@ridhi.test").get("/api/auth/me").json()
    assert owner["user"]["name"] == "Asha" and "users:manage" in owner["permissions"]
    assert signed_in(app, "viewer@ridhi.test").get("/api/auth/me").json()["permissions"] == ["view"]


def test_manager_and_admin_map_like_editor_and_owner(app, supabase):
    supabase.person("m@ridhi.test", "manager")
    supabase.person("a@ridhi.test", "admin")
    assert signed_in(app, "m@ridhi.test").get("/api/auth/me").json()["user"]["role"] == "seo_manager"
    assert signed_in(app, "a@ridhi.test").get("/api/auth/me").json()["user"]["role"] == "admin"


def test_no_password_is_ever_stored_here_and_tokens_never_leave(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    r = login(app, "Editor@Ridhi.Test")
    assert r.status_code == 200
    for secret in ("access-", "refresh-", PASSWORD):
        assert secret not in r.text
    row = get("SELECT password_hash FROM users WHERE email = 'editor@ridhi.test'")
    assert row["password_hash"] == identity.MIRROR_PASSWORD_HASH and not auth.verify_password(PASSWORD, row["password_hash"])
    stored = get("SELECT sealed_tokens, access_json FROM identity_sessions")
    assert "access-" not in stored["sealed_tokens"] and "refresh-" not in stored["sealed_tokens"]   # encrypted at rest
    c = signed_in(app, "editor@ridhi.test")
    for path in ("/api/auth/me", "/api/users", "/api/home"):
        body = c.get(path).text
        assert "access-" not in body and "refresh-" not in body and "sealed" not in body, path


def test_wrong_password_unknown_person_and_blank_all_answer_the_same(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    for r in (login(app, "editor@ridhi.test", "not the password"), login(app, "nobody@ridhi.test"), login(app, "", "")):
        assert r.status_code == 401 and r.json()["code"] == "invalid"
    assert get("SELECT COUNT(*) n FROM sessions")["n"] == 0


def test_a_supabase_account_that_is_not_a_member_gets_no_access(app, supabase):
    supabase.person("stranger@elsewhere.test", "viewer", member=False)
    supabase.person("left@ridhi.test", "editor", active=False)
    for email in ("stranger@elsewhere.test", "left@ridhi.test"):
        r = login(app, email)
        assert r.status_code == 403 and r.json()["code"] == "no_access"
    assert get("SELECT COUNT(*) n FROM sessions")["n"] == 0
    assert not get("SELECT 1 FROM users WHERE email = 'stranger@elsewhere.test'")      # no record is made for them
    assert supabase.access_tokens == {}                                                  # their Supabase session was ended


def test_a_role_this_version_does_not_know_gets_no_access(app, supabase):
    supabase.person("x@ridhi.test", "superuser")
    assert login(app, "x@ridhi.test").status_code == 403


def test_the_owner_key_and_old_local_passwords_sign_nobody_in(app, supabase):
    assert login(app, "admin", "owner-key-for-tests-0123456789").status_code == 401
    assert login(app, "admin@test.local").status_code == 401          # a local record with a real password hash
    assert get("SELECT COUNT(*) n FROM sessions")["n"] == 0


def test_a_local_session_from_before_is_not_accepted(app, supabase, users):
    token = auth.issue_session(users["admin"]["id"], 3600)            # as the earlier local sign-in would have made
    c = local_client(app)
    c.cookies.set("fm_session", f"v2.4102444800.{token}.sig")
    assert c.get("/api/auth/me").status_code == 401


def test_supabase_not_answering_is_reported_as_unavailable_not_as_a_wrong_password(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    supabase.down = True
    r = login(app, "editor@ridhi.test")
    assert r.status_code == 503 and r.json()["code"] == "unavailable"
    assert auth._failures == {}                                        # an outage is not counted against the person


def test_repeated_wrong_passwords_pause_that_person(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    for _ in range(8):
        assert login(app, "editor@ridhi.test", "wrong wrong wrong").status_code == 401
    assert login(app, "editor@ridhi.test").status_code == 429
    assert supabase.count("/auth/v1/token") == 8                        # the paused attempt never reached Supabase


# ---------------- access follows Supabase ----------------

def test_switching_someone_off_in_supabase_signs_them_out_within_a_minute(app, supabase):
    p = supabase.person("editor@ridhi.test", "editor")
    c = signed_in(app, "editor@ridhi.test")
    assert c.get("/api/auth/me").status_code == 200
    p["active"] = False
    assert c.get("/api/auth/me").status_code == 200                    # within the minute: last known access
    age_checks()
    r = c.get("/api/auth/me")
    assert r.status_code == 401 and r.json()["code"] == "signed_out"
    assert get("SELECT COUNT(*) n FROM sessions")["n"] == 0
    assert login(app, "editor@ridhi.test").status_code == 403


def test_a_role_change_in_supabase_reaches_the_person_without_signing_in_again(app, supabase):
    p = supabase.person("editor@ridhi.test", "editor")
    c = signed_in(app, "editor@ridhi.test")
    assert "users:manage" not in c.get("/api/auth/me").json()["permissions"]
    p["role"] = "admin"
    age_checks()
    me = c.get("/api/auth/me").json()
    assert me["user"]["roleLabel"] == "Admin" and "users:manage" in me["permissions"]


def test_access_is_read_again_at_most_once_a_minute(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    c = signed_in(app, "editor@ridhi.test")
    before = supabase.count("/rest/v1/my_access")
    for _ in range(5):
        assert c.get("/api/auth/me").status_code == 200
    assert supabase.count("/rest/v1/my_access") == before
    age_checks()
    for _ in range(5):
        assert c.get("/api/auth/me").status_code == 200
    assert supabase.count("/rest/v1/my_access") == before + 1


def test_the_token_is_renewed_before_it_runs_out_and_stays_encrypted(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    supabase.expires_in = 30                                            # about to run out
    c = signed_in(app, "editor@ridhi.test")
    first = get("SELECT sealed_tokens FROM identity_sessions")["sealed_tokens"]
    supabase.expires_in = 3600
    age_checks()
    assert c.get("/api/auth/me").status_code == 200
    second = get("SELECT sealed_tokens FROM identity_sessions")["sealed_tokens"]
    assert second != first and "refresh-" not in second
    assert supabase.count("/auth/v1/token") == 2                        # the sign-in and one renewal
    age_checks()
    assert c.get("/api/auth/me").status_code == 200
    assert supabase.count("/auth/v1/token") == 2                        # the new token is good for an hour


def test_a_session_supabase_no_longer_knows_is_ended(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    supabase.expires_in = 30
    c = signed_in(app, "editor@ridhi.test")
    supabase.refresh_tokens.clear()                                     # e.g. signed out everywhere in Supabase
    age_checks()
    assert c.get("/api/auth/me").status_code == 401


def test_a_short_supabase_outage_does_not_sign_people_out_but_a_long_one_does(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    c = signed_in(app, "editor@ridhi.test")
    supabase.down = True
    age_checks()
    assert c.get("/api/auth/me").status_code == 200
    age_checks(identity.OUTAGE_GRACE_SECONDS)
    assert c.get("/api/auth/me").status_code == 401


def test_changing_the_owner_key_makes_stored_tokens_unreadable_and_ends_the_session(app, supabase, monkeypatch):
    supabase.person("editor@ridhi.test", "editor")
    c = signed_in(app, "editor@ridhi.test")
    monkeypatch.setattr(config, "login_password", "a-different-owner-key-0123456789")
    age_checks()
    assert c.get("/api/auth/me").status_code == 401


# ---------------- what a role and its sections allow ----------------

def test_a_viewer_can_look_but_cannot_change_anything(app, supabase):
    supabase.person("viewer@ridhi.test", "viewer")
    c = signed_in(app, "viewer@ridhi.test")
    assert c.get("/api/articles").status_code == 200 and c.get("/api/home").status_code == 200
    for method, path in (("POST", "/api/articles"), ("POST", "/api/shipping/refresh"), ("PUT", "/api/cro/goal"),
                         ("POST", "/api/topics"), ("PATCH", "/api/brands/ridhi")):
        r = c.request(method, path, json={}, headers=H)
        assert r.status_code == 403 and r.json()["code"] == "forbidden", (method, path)
    assert c.post("/api/auth/logout", headers=H).status_code == 200    # signing out is always allowed


def test_an_editor_can_write_content_but_not_manage_settings(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    c = signed_in(app, "editor@ridhi.test")
    made = c.post("/api/topics", json={"brand_id": "ridhi", "title": "ID topic", "primary_keyword": "identity test keyword"}, headers=H)
    assert made.status_code == 200
    run("DELETE FROM topics WHERE id = ?", made.json()["id"])
    assert c.patch("/api/brands/ridhi", json={}, headers=H).status_code == 403


def test_shipping_and_cro_are_closed_without_that_section(app, supabase):
    supabase.person("seo@ridhi.test", "editor", sections=("home", "seo"))
    c = signed_in(app, "seo@ridhi.test")
    for path in ("/api/shipping/overview", "/api/cro/overview", "/api/shipping", "/api/cro"):
        r = c.get(path)
        assert r.status_code == 403 and "section" in r.json()["error"], path
    assert c.get("/api/articles").status_code == 200
    assert c.get("/api/auth/me").json()["access"]["sections"] == ["home", "seo"]


def test_ads_and_creative_are_closed_without_their_sections(app, supabase):
    supabase.person("noads@ridhi.test", "editor", sections=("home", "seo"))
    c = signed_in(app, "noads@ridhi.test")
    for path in ("/api/ads", "/api/ads/overview"):
        r = c.get(path)
        assert r.status_code == 403 and "Ads section" in r.json()["error"], path
    for path in ("/api/creative", "/api/creative/ads"):
        r = c.get(path)
        assert r.status_code == 403 and "Creative Strategist section" in r.json()["error"], path
    # Batched reads pass through the same check.
    part = c.get("/api/batch", params={"a": "/ads/overview"}).json()["a"]
    assert part["__error"]["status"] == 403


def test_home_leaves_out_shipping_without_that_section(app, supabase, monkeypatch):
    from flowmerce.modules.shipping import api as shipping_api

    monkeypatch.setattr(shipping_api, "summary", lambda request, brand="all": {"active": 7})
    supabase.person("seoonly@ridhi.test", "editor", sections=("home", "seo"))
    supabase.person("ships@ridhi.test", "editor", sections=("home", "seo", "shipping"))
    page = signed_in(app, "seoonly@ridhi.test").get("/api/home/page")
    assert page.status_code == 200 and page.json()["shipping"] is None and "home" in page.json()
    assert signed_in(app, "ships@ridhi.test").get("/api/home/page").json()["shipping"] == {"active": 7}


# ---------------- named roles: Hidden / View only / Full per section (owner, 11 Dec 2026) ----------------

ADS_TEAM = {"ads": "full", "shipping": "view"}          # the owner's example: Ads in full, Shipping view only
SHIPPING_TEAM = {"shipping": "full"}                   # Shipping in full and nothing else


def refused_by_section(r) -> bool:
    """The guard's own refusal (section_access.py), not a handler's answer."""
    return r.status_code == 403 and r.json().get("error", "").startswith(
        ("You have not been given", "You can look at", "Only owners and admins"))


def test_the_ads_team_changes_ads_looks_at_shipping_and_sees_nothing_else(app, supabase):
    # Choice A (owner, 11 Dec 2026): team members are "viewer" in the database; the levels decide.
    supabase.person("ads@ridhi.test", "viewer", levels=ADS_TEAM, access_role="Ads team")
    c = signed_in(app, "ads@ridhi.test")
    assert not refused_by_section(c.patch("/api/ads/rules", json={}, headers=H))
    assert not refused_by_section(c.get("/api/shipping/overview"))
    looked = c.post("/api/shipping/shipments/1001/note", json={"note": "x"}, headers=H)
    assert looked.status_code == 403 and looked.json()["error"].startswith("You can look at Shipping but not change it")
    for path in ("/api/cro/overview", "/api/creative/ads", "/api/articles", "/api/home/page", "/api/tasks"):
        r = c.get(path)
        assert refused_by_section(r) and "have not been given" in r.json()["error"], path
    me = c.get("/api/auth/me").json()
    assert me["access"]["sections"] == ["shipping", "ads"] and me["access"]["accessRole"] == "Ads team"
    assert me["access"]["levels"] == {"home": "hidden", "seo": "hidden", "shipping": "view", "cro": "hidden",
                                      "ads": "full", "creative": "hidden"}
    assert me["user"]["role"] == "viewer"   # no SEO & Blog changes: the Flowmerce role that only looks


def test_the_shipping_team_changes_shipping_and_nothing_else_is_open(app, supabase):
    supabase.person("ship@ridhi.test", "viewer", levels=SHIPPING_TEAM, access_role="Shipping team")
    c = signed_in(app, "ship@ridhi.test")
    assert not refused_by_section(c.post("/api/shipping/shipments/1001/note", json={"note": "x"}, headers=H))
    for path in ("/api/ads/overview", "/api/cro/overview", "/api/home", "/api/overview", "/api/users"):
        assert refused_by_section(c.get(path)), path
    part = c.get("/api/batch", params={"a": "/ads/overview", "b": "/shipping/overview"}).json()
    assert part["a"]["__error"]["status"] == 403 and "__error" not in (part["b"] or {})


def test_full_seo_in_a_named_role_writes_content_and_view_only_does_not(app, supabase):
    supabase.person("writer@ridhi.test", "viewer", levels={"seo": "full"}, access_role="Writers")
    supabase.person("reader@ridhi.test", "viewer", levels={"seo": "view"}, access_role="Readers")
    topic = {"brand_id": "ridhi", "title": "Levels topic", "primary_keyword": "levels test keyword"}
    made = signed_in(app, "writer@ridhi.test").post("/api/topics", json=topic, headers=H)
    assert made.status_code == 200
    run("DELETE FROM topics WHERE id = ?", made.json()["id"])
    reader = signed_in(app, "reader@ridhi.test")
    assert reader.get("/api/topics").status_code == 200
    r = reader.post("/api/topics", json=topic, headers=H)
    assert r.status_code == 403 and r.json()["error"].startswith("You can look at SEO & Blog")


def test_an_admin_opens_everything_whatever_the_levels_say(app, supabase):
    supabase.person("boss@ridhi.test", "admin", levels={"home": "full"}, access_role="Ignored for admins")
    c = signed_in(app, "boss@ridhi.test")
    for path in ("/api/ads/overview", "/api/cro/overview", "/api/users", "/api/audit", "/api/articles"):
        assert not refused_by_section(c.get(path)), path
    assert set(c.get("/api/auth/me").json()["access"]["levels"].values()) == {"full"}


def test_home_without_seo_shows_no_seo_figures_but_keeps_shipping(app, supabase, monkeypatch):
    from flowmerce.modules.shipping import service as shipping_service

    monkeypatch.setattr(shipping_service, "home_snapshot", lambda brands: {"all": {"problems": 3}})
    supabase.person("ops@ridhi.test", "viewer", levels={"home": "view", "shipping": "full"}, access_role="Ops")
    home = signed_in(app, "ops@ridhi.test").get("/api/home").json()
    assert home["shipping"] == {"all": {"problems": 3}}
    assert (home["brands"], home["approvals"], home["approvalsTotal"], home["alerts"], home["articles"]) == ([], [], 0, [], [])


def test_homes_combined_read_gives_no_article_counts_without_seo(app, supabase):
    supabase.person("ops@ridhi.test", "viewer", levels={"home": "view"}, access_role="Ops")
    supabase.person("writer@ridhi.test", "viewer", levels={"home": "view", "seo": "view"}, access_role="Writers")
    run("INSERT INTO articles (brand_id, title, handle, status, created_at, updated_at) VALUES (?,?,?,?,?,?)",
        "ridhi", "Counted article", "counted-article", "draft", now(), now())
    try:
        page = signed_in(app, "ops@ridhi.test").get("/api/home/page").json()
        assert page["counts"] == [] and page["home"]["articles"] == []
        assert signed_in(app, "writer@ridhi.test").get("/api/home/page").json()["counts"] != []
    finally:
        run("DELETE FROM articles WHERE title = 'Counted article'")


def test_only_the_stores_a_person_was_given_are_offered(app, supabase):
    supabase.person("cpc@ridhi.test", "editor", stores=("CPC",))
    me = signed_in(app, "cpc@ridhi.test").get("/api/auth/me").json()
    assert [b["id"] for b in me["brands"]] == ["cpc"] and me["access"]["stores"] == ["CPC"]


def test_actions_are_recorded_under_the_person(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    signed_in(app, "editor@ridhi.test")
    row = get("SELECT user_email, summary FROM audit_log WHERE action = 'auth.login' ORDER BY id DESC LIMIT 1")
    assert row == {"user_email": "editor@ridhi.test", "summary": "Signed in (editor)"}


# ---------------- people are managed in Supabase ----------------

def test_the_old_people_routes_point_to_the_team_page(app, supabase):
    supabase.person("owner@ridhi.test", "owner", name="Asha")
    supabase.person("viewer@ridhi.test", "viewer", active=False)
    c = signed_in(app, "owner@ridhi.test")
    body = c.get("/api/users").json()
    assert body["managedBy"] == "supabase" and "members" not in body   # people: GET /api/users/team (team.py)
    assert [u["email"] for u in body["users"]] == ["owner@ridhi.test"]   # local records: only people who have signed in
    new = {"email": "new@ridhi.test", "name": "New", "role": "reviewer", "password": "a long enough password"}
    for r in (c.post("/api/users", json=new, headers=H), c.patch(f"/api/users/{body['users'][0]['id']}", json={"name": "x"}, headers=H)):
        assert r.status_code == 409 and r.json()["code"] == "managed_elsewhere"


def test_people_who_are_not_admins_cannot_open_settings(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    c = signed_in(app, "editor@ridhi.test")
    for path in ("/api/users", "/api/audit", "/api/integrations"):
        r = c.get(path)
        assert r.status_code == 403 and r.json()["error"] == "Only owners and admins can open Settings.", path


# ---------------- signing out and passwords ----------------

def test_signing_out_ends_the_supabase_session_too(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    c = signed_in(app, "editor@ridhi.test")
    assert len(supabase.access_tokens) == 1
    assert c.post("/api/auth/logout", headers=H).json() == {"ok": True}
    assert supabase.access_tokens == {} and supabase.refresh_tokens == {}
    assert c.get("/api/auth/me").status_code == 401
    assert get("SELECT COUNT(*) n FROM identity_sessions")["n"] == 0


def test_a_person_changes_their_password_in_supabase(app, supabase):
    p = supabase.person("editor@ridhi.test", "editor")
    phone, laptop = signed_in(app, "editor@ridhi.test"), signed_in(app, "editor@ridhi.test")
    wrong = phone.post("/api/auth/password", json={"current": "not it", "next": "a brand new password 1"}, headers=H)
    assert wrong.status_code == 400 and wrong.json()["code"] == "wrong_password"
    assert phone.post("/api/auth/password", json={"current": PASSWORD, "next": "short"}, headers=H).status_code == 400
    assert p["password"] == PASSWORD
    ok = phone.post("/api/auth/password", json={"current": PASSWORD, "next": "a brand new password 1"}, headers=H)
    assert ok.status_code == 200 and p["password"] == "a brand new password 1"
    assert get("SELECT password_hash FROM users WHERE email = 'editor@ridhi.test'")["password_hash"] == identity.MIRROR_PASSWORD_HASH
    assert phone.get("/api/auth/me").status_code == 200 and laptop.get("/api/auth/me").status_code == 401
    assert len(supabase.access_tokens) == 2      # the two sign-ins; the extra one used for the check was ended


def test_a_password_supabase_refuses_is_explained(app, supabase):
    supabase.person("editor@ridhi.test", "editor")
    c = signed_in(app, "editor@ridhi.test")
    supabase.reject_password = "weak_password"
    r = c.post("/api/auth/password", json={"current": PASSWORD, "next": "a brand new password 1"}, headers=H)
    assert r.status_code == 400 and r.json()["code"] == "weak_password"


# ---------------- off unless configured ----------------

def test_without_the_supabase_settings_nothing_here_applies(app, users, monkeypatch):
    assert identity.enabled() is False
    monkeypatch.setattr(config, "hosted", True)
    monkeypatch.setattr(config, "identity_url", "https://project.supabase.test")
    assert identity.enabled() is False                                   # the key is missing: both are needed
    monkeypatch.setattr(config, "identity_key", KEY)
    assert identity.enabled() is True
    monkeypatch.setattr(config, "hosted", False)
    assert identity.enabled() is False                                   # never on your own computer

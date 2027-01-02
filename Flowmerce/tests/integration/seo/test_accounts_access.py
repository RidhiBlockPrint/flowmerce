"""What a signed-in person may open with Flowmerce's own sign-in (accounts.py, section_access.py):
Hidden / View only / Full per section from their named role, the stores they were given, and the
old people routes, through the real HTTP stack.

Moved here on 14 Dec 2026 from the Supabase sign-in's tests when that sign-in was removed; the
rules did not change. The table is played by `FakeAuthTable` (tests/fixtures/accounts.py).
"""

import pytest
from tests.fixtures.accounts import H, signed_in

from flowmerce.modules.seo.app import create_app
from flowmerce.modules.seo.db import get, now, run

EVERY_SECTION_VIEW = {s: "view" for s in ("home", "seo", "shipping", "cro", "ads", "creative")}
ADS_TEAM = {
    "ads": "full",
    "shipping": "view",
}  # the owner's example: Ads in full, Shipping view only
SHIPPING_TEAM = {"shipping": "full"}  # Shipping in full and nothing else
SEO_TEAM = {"home": "view", "seo": "full"}


@pytest.fixture(scope="module")
def app():
    return create_app()


def member(table, email, levels, role_name="Team", **extra):
    """A team member whose named role gives these levels."""
    return table.person(email, access_role=table.role(role_name, levels), **extra)


def refused_by_section(r) -> bool:
    """The guard's own refusal (section_access.py), not a handler's answer."""
    return r.status_code == 403 and r.json().get("error", "").startswith(
        ("You have not been given", "You can look at", "Only owners and admins")
    )


# ---------------- looking and changing ----------------


def test_view_only_everywhere_looks_but_changes_nothing(app, own_sign_in):
    member(own_sign_in, "look@ridhi.test", EVERY_SECTION_VIEW)
    c = signed_in(app, "look@ridhi.test")
    assert c.get("/api/articles").status_code == 200 and c.get("/api/home").status_code == 200
    for method, path in (
        ("POST", "/api/articles"),
        ("POST", "/api/shipping/refresh"),
        ("PUT", "/api/cro/goal"),
        ("POST", "/api/topics"),
        ("PATCH", "/api/brands/ridhi"),
    ):
        assert c.request(method, path, json={}, headers=H).status_code == 403, (method, path)
    assert c.post("/api/auth/logout", headers=H).status_code == 200  # signing out is always allowed


def test_full_seo_writes_content_but_does_not_manage_settings(app, own_sign_in):
    member(own_sign_in, "writer@ridhi.test", SEO_TEAM)
    c = signed_in(app, "writer@ridhi.test")
    topic = {"brand_id": "ridhi", "title": "Own topic", "primary_keyword": "own sign in keyword"}
    made = c.post("/api/topics", json=topic, headers=H)
    assert made.status_code == 200
    run("DELETE FROM topics WHERE id = ?", made.json()["id"])
    assert c.patch("/api/brands/ridhi", json={}, headers=H).status_code == 403


def test_shipping_cro_ads_and_creative_are_closed_without_their_sections(app, own_sign_in):
    member(own_sign_in, "seo@ridhi.test", SEO_TEAM)
    c = signed_in(app, "seo@ridhi.test")
    for path in ("/api/shipping/overview", "/api/cro/overview", "/api/ads/overview"):
        assert refused_by_section(c.get(path)), path
    r = c.get("/api/creative/ads")
    assert r.status_code == 403 and "Creative Strategist section" in r.json()["error"]
    part = c.get("/api/batch", params={"a": "/ads/overview"}).json()["a"]  # batched reads too
    assert part["__error"]["status"] == 403
    assert c.get("/api/articles").status_code == 200
    assert c.get("/api/auth/me").json()["access"]["sections"] == ["home", "seo"]


# ---------------- named roles ----------------


def test_the_ads_team_changes_ads_looks_at_shipping_and_sees_nothing_else(app, own_sign_in):
    member(own_sign_in, "ads@ridhi.test", ADS_TEAM, "Ads team")
    c = signed_in(app, "ads@ridhi.test")
    assert not refused_by_section(c.patch("/api/ads/rules", json={}, headers=H))
    assert not refused_by_section(c.get("/api/shipping/overview"))
    looked = c.post("/api/shipping/shipments/1001/note", json={"note": "x"}, headers=H)
    assert looked.status_code == 403
    assert looked.json()["error"].startswith("You can look at Shipping but not change it")
    for path in ("/api/cro/overview", "/api/creative/ads", "/api/articles", "/api/home/page"):
        r = c.get(path)
        assert refused_by_section(r) and "have not been given" in r.json()["error"], path
    me = c.get("/api/auth/me").json()
    assert me["access"]["sections"] == ["shipping", "ads"]
    assert me["access"]["accessRole"] == "Ads team" and me["access"]["role"] == "member"
    assert me["access"]["levels"] == {
        "home": "hidden",
        "seo": "hidden",
        "shipping": "view",
        "cro": "hidden",
        "ads": "full",
        "creative": "hidden",
        "creators": "hidden",
        "instagram": "hidden",
    }
    assert me["user"]["role"] == "viewer"  # no SEO & Blog changes: the Flowmerce role that looks


def test_the_shipping_team_changes_shipping_and_nothing_else_is_open(app, own_sign_in):
    member(own_sign_in, "ship@ridhi.test", SHIPPING_TEAM, "Shipping team")
    c = signed_in(app, "ship@ridhi.test")
    note = c.post("/api/shipping/shipments/1001/note", json={"note": "x"}, headers=H)
    assert not refused_by_section(note)
    for path in ("/api/ads/overview", "/api/cro/overview", "/api/home", "/api/users"):
        assert refused_by_section(c.get(path)), path
    part = c.get("/api/batch", params={"a": "/ads/overview", "b": "/shipping/overview"}).json()
    assert part["a"]["__error"]["status"] == 403 and "__error" not in (part["b"] or {})


def test_view_only_seo_reads_topics_but_cannot_add_one(app, own_sign_in):
    member(own_sign_in, "reader@ridhi.test", {"seo": "view"}, "Readers")
    reader = signed_in(app, "reader@ridhi.test")
    assert reader.get("/api/topics").status_code == 200
    topic = {"brand_id": "ridhi", "title": "Levels topic", "primary_keyword": "levels keyword"}
    r = reader.post("/api/topics", json=topic, headers=H)
    assert r.status_code == 403 and r.json()["error"].startswith("You can look at SEO & Blog")


def test_an_admin_opens_everything_whatever_the_levels_say(app, own_sign_in):
    member(own_sign_in, "boss@ridhi.test", {"home": "full"}, "Ignored for admins", role="admin")
    c = signed_in(app, "boss@ridhi.test")
    for path in ("/api/ads/overview", "/api/cro/overview", "/api/users", "/api/audit"):
        assert not refused_by_section(c.get(path)), path
    assert set(c.get("/api/auth/me").json()["access"]["levels"].values()) == {"full"}


# ---------------- Home ----------------


def test_home_without_seo_shows_no_seo_figures_but_keeps_shipping(app, own_sign_in, monkeypatch):
    from flowmerce.modules.shipping import service as shipping_service

    monkeypatch.setattr(shipping_service, "home_snapshot", lambda brands: {"all": {"problems": 3}})
    member(own_sign_in, "ops@ridhi.test", {"home": "view", "shipping": "full"}, "Ops")
    home = signed_in(app, "ops@ridhi.test").get("/api/home").json()
    assert home["shipping"] == {"all": {"problems": 3}}
    seo_parts = (home["brands"], home["approvals"], home["approvalsTotal"], home["alerts"])
    assert seo_parts == ([], [], 0, []) and home["articles"] == []


def test_homes_combined_read_gives_article_counts_only_with_seo(app, own_sign_in):
    member(own_sign_in, "ops@ridhi.test", {"home": "view"}, "Ops")
    member(own_sign_in, "writer@ridhi.test", {"home": "view", "seo": "view"}, "Writers")
    run(
        "INSERT INTO articles (brand_id, title, handle, status, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?)",
        "ridhi",
        "Counted article",
        "counted-article",
        "draft",
        now(),
        now(),
    )
    try:
        page = signed_in(app, "ops@ridhi.test").get("/api/home/page").json()
        assert page["counts"] == [] and page["home"]["articles"] == []
        writer = signed_in(app, "writer@ridhi.test").get("/api/home/page").json()
        assert writer["counts"] != []
    finally:
        run("DELETE FROM articles WHERE title = 'Counted article'")


def test_home_leaves_out_shipping_without_that_section(app, own_sign_in, monkeypatch):
    from flowmerce.modules.shipping import api as shipping_api

    monkeypatch.setattr(shipping_api, "summary", lambda request, brand="all": {"active": 7})
    member(own_sign_in, "seoonly@ridhi.test", SEO_TEAM)
    member(own_sign_in, "ships@ridhi.test", {**SEO_TEAM, "shipping": "view"}, "With shipping")
    page = signed_in(app, "seoonly@ridhi.test").get("/api/home/page")
    assert page.status_code == 200 and page.json()["shipping"] is None
    with_shipping = signed_in(app, "ships@ridhi.test").get("/api/home/page").json()
    assert with_shipping["shipping"] == {"active": 7}


# ---------------- stores, the audit log and the old people routes ----------------


def test_only_the_stores_a_person_was_given_are_offered(app, own_sign_in):
    member(own_sign_in, "cpc@ridhi.test", SEO_TEAM, all_stores=False, stores=("CPC",))
    me = signed_in(app, "cpc@ridhi.test").get("/api/auth/me").json()
    assert [b["id"] for b in me["brands"]] == ["cpc"] and me["access"]["stores"] == ["CPC"]


def test_actions_are_recorded_under_the_person(app, own_sign_in):
    member(own_sign_in, "writer@ridhi.test", SEO_TEAM)
    signed_in(app, "writer@ridhi.test")
    row = get(
        "SELECT user_email, summary FROM audit_log WHERE action = 'auth.login'"
        " ORDER BY id DESC LIMIT 1"
    )
    assert row == {"user_email": "writer@ridhi.test", "summary": "Signed in (member)"}


def test_the_old_people_routes_point_to_the_team_page(app, own_sign_in):
    own_sign_in.person("asha@ridhi.test", "owner")
    own_sign_in.person("gone@ridhi.test", active=False)
    c = signed_in(app, "asha@ridhi.test")
    body = c.get("/api/users").json()
    assert body["managedBy"] == "flowmerce"
    assert [u["email"] for u in body["users"]] == ["asha@ridhi.test"]  # only who has signed in
    new = {
        "email": "new@ridhi.test",
        "name": "New",
        "role": "reviewer",
        "password": "long enough 1",
    }
    uid = body["users"][0]["id"]
    for r in (
        c.post("/api/users", json=new, headers=H),
        c.patch(f"/api/users/{uid}", json={"name": "x"}, headers=H),
    ):
        assert r.status_code == 409 and r.json()["code"] == "managed_elsewhere"


def test_people_who_are_not_admins_cannot_open_settings(app, own_sign_in):
    member(own_sign_in, "writer@ridhi.test", SEO_TEAM)
    c = signed_in(app, "writer@ridhi.test")
    for path in ("/api/users", "/api/audit", "/api/integrations"):
        r = c.get(path)
        assert r.status_code == 403, path
        assert r.json()["error"] == "Only owners and admins can open Settings.", path


# ---------------- what Full includes (owner, 31 Dec 2026) ----------------


@pytest.fixture
def blog_in_review():
    aid = run(
        "INSERT INTO articles (brand_id, title, handle, status, content_hash, version, created_at,"
        " updated_at) VALUES ('ridhi', 'Full may publish', 'full-may-publish', 'in_review', 'h1', 1, ?, ?)",
        now(),
        now(),
    ).last_id
    yield aid
    run("DELETE FROM publish_requests WHERE article_id = ?", aid)
    run("DELETE FROM review_notes WHERE article_id = ?", aid)
    run("DELETE FROM articles WHERE id = ?", aid)


def test_full_on_seo_approves_and_publishes_their_own_blog(app, own_sign_in, blog_in_review):
    member(own_sign_in, "blog@ridhi.test", SEO_TEAM)
    c = signed_in(app, "blog@ridhi.test")
    review = {"decision": "approve", "version": 1, "note": ""}
    assert c.post(f"/api/articles/{blog_in_review}/review", json=review, headers=H).status_code == 200
    ask = {"mode": "publish_now", "publish_at": None, "note": ""}
    req = c.post(f"/api/articles/{blog_in_review}/publish-request", json=ask, headers=H).json()
    path = f"/api/publish-requests/{req['id']}/authorize"
    assert c.post(path, json={"confirm": "yes"}, headers=H).status_code == 400  # PUBLISH is still typed
    r = c.post(path, json={"confirm": "PUBLISH"}, headers=H)
    # Allowed: only the server's live-publishing switch, off in tests, stops it before Shopify.
    assert r.status_code == 423 and r.json()["code"] == "publishing_disabled"


def test_view_on_seo_neither_approves_nor_publishes(app, own_sign_in, blog_in_review):
    member(own_sign_in, "look@ridhi.test", EVERY_SECTION_VIEW)
    c = signed_in(app, "look@ridhi.test")
    review = {"decision": "approve", "version": 1, "note": ""}
    assert refused_by_section(
        c.post(f"/api/articles/{blog_in_review}/review", json=review, headers=H)
    )
    assert refused_by_section(
        c.post("/api/publish-requests/1/authorize", json={"confirm": "PUBLISH"}, headers=H)
    )


def test_the_weekly_agent_follows_creative_not_seo(app, own_sign_in, monkeypatch):
    from flowmerce.modules.creative import agent

    switched = []
    monkeypatch.setattr(agent, "set_enabled", lambda on, by: switched.append(on))
    monkeypatch.setattr(agent, "state", lambda brand: {"enabled": True})
    member(own_sign_in, "ads@ridhi.test", {"creative": "full"}, "Creative team")
    member(own_sign_in, "look@ridhi.test", {"creative": "view", "seo": "full"}, "Blog team")
    ads, look = signed_in(app, "ads@ridhi.test"), signed_in(app, "look@ridhi.test")
    change = {"json": {"enabled": True}, "headers": H}
    assert ads.patch("/api/creative/agent", **change).status_code == 200
    assert refused_by_section(look.patch("/api/creative/agent", **change))
    assert switched == [True]
